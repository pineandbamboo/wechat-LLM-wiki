from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.adapters.base import AdapterError, BaseAdapter
from app.core.config import settings
from app.credentials import CookieCredential, CookieCredentialProvider, CredentialError
from app.models.parsed import AssetRef, ParsedItem


BILIBILI_VIEW_API = "https://api.bilibili.com/x/web-interface/view"
BILIBILI_PLAYER_WBI_API = "https://api.bilibili.com/x/player/wbi/v2"
BILIBILI_PLAYER_V2_API = "https://api.bilibili.com/x/player/v2"
TRUSTED_BILIBILI_API_HOSTS = {"api.bilibili.com"}
TRUSTED_SUBTITLE_HOSTS = {"subtitle.hdslb.com", "aisubtitle.hdslb.com"}


def extract_bvid(url: str) -> str | None:
    try:
        parsed = urlparse(url)
    except Exception:
        return None

    host = parsed.netloc.lower()
    if "bilibili.com" not in host:
        return None

    path_match = re.search(r"/video/(BV[0-9A-Za-z]+)", parsed.path)
    if path_match:
        return path_match.group(1)

    query_match = re.search(r"(?:^|[?&])bvid=(BV[0-9A-Za-z]+)", parsed.query)
    if query_match:
        return query_match.group(1)

    return None


def extract_page_index(url: str) -> int:
    try:
        parsed = urlparse(url)
    except Exception:
        return 1

    query = f"?{parsed.query}"
    match = re.search(r"[?&]p=(\d+)", query)
    if not match:
        return 1
    page = int(match.group(1))
    return page if page > 0 else 1


def canonical_video_url(bvid: str, page_index: int = 1) -> str:
    base = f"https://www.bilibili.com/video/{bvid}/"
    if page_index > 1:
        return f"{base}?p={page_index}"
    return base


def normalize_subtitle_url(url: str) -> str:
    value = str(url or "").strip()
    if value.startswith("//"):
        return f"https:{value}"
    if value.startswith("/"):
        return f"https://{value.lstrip('/')}"
    return value


def pick_preferred_subtitle(tracks: list[dict]) -> dict | None:
    if not tracks:
        return None
    return sorted(tracks, key=_subtitle_priority)[0]


def build_transcript_markdown(title: str, body: list[dict], chapters: list[dict] | None = None) -> str:
    lines = [f"# {title} Transcript", ""]
    subtitle_items = [_normalize_subtitle_item(item, index) for index, item in enumerate(body)]
    subtitle_items = [item for item in subtitle_items if item["content"]]
    chapter_items = _normalize_chapters(chapters or [])

    if not subtitle_items:
        lines.extend(["暂无可用字幕。", ""])
        return "\n".join(lines).rstrip() + "\n"

    if not chapter_items:
        lines.extend(_format_subtitle_lines(subtitle_items))
        return "\n".join(lines).rstrip() + "\n"

    used_indexes: set[int] = set()
    for chapter_index, chapter in enumerate(chapter_items):
        start = float(chapter["from"])
        next_chapter = chapter_items[chapter_index + 1] if chapter_index + 1 < len(chapter_items) else None
        end = float(next_chapter["from"]) if next_chapter else float(chapter.get("to") or 0)
        if end <= start:
            end = float("inf")
        section_items = [
            item
            for item in subtitle_items
            if item["_index"] not in used_indexes and float(item["from"]) + 0.001 >= start and float(item["from"]) < end
        ]
        if not section_items:
            continue

        lines.extend([f"## {chapter['title']} `{format_compact_timestamp(start)}`", ""])
        lines.extend(_format_subtitle_lines(section_items))
        lines.append("")
        used_indexes.update(int(item["_index"]) for item in section_items)

    remaining = [item for item in subtitle_items if int(item["_index"]) not in used_indexes]
    if remaining:
        if used_indexes:
            lines.extend(["## 其他片段", ""])
        lines.extend(_format_subtitle_lines(remaining))

    return "\n".join(lines).rstrip() + "\n"


