from __future__ import annotations

from dataclasses import dataclass

from app.core.config import settings

# The domain vocabulary is controlled: adding a domain is an explicit human
# decision (edit WIKI_DOMAINS in .env), never an LLM invention. "inbox" is
# always available as the low-confidence fallback and is not configurable.
INBOX_DOMAIN = "inbox"


@dataclass(frozen=True)
class Domain:
    name: str
    description: str


def configured_domains() -> list[Domain]:
    """Parse settings.wiki_domains ("name:描述,name:描述"). Malformed entries
    are dropped rather than guessed at. The inbox fallback is appended last."""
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
