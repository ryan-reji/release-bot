"""Resolve YouTube channel identifiers and read public channel RSS feeds."""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote

import requests

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
CHANNEL_ID_RE = re.compile(r"^UC[\w-]{22}$")
ID_PATTERNS = (
    re.compile(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\'][^"\']*/channel/(UC[\w-]{22})', re.I),
    re.compile(r'"channelId"\s*:\s*"(UC[\w-]{22})"'),
    re.compile(r'"externalId"\s*:\s*"(UC[\w-]{22})"'),
    re.compile(r'<meta[^>]+itemprop=["\']channelId["\'][^>]+content=["\'](UC[\w-]{22})', re.I),
)

class YouTubeLookupError(Exception):
    """Raised when a YouTube channel cannot be resolved or read."""


def extract_channel_id(html: str) -> str | None:
    """Extract a UC channel ID from common YouTube page HTML patterns."""
    for pattern in ID_PATTERNS:
        match = pattern.search(html)
        if match:
            return match.group(1)
    return None


def resolve_channel_id(value: str, session: requests.Session | None = None) -> str:
    """Resolve a raw channel ID, channel URL, or @handle to a channel ID."""
    value = value.strip()
    if CHANNEL_ID_RE.fullmatch(value):
        return value
    if not value:
        raise YouTubeLookupError("Enter a YouTube channel URL, @handle or channel ID.")
    if value.startswith("@"):
        url = "https://www.youtube.com/" + quote(value, safe="@")
    elif value.startswith(("http://", "https://")):
        url = value
    elif "youtube.com/" in value or "youtu.be/" in value:
        url = "https://" + value
    else:
        url = "https://www.youtube.com/@" + quote(value.lstrip("@"), safe="")
    client = session or requests.Session()
    try:
        response = client.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise YouTubeLookupError("We couldn't open that channel. Check the link and try again.") from exc
    channel_id = extract_channel_id(response.text)
    if not channel_id:
        raise YouTubeLookupError("We couldn't find that channel. Try the 'Copy channel ID' method below.")
    return channel_id


def fetch_channel_feed(channel_id: str, session: requests.Session | None = None) -> dict[str, Any]:
    """Fetch a channel feed and return its title plus the newest video, if present."""
    client = session or requests.Session()
    try:
        response = client.get(RSS_URL.format(channel_id=channel_id), timeout=15,
                              headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except (requests.RequestException, ET.ParseError) as exc:
        raise YouTubeLookupError("We found the channel ID, but couldn't read its public feed. Try again shortly.") from exc

    ns = {"atom": "http://www.w3.org/2005/Atom",
          "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    channel_name = root.findtext("atom:title", default="YouTube channel", namespaces=ns)
    entry = root.find("atom:entry", ns)
    latest = None
    if entry is not None:
        group = entry.find("media:group", ns)
        thumbnail = None
        description = ""
        if group is not None:
            description = group.findtext("media:description", default="", namespaces=ns)
            thumb = group.find("media:thumbnail", ns)
            if thumb is not None:
                thumbnail = thumb.attrib.get("url")
        latest = {
            "video_id": entry.findtext("yt:videoId", default="", namespaces=ns),
            "title": entry.findtext("atom:title", default="Untitled video", namespaces=ns),
            "link": next((x.attrib.get("href") for x in entry.findall("atom:link", ns)
                          if x.attrib.get("rel") == "alternate"), ""),
            "published": entry.findtext("atom:published", default="", namespaces=ns),
            "description": description,
            "thumbnail": thumbnail,
        }
    return {"channel_id": channel_id, "name": channel_name, "latest": latest}
