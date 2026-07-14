from __future__ import annotations

from datetime import datetime, timezone

import yaml

from app.wiki.candidates import ConceptEntityPlanner
from scripts.wiki_lint import collect_issues


def _write_markdown(path, frontmatter: dict, body: str = ""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n"
        + body,
        encoding="utf-8",
    )


def _source_page(root, *, candidates: list[dict], slug: str = "source-one"):
    raw = root / "raw" / "web" / "pkg"
    raw.mkdir(parents=True, exist_ok=True)
    source = root / "wiki" / "sources" / f"{slug}.md"
    _write_markdown(
        source,
        {
            "type": "source",
            "title": "Source One",
            "slug": slug,
            "platform": "web",
            "source_url": "https://example.com/source-one",
            "canonical_source": "https://example.com/source-one",
            "collected_at": "2026-07-03T00:00:00+00:00",
            "raw_path": raw.as_posix(),
            "raw_sha256": "rawhash",
            "content_sha256": "source-content-hash",
            "digest_content_sha256": "digest-content-hash",
            "digest_candidates": candidates,
        },
        """# Source One

## Summary

This source explains durable wiki compilation for reviewed knowledge pages.

## Extracted Content

Durable wiki compilation turns source evidence into reviewable concept drafts.

## Evidence

- E1 [Extracted Content] Durable wiki compilation turns source evidence into reviewable concept drafts.
- E2 [Extracted Content] Entity records remain low confidence until reviewed.
""",
    )
    return source


def _candidate(candidate_id: str, name: str, *, kind: str = "concept", evidence=None, **extra):
    data = {
        "id": candidate_id,
        "kind": kind,
        "name": name,
        "description": f"{name} description.",
        "evidence": evidence if evidence is not None else ["E1"],
        "confidence": "low",
        "matched_slug": None,
        "proposed_action": None,
        "review_status": "candidate",
        "generated_by": "llm",
        "model": "deepseek-v4-pro",
        "content_sha256": "digest-content-hash",
        "external_fact_support": True,
    }
    data.update(extra)
    return data


def _read_fm_body(path):
    text = path.read_text(encoding="utf-8")
    _, fm_text, body = text.split("---", 2)
    return yaml.safe_load(fm_text) or {}, body


def _existing_concept_page(
    root,
    *,
    slug: str,
    title: str,
    source_slug: str,
    candidate_id: str,
    evidence: list[str],
    confidence: str = "low",
    updated: str = "2026-01-01",
    aliases: list[str] | None = None,
):
    """A P2.1-style safe-created concept page with one supporting source,
    used as the "already exists" fixture for P-D3.0 update tests."""
    path = root / "wiki" / "concepts" / f"{slug}.md"
    _write_markdown(
        path,
        {
            "type": "concept",
            "title": title,
            "slug": slug,
            "aliases": aliases or [],
            "date": "2026-01-01",
            "updated": updated,
            "source_count": 1,
            "confidence": confidence,
            "domain_volatility": "medium",
            "last_reviewed": None,
            "tags": ["concept"],
            "generated_by": "llm",
            "review_status": "candidate",
            "supporting_sources": [
                {"source_slug": source_slug, "candidate_id": candidate_id, "evidence": list(evidence)}
            ],
        },
        f"""# {title}

## Definition

{title} description.

## Source Evidence

- Source: [[{source_slug}|Source Title]]
- Candidate: `{candidate_id}`
- Evidence anchors: {", ".join(evidence)}

## Review Notes

This page was created by the P2.1 safe-create workflow as a low-confidence draft. It must remain reviewable, source-grounded, and must not be promoted, merged, or renamed without an explicit plan and user confirmation.
""",
    )
    return path


def _new_source(root, *, slug: str, title: str, candidates: list[dict], source_type: str | None = None):
    """A second (or third) source page distinct from `_source_page`'s
    fixed "source-one", so update_* actions can be planned across sources."""
    raw = root / "raw" / "web" / slug
    raw.mkdir(parents=True, exist_ok=True)
    path = root / "wiki" / "sources" / f"{slug}.md"
    frontmatter = {
        "type": "source",
        "title": title,
        "slug": slug,
        "platform": "web",
        "source_url": f"https://example.com/{slug}",
        "canonical_source": f"https://example.com/{slug}",
        "collected_at": "2026-07-10T00:00:00+00:00",
        "raw_path": raw.as_posix(),
        "raw_sha256": "rawhash",
        "content_sha256": f"{slug}-content-hash",
        "digest_content_sha256": f"{slug}-digest-hash",
        "digest_candidates": candidates,
    }
    if source_type is not None:
        frontmatter["source_type"] = source_type
    _write_markdown(
        path,
        frontmatter,
        f"""# {title}

## Summary

{title} summary body.

## Evidence

- E1 [Extracted Content] {title} evidence line one.
""",
    )
    return path


