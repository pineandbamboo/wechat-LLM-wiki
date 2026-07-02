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


class DigestEvidencePoint(BaseModel):
    text: str
    evidence: list[str] = Field(default_factory=list)


class DigestCandidate(BaseModel):
    name: str
    description: str | None = None
    evidence: list[str] = Field(default_factory=list)
    confidence: str = "low"


class DigestOutput(BaseModel):
    summary: str = ""
    key_points: list[DigestEvidencePoint] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    concept_candidates: list[DigestCandidate] = Field(default_factory=list)
    entity_candidates: list[DigestCandidate] = Field(default_factory=list)
    related_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    confidence_notes: list[str] = Field(default_factory=list)


class DigestProviderResult(BaseModel):
    status: str
    output: DigestOutput | None = None
    model: str | None = None
    warnings: list[str] = Field(default_factory=list)
