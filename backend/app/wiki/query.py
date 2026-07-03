from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.utils.slug import make_slug


WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")


@dataclass(frozen=True)
class QueryPage:
    slug: str
    title: str
    path: Path
    frontmatter: dict
    body: str
    score: int = 0


@dataclass(frozen=True)
class WikiQueryResult:
    query: str
    output_path: Path
    source_slugs: list[str] = field(default_factory=list)
    related_slugs: list[str] = field(default_factory=list)


class WikiQueryHelper:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or settings.knowledge_base_root
        self.wiki = self.root / "wiki"

    def answer(self, query: str, *, max_sources: int = 5) -> WikiQueryResult:
        self._ensure_structure()
        index_text = (self.wiki / "index.md").read_text(encoding="utf-8")
        indexed_slugs = _ordered_wikilinks(index_text)
        terms = _query_terms(query)
        pages = self._load_pages(indexed_slugs)
        scored = [self._score_page(page, terms) for page in pages]
        related = [page for page in scored if page.score > 0 and page.frontmatter.get("type") != "source"]
        source_scores = {page.slug: page.score for page in scored if page.frontmatter.get("type") == "source"}
        for page in related:
            for source_slug in _supporting_source_slugs(page.frontmatter):
                source_scores[source_slug] = source_scores.get(source_slug, 0) + max(page.score, 1)
        sources_by_slug = {page.slug: page for page in scored if page.frontmatter.get("type") == "source"}
        source_pages = [
            sources_by_slug[slug]
            for slug, score in sorted(source_scores.items(), key=lambda item: (-item[1], item[0]))
            if score > 0 and slug in sources_by_slug
        ][:max_sources]
        if not source_pages:
            source_pages = [page for page in scored if page.frontmatter.get("type") == "source"][:max_sources]

        report = self._format_report(query, source_pages, related[:8])
        output_path = self._write_output(query, report)
        self._append_log("completed", f"query={query!r} output={output_path.as_posix()} sources={len(source_pages)}")
        return WikiQueryResult(
            query=query,
            output_path=output_path,
            source_slugs=[page.slug for page in source_pages],
            related_slugs=[page.slug for page in related[:8]],
        )

    def _load_pages(self, indexed_slugs: list[str]) -> list[QueryPage]:
        seen: set[Path] = set()
        pages: list[QueryPage] = []
        slug_to_path = {
            path.stem: path
            for directory in ["sources", "concepts", "entities", "synthesis"]
            for path in (self.wiki / directory).glob("*.md")
            if (self.wiki / directory).exists()
        }
        for slug in indexed_slugs:
            path = slug_to_path.get(slug)
            if path is not None and path not in seen:
                pages.append(_load_page(path))
                seen.add(path)
        for path in sorted(slug_to_path.values()):
            if path not in seen:
                pages.append(_load_page(path))
                seen.add(path)
        return pages

    def _score_page(self, page: QueryPage, terms: set[str]) -> QueryPage:
        haystack = " ".join(
            [
                page.slug,
                str(page.frontmatter.get("title") or ""),
                " ".join(str(alias) for alias in page.frontmatter.get("aliases") or []),
                page.body[:5000],
            ]
        ).lower()
        score = sum(1 for term in terms if term in haystack)
        return QueryPage(
            slug=page.slug,
            title=page.title,
            path=page.path,
            frontmatter=page.frontmatter,
            body=page.body,
            score=score,
        )

    def _format_report(self, query: str, sources: list[QueryPage], related: list[QueryPage]) -> str:
        generated = datetime.now(timezone.utc).isoformat()
        answer_lines = []
        evidence_lines = []
        confidence_notes = []
        if not sources:
            answer_lines.append("- 当前 wiki 中没有找到可追溯到 source 页的证据。")
            confidence_notes.append("- No source pages matched; confidence is low.")
        for source in sources:
            statement = _source_statement(source.body)
            answer_lines.append(f"- [[{source.slug}|{source.title}]]: {statement}")
            evidence_lines.append(f"- [[{source.slug}|{source.title}]]: {_source_evidence(source.body)}")
            notes = _section(source.body, "Confidence Notes")
            if notes:
                confidence_notes.extend(_bullet_text(notes))
        if sources:
            confidence_notes.insert(
                0,
                f"- Grounded in {len(sources)} source page(s) located through wiki/index.md and local wiki pages.",
            )
        confidence_notes.append("- No external web lookup or unverified concept-only claim was used.")
        related_lines = [f"- [[{page.slug}|{page.title}]] ({page.frontmatter.get('type')})" for page in related]
        if not related_lines:
            related_lines = ["- 暂无。"]
        return f"""---
type: query-output
generated_by: llm
graph-excluded: true
---
# Query Answer: {query}

Generated: {generated}

## Answer

{chr(10).join(answer_lines)}

## Source Evidence

{chr(10).join(evidence_lines) if evidence_lines else "- 暂无。"}

## Related Wiki Pages

{chr(10).join(related_lines)}

## Confidence Notes

{chr(10).join(_dedupe(confidence_notes))}
"""

    def _write_output(self, query: str, report: str) -> Path:
        outputs = self.root / "outputs"
        outputs.mkdir(parents=True, exist_ok=True)
        base = f"{make_slug(query, fallback='query')}-{datetime.now().strftime('%Y-%m-%d')}"
        path = outputs / f"{base}.md"
        suffix = 2
        while path.exists():
            path = outputs / f"{base}-{suffix}.md"
            suffix += 1
        path.write_text(report, encoding="utf-8")
        return path

    def _ensure_structure(self) -> None:
        self.wiki.mkdir(parents=True, exist_ok=True)
        index = self.wiki / "index.md"
        if not index.exists():
            index.write_text(
                "---\ntype: system-index\ngraph-excluded: true\n---\n"
                "# Index\n\nThis index is the first lookup surface for wiki-first query helper operations.\n\n"
                "## Recent Sources\n\n## Key Concepts\n\n## Key Entities\n\n## Recent Synthesis\n",
                encoding="utf-8",
            )
        log = self.wiki / "log.md"
        if not log.exists():
            log.write_text("---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n", encoding="utf-8")

    def _append_log(self, status: str, message: str) -> None:
        self._ensure_structure()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with (self.wiki / "log.md").open("a", encoding="utf-8") as handle:
            handle.write(f"\n{now} | query | system | {status} | {message}\n")


