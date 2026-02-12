from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import unittest

from src.fetcher import fetch_new_messages
from tests.helpers import build_test_config


@dataclass
class FakeRawMessage:
    id: int
    message: str
    date: datetime
    fwd_from: object | None = None
    reply_to: object | None = None


class FakeClient:
    def __init__(self, messages: list[FakeRawMessage]) -> None:
        self._messages = messages

    async def iter_messages(self, entity: str, min_id: int, limit: int, reverse: bool):
        filtered = [m for m in self._messages if m.id > min_id][:limit]
        for message in filtered:
            yield message


class FetcherTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetches_and_marks_forward_reply(self) -> None:
        cfg = build_test_config()
        cfg = cfg.__class__(**{**cfg.__dict__, "summarization": cfg.summarization.__class__(**{**cfg.summarization.__dict__, "max_chars_per_message": 500})})
        client = FakeClient(
            [
                FakeRawMessage(
                    id=1,
                    message="hello world",
                    date=datetime.now(timezone.utc),
                    fwd_from=object(),
                    reply_to=object(),
                )
            ]
        )

        result = await fetch_new_messages(client, cfg, {"chan": 0})

        self.assertEqual(len(result.messages), 1)
        self.assertIn("[forwarded]", result.messages[0].text)
        self.assertIn("[reply]", result.messages[0].text)
        self.assertEqual(result.updated_last_message_ids["chan"], 1)

    async def test_fetch_filters_by_window(self) -> None:
        cfg = build_test_config()
        now = datetime.now(timezone.utc)
        client = FakeClient(
            [
                FakeRawMessage(id=3, message="fresh", date=now),
                FakeRawMessage(id=2, message="older", date=now - timedelta(hours=8)),
                FakeRawMessage(id=1, message="stale", date=now - timedelta(hours=20)),
            ]
        )

        start = now - timedelta(hours=4)
        result = await fetch_new_messages(client, cfg, {"chan": 0}, window_start=start, window_end=now)

        self.assertEqual(len(result.messages), 1)
        self.assertEqual(result.messages[0].message_id, 3)


if __name__ == "__main__":
    unittest.main()
