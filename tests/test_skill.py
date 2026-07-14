"""P-D3.2: runtime digest skill — loading, provenance, prompt injection,
skill-owned domain vocabulary, and lint structure validation."""

from pathlib import Path

import pytest
import yaml

from app.core.config import settings
from app.digest.linker import LinkMention, NamespacePage, SemanticLinker
from app.digest.models import DigestCandidate, DigestOutput, DigestProviderResult
from app.digest.service import DigestService
from app.digest.skill import REQUIRED_SKILL_SECTIONS, load_digest_skill, missing_skill_sections
from app.wiki.domains import INBOX_DOMAIN, configured_domains
from scripts.wiki_lint import collect_issues

SKILL_TEXT = """---
type: system-skill
graph-excluded: true
---
# Digest Skill

## 页面类型与粒度门

只有词典级的名字才建页；论断一律 DISCARD。

## 命名规范

中文正名优先，命中已有页必须复用其 slug。

## 矛盾处理

矛盾如实标注，不自动裁决。

## Domains

- finance：金融投资与经济学
- cooking：下厨与营养

## 已知错误模式

1. 论断成页。
"""


def _write_skill(root: Path, text: str = SKILL_TEXT) -> Path:
    path = root / "wiki" / "schema" / "DIGEST_SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------- loading


def test_load_digest_skill_strips_frontmatter_and_hashes(tmp_path):
    _write_skill(tmp_path)
    skill = load_digest_skill(tmp_path / "wiki")
    assert skill is not None
    assert skill.text.startswith("# Digest Skill")
    assert "type: system-skill" not in skill.text
    assert len(skill.version) == 12
    # provenance: same content -> same version; edits change it
    assert load_digest_skill(tmp_path / "wiki").version == skill.version
    _write_skill(tmp_path, SKILL_TEXT + "\n补充一行。\n")
    assert load_digest_skill(tmp_path / "wiki").version != skill.version


def test_load_digest_skill_missing_or_empty_returns_none(tmp_path):
    assert load_digest_skill(tmp_path / "wiki") is None
    assert load_digest_skill(None) is None
    path = tmp_path / "wiki" / "schema" / "DIGEST_SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntype: system-skill\n---\n   \n", encoding="utf-8")
    assert load_digest_skill(tmp_path / "wiki") is None


def test_missing_skill_sections():
    assert missing_skill_sections(SKILL_TEXT) == []
    assert missing_skill_sections("# empty") == list(REQUIRED_SKILL_SECTIONS)


# ---------------------------------------------------------------- domains


def test_domains_read_from_skill_file_first(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "knowledge_base_root", tmp_path)
    monkeypatch.setattr(settings, "wiki_domains", "finance:来自settings")
    _write_skill(tmp_path)
    domains = {domain.name: domain.description for domain in configured_domains()}
    assert domains["cooking"] == "下厨与营养"
    assert domains["finance"] == "金融投资与经济学"  # skill wins over settings
    assert INBOX_DOMAIN in domains


def test_domains_fall_back_to_settings_without_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "knowledge_base_root", tmp_path)
    monkeypatch.setattr(settings, "wiki_domains", "finance:来自settings")
    assert [d.name for d in configured_domains()] == ["finance", INBOX_DOMAIN]


def test_skill_domains_ignore_malformed_and_inbox_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "knowledge_base_root", tmp_path)
    monkeypatch.setattr(settings, "wiki_domains", "")
    _write_skill(
        tmp_path,
        SKILL_TEXT.replace(
            "- finance：金融投资与经济学\n- cooking：下厨与营养",
            "- finance：金融\n- inbox：不许覆盖\n- Bad Name：非法\n没有破折号的行",
        ),
    )
    names = [d.name for d in configured_domains()]
    assert names == ["finance", INBOX_DOMAIN]


# ---------------------------------------------------------------- injection


class _CapturingProvider:
    name = "deepseek"
    model = "deepseek-v4-pro"

    def __init__(self) -> None:
        self.inputs = []

    def configured(self) -> bool:
        return True

    async def digest(self, digest_input):
        self.inputs.append(digest_input)
        return DigestProviderResult(
            status="success",
            output=DigestOutput(
                summary="s",
                concept_candidates=[DigestCandidate(name="储蓄", evidence=["E1"])],
            ),
            model=self.model,
        )


