from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import _owner_matches_event, resolve_env_path, verify_runtime_dependencies


class MainEnvResolutionTests(unittest.TestCase):
    def test_explicit_env_wins(self) -> None:
        self.assertEqual(resolve_env_path("custom.env"), "custom.env")

    def test_prefers_dotenv_local_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                import os

                os.chdir(tmp)
                Path(".env.local").write_text("X=1\n", encoding="utf-8")
                self.assertEqual(resolve_env_path(None), ".env.local")
            finally:
                os.chdir(cwd)

    def test_falls_back_to_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                import os

                os.chdir(tmp)
                self.assertEqual(resolve_env_path(None), ".env")
            finally:
                os.chdir(cwd)

    def test_verify_runtime_dependencies_raises_when_missing(self) -> None:
        def fake_find_spec(name: str):
            if name == "telethon":
                return None
            return object()

        with patch("main.importlib.util.find_spec", side_effect=fake_find_spec):
            with self.assertRaises(RuntimeError) as exc:
                verify_runtime_dependencies()

        self.assertIn("Missing required dependencies", str(exc.exception))
        self.assertIn("telethon", str(exc.exception))

    def test_verify_runtime_dependencies_ok_when_all_present(self) -> None:
        with patch("main.importlib.util.find_spec", return_value=object()):
            verify_runtime_dependencies()

    def test_owner_matches_event_numeric_chat_id(self) -> None:
        class Event:
            chat_id = 123
            sender_id = 456

        self.assertTrue(_owner_matches_event(Event(), 123))
        self.assertFalse(_owner_matches_event(Event(), 789))


if __name__ == "__main__":
    unittest.main()
