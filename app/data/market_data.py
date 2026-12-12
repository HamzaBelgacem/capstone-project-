from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

import pandas as pd

try:
    import yfinance as yf
except ImportError:  # pragma: no cover - dependency is installed from requirements in normal runs
    yf = None

from app.core.exceptions import MarketDataError
from app.core.security import validate_ticker_syntax

log = logging.getLogger("testini.market_data")


@dataclass(slots=True)
class MarketDataBundle:
    prices: pd.DataFrame
    benchmark_prices: pd.Series
    sectors: dict[str, str]
    benchmark_ticker: str

    @property
    def tickers(self) -> list[str]:
        return list(self.prices.columns)


def _unique_preserving_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            output.append(value)
    return output


def _extract_close_prices(raw: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    """Normalize yfinance output to a Close-price DataFrame indexed by date."""
    if raw is None or raw.empty:
        raise MarketDataError("No market data returned. Check ticker symbols and network access.")

    if isinstance(raw.columns, pd.MultiIndex):
        level_0 = list(raw.columns.get_level_values(0))
        level_1 = list(raw.columns.get_level_values(1))
        if "Close" in level_0:
            close = raw["Close"].copy()
        elif "Close" in level_1:
            close = raw.xs("Close", level=1, axis=1).copy()
        else:
            raise MarketDataError("Market data is missing a Close price column.")
    else:
        if "Close" not in raw.columns:
            raise MarketDataError("Market data is missing a Close price column.")
        if len(tickers) == 1:
            close = raw[["Close"]].copy()
            close.columns = tickers
        else:
            # Defensive fallback for unusual yfinance responses.
            close = raw[["Close"]].copy()

    if isinstance(close, pd.Series):
        close = close.to_frame(name=tickers[0])

    close.columns = [str(col).upper() for col in close.columns]
    close = close.loc[:, ~close.columns.duplicated()]
    return close.sort_index()


def _validate_price_frame(
    close: pd.DataFrame,
    requested_tickers: list[str],
    min_observations: int,
) -> pd.DataFrame:
    close = close.apply(pd.to_numeric, errors="coerce").dropna(how="all")
    if close.empty:
        raise MarketDataError("Downloaded price table is empty after cleaning.")

    valid_columns: list[str] = []
    missing_or_short: list[str] = []

    for ticker in requested_tickers:
        if ticker not in close.columns:
            missing_or_short.append(ticker)
            continue
        series = close[ticker].dropna()
        if len(series) < min_observations:
            missing_or_short.append(ticker)
            continue
        if series.nunique() <= 1:
            missing_or_short.append(ticker)
            continue
        valid_columns.append(ticker)

    if missing_or_short:
        raise MarketDataError(
            "No usable price history for ticker(s): "
            + ", ".join(missing_or_short)
            + f". Need at least {min_observations} valid close prices per ticker."
        )

    cleaned = close[valid_columns].ffill().bfill().dropna(how="any")
    if cleaned.empty:
        raise MarketDataError("Price data contains gaps that could not be filled safely.")
    return cleaned


def download_price_history(
    portfolio: list[dict],
    period_days: int,
    benchmark_ticker: str = "SPY",
    min_observations: int = 90,
) -> MarketDataBundle:
    """Download and validate price history for portfolio tickers and benchmark.

    Ticker syntax is rejected before calling yfinance. Data-level validation is
    performed immediately after download so empty/malformed responses fail with
    structured, user-friendly errors.
    """
    tickers = [validate_ticker_syntax(item["ticker"]) for item in portfolio]
    benchmark = validate_ticker_syntax(benchmark_ticker)
    sectors = {validate_ticker_syntax(item["ticker"]): item.get("sector", "Unknown") for item in portfolio}

    all_tickers = _unique_preserving_order([*tickers, benchmark])
    end = datetime.utcnow()
    # Buffer covers weekends/holidays and gives indicators enough lookback.
    start = end - timedelta(days=max(period_days + 260, min_observations + 260))

    if yf is None:
        raise MarketDataError("yfinance is not installed. Run: pip install -r requirements.txt")

    log.info("Downloading market data for %s", ", ".join(all_tickers))
    try:
        raw = yf.download(
            all_tickers,
            start=start.strftime("%Y-%m-%d"),
            end=end.strftime("%Y-%m-%d"),
            auto_adjust=True,
            progress=False,
            threads=True,
        )
    except Exception as exc:  # pragma: no cover - yfinance exceptions vary
        raise MarketDataError(f"Market data download failed: {exc}") from exc

    close = _extract_close_prices(raw, all_tickers)
    close = _validate_price_frame(close, all_tickers, min_observations)

    close = close.tail(period_days)
    prices = close[tickers].copy()
    benchmark_prices = close[benchmark].copy()
    benchmark_prices.name = benchmark

    if prices.empty or benchmark_prices.empty:
        raise MarketDataError("Not enough market data after trimming to requested period.")

    return MarketDataBundle(
        prices=prices,
        benchmark_prices=benchmark_prices,
        sectors=sectors,
        benchmark_ticker=benchmark,
    )


def fetch_market_caps(tickers: list[str], alpha_vantage_key: str | None = None) -> tuple[dict[str, float], list[str]]:
    """Fetch market caps for Black-Litterman equilibrium weights.

    Primary source is yfinance fast_info/info. Alpha Vantage support is kept as a
    fallback hook through the key parameter, but the implementation avoids making
    Alpha Vantage a hard dependency for capstone execution.
    """
    warnings: list[str] = []
    market_caps: dict[str, float] = {}
    if yf is None:
        return market_caps, ["Market-cap priors unavailable because yfinance is not installed."]

    for ticker in tickers:
        try:
            yf_ticker = yf.Ticker(ticker)
            market_cap = None
            try:
                fast_info = getattr(yf_ticker, "fast_info", None)
                if fast_info is not None:
                    market_cap = getattr(fast_info, "market_cap", None)
                    if market_cap is None and isinstance(fast_info, dict):
                        market_cap = fast_info.get("market_cap") or fast_info.get("marketCap")
            except Exception:
                market_cap = None
            if market_cap is None:
                info = getattr(yf_ticker, "info", {}) or {}
                if isinstance(info, dict):
                    market_cap = info.get("marketCap")
            if market_cap is None and alpha_vantage_key:
                try:
                    import httpx

                    response = httpx.get(
                        "https://www.alphavantage.co/query",
                        params={"function": "OVERVIEW", "symbol": ticker, "apikey": alpha_vantage_key},
                        timeout=10.0,
                    )
                    if response.status_code == 200:
                        payload = response.json()
                        av_market_cap = payload.get("MarketCapitalization") if isinstance(payload, dict) else None
                        if av_market_cap not in {None, "None", ""}:
                            market_cap = float(av_market_cap)
                    elif response.status_code == 429:
                        warnings.append(f"Alpha Vantage market-cap rate limit reached for {ticker}.")
                except Exception as exc:
                    warnings.append(f"Alpha Vantage market-cap fallback failed for {ticker}: {exc}")

            if market_cap is not None and float(market_cap) > 0:
                market_caps[ticker] = float(market_cap)
            else:
                warnings.append(f"Market cap unavailable for {ticker}; Black-Litterman will use fallback if any ticker is missing.")
        except Exception as exc:  # pragma: no cover - yfinance metadata failures vary
            warnings.append(f"Market-cap fetch failed for {ticker}: {exc}")

    return market_caps, warnings
