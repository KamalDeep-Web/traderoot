from __future__ import annotations

from collections import defaultdict
from typing import Callable, DefaultDict, List, Type, Any
import asyncio


class EventBus:
    """A lightweight event bus supporting sync and async handlers."""

    def __init__(self) -> None:
        self.subscribers: DefaultDict[Type[Any], List[Callable[[Any], None]]] = defaultdict(list)

    def subscribe(self, event_type: Type[Any], handler: Callable[[Any], None]) -> None:
        self.subscribers[event_type].append(handler)

    def publish(self, event: Any) -> None:
        handlers = list(self.subscribers.get(type(event), []))
        for h in handlers:
            try:
                if asyncio.iscoroutinefunction(h):
                    # schedule coroutine but don't await
                    asyncio.create_task(h(event))
                else:
                    h(event)
            except Exception:
                # swallow handler exceptions for robustness
                pass
