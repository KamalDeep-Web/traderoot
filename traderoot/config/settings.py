from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class ExecutionSettings:
    slippage: float = 0.0
    latency_ms: int = 0
    allow_partial_fills: bool = True
    fill_probability: float = 1.0


@dataclass
class EngineSettings:
    mode: str = "live"
    log_level: str = "INFO"


@dataclass
class MetricsSettings:
    enabled: bool = True
    exporter_port: int = 8000
    exporter_host: str = "0.0.0.0"
    event_metrics: bool = True


@dataclass
class EventStoreSettings:
    enabled: bool = False
    path: str = "data/events.log"


@dataclass
class Settings:
    execution: ExecutionSettings = field(default_factory=ExecutionSettings)
    engine: EngineSettings = field(default_factory=EngineSettings)
    metrics: MetricsSettings = field(default_factory=MetricsSettings)
    event_store: EventStoreSettings = field(default_factory=EventStoreSettings)
    strategies: Dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "Settings":
        exe = d.get("execution", {}) or {}
        eng = d.get("engine", {}) or {}
        met = d.get("metrics", {}) or {}
        evs = d.get("event_store", {}) or {}
        return Settings(
            execution=ExecutionSettings(
                slippage=float(exe.get("slippage", 0.0)),
                latency_ms=int(exe.get("latency_ms", 0)),
                allow_partial_fills=bool(exe.get("allow_partial_fills", True)),
                fill_probability=float(exe.get("fill_probability", 1.0)),
            ),
            engine=EngineSettings(mode=str(eng.get("mode", "live")), log_level=str(eng.get("log_level", "INFO"))),
            metrics=MetricsSettings(enabled=bool(met.get("enabled", True)), exporter_port=int(met.get("exporter_port", 8000)), exporter_host=str(met.get("exporter_host", "0.0.0.0")), event_metrics=bool(met.get("event_metrics", True))),
            event_store=EventStoreSettings(enabled=bool(evs.get("enabled", False)), path=str(evs.get("path", "data/events.log"))),
            strategies=d.get("strategies", {}) or {},
        )
