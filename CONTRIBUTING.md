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

## Maintenance Cadence

- 兼容性工作流在相关代码变更、Pull Request、手动触发和每月 15 日定期运行。
- 有效 Issue 尽量在 7 天内首次回应；安全报告按 `SECURITY.md` 私下处理。
- 定期测试只使用仓库内离线样本，不应加入真实账号、Cookie、验证码或下载文章。
- 公共仓库连续 60 天无活动时，GitHub 可能自动停用定期工作流；恢复维护后请检查
  Actions 设置并手动触发一次兼容性测试。
