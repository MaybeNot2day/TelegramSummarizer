# Implementation Log

## Phase 1 - Scaffolding
- Created base project folders: `src/`, `tests/`, `output/`.
- Added starter config and env templates.
- Added dependency and ignore files.

## Phase 2 - Config and Model Foundation
- Implemented dataclass models in `src/models.py`.
- Implemented config loading + validation in `src/config_loader.py`.
- Added strict checks for timezone, schedules, channel uniqueness, and model config.

## Phase 3 - State Management
- Implemented atomic state load/save in `src/state.py`.
- Added bounded `sent_run_ids` and helper functions for idempotency.
- Added corrupt-state recovery with timestamped backup files.

## Phase 4 - Telegram Fetcher
- Implemented per-channel message fetching with retries and isolation.
- Added explicit inclusion rules for text/captions + forwarded/reply markers.
- Added per-run message cap handling with old-message dropping.

## Phase 5 - Hierarchical Summarizer
- Implemented token-based chunking and recursive merge flow.
- Added model fallback logic and JSON repair retry path.
- Added prompt-safety constraints for untrusted Telegram content.

## Phase 6 - Sender
- Implemented markdown file output and bot file send wrapper.
- Added run-id/timestamp context in message captions.

## Phase 7 - Scheduler and Pipeline
- Implemented pipeline orchestration: fetch -> summarize -> render -> send -> state save.
- Added lock-file + in-process locking and run-id duplicate detection.
- Added APScheduler setup with coalescing/misfire/max_instances config.

## Phase 8 - Entry Point and Tests
- Implemented `main.py` CLI with `--run-now` support.
- Added async/unit tests for fetcher, summarizer, and scheduler behavior.

## Hotfix - Env File Resolution
- Updated `main.py` to auto-resolve env file as `.env.local` when present, else `.env`.
- Added `--env` explicit override support (still highest priority).
- Added tests in `tests/test_main.py` for env resolution behavior.

## Hotfix - Dependency Preflight
- Added runtime dependency preflight in `main.py` before app startup.
- Missing packages now produce an actionable install command instead of deep import tracebacks.
- Added tests for dependency preflight behavior in `tests/test_main.py`.

## Phase 9 - Split Model Routing
- Added split summarization model config:
  - `chunk_model_primary` + `chunk_model_fallbacks`
  - `merge_model_primary` + `merge_model_fallbacks`
- Kept backward compatibility with legacy `model_primary` / `model_fallbacks`.
- Updated summarizer to route chunk and merge passes through separate model candidate chains.
- Fixed a merge-recursion edge case where tiny token targets could cause no-progress loops.
- Expanded tests to validate split config loading and split model execution paths.

- Updated `config.yaml` defaults to mixed routing:
  - chunk: `claude-haiku-4-5-latest` (fallback: Sonnet)
  - merge: `claude-opus-4-5-latest` (fallback: Sonnet)

## Hotfix - JSON Parse Robustness
- Improved model response JSON extraction (raw, fenced blocks, `<json>` blocks, balanced object scanning).
- Made chunk summarization resilient to partial per-chunk failures instead of failing entire run.
- Added tests for fenced JSON parsing and partial chunk failure tolerance.

## UX + Relevance Improvements
- Added digest windows in scheduler so each run covers a logical time interval:
  - scheduled run: previous slot -> scheduled time
  - run-now: current active slot -> now
- Fetcher now requests newest-first and filters by window bounds to avoid outdated backfill noise.
- Improved markdown readability:
  - quick highlights section
  - numbered topics per category
  - compact detail lengths
- Improved bot caption with date, digest ordinal, window, and top highlights.

## Model Routing Transparency
- Summary model line now explicitly shows when a stage used fallback model(s).
- This makes cost-impacting model escalations visible in each output markdown.

