from app.adapters.base import BaseAdapter
from app.adapters.generic_web import GenericWebAdapter
from app.adapters.wechat_article.adapter import WeChatArticleAdapter
from app.adapters.bilibili.adapter import BilibiliAdapter
from app.adapters.xiaohongshu.adapter import XiaohongshuAdapter
from app.adapters.douyin.adapter import DouyinAdapter
from app.adapters.document import DocumentAdapter
from app.adapters.note import NoteAdapter
from app.models.item import Platform

class AdapterFactory:
    def __init__(self) -> None:
        document_adapter = DocumentAdapter()
        note_adapter = NoteAdapter()
        self.adapters: dict[Platform, BaseAdapter] = {
            Platform.wechat_article: WeChatArticleAdapter(),
            Platform.bilibili: BilibiliAdapter(),
            Platform.xiaohongshu: XiaohongshuAdapter(),
            Platform.douyin: DouyinAdapter(),
            Platform.web: GenericWebAdapter(),
            Platform.pdf: document_adapter,
            Platform.document: document_adapter,
            Platform.note: note_adapter,
            Platform.personal: note_adapter,
        }

    def get(self, platform: Platform) -> BaseAdapter:
        return self.adapters.get(platform, self.adapters[Platform.web])
