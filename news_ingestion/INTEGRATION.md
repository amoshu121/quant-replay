# News Ingestion Integration Notes

Public entrypoints:

- `news_ingestion.build_news_facade`
- `news_ingestion.fetch_news_items`
- `news_ingestion.fetch_news_payloads`

Normalized output shape:

- `timestamp`
- `source`
- `symbols`
- `content`
- optional `metadata`

Expected config fields:

- `providers`: `["nasdaq_rss", "alpha_vantage"]`
- `timeout_seconds`
- `retry.attempts`
- `retry.backoff_seconds`
- `nasdaq_categories`
- `alpha_vantage_api_key`
- `alpha_vantage_topics`
- `alpha_vantage_sort`
- `alpha_vantage_limit`
- `compact_max_chars`
- `dedupe_capacity`

Coordinator hook points:

- `core.config.NewsDataConfig` can embed `NewsIngestionConfig` as a nested field.
- `core.data.load_news_data` can call `fetch_news_payloads(...)` when `news.source == "live"`.
- `NewsItem.to_engine_payload()` already matches the existing replay frame shape closely.
