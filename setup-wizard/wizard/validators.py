"""Validation helpers for Discord, Telegram and supported LLM providers."""
from __future__ import annotations

import re
from typing import Any

import requests

DISCORD_RE = re.compile(
    r"^https://(?:discord\.com|discordapp\.com)/api/webhooks/\d+/[A-Za-z0-9._-]+/?$"
)
OPENAI_MODELS = ["gpt-4o-mini", "gpt-4.1-mini"]
GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]


class ValidationError(Exception):
    """Raised when a user-provided integration credential is invalid."""


def validate_discord_url(url: str) -> bool:
    """Return whether a string has the expected Discord webhook URL shape."""
    return bool(DISCORD_RE.fullmatch(url.strip()))


def test_discord_webhook(url: str, session: requests.Session | None = None) -> dict[str, Any]:
    """Check a webhook and return its channel metadata without exposing its URL."""
    if not validate_discord_url(url):
        raise ValidationError("That doesn't look like a Discord webhook URL. Copy the full URL from Discord.")
    client = session or requests.Session()
    try:
        response = client.get(url.strip(), timeout=12)
    except requests.RequestException as exc:
        raise ValidationError("Discord couldn't be reached. Check your internet connection and try again.") from exc
    if response.status_code in (401, 404):
        raise ValidationError("Discord rejected that webhook. Create a new webhook and copy its full URL.")
    if not response.ok:
        raise ValidationError("Discord couldn't validate that webhook right now. Please try again.")
    try:
        return response.json()
    except ValueError:
        return {}


def send_discord_test(url: str, session: requests.Session | None = None) -> None:
    """Send a harmless test message to a validated Discord webhook."""
    client = session or requests.Session()
    try:
        response = client.post(url, json={"content": "Release Bot is connected"}, timeout=12)
    except requests.RequestException as exc:
        raise ValidationError("The test message couldn't be sent. Check the webhook and try again.") from exc
    if response.status_code not in (200, 204):
        raise ValidationError("Discord did not accept the test message. Check webhook permissions.")


def telegram_get_me(token: str, session: requests.Session | None = None) -> dict[str, Any]:
    """Validate a Telegram bot token using getMe."""
    client = session or requests.Session()
    try:
        response = client.get(f"https://api.telegram.org/bot{token}/getMe", timeout=12)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ValidationError("Telegram couldn't be reached. Check the bot token and try again.") from exc
    if not response.ok or not data.get("ok"):
        raise ValidationError("Telegram rejected that bot token. Copy it again from @BotFather.")
    return data["result"]


def telegram_updates(token: str, session: requests.Session | None = None) -> list[dict[str, Any]]:
    """Fetch recent Telegram updates so the user can select a chat."""
    client = session or requests.Session()
    try:
        response = client.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=12)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ValidationError("Couldn't check Telegram messages. Send a message to your bot and try again.") from exc
    if not response.ok or not data.get("ok"):
        raise ValidationError("Telegram couldn't return updates. Check the bot token and try again.")
    return data.get("result", [])


def telegram_send_test(token: str, chat_id: str, session: requests.Session | None = None) -> None:
    """Send a Telegram connection test."""
    client = session or requests.Session()
    try:
        response = client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                               json={"chat_id": chat_id, "text": "Release Bot is connected"},
                               timeout=12)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ValidationError("The Telegram test message couldn't be sent. Check the chat ID.") from exc
    if not response.ok or not data.get("ok"):
        raise ValidationError("Telegram couldn't send to that chat. Add the bot as an administrator and check the chat ID.")


def test_llm(provider: str, api_key: str, model: str,
             session: requests.Session | None = None) -> None:
    """Make a tiny completion request to confirm that an AI key works."""
    client = session or requests.Session()
    try:
        if provider == "OpenAI":
            response = client.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": [{"role": "user", "content": "Reply with OK"}],
                      "max_tokens": 5, "temperature": 0}, timeout=20)
        else:
            response = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
                json={"contents": [{"parts": [{"text": "Reply with OK"}]}],
                      "generationConfig": {"maxOutputTokens": 5, "temperature": 0}}, timeout=20)
    except requests.RequestException as exc:
        raise ValidationError("The AI service couldn't be reached. Check your connection and try again.") from exc
    if response.status_code == 401 or response.status_code == 403:
        raise ValidationError("That AI key was rejected. Check that you copied the complete key.")
    if response.status_code == 429:
        raise ValidationError("The AI service is rate-limiting requests. Wait a moment and try again.")
    if response.status_code in (402, 400) and provider == "OpenAI":
        raise ValidationError("The AI request was rejected. Check your model access and billing balance.")
    if not response.ok:
        raise ValidationError("The AI test failed. Check the key, model access and account billing.")
    try:
        data = response.json()
        if provider == "OpenAI":
            text = data["choices"][0]["message"]["content"]
        else:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        if not text.strip():
            raise ValueError("empty")
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValidationError("The AI service responded, but didn't return a usable test result.") from exc
