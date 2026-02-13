from __future__ import annotations

import asyncio
from dataclasses import replace
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from .channel_management import resolve_active_channels
from .fetcher import fetch_new_messages
from .models import Config, RunContext
from .sender import send_summary_file, write_summary_file
from .state import is_run_sent, load_state, mark_run_sent, save_state
from .summarizer import (
    apply_novelty_filter,
    collect_headlines,
    deduplicate_summary_topics,
    render_summary_markdown,
    summarize_messages,
)


_IN_PROCESS_PIPELINE_LOCK = asyncio.Lock()


def _resolve_scheduled_for(now: datetime, schedule_label: str | None) -> datetime:
    if not schedule_label:
        return now.replace(second=0, microsecond=0)

    hour, minute = [int(piece) for piece in schedule_label.split(":")]
    scheduled = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if scheduled > now:
        scheduled -= timedelta(days=1)
    return scheduled


def build_run_id(scheduled_for: datetime) -> str:
    return scheduled_for.strftime("%Y%m%dT%H%M%S%z")


def _parse_schedule_minutes(schedule_times: list[str]) -> list[int]:
    minutes: list[int] = []
    for item in schedule_times:
        hour, minute = [int(piece) for piece in item.split(":")]
        minutes.append(hour * 60 + minute)
    return sorted(set(minutes))


def _at_minute(base: datetime, minute_of_day: int) -> datetime:
    hour = minute_of_day // 60
    minute = minute_of_day % 60
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _summary_ordinal_for_label(schedule_label: str | None, schedule_times: list[str], default: int | None) -> int | None:
    if not schedule_label:
        return default
    ordered = sorted(set(schedule_times), key=lambda value: tuple(int(piece) for piece in value.split(":")))
    try:
        return ordered.index(schedule_label) + 1
    except ValueError:
        return default


def _compute_digest_window(
    scheduled_for: datetime,
    schedule_label: str | None,
    schedule_times: list[str],
) -> tuple[datetime, datetime, int | None]:
    minutes = _parse_schedule_minutes(schedule_times)
    if not minutes:
        fallback_start = scheduled_for - timedelta(hours=12)
        return fallback_start, scheduled_for, None

    end = scheduled_for
    end_minute = end.hour * 60 + end.minute

    if schedule_label:
        hour, minute = [int(piece) for piece in schedule_label.split(":")]
        scheduled_minute = hour * 60 + minute
        if scheduled_minute in minutes:
            idx = minutes.index(scheduled_minute)
        else:
            idx = max((i for i, value in enumerate(minutes) if value <= end_minute), default=len(minutes) - 1)
        previous_idx = (idx - 1) % len(minutes)

        start = _at_minute(end, minutes[previous_idx])
        if minutes[previous_idx] >= minutes[idx]:
            start -= timedelta(days=1)
        return start, end, idx + 1

    # For run-now checks, use the current active slot start up to now.
    idx = max((i for i, value in enumerate(minutes) if value <= end_minute), default=None)
    if idx is None:
        start = _at_minute(end, minutes[-1]) - timedelta(days=1)
        ordinal = len(minutes)
    else:
        start = _at_minute(end, minutes[idx])
        ordinal = idx + 1
    return start, end, ordinal


def _acquire_file_lock(lock_path: str) -> int | None:
    path = Path(lock_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    current_pid = os.getpid()

    def _pid_is_running(pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False

    # One retry path for stale lock cleanup.
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(current_pid).encode("utf-8"))
            return fd
        except FileExistsError:
            stale_lock = False
            try:
                lock_text = path.read_text(encoding="utf-8").strip()
                lock_pid = int(lock_text)
                stale_lock = not _pid_is_running(lock_pid)
            except Exception:
                stale_lock = True

            if stale_lock:
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
                continue
            return None

    return None


def _release_file_lock(lock_fd: int | None, lock_path: str) -> None:
    if lock_fd is not None:
        try:
            os.close(lock_fd)
        except OSError:
            pass
    try:
        os.unlink(lock_path)
    except FileNotFoundError:
        pass


def _append_run_metrics_log(
    output_dir: str,
    run_context: RunContext,
    *,
    status: str,
    model: str,
    usage: dict[str, Any],
    topics_count: int,
    channels_count: int,
    dropped_message_count: int,
    dropped_topic_count: int,
    output_file: str | None = None,
) -> Path:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "run_metrics.jsonl"

    record = {
        "run_id": run_context.run_id,
        "status": status,
        "scheduled_for": run_context.scheduled_for.isoformat(),
        "window_start": run_context.window_start.isoformat() if run_context.window_start else None,
        "window_end": run_context.window_end.isoformat() if run_context.window_end else None,
        "timezone": run_context.timezone,
        "model": model,
        "usage": usage,
        "topics_count": topics_count,
        "channels_count": channels_count,
        "dropped_message_count": dropped_message_count,
        "dropped_topic_count": dropped_topic_count,
        "output_file": output_file,
        "logged_at": datetime.now(ZoneInfo("UTC")).isoformat(),
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=True, sort_keys=True))
        handle.write("\n")
    return path


