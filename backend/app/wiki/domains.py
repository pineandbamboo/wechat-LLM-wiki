from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.config import settings

# The domain vocabulary is controlled: adding a domain is an explicit human
# decision (edit the skill file's Domains section, or WIKI_DOMAINS in .env
# as the fallback), never an LLM invention. "inbox" is always available as
# the low-confidence fallback and is not configurable.
INBOX_DOMAIN = "inbox"

_SKILL_DOMAIN_LINE_RE = re.compile(r"^-\s*(?P<name>[a-z0-9-]+)\s*[:：]\s*(?P<description>.+?)\s*$")


@dataclass(frozen=True)
class Domain:
    name: str
    description: str


def _domains_from_skill() -> list[Domain]:
    """§4.7: the authoritative domain vocabulary lives in the skill file's
    `## Domains` section (P-D3.2). Read at call time so user edits apply
    without a restart; any read/parse problem falls back to settings."""
    path = settings.knowledge_base_root / "wiki" / "schema" / "DIGEST_SKILL.md"
    try:
        if not path.exists():
            return []
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    idx = text.find("## Domains")
    if idx == -1:
        return []
    section = text[idx + len("## Domains"):]
    next_heading = section.find("\n## ")
    if next_heading != -1:
        section = section[:next_heading]
    domains: list[Domain] = []
    for line in section.splitlines():
        match = _SKILL_DOMAIN_LINE_RE.match(line.strip())
        if not match:
            continue
        name = match.group("name")
        if name == INBOX_DOMAIN:
            continue
        domains.append(Domain(name=name, description=match.group("description")))
    return domains


def _domains_from_settings() -> list[Domain]:
    domains: list[Domain] = []
    for entry in (settings.wiki_domains or "").split(","):
        entry = entry.strip()
        if not entry:
            continue
        name, _, description = entry.partition(":")
        name = name.strip().lower()
        if not name or not name.replace("-", "").isalnum() or name == INBOX_DOMAIN:
            continue
        domains.append(Domain(name=name, description=description.strip() or name))
    return domains


def configured_domains() -> list[Domain]:
    """Skill file first, WIKI_DOMAINS fallback; malformed entries are
    dropped rather than guessed at. The inbox fallback is appended last."""
    domains = _domains_from_skill() or _domains_from_settings()
    domains = list(domains)
    domains.append(Domain(name=INBOX_DOMAIN, description="未归域内容的收件箱，等待人工一键归域"))
    return domains


def domain_names() -> list[str]:
    return [domain.name for domain in configured_domains()]


def is_valid_domain(name: object) -> bool:
    return isinstance(name, str) and name in domain_names()


def resolve_domain_tag(tags: list[str] | None) -> str | None:
    """Map submission tags to a configured domain: accepts `domain/<name>`,
    `domain:<name>`, or a bare tag equal to a configured domain name."""
    valid = set(domain_names())
    for tag in tags or []:
        value = str(tag).strip().lower()
        if value.startswith("domain/") or value.startswith("domain:"):
            value = value[7:]
        if value in valid:
            return value
    return None
