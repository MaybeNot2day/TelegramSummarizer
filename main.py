from __future__ import annotations

import argparse
import asyncio
import json
import importlib.util
from pathlib import Path
from typing import Any

from src.config_loader import load_config
from src.fetcher import create_user_client
from src.scheduler import run_pipeline, setup_scheduler
from src.sender import create_bot_client


def _missing_dependencies() -> list[str]:
    required = {
        "telethon": "telethon",
        "anthropic": "anthropic",
        "apscheduler": "apscheduler",
        "yaml": "pyyaml",
        "dotenv": "python-dotenv",
    }
    missing: list[str] = []
    for module_name, package_name in required.items():
        if importlib.util.find_spec(module_name) is None:
            missing.append(package_name)
    return missing


def verify_runtime_dependencies() -> None:
    missing = _missing_dependencies()
    if not missing:
        return

    packages = " ".join(sorted(set(missing)))
    raise RuntimeError(
        "Missing required dependencies: "
        f"{', '.join(sorted(set(missing)))}. "
        "Install them in this interpreter with:\n"
        f"  python3 -m pip install {packages}\n"
        "or:\n"
        "  python3 -m pip install -r requirements.txt"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Telegram summarizer")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--env", default=None, help="Path to env file (auto: .env.local -> .env)")
    parser.add_argument("--state-path", default="state.json", help="Path to state file")
    parser.add_argument("--output-dir", default="output", help="Directory for markdown digests")
    parser.add_argument("--run-now", action="store_true", help="Run one pipeline cycle and exit")
    return parser.parse_args()


def resolve_env_path(explicit_env_path: str | None) -> str:
    if explicit_env_path:
        return explicit_env_path
    if Path(".env.local").exists():
        return ".env.local"
    return ".env"


async def _disconnect_client(client: Any) -> None:
    if client is None:
        return
    disconnect = getattr(client, "disconnect", None)
    if disconnect is None:
        return
    maybe_coro = disconnect()
    if asyncio.iscoroutine(maybe_coro):
        await maybe_coro


async def _async_main(args: argparse.Namespace) -> int:
    verify_runtime_dependencies()
    env_path = resolve_env_path(args.env)
    config = load_config(config_path=args.config, env_path=env_path)

    user_client = await create_user_client(config)
    bot_client = await create_bot_client(config)
    scheduler = None

    try:
        if args.run_now:
            result = await run_pipeline(
                user_client=user_client,
                bot_client=bot_client,
                config=config,
                state_path=args.state_path,
                output_dir=args.output_dir,
            )
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        async def scheduled_job(schedule_label: str | None = None) -> None:
            result = await run_pipeline(
                user_client=user_client,
                bot_client=bot_client,
                config=config,
                schedule_label=schedule_label,
                state_path=args.state_path,
                output_dir=args.output_dir,
            )
            print(json.dumps(result, sort_keys=True))

        scheduler = setup_scheduler(config, scheduled_job)
        scheduler.start()
        print(
            f"Scheduler running in timezone {config.timezone}. "
            f"Scheduled times: {', '.join(config.schedule_times)}"
        )
        print("Press Ctrl+C to exit.")

        await asyncio.Event().wait()
        return 0
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await _disconnect_client(bot_client)
        await _disconnect_client(user_client)


def main() -> int:
    args = parse_args()
    try:
        return asyncio.run(_async_main(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
