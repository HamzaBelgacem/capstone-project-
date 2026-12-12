from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    AnalysisRun,
    AuditLog,
    Holding,
    ModelForecast,
    NewsSentiment,
    Portfolio,
    Recommendation,
    RiskScoreRecord,
)


def persist_analysis(
    session: Session,
    *,
    request_payload: dict,
    risk_payload: dict,
    forecasts: list[dict],
    optimizer_payload: dict,
    sentiment_payload: list[dict],
    recommendations: list[dict],
    portfolio_action: str,
    overall_rationale: str,
    benchmark_ticker: str,
    user_risk_level: int | None,
    user_question: str,
    user_id: int | None = None,
    portfolio_id: int | None = None,
) -> int:
    """Persist a complete, auditable analysis run.

    Stores normalized relational rows and raw JSON payloads so model decisions
    can be reconstructed later by the history comparison UI.
    """
    if user_id is None:
        # Persistence is intentionally tied to authenticated users in the wired
        # phase. If auth is disabled for local tests, create a disabled run only
        # when the caller explicitly allows persistence without a user.
        raise ValueError("Cannot persist analysis without an authenticated user_id.")

    portfolio: Portfolio | None = None
    if portfolio_id is not None:
        portfolio = session.scalar(
            select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
        )
        if portfolio is None:
            raise ValueError("Portfolio not found for current user.")

    if portfolio is None:
        portfolio = Portfolio(name="Ad hoc analysis portfolio", risk_profile=user_risk_level, user_id=user_id)
        session.add(portfolio)
        session.flush()
        for holding in request_payload.get("portfolio", []):
            session.add(
                Holding(
                    portfolio_id=portfolio.id,
                    ticker=holding["ticker"],
                    weight=float(holding["weight"]),
                    sector=holding.get("sector", "Unknown"),
                )
            )
    else:
        # Keep saved portfolio holdings synchronized with the analysis payload.
        portfolio.risk_profile = user_risk_level or portfolio.risk_profile

    analysis = AnalysisRun(
        portfolio_id=portfolio.id,
        benchmark_ticker=benchmark_ticker,
        user_question=user_question,
        input_payload=request_payload,
        portfolio_snapshot={"holdings": request_payload.get("portfolio", [])},
        optimizer_payload=optimizer_payload,
        portfolio_action=portfolio_action,
        overall_rationale=overall_rationale,
        status="completed",
    )
    session.add(analysis)
    session.flush()

    session.add(
        RiskScoreRecord(
            analysis_run_id=analysis.id,
            composite_risk_score=float(risk_payload["composite_risk_score"]),
            risk_level=int(risk_payload["risk_level"]),
            metrics_json=risk_payload,
        )
    )

    for forecast in forecasts:
        session.add(
            ModelForecast(
                analysis_run_id=analysis.id,
                ticker=forecast["ticker"],
                model_name=forecast["model_name"],
                expected_return_30d=float(forecast["expected_return_30d"]),
                expected_volatility_30d=float(forecast["expected_volatility_30d"]),
                model_confidence=float(forecast["model_confidence"]),
                features_json=forecast.get("features", {}),
            )
        )

    for item in sentiment_payload:
        session.add(
            NewsSentiment(
                analysis_run_id=analysis.id,
                ticker=item["ticker"],
                sentiment_score=float(item["sentiment_score"]),
                sentiment_label=item["sentiment_label"],
                main_reason=item.get("main_reason", ""),
                source=item.get("source", "neutral_default"),
            )
        )

    for rec in recommendations:
        session.add(
            Recommendation(
                analysis_run_id=analysis.id,
                ticker=rec["ticker"],
                action=rec["action"],
                confidence=rec["confidence"],
                suggested_weight_delta=float(rec.get("suggested_weight_delta") or 0.0),
                target_weight=float(rec.get("target_weight") or 0.0),
                reason_codes=rec.get("reason_codes", []),
                rationale=rec.get("rationale", ""),
            )
        )

    session.add(
        AuditLog(
            analysis_run_id=analysis.id,
            event_type="analysis_completed",
            payload={
                "portfolio_action": portfolio_action,
                "overall_rationale": overall_rationale,
                "optimizer": optimizer_payload,
                "deterministic_recommendations": recommendations,
            },
        )
    )

    session.flush()
    return int(analysis.id)
