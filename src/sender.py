from __future__ import annotations

from pathlib import Path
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


def write_summary_file(markdown: str, output_dir: str, run_context: RunContext) -> Path:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)

    stamp = run_context.scheduled_for.strftime("%Y-%m-%d_%H-%M")
    path = directory / f"summary_{stamp}_{run_context.run_id}.md"
    path.write_text(markdown, encoding="utf-8")
    return path


async def send_summary_file(
    bot_client: Any,
    config: Config,
    file_path: Path,
    run_context: RunContext,
    summary: Summary,
) -> None:
    caption = _build_caption(run_context, summary)

    await bot_client.send_file(
        entity=config.owner_chat_id,
        file=str(file_path),
        caption=caption,
    )


def _ordinal(n: int) -> str:
    if 10 <= (n % 100) <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _top_headlines(summary: Summary, limit: int = 3) -> list[str]:
    headlines: list[str] = []
    for topics in summary.categories.values():
        for topic in topics:
            value = topic.headline.strip()
            if value:
                headlines.append(value)
            if len(headlines) >= limit:
                return headlines
    return headlines


def _build_caption(run_context: RunContext, summary: Summary) -> str:
    day_label = run_context.scheduled_for.strftime("%b %d, %Y")
    ordinal_text = "Digest"
    if run_context.summary_ordinal is not None:
        ordinal_text = f"{_ordinal(run_context.summary_ordinal)} summary"

    highlights = _top_headlines(summary, limit=3)
    parts: list[str] = [f"{day_label} {ordinal_text}: key updates are ready."]

    if run_context.window_start and run_context.window_end:
        parts.append(
            "Window: "
            f"{run_context.window_start.strftime('%H:%M')} - {run_context.window_end.strftime('%H:%M')} "
            f"({run_context.timezone})"
        )

    if highlights:
        parts.append("Highlights: " + "; ".join(highlights) + ".")

    parts.append("More details are in the attached markdown file.")
    caption = "\n".join(parts)
    if len(caption) > 1000:
        caption = caption[:997].rstrip() + "..."
    return caption
