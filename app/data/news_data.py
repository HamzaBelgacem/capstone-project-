from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import httpx

from app.core.config import Settings

log = logging.getLogger("testini.news")


@dataclass(slots=True)
class NewsItem:
    ticker: str
    title: str
    source: str
    published_at: str | None = None
    url: str | None = None
    summary: str | None = None
    sentiment_score: float | None = None
    sentiment_label: str | None = None


@dataclass(slots=True)
class NewsFetchResult:
    items_by_ticker: dict[str, list[NewsItem]]
    warnings: list[str] = field(default_factory=list)


_NEWS_CACHE: dict[str, tuple[float, list[NewsItem]]] = {}


def _clean_title(value: str | None) -> str:
    return " ".join((value or "").replace("\n", " ").split()).strip()


def _deduplicate(items: list[NewsItem]) -> list[NewsItem]:
    seen: set[str] = set()
    output: list[NewsItem] = []
    for item in items:
        key = _clean_title(item.title).lower()
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output


def _score_to_label(score: float) -> str:
    if score > 0.15:
        return "positive"
    if score < -0.15:
        return "negative"
    return "neutral"


class NewsDataClient:
    """Live company-news ingestion with fallback providers and 4-hour TTL cache.

    Provider priority is intentionally deterministic:
    NewsAPI -> Alpha Vantage -> Finnhub. If a provider has no key, returns no
    items, is rate-limited, or returns malformed JSON, the client falls through
    to the next provider and records a warning instead of breaking analysis.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.timeout = httpx.Timeout(12.0, connect=6.0)

    def fetch_company_news(self, tickers: list[str]) -> NewsFetchResult:
        items_by_ticker: dict[str, list[NewsItem]] = {}
        warnings: list[str] = []
        now = time.time()

        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            for ticker in tickers:
                cached = _NEWS_CACHE.get(ticker)
                if cached and now - cached[0] < self.settings.news_cache_ttl_seconds:
                    items_by_ticker[ticker] = cached[1]
                    continue

                items: list[NewsItem] = []
                provider_warnings: list[str] = []

                for provider in (self._fetch_newsapi, self._fetch_alpha_vantage, self._fetch_finnhub):
                    try:
                        items = provider(client, ticker)
                    except Exception as exc:  # provider-specific failures should not fail analysis
                        provider_warnings.append(f"{provider.__name__} failed for {ticker}: {exc}")
                        continue
                    if items:
                        break

                if provider_warnings:
                    warnings.extend(provider_warnings)

                items = _deduplicate(items)[: self.settings.max_news_items_per_ticker]
                _NEWS_CACHE[ticker] = (now, items)
                items_by_ticker[ticker] = items

        return NewsFetchResult(items_by_ticker=items_by_ticker, warnings=warnings)

    def _handle_response(self, response: httpx.Response, provider: str, ticker: str) -> dict[str, Any] | list[Any]:
        if response.status_code == 401 or response.status_code == 403:
            raise RuntimeError(f"{provider} API key rejected for {ticker}")
        if response.status_code == 429:
            raise RuntimeError(f"{provider} rate limit reached for {ticker}")
        if response.status_code >= 400:
            raise RuntimeError(f"{provider} HTTP {response.status_code} for {ticker}")
        try:
            return response.json()
        except Exception as exc:
            raise RuntimeError(f"{provider} returned malformed JSON for {ticker}") from exc

    def _fetch_newsapi(self, client: httpx.Client, ticker: str) -> list[NewsItem]:
        if not self.settings.newsapi_key:
            return []
        response = client.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": f"{ticker} stock OR {ticker} earnings OR {ticker} shares",
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": self.settings.max_news_items_per_ticker,
                "apiKey": self.settings.newsapi_key,
            },
        )
        payload = self._handle_response(response, "NewsAPI", ticker)
        if not isinstance(payload, dict):
            raise RuntimeError("NewsAPI payload is not an object")
        articles = payload.get("articles") or []
        if not isinstance(articles, list):
            raise RuntimeError("NewsAPI articles field is malformed")
        items: list[NewsItem] = []
        for article in articles:
            if not isinstance(article, dict):
                continue
            title = _clean_title(article.get("title"))
            if not title:
                continue
            source_name = "NewsAPI"
            source_payload = article.get("source")
            if isinstance(source_payload, dict) and source_payload.get("name"):
                source_name = f"NewsAPI:{source_payload['name']}"
            items.append(
                NewsItem(
                    ticker=ticker,
                    title=title,
                    source=source_name,
                    published_at=article.get("publishedAt"),
                    url=article.get("url"),
                    summary=article.get("description"),
                )
            )
        return items

    def _fetch_alpha_vantage(self, client: httpx.Client, ticker: str) -> list[NewsItem]:
        if not self.settings.alpha_vantage_key:
            return []
        response = client.get(
            "https://www.alphavantage.co/query",
            params={
                "function": "NEWS_SENTIMENT",
                "tickers": ticker,
                "limit": self.settings.max_news_items_per_ticker,
                "apikey": self.settings.alpha_vantage_key,
            },
        )
        payload = self._handle_response(response, "AlphaVantage", ticker)
        if not isinstance(payload, dict):
            raise RuntimeError("Alpha Vantage payload is not an object")
        if "Note" in payload or "Information" in payload:
            raise RuntimeError(str(payload.get("Note") or payload.get("Information")))
        feed = payload.get("feed") or []
        if not isinstance(feed, list):
            raise RuntimeError("Alpha Vantage feed field is malformed")
        items: list[NewsItem] = []
        for article in feed:
            if not isinstance(article, dict):
                continue
            title = _clean_title(article.get("title"))
            if not title:
                continue
            ticker_sentiment = article.get("ticker_sentiment") or []
            score: float | None = None
            label: str | None = None
            if isinstance(ticker_sentiment, list):
                for row in ticker_sentiment:
                    if isinstance(row, dict) and str(row.get("ticker", "")).upper() == ticker.upper():
                        try:
                            score = float(row.get("ticker_sentiment_score"))
                            label = _score_to_label(score)
                        except Exception:
                            score = None
                        break
            items.append(
                NewsItem(
                    ticker=ticker,
                    title=title,
                    source="AlphaVantage:NEWS_SENTIMENT",
                    published_at=article.get("time_published"),
                    url=article.get("url"),
                    summary=article.get("summary"),
                    sentiment_score=score,
                    sentiment_label=label,
                )
            )
        return items

    def _fetch_finnhub(self, client: httpx.Client, ticker: str) -> list[NewsItem]:
        if not self.settings.finnhub_key:
            return []
        today = date.today()
        start = today - timedelta(days=self.settings.news_lookback_days)
        response = client.get(
            "https://finnhub.io/api/v1/company-news",
            params={
                "symbol": ticker,
                "from": start.isoformat(),
                "to": today.isoformat(),
                "token": self.settings.finnhub_key,
            },
        )
        payload = self._handle_response(response, "Finnhub", ticker)
        if not isinstance(payload, list):
            raise RuntimeError("Finnhub payload is not a list")
        items: list[NewsItem] = []
        for article in payload[: self.settings.max_news_items_per_ticker]:
            if not isinstance(article, dict):
                continue
            title = _clean_title(article.get("headline"))
            if not title:
                continue
            published = article.get("datetime")
            published_at = str(published) if published is not None else None
            items.append(
                NewsItem(
                    ticker=ticker,
                    title=title,
                    source="Finnhub:company-news",
                    published_at=published_at,
                    url=article.get("url"),
                    summary=article.get("summary"),
                )
            )
        return items
