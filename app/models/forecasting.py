from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

TRADING_DAYS = 252


@dataclass(slots=True)
class ForecastOutput:
    ticker: str
    model_name: str
    expected_return_30d: float
    expected_volatility_30d: float
    model_confidence: float
    features: dict[str, float | str | None]

    def to_dict(self) -> dict:
        return asdict(self)


def _safe_float(value: float | int | np.number | None) -> float | None:
    if value is None:
        return None
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        return None
    return value


def _rsi(prices: pd.Series, window: int = 14) -> float | None:
    delta = prices.diff()
    gain = delta.clip(lower=0).rolling(window).mean()
    loss = (-delta.clip(upper=0)).rolling(window).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return _safe_float(rsi.iloc[-1])


def _macd(prices: pd.Series) -> float | None:
    ema_12 = prices.ewm(span=12, adjust=False).mean()
    ema_26 = prices.ewm(span=26, adjust=False).mean()
    return _safe_float((ema_12 - ema_26).iloc[-1] / prices.iloc[-1])


def _max_drawdown_from_prices(prices: pd.Series) -> float:
    cumulative = prices / prices.iloc[0]
    rolling_max = cumulative.cummax()
    drawdown = (cumulative - rolling_max) / rolling_max
    return float(drawdown.min())


def _linear_log_price_forecast(prices: pd.Series, horizon_days: int = 30) -> tuple[float, float]:
    """Numpy-only regression baseline: log(price) ~ time.

    Returns expected horizon return and R². This avoids making the core app
    dependent on scikit-learn while still using a real statistical model.
    """
    clean = prices.dropna().tail(180)
    if len(clean) < 30:
        return 0.0, 0.0

    y = np.log(clean.values.astype(float))
    x = np.arange(len(y), dtype=float)
    slope, intercept = np.polyfit(x, y, deg=1)
    fitted = slope * x + intercept
    ss_res = float(np.sum((y - fitted) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0
    forecast_return = float(np.exp(slope * horizon_days) - 1)
    return forecast_return, max(0.0, min(1.0, r2))


def _agreement_score(values: list[float]) -> float:
    if len(values) < 2:
        return 0.5
    spread = float(np.std(values))
    # A 10pp dispersion over 30 days should strongly reduce confidence.
    return max(0.0, min(1.0, 1 - spread / 0.10))


def build_features(prices: pd.Series, sector: str) -> dict[str, float | str | None]:
    returns = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    latest = float(prices.iloc[-1])

    features: dict[str, float | str | None] = {
        "daily_return": _safe_float(returns.iloc[-1]) if not returns.empty else 0.0,
        "rolling_7d_return": _safe_float(prices.pct_change(7).iloc[-1]),
        "rolling_30d_return": _safe_float(prices.pct_change(30).iloc[-1]),
        "rolling_90d_return": _safe_float(prices.pct_change(90).iloc[-1]),
        "volatility_30d": _safe_float(returns.tail(30).std(ddof=1) * math.sqrt(TRADING_DAYS)),
        "volatility_90d": _safe_float(returns.tail(90).std(ddof=1) * math.sqrt(TRADING_DAYS)),
        "moving_average_20": _safe_float(prices.rolling(20).mean().iloc[-1] / latest - 1),
        "moving_average_50": _safe_float(prices.rolling(50).mean().iloc[-1] / latest - 1),
        "moving_average_200": _safe_float(prices.rolling(200).mean().iloc[-1] / latest - 1),
        "RSI": _rsi(prices),
        "MACD": _macd(prices),
        "volume_change": None,
        "drawdown": _max_drawdown_from_prices(prices),
        "sector": sector,
    }
    return features


def forecast_one_ticker(prices: pd.Series, ticker: str, sector: str) -> ForecastOutput:
    prices = prices.dropna().astype(float)
    returns = prices.pct_change().dropna()
    if len(prices) < 90 or len(returns) < 60:
        raise ValueError(f"Not enough data to forecast {ticker}. Need at least 90 observations.")

    ma_return_30d = float(returns.tail(30).mean() * 30)
    ema_return_30d = float(returns.ewm(span=30, adjust=False).mean().iloc[-1] * 30)
    linear_return_30d, regression_r2 = _linear_log_price_forecast(prices, horizon_days=30)

    # Ensemble baseline: robust simple models before adding LSTM/transformers.
    expected_return_30d = float(
        0.30 * ma_return_30d + 0.30 * ema_return_30d + 0.40 * linear_return_30d
    )
    # Keep extreme one-month predictions under control for retail advisory UX.
    expected_return_30d = max(-0.35, min(0.35, expected_return_30d))

    expected_volatility_30d = float(returns.tail(90).std(ddof=1) * math.sqrt(30))
    agreement = _agreement_score([ma_return_30d, ema_return_30d, linear_return_30d])
    sample_score = min(1.0, len(returns) / 252)
    volatility_penalty = max(0.0, min(1.0, 1 - expected_volatility_30d / 0.30))
    confidence = float(0.35 * sample_score + 0.30 * agreement + 0.20 * regression_r2 + 0.15 * volatility_penalty)
    confidence = round(max(0.0, min(1.0, confidence)), 4)

    features = build_features(prices, sector)
    features.update(
        {
            "baseline_moving_average_return_30d": round(ma_return_30d, 6),
            "baseline_ema_return_30d": round(ema_return_30d, 6),
            "baseline_linear_regression_return_30d": round(linear_return_30d, 6),
            "linear_regression_r2": round(regression_r2, 6),
        }
    )

    return ForecastOutput(
        ticker=ticker,
        model_name="ma_ema_linear_regression_ensemble_v1",
        expected_return_30d=round(expected_return_30d, 6),
        expected_volatility_30d=round(expected_volatility_30d, 6),
        model_confidence=confidence,
        features=features,
    )


def run_forecasting_pipeline(prices: pd.DataFrame, sectors: dict[str, str]) -> list[ForecastOutput]:
    outputs: list[ForecastOutput] = []
    for ticker in prices.columns:
        outputs.append(forecast_one_ticker(prices[ticker], ticker, sectors.get(ticker, "Unknown")))
    return outputs
