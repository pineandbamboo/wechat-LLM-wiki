from app.ingest.classifier import PlatformClassifier
from app.models.item import Platform

def test_platform_classifier():
    c = PlatformClassifier()
    assert c.classify("https://mp.weixin.qq.com/s/abc") == Platform.wechat_article
    assert c.classify("https://www.bilibili.com/video/BV123") == Platform.bilibili
    assert c.classify("https://b23.tv/abc") == Platform.bilibili
    assert c.classify("https://www.xiaohongshu.com/explore/abc") == Platform.xiaohongshu
    assert c.classify("https://xhslink.com/a/abc") == Platform.xiaohongshu
    assert c.classify("https://www.douyin.com/video/123") == Platform.douyin
    assert c.classify("https://example.com/files/report.pdf?download=1") == Platform.pdf
    assert c.classify("https://example.com/files/report.docx") == Platform.document
    assert c.classify("https://example.com/a") == Platform.web
