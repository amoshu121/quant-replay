from __future__ import annotations

from datetime import datetime
from typing import Iterable


def clamp(value: float, minimum: float, maximum: float) -> float:
    """Clamp a float into the requested range."""
    return max(minimum, min(maximum, value))


def score_to_direction(score: float, threshold: float = 0.1) -> str:
    """Map a continuous score into a discrete trading direction."""
    if score >= threshold:
        return "LONG"
    if score <= -threshold:
        return "SHORT"
    return "NEUTRAL"


def ensure_datetime(value: object) -> datetime:
    """Best-effort conversion from string/date-like values into datetime."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError as exc:  # pragma: no cover - defensive parsing
            raise ValueError(f"Could not parse datetime value: {value}") from exc
    raise TypeError(f"Unsupported datetime value: {value!r}")


def parse_symbols(value: object) -> list[str]:
    """Normalize a CSV/list-style symbol field into a clean list of tickers."""
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip().upper() for part in value.split(",") if part.strip()]
    if isinstance(value, Iterable):
        return [str(part).strip().upper() for part in value if str(part).strip()]
    return [str(value).strip().upper()]
