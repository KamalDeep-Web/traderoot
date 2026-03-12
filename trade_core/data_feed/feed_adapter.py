"""Feed adapter shim for trade_core.

Provides a stable interface for the new `trade_core` framework while
delegating operations to the existing `engine.feed_orchestrator` module.
This file intentionally does not modify or move existing engine code.
"""
from typing import Any, Dict, Optional
import logging
from datetime import datetime, timezone, timedelta

try:
    # existing orchestrator module (kept as-is)
    from engine import feed_orchestrator as _fo
except Exception:
    _fo = None

_logger = logging.getLogger(__name__)

# TradingEngine instance (can be injected via `set_trading_engine`)
_trading_engine: Optional[Any] = None


def set_trading_engine(engine: Any) -> None:
    """Set the TradingEngine instance to receive ticks.

    This allows external initialization of the engine and keeps a single
    instance used by the adapter.
    """
    global _trading_engine
    _trading_engine = engine


def get_trading_engine() -> Optional[Any]:
    return _trading_engine


def initialize_default_engine(
    starting_cash: float = 10000.0, timeframe_seconds: int = 60, default_order_quantity: float = 1.0
) -> Any:
    """Create a default TradingEngine instance and register it with the adapter.

    This helper constructs lightweight components suitable for simple strategies
    and testing. It returns the created engine instance.
    """
    # Lazy import to avoid circular imports at module load
    from trade_core.market.candle_builder import CandleBuilder
    from trade_core.signals.signal_engine import SignalEngine
    from trade_core.portfolio.portfolio_manager import PortfolioManager
    from trade_core.risk.risk_manager import RiskManager
    from trade_core.engine.trading_engine import TradingEngine

    class _SimpleStrategy:
        def generate(self, candle):
            if candle.close > candle.open:
                return "BUY"
            if candle.close < candle.open:
                return "SELL"
            return "HOLD"

    cb = CandleBuilder(timedelta(seconds=timeframe_seconds))
    strat = _SimpleStrategy()
    sig = SignalEngine(strat)
    port = PortfolioManager(starting_cash=starting_cash)
    risk = RiskManager(max_position_size=1000, allow_short=False)
    engine = TradingEngine(cb, sig, risk, port, default_order_quantity=default_order_quantity)
    set_trading_engine(engine)
    _logger.info('Default TradingEngine initialized and registered with feed adapter')
    return engine


# If the underlying engine feed manager exists, wrap its process_tick so
# incoming ticks are forwarded to the TradingEngine (if provided).
try:
    from engine.data_layer import feed_manager as _fm

    if hasattr(_fm, 'process_tick'):
        _original_process_tick = _fm.process_tick

        def _wrapped_process_tick(token: str, tick_data: dict):
            _logger.debug('feed_adapter: process_tick received token=%s ltp=%s', token, tick_data.get('ltp'))
            # call original behavior first
            try:
                _original_process_tick(token, tick_data)
            except Exception:
                _logger.exception('Original process_tick failed')

            # forward to TradingEngine if available
            if _trading_engine is None:
                return True

            # normalize tick into TradingEngine expected format
            ts = tick_data.get('timestamp') or tick_data.get('exchange_timestamp') or tick_data.get('time')
            try:
                # timestamp may be ms or seconds
                if isinstance(ts, (int, float)):
                    # assume milliseconds if > 1e10
                    if ts > 1e12:
                        ts_dt = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc)
                    elif ts > 1e9:
                        ts_dt = datetime.fromtimestamp(ts / 1000.0, tz=timezone.utc)
                    else:
                        ts_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                elif isinstance(ts, datetime):
                    ts_dt = ts.astimezone(timezone.utc)
                else:
                    ts_dt = datetime.now(tz=timezone.utc)
            except Exception:
                ts_dt = datetime.now(tz=timezone.utc)

            tick = {
                'symbol': str(token),
                'price': float(tick_data.get('ltp') or tick_data.get('last_traded_price') or 0.0),
                'volume': float(tick_data.get('volume') or tick_data.get('last_traded_quantity') or 0.0),
                'timestamp': ts_dt,
                'raw': tick_data,
            }

            try:
                _logger.debug('feed_adapter: forwarding tick to TradingEngine: %s', tick)
                _trading_engine.receive_tick(tick)
            except Exception:
                _logger.exception('TradingEngine.receive_tick raised an exception')

            return True

        # replace the module function
        _fm.process_tick = _wrapped_process_tick
except Exception:
    # feed_manager not available; skip wrapping
    pass


def create_orchestrator() -> Any:
    """Return an orchestrator instance from the existing engine implementation.

    Returns None if underlying module is unavailable.
    """
    if _fo is None:
        return None
    try:
        return _fo.FeedOrchestrator()
    except Exception:
        return None


def start_feed() -> Dict[str, Any]:
    """Convenience wrapper that starts the feed using existing engine logic.

    This delegates to `engine.feed_orchestrator.start_feed()` and returns
    the resulting report dict (or an error dict on failure).
    """
    if _fo is None:
        return {'websocket_status': 'engine-module-missing'}
    try:
        # prefer the provided start_feed wrapper if available
        if hasattr(_fo, 'start_feed'):
            return _fo.start_feed()
        # fallback: instantiate and start
        inst = create_orchestrator()
        if inst is None:
            return {'websocket_status': 'orchestrator-init-failed'}
        return inst.start()
    except Exception as e:
        return {'websocket_status': 'start-failed', 'error': str(e)}


__all__ = ['create_orchestrator', 'start_feed']
