from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from typing import Any

from app.core.config import Settings
from app.data.news_data import NewsItem

log = logging.getLogger("testini.sentiment")


@dataclass(slots=True)
class SentimentOutput:
    ticker: str
    sentiment_score: float
    sentiment_label: str
    main_reason: str
    source: str = "neutral_default"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class SentimentPipelineResult:
    outputs: list[SentimentOutput]
    warnings: list[str] = field(default_factory=list)


POSITIVE_TERMS = {
    "beat",
    "beats",
    "growth",
    "upgrade",
    "profit",
    "record",
    "strong",
    "surge",
    "outperform",
    "positive",
    "raises guidance",
    "expands",
    "buyback",
}
NEGATIVE_TERMS = {
    "miss",
    "misses",
    "downgrade",
    "loss",
    "weak",
    "fall",
    "drop",
    "lawsuit",
    "probe",
    "negative",
    "margin pressure",
    "cuts guidance",
    "layoffs",
}

_TRANSFORMER_PIPELINE: Any | None = None
_TRANSFORMER_SOURCE: str | None = None
_TRANSFORMER_LOAD_FAILED = False


def _label(score: float) -> str:
    if score > 0.15:
        return "positive"
    if score < -0.15:
        return "negative"
    return "neutral"


def _normalize_model_label(label: str) -> str:
    normalized = label.lower().strip()
    if "pos" in normalized or normalized == "label_2":
        return "positive"
    if "neg" in normalized or normalized == "label_0":
        return "negative"
    return "neutral"


def _signed_score(label: str, confidence: float) -> float:
    normalized = _normalize_model_label(label)
    confidence = max(0.0, min(1.0, float(confidence)))
    if normalized == "positive":
        return confidence
    if normalized == "negative":
        return -confidence
    return 0.0


def _get_transformer_pipeline(settings: Settings) -> tuple[Any | None, str | None, list[str]]:
    """Lazy-load FinBERT, falling back to DistilBERT when FinBERT is unavailable.

    Heavy ML dependencies are intentionally imported only when live news exists.
    This keeps the core pipeline deployable in lighter environments while still
    enabling real model inference where transformers/torch are installed.
    """
    global _TRANSFORMER_PIPELINE, _TRANSFORMER_SOURCE, _TRANSFORMER_LOAD_FAILED

    warnings: list[str] = []
    if not settings.enable_transformer_sentiment:
        return None, None, warnings
    if _TRANSFORMER_PIPELINE is not None:
        return _TRANSFORMER_PIPELINE, _TRANSFORMER_SOURCE, warnings
    if _TRANSFORMER_LOAD_FAILED:
        return None, None, warnings

    try:
        from transformers import pipeline
    except Exception as exc:
        _TRANSFORMER_LOAD_FAILED = True
        warnings.append(f"Transformer sentiment disabled: transformers/torch not available ({exc}).")
        return None, None, warnings

    for model_name, source in (
        (settings.finbert_model_name, "finbert"),
        (settings.distilbert_model_name, "distilbert_fallback"),
    ):
        try:
            _TRANSFORMER_PIPELINE = pipeline("text-classification", model=model_name, truncation=True)
            _TRANSFORMER_SOURCE = source
            log.info("Loaded sentiment model %s (%s)", model_name, source)
            return _TRANSFORMER_PIPELINE, _TRANSFORMER_SOURCE, warnings
        except Exception as exc:
            warnings.append(f"Could not load {model_name}: {exc}")

    _TRANSFORMER_LOAD_FAILED = True
    return None, None, warnings


def _texts_from_news(news_items: list[NewsItem], max_items: int) -> list[str]:
    texts: list[str] = []
    for item in news_items[:max_items]:
        text = item.title
        if item.summary:
            text = f"{item.title}. {item.summary}"
        texts.append(text[:1000])
    return texts


