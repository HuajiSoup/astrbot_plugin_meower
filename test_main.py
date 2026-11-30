"""Unit tests for the /check GitHub repository command.

These tests fully mock the aiohttp session, so no real network requests are
made and no GitHub API rate limit is consumed.
"""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

# Make the plugin module importable regardless of where pytest is invoked.
sys.path.insert(0, str(Path(__file__).parent))

import main  # noqa: E402


# --------------------------------------------------------------------------- #
# Test doubles
# --------------------------------------------------------------------------- #
class FakeResponse:
    """Mimics an aiohttp response used as an async context manager."""

    def __init__(self, status, json_data=None, headers=None):
        self.status = status
        self._json = json_data
        self.headers = headers or {}

    async def json(self, content_type=None):
        return self._json

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeSession:
    """Mimics aiohttp.ClientSession.

    ``router`` maps a requested URL to a FakeResponse, or is a callable that
    receives the URL and returns a FakeResponse.
    """

    def __init__(self, router):
        self._router = router
        self.requested = []

    def get(self, url):
        self.requested.append(url)
        if callable(self._router):
            return self._router(url)
        return self._router[url]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeResult:
    def __init__(self, text):
        self.text = text


class FakeEvent:
    """Mimics AstrMessageEvent, capturing plain_result text."""

    def __init__(self):
        self.sent = []

    def plain_result(self, text):
        self.sent.append(text)
        return FakeResult(text)


def make_commit(sha, message, author="Alice", date="2026-10-05T12:00:00Z"):
    """Build a realistic GitHub commits-API entry."""
    return [
        {
            "sha": sha,
            "commit": {
                "message": message,
                "author": {"name": author, "date": date},
            },
        }
    ]


LINK_HEADER = (
    '<https://api.github.com/repositories/1/commits?per_page=1&page=2>; rel="next", '
    '<https://api.github.com/repositories/1/commits?per_page=1&page=4527>; rel="last"'
)


def bare_plugin():
    """Create a MyPlugin instance without running __init__ (no context needed)."""
    return main.MyPlugin.__new__(main.MyPlugin)


# --------------------------------------------------------------------------- #
# _fetch_repo_status
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_success_parses_all_fields():
    plugin = bare_plugin()
    resp = FakeResponse(
        200,
        make_commit("abc1234567890", "fix: resolve bug\n\nLong body ignored"),
        headers={"Link": LINK_HEADER},
    )
    session = FakeSession(lambda url: resp)

    out = await plugin._fetch_repo_status(session, "My Repo", "https://github.com/o/r")

    assert "📦 My Repo (o/r)" in out
    assert "📝 最新提交：fix: resolve bug" in out  # only first line
    assert "Long body ignored" not in out
    assert "🔖 abc1234" in out  # short sha = 7 chars
    assert "Alice" in out
    assert "🔢 总提交数：4527" in out


@pytest.mark.asyncio
async def test_url_variants_resolve_to_same_api():
    plugin = bare_plugin()
    resp = FakeResponse(
        200, make_commit("deadbee", "msg"), headers={"Link": LINK_HEADER}
    )

    for url in [
        "https://github.com/o/r",
        "https://github.com/o/r.git",
        "https://github.com/o/r/tree/main",
        "https://github.com/o/r?tab=readme",
        "o/r",
        "  o/r  ",
    ]:
        session = FakeSession(lambda u: resp)
        await plugin._fetch_repo_status(session, "", url)
        assert (
            session.requested[0]
            == "https://api.github.com/repos/o/r/commits?per_page=1"
        ), url


@pytest.mark.asyncio
async def test_default_display_name_when_empty():
    plugin = bare_plugin()
    resp = FakeResponse(
        200, make_commit("abc1234", "msg"), headers={"Link": LINK_HEADER}
    )
    session = FakeSession(lambda u: resp)

    out = await plugin._fetch_repo_status(session, "", "https://github.com/o/r")
    assert "📦 o/r (o/r)" in out


@pytest.mark.asyncio
async def test_unparseable_url():
    plugin = bare_plugin()
    session = FakeSession(lambda u: FakeResponse(200, []))
    out = await plugin._fetch_repo_status(session, "Bad", "not-a-url")
    assert "⚠️ 无法解析仓库地址" in out
    assert session.requested == []  # never hit the network


@pytest.mark.asyncio
async def test_404():
    plugin = bare_plugin()
    session = FakeSession(lambda u: FakeResponse(404))
    out = await plugin._fetch_repo_status(session, "R", "o/r")
    assert "仓库不存在或为私有 (404)" in out


