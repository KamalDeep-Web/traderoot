from __future__ import annotations

from typing import Any, Dict, Optional


class SymbolRouter:
    """Simple symbol -> handler router used by live components.

    Methods:
    - register(symbol, handler): associate a handler object with a symbol
    - unregister(symbol): remove association
    - route(symbol): return handler or None
    """

    def __init__(self) -> None:
        self._map: Dict[str, Any] = {}

    def register(self, symbol: str, handler: Any) -> None:
        self._map[symbol.upper()] = handler

    def unregister(self, symbol: str) -> None:
        self._map.pop(symbol.upper(), None)

    def route(self, symbol: str) -> Optional[Any]:
        return self._map.get(symbol.upper())
