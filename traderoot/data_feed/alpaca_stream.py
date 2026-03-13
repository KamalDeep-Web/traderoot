from __future__ import annotations

from typing import Any, Iterable, List, Optional, Callable
import asyncio


class AlpacaStream:
    """Alpaca websocket market data stream adapter.

    The adapter accepts an optional `client` for dependency injection/testing.
    The client is expected to support `register_callback(cb)` where `cb` is a
    callable that receives raw messages, and `start()`/`stop()` async methods.
    """

    def __init__(self, client: Optional[Any] = None, api_key: Optional[str] = None, secret: Optional[str] = None, base_url: Optional[str] = None) -> None:
        self.client = client
        self.api_key = api_key
        self.secret = secret
        self.base_url = base_url
        self._symbols: List[str] = []
        self._running = False
        self._cb: Optional[Callable[[Any], None]] = None

    def connect(self) -> None:
        """Lazy-initialize the underlying client if not injected.

        For real Alpaca usage this will attempt to import the alpaca_trade_api
        and construct a Stream client. If that library is not installed the
        method will raise.
        """
        if self.client is not None:
            return
        try:
            import alpaca_trade_api as tradeapi  # type: ignore

            # Use REST/Stream constructors as appropriate; keep minimal here
            self.client = tradeapi.Stream(self.api_key, self.secret, base_url=self.base_url)
        except Exception as exc:
            raise RuntimeError("Failed to initialize Alpaca client") from exc

    def subscribe(self, symbols: Iterable[str]) -> None:
        self._symbols = list(symbols)
        # if client supports subscribe API, call it lazily
        if self.client is not None and hasattr(self.client, "subscribe"):
            try:
                for s in self._symbols:
                    self.client.subscribe(s)
            except Exception:
                pass

    async def start_stream(self, event_bus: Any, max_messages: Optional[int] = None) -> None:
        """Start streaming market messages and publish MarketDataEvent to `event_bus`.

        `event_bus` should implement `publish(event)`.
        """
        from traderoot.events.events import MarketDataEvent

        self._running = True

        # initialize client if needed
        if self.client is None:
            self.connect()

        received = 0

        # define callback invoked by client on raw messages
        def _on_msg(msg: Any) -> None:
            nonlocal received
            try:
                # Expect msg to be a dict-like with symbol/price/timestamp
                symbol = msg.get("symbol")
                price = float(msg.get("price"))
                ts = msg.get("timestamp")
                mde = MarketDataEvent(symbol=symbol, price=price, timestamp=ts)
                try:
                    event_bus.publish(mde)
                except Exception:
                    pass
                received += 1
            except Exception:
                pass

        self._cb = _on_msg

        # register callback if client supports it
        if hasattr(self.client, "register_callback"):
            try:
                self.client.register_callback(self._cb)
            except Exception:
                pass

        # if client provides an async iterator or start method, use it
        try:
            if hasattr(self.client, "start") and asyncio.iscoroutinefunction(self.client.start):
                await self.client.start()
            elif hasattr(self.client, "run") and asyncio.iscoroutinefunction(self.client.run):
                await self.client.run()
            else:
                # otherwise, poll until stopped (allow injected clients to call callback)
                while self._running:
                    if max_messages is not None and received >= int(max_messages):
                        break
                    await asyncio.sleep(0.01)
        finally:
            # best-effort cleanup
            self._running = False
            if hasattr(self.client, "stop") and asyncio.iscoroutinefunction(self.client.stop):
                try:
                    await self.client.stop()
                except Exception:
                    pass

    def stop(self) -> None:
        self._running = False
        # if client supports unregistering, try to remove callback
        if self.client is not None and hasattr(self.client, "unregister_callback") and self._cb is not None:
            try:
                self.client.unregister_callback(self._cb)
            except Exception:
                pass
