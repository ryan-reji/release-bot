"""Configuration loading and environment-variable validation."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """Raised when the application configuration is invalid."""


def load_config(path: str | Path = "config.yaml") -> dict[str, Any]:
    """Load YAML configuration and validate required fields."""
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    if not isinstance(config.get("channels"), list):
        raise ConfigError("config.yaml must contain a channels list")
    if not isinstance(config.get("ai", {}), dict):
        raise ConfigError("ai must be a mapping")
    if not isinstance(config.get("hashtags", []), list):
        raise ConfigError("hashtags must be a list")

    for channel in config["channels"]:
        if not channel.get("name") or not channel.get("channel_id"):
            raise ConfigError("Each channel needs name and channel_id")
        channel.setdefault("notify", [])
        channel.setdefault("post_shorts", False)
        unknown = set(channel["notify"]) - {"discord", "telegram"}
        if unknown:
            raise ConfigError(f"Unsupported notifier(s): {', '.join(sorted(unknown))}")

    config.setdefault("voice", "Write concise, engaging release announcements.")
    config.setdefault("max_age_hours", 48)
    config.setdefault("hashtags", [])
    config.setdefault("brand_color", 0x5865F2)
    config["ai"].setdefault("provider", "openai")
    config["ai"].setdefault("model", "gpt-4o-mini")
    config["ai"].setdefault("max_tokens", 120)
    config["ai"].setdefault("temperature", 0.7)
    return config


def required_env(name: str) -> str:
    """Return a required environment variable without exposing its value."""
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"Required environment variable is not set: {name}")
    return value
