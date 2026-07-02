from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml

from app.digest.models import DigestInput, EvidenceAnchor, MarkdownDocument, MarkdownSection


HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
SOURCE_SECTION_HEADINGS = ("Extracted Content", "Transcript")
GENERATED_SECTION_HEADINGS = {
    "Summary",
    "Key Points",
    "Concepts Extracted",
    "Entities Extracted",
    "Evidence",
    "Limitations",
    "Related Questions",
    "Confidence Notes",
    "Processing Notes",
}
PLACEHOLDER_TEXT = {"无。", "- 暂无。", "- 待 LLM 提取。", "待 LLM 提取。"}


def parse_markdown_document(markdown: str) -> MarkdownDocument:
    frontmatter: dict = {}
    frontmatter_yaml = "{}\n"
    body = markdown
    if markdown.startswith("---"):
        parts = markdown.split("---", 2)
        if len(parts) == 3:
            frontmatter_yaml = parts[1].strip() + "\n"
            frontmatter = yaml.safe_load(parts[1]) or {}
            body = parts[2].lstrip("\n")

    title = frontmatter.get("title")
    sections: list[MarkdownSection] = []
    matches = list(HEADING_RE.finditer(body))
    for index, match in enumerate(matches):
        level = len(match.group(1))
        heading = match.group(2).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        content = body[start:end].strip()
        if level == 1 and not title:
            title = heading
            continue
        if level == 1:
            continue
        sections.append(MarkdownSection(level=level, heading=heading, content=content))

    return MarkdownDocument(
        frontmatter=frontmatter,
        frontmatter_yaml=frontmatter_yaml,
        title=title,
        body=body,
        sections=sections,
    )


def build_digest_input_from_path(path: Path) -> DigestInput:
    return build_digest_input_from_markdown(path.read_text(encoding="utf-8"), source_path=path.as_posix())


def build_digest_input_from_markdown(markdown: str, *, source_path: str) -> DigestInput:
    doc = parse_markdown_document(markdown)
    source_type = _source_type(doc.frontmatter, source_path)
    parts = _source_parts(doc)
    content = "\n\n".join(text for _, text in parts).strip()
    if not content:
        content = _strip_generated_sections(doc.body).strip()
        parts = [("Content", content)] if content else []
    anchors = _build_evidence_anchors(parts)
    title = doc.title or Path(source_path).stem
    is_personal = source_type == "personal-writing" or doc.frontmatter.get("platform") == "personal"
    return DigestInput(
        title=title,
        source_path=source_path,
        source_type=source_type,
        frontmatter=doc.frontmatter,
        frontmatter_yaml=yaml.safe_dump(doc.frontmatter, allow_unicode=True, sort_keys=False),
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        evidence_anchors=anchors,
        is_personal_writing=is_personal,
    )


def _source_type(frontmatter: dict, source_path: str) -> str:
    explicit = frontmatter.get("source_type")
    if explicit:
        return str(explicit)
    fm_type = frontmatter.get("type")
    if fm_type == "personal-writing":
        return "personal-writing"
    if frontmatter.get("platform") == "personal":
        return "personal-writing"
    if fm_type:
        return str(fm_type)
    if "/raw/personal/" in source_path:
        return "personal-writing"
    return "markdown"


def _source_parts(doc: MarkdownDocument) -> list[tuple[str, str]]:
    if doc.frontmatter.get("type") == "source":
        h2_sections = _h2_sections(doc.body)
        parts = []
        for heading in SOURCE_SECTION_HEADINGS:
            content = h2_sections.get(heading, "").strip()
            if content and content not in PLACEHOLDER_TEXT:
                parts.append((heading, content))
        return parts
    return [("Content", _strip_generated_sections(doc.body).strip())]


def _h2_sections(body: str) -> dict[str, str]:
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", body, flags=re.MULTILINE))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        sections[heading] = body[start:end].strip()
    return sections


def _strip_generated_sections(body: str) -> str:
    h2_sections = _h2_sections(body)
    if not h2_sections:
        return body.strip()
    kept = []
    for heading, content in h2_sections.items():
        if heading in GENERATED_SECTION_HEADINGS:
            continue
        kept.append(f"## {heading}\n\n{content}".strip())
    return "\n\n".join(kept).strip() or body.strip()


def _build_evidence_anchors(parts: list[tuple[str, str]]) -> list[EvidenceAnchor]:
    anchors: list[EvidenceAnchor] = []
    for section, content in parts:
        for paragraph in _paragraphs(content):
            anchors.append(EvidenceAnchor(id=f"E{len(anchors) + 1}", section=section, text=paragraph[:600]))
    return anchors


def _paragraphs(content: str) -> list[str]:
    paragraphs = []
    for raw in re.split(r"\n\s*\n", content):
        paragraph = " ".join(line.strip() for line in raw.splitlines() if line.strip())
        if not paragraph or paragraph in PLACEHOLDER_TEXT:
            continue
        paragraphs.append(paragraph)
    return paragraphs
