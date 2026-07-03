from __future__ import annotations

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
    raw.mkdir(parents=True)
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
