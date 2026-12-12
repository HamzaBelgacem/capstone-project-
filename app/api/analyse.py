from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder

from app.core.config import Settings, get_settings
from app.core.exceptions import MarketDataError
from app.core.security import get_current_user_for_analysis
from app.data.market_data import download_price_history, fetch_market_caps
from app.data.news_data import NewsDataClient
from app.database.models import User
from app.models.forecasting import run_forecasting_pipeline
from app.models.optimization import optimize_portfolio
from app.models.sentiment import run_sentiment_pipeline
from app.recommendations.decision_engine import run_decision_engine
from app.recommendations.llm_explainer import explain_decisions
from app.risk.metrics import compute_advanced_metrics
from app.risk.scoring import score_advanced_risk
from app.schemas import (
    AnalyseRequest,
    AnalyseResponse,
    AuditMetadata,
    ForecastResponse,
    OptimizerResponse,
    RecommendationItem,
    RiskComponentScore,
    RiskResponse,
    SentimentResponse,
)

log = logging.getLogger("testini.api.analyse")
router = APIRouter(prefix="/api", tags=["analysis"])


def _round_optional(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def _build_risk_response(metrics, composite) -> RiskResponse:
    return RiskResponse(
        annualised_return=round(metrics.annualised_return, 6),
        annualised_volatility=round(metrics.annualised_volatility, 6),
        sharpe_ratio=round(metrics.sharpe_ratio, 6),
        sortino_ratio=_round_optional(metrics.sortino_ratio),
        calmar_ratio=_round_optional(metrics.calmar_ratio),
        max_drawdown=round(metrics.max_drawdown, 6),
        value_at_risk_95=round(metrics.value_at_risk_95, 6),
        conditional_var_95=round(metrics.conditional_var_95, 6),
        beta_vs_benchmark=_round_optional(metrics.beta_vs_benchmark),
        alpha_vs_benchmark=_round_optional(metrics.alpha_vs_benchmark),
        tracking_error=_round_optional(metrics.tracking_error),
        position_hhi=round(metrics.position_hhi, 6),
        sector_hhi=round(metrics.sector_hhi, 6),
        correlation_risk=round(metrics.correlation_risk, 6),
        composite_risk_score=round(composite.composite_risk_score, 2),
        risk_level=composite.risk_level,
        risk_label=composite.risk_label,
        risk_flags=composite.risk_flags,
        components=RiskComponentScore(**composite.components),
        correlation_matrix=metrics.correlation_matrix,
    )


@router.post("/analyse", response_model=AnalyseResponse)
async def analyse_portfolio(
    req: AnalyseRequest,
    settings: Settings = Depends(get_settings),
    current_user: User | None = Depends(get_current_user_for_analysis),
) -> AnalyseResponse:
    """Full real-model pipeline.

    LLM is an explanation layer only. The BUY/SELL/HOLD actions come from
    deterministic rules operating on market data, forecasts, risk scores, and
    optimizer outputs.
    """
    warnings: list[str] = []

    try:
        portfolio = [item.model_dump() for item in req.portfolio]
        current_weights = {item.ticker: float(item.weight) for item in req.portfolio}

        market_data = download_price_history(
            portfolio=portfolio,
            period_days=req.period_days,
            benchmark_ticker=req.benchmark_ticker or settings.default_benchmark_ticker,
            min_observations=settings.min_price_observations,
        )

        forecasts = run_forecasting_pipeline(market_data.prices, market_data.sectors)
        metrics = compute_advanced_metrics(
            prices=market_data.prices,
            weights=current_weights,
            sectors=market_data.sectors,
            benchmark_prices=market_data.benchmark_prices,
            risk_free_rate=settings.default_risk_free_rate,
        )
        composite = score_advanced_risk(metrics)
        risk_response = _build_risk_response(metrics, composite)

        market_caps: dict[str, float] = {}
        if settings.enable_market_cap_priors:
            market_caps, market_cap_warnings = fetch_market_caps(
                market_data.tickers, alpha_vantage_key=settings.alpha_vantage_key
            )
            warnings.extend(market_cap_warnings)
        else:
            warnings.append("Market-cap priors disabled; optimizer used mean-variance fallback inputs.")

        optimizer = optimize_portfolio(
            prices=market_data.prices,
            current_weights=current_weights,
            forecasts=forecasts,
            risk_free_rate=settings.default_risk_free_rate,
            user_risk_level=req.user_risk_level,
            inferred_risk_level=composite.risk_level,
            market_caps=market_caps,
        )

        news_result = NewsDataClient(settings).fetch_company_news(market_data.tickers)
        warnings.extend(news_result.warnings)
        sentiment_result = run_sentiment_pipeline(news_result.items_by_ticker, settings)
        warnings.extend(sentiment_result.warnings)
        sentiments = sentiment_result.outputs

        decision_bundle = run_decision_engine(
            current_weights=current_weights,
            sectors=market_data.sectors,
            forecasts=forecasts,
            optimizer=optimizer,
            risk_payload=risk_response.model_dump(),
            sentiments=sentiments,
            user_risk_level=req.user_risk_level,
        )

        explanation = explain_decisions(decision_bundle, settings, req.user_question)
        decision_bundle = explanation.decision_bundle
        warnings.extend(explanation.warnings)

        response = AnalyseResponse(
            ok=True,
            risk=risk_response,
            forecasts=[ForecastResponse(**forecast.to_dict()) for forecast in forecasts],
            optimizer=OptimizerResponse(**optimizer.to_dict()),
            sentiment=[SentimentResponse(**sentiment.to_dict()) for sentiment in sentiments],
            recommendations=[
                RecommendationItem(**recommendation.to_dict())
                for recommendation in decision_bundle.recommendations
            ],
            portfolio_action=decision_bundle.portfolio_action,
            overall_rationale=decision_bundle.overall_rationale,
            llm_explanation=explanation.llm_explanation,
            audit=AuditMetadata(
                generated_at=datetime.now(timezone.utc),
                benchmark_ticker=market_data.benchmark_ticker,
                llm_model=explanation.llm_model,
                llm_used=explanation.llm_used,
                warnings=warnings,
            ),
        )

        if settings.enable_persistence and req.save_to_database and current_user is not None:
            try:
                from app.database.repository import persist_analysis
                from app.database.session import session_scope

                with session_scope() as session:
                    analysis_run_id = persist_analysis(
                        session,
                        request_payload=jsonable_encoder(req),
                        risk_payload=jsonable_encoder(response.risk),
                        forecasts=jsonable_encoder(response.forecasts),
                        optimizer_payload=jsonable_encoder(response.optimizer),
                        sentiment_payload=jsonable_encoder(response.sentiment),
                        recommendations=jsonable_encoder(response.recommendations),
                        portfolio_action=response.portfolio_action,
                        overall_rationale=response.overall_rationale,
                        benchmark_ticker=market_data.benchmark_ticker,
                        user_risk_level=req.user_risk_level,
                        user_question=req.user_question,
                        user_id=current_user.id,
                        portfolio_id=req.portfolio_id,
                    )
                    response.audit.analysis_run_id = analysis_run_id
                    response.audit.persisted = True
            except Exception as exc:  # pragma: no cover - DB errors vary
                log.exception("Failed to persist analysis")
                response.audit.warnings.append(f"Persistence failed: {exc}")

        return response

    except MarketDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - unexpected failures
        log.exception("Unexpected analysis failure")
        raise HTTPException(status_code=500, detail=f"Unexpected analysis failure: {exc}") from exc