def test_planner_emits_create_update_merge_and_skip_actions(tmp_path):
    root = tmp_path / "knowledge-base"
    _write_markdown(
        root / "wiki" / "concepts" / "existing-concept.md",
        {
            "type": "concept",
            "title": "Existing Concept",
            "slug": "existing-concept",
            "aliases": ["Known Alias"],
            "confidence": "low",
        },
        "# Existing Concept\n\nExisting body with enough content for tests.",
    )
    _write_markdown(
        root / "wiki" / "concepts" / "durable-wiki.md",
        {"type": "concept", "title": "Durable Wiki", "slug": "durable-wiki", "aliases": []},
        "# Durable Wiki\n\nExisting body with enough content for tests.",
    )
    source = _source_page(
        root,
        candidates=[
            _candidate("source-one:C1", "New Concept"),
            _candidate("source-one:C2", "Known Alias"),
            _candidate("source-one:C3", "Durable Wiki Compilation"),
            _candidate("source-one:C4", "Data"),
            _candidate("source-one:C5", "No Evidence", evidence=[]),
            _candidate("source-one:E1", "New Entity", kind="entity", evidence=["E2"]),
        ],
    )

    plan = ConceptEntityPlanner(root=root).plan_source(source)

    actions = {action.candidate_id: action for action in plan.actions}
    assert actions["source-one:C1"].action == "create_concept"
    assert actions["source-one:C1"].requires_confirmation is False
    assert actions["source-one:C2"].action == "update_concept"
    assert actions["source-one:C2"].target_slug == "existing-concept"
    assert actions["source-one:C3"].action == "needs_user_merge"
    assert actions["source-one:C3"].target_slug == "durable-wiki"
    assert actions["source-one:C3"].requires_confirmation is True
    assert actions["source-one:C4"].action == "skip"
    assert "generic" in actions["source-one:C4"].reason
    assert actions["source-one:C5"].action == "skip"
    assert "evidence" in actions["source-one:C5"].reason
    assert actions["source-one:E1"].action == "create_entity"


def test_safe_create_only_applies_new_low_confidence_pages(tmp_path):
    root = tmp_path / "knowledge-base"
    source = _source_page(
        root,
        candidates=[
            _candidate("source-one:C1", "Reviewable Concept"),
            _candidate("source-one:E1", "Reviewable Entity", kind="entity", evidence=["E2"]),
            _candidate("source-one:C2", "Data"),
        ],
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source)

    result = planner.apply_safe_creates(plan)

    concept = root / "wiki" / "concepts" / "reviewable-concept.md"
    entity = root / "wiki" / "entities" / "reviewable-entity.md"
    assert result.created_paths == [concept, entity]
    concept_fm = yaml.safe_load(concept.read_text(encoding="utf-8").split("---", 2)[1])
    entity_fm = yaml.safe_load(entity.read_text(encoding="utf-8").split("---", 2)[1])
    assert concept_fm["confidence"] == "low"
    assert concept_fm["review_status"] == "candidate"
    assert concept_fm["supporting_sources"] == [
        {"source_slug": "source-one", "candidate_id": "source-one:C1", "evidence": ["E1"]}
    ]
    assert entity_fm["confidence"] == "low"
    assert entity_fm["review_status"] == "candidate"
    assert not (root / "wiki" / "concepts" / "data.md").exists()
    assert "Reviewable Concept" in (root / "wiki" / "index.md").read_text(encoding="utf-8")

    # mirror what a real digest writes into the source page: backlinks in
    # the Concepts/Entities Extracted sections (the P-D3.5 orphan check
    # counts inbound wikilinks from non-system pages)
    text = source.read_text(encoding="utf-8") + (
        "\n## Concepts Extracted\n\n- [[reviewable-concept|Reviewable Concept]] (candidate)\n"
        "\n## Entities Extracted\n\n- [[reviewable-entity|Reviewable Entity]] (candidate)\n"
    )
    source.write_text(text, encoding="utf-8")

    _, issues = collect_issues(root)
    assert issues == []


