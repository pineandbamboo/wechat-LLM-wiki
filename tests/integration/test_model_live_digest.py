import os

import pytest

from app.digest.models import DigestInput, EvidenceAnchor
from app.digest.registry import build_digest_provider


@pytest.mark.asyncio
async def test_live_model_digest_synthetic_smoke():
    if os.environ.get("RUN_MODEL_LIVE_TEST") != "1":
        pytest.skip("set RUN_MODEL_LIVE_TEST=1 to call the configured external model API")
    provider = build_digest_provider()
    if not provider.configured():
        pytest.skip("configured model provider has no API key")

    result = await provider.digest(
        DigestInput(
            title="Synthetic Model Smoke Test",
            source_path="synthetic-smoke.md",
            source_type="synthetic-test",
            frontmatter={},
            frontmatter_yaml="{}\n",
            content="Synthetic public smoke test content about evidence and review status.",
            content_sha256="synthetic",
            evidence_anchors=[
                EvidenceAnchor(
                    id="E1",
                    section="Content",
                    text="Synthetic public smoke test content about evidence and review status.",
                )
            ],
            is_personal_writing=False,
        )
    )

    assert result.status == "success"
    assert result.output is not None
    assert result.output.summary
