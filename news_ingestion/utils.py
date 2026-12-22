from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from typing import Iterable


_ALPHA_VANTAGE_TIME_FORMATS = ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M")
_SYMBOL_TOKEN_TEMPLATE = r"(?<![A-Z0-9]){symbol}(?![A-Z0-9])"


def ensure_utc_naive(value: datetime) -> datetime:
    """Normalize provider timestamps into UTC-naive datetimes for engine compatibility."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def coerce_datetime(value: object) -> datetime:
    """Parse provider timestamps in ISO, RFC822, and Alpha Vantage formats."""
    if isinstance(value, datetime):
        return ensure_utc_naive(value)

    if not isinstance(value, str):
        raise TypeError(f"Unsupported datetime value: {value!r}")

    stripped = value.strip()
    if not stripped:
        raise ValueError("Datetime value is empty")

    try:
        return ensure_utc_naive(datetime.fromisoformat(stripped.replace("Z", "+00:00")))
    except ValueError:
        pass

    for fmt in _ALPHA_VANTAGE_TIME_FORMATS:
        try:
            return datetime.strptime(stripped, fmt)
        except ValueError:
            continue

    try:
        return ensure_utc_naive(parsedate_to_datetime(stripped))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Could not parse datetime value: {value}") from exc


def format_alpha_vantage_datetime(value: datetime) -> str:
    return ensure_utc_naive(value).strftime("%Y%m%dT%H%M")


def normalize_symbols(value: object) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        parts = re.split(r"[,|\s]+", value)
    elif isinstance(value, Iterable):
        parts = [str(part) for part in value]
    else:
        parts = [str(value)]

    cleaned: list[str] = []
    seen: set[str] = set()
    for part in parts:
        token = part.strip().upper()
        if not token or token in seen:
            continue
        cleaned.append(token)
        seen.add(token)
    return cleaned


def match_symbols_in_text(text: str, candidates: Iterable[str]) -> list[str]:
    haystack = text.upper()
    matches: list[str] = []
    for symbol in normalize_symbols(list(candidates)):
        if re.search(_SYMBOL_TOKEN_TEMPLATE.format(symbol=re.escape(symbol)), haystack):
            matches.append(symbol)
    return matches
