from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

TRADING_DAYS = 252


@dataclass(slots=True)
class AdvancedRiskMetrics:
    annualised_return: float
    annualised_volatility: float
    sharpe_ratio: float
    sortino_ratio: float | None
    calmar_ratio: float | None
    max_drawdown: float
    value_at_risk_95: float
    conditional_var_95: float
    beta_vs_benchmark: float | None
    alpha_vs_benchmark: float | None
    tracking_error: float | None
    position_hhi: float
    sector_hhi: float
    correlation_risk: float
    correlation_matrix: dict[str, dict[str, float]]

    def to_dict(self) -> dict:
        return asdict(self)


def price_returns(prices: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    returns = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    return returns


def portfolio_returns(asset_returns: pd.DataFrame, weights: np.ndarray) -> pd.Series:
    aligned = asset_returns.dropna(how="any")
    weighted = aligned.mul(weights, axis=1)
    return weighted.sum(axis=1)


def annualised_return(returns: pd.Series, trading_days: int = TRADING_DAYS) -> float:
    if returns.empty:
        return 0.0
    cumulative = float((1 + returns).prod())
    periods = len(returns)
    if periods == 0 or cumulative <= 0:
        return 0.0
    return float(cumulative ** (trading_days / periods) - 1)


def annualised_volatility(returns: pd.Series, trading_days: int = TRADING_DAYS) -> float:
    if len(returns) < 2:
        return 0.0
    vol = float(returns.std(ddof=1) * math.sqrt(trading_days))
    return 0.0 if abs(vol) < 1e-12 else vol


def sharpe_ratio(returns: pd.Series, risk_free_rate: float = 0.04) -> float:
    vol = annualised_volatility(returns)
    if vol <= 1e-12:
        return 0.0
    return float((annualised_return(returns) - risk_free_rate) / vol)


def downside_deviation(returns: pd.Series, target_return_daily: float = 0.0) -> float:
    downside = returns[returns < target_return_daily] - target_return_daily
    if len(downside) < 2:
        return 0.0
    return float(downside.std(ddof=1) * math.sqrt(TRADING_DAYS))


def sortino_ratio(returns: pd.Series, risk_free_rate: float = 0.04) -> float | None:
    downside = downside_deviation(returns, risk_free_rate / TRADING_DAYS)
    if downside <= 1e-12:
        return None
    return float((annualised_return(returns) - risk_free_rate) / downside)


def max_drawdown(returns: pd.Series) -> float:
    if returns.empty:
        return 0.0
    cumulative = (1 + returns).cumprod()
    rolling_max = cumulative.cummax()
    drawdowns = (cumulative - rolling_max) / rolling_max
    return float(drawdowns.min())


def calmar_ratio(returns: pd.Series) -> float | None:
    dd = abs(max_drawdown(returns))
    if dd <= 1e-12:
        return None
    return float(annualised_return(returns) / dd)


def value_at_risk(returns: pd.Series, confidence: float = 0.95) -> float:
    if returns.empty:
        return 0.0
    return float(np.quantile(returns.dropna(), 1 - confidence))


def conditional_value_at_risk(returns: pd.Series, confidence: float = 0.95) -> float:
    if returns.empty:
        return 0.0
    var = value_at_risk(returns, confidence)
    tail = returns[returns <= var]
    if tail.empty:
        return var
    return float(tail.mean())


def beta_alpha_vs_benchmark(
    returns: pd.Series,
    benchmark_returns: pd.Series,
    risk_free_rate: float = 0.04,
) -> tuple[float | None, float | None]:
    aligned = pd.concat([returns, benchmark_returns], axis=1).dropna()
    if aligned.shape[0] < 30:
        return None, None
    port = aligned.iloc[:, 0]
    bench = aligned.iloc[:, 1]
    bench_var = float(bench.var(ddof=1))
    if bench_var <= 1e-12:
        return None, None
    cov = float(np.cov(port, bench, ddof=1)[0, 1])
    beta = cov / bench_var
    alpha = (annualised_return(port) - risk_free_rate) - beta * (annualised_return(bench) - risk_free_rate)
    return float(beta), float(alpha)


def tracking_error(returns: pd.Series, benchmark_returns: pd.Series) -> float | None:
    aligned = pd.concat([returns, benchmark_returns], axis=1).dropna()
    if aligned.shape[0] < 2:
        return None
    active_returns = aligned.iloc[:, 0] - aligned.iloc[:, 1]
    return float(active_returns.std(ddof=1) * math.sqrt(TRADING_DAYS))


def herfindahl_hirschman_index(weights: np.ndarray) -> float:
    weights = np.asarray(weights, dtype=float)
    if len(weights) == 0:
        return 0.0
    if len(weights) == 1:
        return 1.0
    weights = weights / weights.sum()
    raw_hhi = float(np.sum(weights**2))
    min_hhi = 1.0 / len(weights)
    return float((raw_hhi - min_hhi) / (1 - min_hhi))


def sector_hhi(weights: dict[str, float], sectors: dict[str, str]) -> float:
    totals: dict[str, float] = {}
    for ticker, weight in weights.items():
        sector = sectors.get(ticker, "Unknown") or "Unknown"
        totals[sector] = totals.get(sector, 0.0) + float(weight)
    sector_weights = np.array(list(totals.values()), dtype=float)
    return herfindahl_hirschman_index(sector_weights)


def weighted_correlation_risk(asset_returns: pd.DataFrame, weights: np.ndarray) -> float:
    if asset_returns.shape[1] <= 1:
        return 1.0
    corr = asset_returns.corr().fillna(0.0).clip(-1, 1)
    w = weights / weights.sum()
    risk = 0.0
    denom = 0.0
    for i in range(len(w)):
        for j in range(len(w)):
            if i == j:
                continue
            pair_weight = float(w[i] * w[j])
            risk += pair_weight * abs(float(corr.iloc[i, j]))
            denom += pair_weight
    return float(risk / denom) if denom > 0 else 0.0


def clean_correlation_matrix(asset_returns: pd.DataFrame) -> dict[str, dict[str, float]]:
    corr = asset_returns.corr().fillna(0.0).clip(-1, 1)
    return {
        str(row): {str(col): round(float(corr.loc[row, col]), 4) for col in corr.columns}
        for row in corr.index
    }


def compute_advanced_metrics(
    prices: pd.DataFrame,
    weights: dict[str, float],
    sectors: dict[str, str],
    benchmark_prices: pd.Series,
    risk_free_rate: float = 0.04,
) -> AdvancedRiskMetrics:
    tickers = list(prices.columns)
    weight_array = np.array([weights[ticker] for ticker in tickers], dtype=float)
    weight_array = weight_array / weight_array.sum()

    asset_returns = price_returns(prices).dropna(how="any")
    bench_returns = price_returns(benchmark_prices).dropna()
    port_returns = portfolio_returns(asset_returns, weight_array)

    beta, alpha = beta_alpha_vs_benchmark(port_returns, bench_returns, risk_free_rate)
    te = tracking_error(port_returns, bench_returns)

    return AdvancedRiskMetrics(
        annualised_return=annualised_return(port_returns),
        annualised_volatility=annualised_volatility(port_returns),
        sharpe_ratio=sharpe_ratio(port_returns, risk_free_rate),
        sortino_ratio=sortino_ratio(port_returns, risk_free_rate),
        calmar_ratio=calmar_ratio(port_returns),
        max_drawdown=max_drawdown(port_returns),
        value_at_risk_95=value_at_risk(port_returns, 0.95),
        conditional_var_95=conditional_value_at_risk(port_returns, 0.95),
        beta_vs_benchmark=beta,
        alpha_vs_benchmark=alpha,
        tracking_error=te,
        position_hhi=herfindahl_hirschman_index(weight_array),
        sector_hhi=sector_hhi(weights, sectors),
        correlation_risk=weighted_correlation_risk(asset_returns, weight_array),
        correlation_matrix=clean_correlation_matrix(asset_returns),
    )
