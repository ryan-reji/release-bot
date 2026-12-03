"""LLM-powered announcement generation with a deterministic fallback."""
from __future__ import annotations

import logging
import os
import re
from typing import Any

import requests

LOG = logging.getLogger(__name__)


def generate_announcement(video: dict[str, Any], voice: str, ai_config: dict[str, Any],
                           hashtags: list[str], session: requests.Session | None = None) -> str:
    """Generate a concise release announcement; never propagate LLM failures."""
    provider = str(ai_config.get("provider", "openai")).lower()
    client = session or requests.Session()
    prompt = _prompt(video, voice, hashtags)
    try:
        if provider == "openai":
            result = _openai(prompt, ai_config, client)
        elif provider == "gemini":
            result = _gemini(prompt, ai_config, client)
        else:
            raise ValueError(f"Unsupported AI provider: {provider}")
        result = _normalize(result, hashtags)
        if result:
            return result[:280].rstrip()
        raise ValueError("LLM returned an empty announcement")
    except Exception as exc:  # AI is explicitly non-critical to delivery.
        LOG.warning("AI generation failed; using fallback (%s)", type(exc).__name__)
        return _fallback(video["title"], hashtags)


def _prompt(video: dict[str, Any], voice: str, hashtags: list[str]) -> str:
    return (
        "Write one release announcement in the studio voice below. Keep the entire result "
        "under 280 characters, including hashtags. Include 1 to 3 relevant hashtags. "
        "Do not invent facts, add a title heading, or mention that you are an AI.\n\n"
        f"STUDIO VOICE:\n{voice}\n\nVIDEO TITLE:\n{video['title']}\n\n"
        f"VIDEO DESCRIPTION:\n{video.get('description', '')[:3000]}\n\n"
        f"OPTIONAL DEFAULT HASHTAGS:\n{' '.join(hashtags)}"
    )


def _openai(prompt: str, config: dict[str, Any], session: requests.Session) -> str:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise ValueError("OPENAI_API_KEY is not configured")
    response = session.post("https://api.openai.com/v1/chat/completions", timeout=30,
        headers={"Authorization": f"Bearer {key}"},
        json={"model": config.get("model", "gpt-4o-mini"),
              "messages": [{"role": "user", "content": prompt}],
              "max_tokens": int(config.get("max_tokens", 120)),
              "temperature": float(config.get("temperature", 0.7))})
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"] or ""


def _gemini(prompt: str, config: dict[str, Any], session: requests.Session) -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("GEMINI_API_KEY is not configured")
    model = config.get("model", "gemini-2.0-flash")
    response = session.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
        timeout=30, json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"maxOutputTokens": int(config.get("max_tokens", 120)),
                                           "temperature": float(config.get("temperature", 0.7))}})
    response.raise_for_status()
    parts = response.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
    return " ".join(part.get("text", "") for part in parts).strip()


def _normalize(text: str, hashtags: list[str]) -> str:
    text = re.sub(r"\s+", " ", text or "").strip().strip('"')
    if not text:
        return ""
    found = re.findall(r"(?<!\w)#[\w]+", text)
    if not found:
        found = [tag if tag.startswith("#") else f"#{tag}" for tag in hashtags[:3]]
        if not found:
            found = ["#NewRelease"]
    found = list(dict.fromkeys(found[:3]))
    body = re.sub(r"(?<!\w)#[\w]+", "", text)
    body = re.sub(r"\s+", " ", body).strip()
    suffix = " ".join(found)
    budget = max(0, 280 - len(suffix) - (1 if body else 0))
    body = body[:budget].rstrip()
    return f"{body} {suffix}".strip()


def _fallback(title: str, hashtags: list[str]) -> str:
    tags = [tag if tag.startswith("#") else f"#{tag}" for tag in hashtags[:3]]
    suffix = f" {' '.join(tags)}" if tags else " #NewRelease"
    return f"New upload: {title}"[:max(0, 280 - len(suffix))].rstrip() + suffix
