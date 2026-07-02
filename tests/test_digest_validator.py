from app.digest.models import (
    DigestCandidate,
    DigestEvidencePoint,
    DigestOutput,
)
from app.digest.validator import DigestValidator


def _output(**overrides) -> DigestOutput:
    data = {
        "summary": "A concise summary.",
        "key_points": [DigestEvidencePoint(text="A sourced point.", evidence=["E1"])],
        "tags": ["llm-wiki", "llm-wiki", "Bad Tag"],
        "concept_candidates": [
            DigestCandidate(name="Knowledge Unit", description="A unit.", evidence=["E1"]),
            DigestCandidate(name="Missing Evidence", description="Bad.", evidence=["E99"]),
        ],
        "entity_candidates": [],
        "related_questions": ["What should be reviewed next?"],
        "limitations": ["One source only."],
        "confidence_notes": ["Low confidence until reviewed."],
    }
    data.update(overrides)
    return DigestOutput(**data)


def test_validator_filters_missing_evidence_and_normalizes_tags():
    result = DigestValidator().validate(_output(), valid_anchor_ids={"E1"}, is_personal_writing=False)

    assert result.output is not None
    assert result.output.tags == ["llm-wiki"]
    assert [candidate.name for candidate in result.output.concept_candidates] == ["Knowledge Unit"]
    assert any("duplicate tag" in warning for warning in result.warnings)
    assert any("invalid tag" in warning for warning in result.warnings)
    assert any("missing evidence" in warning for warning in result.warnings)


def test_validator_warns_for_personal_writing_candidates():
    result = DigestValidator().validate(_output(tags=["personal-writing"]), valid_anchor_ids={"E1"}, is_personal_writing=True)

    assert result.output is not None
    assert result.output.tags == ["personal-writing"]
    assert any("personal-writing" in warning for warning in result.warnings)
