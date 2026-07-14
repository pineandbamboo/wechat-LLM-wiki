"""P-D3.3 merge-draft (docs/DIGEST_LAYER_REDESIGN.md §4.3/§4.6).

A merge task is a local diff, not a page rewrite: the model sees the old
Definition plus a handful of new evidence excerpts and returns only a fused
definition, explicit contradictions, and see-also slugs. Drafts are never
applied automatically — they land in a review queue (JSON files under
`<kb>/outputs/merge-drafts/`) and a human approves or rejects each one in
the console. Contradictions are research signals: on approval they are
written to the page's `## Contradictions` section AND appended to
QUESTIONS.md as open questions (conflict-as-research, §4.6); they are never
auto-adjudicated.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.config import settings
from app.digest.linker import SemanticLinker, build_semantic_linker

MERGE_DRAFTS_DIRNAME = "merge-drafts"

_MERGE_SYSTEM_PROMPT = """You maintain one wiki concept/entity page. Given its current Definition and
new evidence excerpts from sources, produce a fused definition.

Return strict JSON, nothing else:
{"definition": "fused definition text (same language as the page title)",
 "contradictions": ["one line per genuine conflict between evidence and the old definition, e.g. 'A 来源称 X，B 来源称 Y'"],
 "see_also": ["existing-slug", "..."]}

Rules:
- Ground every sentence in the old definition or the given evidence; never invent facts.
- When evidence conflicts with the old definition, record the conflict in
  "contradictions" verbatim and keep both sides visible — do NOT smooth it over.
