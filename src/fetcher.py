from __future__ import annotations

import asyncio
import random
from datetime import datetime, timezone
from typing import Any

from .models import Config, FetchResult, Message


def _is_transient_telegram_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    transient_markers = (
        "timeout",
        "temporar",
        "flood",
        "network",
        "connection",
        "ratelimit",
    )
    return any(marker in name or marker in message for marker in transient_markers)


def _normalize_text(raw_text: str, is_forwarded: bool, is_reply: bool, max_chars: int) -> str:
    text = " ".join(raw_text.split())
    if max_chars > 0 and len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + "…"

    markers: list[str] = []
    if is_forwarded:
        markers.append("[forwarded]")
    if is_reply:
        markers.append("[reply]")

    if markers:
        return f"{' '.join(markers)} {text}".strip()
    return text


async def create_user_client(config: Config) -> Any:
    try:
        from telethon import TelegramClient
    except ImportError as exc:
        raise RuntimeError("telethon is required to create Telegram clients") from exc

    client = TelegramClient(config.telegram.user_session_name, config.api_id, config.api_hash)
    await client.start(phone=config.phone)
    return client


async def _fetch_channel_messages_once(
    client: Any,
    channel_key: str,
    entity: str,
    last_id: int,
    max_messages: int,
    max_chars: int,
    window_start: datetime | None,
    window_end: datetime | None,
) -> tuple[list[Message], int]:
    messages: list[Message] = []
    highest_id = last_id

    async for raw in client.iter_messages(entity, min_id=last_id, limit=max_messages, reverse=False):
        text = getattr(raw, "message", None) or getattr(raw, "text", None) or ""
        raw_id = int(getattr(raw, "id", 0) or 0)
        if raw_id <= 0:
            continue
        highest_id = max(highest_id, raw_id)

        raw_date = getattr(raw, "date", None)
        date = raw_date if isinstance(raw_date, datetime) else datetime.now(timezone.utc)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        # iter_messages(reverse=False) yields newest->oldest; once below window_start we can stop.
        if window_start is not None and date < window_start:
            break
        if window_end is not None and date > window_end:
            continue

        if not text or not str(text).strip():
            # Skip media-only messages with no text/caption.
            continue

        is_forwarded = bool(getattr(raw, "fwd_from", None))
        is_reply = bool(getattr(raw, "reply_to", None))
        normalized_text = _normalize_text(str(text), is_forwarded, is_reply, max_chars)

        messages.append(
            Message(
                channel_key=channel_key,
                channel_name=channel_key,
                message_id=raw_id,
                date=date,
                text=normalized_text,
                is_forwarded=is_forwarded,
                is_reply=is_reply,
            )
        )

    return messages, highest_id


async def _fetch_channel_messages_with_retry(
    client: Any,
    channel_key: str,
    entity: str,
    last_id: int,
    max_messages: int,
    max_chars: int,
    window_start: datetime | None,
    window_end: datetime | None,
    attempts: int = 3,
) -> tuple[list[Message], int]:
    for attempt in range(1, attempts + 1):
        try:
            return await _fetch_channel_messages_once(
                client=client,
                channel_key=channel_key,
                entity=entity,
                last_id=last_id,
                max_messages=max_messages,
                max_chars=max_chars,
                window_start=window_start,
                window_end=window_end,
            )
        except Exception as exc:
            if attempt >= attempts or not _is_transient_telegram_error(exc):
                raise
            delay = (2 ** (attempt - 1)) + random.uniform(0.0, 0.25)
            await asyncio.sleep(delay)

    return [], last_id


def _append_with_total_cap(messages: list[Message], incoming: list[Message], max_total: int) -> int:
    dropped = 0
    if max_total <= 0:
        messages.extend(incoming)
        return dropped

    for item in incoming:
        messages.append(item)
        if len(messages) > max_total:
            messages.pop(0)
            dropped += 1

    return dropped


async def fetch_new_messages(
    client: Any,
    config: Config,
    last_message_ids: dict[str, int] | None = None,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
) -> FetchResult:
    state_last_ids = dict(last_message_ids or {})
    combined: list[Message] = []
    dropped_count = 0

    for channel in config.channels:
        channel_last_id = int(state_last_ids.get(channel.channel_key, 0))
        try:
            fetched, highest_id = await _fetch_channel_messages_with_retry(
                client=client,
                channel_key=channel.channel_key,
                entity=channel.entity,
                last_id=channel_last_id,
                max_messages=config.summarization.max_messages_per_channel,
                max_chars=config.summarization.max_chars_per_message,
                window_start=window_start,
                window_end=window_end,
                attempts=3,
            )
        except Exception:
            # Per-channel error isolation: skip only this channel.
            continue

        dropped_count += _append_with_total_cap(
            messages=combined,
            incoming=fetched,
            max_total=config.summarization.max_total_messages_per_run,
        )
        state_last_ids[channel.channel_key] = max(channel_last_id, highest_id)

    return FetchResult(
        messages=combined,
        updated_last_message_ids=state_last_ids,
        dropped_message_count=dropped_count,
    )