def _wiki_source(tmp_path: Path) -> Path:
    source = tmp_path / "wiki" / "sources" / "digest-target.md"
    source.parent.mkdir(parents=True)
    source.write_text(
        "---\ntype: source\ntitle: T\nslug: digest-target\nplatform: web\n"
        "content_sha256: h\n---\n# T\n\n## Extracted Content\n\nEvidence paragraph.\n",
        encoding="utf-8",
    )
    return source


@pytest.mark.asyncio
async def test_digest_service_injects_skill_and_records_version(tmp_path):
    _write_skill(tmp_path)
    source = _wiki_source(tmp_path)
    provider = _CapturingProvider()

    await DigestService(provider=provider).digest_source_page(source)

    assert provider.inputs[0].skill_text is not None
    assert "粒度门" in provider.inputs[0].skill_text
    _, fm_text, _ = source.read_text(encoding="utf-8").split("---", 2)
    fm = yaml.safe_load(fm_text)
    assert len(fm["digest_skill_version"]) == 12


@pytest.mark.asyncio
async def test_digest_service_without_skill_sets_no_version(tmp_path):
    source = _wiki_source(tmp_path)
    await DigestService(provider=_CapturingProvider()).digest_source_page(source)
    _, fm_text, _ = source.read_text(encoding="utf-8").split("---", 2)
    assert "digest_skill_version" not in yaml.safe_load(fm_text)


@pytest.mark.asyncio
async def test_provider_appends_skill_to_system_prompt():
    captured = {}

    class _Factory:
        def __call__(self, **kwargs):
            class _Client:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *exc):
                    return False

                async def post(self, url, headers=None, json=None):
                    captured["system"] = json["messages"][0]["content"]

                    class _Resp:
                        def raise_for_status(self):
                            pass

                        def json(self):
                            return {"choices": [{"message": {"content": "{\"summary\": \"s\"}"}}]}

                    return _Resp()

            return _Client()

    from app.digest.models import DigestInput
    from app.digest.providers import OpenAICompatibleDigestProvider

    provider = OpenAICompatibleDigestProvider(
        name="deepseek", api_key="k", base_url="https://x", model="m", client_factory=_Factory()
    )
    digest_input = DigestInput(
        title="T", source_path="s.md", source_type="web", frontmatter_yaml="{}\n",
        content="c", content_sha256="h", skill_text="## 粒度门\n只建词典级页面。",
    )
    await provider.digest(digest_input)
    assert "Wiki skill rules" in captured["system"]
    assert "只建词典级页面" in captured["system"]


@pytest.mark.asyncio
async def test_linker_appends_skill_to_system_prompt():
    captured = {}

    class _Factory:
        def __call__(self, **kwargs):
            class _Client:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *exc):
                    return False

                async def post(self, url, headers=None, json=None):
                    captured["system"] = json["messages"][0]["content"]

                    class _Resp:
                        def raise_for_status(self):
                            pass

                        def json(self):
                            return {
                                "choices": [
                                    {"message": {"content": '{"alignments": []}'}}
                                ]
                            }

                    return _Resp()

            return _Client()

    linker = SemanticLinker(
        api_key="k", base_url="https://x", model="m", attempts=1, client_factory=_Factory()
    )
    await linker.link(
        [LinkMention(name="储蓄", kind="concept")],
        [NamespacePage(slug="chu-xu", title="储蓄", aliases=[], kind="concept")],
        skill_text="## 粒度门\n论断一律 DISCARD。",
    )
    assert "论断一律 DISCARD" in captured["system"]


# ---------------------------------------------------------------- lint


def test_lint_flags_skill_missing_sections(tmp_path):
    broken = SKILL_TEXT.replace("## 命名规范", "## 改坏的标题")
    _write_skill(tmp_path, broken)
    _, issues = collect_issues(tmp_path)
    skill_issues = [issue for issue in issues if issue[0] == "skill-schema"]
    assert len(skill_issues) == 1
    assert "命名规范" in skill_issues[0][2]


def test_lint_accepts_wellformed_skill(tmp_path):
    _write_skill(tmp_path)
    _, issues = collect_issues(tmp_path)
    assert [issue for issue in issues if issue[0] == "skill-schema"] == []