- Keep the definition concise (2-5 sentences); this is a dictionary entry, not an essay.
- "see_also" may only contain slugs mentioned in the evidence context; [] if none."""


class MergeDraftOutput(BaseModel):
    definition: str
    contradictions: list[str] = Field(default_factory=list)
    see_also: list[str] = Field(default_factory=list)


class MergeDrafter(SemanticLinker):
    """Same transport/retry envelope as the linker (validate-and-retry
    tier), different closed task."""

    async def draft(
        self,
        *,
        title: str,
        definition: str,
        new_evidence: list[dict],
        skill_text: str | None = None,
    ) -> MergeDraftOutput | None:
        if not self.configured() or not new_evidence:
            return None
        system = _MERGE_SYSTEM_PROMPT
        if skill_text:
            system += "\n\n# Wiki skill rules (user-maintained)\n" + skill_text
        evidence_lines = "\n".join(
            f"- [{item.get('source_title', '?')} · {item.get('anchor', '?')}] {str(item.get('text') or '')[:400]}"
            for item in new_evidence
        )
        user = (
            f"Page title: {title}\n\nCurrent Definition:\n{definition.strip() or '(placeholder)'}"
            f"\n\nNew evidence:\n{evidence_lines}"
        )
        return await self._call_with_retries(system, user, MergeDraftOutput, task="merge_draft")


def build_merge_drafter(provider: object) -> MergeDrafter | None:
    linker = build_semantic_linker(provider)
    if linker is None:
        return None
    return MergeDrafter(
        api_key=linker.api_key,
        base_url=linker.base_url,
        model=linker.model,
        timeout_seconds=linker.timeout_seconds,
    )


# ------------------------------------------------------------ evidence


_EVIDENCE_LINE_RE = re.compile(r"^- (?P<anchor>[A-Z]\d+(?:-\d+)?) \[(?P<section>[^\]]*)\] (?P<text>.+)$")


def _source_evidence_texts(source_path: Path) -> dict[str, str]:
    """Anchor id -> excerpt text, parsed from a source page's ## Evidence
    section (the digest writes one line per anchor)."""
    if not source_path.exists():
        return {}
    body = source_path.read_text(encoding="utf-8")
    idx = body.find("## Evidence")
    if idx == -1:
        return {}
    section = body[idx:]
    next_heading = section.find("\n## ", 1)
    if next_heading != -1:
        section = section[:next_heading]
    texts: dict[str, str] = {}
    for line in section.splitlines():
        match = _EVIDENCE_LINE_RE.match(line.strip())
        if match:
            texts[match.group("anchor")] = match.group("text").strip()
    return texts


def collect_new_evidence(
    wiki_root: Path,
    supporting_sources: list[dict],
    *,
    only_source_slug: str | None = None,
    max_items: int = 8,
) -> list[dict]:
    """Resolve supporting_sources entries into evidence excerpts by reading
    each source page's Evidence section. `only_source_slug` narrows to the
    source that triggered the draft."""
    items: list[dict] = []
    for entry in supporting_sources or []:
        if not isinstance(entry, dict):
            continue
        source_slug = str(entry.get("source_slug") or "")
        if not source_slug or (only_source_slug and source_slug != only_source_slug):
            continue
        source_path = wiki_root / "sources" / f"{source_slug}.md"
        texts = _source_evidence_texts(source_path)
        title = source_slug
        if source_path.exists():
            head = source_path.read_text(encoding="utf-8")
            match = re.search(r"^title:\s*(.+)$", head, flags=re.MULTILINE)
            if match:
                title = match.group(1).strip().strip("'\"")
        for anchor in entry.get("evidence") or []:
            anchor = str(anchor)
            text = texts.get(anchor)
            if not text:
                continue
            items.append({"source_title": title, "source_slug": source_slug, "anchor": anchor, "text": text})
            if len(items) >= max_items:
                return items
    return items


# ------------------------------------------------------------ queue


def merge_drafts_dir(root: Path) -> Path:
    return root / "outputs" / MERGE_DRAFTS_DIRNAME


def save_draft(root: Path, draft: dict) -> Path:
    directory = merge_drafts_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{draft['id']}.json"
    path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_drafts(root: Path, *, status: str | None = "pending") -> list[dict]:
    directory = merge_drafts_dir(root)
    if not directory.exists():
        return []
    drafts = []
    for path in sorted(directory.glob("*.json")):
        try:
            draft = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if status is None or draft.get("status") == status:
            drafts.append(draft)
    return drafts


def make_draft_record(
    *,
    target_slug: str,
    kind: str,
    source_slug: str,
    old_definition: str,
    output: MergeDraftOutput,
    model: str,
    evidence: list[dict],
) -> dict:
    return {
        "id": f"{target_slug}--{source_slug}",
        "target_slug": target_slug,
        "kind": kind,
        "source_slug": source_slug,
        "old_definition": old_definition.strip(),
        "new_definition": output.definition.strip(),
        "contradictions": output.contradictions,
        "see_also": output.see_also,
        "evidence": evidence,
        "model": model,
        "generated_by": "llm",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
    }


# ------------------------------------------------------------ apply


def extract_definition(body: str) -> str:
    idx = body.find("## Definition")
    if idx == -1:
        return ""
    section = body[idx + len("## Definition"):]
    next_heading = section.find("\n## ")
    if next_heading != -1:
        section = section[:next_heading]
    return section.strip()


def replace_definition(body: str, new_definition: str) -> str:
    marker = "## Definition"
    start = body.find(marker)
    if start == -1:
        return body.rstrip() + f"\n\n{marker}\n\n{new_definition.strip()}\n"
    content_start = start + len(marker)
    next_start = body.find("\n## ", content_start)
    if next_start == -1:
        return body[:content_start].rstrip() + "\n\n" + new_definition.strip() + "\n"
    return body[:content_start].rstrip() + "\n\n" + new_definition.strip() + "\n" + body[next_start:]


def append_contradictions(body: str, contradictions: list[str]) -> str:
    if not contradictions:
        return body
    marker = "## Contradictions"
    lines = "\n".join(f"- {item}" for item in contradictions)
    start = body.find(marker)
    if start == -1:
        return body.rstrip() + f"\n\n{marker}\n\n{lines}\n"
    content_start = start + len(marker)
    next_start = body.find("\n## ", content_start)
    existing = body[content_start : next_start if next_start != -1 else len(body)]
    fresh = "\n".join(f"- {item}" for item in contradictions if f"- {item}" not in existing)
    if not fresh:
        return body
    end = next_start if next_start != -1 else len(body)
    return body[:end].rstrip() + "\n" + fresh + "\n" + body[end:]


def append_open_questions(wiki_root: Path, questions: list[str]) -> int:
    """§4.6 conflict-as-research: each contradiction becomes an open
    question instead of noise. Idempotent per question text."""
    if not questions:
        return 0
    path = wiki_root / "QUESTIONS.md"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "---\ntype: system-questions\ngraph-excluded: true\n---\n# Questions\n\n"
            "## Open Questions\n\n## Resolved Questions\n",
            encoding="utf-8",
        )
    text = path.read_text(encoding="utf-8")
    added = 0
    for question in questions:
        line = f"- {question}"
        if line in text:
            continue
        marker = "## Open Questions"
        idx = text.find(marker)
        if idx == -1:
            text = text.rstrip() + f"\n\n{marker}\n\n{line}\n"
        else:
            content_start = idx + len(marker)
            next_start = text.find("\n## ", content_start)
            end = next_start if next_start != -1 else len(text)
            text = text[:end].rstrip("\n") + f"\n{line}\n" + text[end:]
        added += 1
    if added:
        path.write_text(text, encoding="utf-8")
    return added


def contradiction_question(target_title: str, contradiction: str) -> str:
    return f"「{target_title}」的证据矛盾：{contradiction} —— 边界条件是什么？(from merge-draft)"
