import logging
from datetime import datetime, timezone
from pathlib import Path
import yaml
from app.core.config import settings
from app.models.item import Item
from app.models.parsed import ParsedItem
from app.utils.hash import sha256_text
from app.utils.slug import make_slug
from app.wiki.domains import resolve_domain_tag
from app.wiki.templates import source_page

logger = logging.getLogger(__name__)


class WikiCompiler:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or settings.knowledge_base_root
        self.wiki = self.root / "wiki"

    def ensure_structure(self) -> None:
        for p in [
            self.root / "raw",
            self.wiki / "sources",
            self.wiki / "concepts",
            self.wiki / "entities",
            self.wiki / "synthesis",
            self.wiki / "templates",
            self.root / "outputs",
        ]:
            p.mkdir(parents=True, exist_ok=True)
        for file, content in {
            "index.md": "---\ntype: system-index\ngraph-excluded: true\n---\n# Index\n\n## Recent Sources\n\n## Key Concepts\n\n## Key Entities\n\n## Recent Synthesis\n",
            "log.md": "---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n",
            "overview.md": "---\ntype: system-overview\ngraph-excluded: true\n---\n# Overview\n\n## Knowledge Base Health Dashboard\n\n| Metric | Value |\n|---|---:|\n| Sources | 0 |\n| Concepts | 0 |\n| Entities | 0 |\n| Open Questions | 0 |\n| Failed Sync | 0 |\n",
            "QUESTIONS.md": "---\ntype: system-questions\ngraph-excluded: true\n---\n# Questions\n\n## Open Questions\n\n## Resolved Questions\n",
        }.items():
            path = self.wiki / file
            if not path.exists():
                path.write_text(content, encoding="utf-8")

    def compile_source(
        self,
        item: Item,
        parsed: ParsedItem,
        raw_path: Path,
        raw_sha256: str,
        sync_status: str = "pending",
        weknora_status: str | None = None,
    ) -> Path:
        self.ensure_structure()
        if weknora_status is not None:
            sync_status = weknora_status
        slug = make_slug(parsed.title, fallback=item.id)
        target = self.wiki / "sources" / f"{slug}.md"
        if target.exists():
            slug = f"{slug}-{item.id.split('-')[0]}"
            target = self.wiki / "sources" / f"{slug}.md"

        content_text = parsed.markdown or parsed.text or ""
        content_sha256 = parsed.raw_metadata.get("content_hash") or sha256_text(content_text)
        source_type = parsed.raw_metadata.get("source_type") or parsed.platform
        tags = ["source", f"platform/{parsed.platform}"]
        if source_type == "personal-writing":
            tags.append("personal-writing")
        # Domain routing (§4.7): a submission-time domain tag wins; untagged
        # sources are classified by the digest link stage later (low
        # confidence -> inbox).
        domain = resolve_domain_tag(item.tags)
        if domain:
            tags.append(f"domain/{domain}")
        fm = {
            "type": "source",
            "title": parsed.title,
            "slug": slug,
            "domain": domain,
            "platform": parsed.platform,
            "source_url": parsed.source_url,
            "canonical_source": parsed.canonical_source,
            "author": parsed.author,
            "publisher": parsed.publisher,
            "published_at": parsed.published_at.isoformat() if parsed.published_at else None,
            "collected_at": parsed.collected_at.isoformat(),
            "language": parsed.language,
            "media_type": parsed.media_type,
            "raw_path": raw_path.as_posix(),
            "raw_package_path": raw_path.as_posix(),
            "raw_sha256": raw_sha256,
            "content_sha256": content_sha256,
            "source_type": source_type,
            "processed": True,
            "parsing_status": "partial" if parsed.warnings else "success",
            "sync_status": sync_status,
            "sync_targets": [],
            "weknora_sync_status": sync_status,
            "weknora_knowledge_id": None,
            "confidence": "low",
            "tags": tags,
            "graph-excluded": False,
            "generated_by": "llm",
            "digest_status": "pending",
            "digest_model": None,
            "digest_content_sha256": None,
            "digest_generated_at": None,
            "digest_warnings": [],
            "digest_candidates": [],
            "questions_checked_at": None,
            "question_matches": [],
            "ai_enrichment": {},
        }
        body = {
            "content": content_text[:50000],
            "transcript": parsed.transcript,
            "assets": "\n".join([f"- {a.url or a.local_path} {a.alt or ''}" for a in parsed.images + parsed.videos + parsed.audios]) or "无。",
            "limitations": "\n".join([f"- {w}" for w in parsed.warnings]) if parsed.warnings else "- MVP 解析结果可能不完整，需人工抽样审查。",
        }
        target.write_text(source_page(fm, body), encoding="utf-8")
        self.update_index(slug, parsed.title)
        return target

    def find_source_by_content_hash(self, content_hash: str | None) -> Path | None:
        if not content_hash:
            return None
        sources_dir = self.wiki / "sources"
        if not sources_dir.exists():
            return None
        for source_path in sources_dir.glob("*.md"):
            text = source_path.read_text(encoding="utf-8")
            if not text.startswith("---"):
                continue
            try:
                _, fm_text, _ = text.split("---", 2)
                data = yaml.safe_load(fm_text) or {}
            except (ValueError, yaml.YAMLError):
                logger.warning("skipping source page with malformed frontmatter: %s", source_path)
                continue
            if data.get("content_sha256") == content_hash:
                return source_path
        return None

    def update_weknora_status(
        self,
        source_path: Path,
        status: str,
        knowledge_id: str | None = None,
        error: str | None = None,
    ) -> None:
        self.update_sync_status(
            source_path,
            status,
            targets=["weknora"] if status not in {"pending", "skipped"} else [],
            legacy_weknora_status=status,
            legacy_weknora_knowledge_id=knowledge_id,
            error=error,
        )

    def update_sync_status(
        self,
        source_path: Path,
        status: str,
        targets: list[str] | None = None,
        legacy_weknora_status: str | None = None,
        legacy_weknora_knowledge_id: str | None = None,
        error: str | None = None,
    ) -> None:
        text = source_path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            return
        try:
            _, fm_text, body = text.split("---", 2)
            data = yaml.safe_load(fm_text) or {}
        except (ValueError, yaml.YAMLError):
            logger.warning("cannot update sync status; malformed frontmatter in %s", source_path)
            return
        data["sync_status"] = status
        data["sync_targets"] = targets or []
        data["weknora_sync_status"] = legacy_weknora_status or status
        data["weknora_knowledge_id"] = legacy_weknora_knowledge_id
        if error:
            data["sync_error"] = error
            if legacy_weknora_status == "failed":
                data["weknora_sync_error"] = error
        else:
            data.pop("sync_error", None)
            data.pop("weknora_sync_error", None)
        source_path.write_text(
            "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False).strip() + "\n---" + body,
            encoding="utf-8",
        )

    def update_index(self, slug: str, title: str) -> None:
        path = self.wiki / "index.md"
        text = path.read_text(encoding="utf-8") if path.exists() else "# Index\n\n## Recent Sources\n"
        entry = f"- [[{slug}|{title}]]"
        if entry not in text:
            text = text.replace("## Recent Sources\n", f"## Recent Sources\n\n{entry}\n", 1)
        path.write_text(text, encoding="utf-8")

    def append_log(self, op: str, item_id: str, status: str, message: str) -> None:
        self.ensure_structure()
        path = self.wiki / "log.md"
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\n{now} | {op} | {item_id} | {status} | {message}\n")