def test_safe_create_never_applies_merge_or_update_actions(tmp_path):
    root = tmp_path / "knowledge-base"
    _write_markdown(
        root / "wiki" / "concepts" / "durable-wiki.md",
        {"type": "concept", "title": "Durable Wiki", "slug": "durable-wiki", "aliases": []},
        "# Durable Wiki\n\nExisting body with enough content for lint and merge planning.",
    )
    before = (root / "wiki" / "concepts" / "durable-wiki.md").read_text(encoding="utf-8")
    source = _source_page(root, candidates=[_candidate("source-one:C1", "Durable Wiki Compilation")])
    planner = ConceptEntityPlanner(root=root)

    plan = planner.plan_source(source)
    result = planner.apply_safe_creates(plan)

    assert plan.actions[0].action == "needs_user_merge"
    assert plan.actions[0].requires_confirmation is True
    assert result.created_paths == []
    assert (root / "wiki" / "concepts" / "durable-wiki.md").read_text(encoding="utf-8") == before


# --- P-D3.0: update_* is applied as a deterministic increment ------------


def test_update_appends_supporting_source_and_is_idempotent(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    source_b = _new_source(
        root,
        slug="source-b",
        title="Source B",
        candidates=[_candidate("source-b:C9", "储蓄", evidence=["E5", "E6"])],
    )
    planner = ConceptEntityPlanner(root=root)

    plan = planner.plan_source(source_b)
    action = next(a for a in plan.actions if a.candidate_id == "source-b:C9")
    assert action.action == "update_concept"
    assert action.target_slug == "chu-xu"

    result = planner.apply_safe_creates(plan)
    concept_path = root / "wiki" / "concepts" / "chu-xu.md"
    assert result.updated_paths == [concept_path]
    assert result.created_paths == []

    fm, _ = _read_fm_body(concept_path)
    assert fm["supporting_sources"] == [
        {"source_slug": "source-a", "candidate_id": "source-a:C1", "evidence": ["E1"]},
        {"source_slug": "source-b", "candidate_id": "source-b:C9", "evidence": ["E5", "E6"]},
    ]
    assert fm["source_count"] == 2
    assert fm["confidence"] == "low"  # confidence is never auto-touched

    before_text = concept_path.read_text(encoding="utf-8")

    # Re-plan (fresh match against current wiki state) and re-apply: the
    # candidate is already recorded, so this must be a true no-op.
    plan_again = planner.plan_source(source_b)
    result_again = planner.apply_safe_creates(plan_again)
    assert result_again.updated_paths == []
    assert result_again.created_paths == []
    assert concept_path.read_text(encoding="utf-8") == before_text


def test_source_count_counts_distinct_sources_not_supporting_entries(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    # A second candidate from the *same* source (e.g. a different digest
    # chunk) matching the same page under a different candidate_id.
    source_a_again = _new_source(
        root,
        slug="source-a",
        title="Source A",
        candidates=[_candidate("source-a:C2", "储蓄", evidence=["E9"])],
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_a_again)
    result = planner.apply_safe_creates(plan)

    concept_path = root / "wiki" / "concepts" / "chu-xu.md"
    assert result.updated_paths == [concept_path]
    fm, _ = _read_fm_body(concept_path)
    assert len(fm["supporting_sources"]) == 2
    assert fm["source_count"] == 1  # still one distinct source_slug


def test_update_source_evidence_line_appended_and_not_duplicated(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    source_b = _new_source(
        root,
        slug="source-b",
        title="Source B",
        candidates=[_candidate("source-b:C9", "储蓄", evidence=["E5", "E6"])],
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_b)
    result = planner.apply_safe_creates(plan)
    concept_path = root / "wiki" / "concepts" / "chu-xu.md"
    assert len(result.updated_paths) == 1

    _, body = _read_fm_body(concept_path)
    expected_line = "- Source: [[source-b|Source B]] — candidate `source-b:C9`, evidence: E5, E6"
    assert expected_line in body
    assert body.count("source-b:C9") == 1
    assert "Review Notes" in body  # append-only: later sections survive

    plan_again = planner.plan_source(source_b)
    result_again = planner.apply_safe_creates(plan_again)
    assert result_again.updated_paths == []
    _, body_again = _read_fm_body(concept_path)
    assert body_again.count(expected_line) == 1


def test_update_refreshes_updated_date(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
        updated="2020-01-01",
    )
    source_b = _new_source(
        root,
        slug="source-b",
        title="Source B",
        candidates=[_candidate("source-b:C1", "储蓄", evidence=["E5"])],
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_b)
    result = planner.apply_safe_creates(plan)
    assert len(result.updated_paths) == 1

    fm, _ = _read_fm_body(root / "wiki" / "concepts" / "chu-xu.md")
    assert fm["updated"] == datetime.now(timezone.utc).date().isoformat()
    assert fm["updated"] != "2020-01-01"


def test_personal_writing_candidate_still_skipped_when_matching_existing_page(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    source_personal = _new_source(
        root,
        slug="my-notes",
        title="My Notes",
        candidates=[_candidate("my-notes:C1", "储蓄", evidence=["E1"])],
        source_type="personal-writing",
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_personal)

    action = next(a for a in plan.actions if a.candidate_id == "my-notes:C1")
    assert action.action == "skip"
    assert "personal-writing" in action.reason

    result = planner.apply_safe_creates(plan)
    assert result.updated_paths == []
    assert result.created_paths == []
    fm, _ = _read_fm_body(root / "wiki" / "concepts" / "chu-xu.md")
    assert fm["source_count"] == 1


def test_confidence_promotion_proposed_when_two_distinct_sources(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    source_b = _new_source(
        root,
        slug="source-b",
        title="Source B",
        candidates=[_candidate("source-b:C9", "储蓄", evidence=["E5"])],
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_b)

    promotions = [a for a in plan.actions if a.action == "propose_confidence_promotion"]
    assert len(promotions) == 1
    promo = promotions[0]
    assert promo.target_slug == "chu-xu"
    assert promo.requires_confirmation is True
    assert "2" in promo.reason

    # apply_safe_creates only ever skips this action; confidence is untouched.
    result = planner.apply_safe_creates(plan)
    assert promo in result.skipped_actions
    fm, _ = _read_fm_body(root / "wiki" / "concepts" / "chu-xu.md")
    assert fm["confidence"] == "low"


def test_confidence_promotion_not_proposed_below_two_sources(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    # Re-planning the very source that already created the page must not
    # push the distinct source count to 2.
    source_a_again = _new_source(
        root,
        slug="source-a",
        title="Source A",
        candidates=[_candidate("source-a:C1", "储蓄", evidence=["E1"])],
    )
    planner = ConceptEntityPlanner(root=root)
    plan = planner.plan_source(source_a_again)

    promotions = [a for a in plan.actions if a.action == "propose_confidence_promotion"]
    assert promotions == []


def test_index_line_upsert_keeps_summary_refreshes_date_and_backfills_when_missing(tmp_path):
    root = tmp_path / "knowledge-base"
    _existing_concept_page(
        root,
        slug="chu-xu",
        title="储蓄",
        source_slug="source-a",
        candidate_id="source-a:C1",
        evidence=["E1"],
    )
    # Seed index.md with an old-format line (no summary/date suffix),
    # matching pre-P-D3.0 index output.
    index_path = root / "wiki" / "index.md"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        "---\ntype: system-index\ngraph-excluded: true\n---\n"
        "# Index\n\n## Key Concepts\n\n- [[chu-xu|储蓄]]\n",
        encoding="utf-8",
    )

    source_b = _new_source(
        root,
        slug="source-b",
        title="Source B",
        candidates=[_candidate("source-b:C9", "储蓄", evidence=["E5"], description="储蓄是资本形成的前提。")],
    )
    planner = ConceptEntityPlanner(root=root)
    result = planner.apply_safe_creates(planner.plan_source(source_b))
    assert len(result.updated_paths) == 1

    today = datetime.now(timezone.utc).date().isoformat()
    text_after_backfill = index_path.read_text(encoding="utf-8")
    lines = [line for line in text_after_backfill.splitlines() if line.startswith("- [[chu-xu|")]
    assert len(lines) == 1
    assert lines[0] == f"- [[chu-xu|储蓄]] — 储蓄是资本形成的前提。 · {today}"

    # Roll the date back to simulate a stale entry, then trigger a second
    # genuine update from yet another source with a *different* candidate
    # description: the original summary text must be kept verbatim and
    # only the date should refresh; still exactly one line for this slug.
    stale_text = text_after_backfill.replace(f"· {today}", "· 2020-01-01")
    index_path.write_text(stale_text, encoding="utf-8")

    source_c = _new_source(
        root,
        slug="source-c",
        title="Source C",
        candidates=[_candidate("source-c:C1", "储蓄", evidence=["E8"], description="完全不同的新摘要文本。")],
    )
    result_c = planner.apply_safe_creates(planner.plan_source(source_c))
    assert len(result_c.updated_paths) == 1

    final_text = index_path.read_text(encoding="utf-8")
    final_lines = [line for line in final_text.splitlines() if line.startswith("- [[chu-xu|")]
    assert len(final_lines) == 1
    assert final_lines[0] == f"- [[chu-xu|储蓄]] — 储蓄是资本形成的前提。 · {today}"
