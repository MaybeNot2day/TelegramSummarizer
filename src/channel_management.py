from __future__ import annotations

import re
import shlex
from dataclasses import asdict

from .models import ChannelConfig, Config
from .state import load_state, save_state

_STATE_KEY = "channels_override"
_ENTITY_RE = re.compile(r"^[A-Za-z0-9_]{4,}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_\-]{1,63}$")


def _entity_to_key(entity: str) -> str:
    base = entity.lstrip("@").strip()
    base = re.sub(r"[^A-Za-z0-9_]+", "_", base).strip("_")
    if not base:
        return "channel"
    return base


def _normalize_entity(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("entity cannot be empty")

    value = re.sub(r"^https?://", "", value, flags=re.IGNORECASE)
    value = re.sub(r"^t\.me/", "", value, flags=re.IGNORECASE)
    value = value.strip("/")
    if value.startswith("@"):
        value = value[1:]

    if not _ENTITY_RE.match(value):
        raise ValueError("entity must be a Telegram username, e.g. @channelname")
    return f"@{value}"


def _normalize_key(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("channel_key cannot be empty")
    if not _KEY_RE.match(value):
        raise ValueError("channel_key must match [A-Za-z0-9_][A-Za-z0-9_-]{1,63}")
    return value


def _coerce_override_channels(state: dict, fallback: list[ChannelConfig]) -> list[ChannelConfig]:
    raw_rows = state.get(_STATE_KEY)
    if not isinstance(raw_rows, list) or not raw_rows:
        return list(fallback)

    channels: list[ChannelConfig] = []
    seen_keys: set[str] = set()
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("channel_key", "")).strip()
        entity = str(row.get("entity", "")).strip()
        if not key or not entity or key in seen_keys:
            continue
        seen_keys.add(key)
        channels.append(ChannelConfig(channel_key=key, entity=entity))

    return channels or list(fallback)


def resolve_active_channels(config: Config, state: dict) -> list[ChannelConfig]:
    return _coerce_override_channels(state, config.channels)


def set_channels_override(state: dict, channels: list[ChannelConfig]) -> None:
    state[_STATE_KEY] = [asdict(channel) for channel in channels]


def _format_channels(channels: list[ChannelConfig]) -> str:
    if not channels:
        return "No channels configured."

    lines = [f"Channels ({len(channels)}):"]
    for channel in channels:
        lines.append(f"- {channel.channel_key} -> {channel.entity}")
    return "\n".join(lines)


def handle_channel_command(command_text: str, config: Config, state_path: str = "state.json") -> str | None:
    text = command_text.strip()
    if not text.startswith("/"):
        return None

    try:
        parts = shlex.split(text)
    except ValueError:
        return "Invalid command syntax."
    if not parts:
        return None

    cmd = parts[0].lower()
    state = load_state(state_path)
    channels = resolve_active_channels(config, state)

    if cmd in {"/channels", "/list_channels"}:
        return _format_channels(channels)

    if cmd == "/add_channel":
        if len(parts) < 2:
            return "Usage: /add_channel <@entity|t.me/entity> [channel_key]"
        try:
            entity = _normalize_entity(parts[1])
        except ValueError as exc:
            return f"Invalid entity: {exc}"

        if len(parts) >= 3:
            try:
                key = _normalize_key(parts[2])
            except ValueError as exc:
                return f"Invalid channel_key: {exc}"
        else:
            candidate = _entity_to_key(entity)
            key = candidate
            idx = 2
            existing = {item.channel_key for item in channels}
            while key in existing:
                key = f"{candidate}_{idx}"
                idx += 1

        if any(item.channel_key == key for item in channels):
            return f"Channel key '{key}' already exists."
        if any(item.entity.lower() == entity.lower() for item in channels):
            return f"Entity '{entity}' already exists."

        channels.append(ChannelConfig(channel_key=key, entity=entity))
        set_channels_override(state, channels)
        save_state(state, state_path)
        return f"Added channel: {key} -> {entity}"

    if cmd == "/remove_channel":
        if len(parts) != 2:
            return "Usage: /remove_channel <channel_key|@entity>"
        needle = parts[1].strip()
        if not needle:
            return "Usage: /remove_channel <channel_key|@entity>"

        removed = None
        normalized_entity = needle.lower().lstrip("@")
        kept: list[ChannelConfig] = []
        for channel in channels:
            entity_clean = channel.entity.lower().lstrip("@")
            if removed is None and (
                channel.channel_key == needle
                or channel.entity.lower() == needle.lower()
                or entity_clean == normalized_entity
            ):
                removed = channel
                continue
            kept.append(channel)

        if removed is None:
            return f"Channel not found: {needle}"
        if not kept:
            return "Refusing to remove the last channel."

        set_channels_override(state, kept)
        save_state(state, state_path)
        return f"Removed channel: {removed.channel_key} -> {removed.entity}"

    if cmd == "/reset_channels":
        state.pop(_STATE_KEY, None)
        save_state(state, state_path)
        return "Channel overrides cleared. Using config.yaml channels."

    if cmd in {"/help", "/channels_help"}:
        return (
            "Commands:\n"
            "- /channels\n"
            "- /add_channel <@entity|t.me/entity> [channel_key]\n"
            "- /remove_channel <channel_key|@entity>\n"
            "- /reset_channels"
        )

    return None
