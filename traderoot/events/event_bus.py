from __future__ import annotations

from collections import defaultdict
from typing import Callable, DefaultDict, List, Type, Any, Optional
import asyncio
import itertools
import time

from traderoot.monitor.event_metrics import METRICS


class EventBus:
    """Async event bus using an internal asyncio.Queue.

    Handlers may be sync functions or async coroutines. `publish(event)` will
    enqueue the event; call `start()` to spin up the background processor and
    `stop()` to shut it down.
    """

    def __init__(self) -> None:
        self.subscribers: DefaultDict[Type[Any], List[Callable[[Any], Any]]] = defaultdict(list)
        # use a PriorityQueue so higher-priority events can be processed first
        # items are (priority:int, seq:int, event:any) to keep FIFO ordering
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._seq = itertools.count()
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        # track per-item enqueue timestamps keyed by seq id for latency measurement
        self._enqueue_ts: dict[int, float] = {}
        # processed timestamps for events-per-second calculation
        self._processed_ts: list[float] = []

    def subscribe(self, event_type: Type[Any], handler: Callable[[Any], Any]) -> None:
        self.subscribers[event_type].append(handler)

    def publish(self, event: Any, priority: int = 50) -> None:
        """Enqueue an event for asynchronous dispatch.

        Optional `priority` (lower integer = higher priority). Default is 50.
        """
        seq = next(self._seq)
        item = (int(priority), seq, event)
        # put_nowait may raise if called from a different thread than the loop.
        try:
            # record enqueue timestamp for latency measurement
            try:
                self._enqueue_ts[seq] = time.time()
            except Exception:
                pass
            self._queue.put_nowait(item)
            try:
                print(f"[EventBus] published event {type(event).__name__} priority={priority}")
            except Exception:
                pass
            # increment queue size gauge
            try:
                METRICS.incr("queue_size", 1)
            except Exception:
                pass
            return
        except Exception:
            # fall back to thread-safe scheduling if loop is available
            try:
                if self._loop is not None:
                    # schedule put with same enqueue timestamp tracking
                    def _put():
                        try:
                            self._enqueue_ts[seq] = time.time()
                        except Exception:
                            pass
                        self._queue.put_nowait(item)

                    self._loop.call_soon_threadsafe(_put)
                    try:
                        METRICS.incr("queue_size", 1)
                    except Exception:
                        pass
                    return
            except Exception:
                pass
        # last-resort: swallow
        return

    async def _dispatch(self, event: Any) -> None:
        handlers = list(self.subscribers.get(type(event), []))
        try:
            print(f"[EventBus] dispatching {type(event).__name__} to {len(handlers)} handlers")
        except Exception:
            pass
        for h in handlers:
            try:
                if asyncio.iscoroutinefunction(h):
                    await h(event)
                else:
                    loop = asyncio.get_running_loop()
                    await loop.run_in_executor(None, lambda: h(event))
            except Exception:
                # swallow handler exceptions to keep loop alive
                continue

    async def _run(self) -> None:
        try:
            print("[EventBus] _run starting")
        except Exception:
            pass
        self._running = True
        while self._running:
            try:
                priority, seq, event = await self._queue.get()
            except asyncio.CancelledError:
                break
            try:
                # compute latency if we have enqueue timestamp
                try:
                    enq = self._enqueue_ts.pop(seq, None)
                    if enq is not None:
                        latency_ms = max(0.0, (time.time() - enq) * 1000.0)
                        METRICS.incr("event_latency_ms", int(latency_ms))
                except Exception:
                    pass

                # mark processed
                try:
                    METRICS.incr("events_processed", 1)
                    # maintain processed timestamps and set events_per_second gauge
                    now = time.time()
                    self._processed_ts.append(now)
                    # prune older than 1s
                    cutoff = now - 1.0
                    while self._processed_ts and self._processed_ts[0] < cutoff:
                        self._processed_ts.pop(0)
                    METRICS.set("events_per_second", len(self._processed_ts))
                except Exception:
                    pass

                # decrement queue size gauge
                try:
                    METRICS.incr("queue_size", -1)
                except Exception:
                    pass

                await self._dispatch(event)
            finally:
                self._queue.task_done()

    def start(self) -> None:
        """Start background event processing. Must be called within an event loop."""
        if self._task is None or self._task.done():
            # capture running loop so publish can be called from other threads
            self._loop = asyncio.get_running_loop()
            try:
                self._task = asyncio.create_task(self._run())
                try:
                    print("[EventBus] background task created")
                except Exception:
                    pass
            except Exception:
                try:
                    print("[EventBus] failed to create background task")
                except Exception:
                    pass

    async def stop(self) -> None:
        """Stop the background processor and wait for queue to drain."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                # task was cancelled as expected
                pass
            except Exception:
                pass
