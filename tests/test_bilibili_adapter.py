from pathlib import Path

import httpx
import pytest

from app.adapters.base import AdapterError
from app.adapters.bilibili.adapter import (
    BilibiliAdapter,
    build_transcript_markdown,
    extract_bvid,
    pick_preferred_subtitle,
)
from app.credentials import CookieCredential, CredentialError


BILIBILI_URL = "https://www.bilibili.com/video/BV1abc123DEF/?p=2"


class StaticCredentialProvider:
    def __init__(self, cookie: str | None) -> None:
        self.cookie = cookie

    def get_cookie(self, platform: str) -> CookieCredential | None:
        if not self.cookie:
            return None
        return CookieCredential(platform=platform, cookie=self.cookie, source="TEST_COOKIE")


def view_payload() -> dict:
    return {
        "code": 0,
        "message": "0",
        "data": {
            "aid": 987654321,
            "bvid": "BV1abc123DEF",
            "cid": 111,
            "title": "测试 B 站视频",
            "desc": "这是一段视频简介。",
            "pic": "https://i0.hdslb.com/bfs/archive/cover.jpg",
            "pubdate": 1782345600,
            "duration": 3661,
            "owner": {"name": "测试 UP 主"},
            "pages": [
                {"cid": 111, "page": 1, "part": "P1 开场", "duration": 120},
                {"cid": 222, "page": 2, "part": "P2 正文", "duration": 3661},
            ],
        },
    }


def subtitle_list_payload() -> dict:
    return {
        "code": 0,
        "message": "0",
        "data": {
            "subtitle": {
                "subtitles": [
                    {
                        "id": 2,
                        "lan": "en-US",
                        "lan_doc": "English",
                        "subtitle_url": "//subtitle.hdslb.com/en.json",
                    },
                    {
                        "id": 1,
                        "lan": "zh-CN",
                        "lan_doc": "中文（自动生成）",
                        "subtitle_url": "//subtitle.hdslb.com/zh.json",
                    },
                ]
            },
            "view_points": [
                {"from": 0, "to": 60, "content": "开场"},
                {"from": 60, "to": 180, "content": "正文"},
            ],
        },
    }


def subtitle_body_payload() -> dict:
    return {
        "body": [
            {"from": 0.0, "to": 2.5, "content": "第一句字幕"},
            {"from": 61.2, "to": 65.8, "content": "第二句字幕"},
            {"from": 3600.0, "to": 3605.0, "content": "收尾字幕"},
        ]
    }


def test_extract_bvid_from_supported_urls():
    assert extract_bvid("https://www.bilibili.com/video/BV1abc123DEF/?p=2") == "BV1abc123DEF"
    assert extract_bvid("https://www.bilibili.com/list/watchlater?bvid=BV1abc123DEF") == "BV1abc123DEF"
    assert extract_bvid("https://example.com/video/BV1abc123DEF") is None
    assert extract_bvid("not a url") is None


def test_pick_preferred_subtitle_prefers_chinese_then_english():
    tracks = BilibiliAdapter.map_subtitle_tracks(subtitle_list_payload()["data"]["subtitle"]["subtitles"])

    preferred = pick_preferred_subtitle(tracks)

    assert preferred is not None
    assert preferred["lan"] == "zh-CN"
    assert preferred["subtitle_url"] == "https://subtitle.hdslb.com/zh.json"


def test_build_transcript_markdown_uses_timestamps_and_chapters():
    transcript = build_transcript_markdown(
        title="测试 B 站视频",
        body=subtitle_body_payload()["body"],
        chapters=[{"title": "开场", "from": 0, "to": 60}, {"title": "正文", "from": 60, "to": 180}],
    )

    assert transcript.startswith("# 测试 B 站视频 Transcript")
    assert "## 开场 `00:00`" in transcript
    assert "`00:00` 第一句字幕" in transcript
    assert "## 正文 `01:00`" in transcript
    assert "`01:01` 第二句字幕" in transcript


