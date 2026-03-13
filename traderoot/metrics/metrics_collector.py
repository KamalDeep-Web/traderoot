from __future__ import annotations

from .metrics_registry import get_registry, METRICS
from .prometheus_exporter import start_exporter
from traderoot.config.config_loader import load_config


def initialize_metrics(path: str | None = None) -> None:
    settings = load_config(path)
    if settings.metrics.enabled:
        start_exporter(port=settings.metrics.exporter_port, host=settings.metrics.exporter_host)


__all__ = ["get_registry", "METRICS", "initialize_metrics"]
