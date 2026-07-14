"""P-D3.1: domain-aware planner behavior (§4.7) and semantic-link honoring.

The planner stays deterministic: Stage B alignments recorded in the source
frontmatter (`digest_link`) are revalidated against live wiki state before
being trusted, and evidence never merges across domains.
"""

from pathlib import Path

import yaml

from app.wiki.candidates import ConceptEntityPlanner


def _write_markdown(path: Path, frontmatter: dict, body: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n" + yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip() + "\n---\n" + body,
        encoding="utf-8",
    )


def _read_fm(path: Path) -> dict:
    _, fm_text, _ = path.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(fm_text) or {}


def _concept_page(root: Path, slug: str, title: str, *, domain: str | None = None) -> Path:
    directory = root / "wiki" / "concepts"
    if domain:
        directory = directory / domain
    path = directory / f"{slug}.md"
    frontmatter = {
        "type": "concept",
        "title": title,
        "slug": slug,
        "aliases": [],
        **({"domain": domain} if domain else {}),
        "source_count": 1,
        "confidence": "low",
        "supporting_sources": [],
    }
    _write_markdown(path, frontmatter, f"# {title}\n\n## Definition\n\n{title}。\n\n## Source Evidence\n\n")
    return path


def _candidate(candidate_id: str, name: str, **overrides) -> dict:
    candidate = {
        "id": candidate_id,
        "kind": "concept",
        "name": name,
        "description": f"{name}的说明。",
        "evidence": ["E1"],
        "confidence": "low",
        "matched_slug": None,
        "proposed_action": "create_concept",
        "review_status": "candidate",
        "generated_by": "llm",
        "model": "test",
        "content_sha256": "sha",
        "external_fact_support": True,
    }
    candidate.update(overrides)
    return candidate


def _source(root: Path, slug: str, candidates: list[dict], *, domain: str | None = None, digest_link: dict | None = None) -> Path:
    frontmatter = {
        "type": "source",
        "title": f"Source {slug}",
        "slug": slug,
        "platform": "web",
        "content_sha256": f"{slug}-sha",
        **({"domain": domain} if domain else {}),
        "digest_candidates": candidates,
        **({"digest_link": digest_link} if digest_link else {}),
    }
    path = root / "wiki" / "sources" / f"{slug}.md"
    _write_markdown(path, frontmatter, f"# Source {slug}\n")
    return path


def _seed_index(root: Path) -> Path:
    index = root / "wiki" / "index.md"
    _write_markdown = index.parent.mkdir(parents=True, exist_ok=True)  # noqa: F841
    index.write_text(
        "---\ntype: system-index\n---\n# Index\n\n## Recent Sources\n\n## Key Concepts\n\n## Key Entities\n",
        encoding="utf-8",
    )
    return index


# --------------------------------------------------------- domain-aware glob


def test_planner_updates_page_nested_in_domain_directory(tmp_path):
    _concept_page(tmp_path, "chu-xu", "储蓄", domain="finance")
    _seed_index(tmp_path)
    source = _source(tmp_path, "source-a", [_candidate("source-a:C1", "储蓄")])
    planner = ConceptEntityPlanner(root=tmp_path)

    plan = planner.plan_source(source)
    updates = [a for a in plan.actions if a.action == "update_concept"]
    assert [a.target_slug for a in updates] == ["chu-xu"]

    result = planner.apply_safe_creates(plan)
    nested = tmp_path / "wiki" / "concepts" / "finance" / "chu-xu.md"
    assert result.updated_paths == [nested]
    frontmatter = _read_fm(nested)
    assert frontmatter["supporting_sources"][-1]["source_slug"] == "source-a"
    index_text = (tmp_path / "wiki" / "index.md").read_text(encoding="utf-8")
    assert "## Key Concepts · finance" in index_text
    assert "[[chu-xu|储蓄]]" in index_text


