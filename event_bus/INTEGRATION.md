# Event Bus Integration Notes

Public entrypoints:

- `event_bus.create_message_bus`
- `event_bus.MessageBusConfig`
- `event_bus.serialize_event`
- `event_bus.deserialize_event`
- `python scripts/smoke_event_bus.py --backend <memory|redis|rabbitmq>`

Available backends:

- `memory`
- `redis`
- `rabbitmq`

Why Redis Streams:

- Streams support consumer groups and acknowledgements, which fit the engine's `get()` then `task_done()` lifecycle better than pub/sub or plain lists.

Coordinator hook points:

- `core.config.BacktestConfig` can embed `MessageBusConfig` as `event_bus`.
- `core.backtest.run_backtest` can build the queue with `create_message_bus(config.event_bus)`.
- `core.engine.EventEngine` should call `await queue.start()` before use and `await queue.aclose()` on shutdown.
- Engine-local pending-event accounting is recommended so remote backends do not depend on `empty()` for correctness.
- `infra/docker-compose.yml` provides a simple local Redis + RabbitMQ environment for smoke testing when Docker is available.
