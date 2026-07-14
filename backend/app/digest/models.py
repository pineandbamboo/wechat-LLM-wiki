from typing import Literal

from pydantic import BaseModel, Field


class MarkdownSection(BaseModel):
    level: int
    heading: str
    content: str = ""


class MarkdownDocument(BaseModel):
    frontmatter: dict = Field(default_factory=dict)
    frontmatter_yaml: str = "{}\n"
    title: str | None = None
    body: str
    sections: list[MarkdownSection] = Field(default_factory=list)


class EvidenceAnchor(BaseModel):
    id: str
    section: str
    text: str


class DigestInput(BaseModel):
    title: str
    source_path: str
    source_type: str
    frontmatter: dict = Field(default_factory=dict)
    frontmatter_yaml: str
    content: str
    content_sha256: str
    evidence_anchors: list[EvidenceAnchor] = Field(default_factory=list)
    is_personal_writing: bool = False
    # User-maintained rule text from wiki/schema/DIGEST_SKILL.md (P-D3.2),
    # appended to the compile system prompt. None = no extra rules.
    skill_text: str | None = None


class DigestEvidencePoint(BaseModel):
    text: str
    evidence: list[str] = Field(default_factory=list)


class DigestCandidate(BaseModel):
    name: str
    description: str | None = None
    evidence: list[str] = Field(default_factory=list)
    confidence: str = "low"


class StructuredDigestCandidate(BaseModel):
    id: str
    kind: Literal["concept", "entity"]
    name: str
    description: str | None = None
    evidence: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"] = "low"
    matched_slug: str | None = None
    proposed_action: Literal[
        "create_concept",
        "update_concept",
        "create_entity",
        "update_entity",
        "skip",
        "needs_user_merge",
    ] | None = None
    review_status: Literal["candidate", "accepted", "rejected", "merged"] = "candidate"
    generated_by: str = "llm"
    model: str | None = None
    content_sha256: str
    external_fact_support: bool = True
    # Chunk index (1-based) the candidate was first extracted from, for
    # chunked long-document digests. None for single-pass digests.
    group: int | None = None


class OutlineChapter(BaseModel):
    """One chapter/section of a long-document structure outline."""

    title: str
    summary: str | None = None
    concepts: list[str] = Field(default_factory=list)


class DigestOutput(BaseModel):
    summary: str = ""
    key_points: list[DigestEvidencePoint] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    concept_candidates: list[DigestCandidate] = Field(default_factory=list)
    entity_candidates: list[DigestCandidate] = Field(default_factory=list)
    related_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    confidence_notes: list[str] = Field(default_factory=list)
    # Only meaningful for synthesis over multi-chunk inputs; chunk-level
    # digests normally return an empty list.
    outline: list[OutlineChapter] = Field(default_factory=list)


class DigestProviderResult(BaseModel):
    status: str
    output: DigestOutput | None = None
    model: str | None = None
    warnings: list[str] = Field(default_factory=list)