def _load_page(path: Path) -> QueryPage:
    frontmatter, body = _read_markdown(path)
    slug = str(frontmatter.get("slug") or path.stem)
    return QueryPage(
        slug=slug,
        title=str(frontmatter.get("title") or path.stem),
        path=path,
        frontmatter=frontmatter,
        body=body,
    )


def _read_markdown(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}, text
    return yaml.safe_load(parts[1]) or {}, parts[2].lstrip("\n")


def _ordered_wikilinks(text: str) -> list[str]:
    slugs: list[str] = []
    for slug in WIKILINK_RE.findall(text):
        if slug not in slugs:
            slugs.append(slug)
    return slugs


def _query_terms(query: str) -> set[str]:
    return {term for term in re.findall(r"[a-zA-Z0-9\u4e00-\u9fff]+", query.lower()) if len(term) > 2}


def _supporting_source_slugs(frontmatter: dict) -> list[str]:
    slugs: list[str] = []
    for source in frontmatter.get("supporting_sources") or []:
        if isinstance(source, dict) and source.get("source_slug"):
            slugs.append(str(source["source_slug"]))
    return slugs


def _source_statement(body: str) -> str:
    for heading in ["Key Points", "Summary", "Evidence", "Extracted Content"]:
        content = _section(body, heading)
        if content:
            return _first_sentence_or_bullet(content)
    return "该 source 页存在相关内容，但缺少可直接摘录的摘要。"


def _source_evidence(body: str) -> str:
    for heading in ["Evidence", "Key Points", "Summary", "Extracted Content"]:
        content = _section(body, heading)
        if content:
            return _first_sentence_or_bullet(content)
    return "No explicit evidence excerpt available."


def _section(body: str, heading: str) -> str:
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", body, flags=re.MULTILINE))
    for index, match in enumerate(matches):
        if match.group(1).strip() != heading:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        return body[start:end].strip()
    return ""


def _first_sentence_or_bullet(content: str) -> str:
    for line in content.splitlines():
        text = line.strip().lstrip("- ").strip()
        if text:
            return text[:500]
    paragraph = " ".join(content.split())
    return paragraph[:500]


def _bullet_text(content: str) -> list[str]:
    items = []
    for line in content.splitlines():
        text = line.strip()
        if not text:
            continue
        items.append(text if text.startswith("- ") else f"- {text}")
    return items


def _dedupe(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result
