"""Unit tests for Release Bot Setup Wizard helpers."""
import base64

import pytest
import yaml
from nacl.public import PrivateKey, SealedBox

from wizard.youtube_lookup import extract_channel_id
from wizard.validators import validate_discord_url
from wizard.github_deploy import encrypt_secret, build_config, friendly_github_error


def test_extract_channel_id_from_html_patterns():
    cid = "UC" + "a" * 22
    assert extract_channel_id(f'<link rel="canonical" href="https://www.youtube.com/channel/{cid}">') == cid
    assert extract_channel_id(f'{{"channelId":"{cid}"}}') == cid
    assert extract_channel_id(f'{{"externalId":"{cid}"}}') == cid


@pytest.mark.parametrize("url", [
    "https://discord.com/api/webhooks/123456/abc_DEF-123",
    "https://discordapp.com/api/webhooks/123456/abc_DEF-123",
])
def test_valid_discord_url(url):
    assert validate_discord_url(url)


@pytest.mark.parametrize("url", [
    "http://discord.com/api/webhooks/123/a",
    "https://discord.com/channels/123",
    "https://discord.com/api/webhooks/not-an-id/token",
])
def test_invalid_discord_url(url):
    assert not validate_discord_url(url)


def test_secret_encryption_is_github_base64_ciphertext():
    private = PrivateKey.generate()
    public_b64 = base64.b64encode(bytes(private.public_key)).decode()
    encrypted_b64 = encrypt_secret(public_b64, "test-secret")
    encrypted = base64.b64decode(encrypted_b64)
    assert SealedBox(private).decrypt(encrypted) == b"test-secret"


def test_build_config_yaml():
    text = build_config(
        [{"name": "Studio", "channel_id": "UC" + "a" * 22,
          "notify": ["discord"], "post_shorts": False}],
        "Cinematic and warm", ["#AIFilm"], "OpenAI", "gpt-4o-mini"
    )
    data = yaml.safe_load(text)
    assert data["channels"][0]["name"] == "Studio"
    assert data["hashtags"] == ["#AIFilm"]
    assert data["ai"]["provider"] == "openai"


@pytest.mark.parametrize("status,fragment", [
    (401, "didn't accept"),
    (403, "blocked"),
    (404, "couldn't find"),
    (422, "already taken"),
])
def test_github_error_mapping(status, fragment):
    assert fragment in friendly_github_error(status)
