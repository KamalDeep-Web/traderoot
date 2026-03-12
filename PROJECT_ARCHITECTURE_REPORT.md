# Project Architecture Report — TradeRoot

Generated: 2026-03-12

## 1. Repository Map

Top-level folders discovered:
- brain/
- engine/
- shared_lib/
- core/
- memory/
- vector_store/
- scripts/
- sandbox/
- snapshots/ (managed by snapshot_manager; created on demand)
- tests/

Notable files:
- requirements.txt
- .env.example
- PROJECT_STATUS_REPORT.md


## 2. Files and Python modules (selected)

- brain/
  - memory_manager.py
  - context_builder.py
  - project_brain.py

- engine/
  - feed_orchestrator.py
  - data_layer/
    - instrument_resolver.py
    - feed_manager.py

- shared_lib/
  - smartapi_login.py

- core/
  - file_protector.py
  - snapshot_manager.py
  - system_guard.py

- scripts/
  - build_code_index.py
  - force_rebuild_resolver.py
  - print_token_registry.py
  - start_engine.py

- vector_store/code_index/
  - code.index
  - metadata.jsonl

- memory/
  - project_brain.json
  - instrument_master.json


## 3. Entry Points

- `scripts/start_engine.py` -> calls `engine.feed_orchestrator.start_feed()`
- `engine/feed_orchestrator` has `run_as_script()` and `start_feed()` used as entry points
- `scripts/build_code_index.py` can be run as a module to construct the FAISS index


## 4. Dependencies

Key runtime dependencies (from requirements.txt):
- smartapi-python, websocket-client (broker connectivity)
- python-dotenv, pyotp (credentials & TOTP)
- sentence-transformers, faiss-cpu, torch (embedding & vector index)
- numpy, pandas, requests, loguru

All highlighted packages are installed in `.venv` during validation.


## 5. Current System Capabilities (Capabilities Summary)

- SmartAPI integration: login helper and SmartWebSocketV2 integration exist (`shared_lib.smartapi_login`, `engine.feed_orchestrator`).
- Market feed orchestration: `engine/feed_orchestrator.py` builds token lists from `memory/project_brain.json`, connects to SmartAPI websocket, subscribes, and routes parsed ticks to `engine.data_layer.feed_manager.process_tick()`.
- Token registry resolution: `engine/data_layer/instrument_resolver.py` downloads Angel One instrument master and builds a token registry in `memory/project_brain.json` (NIFTY, BANKNIFTY, FINNIFTY, SENSEX, VIX present).
- Persistent memory: `brain/project_brain.py` and `brain/memory_manager.py` support JSON memory read/write.
- Vector index: `scripts/build_code_index.py` builds FAISS index saved at `vector_store/code_index/code.index` with metadata.
- Safety layer: `core/system_guard.py`, `core/file_protector.py`, and `core/snapshot_manager.py` implement integrity checks, baseline hashes, and snapshot creation; guard is integrated into orchestrator startup.


## 6. Architecture Gaps (high level)

Missing or incomplete components required for a robust intraday trading framework:
- Candle builder / OHLC aggregation (tick -> 1m/5m candles)
- Signal engine (stateless signal definition and signal registry)
- Strategy engine and lifecycle management (strategy load, parameters, backtest hooks)
- Paper trading engine (simulated order book and fills)
- Execution engine (order placement, confirmations, retry logic, reconciliation)
- Portfolio manager (positions, P&L, margin calculations)
- Risk manager (per-day / per-trade limits, circuit breakers)
- Replay & research system (historical tick replay integrated with strategies)
- Central session manager (market sessions, trading windows)
- Dashboard / monitoring and observability (metrics, health, alerts)
- Persistence layer for time series (efficient candle and trade storage)


## 7. Safety Layer Review

- `core/file_protector.py`: computes SHA256 for files and directories; baseline stored at `memory/.core_protector_baseline.json`. On first run entries appear as `new` — baseline should be established after verification.
- `core/snapshot_manager.py`: creates timestamped snapshots of `memory/`, `vector_store/`, `requirements.txt` and token registry export; does not include `.env` unless explicitly requested.
- `core/system_guard.py`: integrates file checks, dependency verification (via `pip show`), and triggers pre-start snapshot creation. It is called from `start_feed()` before engine starts.

Immediate improvements suggested:
- After review, run `FileProtector.verify_integrity(update_baseline=True)` to record baseline hashes.
- Expand `verify_dependencies()` to use a lockfile (pip-tools/poetry) rather than a best-effort `pip show` on package names that may differ from requirement lines.
- Add a lightweight health-check endpoint or CLI to inspect guard results without starting the feed.


## 8. Deployment Readiness

Strengths:
- Virtualenv and `requirements.txt` present; vector index and memory are persisted under project folders.
- `.env.example` provided; `python-dotenv` used to load credentials.

Recommendations:
- Add a pinned lockfile (e.g., `requirements.lock` or `pip freeze` output) and CI job to install and run tests.
- Centralize configuration (use `config/` or `settings.py`) and support layered config (env, .env, secrets manager).
- Improve logging (structured logs) and add metrics export (Prometheus/StatsD) for production monitoring.


## 9. Conclusions and Next Steps

System Health: OK — core systems importable and basic functionality validated. Some warnings remain: futures tokens are unset and baseline hashes are uninitialized.

Immediate next steps (short-term):
1. Establish file baseline via `FileProtector.verify_integrity(update_baseline=True)` after manual review.
2. Implement candle builder and simple paper trading engine (safe sandboxed run).
3. Extract shared core modules (trade_core/) and plan stepwise refactor.

See accompanying planning documents for an actionable refactor and roadmap.
