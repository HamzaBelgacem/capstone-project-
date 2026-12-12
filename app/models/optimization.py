from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from app.models.forecasting import ForecastOutput

TRADING_DAYS = 252


@dataclass(slots=True)
class OptimizerOutput:
    method: str
    current_weights: dict[str, float]
    optimal_weights: dict[str, float]
    recommended_changes: dict[str, float]
    expected_return_annual: float | None
    expected_volatility_annual: float | None
    expected_sharpe: float | None
    alternatives: dict[str, dict[str, float]]
    constraints: dict[str, float | str | int]

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize(weights: np.ndarray) -> np.ndarray:
    weights = np.clip(np.asarray(weights, dtype=float), 0, None)
    total = weights.sum()
    if total <= 1e-12:
        return np.ones_like(weights) / len(weights)
    return weights / total


def _portfolio_stats(
    weights: np.ndarray,
    expected_returns_annual: np.ndarray,
    covariance_annual: np.ndarray,
    risk_free_rate: float,
) -> tuple[float, float, float]:
    weights = _normalize(weights)
    expected_return = float(np.dot(weights, expected_returns_annual))
    variance = float(weights.T @ covariance_annual @ weights)
    volatility = math.sqrt(max(variance, 0.0))
    sharpe = (expected_return - risk_free_rate) / volatility if volatility > 1e-12 else 0.0
    return expected_return, volatility, float(sharpe)


def _max_weight_for_risk(user_risk_level: int | None, inferred_risk_level: int) -> float:
    level = user_risk_level or inferred_risk_level
    return {1: 0.25, 2: 0.30, 3: 0.35, 4: 0.45, 5: 0.60}.get(level, 0.35)


def _optimize(objective, n: int, max_weight: float) -> np.ndarray | None:
    bounds = tuple((0.0, max_weight) for _ in range(n))
    constraints = ({"type": "eq", "fun": lambda w: np.sum(w) - 1.0},)
    x0 = np.ones(n) / n
    result = minimize(objective, x0=x0, method="SLSQP", bounds=bounds, constraints=constraints)
    if not result.success:
        return None
    return _normalize(result.x)


def _inverse_volatility_weights(asset_returns: pd.DataFrame, max_weight: float) -> np.ndarray:
    vols = asset_returns.std(ddof=1).replace(0, np.nan)
    inv_vol = (1 / vols).replace([np.inf, -np.inf], np.nan).fillna(0.0).values
    if inv_vol.sum() <= 1e-12:
        weights = np.ones(asset_returns.shape[1]) / asset_returns.shape[1]
    else:
        weights = inv_vol / inv_vol.sum()
    return _cap_and_redistribute(weights, max_weight)


def _cap_and_redistribute(weights: np.ndarray, max_weight: float) -> np.ndarray:
    weights = _normalize(weights)
    for _ in range(20):
        over = weights > max_weight
        if not over.any():
            break
        excess = float((weights[over] - max_weight).sum())
        weights[over] = max_weight
        under = ~over
        if not under.any() or excess <= 1e-12:
            break
        weights[under] += excess * weights[under] / weights[under].sum()
    return _normalize(np.minimum(weights, max_weight))


def _forecast_to_annual_return(forecast_return_30d: float) -> float:
    forecast_return_30d = max(-0.80, min(1.50, forecast_return_30d))
    try:
        return float((1 + forecast_return_30d) ** (TRADING_DAYS / 30) - 1)
    except Exception:
        return 0.0


def _forecast_historical_shrinkage(
    historical_returns_annual: np.ndarray,
    forecast_returns_annual: np.ndarray,
    confidence: np.ndarray,
) -> np.ndarray:
    confidence = np.clip(confidence, 0.10, 0.90)
    return (1 - confidence) * historical_returns_annual + confidence * forecast_returns_annual


