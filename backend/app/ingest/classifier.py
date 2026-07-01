from pathlib import Path
from urllib.parse import urlparse
from app.models.item import Platform

class PlatformClassifier:
    def classify(self, url: str | None, source_hint: str | None = None) -> Platform:
        if source_hint:
            try:
                return Platform(source_hint)
            except ValueError:
                pass
        if not url:
            return Platform.note
        host = urlparse(url).netloc.lower()
        if "mp.weixin.qq.com" in host:
            return Platform.wechat_article
        if "bilibili.com" in host or host == "b23.tv" or host.endswith(".b23.tv"):
            return Platform.bilibili
        if "xiaohongshu.com" in host or "xhslink.com" in host:
            return Platform.xiaohongshu
        if "douyin.com" in host or "iesdouyin.com" in host:
            return Platform.douyin
        suffix = Path(urlparse(url).path).suffix.lower()
        if suffix == ".pdf":
            return Platform.pdf
        if suffix in {".docx", ".pptx", ".xlsx", ".epub", ".csv", ".json", ".xml", ".zip"}:
            return Platform.document
        return Platform.web