@pytest.mark.asyncio
async def test_fetch_bilibili_metadata_and_subtitle_transcript(tmp_path: Path):
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requests.append(url)
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player/wbi/v2" in url:
            return httpx.Response(200, json=subtitle_list_payload(), request=request)
        if "subtitle.hdslb.com/zh.json" in url:
            return httpx.Response(200, json=subtitle_body_payload(), request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(transport=httpx.MockTransport(handler))

    parsed = await adapter.fetch(BILIBILI_URL, tmp_path)

    assert parsed.title == "测试 B 站视频"
    assert parsed.author == "测试 UP 主"
    assert parsed.publisher == "测试 UP 主"
    assert parsed.published_at.isoformat() == "2026-06-25"
    assert parsed.media_type == "video"
    assert parsed.canonical_source == "https://www.bilibili.com/video/BV1abc123DEF/?p=2"
    assert parsed.images[0].url == "https://i0.hdslb.com/bfs/archive/cover.jpg"
    assert parsed.videos[0].url == parsed.canonical_source
    assert parsed.raw_metadata["bvid"] == "BV1abc123DEF"
    assert parsed.raw_metadata["aid"] == "987654321"
    assert parsed.raw_metadata["cid"] == "222"
    assert parsed.raw_metadata["page_index"] == 2
    assert parsed.raw_metadata["subtitle_status"] == "success"
    assert parsed.raw_metadata["credential_status"] == "not_required"
    assert parsed.raw_metadata["credential"] == {"type": "cookie", "present": False}
    assert parsed.raw_metadata["selected_subtitle"]["lan"] == "zh-CN"
    assert parsed.warnings == []
    assert "`01:01` 第二句字幕" in parsed.transcript
    assert "## Transcript" in parsed.markdown
    assert "archive/bilibili-view.json" in parsed.raw_metadata["raw_files"]
    assert (tmp_path / "archive" / "bilibili-view.json").exists()
    assert (tmp_path / "archive" / "bilibili-player-wbi-v2.json").exists()
    assert (tmp_path / "archive" / "subtitle-zh-CN.json").exists()
    assert any("x/player/wbi/v2" in item for item in requests)


@pytest.mark.asyncio
async def test_fetch_bilibili_no_subtitles_keeps_metadata_with_warning(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player/wbi/v2" in url:
            payload = subtitle_list_payload()
            payload["data"]["subtitle"]["subtitles"] = []
            return httpx.Response(200, json=payload, request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(transport=httpx.MockTransport(handler))

    parsed = await adapter.fetch(BILIBILI_URL, tmp_path)

    assert parsed.title == "测试 B 站视频"
    assert parsed.transcript is not None
    assert "暂无可用字幕" in parsed.transcript
    assert parsed.raw_metadata["subtitle_status"] == "no_subtitle_track"
    assert parsed.raw_metadata["need_login_subtitle"] is False
    assert parsed.raw_metadata["credential_status"] == "not_required"
    assert parsed.raw_metadata["transcript_status"] == "placeholder"
    assert parsed.warnings == ["Bilibili video has no available subtitle track; audio transcription is not enabled."]


@pytest.mark.asyncio
async def test_fetch_bilibili_login_required_subtitle_is_not_reported_as_no_track(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player/wbi/v2" in url:
            payload = subtitle_list_payload()
            payload["data"]["need_login_subtitle"] = True
            payload["data"]["subtitle"]["subtitles"] = []
            return httpx.Response(200, json=payload, request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(transport=httpx.MockTransport(handler))

    with pytest.raises(CredentialError) as exc:
        await adapter.fetch(BILIBILI_URL, tmp_path)

    assert exc.value.error_type == "credential_required"
    assert exc.value.retryable is True
    assert exc.value.details["platform"] == "bilibili"
    assert exc.value.details["credential_type"] == "cookie"
    assert exc.value.details["credential_status"] == "required"
    assert exc.value.details["credential_env_vars"] == ["BILIBILI_COOKIE", "BILIBILI_COOKIE_FILE"]
    assert exc.value.details["credential"] == {"present": False}
    assert "set BILIBILI_COOKIE or BILIBILI_COOKIE_FILE" in str(exc.value)
    assert (tmp_path / "archive" / "bilibili-player-wbi-v2.json").exists()


@pytest.mark.asyncio
async def test_fetch_bilibili_invalid_cookie_marks_refresh_required(tmp_path: Path):
    seen_cookies: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen_cookies.append(request.headers.get("Cookie"))
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player/wbi/v2" in url:
            payload = subtitle_list_payload()
            payload["data"]["need_login_subtitle"] = True
            payload["data"]["subtitle"]["subtitles"] = []
            return httpx.Response(200, json=payload, request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(
        transport=httpx.MockTransport(handler),
        credential_provider=StaticCredentialProvider("SESSDATA=test-session; bili_jct=test-csrf"),
    )

    with pytest.raises(CredentialError) as exc:
        await adapter.fetch(BILIBILI_URL, tmp_path)

    assert any(cookie == "SESSDATA=test-session; bili_jct=test-csrf" for cookie in seen_cookies)
    assert exc.value.error_type == "credential_refresh_required"
    assert exc.value.retryable is True
    assert exc.value.details["credential_status"] == "refresh_required"
    assert exc.value.details["credential"]["present"] is True
    assert exc.value.details["credential"]["source"] == "TEST_COOKIE"
    assert "fingerprint" in exc.value.details["credential"]
    assert "cookie" not in exc.value.details["credential"]
    assert "configured cookie did not unlock subtitles" in str(exc.value)


@pytest.mark.asyncio
async def test_fetch_bilibili_scopes_cookie_to_api_requests(tmp_path: Path):
    seen: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.host or "", request.url.path, request.headers.get("Cookie")))
        url = str(request.url)
        if request.url.host == "b23.tv":
            return httpx.Response(
                302,
                headers={"Location": "https://www.bilibili.com/video/BV1abc123DEF/?p=2"},
                request=request,
            )
        if request.url.host == "www.bilibili.com":
            return httpx.Response(200, text="", request=request)
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player/wbi/v2" in url:
            return httpx.Response(200, json=subtitle_list_payload(), request=request)
        if "subtitle.hdslb.com/zh.json" in url:
            return httpx.Response(200, json=subtitle_body_payload(), request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(
        transport=httpx.MockTransport(handler),
        credential_provider=StaticCredentialProvider("SESSDATA=test-session; bili_jct=test-csrf"),
    )

    parsed = await adapter.fetch("https://b23.tv/test-short-link", tmp_path)

    assert parsed.raw_metadata["subtitle_status"] == "success"
    assert any(
        host == "api.bilibili.com" and cookie == "SESSDATA=test-session; bili_jct=test-csrf"
        for host, _path, cookie in seen
    )
    assert all(cookie is None for host, _path, cookie in seen if host in {"b23.tv", "www.bilibili.com", "subtitle.hdslb.com"})


@pytest.mark.asyncio
async def test_fetch_bilibili_rejects_untrusted_subtitle_host_without_requesting_it(tmp_path: Path):
    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host or "")
        url = str(request.url)
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player/wbi/v2" in url:
            payload = subtitle_list_payload()
            payload["data"]["subtitle"]["subtitles"] = [
                {
                    "id": 1,
                    "lan": "zh-CN",
                    "lan_doc": "中文（自动生成）",
                    "subtitle_url": "https://evil.example/zh.json",
                }
            ]
            return httpx.Response(200, json=payload, request=request)
        if request.url.host == "evil.example":
            return httpx.Response(200, json=subtitle_body_payload(), request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(transport=httpx.MockTransport(handler))

    with pytest.raises(AdapterError) as exc:
        await adapter.fetch(BILIBILI_URL, tmp_path)

    assert exc.value.error_type == "untrusted_subtitle_url"
    assert exc.value.retryable is False
    assert exc.value.details["subtitle_host"] == "evil.example"
    assert "evil.example" not in seen_hosts


@pytest.mark.asyncio
async def test_fetch_bilibili_subtitle_discovery_failures_are_retryable(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "x/web-interface/view" in url:
            return httpx.Response(200, json=view_payload(), request=request)
        if "x/player" in url:
            return httpx.Response(200, json={"code": -412, "message": "请求被拦截"}, request=request)
        return httpx.Response(404, json={"code": -404, "message": "not found"}, request=request)

    adapter = BilibiliAdapter(transport=httpx.MockTransport(handler))

    with pytest.raises(AdapterError) as exc:
        await adapter.fetch(BILIBILI_URL, tmp_path)

    assert exc.value.error_type == "subtitle_list_fetch_failed"
    assert exc.value.retryable is True
    assert exc.value.details["failed_requests"] == ["player-wbi-v2", "player-v2"]
    assert "Bilibili subtitle list fetch failed" in str(exc.value)


@pytest.mark.asyncio
async def test_fetch_bilibili_view_api_failure_is_structured(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": -400, "message": "请求错误"}, request=request)

    adapter = BilibiliAdapter(transport=httpx.MockTransport(handler))

    with pytest.raises(AdapterError) as exc:
        await adapter.fetch("https://www.bilibili.com/video/BV1abc123DEF/", tmp_path)

    assert exc.value.error_type == "bilibili_api_error"
    assert exc.value.retryable is True
