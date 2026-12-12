from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.database.models import AnalysisRun, User
from app.database.session import get_db
from app.schemas import (
    HistoryCompareResponse,
    HistoryRunDetail,
    HistoryRunsResponse,
    HistoryRunSummary,
    MetricDelta,
    RecommendationSummary,
)

router = APIRouter(prefix="/api/history", tags=["history"])


def _query_user_run(db: Session, user_id: int, run_id: int) -> AnalysisRun | None:
    return db.scalar(
        select(AnalysisRun)
        .options(
            selectinload(AnalysisRun.portfolio),
            selectinload(AnalysisRun.risk_scores),
            selectinload(AnalysisRun.model_forecasts),
            selectinload(AnalysisRun.recommendations),
            selectinload(AnalysisRun.news_sentiment),
            selectinload(AnalysisRun.audit_logs),
        )
        .where(AnalysisRun.id == run_id)
        .join(AnalysisRun.portfolio)
        .where(AnalysisRun.portfolio.has(user_id=user_id))
    )


def _recommendation_summary(run: AnalysisRun) -> RecommendationSummary:
    summary = {"BUY": 0, "SELL": 0, "HOLD": 0}
    for rec in run.recommendations:
        if rec.action in summary:
            summary[rec.action] += 1
    return RecommendationSummary(**summary)


def _run_summary(run: AnalysisRun) -> HistoryRunSummary:
    risk = run.risk_scores[0] if run.risk_scores else None
    return HistoryRunSummary(
        id=run.id,
        portfolio_id=run.portfolio_id,
        portfolio_name=run.portfolio.name if run.portfolio else "Unknown Portfolio",
        created_at=run.created_at,
        benchmark_ticker=run.benchmark_ticker,
        composite_risk_score=float(risk.composite_risk_score) if risk else None,
        risk_level=int(risk.risk_level) if risk else None,
        portfolio_action=run.portfolio_action,
        recommendation_summary=_recommendation_summary(run),
    )


def _run_detail(run: AnalysisRun) -> HistoryRunDetail:
    risk = run.risk_scores[0] if run.risk_scores else None
    return HistoryRunDetail(
        id=run.id,
        portfolio_id=run.portfolio_id,
        portfolio_name=run.portfolio.name if run.portfolio else "Unknown Portfolio",
        created_at=run.created_at,
        benchmark_ticker=run.benchmark_ticker,
        portfolio_snapshot=run.portfolio_snapshot or {},
        input_payload=run.input_payload or {},
        risk=risk.metrics_json if risk else None,
        forecasts=[
            {
                "ticker": f.ticker,
                "model_name": f.model_name,
                "expected_return_30d": f.expected_return_30d,
                "expected_volatility_30d": f.expected_volatility_30d,
                "model_confidence": f.model_confidence,
                "features": f.features_json,
            }
            for f in run.model_forecasts
        ],
        optimizer=run.optimizer_payload or {},
        sentiment=[
            {
                "ticker": s.ticker,
                "sentiment_score": s.sentiment_score,
                "sentiment_label": s.sentiment_label,
                "main_reason": s.main_reason,
                "source": s.source,
            }
            for s in run.news_sentiment
        ],
        recommendations=[
            {
                "ticker": r.ticker,
                "action": r.action,
                "confidence": r.confidence,
                "suggested_weight_delta": r.suggested_weight_delta,
                "target_weight": r.target_weight,
                "reason_codes": r.reason_codes,
                "rationale": r.rationale,
            }
            for r in run.recommendations
        ],
        portfolio_action=run.portfolio_action,
        overall_rationale=run.overall_rationale,
        audit_logs=[{"event_type": log.event_type, "payload": log.payload, "created_at": str(log.created_at)} for log in run.audit_logs],
    )


def _metric_delta(name: str, a: float | int | str | None, b: float | int | str | None) -> MetricDelta:
    delta = None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        delta = float(b) - float(a)
    return MetricDelta(metric=name, run_a=a, run_b=b, delta=delta)


@router.get("/runs", response_model=HistoryRunsResponse)
def list_history_runs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> HistoryRunsResponse:
    runs = db.scalars(
        select(AnalysisRun)
        .options(
            selectinload(AnalysisRun.portfolio),
            selectinload(AnalysisRun.risk_scores),
            selectinload(AnalysisRun.recommendations),
        )
        .join(AnalysisRun.portfolio)
        .where(AnalysisRun.portfolio.has(user_id=current_user.id))
        .order_by(AnalysisRun.created_at.desc())
    ).all()
    return HistoryRunsResponse(items=[_run_summary(run) for run in runs])


@router.get("/runs/{run_id}", response_model=HistoryRunDetail)
def get_history_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> HistoryRunDetail:
    run = _query_user_run(db, current_user.id, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Analysis run not found")
    return _run_detail(run)


@router.get("/compare", response_model=HistoryCompareResponse)
def compare_history_runs(
    run_a: int = Query(...),
    run_b: int = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> HistoryCompareResponse:
    first = _query_user_run(db, current_user.id, run_a)
    second = _query_user_run(db, current_user.id, run_b)
    if first is None or second is None:
        raise HTTPException(status_code=404, detail="One or both analysis runs were not found")

    first_detail = _run_detail(first)
    second_detail = _run_detail(second)
    first_risk = first_detail.risk or {}
    second_risk = second_detail.risk or {}

    deltas = [
        _metric_delta("composite_risk_score", first_risk.get("composite_risk_score"), second_risk.get("composite_risk_score")),
        _metric_delta("risk_level", first_risk.get("risk_level"), second_risk.get("risk_level")),
        _metric_delta("annualised_volatility", first_risk.get("annualised_volatility"), second_risk.get("annualised_volatility")),
        _metric_delta("sharpe_ratio", first_risk.get("sharpe_ratio"), second_risk.get("sharpe_ratio")),
        _metric_delta("value_at_risk_95", first_risk.get("value_at_risk_95"), second_risk.get("value_at_risk_95")),
        _metric_delta("max_drawdown", first_risk.get("max_drawdown"), second_risk.get("max_drawdown")),
    ]

    return HistoryCompareResponse(run_a=first_detail, run_b=second_detail, deltas=deltas)
