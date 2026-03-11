from __future__ import annotations

from datetime import datetime, timezone
import unittest

from src.models import RunContext, Summary, Topic
from src.sender import _split_message


class SenderTests(unittest.TestCase):
    def test_split_message_short_returns_single_chunk(self) -> None:
        text = "Hello world"
        chunks = _split_message(text, max_len=100)
        self.assertEqual(chunks, ["Hello world"])

    def test_split_message_long_splits_on_newlines(self) -> None:
        lines = [f"line {i}" for i in range(50)]
        text = "\n".join(lines)
        chunks = _split_message(text, max_len=100)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 100 + max(len(l) + 1 for l in lines))

    def test_split_message_reassembled_equals_original(self) -> None:
        lines = [f"line {i}" for i in range(30)]
        text = "\n".join(lines)
        chunks = _split_message(text, max_len=50)
        reassembled = "".join(chunks)
        self.assertEqual(reassembled, text)


if __name__ == "__main__":
    unittest.main()