def test_create_lands_in_source_domain_directory(tmp_path):
    _seed_index(tmp_path)
    source = _source(tmp_path, "source-a", [_candidate("source-a:C1", "复利")], domain="finance")
    planner = ConceptEntityPlanner(root=tmp_path)

    plan = planner.plan_source(source)
    creates = [a for a in plan.actions if a.action == "create_concept"]
    assert len(creates) == 1
    assert creates[0].domain == "finance"

    result = planner.apply_safe_creates(plan)
    created = tmp_path / "wiki" / "concepts" / "finance" / "fu-li.md"
    assert result.created_paths == [created]
    assert _read_fm(created)["domain"] == "finance"
    index_text = (tmp_path / "wiki" / "index.md").read_text(encoding="utf-8")
    assert "## Key Concepts · finance" in index_text


def test_undomained_source_keeps_legacy_flat_layout(tmp_path):
    _seed_index(tmp_path)
    source = _source(tmp_path, "source-a", [_candidate("source-a:C1", "复利")])
    planner = ConceptEntityPlanner(root=tmp_path)

    result = planner.apply_safe_creates(planner.plan_source(source))
    assert result.created_paths == [tmp_path / "wiki" / "concepts" / "fu-li.md"]
    assert "domain" not in _read_fm(result.created_paths[0])


def test_slug_collision_across_domains_is_caught_as_cross_domain_proposal(tmp_path):
    """Slugs are unique across the whole library: a candidate whose slug
    collides with a page in another domain is intercepted by exact matching
    (slug equality) and surfaces as a plan-only cross-domain proposal, never
    a duplicate create."""
    _concept_page(tmp_path, "fu-li", "复利", domain="finance")
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "Fu Li")],
        domain="tech",
        digest_link={"alignments": {"source-a:C1": {"decision": "new", "slug": None}}},
    )
    planner = ConceptEntityPlanner(root=tmp_path)
    plan = planner.plan_source(source)
    assert [a.action for a in plan.actions][0] == "propose_cross_domain_link"
    result = planner.apply_safe_creates(plan)
    assert result.created_paths == []
    assert not (tmp_path / "wiki" / "concepts" / "tech" / "fu-li.md").exists()


def test_apply_refuses_stale_create_colliding_with_nested_slug(tmp_path):
    """Replaying a stale plan must not shadow an existing nested page: the
    create-time existence check searches domain subdirectories too."""
    from dataclasses import replace

    _concept_page(tmp_path, "fu-li", "复利", domain="finance")
    _seed_index(tmp_path)
    source = _source(tmp_path, "source-a", [_candidate("source-a:C1", "新概念")], domain="tech")
    planner = ConceptEntityPlanner(root=tmp_path)
    plan = planner.plan_source(source)
    stale = replace(plan, actions=[replace(plan.actions[0], target_slug="fu-li")])
    result = planner.apply_safe_creates(stale)
    assert result.created_paths == []
    assert len(result.skipped_actions) == 1
    assert not (tmp_path / "wiki" / "concepts" / "tech" / "fu-li.md").exists()


# --------------------------------------------------------- domain isolation


def test_cross_domain_same_name_yields_plan_only_proposal(tmp_path):
    _concept_page(tmp_path, "chen-mo-cheng-ben", "沉没成本", domain="finance")
    _seed_index(tmp_path)
    source = _source(tmp_path, "source-a", [_candidate("source-a:C1", "沉没成本")], domain="relationship")
    planner = ConceptEntityPlanner(root=tmp_path)

    plan = planner.plan_source(source)
    proposals = [a for a in plan.actions if a.action == "propose_cross_domain_link"]
    assert len(proposals) == 1
    assert proposals[0].target_slug == "chen-mo-cheng-ben"
    assert proposals[0].requires_confirmation is True

    result = planner.apply_safe_creates(plan)
    assert result.created_paths == [] and result.updated_paths == []
    assert proposals[0] in result.skipped_actions
    # the finance page's evidence was not touched
    assert _read_fm(tmp_path / "wiki" / "concepts" / "finance" / "chen-mo-cheng-ben.md")["supporting_sources"] == []


