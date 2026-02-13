from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class ChannelConfig:
    channel_key: str
    entity: str


@dataclass(frozen=True)
class SummarizationConfig:
    chunk_model_primary: str
    chunk_model_fallbacks: list[str] = field(default_factory=list)
    merge_model_primary: str = ""
    merge_model_fallbacks: list[str] = field(default_factory=list)
    model_pricing_usd_per_million: dict[str, dict[str, float]] = field(default_factory=dict)
    max_messages_per_channel: int = 200
    max_total_messages_per_run: int = 2500
    max_chars_per_message: int = 700
    target_chunk_input_tokens: int = 12000
    chunk_concurrency: int = 2
    json_repair_retries: int = 1


@dataclass(frozen=True)
class PipelineConfig:
    lock_file: str = ".pipeline.lock"
    run_timeout_seconds: int = 1800
    state_flush_mode: str = "end_of_run"


@dataclass(frozen=True)
class TelegramConfig:
    user_session_name: str = "tg_user"
    bot_session_name: str = "tg_bot"


@dataclass(frozen=True)
class Config:
    api_id: int
    api_hash: str
    phone: str | None
    bot_token: str
    owner_chat_id: int | str
    anthropic_api_key: str
    timezone: str
    schedule_times: list[str]
    channels: list[ChannelConfig]
    categories: list[str]
    summarization: SummarizationConfig
    pipeline: PipelineConfig
    telegram: TelegramConfig


@dataclass(frozen=True)
class Message:
    channel_key: str
    channel_name: str
    message_id: int
    date: datetime
    text: str
    is_forwarded: bool = False
    is_reply: bool = False


@dataclass(frozen=True)
class Topic:
    headline: str
    detail: str
    sources: list[str]


@dataclass(frozen=True)
class Summary:
    categories: dict[str, list[Topic]]
    model: str
    generated_at: datetime
    usage: dict[str, Any] = field(default_factory=dict)
    deduplicated_topics: int = 0
    dropped_as_seen: int = 0


@dataclass(frozen=True)
class RunContext:
    run_id: str
    scheduled_for: datetime
    started_at: datetime
    timezone: str
    window_start: datetime | None = None
    window_end: datetime | None = None
    summary_ordinal: int | None = None


@dataclass(frozen=True)
class FetchResult:
    messages: list[Message]
    updated_last_message_ids: dict[str, int]
    dropped_message_count: int = 0


JsonDict = dict[str, Any]
