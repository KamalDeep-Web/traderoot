from __future__ import annotations

from typing import Any, Dict
import importlib

try:
    import yaml
except Exception:
    yaml = None


def _simple_yaml_load(path: str):
    """Very small YAML subset loader used as a fallback when PyYAML is missing.

    Supports the tiny config format used in tests:
    strategies:
      - name: test_dummy
        class: module.Class
        params:
          key: value
    """
    out = {}
    items = []
    cur = None
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if not s.strip():
                continue
            if s.strip().startswith("strategies:"):
                continue
            # detect new item
            if s.lstrip().startswith("- "):
                if cur is not None:
                    items.append(cur)
                cur = {}
                # parse inline key after '- '
                rest = s.lstrip()[2:]
                if rest.startswith("name:"):
                    cur["name"] = rest.split(":", 1)[1].strip()
                continue
            # key: value lines
            if ":" in s:
                key, val = s.split(":", 1)
                key = key.strip()
                val = val.strip()
                if key == "params":
                    # start params dict
                    cur["params"] = {}
                    continue
                # indentation determines context
                if s.startswith("      ") and "params" in cur:
                    subkey = key
                    try:
                        # try to interpret numbers
                        if val.isdigit():
                            cur["params"][subkey] = int(val)
                        else:
                            try:
                                cur["params"][subkey] = float(val)
                            except Exception:
                                cur["params"][subkey] = val
                    except Exception:
                        cur["params"][subkey] = val
                else:
                    # top-level keys on item
                    if key in ("name", "class"):
                        cur[key] = val
        if cur is not None:
            items.append(cur)
    out["strategies"] = items
    return out


def _import_class(path: str):
    """Import a class from a string like 'module.ClassName'."""
    if "." not in path:
        raise ImportError(f"Invalid class path: {path}")
    module_name, class_name = path.rsplit(".", 1)
    mod = importlib.import_module(module_name)
    return getattr(mod, class_name)


def load_config(path: str, strategy_manager: Any) -> int:
    """Load YAML strategy config file and register strategies with `strategy_manager`.

    Expected YAML format:
    strategies:
      - name: mystrat
        class: package.module.ClassName
        params: {arg1: val}

    Returns number of strategies registered.
    """
    if yaml is not None:
        with open(path, "r", encoding="utf-8") as f:
            doc = yaml.safe_load(f)
    else:
        doc = _simple_yaml_load(path)

    items = doc.get("strategies") if isinstance(doc, dict) else None
    if not items:
        return 0

    count = 0
    for it in items:
        try:
            name = it.get("name")
            class_path = it.get("class")
            params = it.get("params") or {}
            cls = _import_class(class_path)
            inst = cls(**params) if params else cls()
            strategy_manager.register_strategy(name, inst)
            count += 1
        except Exception:
            continue
    return count
