from __future__ import annotations

from .events import NewsEvent


SENTIMENT_SYSTEM_PROMPT = (
    "You are a financial sentiment classifier for an event-driven trading engine. "
    "Estimate the likely 1-5 trading day directional impact on the target symbol only. "
    "Use LONG for bullish impact, SHORT for bearish impact, and NEUTRAL when the news is mixed "
    "or unlikely to move price materially. Keep the summary concise and avoid hedging."
)


def build_sentiment_prompt(symbol: str, news_event: NewsEvent) -> str:
    related = ", ".join(news_event.symbols) if news_event.symbols else "UNKNOWN"
    return (
        "Classify the sentiment impact of the following unstructured event.\n\n"
        f"Target symbol: {symbol}\n"
        f"Related symbols: {related}\n"
        f"Source: {news_event.source}\n"
        f"Published at: {news_event.timestamp.isoformat()}\n\n"
        "Text:\n"
        f"{news_event.content}\n\n"
        "Return a structured assessment only."
    )
