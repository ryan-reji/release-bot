"""Telegram Bot API notifier with photo-to-text fallback."""
from __future__ import annotations

import html
import logging
import os
from typing import Any

import requests

from .base import Notifier

LOG = logging.getLogger(__name__)


class TelegramNotifier(Notifier):
    """Publish announcements to a Telegram chat."""
    name = "telegram"

    def __init__(self, token: str | None = None, chat_id: str | None = None,
                 session: requests.Session | None = None):
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "")
        self.session = session or requests.Session()

    @staticmethod
    def escape_html(value: str) -> str:
        """Escape text for Telegram's HTML parse mode."""
        return html.escape(value, quote=False)

    def send(self, video: dict[str, Any], message: str, channel_name: str) -> bool:
        """Send a photo caption, falling back to a text message if needed."""
        if not self.token or not self.chat_id:
            LOG.error("Telegram bot token or chat ID is not configured")
            return False
        caption = (f"<b>{self.escape_html(channel_name)}</b>\n"
                   f"{self.escape_html(message)}")
        link = video["link"]
        base = f"https://api.telegram.org/bot{self.token}"
        if video.get("thumbnail"):
            try:
                response = self.session.post(f"{base}/sendPhoto", timeout=20,
                    data={"chat_id": self.chat_id, "photo": video["thumbnail"],
                          "caption": caption[:1024], "parse_mode": "HTML",
                          "reply_markup": _link_keyboard(link)})
                response.raise_for_status()
                if response.json().get("ok"):
                    return True
            except (requests.RequestException, ValueError) as exc:
                LOG.warning("Telegram photo failed; trying text fallback (%s)", type(exc).__name__)
        try:
            response = self.session.post(f"{base}/sendMessage", timeout=15,
                data={"chat_id": self.chat_id, "text": f"{caption}\n\n{self.escape_html(link)}",
                      "parse_mode": "HTML", "disable_web_page_preview": "false"})
            response.raise_for_status()
            return bool(response.json().get("ok"))
        except (requests.RequestException, ValueError) as exc:
            LOG.error("Telegram delivery failed (%s)", type(exc).__name__)
            return False

    def send_test(self, channel_name: str) -> bool:
        """Send a simple test message."""
        video = {"title": "Release Bot test", "link": "https://www.youtube.com/", "thumbnail": ""}
        return self.send(video, "Release Bot is connected.", channel_name)


def _link_keyboard(url: str) -> str:
    """Return Telegram inline-keyboard JSON for the video link."""
    import json
    return json.dumps({"inline_keyboard": [[{"text": "Watch now", "url": url}]]})
