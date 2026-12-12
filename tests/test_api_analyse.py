from __future__ import annotations

import pytest

from app.core.exceptions import MarketDataError


PAYLOAD = {
    "portfolio": [
        {"ticker": "AAPL", "weight": 0.40, "sector": "Technology"},
        {"ticker": "MSFT", "weight": 0.30, "sector": "Technology"},
        {"ticker": "BND", "weight": 0.30, "sector": "Fixed Income"},
    ],
    "user_question": "Should I rebalance?",
    "user_risk_level": 3,
    "period_days": 365,
    "benchmark_ticker": "SPY",
    "save_to_database": False,
}


def test_analyse_happy_path(client, monkeypatch, synthetic_market_data):
    monkeypatch.setattr("app.api.analyse.download_price_history", synthetic_market_data)
    res = client.post("/api/analyse", json=PAYLOAD)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["ok"] is True
    assert len(data["forecasts"]) == 3
    assert len(data["recommendations"]) == 3
    assert data["audit"]["llm_used"] is False
    assert "composite_risk_score" in data["risk"]
    assert data["portfolio_action"] in {"REBALANCE", "HOLD", "REVIEW"}


def test_invalid_ticker_rejected_before_market_data(client):
    bad = PAYLOAD | {"portfolio": [{"ticker": "###", "weight": 1.0, "sector": "Unknown"}]}
    res = client.post("/api/analyse", json=bad)
    assert res.status_code == 422


def test_empty_market_data_returns_structured_error(client, monkeypatch):
    def raise_empty(*args, **kwargs):
        raise MarketDataError("No usable price history for ticker(s): FAKE")

    monkeypatch.setattr("app.api.analyse.download_price_history", raise_empty)
    res = client.post("/api/analyse", json=PAYLOAD)
    assert res.status_code == 422
    assert "No usable price history" in res.json()["detail"]


def test_groq_failure_does_not_change_deterministic_decisions(client, monkeypatch, synthetic_market_data):
    monkeypatch.setattr("app.api.analyse.download_price_history", synthetic_market_data)

    def fake_explainer(decision_bundle, settings, user_question):
        from app.recommendations.llm_explainer import ExplanationResult
        return ExplanationResult(
            decision_bundle=decision_bundle,
            llm_explanation=None,
            llm_used=False,
            llm_model=None,
            warnings=["Groq explanation failed; deterministic explanations returned."],
        )

    monkeypatch.setattr("app.api.analyse.explain_decisions", fake_explainer)
    res = client.post("/api/analyse", json=PAYLOAD)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["audit"]["llm_used"] is False
    assert any("Groq explanation failed" in w for w in data["audit"]["warnings"])
    assert all(item["action"] in {"BUY", "SELL", "HOLD"} for item in data["recommendations"])
