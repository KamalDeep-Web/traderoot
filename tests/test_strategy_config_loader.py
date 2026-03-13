from __future__ import annotations

import pytest

from traderoot.live.strategy_manager import StrategyManager
from traderoot.live.strategy_config_loader import load_config


class DummyStrategy:
    def __init__(self, val: int = 1):
        self.val = val


# Create YAML referencing this test module's DummyStrategy
CONFIG_YAML = """
strategies:
  - name: test_dummy
    class: tests.test_strategy_config_loader.DummyStrategy
    params:
      val: 42
"""


def test_load_config_registers(tmp_path):
    p = tmp_path / "cfg.yml"
    p.write_text(CONFIG_YAML, encoding="utf-8")

    mgr = StrategyManager()
    registered = load_config(str(p), mgr)
    assert registered == 1
    names = mgr.list_strategies()
    assert "test_dummy" in names
    # check instance type and param
    inst = mgr._strategies.get("test_dummy")
    assert isinstance(inst, DummyStrategy)
    assert inst.val == 42
