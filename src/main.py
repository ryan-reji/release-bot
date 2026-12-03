"""Release Bot command-line orchestration."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from typing import Any

import requests

from ai import generate_announcement
from config import ConfigError, load_config
from notifiers.discord import DiscordNotifier
from notifiers.telegram import TelegramNotifier
from state import (get_status, is_seen, load_state, record_seen, record_success,
                   save_state, successful_notifiers)
from youtube import fetch_feed, is_short, is_too_old, parse_feed

LOG = logging.getLogger("release_bot")


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(description="Announce new YouTube uploads to Discord and Telegram.")
    parser.add_argument("--config", default="config.yaml", help="Path to YAML config")
    parser.add_argument("--state", default="state.json", help="Path to JSON state")
    parser.add_argument("--dry-run", action="store_true", help="Preview without sending or saving state")
    parser.add_argument("--seed", action="store_true", help="Mark current channel uploads as seen")
    parser.add_argument("--force", metavar="VIDEO_ID", help="Post one video regardless of state/age/Shorts")
    parser.add_argument("--test-notify", action="store_true", help="Send a test to configured destinations")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser


def create_notifiers(config: dict[str, Any]) -> dict[str, Any]:
    """Create notifier instances; credentials are read from environment variables."""
    return {
        "discord": DiscordNotifier(brand_color=int(config.get("brand_color", 0x5865F2))),
        "telegram": TelegramNotifier(),
    }


def run(args: argparse.Namespace) -> int:
    """Run one polling cycle and return a process exit code."""
    config = load_config(args.config)
    state = load_state(args.state)
    notifiers = create_notifiers(config)
    if args.test_notify:
        return _test_notifiers(config, notifiers)

    checked = found = posted = skipped_shorts = errors = 0
    changed = False
    session = requests.Session()
    now = datetime.now(timezone.utc)

    for channel in config["channels"]:
        checked += 1
        channel_id = channel["channel_id"]
        name = channel["name"]
        try:
            videos = parse_feed(fetch_feed(channel_id, session=session))
            if args.force:
                videos = [video for video in videos if video["video_id"] == args.force]
            videos.sort(key=lambda video: video["published"])
            if args.seed:
                for video in videos:
                    if not is_seen(state, channel_id, video["video_id"]):
                        record_seen(state, channel_id, video["video_id"], "seeded")
                        changed = True
                LOG.info("Seeded %s current uploads for %s", len(videos), name)
                continue

            for video in videos:
                video_id = video["video_id"]
                if not args.force and is_too_old(video, int(config["max_age_hours"]), now):
                    if not is_seen(state, channel_id, video_id):
                        record_seen(state, channel_id, video_id, "too_old")
                        changed = True
                    continue
                if not args.force and get_status(state, channel_id, video_id) in {"short", "too_old", "seeded"}:
                    continue

                if not args.force and not channel.get("post_shorts", False):
                    if is_short(video_id, session=session):
                        record_seen(state, channel_id, video_id, "short")
                        changed = True
                        skipped_shorts += 1
                        found += 1
                        continue

                targets = [name for name in channel.get("notify", []) if name in notifiers]
                if not targets:
                    LOG.warning("No notifiers configured for channel %s", name)
                    errors += 1
                    continue
                already_posted = successful_notifiers(state, channel_id, video_id)
                pending = targets if args.force else [target for target in targets if target not in already_posted]
                if not pending:
                    continue
                found += 1

                announcement = generate_announcement(video, config["voice"], config["ai"], config["hashtags"])
                if args.dry_run:
                    print(f"[DRY RUN] {name}: {video['title']}\n  {announcement}\n  {video['link']}\n  targets: {', '.join(pending)}")
                    continue

                successes = 0
                for target in pending:
                    try:
                        ok = notifiers[target].send(video, announcement, name)
                    except Exception as exc:
                        LOG.error("%s delivery raised %s for %s", target, type(exc).__name__, video_id)
                        ok = False
                    if ok:
                        record_success(state, channel_id, video_id, target)
                        changed = True
                        successes += 1
                    else:
                        errors += 1
                        LOG.error("Delivery failed: channel=%s video=%s notifier=%s", name, video_id, target)
                if successes:
                    posted += 1
                    if len(pending) > successes:
                        LOG.warning("Partial delivery: %s succeeded; failed destination(s) will retry next run", video_id)
        except Exception as exc:
            errors += 1
            LOG.exception("Channel %s failed (%s)", name, type(exc).__name__)
            continue

    if changed and not args.dry_run:
        save_state(state, args.state)
    LOG.info("checked %d channels, found %d new, posted %d, skipped %d shorts, errors %d",
             checked, found, posted, skipped_shorts, errors)
    return 1 if checked > 0 and errors >= checked and posted == 0 else 0


def _test_notifiers(config: dict[str, Any], notifiers: dict[str, Any]) -> int:
    """Send one test message per distinct configured notifier."""
    destinations = {destination for channel in config["channels"] for destination in channel.get("notify", [])}
    failed = 0
    for destination in sorted(destinations):
        try:
            ok = notifiers[destination].send_test("Release Bot")
        except Exception as exc:
            LOG.error("Test notification failed for %s (%s)", destination, type(exc).__name__)
            ok = False
        if ok:
            LOG.info("Test notification sent: %s", destination)
        else:
            failed += 1
    return 1 if failed else 0


def main() -> int:
    """Parse arguments, configure logging, and run the bot."""
    args = build_parser().parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        return run(args)
    except (ConfigError, ValueError, OSError) as exc:
        LOG.error("Startup failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
