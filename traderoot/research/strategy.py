from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Strategy(ABC):
    """Abstract base class for research strategies.

    Subclasses should implement `on_bar` which receives a bar object (usually
    a dict with `timestamp`, `symbol`, and `price`) and may return a list of
    order dicts understood by the `StrategyLab` execution layer.
    """

    def __init__(self, **params: Any) -> None:
        self.params = dict(params)

    def on_start(self) -> None:
        """Optional hook called before the strategy starts running."""
        return None

    @abstractmethod
    def on_bar(self, bar: Any) -> Any:
        """Process a bar and optionally return orders or actions.

        Implementations may return None or a list of dicts describing actions.
        """

    def on_finish(self) -> None:
        """Optional hook called after strategy finishes running."""
        return None
