"""Runtime digest skill (docs/DIGEST_LAYER_REDESIGN.md §3).

The skill file `<kb>/wiki/schema/DIGEST_SKILL.md` is the user-editable half
of the contract: code owns the JSON schema, anchors and validation; the
skill owns behavior — granularity gate, naming policy, domain vocabulary,
few-shot counterexamples (Error Book). Its content is appended to the
compile and link system prompts at call time, and its content hash is
persisted as `digest_skill_version` so behavior changes stay attributable
and revertible. A missing file simply means "no extra rules" (pre-P-D3.2
behavior).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.utils.hash import sha256_text

SKILL_FILENAME = "DIGEST_SKILL.md"


@dataclass(frozen=True)
class DigestSkill:
    # rule text injected into prompts (frontmatter stripped)
    text: str
    # sha256 of the raw file, first 12 hex chars -> digest_skill_version
    version: str
    path: Path


def skill_path(wiki_root: Path) -> Path:
    return wiki_root / "schema" / SKILL_FILENAME


def load_digest_skill(wiki_root: Path | None) -> DigestSkill | None:
    if wiki_root is None:
        return None
    path = skill_path(wiki_root)
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf-8")
    body = raw
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            body = parts[2]
    body = body.strip()
    if not body:
        return None
    return DigestSkill(text=body, version=sha256_text(raw)[:12], path=path)


# Required section headings; wiki_lint validates the file structure against
# this list so a broken edit is caught before it silently shifts behavior.
REQUIRED_SKILL_SECTIONS = (
    "## 页面类型与粒度门",
    "## 命名规范",
    "## 矛盾处理",
    "## Domains",
    "## 已知错误模式",
)


def missing_skill_sections(text: str) -> list[str]:
    return [heading for heading in REQUIRED_SKILL_SECTIONS if heading not in text]
