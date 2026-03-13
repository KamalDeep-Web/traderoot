from __future__ import annotations

"""Compatibility shim re-exporting the new metrics registry as `METRICS`.

Existing code imports `METRICS` from `traderoot.monitor.event_metrics`.
This module re-exports the Prometheus-backed registry to preserve that API.
"""

from traderoot.metrics.metrics_registry import METRICS  # re-export

__all__ = ["METRICS"]
