# WeChat Entry Development Prompt

目标：实现微信入口，但入口只负责“收”，不负责“解析”。

可选入口：

1. 公众号 webhook。
2. 文件传输助手 RPA。
3. 小程序表单。

MVP 推荐公众号 webhook：

- 校验 signature。
- 接收 text/link/image/video/file 消息。
- 如果消息中包含 URL，调用 item service 创建 item。
- 返回“已收到，正在处理”。
- 不在 webhook 请求里执行长任务。

注意：

- 微信消息格式复杂，先支持文本 URL。
- 图片/视频暂时保存占位。
- 不要把微信 token 写死。
- 所有配置放 `.env`。
