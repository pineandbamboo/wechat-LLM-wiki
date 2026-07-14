---
type: adversarial-review
graph-excluded: true
---
# P2.1b-e Adversarial Review

Date: 2026-07-03

## Scope

Reviewed P2.1b-e implementation:

- `ConceptEntityPlanner` dry-run planning.
- Opt-in safe low-confidence creates.
- Merge / rename / dedup plan-only boundary.
- Wiki-first query helper with persisted source-grounded outputs.

## Attack Checks

| Check | Result | Evidence |
|---|---:|---|
| Raw layer remains immutable during plan/apply/query | Pass | Temporary RawPackage directory hash was identical before and after CLI plan, safe-create, and query runs. |
| Safe-create applies only new create actions | Pass | `safe-concept.md` was created; update, merge, and generic skip actions did not create pages. |
| Near duplicate merge stays plan-only | Pass | Candidate `Durable Wiki Compilation` produced `needs_user_merge` with `requires_confirmation: true`; existing `durable-wiki.md` stayed byte-identical. |
| Alias update is not treated as safe create | Pass | Candidate `Known Alias` produced `update_concept`; no `known-alias.md` page was created and existing page stayed byte-identical. |
| Generic/low-value candidate is skipped | Pass | Candidate `Data` produced `skip`. |
| Query helper grounds answer in source page evidence | Pass | Output contained `[[source-one|Source One]]`, `## Source Evidence`, and source confidence notes. |
| Command lint gate is active for safe-create | Pass | `scripts/wiki_candidates.py apply-safe-creates` completed through pre/post lint checks on the temporary KB. |

## Verification Commands

```bash
backend/.venv/bin/python -m pytest
backend/.venv/bin/python scripts/wiki_candidates.py --help
backend/.venv/bin/python scripts/wiki_query.py --help
```

Full pytest result:

```text
106 passed, 1 skipped
```

Temporary adversarial smoke result:

```json
{
  "raw_unchanged": true,
  "safe_concept_created": true,
  "merge_not_applied": true,
  "update_not_applied": true,
  "near_duplicate_plan_only": true,
  "alias_update_not_safe_created": true,
  "generic_skipped": true,
  "query_source_grounded": true,
  "query_has_confidence_notes": true
}
```

## Residual Risks

- Near-duplicate detection is deterministic and conservative; it catches clear token-subset duplicates, but semantic duplicates still need later LLM-assisted review or manual confirmation.
- Safe-create does not apply update actions. That is intentional for this phase, but P2.1c follow-up may need an explicit review/apply workflow for low-risk updates.
- Query helper is source-grounded but extractive and lightweight. It should not be treated as deep synthesis; high-value synthesis still belongs in Reflect.
