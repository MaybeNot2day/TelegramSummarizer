from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import unittest

from src.models import Message, RunContext
from src.summarizer import (
    CHUNK_SYSTEM_PROMPT,
    MERGE_SYSTEM_PROMPT,
    _extract_json_block,
    chunk_messages_by_tokens,
    render_summary_markdown,
    summarize_messages,
)
from tests.helpers import build_test_config


class FakeModelCaller:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def call(self, model: str, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((model, system_prompt))
        if system_prompt == CHUNK_SYSTEM_PROMPT and model == "chunk-primary-model":
            raise ValueError("model not found")

        return (
            '{"categories":{'
            '"Crypto":[{"headline":"BTC move","detail":"BTC moved up","sources":["chan:1"]}],'
            '"Economics":[],"AI":[],"Other":[]}}'
        )


class FlakyChunkCaller:
    def __init__(self) -> None:
        self.chunk_calls = 0

    async def call(self, model: str, system_prompt: str, user_prompt: str) -> str:
        if system_prompt == CHUNK_SYSTEM_PROMPT:
            self.chunk_calls += 1
            if self.chunk_calls == 1:
                raise ValueError("first chunk malformed")
        return (
            "```json\n"
            '{"categories":{"Crypto":[{"headline":"X","detail":"Y","sources":["chan:1"]}],"Economics":[],"AI":[],"Other":[]}}'
            "\n```"
        )


class SummarizerTests(unittest.IsolatedAsyncioTestCase):
    def test_extract_json_block_handles_markdown_fence(self) -> None:
        raw = "Here you go\\n```json\\n{\"categories\":{\"Crypto\":[],\"Economics\":[],\"AI\":[],\"Other\":[]}}\\n```"
        parsed = _extract_json_block(raw)
        self.assertIn("categories", parsed)

    def test_chunk_messages_by_tokens_splits(self) -> None:
        messages = [
            Message(
                channel_key="chan",
                channel_name="chan",
                message_id=i,
                date=datetime.now(timezone.utc),
                text="x" * 200,
            )
            for i in range(6)
        ]
        chunks = chunk_messages_by_tokens(messages, target_tokens=120)
        self.assertGreater(len(chunks), 1)

    async def test_summarize_uses_split_models(self) -> None:
        cfg = build_test_config()
        cfg = replace(
            cfg,
            summarization=replace(cfg.summarization, target_chunk_input_tokens=30),
        )
        messages = [
            Message(
                channel_key="chan",
                channel_name="chan",
                message_id=1,
                date=datetime.now(timezone.utc),
                text="BTC up " * 40,
            ),
            Message(
                channel_key="chan",
                channel_name="chan",
                message_id=2,
                date=datetime.now(timezone.utc),
                text="Macro update " * 40,
            ),
        ]
        ctx = RunContext(
            run_id="run-1",
            scheduled_for=datetime.now(timezone.utc),
            started_at=datetime.now(timezone.utc),
            timezone="UTC",
        )
        caller = FakeModelCaller()

        summary = await summarize_messages(messages, cfg, ctx, model_caller=caller)

        self.assertEqual(
            summary.model,
            "chunk=chunk-fallback-model (fallback after: chunk-primary-model), merge=merge-primary-model",
        )
        self.assertEqual(len(summary.categories["Crypto"]), 1)
        self.assertTrue(
            any(model == "chunk-primary-model" and prompt == CHUNK_SYSTEM_PROMPT for model, prompt in caller.calls)
        )
        self.assertTrue(
            any(model == "chunk-fallback-model" and prompt == CHUNK_SYSTEM_PROMPT for model, prompt in caller.calls)
        )
        self.assertTrue(
            any(model == "merge-primary-model" and prompt == MERGE_SYSTEM_PROMPT for model, prompt in caller.calls)
        )

    async def test_render_markdown(self) -> None:
        cfg = build_test_config()
        messages = [
            Message(
                channel_key="chan",
                channel_name="chan",
                message_id=1,
                date=datetime.now(timezone.utc),
                text="AI release",
            )
        ]
        ctx = RunContext(
            run_id="run-2",
            scheduled_for=datetime.now(timezone.utc),
            started_at=datetime.now(timezone.utc),
            timezone="UTC",
        )
        caller = FakeModelCaller()

        summary = await summarize_messages(messages, cfg, ctx, model_caller=caller)
        markdown = render_summary_markdown(summary, ctx)

        self.assertIn("# Telegram Digest", markdown)
        self.assertIn("## Crypto", markdown)

    async def test_summarize_tolerates_partial_chunk_failures(self) -> None:
        cfg = build_test_config()
        cfg = replace(
            cfg,
            summarization=replace(cfg.summarization, target_chunk_input_tokens=30),
        )
        messages = [
            Message(
                channel_key="chan",
                channel_name="chan",
                message_id=1,
                date=datetime.now(timezone.utc),
                text="BTC up " * 40,
            ),
            Message(
                channel_key="chan",
                channel_name="chan",
                message_id=2,
                date=datetime.now(timezone.utc),
                text="AI note " * 40,
            ),
        ]
        ctx = RunContext(
            run_id="run-3",
            scheduled_for=datetime.now(timezone.utc),
            started_at=datetime.now(timezone.utc),
            timezone="UTC",
        )

        summary = await summarize_messages(messages, cfg, ctx, model_caller=FlakyChunkCaller())
        self.assertGreaterEqual(len(summary.categories["Crypto"]), 1)


if __name__ == "__main__":
    unittest.main()
