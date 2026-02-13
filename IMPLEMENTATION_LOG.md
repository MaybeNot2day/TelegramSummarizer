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

## Deployment Prep
- Added `deploy/telegram-summarizer.service` systemd template for always-on automation.
- Added `DEPLOY_DIGITALOCEAN.md` with end-to-end droplet setup, first auth run, service install, verification, and update workflow.

## Phase 10 - Trust, Cost Visibility, and Channel Ops
- Added source-cited markdown rendering:
  - summary sources now render as clickable Telegram links when channel entity is known.
  - fallback to raw `channel:message_id` reference when a link cannot be built.
- Added token/cost telemetry in summarizer:
  - model calls now track input/output tokens per call.
  - per-run usage aggregates include totals by model and by stage (chunk/merge/repair).
  - cost estimate is computed from configurable per-model rates (`summarization.model_pricing_usd_per_million`) with sane defaults.
- Added persistent per-run metrics logging:
  - writes `output/run_metrics.jsonl` records with run/window/model/tokens/cost/topics/channels/output path.
  - includes metrics for both `sent` and `no_messages` runs.
- Added duplicate suppression and novelty filtering:
  - intra-digest dedup removes repeated headlines.
  - cross-digest novelty filter skips topics already seen in recent runs (state-backed).
  - merge prompt now receives recent headlines and is instructed to prefer net-new developments.
- Added bot-based channel management:
  - owner-only commands handled in-process by bot listener.
  - commands: `/channels`, `/add_channel`, `/remove_channel`, `/reset_channels`.
  - channel overrides are persisted in state and applied automatically on the next run.
- Extended state schema:
  - `channels_override`, `recent_topic_signatures`, `recent_headlines`.
  - normalization and bounded retention added for new fields.
- Expanded tests:
  - new `tests/test_channel_management.py`.
  - scheduler coverage for state-driven channel override usage.
  - summarizer tests for source-link rendering, usage metadata presence, dedup+novelty behavior.
  - config-loader test for model pricing schema.
