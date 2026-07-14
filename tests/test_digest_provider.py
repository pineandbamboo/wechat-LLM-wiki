import pytest

from app.digest.input import build_digest_input_from_markdown
from app.digest.providers import DeepSeekDigestProvider, NullDigestProvider, OpenAICompatibleDigestProvider


class FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self.payload


class FakeAsyncClient:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.requests: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, *, headers, json):
        self.requests.append({"url": url, "headers": headers, "json": json})
        return self.response


def _digest_input():
    return build_digest_input_from_markdown(
        """# Source

## Extracted Content

Evidence paragraph.
""",
        source_path="source.md",
    )


def _digest_input_with_absolute_path():
    return build_digest_input_from_markdown(
        """# Source

## Extracted Content

Evidence paragraph.
""",
        source_path="/Users/secret/project/knowledge-base/wiki/sources/secret-source.md",
    )


@pytest.mark.asyncio
async def test_null_digest_provider_reports_skipped():
    result = await NullDigestProvider(reason="missing key").digest(_digest_input())

    assert result.status == "skipped"
    assert result.output is None
    assert result.warnings == ["missing key"]


@pytest.mark.asyncio
async def test_openai_compatible_provider_posts_json_mode_request():
    content = """{
      "summary": "Summary.",
      "key_points": [{"text": "Point.", "evidence": ["E1"]}],
      "tags": ["source"],
      "concept_candidates": [],
      "entity_candidates": [],
      "related_questions": [],
      "limitations": [],
      "confidence_notes": ["One source."]
    }"""
    fake_client = FakeAsyncClient(
        FakeResponse({"choices": [{"message": {"content": content}}]})
    )

    provider = OpenAICompatibleDigestProvider(
        name="openrouter",
        api_key="secret",
        base_url="https://openrouter.ai/api/v1",
        model="openrouter/free-model",
        client_factory=lambda **kwargs: fake_client,
    )
    result = await provider.digest(_digest_input())

    assert result.status == "success"
    assert result.output is not None
    assert result.output.summary == "Summary."
    request = fake_client.requests[0]
    assert request["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert request["headers"]["Authorization"] == "Bearer secret"
    assert request["json"]["model"] == "openrouter/free-model"
    assert request["json"]["response_format"] == {"type": "json_object"}
    assert "json" in request["json"]["messages"][0]["content"].lower()


@pytest.mark.asyncio
async def test_openai_compatible_provider_does_not_send_absolute_local_path():
    content = """{
      "summary": "Summary.",
      "key_points": [{"text": "Point.", "evidence": ["E1"]}],
      "tags": ["source"],
      "concept_candidates": [],
      "entity_candidates": [],
      "related_questions": [],
      "limitations": [],
      "confidence_notes": ["One source."]
    }"""
    fake_client = FakeAsyncClient(
        FakeResponse({"choices": [{"message": {"content": content}}]})
    )
    provider = OpenAICompatibleDigestProvider(
        name="openrouter",
        api_key="secret",
        base_url="https://openrouter.ai/api/v1",
        model="openrouter/free-model",
        client_factory=lambda **kwargs: fake_client,
    )

    result = await provider.digest(_digest_input_with_absolute_path())

    assert result.status == "success"
    user_prompt = fake_client.requests[0]["json"]["messages"][1]["content"]
    assert "/Users/secret/project" not in user_prompt
    assert "secret-source.md" in user_prompt


@pytest.mark.asyncio
async def test_openai_compatible_provider_invalid_json_returns_warning():
    fake_client = FakeAsyncClient(
        FakeResponse({"choices": [{"message": {"content": "not json"}}]})
    )
    provider = OpenAICompatibleDigestProvider(
        name="openrouter",
        api_key="secret",
        base_url="https://openrouter.ai/api/v1",
        model="openrouter/free-model",
        client_factory=lambda **kwargs: fake_client,
    )

    result = await provider.digest(_digest_input())

    assert result.status == "warning"
    assert result.output is None
    assert any("invalid JSON" in warning for warning in result.warnings)


@pytest.mark.asyncio
async def test_openai_compatible_provider_redacts_api_key_from_request_errors():
    class LeakyClient(FakeAsyncClient):
        async def post(self, url, *, headers, json):
            raise RuntimeError("boom Authorization: Bearer sk-secret")

    provider = OpenAICompatibleDigestProvider(
        name="openrouter",
        api_key="sk-secret",
        base_url="https://openrouter.ai/api/v1",
        model="openrouter/free-model",
        client_factory=lambda **kwargs: LeakyClient(FakeResponse({})),
    )

    result = await provider.digest(_digest_input())

    assert result.status == "warning"
    joined = "\n".join(result.warnings)
    assert "sk-secret" not in joined
    assert "Bearer [REDACTED]" in joined


def test_deepseek_provider_alias_keeps_legacy_name():
    provider = DeepSeekDigestProvider(
        api_key="secret",
        base_url="https://api.deepseek.com",
        model="deepseek-v4-pro",
    )

    assert isinstance(provider, OpenAICompatibleDigestProvider)
    assert provider.name == "deepseek"


class SequencedClientFactory:
    """client_factory whose successive clients pop queued responses."""

    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = list(responses)
        self.calls = 0

    def __call__(self, **kwargs):
        self.calls += 1
        return FakeAsyncClient(self.responses.pop(0))


@pytest.mark.asyncio
async def test_provider_retries_once_on_invalid_json(monkeypatch):
    import asyncio as _asyncio

    async def _no_sleep(_):
        return None

    monkeypatch.setattr(_asyncio, "sleep", _no_sleep)
    bad = FakeResponse({"choices": [{"message": {"content": '{"summary": "trunc'}}]})
    good = FakeResponse({"choices": [{"message": {"content": '{"summary": "ok"}'}}]})
    factory = SequencedClientFactory([bad, good])
    provider = OpenAICompatibleDigestProvider(
        name="test", api_key="k", base_url="https://api.test", model="m", client_factory=factory
    )

    result = await provider.digest(_digest_input())

    assert factory.calls == 2
    assert result.status == "success"
    assert result.output is not None and result.output.summary == "ok"


@pytest.mark.asyncio
async def test_provider_failure_warning_includes_exception_type(monkeypatch):
    import asyncio as _asyncio

    async def _no_sleep(_):
        return None

    monkeypatch.setattr(_asyncio, "sleep", _no_sleep)

    class BoomClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url, *, headers, json):
            raise TimeoutError("")  # 空 message：此前产生 "request failed: " 这类无信息告警

    provider = OpenAICompatibleDigestProvider(
        name="test", api_key="k", base_url="https://api.test", model="m",
        client_factory=lambda **kw: BoomClient(),
    )

    result = await provider.digest(_digest_input())

    assert result.status == "warning"
    assert any("TimeoutError" in w and "after 2 attempts" in w for w in result.warnings)
