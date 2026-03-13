"""Historical data loader utilities.

Provides CSV/Parquet readers and simple resampling helpers for backtests and
replay usage.
"""

from __future__ import annotations

from typing import Iterable, Dict, Any


def load_csv(path: str) -> Iterable[Dict[str, Any]]:
    """Yield bars from a CSV file. Placeholder implementation."""
    raise NotImplementedError