def _black_litterman_posterior_returns(
    covariance_annual: np.ndarray,
    market_caps: dict[str, float],
    tickers: list[str],
    forecast_returns_annual: np.ndarray,
    confidence: np.ndarray,
    risk_free_rate: float,
    tau: float = 0.05,
) -> tuple[np.ndarray | None, dict[str, float] | None, str]:
    """Full Black-Litterman posterior using market-cap priors and model views.

    Market-cap weights provide the equilibrium prior. Each ticker forecast is an
    absolute view (P = identity, Q = forecast annual return), with uncertainty
    scaled inversely by model confidence.
    """
    if not market_caps or any(ticker not in market_caps or market_caps[ticker] <= 0 for ticker in tickers):
        return None, None, "fallback_mean_variance_missing_market_caps"

    caps = np.array([float(market_caps[ticker]) for ticker in tickers], dtype=float)
    market_weights = _normalize(caps)

    market_return = float(np.dot(market_weights, forecast_returns_annual))
    market_variance = float(market_weights.T @ covariance_annual @ market_weights)
    risk_aversion = (market_return - risk_free_rate) / market_variance if market_variance > 1e-12 else 2.5
    risk_aversion = float(np.clip(risk_aversion, 1.0, 8.0))

    # Implied equilibrium excess returns: Pi = delta * Sigma * w_market.
    pi = risk_aversion * covariance_annual @ market_weights

    n = len(tickers)
    p = np.eye(n)
    q = forecast_returns_annual
    tau_sigma = tau * covariance_annual
    confidence = np.clip(confidence, 0.05, 0.95)

    view_variance = np.diag(p @ tau_sigma @ p.T).copy()
    view_variance = np.maximum(view_variance, 1e-8)
    # Higher confidence -> lower omega; lower confidence -> more uncertainty.
    omega_diag = view_variance * (1 - confidence) / confidence
    omega = np.diag(np.maximum(omega_diag, 1e-8))

    try:
        inv_tau_sigma = np.linalg.pinv(tau_sigma)
        inv_omega = np.linalg.pinv(omega)
        middle = np.linalg.pinv(inv_tau_sigma + p.T @ inv_omega @ p)
        posterior = middle @ (inv_tau_sigma @ pi + p.T @ inv_omega @ q)
        if not np.isfinite(posterior).all():
            return None, None, "fallback_mean_variance_black_litterman_non_finite"
        priors = {ticker: round(float(weight), 6) for ticker, weight in zip(tickers, market_weights)}
        return posterior, priors, "black_litterman_market_cap_priors"
    except Exception:
        return None, None, "fallback_mean_variance_black_litterman_error"


