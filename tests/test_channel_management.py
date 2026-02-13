from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.channel_management import handle_channel_command, resolve_active_channels
from src.state import load_state
from tests.helpers import build_test_config


class ChannelManagementTests(unittest.TestCase):
    def test_add_list_remove_and_reset_channels(self) -> None:
        cfg = build_test_config()
        with tempfile.TemporaryDirectory() as tmp:
            state_path = str(Path(tmp) / "state.json")

            added = handle_channel_command("/add_channel @newsource", cfg, state_path=state_path)
            self.assertIn("Added channel", str(added))

            listed = handle_channel_command("/channels", cfg, state_path=state_path)
            self.assertIn("@newsource", str(listed))

            removed = handle_channel_command("/remove_channel @newsource", cfg, state_path=state_path)
            self.assertIn("Removed channel", str(removed))

            reset = handle_channel_command("/reset_channels", cfg, state_path=state_path)
            self.assertIn("cleared", str(reset))

            state = load_state(state_path)
            active = resolve_active_channels(cfg, state)
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0].channel_key, "chan")

    def test_add_channel_rejects_invalid_entity(self) -> None:
        cfg = build_test_config()
        with tempfile.TemporaryDirectory() as tmp:
            state_path = str(Path(tmp) / "state.json")
            response = handle_channel_command("/add_channel !!bad!!", cfg, state_path=state_path)
            self.assertIn("Invalid entity", str(response))


if __name__ == "__main__":
    unittest.main()
