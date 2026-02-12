from __future__ import annotations

from src.models import (
    ChannelConfig,
    Config,
    PipelineConfig,
    SummarizationConfig,
    TelegramConfig,
)


def build_test_config(lock_file: str = ".pipeline.lock") -> Config:
    return Config(
        api_id=123,
        api_hash="hash",
        phone="+10000000000",
        bot_token="token",
        owner_chat_id=12345,
        anthropic_api_key="key",
        timezone="UTC",
        schedule_times=["11:00", "23:30"],
        channels=[ChannelConfig(channel_key="chan", entity="@chan")],
        categories=["Crypto", "Economics", "AI", "Other"],
        summarization=SummarizationConfig(
            chunk_model_primary="chunk-primary-model",
            chunk_model_fallbacks=["chunk-fallback-model"],
            merge_model_primary="merge-primary-model",
            merge_model_fallbacks=["merge-fallback-model"],
            max_messages_per_channel=200,
            max_total_messages_per_run=2500,
            max_chars_per_message=700,
            target_chunk_input_tokens=12000,
            chunk_concurrency=2,
            json_repair_retries=1,
        ),
        pipeline=PipelineConfig(
            lock_file=lock_file,
            run_timeout_seconds=1800,
            state_flush_mode="end_of_run",
        ),
        telegram=TelegramConfig(user_session_name="tg_user", bot_session_name="tg_bot"),
    )
