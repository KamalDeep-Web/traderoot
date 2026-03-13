from __future__ import annotations

from typing import Any, Dict, List
import importlib
import logging

from traderoot.config.config_loader import load_config


class StrategyManager:
    """Load and instantiate strategies declared in configuration.

    Usage:
        cfg = load_config()
        mgr = StrategyManager()
        instances = mgr.load_strategies(cfg)
    """

    def __init__(self) -> None:
        self.logger = logging.getLogger("traderoot.strategies.loader")
        self._instances: Dict[str, Any] = {}

    def load_strategies(self, cfg: Any | None = None) -> List[Any]:
        cfg = cfg or load_config()
        strategies_cfg = getattr(cfg, "strategies", None) or {}
        enabled = strategies_cfg.get("enabled", []) if isinstance(strategies_cfg, dict) else []
        instances: List[Any] = []
        for name in enabled:
            try:
                module_name = f"traderoot.strategies.{name}"
                mod = importlib.import_module(module_name)
                cls = getattr(mod, "Strategy", None) or getattr(mod, name.title().replace("_", ""), None)
                if cls is None:
                    self.logger.warning("No Strategy class found in %s", module_name)
                    continue
                s_cfg = strategies_cfg.get(name, {}) if isinstance(strategies_cfg, dict) else {}
                inst = cls(s_cfg)
                self._instances[name] = inst
                instances.append(inst)
                self.logger.info("Loaded strategy %s", name)
            except Exception:
                self.logger.exception("Failed to load strategy %s", name)
                continue
        return instances

    def list_loaded(self) -> List[str]:
        return list(self._instances.keys())
