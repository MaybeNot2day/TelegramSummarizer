from __future__ import annotations

from datetime import datetime, timezone
import unittest

from src.models import RunContext, Summary, Topic
from src.sender import _build_caption


class SenderTests(unittest.TestCase):
    def test_build_caption_contains_date_window_and_highlights(self) -> None:
        ctx = RunContext(
            run_id="run-1",
            scheduled_for=datetime(2026, 2, 12, 11, 0, tzinfo=timezone.utc),
            started_at=datetime(2026, 2, 12, 11, 0, tzinfo=timezone.utc),
            timezone="UTC",
            window_start=datetime(2026, 2, 11, 23, 30, tzinfo=timezone.utc),
            window_end=datetime(2026, 2, 12, 11, 0, tzinfo=timezone.utc),
            summary_ordinal=1,
        )
        summary = Summary(
            categories={
                "Crypto": [Topic("BTC spikes", "Moved up", ["chan:1"])],
                "Economics": [],
                "AI": [],
                "Other": [],
            },
            model="m",
            generated_at=datetime.now(timezone.utc),
        )

        caption = _build_caption(ctx, summary)

        self.assertIn("Feb 12, 2026", caption)
        self.assertIn("1st summary", caption)
        self.assertIn("Highlights:", caption)
        self.assertIn("More details", caption)


if __name__ == "__main__":
    unittest.main()