def optimize_portfolio(
    prices: pd.DataFrame,
    current_weights: dict[str, float],
    forecasts: list[ForecastOutput],
    risk_free_rate: float = 0.04,
    user_risk_level: int | None = None,
    inferred_risk_level: int = 3,
    market_caps: dict[str, float] | None = None,
) -> OptimizerOutput:
    tickers = list(prices.columns)
    n = len(tickers)
    current = np.array([current_weights[ticker] for ticker in tickers], dtype=float)
    current = _normalize(current)

    asset_returns = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna(how="any")
    covariance_annual = asset_returns.cov().values * TRADING_DAYS
    historical_returns_annual = ((1 + asset_returns.mean()).values ** TRADING_DAYS) - 1

    forecast_map = {forecast.ticker: forecast for forecast in forecasts}
    forecast_returns_annual = np.array(
        [_forecast_to_annual_return(forecast_map[ticker].expected_return_30d) for ticker in tickers],
        dtype=float,
    )
    confidence = np.array([forecast_map[ticker].model_confidence for ticker in tickers], dtype=float)

    posterior, market_weight_priors, bl_status = _black_litterman_posterior_returns(
        covariance_annual=covariance_annual,
        market_caps=market_caps or {},
        tickers=tickers,
        forecast_returns_annual=forecast_returns_annual,
        confidence=confidence,
        risk_free_rate=risk_free_rate,
    )

    if posterior is not None:
        expected_returns_annual = posterior
        return_source = "black_litterman_posterior"
    else:
        expected_returns_annual = _forecast_historical_shrinkage(
            historical_returns_annual, forecast_returns_annual, confidence
        )
        return_source = "forecast_historical_shrinkage"

    expected_returns_annual = np.clip(expected_returns_annual, -0.60, 0.80)
    max_weight = _max_weight_for_risk(user_risk_level, inferred_risk_level)

    def min_vol_objective(w: np.ndarray) -> float:
        return _portfolio_stats(w, expected_returns_annual, covariance_annual, risk_free_rate)[1]

    def neg_sharpe_objective(w: np.ndarray) -> float:
        return -_portfolio_stats(w, expected_returns_annual, covariance_annual, risk_free_rate)[2]

    def mean_variance_objective(w: np.ndarray) -> float:
        expected_return, volatility, _ = _portfolio_stats(w, expected_returns_annual, covariance_annual, risk_free_rate)
        level = user_risk_level or inferred_risk_level
        risk_aversion = {1: 8.0, 2: 6.0, 3: 4.0, 4: 2.5, 5: 1.5}.get(level, 4.0)
        return risk_aversion * (volatility**2) - expected_return

    candidates: dict[str, np.ndarray] = {}
    min_vol = _optimize(min_vol_objective, n, max_weight)
    max_sharpe = _optimize(neg_sharpe_objective, n, max_weight)
    mean_variance = _optimize(mean_variance_objective, n, max_weight)

    if min_vol is not None:
        candidates["minimum_volatility"] = min_vol
    if max_sharpe is not None:
        candidates["maximum_sharpe"] = max_sharpe
    if mean_variance is not None:
        candidates["mean_variance"] = mean_variance
    candidates["risk_parity_inverse_volatility"] = _inverse_volatility_weights(asset_returns, max_weight)

    if posterior is not None and "maximum_sharpe" in candidates:
        selected_method = "black_litterman_maximum_sharpe"
        selected = candidates["maximum_sharpe"]
    elif "maximum_sharpe" in candidates:
        selected_method = "maximum_sharpe"
        selected = candidates["maximum_sharpe"]
    elif "mean_variance" in candidates:
        selected_method = "mean_variance"
        selected = candidates["mean_variance"]
    else:
        selected_method = next(iter(candidates))
        selected = candidates[selected_method]

    selected = _cap_and_redistribute(selected, max_weight)

    expected_return, volatility, sharpe = _portfolio_stats(
        selected, expected_returns_annual, covariance_annual, risk_free_rate
    )

    optimal_weights = {ticker: round(float(weight), 6) for ticker, weight in zip(tickers, selected)}
    current_weights_out = {ticker: round(float(weight), 6) for ticker, weight in zip(tickers, current)}
    changes = {
        ticker: round(optimal_weights[ticker] - current_weights_out[ticker], 6)
        for ticker in tickers
    }

    alternatives = {
        method: {ticker: round(float(weight), 6) for ticker, weight in zip(tickers, weights)}
        for method, weights in candidates.items()
    }
    if posterior is not None and "maximum_sharpe" in alternatives:
        alternatives["black_litterman_maximum_sharpe"] = alternatives["maximum_sharpe"]
    if market_weight_priors is not None:
        alternatives["market_cap_prior_weights"] = market_weight_priors

    return OptimizerOutput(
        method=selected_method,
        current_weights=current_weights_out,
        optimal_weights=optimal_weights,
        recommended_changes=changes,
        expected_return_annual=round(expected_return, 6),
        expected_volatility_annual=round(volatility, 6),
        expected_sharpe=round(sharpe, 6),
        alternatives=alternatives,
        constraints={
            "long_only": 1,
            "sum_weights": 1,
            "max_weight_per_asset": round(max_weight, 4),
            "risk_profile_level": user_risk_level or inferred_risk_level,
            "black_litterman_status": bl_status,
            "expected_return_source": return_source,
        },
    )
