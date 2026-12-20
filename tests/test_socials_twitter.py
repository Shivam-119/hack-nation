"""Offline checks for the provider factory and the live X response parser."""

import asyncio

import httpx

from vc_brain.config import Config, config
from vc_brain.sourcing.socials.providers import MockProvider, get_graph_provider, get_provider


def test_blipbird_requires_explicit_provider_and_own_key(monkeypatch):
    monkeypatch.setenv("BLIPBIRD_API_KEY", "  example  ")
    assert Config.from_env().blipbird_api_key == "example"
    monkeypatch.setattr(config, "blipbird_api_key", "example")
    assert isinstance(get_provider("twitter"), MockProvider)
    monkeypatch.setattr(config, "socials_twitter_provider", "blipbird")
    assert isinstance(get_graph_provider("twitter"), MockProvider)
    monkeypatch.setattr(config, "twitterapi_io_key", "legacy")
    monkeypatch.setattr(config, "blipbird_api_key", "")
    assert isinstance(get_provider("twitter"), MockProvider)


def test_profile_timeline_and_replies(monkeypatch):
    monkeypatch.setattr(config, "socials_twitter_provider", "blipbird")
    monkeypatch.setattr(config, "blipbird_api_key", "example")
    monkeypatch.setattr(config, "twitterapi_io_key", "legacy")
    calls = []

    async def respond(client, request, **kwargs):
        assert request.url.host == "api.blipbird.com"
        assert request.headers["X-API-Key"] == "example"
        calls.append((request.url.path, dict(request.url.params)))
        payload = {
            "/twitter/user/info": {"data": {"userName": "desk", "isBlueVerified": True}},
            "/twitter/user/last_tweets": {
                "data": {"tweets": [{"url": "https://x.com/desk/status/42", "text": "hi"}, {}]},
                "has_next_page": True,
                "next_cursor": "unused",
            },
            "/twitter/tweet/replies": {"tweets": [{"author": {"userName": "Sam"}, "text": "ok"}]},
        }
        return httpx.Response(200, json=payload[request.url.path], request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", respond)
    provider = get_provider("twitter")
    assert asyncio.run(provider.get_profile("@Desk")).verified
    posts = asyncio.run(provider.get_posts("desk", limit=1))
    assert [p.text for p in posts] == ["hi"]
    replies = asyncio.run(provider.get_comments(posts))
    assert [c.author_handle for c in replies] == ["sam"]
    assert asyncio.run(provider.get_comments(posts, limit_per_post=0)) == []
    assert asyncio.run(provider.get_posts("desk", limit=0)) == []
    assert calls == [
        ("/twitter/user/info", {"userName": "desk"}),
        ("/twitter/user/last_tweets", {"userName": "desk"}),
        ("/twitter/tweet/replies", {"tweetId": "42"}),
    ]


def test_legacy_selection_keeps_its_key_and_fails_soft(monkeypatch):
    monkeypatch.setattr(config, "socials_twitter_provider", "twitterapi_io")
    monkeypatch.setattr(config, "twitterapi_io_key", "legacy")
    monkeypatch.setattr(config, "blipbird_api_key", "example")

    async def gone(client, request, **kwargs):
        assert request.url.host == "api.twitterapi.io"
        assert request.headers["X-API-Key"] == "legacy"
        return httpx.Response(410, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", gone)
    assert asyncio.run(get_provider("twitter").get_posts("desk")) == []
