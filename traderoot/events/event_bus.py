from __future__ import annotations

from collections import defaultdict
from typing import Callable, DefaultDict, List, Type, Any, Optional
import asyncio
import itertools
import time
import uuid
import inspect
import copy
from concurrent.futures import ThreadPoolExecutor

from traderoot.monitor.event_metrics import METRICS
from traderoot.events.event_meter import EventMeter
from traderoot.events.event_store import get_event_store
from traderoot.config.config_loader import load_config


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
        # tracing helpers
        self._seen_event_ids: set[str] = set()
        self._event_originals: dict[str, Any] = {}
        # load config for metrics and event store
        try:
            self._settings = load_config()
        except Exception:
            self._settings = None

        # event meter (records counts/latency) — respects settings.metrics.event_metrics
        try:
            enabled = True if self._settings is None else bool(getattr(self._settings.metrics, "event_metrics", True))
            self._meter = EventMeter(enabled=enabled)
        except Exception:
            self._meter = None

        # event store (append-only JSONL) — optional
        try:
            if self._settings is not None and getattr(self._settings, "event_store", None) is not None and getattr(self._settings.event_store, "enabled", False):
                self._store = get_event_store(self._settings.event_store)
            else:
                self._store = None
        except Exception:
            self._store = None

        # background executor for non-blocking append operations
        try:
            self._executor = ThreadPoolExecutor(max_workers=1)
        except Exception:
            self._executor = None

    def subscribe(self, event_type: Type[Any], handler: Callable[[Any], Any]) -> None:
        # detect duplicate handler registration
        if handler in self.subscribers[event_type]:
            try:
                print(f"[DUPLICATE HANDLER WARNING] event_type={getattr(event_type,'__name__',str(event_type))} handler={getattr(handler,'__name__',repr(handler))}")
            except Exception:
                print("[DUPLICATE HANDLER WARNING] duplicate handler registered")
        self.subscribers[event_type].append(handler)

    def publish(self, event: Any, priority: int = 50) -> None:
        """Enqueue an event for asynchronous dispatch.

        Optional `priority` (lower integer = higher priority). Default is 50.
        """
        # attach or reuse an event trace id
        try:
            eid = getattr(event, "_trace_id", None)
            if eid is None:
                eid = str(uuid.uuid4())
                try:
                    setattr(event, "_trace_id", eid)
                except Exception:
                    pass
        except Exception:
            eid = str(uuid.uuid4())

        seq = next(self._seq)
        item = (int(priority), seq, event)
        # record publish metrics (fast)
        try:
            if getattr(self, "_meter", None) is not None:
                try:
                    self._meter.record_publish(event)
                except Exception:
                    pass
            try:
                METRICS.incr("events_published", 1)
            except Exception:
                pass
        except Exception:
            pass

        # persist event to store asynchronously if configured
        try:
            if getattr(self, "_store", None) is not None and getattr(self, "_executor", None) is not None:
                try:
                    # schedule append in background executor
                    self._executor.submit(self._store.append, event)
                except Exception:
                    # best-effort fallback: synchronous append
                    try:
                        self._store.append(event)
                    except Exception:
                        pass
        except Exception:
            pass
        # put_nowait may raise if called from a different thread than the loop.
        try:
            # record enqueue timestamp for latency measurement
            try:
                self._enqueue_ts[seq] = time.time()
            except Exception:
                pass
            # store original snapshot for mutation detection
            try:
                self._event_originals[eid] = copy.deepcopy(event)
            except Exception:
                try:
                    self._event_originals[eid] = repr(event)
                except Exception:
                    self._event_originals[eid] = None

            self._queue.put_nowait(item)
            try:
                print(f"[EventBus] published event {type(event).__name__} event_id={eid} priority={priority}")
            except Exception:
                pass
            # increment queue size gauge
            try:
                METRICS.incr("queue_size", 1)
                try:
                    METRICS.set("event_queue_size", self._queue.qsize())
                except Exception:
                    pass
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

        try:
            METRICS.incr("events_dispatched", 1)
        except Exception:
            pass

        # tracing: identify event id and detect duplicate dispatches
        try:
            eid = getattr(event, "_trace_id", None)
            if eid is not None and eid in self._seen_event_ids:
                try:
                    print(f"[DUPLICATE EVENT WARNING] event_id={eid} type={type(event).__name__}")
                except Exception:
                    print("[DUPLICATE EVENT WARNING] event dispatched more than once")
        except Exception:
            pass

        # prepare handler names for trace
        try:
            handler_names = [getattr(h, '__name__', repr(h)) for h in handlers]
            try:
                print(f"[TRACE] event_id={getattr(event,'_trace_id',None)} type={type(event).__name__} handlers={handler_names} timestamp={time.time()}")
            except Exception:
                pass
        except Exception:
            handler_names = []

        for h in handlers:
            try:
                # snapshot before
                try:
                    before = copy.deepcopy(event)
                except Exception:
                    before = repr(event)

                if asyncio.iscoroutinefunction(h):
                    await h(event)
                else:
                    loop = asyncio.get_running_loop()
                    await loop.run_in_executor(None, lambda: h(event))

                # snapshot after
                try:
                    after = copy.deepcopy(event)
                except Exception:
                    after = repr(event)

                if before != after:
                    try:
                        print(f"[TRACE WARNING] event mutated event_id={getattr(event,'_trace_id',None)} handler={getattr(h,'__name__',repr(h))}")
                    except Exception:
                        print("[TRACE WARNING] event mutated by handler")
            except Exception:
                # swallow handler exceptions to keep loop alive
                continue

        # mark event id as seen
        try:
            eid = getattr(event, "_trace_id", None)
            if eid is not None:
                self._seen_event_ids.add(eid)
        except Exception:
            pass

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
                        # legacy metric
                        try:
                            METRICS.incr("event_latency_ms", int(latency_ms))
                        except Exception:
                            pass
                        # new event-meter recording
                        try:
                            if getattr(self, "_meter", None) is not None:
                                self._meter.record_dispatch_latency(latency_ms, event)
                        except Exception:
                            pass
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
