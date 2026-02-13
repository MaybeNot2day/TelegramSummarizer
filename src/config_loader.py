from __future__ import annotations

import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .models import (
    ChannelConfig,
    Config,
    PipelineConfig,
    SummarizationConfig,
    TelegramConfig,
)

_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _load_env_file(env_path: Path) -> None:
    """Load .env with python-dotenv when available, else fallback parser."""
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path, override=False)
        return
    except Exception:
        pass

    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _require_env(name: str, allow_empty: bool = False) -> str:
    value = os.getenv(name)
    if value is None:
        raise ValueError(f"Missing required environment variable: {name}")
    if not allow_empty and not value.strip():
        raise ValueError(f"Environment variable is empty: {name}")
    return value


def _to_int(value: str, name: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _validate_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except Exception as exc:
        raise ValueError(f"Invalid IANA timezone: {name}") from exc


def _validate_schedule_times(schedule_times: list[str]) -> None:
    if not schedule_times:
        raise ValueError("schedule_times must be non-empty")
    for value in schedule_times:
        if not _TIME_RE.match(value):
            raise ValueError(f"Invalid schedule time '{value}', expected HH:MM")


def _coerce_model_list(value: object, field_name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list")
    return [str(item).strip() for item in value if str(item).strip()]


def _coerce_model_pricing(value: object, field_name: str) -> dict[str, dict[str, float]]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a mapping")

    pricing: dict[str, dict[str, float]] = {}
    for model_name, row in value.items():
        model = str(model_name).strip()
        if not model:
            continue
        if not isinstance(row, dict):
            raise ValueError(f"{field_name}.{model} must be a mapping with input/output")
        try:
            input_price = float(row.get("input", 0.0))
            output_price = float(row.get("output", 0.0))
        except Exception as exc:
            raise ValueError(f"{field_name}.{model} input/output must be numeric") from exc
        if input_price < 0 or output_price < 0:
            raise ValueError(f"{field_name}.{model} input/output must be >= 0")
        pricing[model] = {"input": input_price, "output": output_price}
    return pricing


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError("config.yaml root must be a mapping")
    return data


def load_config(config_path: str = "config.yaml", env_path: str = ".env") -> Config:
    _load_env_file(Path(env_path))
    data = _load_yaml(Path(config_path))

    timezone = data.get("timezone", "UTC")
    _validate_timezone(timezone)

    schedule_times = data.get("schedule_times", ["11:00", "23:30"])
    if not isinstance(schedule_times, list) or not all(isinstance(x, str) for x in schedule_times):
        raise ValueError("schedule_times must be a list of HH:MM strings")
    _validate_schedule_times(schedule_times)

    channel_rows = data.get("channels", [])
    if not isinstance(channel_rows, list) or not channel_rows:
        raise ValueError("channels must be a non-empty list")

    channels: list[ChannelConfig] = []
    seen_keys: set[str] = set()
    for row in channel_rows:
        if not isinstance(row, dict):
            raise ValueError("Each channels item must be a mapping")
        key = str(row.get("channel_key", "")).strip()
        entity = str(row.get("entity", "")).strip()
        if not key or not entity:
            raise ValueError("Each channel must include non-empty channel_key and entity")
        if key in seen_keys:
            raise ValueError(f"Duplicate channel_key: {key}")
        seen_keys.add(key)
        channels.append(ChannelConfig(channel_key=key, entity=entity))

    categories = data.get("categories", ["Crypto", "Economics", "AI", "Other"])
    if not isinstance(categories, list) or not categories:
        raise ValueError("categories must be a non-empty list")
    categories = [str(item).strip() for item in categories if str(item).strip()]
    if not categories:
        raise ValueError("categories must contain at least one non-empty value")

    summarization_raw = data.get("summarization", {}) or {}
    # Backward-compatible model config:
    # legacy: model_primary/model_fallbacks
    # split: chunk_model_*/merge_model_*
    legacy_primary = str(summarization_raw.get("model_primary", "")).strip()
    legacy_fallbacks = _coerce_model_list(
        summarization_raw.get("model_fallbacks", []),
        "summarization.model_fallbacks",
    )

    chunk_model_primary = str(summarization_raw.get("chunk_model_primary", legacy_primary)).strip()
    chunk_model_fallbacks = _coerce_model_list(
        summarization_raw.get("chunk_model_fallbacks", legacy_fallbacks),
        "summarization.chunk_model_fallbacks",
    )

    merge_model_primary = str(summarization_raw.get("merge_model_primary", legacy_primary)).strip()
    merge_model_fallbacks = _coerce_model_list(
        summarization_raw.get("merge_model_fallbacks", legacy_fallbacks),
        "summarization.merge_model_fallbacks",
    )

    if not chunk_model_primary:
        raise ValueError("summarization.chunk_model_primary must be set (or legacy model_primary)")
    if not merge_model_primary:
        raise ValueError("summarization.merge_model_primary must be set (or legacy model_primary)")

    summarization = SummarizationConfig(
        chunk_model_primary=chunk_model_primary,
        chunk_model_fallbacks=chunk_model_fallbacks,
        merge_model_primary=merge_model_primary,
        merge_model_fallbacks=merge_model_fallbacks,
        model_pricing_usd_per_million=_coerce_model_pricing(
            summarization_raw.get("model_pricing_usd_per_million", {}),
            "summarization.model_pricing_usd_per_million",
        ),
        max_messages_per_channel=int(summarization_raw.get("max_messages_per_channel", 200)),
        max_total_messages_per_run=int(summarization_raw.get("max_total_messages_per_run", 2500)),
        max_chars_per_message=int(summarization_raw.get("max_chars_per_message", 700)),
        target_chunk_input_tokens=int(summarization_raw.get("target_chunk_input_tokens", 12000)),
        chunk_concurrency=int(summarization_raw.get("chunk_concurrency", 2)),
        json_repair_retries=int(summarization_raw.get("json_repair_retries", 1)),
    )

    pipeline_raw = data.get("pipeline", {}) or {}
    pipeline = PipelineConfig(
        lock_file=str(pipeline_raw.get("lock_file", ".pipeline.lock")),
        run_timeout_seconds=int(pipeline_raw.get("run_timeout_seconds", 1800)),
        state_flush_mode=str(pipeline_raw.get("state_flush_mode", "end_of_run")),
    )

    telegram_raw = data.get("telegram", {}) or {}
    telegram = TelegramConfig(
        user_session_name=str(telegram_raw.get("user_session_name", "tg_user")),
        bot_session_name=str(telegram_raw.get("bot_session_name", "tg_bot")),
    )

    api_id = _to_int(_require_env("TELEGRAM_API_ID"), "TELEGRAM_API_ID")
    api_hash = _require_env("TELEGRAM_API_HASH")
    phone = os.getenv("TELEGRAM_PHONE") or None
    bot_token = _require_env("TELEGRAM_BOT_TOKEN")
    owner_chat_raw = _require_env("TELEGRAM_OWNER_CHAT_ID")
    owner_chat_id: int | str
    try:
        owner_chat_id = int(owner_chat_raw)
    except ValueError:
        owner_chat_id = owner_chat_raw

    anthropic_api_key = _require_env("ANTHROPIC_API_KEY")

    return Config(
        api_id=api_id,
        api_hash=api_hash,
        phone=phone,
        bot_token=bot_token,
        owner_chat_id=owner_chat_id,
        anthropic_api_key=anthropic_api_key,
        timezone=timezone,
        schedule_times=schedule_times,
        channels=channels,
        categories=categories,
        summarization=summarization,
        pipeline=pipeline,
        telegram=telegram,
    )
