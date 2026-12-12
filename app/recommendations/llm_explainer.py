from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

try:
    from groq import Groq
except ImportError:  # pragma: no cover - dependency installed from requirements in normal runs
    Groq = None

from app.core.config import Settings
from app.recommendations.decision_engine import DecisionBundle, build_llm_payload

log = logging.getLogger("testini.llm_explainer")


@dataclass(slots=True)
class ExplanationResult:
    decision_bundle: DecisionBundle
    llm_explanation: str | None
    llm_used: bool
    llm_model: str | None
    warnings: list[str]


SYSTEM_PROMPT = """You are TESTINI's explanation layer.
You do not make investment decisions.
You receive deterministic model outputs and explain them clearly.
Never change BUY/SELL/HOLD actions, confidence, target weights, or reason codes.
Return valid JSON only with this schema:
{
  "overall_rationale": "plain-language portfolio explanation",
  "recommendations": [
    {"ticker": "AAPL", "rationale": "plain-language explanation of the existing decision"}
  ]
}
Keep language advisory and include no guarantees.
"""


def _fallback(decision_bundle: DecisionBundle, warning: str | None = None) -> ExplanationResult:
    warnings = [warning] if warning else []
    return ExplanationResult(
        decision_bundle=decision_bundle,
        llm_explanation=None,
        llm_used=False,
        llm_model=None,
        warnings=warnings,
    )


def _parse_json(raw: str) -> dict:
    clean = re.sub(r"```(?:json)?|```", "", raw).strip()
    return json.loads(clean)


def explain_decisions(
    decision_bundle: DecisionBundle,
    settings: Settings,
    user_question: str,
) -> ExplanationResult:
    """Use Groq to explain deterministic decisions only.

    The app remains usable without a Groq key: deterministic rationales are
    returned. If LLM_REQUIRED=true, missing/failing Groq raises RuntimeError.
    """
    if not settings.groq_api_key:
        message = "GROQ_API_KEY is not configured; deterministic explanations returned."
        if settings.llm_required:
            raise RuntimeError(message)
        return _fallback(decision_bundle, message)

    payload = build_llm_payload(decision_bundle)
    payload["user_question"] = user_question

    if Groq is None:
        message = "groq package is not installed; deterministic explanations returned. Run: pip install -r requirements.txt"
        if settings.llm_required:
            raise RuntimeError(message)
        return _fallback(decision_bundle, message)

    try:
        client = Groq(api_key=settings.groq_api_key)
        response = client.chat.completions.create(
            model=settings.groq_model,
            max_tokens=settings.llm_max_tokens,
            temperature=0.15,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, indent=2)},
            ],
        )
        raw = response.choices[0].message.content or "{}"
        parsed = _parse_json(raw)

        ticker_to_rationale = {
            str(item.get("ticker", "")).upper(): str(item.get("rationale", "")).strip()
            for item in parsed.get("recommendations", [])
        }
        for rec in decision_bundle.recommendations:
            maybe_rationale = ticker_to_rationale.get(rec.ticker)
            if maybe_rationale:
                rec.rationale = maybe_rationale

        overall = str(parsed.get("overall_rationale", "")).strip()
        if overall:
            decision_bundle.overall_rationale = overall

        return ExplanationResult(
            decision_bundle=decision_bundle,
            llm_explanation=overall or raw,
            llm_used=True,
            llm_model=settings.groq_model,
            warnings=[],
        )

    except Exception as exc:  # pragma: no cover - external service behavior varies
        log.exception("Groq explanation failed")
        message = f"Groq explanation failed; deterministic explanations returned: {exc}"
        if settings.llm_required:
            raise RuntimeError(message) from exc
        return _fallback(decision_bundle, message)
