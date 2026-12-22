from __future__ import annotations

from collections import OrderedDict
from datetime import datetime
from hashlib import sha1
from typing import Iterable
from urllib.parse import urlsplit, urlunsplit

from .models import NewsItem


def _canonicalize_url(value: str | None) -> str:
    if not value:
        return ""
    parts = urlsplit(value.strip())
    clean_query = "&".join(
        segment
        for segment in parts.query.split("&")
        if segment and not segment.lower().startswith(("utm_", "guccounter=", "ocid="))
    )
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), clean_query, ""))


def build_dedupe_key(item: NewsItem) -> str:
    metadata = item.metadata or {}
    url_key = _canonicalize_url(str(metadata.get("url") or metadata.get("canonical_url") or ""))
    if url_key:
        return f"url:{url_key}"

    title = str(metadata.get("title") or "").strip().lower()
    stem = title or item.content[:160].strip().lower()
    time_bucket = item.timestamp.strftime("%Y-%m-%dT%H")
    digest = sha1(f"{stem}|{','.join(item.symbols)}|{time_bucket}".encode("utf-8")).hexdigest()
    return f"text:{digest}"


def _item_quality(item: NewsItem) -> tuple[int, int, int]:
    metadata_size = len(item.metadata or {})
    timestamp_score = int(item.timestamp.timestamp()) if isinstance(item.timestamp, datetime) else 0
    return (len(item.content), metadata_size, timestamp_score)


def deduplicate_items(items: Iterable[NewsItem]) -> list[NewsItem]:
    best_by_key: dict[str, NewsItem] = {}
    for item in items:
        key = build_dedupe_key(item)
        incumbent = best_by_key.get(key)
        if incumbent is None or _item_quality(item) > _item_quality(incumbent):
            best_by_key[key] = item
    return list(best_by_key.values())


class InMemoryDeduplicator:
    """Keep a bounded set of recently emitted article keys across polling loops."""

    def __init__(self, capacity: int = 4096):
        self.capacity = capacity
        self._recent: OrderedDict[str, None] = OrderedDict()

    def filter(self, items: Iterable[NewsItem]) -> list[NewsItem]:
        fresh: list[NewsItem] = []
        for item in deduplicate_items(items):
            key = build_dedupe_key(item)
            if key in self._recent:
                self._recent.move_to_end(key)
                continue
            self._recent[key] = None
            self._recent.move_to_end(key)
            while len(self._recent) > self.capacity:
                self._recent.popitem(last=False)
            fresh.append(item)
        return fresh
