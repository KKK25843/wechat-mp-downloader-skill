# WeChat MP Downloader Skill

[![Compatibility](https://github.com/KKK25843/wechat-mp-downloader-skill/actions/workflows/compatibility.yml/badge.svg)](https://github.com/KKK25843/wechat-mp-downloader-skill/actions/workflows/compatibility.yml)
[![Release](https://img.shields.io/github/v/release/KKK25843/wechat-mp-downloader-skill)](https://github.com/KKK25843/wechat-mp-downloader-skill/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

一个面向 Codex 的微信公众号文章归档 Skill。它从用户已登录的微信读书公众号阅读器
导出单个或多个公众号在指定日期范围内的文章清单，支持标题关键词预览和筛选，
然后将命中文章保存为 Markdown 并本地化正文图片。

This repository packages a Codex skill for exporting WeChat Official Account articles by
account and date range, previewing or filtering titles, and saving Markdown with local images.

## Why This Project

- 支持 1 至 20 个公众号的统一日期段批量导出。
- 先验证清单、预览标题和关键词，再下载正文。
- 输出 Markdown、相对图片路径、JSON/CSV 清单和可续传状态。
- 不索取 API 密钥，不导出或保存微信读书 Cookie。
- 登录、验证码和加入书架确认由用户本人完成。
- 离线测试覆盖 macOS、Windows 和 Linux 上的 Python 3.10 与 3.13。
- 兼容性矩阵在代码变更时运行，并于每月 15 日定期复测。

```mermaid
flowchart LR
  A["用户登录微信读书"] --> B["阅读器页串行导出清单"]
  B --> C["本地验证日期与账号"]
  C --> D["预览或标题关键词筛选"]
  D --> E["Markdown + 本地图片 + 续传状态"]
```

## Requirements

- Codex 桌面端或 CLI，能发现本地 Skills。
- Python 3.10 或更高版本。
- 当前版 Chrome、Edge 或 Safari，可以打开开发者工具控制台。
- 可访问 `weread.qq.com`、`mp.weixin.qq.com` 和微信图片域名。
- 用户自己的微信读书登录会话。

## Install

只安装 Skill 时，可从 [Latest Release](https://github.com/KKK25843/wechat-mp-downloader-skill/releases/latest)
下载 `wechat-mp-downloader-v0.1.0.zip`，解压后把其中的 `wechat-mp-downloader`
目录放入 `~/.codex/skills/`。也可以直接克隆仓库：

```bash
git clone https://github.com/KKK25843/wechat-mp-downloader-skill.git
cd wechat-mp-downloader-skill
python3 -m pip install -r skills/wechat-mp-downloader/requirements.txt
mkdir -p ~/.codex/skills
cp -R skills/wechat-mp-downloader ~/.codex/skills/
```

Windows PowerShell:

```powershell
git clone https://github.com/KKK25843/wechat-mp-downloader-skill.git
Set-Location wechat-mp-downloader-skill
py -3 -m pip install -r skills/wechat-mp-downloader/requirements.txt
New-Item -ItemType Directory -Force "$HOME\.codex\skills" | Out-Null
Copy-Item -Recurse -Force skills\wechat-mp-downloader "$HOME\.codex\skills\"
```

安装后运行预检和离线自测：

```bash
cd ~/.codex/skills/wechat-mp-downloader
python3 scripts/preflight.py --output ./outputs
python3 scripts/self_test.py
```

Windows 将 `python3` 替换为 `py -3`。

## Use

在 Codex 中直接描述任务：

```text
使用 $wechat-mp-downloader 下载“景迈山发布”“澜沧发布”在 2026-08-01 到 2026-08-07
发布的文章，先预览标题，再把选中的文章保存为 Markdown 并下载图片。
```

完整流程和错误处理见
[`workflow.md`](skills/wechat-mp-downloader/references/workflow.md)。

## Output

```text
outputs/
└── 公众号名称/
    └── 2026-08-01_2026-08-07/
        ├── 2026-08-06_文章标题_文章ID.md
        ├── 2026-08-06_文章标题_文章ID_assets/
        ├── manifest.json
        ├── manifest.csv
        └── download-state.json
```

批次根目录另有 `batch-report.json`。重跑原命令会跳过已完成的非空 Markdown。

## Safety And Boundaries

- 仅保存来自腾讯/微信 HTTPS 图片域名的 JPEG、PNG、GIF 和 WebP。
- 拒绝本机、内网、非信任域名、可执行 SVG 和超出资源上限的图片。
- 验证码、HTTP 403/429、重复分页或接口结构变化时立即停止，不做无限重试。
- 不包含绕过登录、验证码或平台限制的功能。

## Responsible Use

请只归档你有权访问和使用的内容，遵守平台条款、版权要求和所在地法律。
下载的文章和图片版权归原作者及相关权利人。本项目与腾讯、微信、微信读书及
OpenAI 没有隶属或背书关系。网页接口变更可能导致工作流失效。

## Contributing

问题和改进建议请提交 GitHub Issue。代码贡献见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，
安全问题见 [`SECURITY.md`](SECURITY.md)。

维护者每月检查一次跨平台兼容性；GitHub Actions 的定期任务只使用离线样本，不登录
微信读书，也不接触用户 Cookie 或文章内容。公开仓库连续 60 天没有活动时，GitHub 可能
自动停用定期工作流，恢复维护提交后应检查 Actions 是否仍启用。

## License

[MIT](LICENSE)
