from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.digest.chunking import ContentChunk, split_content
from app.digest.input import build_digest_input_from_markdown
from app.digest.models import (
    DigestCandidate,
    DigestInput,
    DigestOutput,
    EvidenceAnchor,
    OutlineChapter,
    StructuredDigestCandidate,
)
from app.digest.linker import (
    SemanticLinker,
    apply_alignments,
    build_semantic_linker,
    cross_domain_hits,
    link_meta_frontmatter,
    load_namespace,
    mentions_from_candidates,
    shortlist,
)
from app.digest.providers import DigestProvider
from app.digest.registry import build_digest_provider
from app.digest.skill import DigestSkill, load_digest_skill
from app.digest.validator import DigestValidator
from app.utils.hash import sha256_text
from app.utils.slug import make_slug
from app.wiki.domains import INBOX_DOMAIN, configured_domains

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DigestRunResult:
    status: str
    source_path: Path
    content_sha256: str
    model: str | None = None
    warnings: list[str] = field(default_factory=list)


class DigestService:
    def __init__(
        self,
        provider: DigestProvider | None = None,
        validator: DigestValidator | None = None,
        linker: SemanticLinker | None = None,
    ) -> None:
        self.provider = provider or build_digest_provider()
        self.validator = validator or DigestValidator()
        # Stage B semantic linker. Defaults to the digest provider's own
        # credentials/model; injected fakes and the null provider yield no
        # linker, so the pipeline keeps the deterministic matcher.
        self.linker = linker if linker is not None else build_semantic_linker(self.provider)

    async def digest_source_page(self, source_path: Path, *, force: bool = False) -> DigestRunResult:
        text = source_path.read_text(encoding="utf-8")
        frontmatter, body = _split_frontmatter(text)
        digest_input = build_digest_input_from_markdown(text, source_path=source_path.as_posix())
        # P-D3.2: user-maintained rules ride along on every compile/link call
        skill = load_digest_skill(_wiki_root_for_source(source_path))
        if skill is not None:
            digest_input = digest_input.model_copy(update={"skill_text": skill.text})

        full_content = _load_full_content(source_path, frontmatter, digest_input)
        use_chunked = (
            len(full_content) > settings.digest_chunk_threshold_chars
            and not digest_input.is_personal_writing
            and self.provider.configured()
        )
        content_sha = sha256_text(full_content) if use_chunked else digest_input.content_sha256

        if (
            not force
            and frontmatter.get("digest_status") == "success"
            and frontmatter.get("digest_content_sha256") == content_sha
        ):
            return DigestRunResult(
                status="unchanged",
                source_path=source_path,
                content_sha256=content_sha,
                model=frontmatter.get("digest_model"),
                warnings=[],
            )

        if use_chunked:
            return await self._digest_chunked(
                source_path, frontmatter, body, digest_input, full_content, content_sha, skill=skill
            )

        provider_result = await self.provider.digest(digest_input)
        warnings = list(provider_result.warnings)
        output = provider_result.output
        status = provider_result.status
        model = provider_result.model or getattr(self.provider, "model", None)
        structured_candidates: list[StructuredDigestCandidate] = []
        link_meta: dict | None = None
        link_domain: str | None = None

        if output is not None:
            validation = self.validator.validate(
                output,
                valid_anchor_ids={anchor.id for anchor in digest_input.evidence_anchors},
                is_personal_writing=digest_input.is_personal_writing,
            )
            output = validation.output
            warnings.extend(validation.warnings)
            if output is not None:
                structured_candidates = _structured_candidates(
                    output,
                    digest_input=digest_input,
                    frontmatter=frontmatter,
                    model=model,
                    content_sha256=digest_input.content_sha256,
                )
                structured_candidates, link_meta, link_warnings, link_domain = await self._link_stage(
                    source_path, frontmatter, digest_input, structured_candidates
                )
                warnings.extend(link_warnings)
                body = _apply_digest_sections(
                    body, output, digest_input, structured_candidates=structured_candidates
                )
                status = "success"
            else:
                status = "warning"

        frontmatter = _apply_digest_frontmatter(
            frontmatter,
            status=status,
            model=model,
            content_sha256=digest_input.content_sha256,
            warnings=warnings,
            output=output,
            digest_input=digest_input,
            structured_candidates=structured_candidates,
            skill_version=skill.version if skill else None,
        )
        _apply_link_frontmatter(frontmatter, link_meta=link_meta, link_domain=link_domain)
        source_path.write_text(_join_frontmatter(frontmatter, body), encoding="utf-8")
        return DigestRunResult(
            status=status,
            source_path=source_path,
            content_sha256=digest_input.content_sha256,
            model=frontmatter.get("digest_model"),
            warnings=warnings,
        )

    async def _digest_chunked(
        self,
        source_path: Path,
        frontmatter: dict,
        body: str,
        digest_input: DigestInput,
        full_content: str,
        content_sha: str,
        skill: DigestSkill | None = None,
    ) -> DigestRunResult:
        """Deep digest for long documents: per-chapter passes + a synthesis pass.

        Produces comprehensive merged candidates and a Structure Outline so a
        book yields a knowledge skeleton instead of a handful of points.
        """
        chunks = split_content(
            full_content,
            target_chars=settings.digest_chunk_chars,
            max_chunks=settings.digest_max_chunks,
        )
        model = getattr(self.provider, "model", None)
        warnings: list[str] = []
        chunk_results: list[tuple[ContentChunk, DigestOutput]] = []
        all_anchors: list[EvidenceAnchor] = []

        semaphore = asyncio.Semaphore(max(1, settings.digest_concurrency))
        chunk_anchor_map: dict[int, list[EvidenceAnchor]] = {}

        async def _run_chunk(chunk: ContentChunk, anchors: list[EvidenceAnchor]):
            chunk_input = DigestInput(
                title=f"{digest_input.title}（{chunk.index}/{len(chunks)}：{chunk.heading}）",
                source_path=digest_input.source_path,
                source_type=digest_input.source_type,
                frontmatter=digest_input.frontmatter,
                frontmatter_yaml=digest_input.frontmatter_yaml,
                content=chunk.text,
                content_sha256=content_sha,
                evidence_anchors=anchors,
                is_personal_writing=False,
                skill_text=digest_input.skill_text,
            )
            async with semaphore:
                return await self.provider.digest(chunk_input)

        for chunk in chunks:
            anchors = _chunk_anchors(chunk)
            chunk_anchor_map[chunk.index] = anchors
            all_anchors.extend(anchors)
        gathered = await asyncio.gather(
            *(_run_chunk(chunk, chunk_anchor_map[chunk.index]) for chunk in chunks),
            return_exceptions=True,
        )
        for chunk, result in zip(chunks, gathered):
            if isinstance(result, BaseException):  # a bad chunk must not sink the book
                logger.error("chunk digest failed for %s chunk %s: %r", source_path, chunk.index, result)
                warnings.append(f"chunk {chunk.index}: digest call failed: {type(result).__name__}: {result}")
                continue
            warnings.extend(f"chunk {chunk.index}: {w}" for w in result.warnings)
            output = result.output
            if output is not None:
                validation = self.validator.validate(
                    output,
                    valid_anchor_ids={anchor.id for anchor in chunk_anchor_map[chunk.index]},
                    is_personal_writing=False,
                )
                output = validation.output
                warnings.extend(f"chunk {chunk.index}: {w}" for w in validation.warnings)
            if output is not None:
                chunk_results.append((chunk, output))

        if not chunk_results:
            warnings.append("chunked digest produced no usable chunk output")
            frontmatter = _apply_digest_frontmatter(
                frontmatter,
                status="warning",
                model=model,
                content_sha256=content_sha,
                warnings=warnings,
                output=None,
                digest_input=digest_input,
                structured_candidates=[],
                digest_mode="chunked",
                digest_chunks=len(chunks),
                skill_version=skill.version if skill else None,
            )
            source_path.write_text(_join_frontmatter(frontmatter, body), encoding="utf-8")
            return DigestRunResult(
                status="warning",
                source_path=source_path,
                content_sha256=content_sha,
                model=frontmatter.get("digest_model"),
                warnings=warnings,
            )

        merged, dropped = _merge_chunk_candidates(
            chunk_results, per_kind_cap=settings.digest_max_candidates_per_kind
        )
        if dropped:
            warnings.append(f"candidate cap reached; dropped {dropped} low-frequency candidates")
        merged, incidental = _filter_incidental_entities(merged, total_chunks=len(chunks))
        if incidental:
            warnings.append(
                f"dropped {incidental} single-chunk entities as incidental (e.g. passing character names)"
            )
        structured = _structured_from_merged(
            merged,
            digest_input=digest_input,
            frontmatter=frontmatter,
            model=model,
            content_sha256=content_sha,
        )
        structured, link_meta, link_warnings, link_domain = await self._link_stage(
            source_path, frontmatter, digest_input, structured
        )
        warnings.extend(link_warnings)

        synthesis, synth_warnings = await self._synthesize(digest_input, chunk_results, structured)
        warnings.extend(synth_warnings)
        final_output = synthesis or _fallback_synthesis(chunk_results, structured)
        final_output = _merge_tags_into_output(final_output, chunk_results)
        outline = _grounded_outline(final_output.outline, chunk_results, structured)

        body = _apply_digest_sections(
            body,
            final_output,
            digest_input,
            structured_candidates=structured,
            evidence_anchors=all_anchors,
            outline_markdown=_format_outline(outline, structured),
        )
        frontmatter = _apply_digest_frontmatter(
            frontmatter,
            status="success",
            model=model,
            content_sha256=content_sha,
            warnings=warnings,
            output=final_output,
            digest_input=digest_input,
            structured_candidates=structured,
            digest_mode="chunked",
            digest_chunks=len(chunks),
            skill_version=skill.version if skill else None,
        )
        # Machine-readable hierarchy: source -> chapter -> concept. The graph
        # API renders chapter nodes from this, giving the requested
        # multi-level structure instead of a flat star.
        frontmatter["digest_outline"] = _outline_frontmatter(outline, structured)
        _apply_link_frontmatter(frontmatter, link_meta=link_meta, link_domain=link_domain)
        source_path.write_text(_join_frontmatter(frontmatter, body), encoding="utf-8")
        return DigestRunResult(
            status="success",
            source_path=source_path,
            content_sha256=content_sha,
            model=frontmatter.get("digest_model"),
            warnings=warnings,
        )

    async def _link_stage(
        self,
        source_path: Path,
        frontmatter: dict,
        digest_input: DigestInput,
        structured: list[StructuredDigestCandidate],
    ) -> tuple[list[StructuredDigestCandidate], dict | None, list[str], str | None]:
        """Stage B (§4.2/§4.7): one semantic link call over the domain-scoped
        namespace, refining matched_slug/proposed_action on the structured
        candidates. Also classifies untagged sources into a domain (closed
        set; low confidence -> inbox). On any failure the deterministic
        string matching already baked into the candidates stands, i.e. the
        pre-v3 behavior.

        Returns (candidates, digest_link frontmatter dict | None,
        warnings, newly determined domain | None)."""
        no_link = (structured, None, [], None)
        if self.linker is None or not self.linker.configured():
            return no_link
        if not structured or digest_input.is_personal_writing:
            return no_link
        wiki_root = _wiki_root_for_source(source_path)
        if wiki_root is None:
            return no_link
        namespace = load_namespace(wiki_root)
        domain = frontmatter.get("domain")
        domain = domain if isinstance(domain, str) and domain else None
        mentions = mentions_from_candidates(structured)
        mention_names = [mention.name for mention in mentions]
        # inbox = "not yet routed": match against the whole library so an
        # unrouted source cannot re-create duplicates of pages it can't see
        if domain and domain != INBOX_DOMAIN:
            in_domain = [page for page in namespace if page.domain in (None, domain)]
            cross = cross_domain_hits(
                mention_names, [page for page in namespace if page.domain not in (None, domain)]
            )
        else:
            in_domain, cross = namespace, []
        # domain layer active = anything configured beyond the inbox fallback
        classify = domain is None and len(configured_domains()) > 1
        try:
            result = await self.linker.link(
                mentions,
                shortlist(mention_names, in_domain),
                cross_domain=cross,
                classify_domain=classify,
                skill_text=digest_input.skill_text,
            )
        except Exception as exc:  # a linker bug must never sink the digest
            logger.exception("link stage crashed for %s", source_path)
            return (
                structured,
                link_meta_frontmatter(self.linker.model, {}, status="error"),
                [f"link: stage crashed, kept string matching: {type(exc).__name__}"],
                None,
            )
        if result is None:
            return (
                structured,
                link_meta_frontmatter(self.linker.model, {}, status="fallback"),
                [
                    f"link: call failed after {self.linker.attempts} attempts; "
                    "kept deterministic string matching"
                ],
                None,
            )
        refined, alignment_meta = apply_alignments(structured, result)
        warnings = [w if w.startswith("link:") else f"link: {w}" for w in result.warnings]
        new_domain: str | None = None
        if classify:
            new_domain = result.source_domain or INBOX_DOMAIN
            if result.source_domain is None:
                warnings.append("link: model returned no source domain; routed to inbox")
        return refined, link_meta_frontmatter(self.linker.model, alignment_meta), warnings, new_domain

    async def _synthesize(
        self,
        digest_input: DigestInput,
        chunk_results: list[tuple[ContentChunk, DigestOutput]],
        structured: list[StructuredDigestCandidate],
    ) -> tuple[DigestOutput | None, list[str]]:
        """Document-level pass over chapter summaries to build the skeleton."""
        pseudo_anchors = [
            EvidenceAnchor(
                id=f"S{chunk.index}",
                section="Chapter Summary",
                text=f"{chunk.heading}: {(output.summary or '')[:280]}",
            )
            for chunk, output in chunk_results
        ]
        concept_names = [c.name for c in structured if c.kind == "concept"][:80]
        content = "\n\n".join(
            f"## {chunk.heading}\n{output.summary or ''}" for chunk, output in chunk_results
        )
        content += "\n\n## Extracted concept candidates\n" + "\n".join(f"- {n}" for n in concept_names)
        synth_input = DigestInput(
            title=f"{digest_input.title}（document synthesis）",
            source_path=digest_input.source_path,
            source_type=digest_input.source_type,
            frontmatter=digest_input.frontmatter,
            frontmatter_yaml=digest_input.frontmatter_yaml,
            content=content,
            content_sha256=digest_input.content_sha256,
            evidence_anchors=pseudo_anchors,
            is_personal_writing=False,
            skill_text=digest_input.skill_text,
        )
        try:
            result = await self.provider.digest(synth_input)
        except Exception as exc:
            logger.exception("synthesis digest failed for %s", digest_input.source_path)
            return None, [f"synthesis: digest call failed: {exc}"]
        warnings = [f"synthesis: {w}" for w in result.warnings]
        output = result.output
        if output is None:
            return None, warnings
        validation = self.validator.validate(
            output,
            valid_anchor_ids={anchor.id for anchor in pseudo_anchors},
            is_personal_writing=False,
        )
        warnings.extend(f"synthesis: {w}" for w in validation.warnings)
        output = validation.output
        if output is None:
            return None, warnings
        # Rewrite chapter-summary pseudo anchors to a real anchor of that chunk
        # so the persisted Evidence section stays self-contained.
        anchor_map = {
            f"S{chunk.index}": f"E{chunk.index}-1" for chunk, _ in chunk_results
        }
        for point in output.key_points:
            point.evidence = [anchor_map.get(ev, ev) for ev in point.evidence]
        return output, warnings


