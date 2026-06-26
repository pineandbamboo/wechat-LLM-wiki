from dataclasses import dataclass
import httpx
from app.core.config import settings

@dataclass
class WeKnoraSyncResult:
    status: str
    knowledge_id: str | None = None
    error: str | None = None

class WeKnoraClient:
    def configured(self) -> bool:
        return bool(settings.weknora_base_url and settings.weknora_api_key and settings.weknora_knowledge_base_id)

    async def create_manual_knowledge(self, title: str, markdown: str) -> WeKnoraSyncResult:
        if not self.configured():
            return WeKnoraSyncResult(status="skipped")
        base = settings.weknora_base_url.rstrip("/")
        kb_id = settings.weknora_knowledge_base_id
        url = f"{base}/api/v1/knowledge-bases/{kb_id}/knowledge/manual"
        headers = {"Authorization": f"Bearer {settings.weknora_api_key}", "Content-Type": "application/json"}
        payload = {"title": title, "content": markdown}
        try:
            async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return WeKnoraSyncResult(status="failed", error=str(exc))
        return WeKnoraSyncResult(status="success", knowledge_id=str(data.get("id") or data.get("knowledge_id") or ""))
