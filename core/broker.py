from __future__ import annotations

from .config import BrokerConfig
from .engine import Component
from .events import FillEvent, MarketEvent, OrderEvent


class SimulatedBroker(Component):
    """Fill market orders using the latest seen price plus configurable slippage."""

    subscriptions = (MarketEvent, OrderEvent)

    def __init__(self, config: BrokerConfig):
        self.config = config
        self.last_prices: dict[str, float] = {}

    async def on_event(self, event, context) -> None:
        if isinstance(event, MarketEvent):
            self.last_prices[event.symbol] = float(event.data["close"])
            return

        if event.symbol not in self.last_prices:
            return

        last_price = self.last_prices[event.symbol]
        slippage_multiplier = 1.0 + ((self.config.slippage_bps / 10_000.0) * (1 if event.direction == "BUY" else -1))
        execution_price = last_price * slippage_multiplier
        fill_cost = execution_price * event.quantity
        commission = max(self.config.minimum_commission, fill_cost * (self.config.commission_bps / 10_000.0))

        await context.publish(
            FillEvent(
                timestamp=event.timestamp,
                symbol=event.symbol,
                exchange=self.config.exchange,
                quantity=event.quantity,
                direction=event.direction,
                fill_cost=fill_cost,
                commission=commission,
                metadata={
                    "execution_price": execution_price,
                    "order_metadata": event.metadata or {},
                },
            )
        )
