from __future__ import annotations

import os
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from src.config_loader import load_config


BASE_ENV = {
    "TELEGRAM_API_ID": "123456",
    "TELEGRAM_API_HASH": "hash",
    "TELEGRAM_PHONE": "+15550000000",
    "TELEGRAM_BOT_TOKEN": "bot:token",
    "TELEGRAM_OWNER_CHAT_ID": "1234",
    "ANTHROPIC_API_KEY": "test-key",
}


class ConfigLoaderTests(unittest.TestCase):
    def _write_config(self, directory: Path, extra: str = "") -> Path:
        config = textwrap.dedent(
            f"""
            timezone: America/Los_Angeles
            schedule_times:
              - "11:00"
              - "23:30"
            categories: [Crypto, Economics, AI, Other]
            channels:
              - channel_key: one
                entity: "@channel1"
            summarization:
              model_primary: claude-sonnet-4-5-20250929
            {extra}
            """
        ).strip() + "\n"
        path = directory / "config.yaml"
        path.write_text(config, encoding="utf-8")
        return path

    def test_load_config_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = self._write_config(root)
            env_path = root / ".env"
            env_path.write_text("", encoding="utf-8")

            with patch.dict(os.environ, BASE_ENV, clear=True):
                cfg = load_config(str(config_path), str(env_path))

        self.assertEqual(cfg.api_id, 123456)
        self.assertEqual(cfg.timezone, "America/Los_Angeles")
        self.assertEqual(cfg.schedule_times, ["11:00", "23:30"])
        self.assertEqual(cfg.channels[0].channel_key, "one")
        self.assertEqual(cfg.summarization.chunk_model_primary, "claude-sonnet-4-5-20250929")
        self.assertEqual(cfg.summarization.merge_model_primary, "claude-sonnet-4-5-20250929")

    def test_load_config_split_models_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.yaml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    timezone: America/Los_Angeles
                    schedule_times: ["11:00"]
                    categories: [Crypto, Economics, AI, Other]
                    channels:
                      - channel_key: one
                        entity: "@channel1"
                    summarization:
                      chunk_model_primary: claude-haiku-4-5-20251001
                      chunk_model_fallbacks: [claude-haiku-4-5-latest]
                      merge_model_primary: claude-opus-4-5-20250929
                      merge_model_fallbacks: [claude-opus-4-5-latest]
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, BASE_ENV, clear=True):
                cfg = load_config(str(config_path))

        self.assertEqual(cfg.summarization.chunk_model_primary, "claude-haiku-4-5-20251001")
        self.assertEqual(cfg.summarization.merge_model_primary, "claude-opus-4-5-20250929")
        self.assertEqual(cfg.summarization.chunk_model_fallbacks, ["claude-haiku-4-5-latest"])
        self.assertEqual(cfg.summarization.merge_model_fallbacks, ["claude-opus-4-5-latest"])

    def test_load_config_model_pricing_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.yaml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    timezone: America/Los_Angeles
                    schedule_times: ["11:00"]
                    categories: [Crypto, Economics, AI, Other]
                    channels:
                      - channel_key: one
                        entity: "@channel1"
                    summarization:
                      model_primary: claude-sonnet-4-5-20250929
                      model_pricing_usd_per_million:
                        claude-haiku-4-5:
                          input: 1.0
                          output: 5.0
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, BASE_ENV, clear=True):
                cfg = load_config(str(config_path))

        self.assertIn("claude-haiku-4-5", cfg.summarization.model_pricing_usd_per_million)

    def test_invalid_timezone_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.yaml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    timezone: Not/AZone
                    schedule_times: ["11:00"]
                    categories: [Crypto]
                    channels:
                      - channel_key: one
                        entity: "@channel1"
                    summarization:
                      model_primary: claude-sonnet-4-5-20250929
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, BASE_ENV, clear=True):
                with self.assertRaises(ValueError):
                    load_config(str(config_path))

    def test_duplicate_channel_key_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.yaml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    timezone: America/Los_Angeles
                    schedule_times: ["11:00"]
                    categories: [Crypto]
                    channels:
                      - channel_key: dup
                        entity: "@a"
                      - channel_key: dup
                        entity: "@b"
                    summarization:
                      model_primary: claude-sonnet-4-5-20250929
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, BASE_ENV, clear=True):
                with self.assertRaises(ValueError):
                    load_config(str(config_path))


if __name__ == "__main__":
    unittest.main()