@pytest.mark.asyncio
async def test_403_rate_limited():
    plugin = bare_plugin()
    resp = FakeResponse(403, headers={"X-RateLimit-Remaining": "0"})
    session = FakeSession(lambda u: resp)
    out = await plugin._fetch_repo_status(session, "R", "o/r")
    assert "速率限制已用尽" in out


@pytest.mark.asyncio
async def test_403_other():
    plugin = bare_plugin()
    resp = FakeResponse(403, headers={"X-RateLimit-Remaining": "42"})
    session = FakeSession(lambda u: resp)
    out = await plugin._fetch_repo_status(session, "R", "o/r")
    assert "访问被拒绝 (403)" in out


@pytest.mark.asyncio
async def test_generic_non_200():
    plugin = bare_plugin()
    session = FakeSession(lambda u: FakeResponse(500))
    out = await plugin._fetch_repo_status(session, "R", "o/r")
    assert "请求失败，状态码：500" in out


@pytest.mark.asyncio
async def test_empty_repo():
    plugin = bare_plugin()
    session = FakeSession(lambda u: FakeResponse(200, []))
    out = await plugin._fetch_repo_status(session, "R", "o/r")
    assert "还没有任何提交" in out


@pytest.mark.asyncio
async def test_missing_link_header_shows_question_mark():
    plugin = bare_plugin()
    resp = FakeResponse(200, make_commit("abc1234", "msg"))  # no Link header
    session = FakeSession(lambda u: resp)
    out = await plugin._fetch_repo_status(session, "R", "o/r")
    assert "🔢 总提交数：?" in out


@pytest.mark.asyncio
async def test_timeout_is_handled():
    plugin = bare_plugin()

    class TimeoutSession(FakeSession):
        def get(self, url):
            raise main.asyncio.TimeoutError()

    out = await plugin._fetch_repo_status(TimeoutSession({}), "R", "o/r")
    assert "请求超时" in out


# --------------------------------------------------------------------------- #
# check_github command
# --------------------------------------------------------------------------- #
async def drain(agen):
    return [x async for x in agen]


@pytest.mark.asyncio
async def test_check_no_config():
    plugin = bare_plugin()
    plugin.config = None
    event = FakeEvent()
    await drain(plugin.check_github(event))
    assert "还没有配置文件" in event.sent[0]


@pytest.mark.asyncio
async def test_check_empty_repos():
    plugin = bare_plugin()
    plugin.config = {"github_repos": [], "github_token": ""}
    event = FakeEvent()
    await drain(plugin.check_github(event))
    assert "还没有配置任何要 check 的仓库" in event.sent[0]


@pytest.mark.asyncio
async def test_check_full_flow_multiple_repos():
    plugin = bare_plugin()
    plugin.config = {
        "github_repos": [
            {"name": "Repo A", "url": "https://github.com/o/a"},
            {"name": "Repo B", "url": "o/b"},
        ],
        "github_token": "ghp_secret",
    }
    event = FakeEvent()

    def router(url):
        if url.endswith("/repos/o/a/commits?per_page=1"):
            return FakeResponse(
                200, make_commit("aaa1111", "feat: A"), headers={"Link": LINK_HEADER}
            )
        if url.endswith("/repos/o/b/commits?per_page=1"):
            return FakeResponse(
                200, make_commit("bbb2222", "fix: B"), headers={"Link": LINK_HEADER}
            )
        return FakeResponse(404)

    captured = {}

    def fake_client_session(headers=None, timeout=None):
        captured["headers"] = headers
        return FakeSession(router)

    with patch.object(main.aiohttp, "ClientSession", fake_client_session):
        await drain(plugin.check_github(event))

    # Token forwarded as a Bearer auth header.
    assert captured["headers"]["Authorization"] == "Bearer ghp_secret"

    body = event.sent[0]
    assert "检查了 2 个仓库" in body
    assert "Repo A" in body and "feat: A" in body
    assert "Repo B" in body and "fix: B" in body
    assert body.index("Repo A") < body.index("Repo B")  # order preserved


@pytest.mark.asyncio
async def test_check_no_token_omits_auth_header():
    plugin = bare_plugin()
    plugin.config = {
        "github_repos": [{"name": "R", "url": "o/r"}],
        "github_token": "   ",  # whitespace only -> treated as empty
    }
    event = FakeEvent()
    captured = {}

    def fake_client_session(headers=None, timeout=None):
        captured["headers"] = headers
        return FakeSession(
            lambda url: FakeResponse(
                200, make_commit("abc1234", "m"), headers={"Link": LINK_HEADER}
            )
        )

    with patch.object(main.aiohttp, "ClientSession", fake_client_session):
        await drain(plugin.check_github(event))

    assert "Authorization" not in captured["headers"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "--asyncio-mode=auto"]))
