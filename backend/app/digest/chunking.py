"""Heading-aware content chunking for long-document deep digests.

Books and long reports converted by MarkItDown usually carry markdown
headings; we split on those so each chunk approximates a chapter. Content
without headings falls back to paragraph packing. Oversized segments are
hard-split so no chunk exceeds roughly twice the target size.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class ContentChunk:
    index: int  # 1-based
    heading: str
    text: str


def split_content(content: str, *, target_chars: int = 6000, max_chunks: int = 24) -> list[ContentChunk]:
    content = content.strip()
    if not content:
        return []
    segments = _heading_segments(content)
    if len(segments) <= 1:
        segments = [(seg_title, part) for seg_title, seg in segments for part in _paragraph_blocks(seg)] or segments
    packed = _pack(segments, target_chars)
    if len(packed) > max_chunks:
        packed = _merge_to_limit(packed, max_chunks)
    return [
        ContentChunk(index=i + 1, heading=heading or f"第 {i + 1} 部分", text=text)
        for i, (heading, text) in enumerate(packed)
    ]


def _heading_segments(content: str) -> list[tuple[str, str]]:
    matches = list(HEADING_RE.finditer(content))
    if not matches:
        return [("", content)]
    segments: list[tuple[str, str]] = []
    preamble = content[: matches[0].start()].strip()
    if preamble:
        segments.append(("开篇", preamble))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        text = content[match.start():end].strip()
        if text:
            segments.append((match.group(2).strip(), text))
    return segments


def _paragraph_blocks(text: str) -> list[str]:
    blocks = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return blocks or ([text] if text.strip() else [])


def _pack(segments: list[tuple[str, str]], target_chars: int) -> list[tuple[str, str]]:
    chunks: list[tuple[str, str]] = []
    current_heading = ""
    current: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len, current_heading
        if current:
            chunks.append((current_heading, "\n\n".join(current)))
        current, current_len, current_heading = [], 0, ""

    for heading, text in segments:
        if len(text) > target_chars * 2:
            flush()
            for j, piece in enumerate(_hard_split(text, target_chars)):
                chunks.append((heading if j == 0 else f"{heading}（续{j}）", piece))
            continue
        if current and current_len + len(text) > target_chars:
            flush()
        if not current:
            current_heading = heading
        current.append(text)
        current_len += len(text)
    flush()
    return chunks


def _hard_split(text: str, target_chars: int) -> list[str]:
    pieces: list[str] = []
    blocks = _paragraph_blocks(text)
    current: list[str] = []
    current_len = 0
    for block in blocks:
        while len(block) > target_chars * 2:  # pathological single paragraph
            pieces.append(block[: target_chars])
            block = block[target_chars:]
        if current and current_len + len(block) > target_chars:
            pieces.append("\n\n".join(current))
            current, current_len = [], 0
        current.append(block)
        current_len += len(block)
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def _merge_to_limit(chunks: list[tuple[str, str]], max_chunks: int) -> list[tuple[str, str]]:
    if max_chunks < 1:
        max_chunks = 1
    group_size = -(-len(chunks) // max_chunks)  # ceil division
    merged: list[tuple[str, str]] = []
    for start in range(0, len(chunks), group_size):
        group = chunks[start:start + group_size]
        heading = group[0][0]
        if len(group) > 1 and group[-1][0] and group[-1][0] != heading:
            heading = f"{heading} … {group[-1][0]}"
        merged.append((heading, "\n\n".join(text for _, text in group)))
    return merged
