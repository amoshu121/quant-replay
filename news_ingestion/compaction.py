from __future__ import annotations

from html import unescape
import re
from typing import Iterable

from .utils import normalize_symbols


_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_BOILERPLATE_TERMS = (
    "forward-looking statements",
    "all rights reserved",
    "read more",
    "click here",
    "subscribe",
)
_MARKET_MOVING_TERMS = {
    "beat",
    "beats",
    "miss",
    "misses",
    "guidance",
    "upgrade",
    "downgrade",
    "rally",
    "surge",
    "plunge",
    "lawsuit",
    "probe",
    "acquisition",
    "merger",
    "earnings",
    "revenue",
    "margin",
    "forecast",
    "demand",
    "delay",
    "layoff",
    "contract",
    "partnership",
}


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    without_tags = _HTML_TAG_RE.sub(" ", unescape(text))
    return _WHITESPACE_RE.sub(" ", without_tags).strip(" -|")


def _sentence_score(sentence: str, symbols: Iterable[str]) -> float:
    lowered = sentence.lower()
    score = 1.0
    if any(term in lowered for term in _MARKET_MOVING_TERMS):
        score += 2.0
    if any(token in lowered for token in ("rise", "fall", "higher", "lower", "strong", "weak")):
        score += 1.0
    if any(char.isdigit() for char in sentence):
        score += 0.75
    for symbol in normalize_symbols(list(symbols)):
        if symbol and symbol in sentence.upper():
            score += 1.5
    if len(sentence) < 40:
        score -= 0.5
    if any(term in lowered for term in _BOILERPLATE_TERMS):
        score -= 5.0
    return score


def compact_for_sentiment(
    title: str | None,
    summary: str | None = None,
    body: str | None = None,
    symbols: Iterable[str] = (),
    max_chars: int = 420,
) -> str:
    """Keep the title and the highest-signal sentences for downstream sentiment prompts."""
    cleaned_title = clean_text(title)
    summary_text = clean_text(summary)
    body_text = clean_text(body)

    parts: list[str] = []
    if cleaned_title:
        parts.append(cleaned_title)

    candidate_text = " ".join(part for part in (summary_text, body_text) if part)
    candidates: list[str] = []
    if candidate_text:
        candidates = [segment.strip() for segment in _SENTENCE_RE.split(candidate_text) if segment.strip()]
        candidates.sort(key=lambda sentence: _sentence_score(sentence, symbols), reverse=True)

    for sentence in candidates:
        if sentence in parts:
            continue
        candidate = " ".join(parts + [sentence]) if parts else sentence
        if len(candidate) > max_chars and parts:
            continue
        parts.append(sentence)
        rendered = " ".join(parts)
        if len(rendered) >= max_chars:
            break

    rendered = " ".join(parts).strip()
    if len(rendered) <= max_chars:
        return rendered
    return rendered[: max_chars - 1].rstrip() + "..."
