from __future__ import annotations

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.data.market_data import MarketDataBundle
from app.main import app


@pytest.fixture
def client(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    settings.enable_persistence = False
    settings.groq_api_key = None
    settings.auth_required = False
    settings.enable_market_cap_priors = False
    settings.enable_sentiment = True
    settings.newsapi_key = None
    settings.alpha_vantage_key = None
    settings.finnhub_key = None
    return TestClient(app)


@pytest.fixture
def synthetic_market_data():
    def _factory(portfolio, period_days=365, benchmark_ticker="SPY", min_observations=90):
        tickers = [item["ticker"] for item in portfolio]
        idx = pd.bdate_range("2024-01-01", periods=max(period_days, 365))
        rng = np.random.default_rng(7)
        data = {}
        for i, ticker in enumerate(tickers):
            drift = 0.0002 + i * 0.00005
            vol = 0.01 + i * 0.001
            returns = rng.normal(drift, vol, len(idx))
            data[ticker] = 100 * np.cumprod(1 + returns)
        benchmark_returns = rng.normal(0.0002, 0.009, len(idx))
        prices = pd.DataFrame(data, index=idx)
        benchmark = pd.Series(100 * np.cumprod(1 + benchmark_returns), index=idx, name=benchmark_ticker)
        sectors = {item["ticker"]: item.get("sector", "Unknown") for item in portfolio}
        return MarketDataBundle(prices=prices, benchmark_prices=benchmark, sectors=sectors, benchmark_ticker=benchmark_ticker)
    return _factory
