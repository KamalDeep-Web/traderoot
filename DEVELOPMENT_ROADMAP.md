# Development Roadmap — TradeRoot Intraday Framework

High-level phased plan to transform the repository into a modular intraday trading framework.

## Phase 0 — Baseline (complete)
- Validate imports and core modules
- Build code index and resolver
- Add safety layer (SystemGuard, FileProtector, SnapshotManager)

## Phase A — Adapter Layer (completed)
- Scaffold `trade_core/` packages and adapter shims that wrap existing modules
- Implemented adapters for data_feed, execution, portfolio, risk, and signals
- Added `scripts/test_trade_core_imports.py` and `scripts/system_health_check.py` for import and health validation

## Phase 1 — Safety & CI (short term)
- Establish file hash baseline (`FileProtector.verify_integrity(update_baseline=True)`)
- Add CI job: install, lint, unit tests, build code index smoke test
- Create `requirements.lock` or use `pip-tools`/`poetry` for reproducible installs

## Phase 2 — Market Data Pipeline
- Extract feed adapters into `trade_core/data_feed`
- Implement candle builder (tick -> 1m/5m candles)
- Persist candles to `trade_core/persistence`
- Add replay mode (ingest saved instrument_master and vector_store)

## Phase 3 — Strategy Engine
- Define strategy API and lifecycle
- Implement signal registry and simple built-in signals
- Add strategy parameterization and hot-reload for research

## Phase 4 — Paper Trading
- Implement simulated execution adapter and matching rules
- Implement portfolio manager and P&L snapshots
- Add risk checks to prevent dangerous simulated behavior

## Phase 5 — Intraday Risk Control
- Implement per-day and per-trade risk rules
- Add trade cooldowns and circuit breakers
- Integrate with SystemGuard to enforce limits at startup

## Phase 6 — Execution Engine (Live)
- Implement SmartAPI execution adapter (order lifecycle, confirmations)
- Implement order retry, idempotency, reconciliation
- Add dry-run mode for safe initial live tests

## Phase 7 — Project Modes & Orchestration
- Build `projects/` entry points:
  - `projects/paper_trading.py`
  - `projects/live_trading.py`
  - `projects/option_buying.py`
  - `projects/option_selling.py`
  - `projects/hybrid.py`
- Each mode selects modules from `trade_core` and configures the strategy set

## Phase 8 — Replay & Research Platform
- Add GUI/CLI tools for replaying historical tick data and strategy evaluation
- Integrate with vector_store for research (code/logic search)

## Phase 9 — Dashboard & Observability
- Add metrics exporter, live dashboard (web or CLI), log aggregation
- Add alerting for breaches and critical failures


## Milestones & Acceptance Criteria
- Milestone 1: trade_core created, safety baseline established, CI passing
- Milestone 2: candle engine and persistence working; replay reproduces candles
- Milestone 3: strategy engine + paper trading fully functional with basic strategies
- Milestone 4: live execution tested with dry-run mode and safety limits