def format_compact_timestamp(seconds: float) -> str:
    safe = max(0, int(float(seconds or 0)))
    hours = safe // 3600
    minutes = (safe % 3600) // 60
    secs = safe % 60
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class BilibiliAdapter(BaseAdapter):
    platform = "bilibili"

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        credential_provider: CookieCredentialProvider | None = None,
    ) -> None:
        self.transport = transport
        self.credential_provider = credential_provider or CookieCredentialProvider()

    def can_handle(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return "bilibili.com" in host or host.endswith("b23.tv")

    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem:
        if not self.can_handle(url):
            raise AdapterError("Unsupported Bilibili URL", retryable=False, error_type="unsupported_url")

        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / "archive").mkdir(exist_ok=True)

        credential = self.credential_provider.get_cookie(self.platform)

        async with httpx.AsyncClient(
            timeout=settings.request_timeout_seconds,
            follow_redirects=True,
            headers=self._headers(),
            transport=self.transport,
        ) as client:
            source_url = await self._resolve_source_url(url, client, raw_dir)
            bvid = extract_bvid(source_url)
            if not bvid:
                raise AdapterError("Could not parse Bilibili bvid", retryable=False, error_type="bvid_not_found")

            view_payload = await self._fetch_bilibili_json(
                client,
                BILIBILI_VIEW_API,
                {"bvid": bvid},
                raw_dir / "archive" / "bilibili-view.json",
                credential=credential,
            )
            data = view_payload.get("data") or {}
            page_index = extract_page_index(source_url)
            pages = self.map_pages(data.get("pages") or [])
            current_page = self.pick_page(pages, page_index)
            cid = str((current_page or {}).get("cid") or data.get("cid") or "")
            if not cid:
                raise AdapterError("Bilibili video metadata has no cid", retryable=False, error_type="cid_not_found")

            canonical = canonical_video_url(bvid, page_index if current_page else 1)
            meta = self._build_metadata(data, bvid, cid, page_index, pages, current_page)
            subtitle_result = await self._fetch_subtitle_result(client, raw_dir, meta, credential)
            transcript = subtitle_result["transcript"]
            warnings = subtitle_result["warnings"]

        markdown = self._build_markdown(meta, canonical, transcript)
        content_hash = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
        raw_metadata = {
            **meta,
            "adapter_mode": "api",
            "content_hash": content_hash,
            "raw_files": subtitle_result["raw_files"],
            "subtitle_tracks": subtitle_result["tracks"],
            "subtitle_status": subtitle_result["subtitle_status"],
            "transcript_status": subtitle_result["transcript_status"],
            "selected_subtitle": subtitle_result["selected_subtitle"],
            "need_login_subtitle": subtitle_result["need_login_subtitle"],
            "credential_status": subtitle_result["credential_status"],
            "credential": self._credential_metadata(credential),
        }

        return ParsedItem(
            title=meta["title"],
            platform=self.platform,
            source_url=url,
            canonical_source=canonical,
            author=meta["author"] or None,
            publisher=meta["author"] or None,
            published_at=meta["published_at"],
            collected_at=datetime.now(timezone.utc),
            language="zh-CN",
            media_type="video",
            text=self._build_text(meta, transcript),
            markdown=markdown,
            images=[AssetRef(url=meta["cover_url"], alt=f"{meta['title']} cover")] if meta["cover_url"] else [],
            videos=[AssetRef(url=canonical, alt=meta["title"])],
            transcript=transcript,
            raw_metadata=raw_metadata,
            warnings=warnings,
        )

    @staticmethod
    def map_pages(pages: list[dict]) -> list[dict]:
        mapped = []
        for item in pages:
            cid = str(item.get("cid") or "").strip()
            if not cid:
                continue
            mapped.append(
                {
                    "cid": cid,
                    "page": int(item.get("page") or len(mapped) + 1),
                    "part": str(item.get("part") or "").strip(),
                    "duration": int(item.get("duration") or 0),
                }
            )
        return mapped

    @staticmethod
    def pick_page(pages: list[dict], page_index: int) -> dict | None:
        if not pages:
            return None
        for item in pages:
            if int(item.get("page") or 0) == page_index:
                return item
        if 1 <= page_index <= len(pages):
            return pages[page_index - 1]
        return pages[0]

    @staticmethod
    def map_subtitle_tracks(subtitles: list[dict], source: str = "unknown") -> list[dict]:
        tracks = []
        for item in subtitles or []:
            subtitle_url = normalize_subtitle_url(str(item.get("subtitle_url") or ""))
            if not subtitle_url:
                continue
            tracks.append(
                {
                    "id": "" if item.get("id") is None else str(item.get("id")),
                    "lan": str(item.get("lan") or ""),
                    "lan_doc": str(item.get("lan_doc") or ""),
                    "subtitle_url": subtitle_url,
                    "source": source,
                    "is_ai": str(item.get("lan") or "").lower().startswith("ai-"),
                }
            )
        return sorted(tracks, key=_subtitle_priority)

    async def _resolve_source_url(self, url: str, client: httpx.AsyncClient, raw_dir: Path) -> str:
        host = urlparse(url).netloc.lower()
        if not host.endswith("b23.tv"):
            return url
        try:
            response = await client.get(url)
            (raw_dir / "archive" / "b23-final-url.txt").write_text(str(response.url) + "\n", encoding="utf-8")
            response.raise_for_status()
            return str(response.url)
        except Exception as exc:
            raise AdapterError(f"Failed to resolve b23 short link: {exc}", retryable=True, error_type="shortlink_resolve_failed") from exc

    async def _fetch_bilibili_json(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        params: dict[str, str],
        save_path: Path,
        credential: CookieCredential | None = None,
    ) -> dict:
        try:
            response = await client.get(
                endpoint,
                params=params,
                headers=self._headers(credential if _is_trusted_bilibili_api_url(endpoint) else None),
                follow_redirects=False,
            )
            if response.is_redirect:
                raise AdapterError(
                    "Bilibili API returned an unexpected redirect",
                    retryable=True,
                    error_type="bilibili_api_redirect",
                    details={"endpoint": endpoint, "location": response.headers.get("location")},
                )
            response.raise_for_status()
            payload = response.json()
        except AdapterError:
            raise
        except Exception as exc:
            raise AdapterError(f"Failed to fetch Bilibili API: {exc}", retryable=True, error_type="bilibili_fetch_failed") from exc

        save_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        if payload.get("code") != 0:
            raise AdapterError(
                str(payload.get("message") or "Bilibili API returned an error"),
                retryable=_is_retryable_bilibili_code(payload.get("code")),
                error_type="bilibili_api_error",
            )
        return payload

    async def _fetch_subtitle_result(
        self,
        client: httpx.AsyncClient,
        raw_dir: Path,
        meta: dict,
        credential: CookieCredential | None,
    ) -> dict:
        raw_files = ["archive/bilibili-view.json"]
        warnings: list[str] = []
        tracks: list[dict] = []
        chapters: list[dict] = []
        need_login_subtitle = False
        requests = self._subtitle_requests(meta)
        failures: list[dict] = []

        for request in requests:
            try:
                payload = await self._fetch_bilibili_json(
                    client,
                    request["endpoint"],
                    request["params"],
                    raw_dir / "archive" / request["filename"],
                    credential=credential,
                )
                raw_files.append(f"archive/{request['filename']}")
                data = payload.get("data") or {}
                need_login_subtitle = bool(data.get("need_login_subtitle"))
                chapters = _normalize_chapters(self.map_chapters(data))
                tracks = self.map_subtitle_tracks(data.get("subtitle", {}).get("subtitles") or [], request["source"])
                break
            except AdapterError as exc:
                failures.append(
                    {
                        "source": request["source"],
                        "error_type": exc.error_type,
                        "retryable": exc.retryable,
                        "message": str(exc),
                    }
                )
                if request["source"] == "player-v2":
                    warnings.append(f"Bilibili subtitle list fetch failed: {exc}")
                continue

        if not tracks:
            if failures and len(failures) == len(requests):
                raise AdapterError(
                    "Bilibili subtitle list fetch failed for all known API endpoints",
                    retryable=any(bool(item["retryable"]) for item in failures),
                    error_type="subtitle_list_fetch_failed",
                    details={
                        "failed_requests": [str(item["source"]) for item in failures],
                        "failures": failures,
                    },
                )
            if need_login_subtitle:
                if credential:
                    raise CredentialError(
                        platform=self.platform,
                        status="refresh_required",
                        credential=credential,
                        message=(
                            "Bilibili reports subtitle tracks require login; configured cookie did not unlock subtitles. "
                            "Update the Bilibili cookie and retry."
                        ),
                    )
                else:
                    raise CredentialError(
                        platform=self.platform,
                        status="required",
                        message=(
                            "Bilibili reports subtitle tracks require login; set BILIBILI_COOKIE or "
                            "BILIBILI_COOKIE_FILE and retry."
                        ),
                    )
            else:
                warnings = warnings or ["Bilibili video has no available subtitle track; audio transcription is not enabled."]
                subtitle_status = "no_subtitle_track"
                credential_status = "not_required"
            return {
                "transcript": self._placeholder_transcript(meta),
                "warnings": warnings,
                "raw_files": raw_files,
                "tracks": [],
                "subtitle_status": subtitle_status,
                "transcript_status": "placeholder",
                "selected_subtitle": None,
                "need_login_subtitle": need_login_subtitle,
                "credential_status": credential_status,
            }

        selected = pick_preferred_subtitle(tracks)
        body = await self._fetch_selected_subtitle(client, raw_dir, selected, raw_files)
        validation = self._validate_subtitle_duration(body, meta.get("duration") or 0)
        if not validation["ok"]:
            warnings.append(f"Bilibili subtitle duration validation warning: {validation['reason']}")

        transcript = build_transcript_markdown(meta["title"], body, chapters)
        return {
            "transcript": transcript,
            "warnings": warnings,
            "raw_files": raw_files,
            "tracks": tracks,
            "subtitle_status": "success",
            "transcript_status": "subtitle",
            "selected_subtitle": selected,
            "need_login_subtitle": need_login_subtitle,
            "credential_status": "used" if credential else "not_required",
        }

    async def _fetch_selected_subtitle(
        self,
        client: httpx.AsyncClient,
        raw_dir: Path,
        selected: dict,
        raw_files: list[str],
    ) -> list[dict]:
        subtitle_url = str(selected.get("subtitle_url") or "")
        parsed_url = urlparse(subtitle_url)
        subtitle_host = parsed_url.netloc.lower()
        if subtitle_host not in TRUSTED_SUBTITLE_HOSTS:
            raise AdapterError(
                "Bilibili subtitle URL host is not trusted",
                retryable=False,
                error_type="untrusted_subtitle_url",
                details={"subtitle_url": subtitle_url, "subtitle_host": subtitle_host},
            )

        try:
            response = await client.get(subtitle_url, headers=self._headers(), follow_redirects=False)
            if response.is_redirect:
                raise AdapterError(
                    "Bilibili subtitle body returned an unexpected redirect",
                    retryable=True,
                    error_type="subtitle_fetch_redirect",
                    details={"subtitle_url": subtitle_url, "location": response.headers.get("location")},
                )
            response.raise_for_status()
            payload = response.json()
        except AdapterError:
            raise
        except Exception as exc:
            raise AdapterError(f"Failed to fetch Bilibili subtitle body: {exc}", retryable=True, error_type="subtitle_fetch_failed") from exc

        filename = f"subtitle-{_safe_filename(selected.get('lan') or selected.get('lan_doc') or 'unknown')}.json"
        (raw_dir / "archive" / filename).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        raw_files.append(f"archive/{filename}")
        return payload.get("body") or []

    def _subtitle_requests(self, meta: dict) -> list[dict]:
        params = {"cid": str(meta["cid"])}
        if meta.get("aid"):
            params["aid"] = str(meta["aid"])
        if meta.get("bvid"):
            params["bvid"] = str(meta["bvid"])

        requests = []
        if meta.get("aid"):
            requests.append(
                {
                    "source": "player-wbi-v2",
                    "endpoint": BILIBILI_PLAYER_WBI_API,
                    "params": params,
                    "filename": "bilibili-player-wbi-v2.json",
                }
            )
        requests.append(
            {
                "source": "player-v2",
                "endpoint": BILIBILI_PLAYER_V2_API,
                "params": params,
                "filename": "bilibili-player-v2.json",
            }
        )
        return requests

    @staticmethod
    def map_chapters(data: dict) -> list[dict]:
        chapters = []
        for item in data.get("view_points") or []:
            title = str(item.get("content") or item.get("title") or "").strip()
            if not title:
                continue
            chapters.append({"title": title, "from": float(item.get("from") or 0), "to": float(item.get("to") or 0)})
        return chapters

    def _build_metadata(
        self,
        data: dict,
        bvid: str,
        cid: str,
        page_index: int,
        pages: list[dict],
        current_page: dict | None,
    ) -> dict:
        pubdate = int(data.get("pubdate") or 0)
        published_at = datetime.fromtimestamp(pubdate, tz=timezone.utc).date() if pubdate else None
        duration = int((current_page or {}).get("duration") or data.get("duration") or 0)
        return {
            "bvid": bvid,
            "aid": str(data.get("aid") or ""),
            "cid": cid,
            "title": str(data.get("title") or bvid).strip(),
            "author": str((data.get("owner") or {}).get("name") or "").strip(),
            "description": str(data.get("desc") or "").strip(),
            "cover_url": str(data.get("pic") or "").strip(),
            "published_at": published_at,
            "duration": duration,
            "page_index": int((current_page or {}).get("page") or page_index),
            "page_count": len(pages),
            "page_title": str((current_page or {}).get("part") or "").strip(),
            "pages": pages,
        }

    def _build_markdown(self, meta: dict, canonical: str, transcript: str) -> str:
        lines = [
            f"# {meta['title']}",
            "",
            f"Source: {canonical}",
            "",
            "## Video Metadata",
            "",
            f"- BVID: {meta['bvid']}",
            f"- AID: {meta['aid'] or 'unknown'}",
            f"- CID: {meta['cid']}",
            f"- UP: {meta['author'] or 'unknown'}",
            f"- Published: {meta['published_at'].isoformat() if meta['published_at'] else 'unknown'}",
            f"- Duration: {meta['duration']} seconds",
        ]
        if meta["page_count"] > 1:
            lines.append(f"- Page: P{meta['page_index']} {meta['page_title']}")
        if meta["cover_url"]:
            lines.extend(["", f"![Cover]({meta['cover_url']})"])
        if meta["description"]:
            lines.extend(["", "## Description", "", meta["description"]])
        lines.extend(["", "## Transcript", "", transcript.strip(), ""])
        return "\n".join(lines)

    @staticmethod
    def _build_text(meta: dict, transcript: str) -> str:
        parts = [meta["title"], meta.get("description") or "", transcript]
        return "\n\n".join(part for part in parts if part)

    @staticmethod
    def _placeholder_transcript(meta: dict) -> str:
        return f"# {meta['title']} Transcript\n\n暂无可用字幕。音频转写未启用。\n"

    @staticmethod
    def _validate_subtitle_duration(body: list[dict], duration: int) -> dict:
        if not body:
            return {"ok": False, "reason": "empty"}
        max_to = max(float(item.get("to") or item.get("from") or 0) for item in body)
        if duration <= 0:
            return {"ok": True, "reason": "skip-no-duration"}
        if max_to > duration + max(12, duration * 0.15):
            return {"ok": False, "reason": "too-long"}
        if duration >= 300 and max_to < duration * 0.18:
            return {"ok": False, "reason": "too-short"}
        return {"ok": True, "reason": "ok"}

    @staticmethod
    def _headers(credential: CookieCredential | None = None) -> dict[str, str]:
        headers = {
            "User-Agent": "wechat-to-llm-wiki/0.2 (+personal archival)",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://www.bilibili.com/",
        }
        if credential:
            headers["Cookie"] = credential.cookie
        return headers

    @staticmethod
    def _credential_metadata(credential: CookieCredential | None) -> dict:
        if not credential:
            return {"type": "cookie", "present": False}
        return {
            "type": "cookie",
            "present": True,
            "source": credential.source,
            "fingerprint": credential.fingerprint,
        }


