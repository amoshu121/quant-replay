# Research Web Integration Notes

Public entrypoint:

- `python -m research_web.app`

Public modules:

- `research_web.app:create_app`
- `research_web.service:run_backtest_for_web`
- `research_web.service:list_run_history`
- `research_web.service:load_run_detail`
- `research_web.schemas:RunBacktestRequest`

Required dependencies:

- `fastapi`
- `uvicorn`
- `jinja2`

Coordinator hook points:

- No existing core files need to change for basic operation; the web app imports `core.backtest.run_backtest` directly.
- If the project later adds real news connectors or external event buses to `BacktestConfig`, extend `RunBacktestRequest` and `research_web.service.build_config` to expose those fields in the UI.
- The UI currently exposes `/api/run`, `/api/history`, and `/api/history/{run_id}`.
- Each run now persists `summary.json`, `equity_curve.csv`, `trades.csv`, `config.json`, and `run_meta.json` so the browser can reload archived backtests.
