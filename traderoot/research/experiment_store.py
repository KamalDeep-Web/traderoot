from __future__ import annotations

import sqlite3
import json
from datetime import datetime
from typing import Optional

from traderoot.models.experiment_result import ExperimentResult


class ExperimentStore:
    """Persist ExperimentResult objects using sqlite3.

    Stores `parameters` and `metrics` as JSON. The table is created on init
    if it does not already exist.
    """

    def __init__(self, db_path: str = "experiments.db") -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS experiments (
                experiment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                strategy_name TEXT NOT NULL,
                parameters TEXT,
                metrics TEXT,
                equity_curve TEXT,
                timestamp TEXT
            )
            """
        )
        self.conn.commit()

    def save(self, result: ExperimentResult) -> int:
        """Save an ExperimentResult and return the assigned experiment_id."""
        cur = self.conn.cursor()
        params_json = json.dumps(result.parameters or {})
        metrics_json = json.dumps(result.metrics or {})
        equity_json = json.dumps(result.equity_curve or [])
        ts = result.timestamp.isoformat() if isinstance(result.timestamp, datetime) else str(result.timestamp)
        cur.execute(
            "INSERT INTO experiments (strategy_name, parameters, metrics, equity_curve, timestamp) VALUES (?, ?, ?, ?, ?)",
            (result.strategy_name, params_json, metrics_json, equity_json, ts),
        )
        self.conn.commit()
        return cur.lastrowid

    def load(self, experiment_id: int) -> Optional[ExperimentResult]:
        """Load an experiment by id and return an ExperimentResult (or None)."""
        cur = self.conn.cursor()
        cur.execute("SELECT strategy_name, parameters, metrics, equity_curve, timestamp FROM experiments WHERE experiment_id = ?", (experiment_id,))
        row = cur.fetchone()
        if not row:
            return None
        strategy_name, params_json, metrics_json, equity_json, ts = row
        params = json.loads(params_json or "{}")
        metrics = json.loads(metrics_json or "{}")
        equity_curve = json.loads(equity_json or "[]")
        try:
            timestamp = datetime.fromisoformat(ts)
        except Exception:
            timestamp = datetime.utcnow()
        return ExperimentResult(strategy_name=strategy_name, parameters=params, metrics=metrics, equity_curve=equity_curve, timestamp=timestamp)

    def list_experiments(self):
        """Return a list of experiments as dict summaries."""
        cur = self.conn.cursor()
        cur.execute("SELECT experiment_id, strategy_name, parameters, metrics, timestamp FROM experiments ORDER BY experiment_id DESC")
        rows = cur.fetchall()
        results = []
        for r in rows:
            eid, strategy_name, params_json, metrics_json, ts = r
            try:
                params = json.loads(params_json or "{}")
            except Exception:
                params = {}
            try:
                metrics = json.loads(metrics_json or "{}")
            except Exception:
                metrics = {}
            results.append({"experiment_id": eid, "strategy_name": strategy_name, "parameters": params, "metrics": metrics, "timestamp": ts})
        return results

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