def _normalize_subtitle_item(item: dict, index: int | None = None) -> dict:
    return {
        "_index": int(index if index is not None else item.get("_index") or 0),
        "from": float(item.get("from") or 0),
        "to": float(item.get("to") or item.get("from") or 0),
        "content": str(item.get("content") or "").strip(),
    }


def _format_subtitle_lines(items: list[dict]) -> list[str]:
    return [f"`{format_compact_timestamp(item['from'])}` {item['content']}" for item in items if item["content"]]


def _normalize_chapters(chapters: list[dict]) -> list[dict]:
    normalized = []
    for item in chapters:
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        normalized.append({"title": title, "from": float(item.get("from") or 0), "to": float(item.get("to") or 0)})
    return sorted(normalized, key=lambda item: item["from"])


def _subtitle_priority(item: dict) -> tuple[int, str, str]:
    lan = str(item.get("lan") or "").lower()
    label = str(item.get("lan_doc") or "").lower()
    if lan in {"zh-cn", "zh-hans"}:
        priority = 0
    elif lan == "zh" or "zh" in lan or "中文" in label:
        priority = 1
    elif lan in {"en", "en-us", "en-gb"} or "en" in lan or "english" in label or "英文" in label:
        priority = 10
    else:
        priority = 50
    return priority, label, str(item.get("id") or "")


def _is_retryable_bilibili_code(code: object) -> bool:
    try:
        return int(code) < 0
    except Exception:
        return False


def _is_trusted_bilibili_api_url(url: str) -> bool:
    return urlparse(url).netloc.lower() in TRUSTED_BILIBILI_API_HOSTS


def _safe_filename(value: str) -> str:
    safe = re.sub(r"[^0-9A-Za-z._-]+", "-", value.strip())
    return safe.strip("-") or "unknown"
