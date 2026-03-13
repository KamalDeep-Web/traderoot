from __future__ import annotations

import os
from typing import Any, Dict

from .settings import Settings


def load_config(path: str | None = None) -> Settings:
    """Load configuration from YAML file and apply environment overrides.

    - path: optional path to YAML; if None, use default_config.yaml next to this file.
    - environment variables with prefix TRADEROOT_ override config values using simple key paths
      e.g. TRADEROOT_EXECUTION_SLIPPAGE=0.002 maps to execution.slippage.
    """
    if path is None:
        base = os.path.dirname(__file__)
        path = os.path.join(base, "default_config.yaml")

    cfg: Dict[str, Any] = {}
    try:
        # import yaml lazily to avoid hard dependency at module import time
        try:
            import yaml  # type: ignore
        except Exception:
            yaml = None

        if yaml is not None:
            with open(path, "r", encoding="utf-8") as fh:
                cfg = yaml.safe_load(fh) or {}
        else:
            cfg = {}
    except Exception:
        cfg = {}

    # simple env var overrides
    prefix = "TRADEROOT_"
    for k, v in os.environ.items():
        if not k.startswith(prefix):
            continue
        key_path = k[len(prefix) :].lower().split("_")
        # walk/ensure nested dicts
        cur = cfg
        for p in key_path[:-1]:
            if p not in cur or not isinstance(cur[p], dict):
                cur[p] = {}
            cur = cur[p]
        # attempt to coerce types: numbers and booleans
        val: Any = v
        if v.lower() in ("true", "false"):
            val = v.lower() == "true"
        else:
            try:
                if "." in v:
                    val = float(v)
                else:
                    val = int(v)
            except Exception:
                val = v
        cur[key_path[-1]] = val

    return Settings.from_dict(cfg)