def _score_with_transformer(ticker: str, news_items: list[NewsItem], settings: Settings) -> tuple[SentimentOutput | None, list[str]]:
    model, source, warnings = _get_transformer_pipeline(settings)
    if model is None or not source:
        return None, warnings

    texts = _texts_from_news(news_items, settings.sentiment_batch_size)
    if not texts:
        return None, warnings

    try:
        raw_outputs = model(texts)
    except Exception as exc:
        warnings.append(f"Transformer inference failed for {ticker}: {exc}")
        return None, warnings

    if isinstance(raw_outputs, dict):
        raw_outputs = [raw_outputs]

    signed_scores: list[float] = []
    best_abs_score = -1.0
    best_reason = news_items[0].title
    for item, raw in zip(news_items, raw_outputs):
        if not isinstance(raw, dict):
            continue
        signed = _signed_score(str(raw.get("label", "neutral")), float(raw.get("score", 0.0)))
        signed_scores.append(signed)
        if abs(signed) > best_abs_score:
            best_abs_score = abs(signed)
            best_reason = item.title

    if not signed_scores:
        return None, warnings

    average = sum(signed_scores) / len(signed_scores)
    average = max(-1.0, min(1.0, average))
    label = _label(average)
    return (
        SentimentOutput(
            ticker=ticker,
            sentiment_score=round(average, 4),
            sentiment_label=label,
            main_reason=(
                f"{source} sentiment over {len(signed_scores)} news item(s). Strongest signal: "
                f"{best_reason[:160]}"
            ),
            source=source,
        ),
        warnings,
    )


def _score_with_provider_scores(ticker: str, news_items: list[NewsItem]) -> SentimentOutput | None:
    scored = [item for item in news_items if item.sentiment_score is not None]
    if not scored:
        return None
    average = sum(float(item.sentiment_score or 0.0) for item in scored) / len(scored)
    average = max(-1.0, min(1.0, average))
    return SentimentOutput(
        ticker=ticker,
        sentiment_score=round(average, 4),
        sentiment_label=_label(average),
        main_reason=f"Provider sentiment scores averaged across {len(scored)} Alpha Vantage news item(s).",
        source="provider_sentiment_score",
    )


def score_news_sentiment_lexicon(ticker: str, news_items: list[NewsItem]) -> SentimentOutput:
    if not news_items:
        return SentimentOutput(
            ticker=ticker,
            sentiment_score=0.0,
            sentiment_label="neutral",
            main_reason="No live company-news items available; neutral sentiment used.",
            source="neutral_default",
        )

    score = 0
    text = " ".join(f"{item.title} {item.summary or ''}".lower() for item in news_items)
    for term in POSITIVE_TERMS:
        if term in text:
            score += 1
    for term in NEGATIVE_TERMS:
        if term in text:
            score -= 1
    normalized = max(-1.0, min(1.0, score / 5.0))
    return SentimentOutput(
        ticker=ticker,
        sentiment_score=round(normalized, 4),
        sentiment_label=_label(normalized),
        main_reason="Lexicon fallback sentiment from live news titles because transformer inference was unavailable.",
        source="lexicon_fallback",
    )


def score_news_sentiment(ticker: str, news_items: list[NewsItem], settings: Settings) -> tuple[SentimentOutput, list[str]]:
    if not settings.enable_sentiment:
        return (
            SentimentOutput(
                ticker=ticker,
                sentiment_score=0.0,
                sentiment_label="neutral",
                main_reason="Sentiment disabled by configuration; neutral sentiment used.",
                source="neutral_disabled",
            ),
            [],
        )

    if not news_items:
        return (
            SentimentOutput(
                ticker=ticker,
                sentiment_score=0.0,
                sentiment_label="neutral",
                main_reason="No live news found through NewsAPI, Alpha Vantage, or Finnhub; neutral sentiment used.",
                source="neutral_no_news",
            ),
            [],
        )

    transformer_output, warnings = _score_with_transformer(ticker, news_items, settings)
    if transformer_output is not None:
        return transformer_output, warnings

    provider_output = _score_with_provider_scores(ticker, news_items)
    if provider_output is not None:
        return provider_output, warnings

    return score_news_sentiment_lexicon(ticker, news_items), warnings


def run_sentiment_pipeline(items_by_ticker: dict[str, list[NewsItem]], settings: Settings) -> SentimentPipelineResult:
    outputs: list[SentimentOutput] = []
    warnings: list[str] = []
    for ticker, items in items_by_ticker.items():
        output, output_warnings = score_news_sentiment(ticker, items, settings)
        warnings.extend(output_warnings)
        outputs.append(output)
    return SentimentPipelineResult(outputs=outputs, warnings=warnings)


def neutral_sentiment_for_tickers(tickers: list[str]) -> list[SentimentOutput]:
    return [
        SentimentOutput(
            ticker=ticker,
            sentiment_score=0.0,
            sentiment_label="neutral",
            main_reason="Sentiment phase not enabled; deterministic core pipeline used neutral sentiment.",
            source="neutral_default",
        )
        for ticker in tickers
    ]