def test_inbox_source_matches_whole_library_but_creates_quarantined(tmp_path):
    """inbox is 'not yet routed', not a real domain: an inbox source must
    still see finance pages (update, no duplicate create), while its truly
    new candidates land quarantined under inbox/."""
    _concept_page(tmp_path, "chu-xu", "储蓄", domain="finance")
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "储蓄"), _candidate("source-a:C2", "全新概念")],
        domain="inbox",
    )
    planner = ConceptEntityPlanner(root=tmp_path)
    plan = planner.plan_source(source)
    actions = {a.candidate_id: a for a in plan.actions}
    assert actions["source-a:C1"].action == "update_concept"
    assert actions["source-a:C1"].target_slug == "chu-xu"
    assert actions["source-a:C2"].action == "create_concept"
    result = planner.apply_safe_creates(plan)
    assert result.created_paths == [tmp_path / "wiki" / "concepts" / "inbox" / "quan-xin-gai-nian.md"]


def test_same_domain_exact_match_still_updates(tmp_path):
    _concept_page(tmp_path, "chen-mo-cheng-ben", "沉没成本", domain="finance")
    _seed_index(tmp_path)
    source = _source(tmp_path, "source-a", [_candidate("source-a:C1", "沉没成本")], domain="finance")
    plan = ConceptEntityPlanner(root=tmp_path).plan_source(source)
    assert [a.action for a in plan.actions][0] == "update_concept"


# ----------------------------------------------------- link decision honoring


def test_alignment_existing_bridges_cross_language_names(tmp_path):
    """The string matcher cannot match 奥地利经济学派 to austrian-economics;
    a validated linker alignment can."""
    _concept_page(tmp_path, "austrian-economics", "Austrian economics")
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "奥地利经济学派")],
        digest_link={"alignments": {"source-a:C1": {"decision": "existing", "slug": "austrian-economics"}}},
    )
    plan = ConceptEntityPlanner(root=tmp_path).plan_source(source)
    action = plan.actions[0]
    assert action.action == "update_concept"
    assert action.target_slug == "austrian-economics"
    assert "semantic linker" in action.reason


def test_alignment_discard_skips_without_confirmation(tmp_path):
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "美元霸权终将崩溃")],
        digest_link={"alignments": {"source-a:C1": {"decision": "discard", "slug": None}}},
    )
    plan = ConceptEntityPlanner(root=tmp_path).plan_source(source)
    action = plan.actions[0]
    assert action.action == "skip"
    assert action.requires_confirmation is False
    assert "discarded" in action.reason


def test_alignment_with_stale_target_falls_back_to_string_matching(tmp_path):
    _concept_page(tmp_path, "chu-xu", "储蓄")
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "储蓄")],
        digest_link={"alignments": {"source-a:C1": {"decision": "existing", "slug": "deleted-page"}}},
    )
    plan = ConceptEntityPlanner(root=tmp_path).plan_source(source)
    action = plan.actions[0]
    assert action.action == "update_concept"
    assert action.target_slug == "chu-xu"
    assert "semantic linker" not in action.reason


def test_alignment_new_with_near_duplicate_needs_review(tmp_path):
    _concept_page(tmp_path, "chu-xu", "储蓄")
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "储蓄的作用")],
        digest_link={"alignments": {"source-a:C1": {"decision": "new", "slug": None}}},
    )
    plan = ConceptEntityPlanner(root=tmp_path).plan_source(source)
    action = plan.actions[0]
    assert action.action == "needs_user_merge"
    assert action.target_slug == "chu-xu"


def test_alignment_to_cross_domain_page_stays_plan_only(tmp_path):
    _concept_page(tmp_path, "chen-mo-cheng-ben", "沉没成本", domain="finance")
    _seed_index(tmp_path)
    source = _source(
        tmp_path,
        "source-a",
        [_candidate("source-a:C1", "沉没成本谬误")],
        domain="relationship",
        digest_link={"alignments": {"source-a:C1": {"decision": "cross_domain", "slug": "chen-mo-cheng-ben"}}},
    )
    plan = ConceptEntityPlanner(root=tmp_path).plan_source(source)
    action = plan.actions[0]
    assert action.action == "propose_cross_domain_link"
    assert action.requires_confirmation is True
