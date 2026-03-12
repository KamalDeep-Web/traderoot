# Refactoring Patch Plan

This document lists concrete file movements and changes to migrate to the `trade_core/` framework.

IMPORTANT: This is a planning document only. Do not apply changes automatically — perform them in small PRs with tests.

## High-level moves (suggested)

1. Create `trade_core/` package (initial skeleton: interfaces only).

2. Move or wrap existing modules (phase-wise):

 Phase A — Adapters & facades (non-breaking)
 - Create `trade_core/data_feed/orchestrator.py` that wraps `engine/feed_orchestrator` subscription and abstracts SmartAPI-specifics.
 - Create `trade_core/data_feed/instrument_registry.py` that imports `engine/data_layer/instrument_resolver.py` or references it as adapter.
 - Create `trade_core/persistence/project_brain.py` that wraps `brain/project_brain.py` methods (export existing API surface).

 Phase B — Move implementations behind interfaces
 - Move `engine/data_layer/feed_manager.py` -> `trade_core/data_feed/feed_manager.py` and import shim `engine/data_layer/feed_manager.py` -> `from trade_core.data_feed.feed_manager import *`.
 - Move `brain/memory_manager.py` -> `trade_core/persistence/memory_manager.py` with identical API; keep shim in `brain/` for compatibility.

 Phase C — Strategy & execution
 - Introduce `trade_core/strategy/` and `trade_core/execution/` with minimal interfaces. Do not move strategy logic yet (none exists).


## Exact file rename suggestions (patch plan)

- Add: `trade_core/__init__.py`
- Add: `trade_core/data_feed/__init__.py`
- Add: `trade_core/persistence/__init__.py`
- Add: `trade_core/strategy/__init__.py`
- Add: `trade_core/execution/__init__.py`

Then, staged patches:

Patch 1 (non-breaking adapters):
- Add `trade_core/data_feed/orchestrator.py` which imports and calls `engine.feed_orchestrator` functions.
- Add `trade_core/persistence/project_brain.py` that wraps `brain.project_brain.ProjectBrain`.

Patch 2 (move feed_manager):
- Move code (copy) from `engine/data_layer/feed_manager.py` to `trade_core/data_feed/feed_manager.py`.
- Update `engine/data_layer/feed_manager.py` to act as shim importing from `trade_core`.
- Run tests and CI.

Patch 3 (memory manager):
- Copy `brain/memory_manager.py` to `trade_core/persistence/memory_manager.py`.
- Replace `brain.memory_manager` with shim that imports from `trade_core`.

Patch 4 (refactor orchestrator to use trade_core):
- Update `engine/feed_orchestrator.py` to call `trade_core.data_feed.orchestrator` for subscription flow.
- Keep an adapter layer so external scripts still import `engine.feed_orchestrator`.

Patch 5 (add strategy engine):
- Add `trade_core/strategy/engine.py` with strategy lifecycle and registration APIs.


## Testing & Validation Plan

For each patch:
- Add unit tests that import both old and new module paths to validate compatibility.
- Run `scripts/build_code_index.py` smoke test and `project_brain` load.
- Run the orchestrator in sandbox mode (no live login) to ensure no regression.


## Rollback & Safety

- Keep backups and use `core/snapshot_manager.create_snapshot()` before applying each phase.
- Merge changes behind feature flags if needed and ensure CI runs integration smoke tests before deploy.
