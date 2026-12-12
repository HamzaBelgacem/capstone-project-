from __future__ import annotations

from app.models.forecasting import ForecastOutput
from app.models.optimization import OptimizerOutput
from app.models.sentiment import SentimentOutput
from app.recommendations.decision_engine import run_decision_engine


def test_llm_independent_decision_engine_outputs_actions():
    forecasts = [
        ForecastOutput("AAPL", "test", 0.08, 0.08, 0.80, {}),
        ForecastOutput("BND", "test", 0.00, 0.02, 0.60, {}),
    ]
    optimizer = OptimizerOutput(
        method="maximum_sharpe",
        current_weights={"AAPL": 0.40, "BND": 0.60},
        optimal_weights={"AAPL": 0.50, "BND": 0.50},
        recommended_changes={"AAPL": 0.10, "BND": -0.10},
        expected_return_annual=0.08,
        expected_volatility_annual=0.12,
        expected_sharpe=0.33,
        alternatives={},
        constraints={"max_weight_per_asset": 0.60},
    )
    risk = {
        "composite_risk_score": 35.0,
        "risk_level": 2,
        "risk_flags": [],
        "sector_hhi": 0.10,
        "max_drawdown": -0.10,
    }
    sentiments = [
        SentimentOutput("AAPL", 0.0, "neutral", "test"),
        SentimentOutput("BND", 0.0, "neutral", "test"),
    ]
    bundle = run_decision_engine(
        current_weights={"AAPL": 0.40, "BND": 0.60},
        sectors={"AAPL": "Technology", "BND": "Fixed Income"},
        forecasts=forecasts,
        optimizer=optimizer,
        risk_payload=risk,
        sentiments=sentiments,
        user_risk_level=3,
    )
    actions = {rec.ticker: rec.action for rec in bundle.recommendations}
    assert actions["AAPL"] == "BUY"
    assert actions["BND"] in {"SELL", "HOLD"}
