"""JSON state persistence and per-notifier deduplication."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MAX_IDS_PER_CHANNEL = 200


def load_state(path: str | Path = "state.json") -> dict[str, Any]:
    """Load state; a missing or empty file starts with an empty state."""
    state_path = Path(path)
    if not state_path.exists() or not state_path.read_text(encoding="utf-8").strip():
        return {}
    data = json.loads(state_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("state.json must contain a JSON object")
    # Migrate legacy channel_id -> [video_id, ...] state files.
    for channel_id, videos in list(data.items()):
        if isinstance(videos, list):
            data[channel_id] = {video_id: {"posted": [], "status": "legacy"} for video_id in videos}
    return data


def is_seen(state: dict[str, Any], channel_id: str, video_id: str) -> bool:
    """Return whether the video has been recorded for this channel."""
    channel = state.get(channel_id, {})
    if isinstance(channel, list):  # Backward compatibility with a simple ID list.
        return video_id in channel
    return video_id in channel


def get_status(state: dict[str, Any], channel_id: str, video_id: str) -> str:
    """Return a video record status, or an empty string when not recorded."""
    channel = state.get(channel_id, {})
    if isinstance(channel, list):
        return "legacy" if video_id in channel else ""
    record = channel.get(video_id, {})
    return str(record.get("status", "")) if isinstance(record, dict) else "legacy"


def successful_notifiers(state: dict[str, Any], channel_id: str, video_id: str) -> set[str]:
    """Return notifier names that have successfully delivered this video."""
    channel = state.get(channel_id, {})
    if isinstance(channel, list):
        return set()
    record = channel.get(video_id, {})
    if isinstance(record, dict):
        return set(record.get("posted", []))
    return set()


def record_seen(state: dict[str, Any], channel_id: str, video_id: str,
                status: str = "seen") -> None:
    """Record an intentionally skipped video (for example, a Short or old upload)."""
    channel = state.setdefault(channel_id, {})
    if isinstance(channel, list):
        channel = {item: {"posted": [], "status": "legacy"} for item in channel}
        state[channel_id] = channel
    channel.setdefault(video_id, {"posted": [], "status": status})
    channel[video_id]["status"] = status
    _trim(channel)


def record_success(state: dict[str, Any], channel_id: str, video_id: str,
                   notifier: str) -> None:
    """Record one successful notifier without losing partial-delivery state."""
    channel = state.setdefault(channel_id, {})
    if isinstance(channel, list):
        channel = {item: {"posted": [], "status": "legacy"} for item in channel}
        state[channel_id] = channel
    record = channel.setdefault(video_id, {"posted": [], "status": "pending"})
    posted = set(record.get("posted", []))
    posted.add(notifier)
    record["posted"] = sorted(posted)
    record["status"] = "posted"
    _trim(channel)


def save_state(state: dict[str, Any], path: str | Path = "state.json") -> None:
    """Write state atomically to avoid a partially-written JSON file."""
    target = Path(path)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)


def _trim(channel: dict[str, Any]) -> None:
    """Keep the most recently inserted 200 video IDs for a channel."""
    while len(channel) > MAX_IDS_PER_CHANNEL:
        del channel[next(iter(channel))]
