"""Discord webhook notifier."""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from typing import Any

import requests

from .base import Notifier

LOG = logging.getLogger(__name__)


class DiscordNotifier(Notifier):
    """Publish rich embeds through a Discord webhook."""
    name = "discord"

    def __init__(self, webhook_url: str | None = None,
                 session: requests.Session | None = None, brand_color: int = 0x5865F2):
        self.webhook_url = webhook_url or os.getenv("DISCORD_WEBHOOK_URL", "")
        self.session = session or requests.Session()
        self.brand_color = brand_color

    def send(self, video: dict[str, Any], message: str, channel_name: str) -> bool:
        """Send an embed, respecting Discord's retry_after on HTTP 429."""
        if not self.webhook_url:
            LOG.error("Discord webhook is not configured")
            return False
        embed: dict[str, Any] = {
            "title": video["title"][:256], "url": video["link"],
            "description": message[:4096], "color": self.brand_color,
            "author": {"name": channel_name[:256]},
            "timestamp": video["published"].astimezone(timezone.utc).isoformat(),
        }
        if video.get("thumbnail"):
            embed["thumbnail"] = {"url": video["thumbnail"]}
        payload = {"embeds": [embed]}
        for attempt in range(3):
            try:
                response = self.session.post(self.webhook_url, json=payload, timeout=15)
                if response.status_code == 429:
                    try:
                        retry_after = float(response.json().get("retry_after", 1))
                    except (ValueError, TypeError):
                        retry_after = 1.0
                    if attempt < 2:
                        time.sleep(max(0.1, min(retry_after, 30)))
                        continue
                response.raise_for_status()
                return True
            except requests.RequestException as exc:
                LOG.error("Discord delivery failed (%s)", type(exc).__name__)
                return False
        return False

    def send_test(self, channel_name: str) -> bool:
        """Send a test embed to validate the webhook."""
        now = datetime.now(timezone.utc)
        return self.send({"title": "Release Bot test", "link": "https://www.youtube.com/",
                          "published": now, "thumbnail": ""},
                         f"Release Bot is connected to {channel_name}.", channel_name)
