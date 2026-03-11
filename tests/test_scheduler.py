from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from src.models import FetchResult, Message, Summary, Topic
from src.scheduler import (
    _acquire_file_lock,
    _compute_digest_window,
    _release_file_lock,
    build_run_id,
    run_pipeline,
)
from src.state import save_state
from tests.helpers import build_test_config


class SchedulerTests(unittest.IsolatedAsyncioTestCase):
    def test_build_run_id_deterministic(self) -> None:
        dt = datetime(2026, 2, 11, 11, 0, tzinfo=timezone.utc)
        self.assertEqual(build_run_id(dt), "20260211T110000+0000")

    def test_compute_digest_window_for_scheduled_slot(self) -> None:
        scheduled_for = datetime(2026, 2, 12, 11, 0, tzinfo=timezone.utc)
        start, end, ordinal = _compute_digest_window(
            scheduled_for=scheduled_for,
            schedule_label="11:00",
            schedule_times=["11:00", "23:30"],
        )
        self.assertEqual(end, scheduled_for)
        self.assertEqual(start, datetime(2026, 2, 11, 23, 30, tzinfo=timezone.utc))
        self.assertEqual(ordinal, 1)

    async def test_run_pipeline_skips_duplicate_run_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = build_test_config(lock_file=str(root / ".lock"))
            state_path = str(root / "state.json")
            output_dir = str(root / "output")

            fake_message = Message(
                channel_key="chan",
                channel_name="chan",
                message_id=1,
                date=datetime.now(timezone.utc),
                text="hello",
            )
            fetch_result = FetchResult(
                messages=[fake_message],
                updated_last_message_ids={"chan": 1},
                dropped_message_count=0,
            )
            fake_summary = Summary(
                categories={"Crypto": [Topic("h", "d", ["chan:1"])], "Economics": [], "AI": [], "Other": []},
                model="fallback-model",
                generated_at=datetime.now(timezone.utc),
            )

            with (
                patch("src.scheduler.fetch_new_messages", new=AsyncMock(return_value=fetch_result)),
                patch("src.scheduler.fetch_rss_items", new=AsyncMock(return_value=[])),
                patch("src.scheduler.fetch_prices", new=AsyncMock(return_value=[])),
                patch("src.scheduler.summarize_messages", new=AsyncMock(return_value=fake_summary)),
                patch("src.scheduler.send_summary_message", new=AsyncMock()),
            ):
                first = await run_pipeline(
                    user_client=object(),
                    bot_client=object(),
                    config=cfg,
                    schedule_label="11:00",
                    state_path=state_path,
                    output_dir=output_dir,
                )
                second = await run_pipeline(
                    user_client=object(),
                    bot_client=object(),
                    config=cfg,
                    schedule_label="11:00",
                    state_path=state_path,
                    output_dir=output_dir,
                )

        self.assertEqual(first["status"], "sent")
        self.assertEqual(second["status"], "skipped_duplicate")

    async def test_run_pipeline_uses_state_channel_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = build_test_config(lock_file=str(root / ".lock"))
            state_path = str(root / "state.json")
            output_dir = str(root / "output")
            save_state(
                {
                    "last_message_ids": {},
                    "sent_run_ids": [],
                    "channels_override": [{"channel_key": "alt", "entity": "@alt_entity"}],
                },
                state_path,
            )

            captured_channel_keys: list[str] = []

            async def fake_fetch(*, client, config, last_message_ids, window_start, window_end):
                del client, last_message_ids, window_start, window_end
                captured_channel_keys.extend(channel.channel_key for channel in config.channels)
                return FetchResult(messages=[], updated_last_message_ids={}, dropped_message_count=0)

            with patch("src.scheduler.fetch_new_messages", new=AsyncMock(side_effect=fake_fetch)):
                result = await run_pipeline(
                    user_client=object(),
                    bot_client=object(),
                    config=cfg,
                    schedule_label="11:00",
                    state_path=state_path,
                    output_dir=output_dir,
                )

        self.assertEqual(result["status"], "no_messages")
        self.assertEqual(captured_channel_keys, ["alt"])

    def test_acquire_file_lock_recovers_stale_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / ".pipeline.lock"
            lock_path.write_text("999999", encoding="utf-8")

            lock_fd = _acquire_file_lock(str(lock_path))
            self.assertIsNotNone(lock_fd)
            assert lock_fd is not None
            _release_file_lock(lock_fd, str(lock_path))
            self.assertFalse(lock_path.exists())

    def test_acquire_file_lock_respects_live_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / ".pipeline.lock"
            lock_path.write_text(str(os.getpid()), encoding="utf-8")

            lock_fd = _acquire_file_lock(str(lock_path))
            self.assertIsNone(lock_fd)


if __name__ == "__main__":
    unittest.main()
