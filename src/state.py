from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_state() -> dict[str, Any]:
    return {
        "last_message_ids": {},
        "sent_run_ids": [],
        "channels_override": [],
        "recent_topic_signatures": [],
        "recent_headlines": [],
        "updated_at": _utc_now_iso(),
    }


def _normalize_state(state: dict[str, Any], max_run_ids: int = 30) -> dict[str, Any]:
    result = default_state()

    last_message_ids = state.get("last_message_ids", {})
    if isinstance(last_message_ids, dict):
        normalized_ids: dict[str, int] = {}
        for key, value in last_message_ids.items():
            try:
                normalized_ids[str(key)] = int(value)
            except Exception:
                continue
        result["last_message_ids"] = normalized_ids

    sent_run_ids = state.get("sent_run_ids", [])
    if isinstance(sent_run_ids, list):
        deduped: list[str] = []
        seen: set[str] = set()
        for item in sent_run_ids:
            run_id = str(item).strip()
            if run_id and run_id not in seen:
                seen.add(run_id)
                deduped.append(run_id)
        result["sent_run_ids"] = deduped[-max_run_ids:]

    channels_override = state.get("channels_override", [])
    if isinstance(channels_override, list):
        normalized_channels: list[dict[str, str]] = []
        seen_keys: set[str] = set()
        for item in channels_override:
            if not isinstance(item, dict):
                continue
            key = str(item.get("channel_key", "")).strip()
            entity = str(item.get("entity", "")).strip()
            if not key or not entity or key in seen_keys:
                continue
            seen_keys.add(key)
            normalized_channels.append({"channel_key": key, "entity": entity})
        result["channels_override"] = normalized_channels

    topic_signatures = state.get("recent_topic_signatures", [])
    if isinstance(topic_signatures, list):
        deduped_signatures: list[str] = []
        seen_signatures: set[str] = set()
        for item in topic_signatures:
            value = str(item).strip()
            if not value or value in seen_signatures:
                continue
            seen_signatures.add(value)
            deduped_signatures.append(value)
        result["recent_topic_signatures"] = deduped_signatures[-500:]

    recent_headlines = state.get("recent_headlines", [])
    if isinstance(recent_headlines, list):
        deduped_headlines: list[str] = []
        seen_headlines: set[str] = set()
        for item in recent_headlines:
            value = str(item).strip()
            if not value or value in seen_headlines:
                continue
            seen_headlines.add(value)
            deduped_headlines.append(value)
        result["recent_headlines"] = deduped_headlines[-200:]

    updated_at = state.get("updated_at")
    if isinstance(updated_at, str) and updated_at.strip():
        result["updated_at"] = updated_at

    return result


def load_state(path: str = "state.json", max_run_ids: int = 30) -> dict[str, Any]:
    state_path = Path(path)
    if not state_path.exists():
        return default_state()

    try:
        with state_path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        if not isinstance(raw, dict):
            raise ValueError("state file must be a JSON object")
        return _normalize_state(raw, max_run_ids=max_run_ids)
    except Exception:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = state_path.with_name(f"{state_path.name}.bak.{timestamp}")
        try:
            os.replace(state_path, backup_path)
        except Exception:
            pass
        return default_state()


def save_state(state: dict[str, Any], path: str = "state.json", max_run_ids: int = 30) -> None:
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    normalized = _normalize_state(state, max_run_ids=max_run_ids)
    normalized["updated_at"] = _utc_now_iso()

    fd, temp_path = tempfile.mkstemp(prefix=".state.", suffix=".tmp", dir=str(state_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(normalized, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_path, state_path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def get_last_message_id(state: dict[str, Any], channel_key: str) -> int:
    try:
        return int(state.get("last_message_ids", {}).get(channel_key, 0))
    except Exception:
        return 0


def set_last_message_id(state: dict[str, Any], channel_key: str, message_id: int) -> None:
    state.setdefault("last_message_ids", {})[channel_key] = int(message_id)


def is_run_sent(state: dict[str, Any], run_id: str) -> bool:
    return run_id in state.get("sent_run_ids", [])


def mark_run_sent(state: dict[str, Any], run_id: str, max_run_ids: int = 30) -> None:
    run_id = run_id.strip()
    if not run_id:
        return

    sent_run_ids = list(state.get("sent_run_ids", []))
    if run_id not in sent_run_ids:
        sent_run_ids.append(run_id)
    state["sent_run_ids"] = sent_run_ids[-max_run_ids:]
