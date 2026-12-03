"""YouTube RSS retrieval, parsing, age filtering, and Shorts detection."""
from __future__ import annotations

import logging
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

LOG = logging.getLogger(__name__)
RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


def fetch_feed(channel_id: str, session: requests.Session | None = None,
               timeout: int = 15, retries: int = 3) -> str:
    """Fetch a channel RSS feed with exponential-backoff retries."""
    client = session or requests.Session()
    url = RSS_URL.format(channel_id=channel_id)
    for attempt in range(retries):
        try:
            response = client.get(url, timeout=timeout, headers={"User-Agent": "ReleaseBot/1.0"})
            response.raise_for_status()
            return response.text
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            delay = 2 ** attempt
            LOG.warning("RSS fetch failed for channel %s; retrying in %ss", channel_id, delay)
            time.sleep(delay)
    raise RuntimeError("Unreachable retry state")


def parse_feed(xml_text: str) -> list[dict[str, Any]]:
    """Parse YouTube Atom RSS entries into normalized video dictionaries."""
    root = ET.fromstring(xml_text)
    videos: list[dict[str, Any]] = []
    for entry in root.findall(f"{ATOM}entry"):
        video_id = _text(entry, f"{YT}videoId")
        title = _text(entry, f"{ATOM}title")
        published_raw = _text(entry, f"{ATOM}published")
        if not video_id or not title or not published_raw:
            continue
        published = datetime.fromisoformat(published_raw.replace("Z", "+00:00"))
        link_node = entry.find(f"{ATOM}link")
        link = link_node.get("href", "") if link_node is not None else f"https://www.youtube.com/watch?v={video_id}"
        description = _text(entry, f"{MEDIA}group/{MEDIA}description")
        thumbnail_node = entry.find(f"{MEDIA}group/{MEDIA}thumbnail")
        thumbnail = thumbnail_node.get("url", "") if thumbnail_node is not None else ""
        videos.append({"video_id": video_id, "title": title, "link": link,
                       "published": published.astimezone(timezone.utc),
                       "description": description, "thumbnail": thumbnail})
    return videos


def is_too_old(video: dict[str, Any], max_age_hours: int,
               now: datetime | None = None) -> bool:
    """Return True when a video is older than the configured age window."""
    current = now or datetime.now(timezone.utc)
    published = video["published"]
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return published < current - timedelta(hours=max_age_hours)


def is_short(video_id: str, session: requests.Session | None = None,
             timeout: int = 10) -> bool:
    """Detect Shorts from the /shorts URL without following redirects.

    A 200 response means Short; a redirect to /watch means regular video.
    Any network/HTTP failure is treated conservatively as a regular video.
    """
    client = session or requests.Session()
    try:
        response = client.get(f"https://www.youtube.com/shorts/{video_id}",
                              timeout=timeout, allow_redirects=False,
                              headers={"User-Agent": "Mozilla/5.0 ReleaseBot/1.0"})
        return response.status_code == 200
    except requests.RequestException as exc:
        LOG.warning("Shorts check failed for %s; treating as normal video (%s)", video_id, type(exc).__name__)
        return False


def _text(parent: ET.Element, path: str) -> str:
    node = parent.find(path)
    return (node.text or "").strip() if node is not None else ""
