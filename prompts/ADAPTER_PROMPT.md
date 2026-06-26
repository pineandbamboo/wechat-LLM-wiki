# Adapter Development Prompt

请为指定平台实现 adapter。adapter 只负责解析，不负责写 Wiki，不负责同步 WeKnora。

必须实现：

```python
class Adapter(BaseAdapter):
    def can_handle(self, url: str) -> bool: ...
    async def fetch(self, url: str, raw_dir: Path) -> ParsedItem: ...
```

要求：

1. 所有网络请求必须 timeout。
2. 不绕过登录、验证码、付费墙。
3. 失败返回结构化 AdapterError。
4. 保存原始响应到 raw_dir。
5. 图片/视频可以先保留 URL，占位下载。
6. 解析不确定时写 warnings。
7. 输出 ParsedItem，不直接写文件到 Wiki。

平台优先级：

1. Generic Web
2. WeChat Article
3. Bilibili
4. Xiaohongshu
5. Douyin
