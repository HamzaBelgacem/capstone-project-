from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Literal

from app.models.forecasting import ForecastOutput
from app.models.optimization import OptimizerOutput
from app.models.sentiment import SentimentOutput
from app.risk.scoring import user_risk_limit

Action = Literal["BUY", "SELL", "HOLD"]
Confidence = Literal["HIGH", "MEDIUM", "LOW"]
PortfolioAction = Literal["REBALANCE", "HOLD", "REVIEW"]

ENGINE_VERSION = "decision_engine_v1"


@dataclass(slots=True)
class RuleRecommendation:
    ticker: str
    action: Action
    confidence: Confidence
    rationale: str
    suggested_weight_delta: float
    target_weight: float
    reason_codes: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class DecisionBundle:
    portfolio_action: PortfolioAction
    overall_rationale: str
    recommendations: list[RuleRecommendation]
    engine_version: str = ENGINE_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def _confidence(model_confidence: float, delta: float, action: str) -> Confidence:
    signal = abs(delta)
    if action == "HOLD":
        if model_confidence < 0.45:
            return "LOW"
        return "MEDIUM"
    if model_confidence >= 0.70 and signal >= 0.05:
        return "HIGH"
    if model_confidence >= 0.45 and signal >= 0.02:
        return "MEDIUM"
    return "LOW"


def _rationale(action: str, ticker: str, reason_codes: list[str]) -> str:
    readable = {
        "positive_expected_return": "the model expects positive 30-day return",
        "negative_expected_return": "the model expects negative 30-day return",
        "risk_acceptable_for_profile": "portfolio risk is inside the selected risk limit",
        "risk_above_profile": "portfolio risk is above the selected risk profile",
        "target_weight_increase": "the optimizer assigns a higher target weight",
        "target_weight_reduction": "the optimizer assigns a lower target weight",
        "concentration_improves": "the target allocation improves diversification",
        "concentration_excessive": "current allocation has excessive concentration",
        "drawdown_risk": "historical drawdown risk is elevated",
        "sentiment_not_negative": "sentiment is not strongly negative",
        "sentiment_negative": "sentiment is negative",
        "low_model_confidence": "model confidence is low",
        "no_clear_improvement_signal": "there is no clear improvement signal",
    }
    selected = [readable.get(code, code.replace("_", " ")) for code in reason_codes[:4]]
    if action == "BUY":
        return f"BUY signal for {ticker}: " + "; ".join(selected) + "."
    if action == "SELL":
        return f"SELL signal for {ticker}: " + "; ".join(selected) + "."
    return f"HOLD signal for {ticker}: " + "; ".join(selected) + "."


