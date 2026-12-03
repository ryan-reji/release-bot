from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import requests

from ai import generate_announcement
from notifiers.discord import DiscordNotifier
from notifiers.telegram import TelegramNotifier
from state import is_seen, record_seen, record_success, successful_notifiers
from youtube import is_short, is_too_old, parse_feed

RSS = '''<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/">
  <entry>
    <id>yt:video:abc123</id><yt:videoId>abc123</yt:videoId>
    <title>A New Film</title><link rel="alternate" href="https://www.youtube.com/watch?v=abc123"/>
    <published>2026-12-03T10:00:00+00:00</published>
    <media:group><media:description>Behind the scenes</media:description>
      <media:thumbnail url="https://img.youtube.com/vi/abc123/hqdefault.jpg"/>
    </media:group>
  </entry>
</feed>'''


def test_parse_rss_entry_fields():
    video = parse_feed(RSS)[0]
    assert video["video_id"] == "abc123"
    assert video["title"] == "A New Film"
    assert video["description"] == "Behind the scenes"
    assert video["thumbnail"].endswith("hqdefault.jpg")
    assert video["link"].endswith("abc123")
    assert video["published"].tzinfo == timezone.utc


def test_state_dedupe_and_per_notifier_tracking():
    state = {}
    assert not is_seen(state, "channel", "video")
    record_success(state, "channel", "video", "discord")
    assert is_seen(state, "channel", "video")
    assert successful_notifiers(state, "channel", "video") == {"discord"}
    record_success(state, "channel", "video", "telegram")
    assert successful_notifiers(state, "channel", "video") == {"discord", "telegram"}


def test_record_seen_marks_skipped_video():
    state = {}
    record_seen(state, "channel", "short", "short")
    assert is_seen(state, "channel", "short")
    assert state["channel"]["short"]["status"] == "short"


def test_max_age_filter():
    recent = {"published": datetime.now(timezone.utc) - timedelta(hours=2)}
    old = {"published": datetime.now(timezone.utc) - timedelta(hours=60)}
    assert not is_too_old(recent, 48)
    assert is_too_old(old, 48)


def test_shorts_detection_200():
    session = Mock()
    session.get.return_value = Mock(status_code=200, is_redirect=False, headers={})
    assert is_short("abc123", session=session)
    session.get.assert_called_once()
    assert session.get.call_args.kwargs["allow_redirects"] is False


def test_shorts_detection_redirect_to_watch():
    session = Mock()
    session.get.return_value = Mock(status_code=302, is_redirect=True,
                                    headers={"Location": "https://www.youtube.com/watch?v=abc123"})
    assert not is_short("abc123", session=session)


def test_shorts_detection_failure_defaults_to_regular():
    session = Mock()
    session.get.side_effect = requests.Timeout()
    assert not is_short("abc123", session=session)


def test_discord_payload_shape():
    session = Mock()
    session.post.return_value = Mock(status_code=204)
    video = {"title": "Film", "link": "https://youtu.be/abc", "description": "",
             "published": datetime(2026, 12, 3, tzinfo=timezone.utc),
             "thumbnail": "https://img.example/thumb.jpg"}
    notifier = DiscordNotifier("https://discord.example/webhook", session=session)
    assert notifier.send(video, "New film #ShortFilm", "Studio")
    payload = session.post.call_args.kwargs["json"]
    embed = payload["embeds"][0]
    assert embed["title"] == "Film"
    assert embed["url"] == video["link"]
    assert embed["description"] == "New film #ShortFilm"
    assert embed["thumbnail"]["url"] == video["thumbnail"]
    assert embed["author"]["name"] == "Studio"


def test_telegram_html_escaping_and_photo_payload():
    session = Mock()
    session.post.return_value = Mock(status_code=200, json=lambda: {"ok": True})
    notifier = TelegramNotifier("test-token", "chat-1", session=session)
    video = {"title": "A & B", "link": "https://youtu.be/abc", "thumbnail": "https://img.example/a.jpg"}
    assert notifier.send(video, "Rock & roll <tonight>", "Studio & Co")
    payload = session.post.call_args.kwargs["data"]
    assert "Studio &amp; Co" in payload["caption"]
    assert "Rock &amp; roll &lt;tonight&gt;" in payload["caption"]
    assert payload["parse_mode"] == "HTML"


def test_ai_falls_back_when_provider_fails(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    video = {"title": "Midnight Signal", "description": "A short film"}
    result = generate_announcement(video, "Cinematic voice", {"provider": "openai"}, ["#Film"])
    assert result.startswith("New upload: Midnight Signal")
    assert "#Film" in result
