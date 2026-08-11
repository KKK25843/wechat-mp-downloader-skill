# Contributing

感谢你帮助改进 WeChat MP Downloader Skill。

## Before Opening An Issue

1. 运行 `python scripts/preflight.py --output <output>` 并记录 Python、操作系统和浏览器版本。
2. 运行 `python scripts/self_test.py`。
3. 确认错误不是登录超时、验证码、HTTP 403/429 或文章已删除。
4. 不要在 Issue、截图或日志中提交 Cookie、会话票据、密钥或私有文章内容。

## Pull Requests

- 保持工作流串行、有限重试，不增加验证码绕过或 Cookie 导出。
- 新功能应附带离线测试；涉及真实账号的用例不放入 CI。
- 使用 Python 3.10+ 语法，并保持 macOS、Windows 和 Linux 兼容。
- 更改用户流程时，同步更新 `SKILL.md` 和 `references/workflow.md`。

提交前运行：

```bash
python -m pip install -r skills/wechat-mp-downloader/requirements.txt
python skills/wechat-mp-downloader/scripts/self_test.py
python -m py_compile skills/wechat-mp-downloader/scripts/*.py
node --check skills/wechat-mp-downloader/scripts/prepare_reader.js
node --check skills/wechat-mp-downloader/scripts/export_weread_batch.js
```
