from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.core.config import settings
from app.utils.slug import make_slug


QUESTION_LINE_RE = re.compile(r"^\s*(?:[-*]\s+(?:\[[ xX]\]\s*)?|\d+[.)]\s+)(.+?)\s*$")
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$", flags=re.MULTILINE)
TERM_RE = re.compile(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]{2,}")
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "can",
    "do",
    "does",
    "for",
    "how",
    "in",
    "is",
    "of",
    "or",
    "should",
    "the",
    "this",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
}


@dataclass(frozen=True)
class OpenQuestion:
    id: str
    question: str
    terms: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "question": self.question,
            "terms": self.terms,
        }


@dataclass(frozen=True)
class QuestionMatch:
    id: str
    question: str
    matched_terms: list[str]
    score: int
    status: str = "candidate"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "question": self.question,
            "matched_terms": self.matched_terms,
            "score": self.score,
            "status": self.status,
        }


@dataclass(frozen=True)
class QuestionCheckResult:
    source_slug: str
    source_path: Path
    checked_at: str
    open_questions: list[OpenQuestion] = field(default_factory=list)
    matches: list[QuestionMatch] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source_slug": self.source_slug,
            "source_path": self.source_path.as_posix(),
            "checked_at": self.checked_at,
            "open_questions": [question.to_dict() for question in self.open_questions],
            "matches": [match.to_dict() for match in self.matches],
        }


class QuestionMatcher:
    def __init__(self, root: Path | None = None, *, min_score: int = 2) -> None:
        self.root = root or settings.knowledge_base_root
        self.wiki = self.root / "wiki"
        self.min_score = min_score

    def load_open_questions(self) -> list[OpenQuestion]:
        questions_path = self.wiki / "QUESTIONS.md"
        if not questions_path.exists():
            return []
        _, body = _read_markdown(questions_path)
        section = _section(body, "Open Questions")
        questions: list[OpenQuestion] = []
        for line in section.splitlines():
            match = QUESTION_LINE_RE.match(line)
            if match is None:
                continue
            question = match.group(1).strip()
            if not question:
                continue
            terms = _terms(question)
            questions.append(OpenQuestion(id=make_slug(question), question=question, terms=terms))
        return questions

    def check_source(self, source_path: Path | str, *, write: bool = False) -> QuestionCheckResult:
        source = self._resolve_source(source_path)
        frontmatter, body = _read_markdown(source)
        source_slug = str(frontmatter.get("slug") or source.stem)
        open_questions = self.load_open_questions()
        haystack = _source_haystack(frontmatter, body)
        matches = [
            match
            for question in open_questions
            if (match := _match_question(question, haystack, min_score=self.min_score)) is not None
        ]
        result = QuestionCheckResult(
            source_slug=source_slug,
            source_path=source,
            checked_at=datetime.now(timezone.utc).isoformat(),
            open_questions=open_questions,
            matches=matches,
        )
        if write:
            _write_source_question_matches(source, frontmatter, body, result)
        return result

    def append_log(self, status: str, message: str) -> None:
        log = self.wiki / "log.md"
        log.parent.mkdir(parents=True, exist_ok=True)
        if not log.exists():
            log.write_text("---\ntype: system-log\ngraph-excluded: true\n---\n# Log\n", encoding="utf-8")
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"\n{now} | questions | system | {status} | {message}\n")

    def _resolve_source(self, source_path: Path | str) -> Path:
        source = Path(source_path)
        if not source.is_absolute():
            source = self.wiki / "sources" / source
        if source.suffix != ".md":
            source = source.with_suffix(".md")
        if not source.exists():
            raise FileNotFoundError(f"source page not found: {source}")
        return source


def _match_question(question: OpenQuestion, haystack: str, *, min_score: int) -> QuestionMatch | None:
    matched_terms = sorted(term for term in question.terms if term in haystack)
    if len(matched_terms) < min_score:
        return None
    return QuestionMatch(
        id=question.id,
        question=question.question,
        matched_terms=matched_terms,
        score=len(matched_terms),
    )


def _write_source_question_matches(
    source: Path,
    frontmatter: dict,
    body: str,
    result: QuestionCheckResult,
) -> None:
    data = dict(frontmatter)
    data["questions_checked_at"] = result.checked_at
    data["question_matches"] = [match.to_dict() for match in result.matches]
    body = _replace_related_questions_section(body, result.matches)
    source.write_text(
        "---\n"
        + yaml.safe_dump(data, allow_unicode=True, sort_keys=False).strip()
        + "\n---\n"
        + body.lstrip("\n"),
        encoding="utf-8",
    )


def _replace_related_questions_section(body: str, matches: list[QuestionMatch]) -> str:
    marker = "## Related Open Questions"
    content = _format_matches(matches)
    start = body.find(marker)
    if start == -1:
        if not matches:
            return body
        return body.rstrip() + f"\n\n{marker}\n\n{content}\n"
    content_start = start + len(marker)
    next_start = body.find("\n## ", content_start)
    if not matches:
        end = next_start if next_start != -1 else len(body)
        return (body[:start].rstrip() + "\n\n" + body[end:].lstrip("\n")).rstrip() + "\n"
    if next_start == -1:
        return body[:content_start].rstrip() + "\n\n" + content + "\n"
    return body[:content_start].rstrip() + "\n\n" + content + "\n" + body[next_start:]


def _format_matches(matches: list[QuestionMatch]) -> str:
    if not matches:
        return ""
    lines = []
    for match in matches:
        terms = ", ".join(match.matched_terms)
        lines.append(f"- `{match.id}` {match.question} (score: {match.score}; terms: {terms})")
    return "\n".join(lines)


def _source_haystack(frontmatter: dict, body: str) -> str:
    values = [
        str(frontmatter.get("title") or ""),
        str(frontmatter.get("slug") or ""),
        " ".join(str(tag) for tag in frontmatter.get("tags") or []),
        body,
    ]
    return " ".join(values).lower()


def _terms(text: str) -> list[str]:
    terms: list[str] = []
    for raw in TERM_RE.findall(text.lower()):
        if raw in STOPWORDS or len(raw) < 2:
            continue
        if raw not in terms:
            terms.append(raw)
    return terms


def _section(body: str, heading: str) -> str:
    matches = list(HEADING_RE.finditer(body))
    for index, match in enumerate(matches):
        if match.group(1).strip() != heading:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        return body[start:end].strip()
    return ""


def _read_markdown(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) != 3:
        return {}, text
    return yaml.safe_load(parts[1]) or {}, parts[2].lstrip("\n")
