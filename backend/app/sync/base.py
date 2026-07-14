from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

import yaml

from app.utils.hash import sha256_text


@dataclass(frozen=True)
class WikiDocument:
    slug: str
    title: str
    source_path: Path
    markdown: str
    frontmatter: dict
    content_hash: str
    platform: str | None = None
    source_url: str | None = None
    summary: str | None = None
    tags: list[str] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)

    @classmethod
    def from_source_page(cls, source_path: Path) -> "WikiDocument":
        markdown = source_path.read_text(encoding="utf-8")
        frontmatter: dict = {}
        body = markdown
        if markdown.startswith("---"):
            try:
                _, fm_text, body = markdown.split("---", 2)
                frontmatter = yaml.safe_load(fm_text) or {}
            except (ValueError, yaml.YAMLError):
                frontmatter = {}
                body = markdown
        title = str(frontmatter.get("title") or source_path.stem)
        if title == source_path.stem:
            for line in body.splitlines():
                if line.startswith("# "):
                    title = line[2:].strip()
                    break
        tags = frontmatter.get("tags") or []
        if not isinstance(tags, list):
            tags = [str(tags)]
        return cls(
            slug=str(frontmatter.get("slug") or source_path.stem),
            title=title,
            source_path=source_path,
            markdown=markdown,
            frontmatter=frontmatter,
            content_hash=str(frontmatter.get("content_sha256") or sha256_text(markdown)),
            platform=frontmatter.get("platform"),
            source_url=frontmatter.get("source_url"),
            tags=[str(tag) for tag in tags],
            concepts=_extract_digest_candidate_names(frontmatter),
        )


@dataclass
class SyncResult:
    sink: str
    status: str
    external_id: str | None = None
    error: str | None = None
    retryable: bool = False
    content_hash: str | None = None
    synced_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "SyncResult":
        return cls(
            sink=str(data.get("sink") or ""),
            status=str(data.get("status") or "skipped"),
            external_id=data.get("external_id"),
            error=data.get("error"),
            retryable=bool(data.get("retryable", False)),
            content_hash=data.get("content_hash"),
            synced_at=data.get("synced_at"),
        )


@dataclass
class SyncOutcome:
    results: list[SyncResult]

    @property
    def overall(self) -> str:
        if not self.results:
            return "skipped"
        statuses = [result.status for result in self.results]
        if all(status == "skipped" for status in statuses):
            return "skipped"
        if any(status == "failed" for status in statuses):
            non_skipped = [status for status in statuses if status != "skipped"]
            return "failed" if all(status == "failed" for status in non_skipped) else "partial"
        active = [status for status in statuses if status != "skipped"]
        if active and all(status == "unchanged" for status in active):
            return "unchanged"
        return "success"

    @property
    def target_names(self) -> list[str]:
        return [result.sink for result in self.results if result.status != "skipped"]

    def result_for(self, sink: str) -> SyncResult | None:
        for result in self.results:
            if result.sink == sink:
                return result
        return None

    def error_summary(self) -> str | None:
        errors = [f"{result.sink}: {result.error}" for result in self.results if result.error]
        return "; ".join(errors) if errors else None

    def to_dict(self) -> dict:
        return {
            "overall": self.overall,
            "targets": self.target_names,
            "results": [result.to_dict() for result in self.results],
        }


class KnowledgeSink(Protocol):
    name: str

    def configured(self) -> bool:
        ...

    async def upsert(self, doc: WikiDocument, prev: SyncResult | None = None) -> SyncResult:
        ...


def _extract_digest_candidate_names(frontmatter: dict) -> list[str]:
    names: list[str] = []
    candidates = frontmatter.get("digest_candidates") or []
    if not isinstance(candidates, list):
        return names
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        name = candidate.get("name")
        if name:
            names.append(str(name))
    return names
