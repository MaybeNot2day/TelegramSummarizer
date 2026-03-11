from __future__ import annotations

from typing import Any

from .models import Config, RunContext, Summary


async def create_bot_client(config: Config) -> Any:
    try:
        from telethon import TelegramClient
    except ImportError as exc:
        raise RuntimeError("telethon is required to create Telegram clients") from exc

    client = TelegramClient(config.telegram.bot_session_name, config.api_id, config.api_hash)
    await client.start(bot_token=config.bot_token)
    return client


async def send_summary_message(
    bot_client: Any,
    config: Config,
    text: str,
) -> None:
    """Send a plain text (HTML-formatted) Telegram message. No file attachment."""
    # Telegram HTML message limit is 4096 chars; split if needed.
    max_len = 4096
    chunks = _split_message(text, max_len)
    for chunk in chunks:
        await bot_client.send_message(
            entity=config.owner_chat_id,
            message=chunk,
            parse_mode="html",
            link_preview=False,
        )


def _split_message(text: str, max_len: int) -> list[str]:
    """Split a message on newlines so each part is within max_len."""
    if len(text) <= max_len:
        return [text]

    parts: list[str] = []
    current_lines: list[str] = []
    current_len = 0

    for line in text.splitlines(keepends=True):
        if current_len + len(line) > max_len and current_lines:
            parts.append("".join(current_lines))
            current_lines = []
            current_len = 0
        current_lines.append(line)
        current_len += len(line)

    if current_lines:
        parts.append("".join(current_lines))

    return parts or [text[:max_len]]