async def _run_pipeline_once(
    user_client: Any,
    bot_client: Any,
    config: Config,
    run_context: RunContext,
    state_path: str,
    output_dir: str,
    model_caller: Any | None,
) -> dict[str, Any]:
    state = load_state(state_path)
    active_channels = resolve_active_channels(config, state)
    active_config = replace(config, channels=active_channels)

    if is_run_sent(state, run_context.run_id):
        return {"status": "skipped_duplicate", "run_id": run_context.run_id}

    fetch_result = await fetch_new_messages(
        client=user_client,
        config=active_config,
        last_message_ids=state.get("last_message_ids", {}),
        window_start=run_context.window_start,
        window_end=run_context.window_end,
    )

    state["last_message_ids"] = fetch_result.updated_last_message_ids

    if not fetch_result.messages:
        mark_run_sent(state, run_context.run_id)
        save_state(state, state_path)
        _append_run_metrics_log(
            output_dir=output_dir,
            run_context=run_context,
            status="no_messages",
            model="none",
            usage={},
            topics_count=0,
            channels_count=len(active_channels),
            dropped_message_count=fetch_result.dropped_message_count,
            dropped_topic_count=0,
            output_file=None,
        )
        return {
            "status": "no_messages",
            "run_id": run_context.run_id,
            "dropped_message_count": fetch_result.dropped_message_count,
            "channels_count": len(active_channels),
        }

    recent_headlines = state.get("recent_headlines", [])
    if not isinstance(recent_headlines, list):
        recent_headlines = []

    summary = await summarize_messages(
        messages=fetch_result.messages,
        config=active_config,
        run_context=run_context,
        model_caller=model_caller,
        recent_headlines=[str(item) for item in recent_headlines if str(item).strip()],
    )
    summary = deduplicate_summary_topics(summary)
    recent_signatures = state.get("recent_topic_signatures", [])
    if not isinstance(recent_signatures, list):
        recent_signatures = []
    summary, new_signatures = apply_novelty_filter(summary, [str(item) for item in recent_signatures])
    state["recent_topic_signatures"] = (
        [str(item) for item in recent_signatures if str(item).strip()] + new_signatures
    )[-500:]
    state["recent_headlines"] = (recent_headlines + collect_headlines(summary, limit=80))[-200:]

    markdown = render_summary_markdown(
        summary=summary,
        run_context=run_context,
        dropped_message_count=fetch_result.dropped_message_count,
        source_entities={channel.channel_key: channel.entity for channel in active_channels},
    )

    file_path = write_summary_file(markdown, output_dir=output_dir, run_context=run_context)
    await send_summary_file(
        bot_client=bot_client,
        config=active_config,
        file_path=file_path,
        run_context=run_context,
        summary=summary,
    )

    mark_run_sent(state, run_context.run_id)
    save_state(state, state_path)
    topics_count = sum(len(items) for items in summary.categories.values())
    metrics_path = _append_run_metrics_log(
        output_dir=output_dir,
        run_context=run_context,
        status="sent",
        model=summary.model,
        usage=summary.usage,
        topics_count=topics_count,
        channels_count=len(active_channels),
        dropped_message_count=fetch_result.dropped_message_count,
        dropped_topic_count=summary.dropped_as_seen + summary.deduplicated_topics,
        output_file=str(file_path),
    )

    return {
        "status": "sent",
        "run_id": run_context.run_id,
        "output_file": str(file_path),
        "dropped_message_count": fetch_result.dropped_message_count,
        "dropped_topic_count": summary.dropped_as_seen + summary.deduplicated_topics,
        "channels_count": len(active_channels),
        "estimated_cost_usd": float(summary.usage.get("total_estimated_cost_usd", 0.0) or 0.0),
        "metrics_file": str(metrics_path),
    }


async def run_pipeline(
    user_client: Any,
    bot_client: Any,
    config: Config,
    schedule_label: str | None = None,
    state_path: str = "state.json",
    output_dir: str = "output",
    model_caller: Any | None = None,
) -> dict[str, Any]:
    tz = ZoneInfo(config.timezone)
    now = datetime.now(tz)
    scheduled_for = _resolve_scheduled_for(now, schedule_label)
    window_start, window_end, default_ordinal = _compute_digest_window(
        scheduled_for=scheduled_for,
        schedule_label=schedule_label,
        schedule_times=config.schedule_times,
    )
    summary_ordinal = _summary_ordinal_for_label(schedule_label, config.schedule_times, default_ordinal)
    run_context = RunContext(
        run_id=build_run_id(scheduled_for),
        scheduled_for=scheduled_for,
        started_at=now,
        timezone=config.timezone,
        window_start=window_start,
        window_end=window_end,
        summary_ordinal=summary_ordinal,
    )

    if _IN_PROCESS_PIPELINE_LOCK.locked():
        return {"status": "skipped_lock", "run_id": run_context.run_id}

    await _IN_PROCESS_PIPELINE_LOCK.acquire()
    lock_fd = _acquire_file_lock(config.pipeline.lock_file)
    if lock_fd is None:
        _IN_PROCESS_PIPELINE_LOCK.release()
        return {"status": "skipped_lock", "run_id": run_context.run_id}

    try:
        return await asyncio.wait_for(
            _run_pipeline_once(
                user_client=user_client,
                bot_client=bot_client,
                config=config,
                run_context=run_context,
                state_path=state_path,
                output_dir=output_dir,
                model_caller=model_caller,
            ),
            timeout=config.pipeline.run_timeout_seconds,
        )
    finally:
        _release_file_lock(lock_fd, config.pipeline.lock_file)
        _IN_PROCESS_PIPELINE_LOCK.release()


def setup_scheduler(
    config: Config,
    pipeline_job: Callable[..., Any],
) -> Any:
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError as exc:
        raise RuntimeError("apscheduler is required for scheduling") from exc

    tz = ZoneInfo(config.timezone)
    scheduler = AsyncIOScheduler(timezone=tz)

    for schedule_time in config.schedule_times:
        hour, minute = [int(piece) for piece in schedule_time.split(":")]
        scheduler.add_job(
            pipeline_job,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=tz),
            kwargs={"schedule_label": schedule_time},
            misfire_grace_time=600,
            coalesce=True,
            max_instances=1,
            id=f"pipeline_{hour:02d}_{minute:02d}",
            replace_existing=True,
        )

    return scheduler