def _split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}, text
    try:
        return yaml.safe_load(parts[1]) or {}, parts[2].lstrip("\n")
    except yaml.YAMLError:
        return {}, text


def _join_frontmatter(frontmatter: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body.lstrip("\n")


def _apply_digest_frontmatter(
    frontmatter: dict,
    *,
    status: str,
    model: str | None,
    content_sha256: str,
    warnings: list[str],
    output: DigestOutput | None,
    digest_input: DigestInput,
    structured_candidates: list[StructuredDigestCandidate],
    digest_mode: str = "single",
    digest_chunks: int | None = None,
    skill_version: str | None = None,
) -> dict:
    data = dict(frontmatter)
    data["digest_status"] = status
    data["digest_model"] = model or "null"
    data["digest_content_sha256"] = content_sha256
    data["digest_generated_at"] = datetime.now(timezone.utc).isoformat()
    data["digest_warnings"] = warnings
    data["digest_mode"] = digest_mode
    if skill_version is not None:
        # behavior provenance (§3): which skill revision shaped this digest
        data["digest_skill_version"] = skill_version
    if digest_chunks is not None:
        data["digest_chunks"] = digest_chunks
    if digest_input.is_personal_writing:
        data["source_type"] = "personal-writing"
    if output is not None:
        existing_tags = data.get("tags") or []
        if not isinstance(existing_tags, list):
            existing_tags = [str(existing_tags)]
        merged_tags = []
        for tag in [*existing_tags, *output.tags]:
            if tag not in merged_tags:
                merged_tags.append(tag)
        data["tags"] = merged_tags
        data["ai_enrichment"] = {
            **(data.get("ai_enrichment") or {}),
            "digest": {
                "generated_by": "llm",
                "provider": "digest",
                "model": model or "unknown",
                "at": data["digest_generated_at"],
                "candidate_count": len(structured_candidates),
            },
        }
        data["digest_candidates"] = [
            candidate.model_dump(mode="json") for candidate in structured_candidates
        ]
    elif "digest_candidates" not in data:
        data["digest_candidates"] = []
    return data


def _apply_link_frontmatter(frontmatter: dict, *, link_meta: dict | None, link_domain: str | None) -> None:
    """Persist Stage B outcomes: the digest_link alignment map (audit trail
    the planner revalidates at plan time) and, for previously untagged
    sources, the closed-set domain classification."""
    if link_meta is not None:
        frontmatter["digest_link"] = link_meta
    if link_domain and not frontmatter.get("domain"):
        frontmatter["domain"] = link_domain


def _structured_candidates(
    output: DigestOutput,
    *,
    digest_input: DigestInput,
    frontmatter: dict,
    model: str | None,
    content_sha256: str,
) -> list[StructuredDigestCandidate]:
    source_slug = str(frontmatter.get("slug") or Path(digest_input.source_path).stem)
    candidates: list[StructuredDigestCandidate] = []
    for index, candidate in enumerate(output.concept_candidates, start=1):
        candidates.append(
            _structured_candidate(
                candidate,
                kind="concept",
                candidate_id=f"{source_slug}:C{index}",
                digest_input=digest_input,
                model=model,
                content_sha256=content_sha256,
            )
        )
    for index, candidate in enumerate(output.entity_candidates, start=1):
        candidates.append(
            _structured_candidate(
                candidate,
                kind="entity",
                candidate_id=f"{source_slug}:E{index}",
                digest_input=digest_input,
                model=model,
                content_sha256=content_sha256,
            )
        )
    return candidates


def _structured_candidate(
    candidate: DigestCandidate,
    *,
    kind: str,
    candidate_id: str,
    digest_input: DigestInput,
    model: str | None,
    content_sha256: str,
) -> StructuredDigestCandidate:
    matched_slug = _matched_existing_slug(candidate.name, kind=kind, source_path=Path(digest_input.source_path))
    proposed_action = _proposed_action(
        kind=kind,
        matched_slug=matched_slug,
        is_personal_writing=digest_input.is_personal_writing,
    )
    return StructuredDigestCandidate(
        id=candidate_id,
        kind=kind,
        name=candidate.name,
        description=candidate.description,
        evidence=candidate.evidence,
        confidence=candidate.confidence if candidate.confidence in {"low", "medium", "high"} else "low",
        matched_slug=matched_slug,
        proposed_action=proposed_action,
        review_status="candidate",
        generated_by="llm",
        model=model or "unknown",
        content_sha256=content_sha256,
        external_fact_support=not digest_input.is_personal_writing,
    )


def _proposed_action(*, kind: str, matched_slug: str | None, is_personal_writing: bool) -> str:
    if is_personal_writing:
        return "skip"
    if kind == "concept":
        return "update_concept" if matched_slug else "create_concept"
    return "update_entity" if matched_slug else "create_entity"


def _matched_existing_slug(name: str, *, kind: str, source_path: Path) -> str | None:
    wiki_root = _wiki_root_for_source(source_path)
    if wiki_root is None:
        return None
    directory = wiki_root / ("concepts" if kind == "concept" else "entities")
    slug = make_slug(name)
    if not slug:
        return None
    if (directory / f"{slug}.md").exists():
        return slug
    # domain subdirectories (§4.7); slugs stay unique across the library
    if directory.exists() and any(directory.rglob(f"{slug}.md")):
        return slug
    return None


def _wiki_root_for_source(source_path: Path) -> Path | None:
    if source_path.parent.name == "sources" and source_path.parent.parent.name == "wiki":
        return source_path.parent.parent
    return None


def _apply_digest_sections(
    body: str,
    output: DigestOutput,
    digest_input: DigestInput,
    *,
    structured_candidates: list[StructuredDigestCandidate],
    evidence_anchors: list[EvidenceAnchor] | None = None,
    outline_markdown: str | None = None,
) -> str:
    concepts = [c for c in structured_candidates if c.kind == "concept"]
    entities = [c for c in structured_candidates if c.kind == "entity"]
    linkable = not digest_input.is_personal_writing
    anchors = evidence_anchors if evidence_anchors is not None else digest_input.evidence_anchors
    body = _replace_section(body, "Summary", output.summary or "暂无摘要。")
    body = _replace_section(body, "Key Points", _format_points(output.key_points))
    if outline_markdown is not None:
        body = _upsert_outline_section(body, outline_markdown)
    body = _replace_section(body, "Concepts Extracted", _format_candidates(concepts, linkable=linkable))
    body = _replace_section(body, "Entities Extracted", _format_candidates(entities, linkable=linkable))
    body = _replace_section(body, "Evidence", _format_evidence(anchors))
    body = _replace_section(body, "Limitations", _format_list(output.limitations, fallback="- 暂无。"))
    body = _replace_section(body, "Related Questions", _format_list(output.related_questions, fallback="- 暂无。"))
    body = _replace_section(body, "Confidence Notes", _format_list(output.confidence_notes, fallback="- 暂无。"))
    return body


def _upsert_outline_section(body: str, outline_markdown: str) -> str:
    """Place Structure Outline right after Key Points on first insertion."""
    if "## Structure Outline" in body:
        return _replace_section(body, "Structure Outline", outline_markdown)
    marker = "## Key Points"
    start = body.find(marker)
    if start == -1:
        return _replace_section(body, "Structure Outline", outline_markdown)
    next_start = body.find("\n## ", start + len(marker))
    block = f"\n## Structure Outline\n\n{outline_markdown.rstrip()}\n"
    if next_start == -1:
        return body.rstrip() + block
    return body[:next_start] + block + body[next_start:]


def _replace_section(body: str, heading: str, replacement: str) -> str:
    marker = f"## {heading}"
    start = body.find(marker)
    if start == -1:
        return body.rstrip() + f"\n\n{marker}\n\n{replacement.rstrip()}\n"
    content_start = start + len(marker)
    next_start = body.find("\n## ", content_start)
    if next_start == -1:
        return body[:content_start].rstrip() + "\n\n" + replacement.rstrip() + "\n"
    return body[:content_start].rstrip() + "\n\n" + replacement.rstrip() + "\n" + body[next_start:]


def _format_points(points) -> str:
    if not points:
        return "- 暂无。"
    return "\n".join(f"- {point.text} (evidence: {', '.join(point.evidence)})" for point in points)


def _format_candidates(candidates: list[StructuredDigestCandidate], *, linkable: bool = True) -> str:
    if not candidates:
        return "- 暂无。"
    lines = []
    for candidate in candidates:
        description = f" - {candidate.description}" if candidate.description else ""
        lines.append(
            f"- {_candidate_label(candidate, linkable=linkable)} (candidate, confidence: {candidate.confidence})"
            f"{description} (evidence: {', '.join(candidate.evidence)})"
        )
    return "\n".join(lines)


def _candidate_label(candidate: StructuredDigestCandidate, *, linkable: bool) -> str:
    """Render a candidate as an Obsidian-style wikilink where possible.

    Matched candidates link to the existing page; unmatched ones link to the
    slug a safe-create would use, which Obsidian shows as an unresolved
    (ghost) node until the draft page lands. Personal-writing sources keep
    plain text so the author's own framing does not create knowledge-graph
    edges that look like external facts.
    """
    if not linkable:
        return candidate.name
    slug = candidate.matched_slug or make_slug(candidate.name, fallback="")
    if not slug:
        return candidate.name
    return f"[[{slug}|{candidate.name}]]"


def _format_list(items: list[str], *, fallback: str) -> str:
    if not items:
        return fallback
    return "\n".join(f"- {item}" for item in items)


def _format_evidence(anchors: list[EvidenceAnchor], *, max_rendered: int = 500, text_limit: int = 240) -> str:
    if not anchors:
        return "- 暂无。"
    lines = [
        f"- {anchor.id} [{anchor.section}] {anchor.text[:text_limit]}"
        for anchor in anchors[:max_rendered]
    ]
    if len(anchors) > max_rendered:
        lines.append(f"- …… 其余 {len(anchors) - max_rendered} 条锚点略（完整原文见 raw 包 content.md）。")
    return "\n".join(lines)


def _load_full_content(source_path: Path, frontmatter: dict, digest_input: DigestInput) -> str:
    """Prefer the untruncated raw content.md for long documents.

    Source pages cap Extracted Content for readability, so a book's second
    half never reaches the page. The raw package keeps the full text.
    """
    raw_dir = _resolve_raw_dir(source_path, frontmatter.get("raw_path") or frontmatter.get("raw_package_path"))
    if raw_dir is not None:
        content_md = raw_dir / "content.md"
        if content_md.exists():
            try:
                raw_text = content_md.read_text(encoding="utf-8")
            except OSError:
                logger.warning("could not read raw content for %s", source_path)
                raw_text = ""
            if len(raw_text) > len(digest_input.content):
                return raw_text
    return digest_input.content


def _resolve_raw_dir(source_path: Path, raw_path_value) -> Path | None:
    if not raw_path_value:
        return None
    path = Path(str(raw_path_value))
    if path.exists():
        return path
    # raw_path may have been recorded relative to a different working
    # directory; re-anchor it under this page's knowledge base root.
    parts = path.parts
    if "raw" in parts:
        kb_root = source_path.parent.parent.parent  # wiki/sources/x.md -> kb root
        candidate = kb_root.joinpath(*parts[parts.index("raw"):])
        if candidate.exists():
            return candidate
    return None


def _chunk_anchors(chunk: ContentChunk) -> list[EvidenceAnchor]:
    from app.digest.input import _paragraphs  # shared paragraph splitting semantics

    anchors: list[EvidenceAnchor] = []
    for paragraph in _paragraphs(chunk.text):
        anchors.append(
            EvidenceAnchor(
                id=f"E{chunk.index}-{len(anchors) + 1}",
                section=chunk.heading or f"第 {chunk.index} 部分",
                text=paragraph[:600],
            )
        )
    return anchors


def _merge_chunk_candidates(
    chunk_results: list[tuple[ContentChunk, DigestOutput]],
    *,
    per_kind_cap: int,
) -> tuple[list[dict], int]:
    """Deduplicate candidates across chunks by slug; merge evidence.

    Returns (merged list ordered concepts-then-entities by frequency, dropped count).
    """
    merged: dict[tuple[str, str], dict] = {}
    order: list[tuple[str, str]] = []
    for chunk, output in chunk_results:
        for kind, items in (("concept", output.concept_candidates), ("entity", output.entity_candidates)):
            for cand in items:
                name = (cand.name or "").strip()
                if not name:
                    continue
                key = (kind, make_slug(name, fallback=name.lower()))
                entry = merged.get(key)
                if entry is None:
                    entry = {
                        "kind": kind,
                        "name": name,
                        "description": cand.description,
                        "evidence": [],
                        "group": chunk.index,
                        "count": 0,
                        "appearance": len(order),
                    }
                    merged[key] = entry
                    order.append(key)
                entry["count"] += 1
                if not entry["description"] and cand.description:
                    entry["description"] = cand.description
                for ev in cand.evidence:
                    if ev not in entry["evidence"] and len(entry["evidence"]) < 8:
                        entry["evidence"].append(ev)
    dropped = 0
    result: list[dict] = []
    for kind in ("concept", "entity"):
        entries = [merged[key] for key in order if key[0] == kind]
        entries.sort(key=lambda e: (-e["count"], e["appearance"]))
        result.extend(entries[:per_kind_cap])
        dropped += max(0, len(entries) - per_kind_cap)
    return result, dropped


def _filter_incidental_entities(merged: list[dict], *, total_chunks: int) -> tuple[list[dict], int]:
    """Drop entities that only ever appear in a single chunk of a long work.

    A concept can legitimately be chapter-local (it is part of that chapter's
    skeleton), but an entity mentioned once in a whole book is almost always
    incidental — a passing character, place or example."""
    if total_chunks < 3:
        return merged, 0
    kept: list[dict] = []
    dropped = 0
    for entry in merged:
        if entry["kind"] == "entity" and entry["count"] < settings.digest_entity_min_chunks:
            dropped += 1
            continue
        kept.append(entry)
    return kept, dropped


def _outline_frontmatter(
    outline: list[OutlineChapter], structured: list[StructuredDigestCandidate]
) -> list[dict]:
    name_to_slug: dict[str, str] = {}
    for candidate in structured:
        slug = candidate.matched_slug or make_slug(candidate.name, fallback="")
        if slug:
            name_to_slug[candidate.name] = slug
    return [
        {
            "title": chapter.title,
            "summary": chapter.summary,
            "concepts": [
                {"name": name, "slug": name_to_slug.get(name)}
                for name in chapter.concepts
                if name_to_slug.get(name)
            ],
        }
        for chapter in outline
    ]


def _structured_from_merged(
    merged: list[dict],
    *,
    digest_input: DigestInput,
    frontmatter: dict,
    model: str | None,
    content_sha256: str,
) -> list[StructuredDigestCandidate]:
    source_slug = str(frontmatter.get("slug") or Path(digest_input.source_path).stem)
    structured: list[StructuredDigestCandidate] = []
    counters = {"concept": 0, "entity": 0}
    for entry in merged:
        kind = entry["kind"]
        counters[kind] += 1
        candidate_id = f"{source_slug}:{'C' if kind == 'concept' else 'E'}{counters[kind]}"
        base = _structured_candidate(
            DigestCandidate(
                name=entry["name"],
                description=entry["description"],
                evidence=entry["evidence"],
                confidence="low",
            ),
            kind=kind,
            candidate_id=candidate_id,
            digest_input=digest_input,
            model=model,
            content_sha256=content_sha256,
        )
        structured.append(base.model_copy(update={"group": entry["group"]}))
    return structured


def _fallback_synthesis(
    chunk_results: list[tuple[ContentChunk, DigestOutput]],
    structured: list[StructuredDigestCandidate],
) -> DigestOutput:
    """Deterministic skeleton when the synthesis call fails: chapter headings
    plus each chapter's own concepts still form a usable outline."""
    by_group: dict[int, list[str]] = {}
    for candidate in structured:
        if candidate.kind == "concept" and candidate.group is not None:
            by_group.setdefault(candidate.group, []).append(candidate.name)
    outline = [
        OutlineChapter(
            title=chunk.heading or f"第 {chunk.index} 部分",
            summary=(output.summary or "")[:160] or None,
            concepts=by_group.get(chunk.index, [])[:8],
        )
        for chunk, output in chunk_results
    ]
    key_points = []
    for chunk, output in chunk_results:
        key_points.extend(output.key_points[:2])
    summary = " ".join((output.summary or "").strip() for _, output in chunk_results[:6]).strip()
    return DigestOutput(
        summary=summary[:1200] or "暂无摘要。",
        key_points=key_points[:20],
        tags=[],
        related_questions=[],
        limitations=["文档级综合轮失败，此大纲由各章节结果确定性拼装。"],
        confidence_notes=["章节级候选未经全书交叉验证，置信度保持 low。"],
        outline=outline,
    )


def _merge_tags_into_output(
    output: DigestOutput, chunk_results: list[tuple[ContentChunk, DigestOutput]]
) -> DigestOutput:
    tags: list[str] = []
    for tag in output.tags + [t for _, o in chunk_results for t in o.tags]:
        if tag and tag not in tags:
            tags.append(tag)
    return output.model_copy(update={"tags": tags[:20]})


def _grounded_outline(
    outline: list[OutlineChapter],
    chunk_results: list[tuple[ContentChunk, DigestOutput]],
    structured: list[StructuredDigestCandidate],
) -> list[OutlineChapter]:
    """Keep only outline concepts that exist among extracted candidates, so
    the skeleton never contains unevidenced names. Falls back to per-chapter
    extraction when the model returned no outline."""
    known = {c.name for c in structured if c.kind == "concept"}
    grounded = [
        OutlineChapter(
            title=chapter.title,
            summary=chapter.summary,
            concepts=[name for name in chapter.concepts if name in known],
        )
        for chapter in outline
        if chapter.title.strip()
    ]
    if grounded:
        return grounded
    return _fallback_synthesis(chunk_results, structured).outline


def _format_outline(outline: list[OutlineChapter], structured: list[StructuredDigestCandidate]) -> str:
    if not outline:
        return "- 暂无。"
    name_to_slug: dict[str, str] = {}
    for candidate in structured:
        slug = candidate.matched_slug or make_slug(candidate.name, fallback="")
        if slug:
            name_to_slug[candidate.name] = slug
    lines: list[str] = []
    for chapter in outline:
        suffix = f" — {chapter.summary}" if chapter.summary else ""
        lines.append(f"- **{chapter.title}**{suffix}")
        for name in chapter.concepts:
            slug = name_to_slug.get(name)
            label = f"[[{slug}|{name}]]" if slug else name
            lines.append(f"  - {label}")
    return "\n".join(lines)
