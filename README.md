# Quant Replay

Replay headlines and prices in timestamp order. Adjust how much a trading strategy relies on sentiment and inspect every simulated fill.

**[▶ Compare five runs](https://amoshu121.github.io/quant-replay/)**　 · 　[Quick start](#run-it-locally)　 · 　[Strategy](core/strategy.py)　 · 　[Dashboard](research_web/app.py)

[![Portfolio value and six simulated fills with sentiment weighted at 45 percent](docs/preview.png)](https://amoshu121.github.io/quant-replay/)

*Five saved runs use the same 100 synthetic daily prices, generated news, rule-based scorer and transaction costs. The ticker labels fictional data.*

### What changed?

| Sentiment weight | 0% | 25% | 45% | 75% | 100% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Technical weight | 100% | 75% | 55% | 25% | 0% |
| Simulated fills | 4 | 4 | **6** | 0 | 2 |

Switch from 45% to 75% in the demo. The equity curve flattens because the strategy places no trades. At 100%, two fills reappear. The [strategy thresholds](core/strategy.py) explain why the number of trades can change in either direction.

## Run it locally

With Python 3.13, start in a fresh virtual environment at the repository root. The first backtest needs no API keys or external services once the dependencies are installed.

```bash
python -m pip install -r requirements.txt
python main.py --provider rule_based --market-source synthetic --news-source synthetic --bus memory
```

To regenerate the [five demo runs](docs/runs.json), run `python export_demo.py` from the repository root. This writes the public comparison to `docs/runs.json` and each run to its own directory under `artifacts/`.

Open `artifacts/trades.csv` to inspect the orders and fees, or plot `artifacts/equity_curve.csv`. To compare runs in the browser, start the local dashboard and open [localhost:8000](http://127.0.0.1:8000).

```bash
python -m research_web.app
```

**Try an experiment.** Run the dashboard with its defaults. Then set the technical weight to 1 and the sentiment weight to 0. Keep the same symbols and costs. Compare the trade timestamps in the two runs to see where the signals disagreed.

Keep the dashboard local. New run snapshots omit the Alpha Vantage key and strip credentials from broker URLs. Existing files on disk are unchanged. Use environment variables for API keys and keep `artifacts/` private.

## How a replay works

1. The [replay source](core/data.py) sorts market bars and news by time.
2. The [strategy](core/strategy.py) combines technical indicators with sentiment from the rule-based scorer or an optional language model.
3. The [simulated broker](core/broker.py) applies costs. The [portfolio](core/portfolio.py) records trades and tracks equity and drawdown.

<details>
<summary><b>Optional integrations, API keys and configuration</b></summary>

### Optional integrations

If you plan to test Redis or RabbitMQ locally, start the container stack.

```bash
docker compose -f infra/docker-compose.yml up -d
```

Run with live news.

```bash
python main.py --provider rule_based --market-source synthetic --news-source live --bus memory
```

Run with Yahoo Finance historical market data.

```bash
python main.py --provider openai --market-source yfinance --news-source live --symbols AAPL NVDA
```

### API Keys

For OpenAI

```bash
export OPENAI_API_KEY=your_key_here
```

For Gemini

```bash
export GEMINI_API_KEY=your_key_here
```

For Alpha Vantage

```bash
export ALPHA_VANTAGE_API_KEY=your_key_here
```

For Alpha Vantage, add `alpha_vantage` to the live news providers and use the environment variable above.

### Event Bus

The default backend is the in-memory queue.

```bash
python main.py --bus memory
```

Use Redis.

```bash
python main.py --bus redis
```

Use RabbitMQ.

```bash
python main.py --bus rabbitmq
```

Backend notes

- `memory` is best for local development and simple backtests.
- `redis` is useful when you need ack and consumer group semantics.
- `rabbitmq` is useful for durable-queue execution flows.
- Start the corresponding local service before using `redis` or `rabbitmq`.

Remote bus parameters can be passed directly from the CLI.

```bash
python main.py --bus redis --redis-url redis://localhost:6379/0 --redis-stream llm_quant_events
python main.py --bus rabbitmq --rabbitmq-url amqp://guest:guest@localhost/ --rabbitmq-queue llm_quant_events
```

Smoke tests

```bash
python scripts/smoke_event_bus.py --backend memory
python scripts/smoke_event_bus.py --backend redis
python scripts/smoke_event_bus.py --backend rabbitmq
```

### Configuration

See [sample_config.json](sample_config.json) for a full example. Important fields include

- `market.source`: `synthetic` / `csv` / `yfinance`
- `news.source`: `synthetic` / `csv` / `live` / `none`
- `news.ingestion.providers`: `nasdaq_rss` / `alpha_vantage`
- `llm.provider`: `auto` / `rule_based` / `openai` / `gemini`
- `event_bus.backend`: `memory` / `redis` / `rabbitmq`
- `strategy.tech_weight` / `strategy.sentiment_weight`
- `strategy.entry_threshold` / `strategy.exit_threshold`
- `broker.commission_bps` / `broker.slippage_bps`

### Research Web UI

The local web UI supports

- configuring symbols, LLM provider, market source, and news source
- selecting `memory`, `redis`, or `rabbitmq` as the event bus
- configuring live news providers, topics, Alpha Vantage key, and live news limits
- adjusting initial capital, entry and exit thresholds, technical/sentiment weights, and order size
- launching backtests
- reviewing recent backtest history
- loading the saved configuration snapshot for each run
- viewing summary metrics
- viewing the equity curve
- viewing the trade table

Entry point

- [research_web/app.py](research_web/app.py)

### Live News Module

Entry points and integration notes

- [news_ingestion/__init__.py](news_ingestion/__init__.py)
- [news_ingestion/INTEGRATION.md](news_ingestion/INTEGRATION.md)
- [news_ingestion/demo.py](news_ingestion/demo.py)

### Event Bus Module

Entry points and integration notes

- [event_bus/__init__.py](event_bus/__init__.py)
- [event_bus/INTEGRATION.md](event_bus/INTEGRATION.md)
- [event_bus/demo.py](event_bus/demo.py)

</details>

## Tests

```bash
python -m unittest discover -s tests -v
```
