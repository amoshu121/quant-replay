from __future__ import annotations

from core.snapshots import public_config

import logging

from .broker import SimulatedBroker
from .config import BacktestConfig
from .data import HistoricalReplaySource, load_market_data, load_news_data
from .engine import EventEngine
from .portfolio import Portfolio
from .queue import build_message_queue
from .reporting import save_artifacts
from .sentiment import SentimentSignalEngine, build_sentiment_analyzer
from .strategy import SignalFusionStrategy

logger = logging.getLogger(__name__)


async def run_backtest(config: BacktestConfig) -> dict[str, object]:
    """Assemble the full engine and execute a historical replay run."""
    market_data = await load_market_data(config.market)
    news_data = await load_news_data(config.news, config.market.symbols, config.market.start, config.market.end)
    replay_source = HistoricalReplaySource(market_data=market_data, news_data=news_data)

    engine = EventEngine(build_message_queue(config.event_bus))
    analyzer = build_sentiment_analyzer(config.llm)
    sentiment_engine = SentimentSignalEngine(analyzer)
    strategy = SignalFusionStrategy(config.strategy)
    broker = SimulatedBroker(config.broker)
    portfolio = Portfolio(config.portfolio)

    engine.register(sentiment_engine)
    engine.register(strategy)
    engine.register(broker)
    engine.register(portfolio)

    logger.info("Replaying %s market bars and %s news items", market_data.height, news_data.height)
    for event in replay_source.iter_events():
        await engine.publish(event)
        await engine.drain_pending(wait_for_background=False)
    await engine.run_until_idle()

    summary = portfolio.build_summary(
        symbols=config.market.symbols,
        llm_provider=analyzer.provider_name,
        llm_model=analyzer.model_name,
    )
    equity_curve = portfolio.equity_frame()
    trades = portfolio.trades_frame()
    save_artifacts(
        config.output_dir,
        summary,
        equity_curve,
        trades,
        config_snapshot=public_config(config.model_dump(mode="json")),
        run_metadata={
            "market_rows": int(market_data.height),
            "news_count": int(news_data.height),
            "equity_points": int(equity_curve.height),
            "trade_rows": int(trades.height),
        },
    )

    return {
        "summary": summary,
        "market_data": market_data,
        "news_data": news_data,
        "equity_curve": equity_curve,
        "trades": trades,
    }