def run_decision_engine(
    current_weights: dict[str, float],
    sectors: dict[str, str],
    forecasts: list[ForecastOutput],
    optimizer: OptimizerOutput,
    risk_payload: dict,
    sentiments: list[SentimentOutput],
    user_risk_level: int | None,
) -> DecisionBundle:
    """Deterministic BUY/SELL/HOLD rules.

    The LLM receives this output later for explanation only. It never controls
    the action, confidence, target weight, or reason codes.
    """
    forecast_map = {forecast.ticker: forecast for forecast in forecasts}
    sentiment_map = {sentiment.ticker: sentiment for sentiment in sentiments}
    risk_score = float(risk_payload["composite_risk_score"])
    inferred_level = int(risk_payload["risk_level"])
    allowed_risk = user_risk_limit(user_risk_level, inferred_level)
    risk_flags = risk_payload.get("risk_flags", [])
    sector_hhi = float(risk_payload["sector_hhi"])
    max_drawdown = float(risk_payload["max_drawdown"])

    recommendations: list[RuleRecommendation] = []

    for ticker, current_weight in current_weights.items():
        forecast = forecast_map[ticker]
        sentiment = sentiment_map.get(ticker)
        sentiment_score = sentiment.sentiment_score if sentiment else 0.0
        delta = float(optimizer.recommended_changes.get(ticker, 0.0))
        target_weight = float(optimizer.optimal_weights.get(ticker, current_weight))

        positive_return = forecast.expected_return_30d > 0.03
        negative_return = forecast.expected_return_30d < -0.02
        risk_acceptable = risk_score <= allowed_risk
        concentration_excessive = sector_hhi > 0.55 or current_weight > float(optimizer.constraints.get("max_weight_per_asset", 0.35))
        concentration_improves = abs(delta) > 0.01 and target_weight <= current_weight if concentration_excessive else delta > 0.01
        drawdown_risk = max_drawdown < -0.25
        model_confidence_low = forecast.model_confidence < 0.40
        sentiment_negative = sentiment_score < -0.35

        reason_codes: list[str] = []
        action: Action

        if (
            positive_return
            and risk_acceptable
            and delta > 0.015
            and not sentiment_negative
            and not model_confidence_low
        ):
            action = "BUY"
            reason_codes.extend([
                "positive_expected_return",
                "risk_acceptable_for_profile",
                "target_weight_increase",
                "sentiment_not_negative",
            ])
            if concentration_improves:
                reason_codes.append("concentration_improves")

        elif negative_return or delta < -0.025 or concentration_excessive or drawdown_risk or risk_score > allowed_risk + 10:
            action = "SELL"
            if negative_return:
                reason_codes.append("negative_expected_return")
            if delta < -0.025:
                reason_codes.append("target_weight_reduction")
            if concentration_excessive:
                reason_codes.append("concentration_excessive")
            if drawdown_risk:
                reason_codes.append("drawdown_risk")
            if risk_score > allowed_risk:
                reason_codes.append("risk_above_profile")
            if sentiment_negative:
                reason_codes.append("sentiment_negative")

        else:
            action = "HOLD"
            if model_confidence_low:
                reason_codes.append("low_model_confidence")
            if risk_acceptable:
                reason_codes.append("risk_acceptable_for_profile")
            if sentiment_negative:
                reason_codes.append("sentiment_negative")
            reason_codes.append("no_clear_improvement_signal")

        if not reason_codes:
            reason_codes = ["no_clear_improvement_signal"]

        recommendations.append(
            RuleRecommendation(
                ticker=ticker,
                action=action,
                confidence=_confidence(forecast.model_confidence, delta, action),
                rationale=_rationale(action, ticker, reason_codes),
                suggested_weight_delta=round(delta, 6),
                target_weight=round(target_weight, 6),
                reason_codes=reason_codes,
            )
        )

    total_abs_delta = sum(abs(rec.suggested_weight_delta) for rec in recommendations)
    action_counts = {"BUY": 0, "SELL": 0, "HOLD": 0}
    for rec in recommendations:
        action_counts[rec.action] += 1

    if risk_score > allowed_risk + 15:
        portfolio_action: PortfolioAction = "REVIEW"
        overall = (
            f"Portfolio risk score {risk_score:.1f}/100 is above the selected risk limit "
            f"({allowed_risk:.1f}/100). Review risk exposure before increasing any position."
        )
    elif total_abs_delta >= 0.06 or action_counts["BUY"] or action_counts["SELL"]:
        portfolio_action = "REBALANCE"
        overall = (
            f"Deterministic engine recommends rebalancing: {action_counts['BUY']} BUY, "
            f"{action_counts['SELL']} SELL, {action_counts['HOLD']} HOLD signals. "
            f"Main drivers: optimizer target weights, forecasted 30-day returns, and risk score {risk_score:.1f}/100."
        )
    else:
        portfolio_action = "HOLD"
        overall = (
            f"No major rebalance is required. Portfolio risk score is {risk_score:.1f}/100 and model signals do not justify large allocation changes."
        )

    if risk_flags:
        overall += " Active risk flags: " + "; ".join(risk_flags[:3]) + "."

    return DecisionBundle(
        portfolio_action=portfolio_action,
        overall_rationale=overall,
        recommendations=recommendations,
    )


def build_llm_payload(decision_bundle: DecisionBundle) -> dict:
    """Payload safe to send to an LLM explanation layer."""
    return {
        "portfolio_action": decision_bundle.portfolio_action,
        "overall_rationale": decision_bundle.overall_rationale,
        "recommendations": [
            {
                "ticker": rec.ticker,
                "model_decision": rec.action,
                "confidence": rec.confidence,
                "target_weight": rec.target_weight,
                "suggested_weight_delta": rec.suggested_weight_delta,
                "reason_codes": rec.reason_codes,
            }
            for rec in decision_bundle.recommendations
        ],
        "engine_version": decision_bundle.engine_version,
    }
