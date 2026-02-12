from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.state import (
    default_state,
    get_last_message_id,
    is_run_sent,
    load_state,
    mark_run_sent,
    save_state,
    set_last_message_id,
)


class StateTests(unittest.TestCase):
    def test_load_missing_returns_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = load_state(str(Path(tmp) / "state.json"))
        self.assertEqual(state["last_message_ids"], {})
        self.assertEqual(state["sent_run_ids"], [])

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            state = default_state()
            set_last_message_id(state, "chan", 99)
            mark_run_sent(state, "run-1", max_run_ids=30)
            save_state(state, str(state_path))

            reloaded = load_state(str(state_path))

        self.assertEqual(get_last_message_id(reloaded, "chan"), 99)
        self.assertTrue(is_run_sent(reloaded, "run-1"))

    def test_corrupt_state_file_is_backed_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_path = root / "state.json"
            state_path.write_text("{not-json", encoding="utf-8")

            state = load_state(str(state_path))

            backups = list(root.glob("state.json.bak.*"))

        self.assertEqual(state["last_message_ids"], {})
        self.assertGreaterEqual(len(backups), 1)

    def test_mark_run_sent_is_bounded(self) -> None:
        state = default_state()
        for i in range(40):
            mark_run_sent(state, f"run-{i}", max_run_ids=30)
        self.assertEqual(len(state["sent_run_ids"]), 30)
        self.assertEqual(state["sent_run_ids"][0], "run-10")


if __name__ == "__main__":
    unittest.main()
