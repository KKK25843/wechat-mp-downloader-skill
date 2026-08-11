---
name: wechat-mp-downloader
description: 从已登录的微信读书公众号阅读器中，按单个或多个微信公众号及统一日期范围导出文章清单，预览或按标题关键词筛选，再批量下载为 Markdown 并本地化正文图片。用于“下载公众号历史文章”“下载一个公众号”“批量下载多个公众号指定时间段文章”“把公众号文章保存为 MD/Markdown”“预览标题后按关键词下载”等任务；支持 macOS、Windows、Linux，登录和验证码必须由用户本人完成。
---

# 微信公众号 Markdown 下载

使用唯一已验证路径：微信读书阅读器页导出清单，再读取清单中的
`mp.weixin.qq.com` 原文并保存 Markdown 与图片。不要使用第三方 API、导出 Cookie、PDF、
并发正文下载或无限重试。

## 先做预检

1. 解析 Skill 根目录为当前 `SKILL.md` 所在目录，不写死用户目录。
2. 选择 Python 3.10+ 解释器：macOS/Linux 通常为 `python3`，Windows 通常为
   `py -3` 或 `python`。
3. 运行：

```text
<python> scripts/preflight.py --output <输出根目录>
```

若缺少依赖，运行：

```text
<python> -m pip install -r requirements.txt
```

默认输出根目录为当前项目的 `outputs/wechat_mp_downloads/`。浏览器使用当前版 Chrome、
Edge 或 Safari；必须允许浏览器下载 JSON，并允许 Python 访问公网。不要索取 API 密钥或
微信读书 Cookie。

## 收集输入

- 一个或多个公众号准确名称。
- 统一开始日期和结束日期，格式 `YYYY-MM-DD`。
- 未在书架中的公众号：每个号至少一篇公开原文链接。
- 可选标题关键词；多个关键词按“任一命中”。
- 输出根目录。

## 执行流程

1. 确认用户已登录 `https://weread.qq.com/`。扫码、登录确认和验证码交给用户本人。
2. 从“我的书架”检查目标公众号。未订阅时运行：

```text
<python> scripts/resolve_book_id.py <原文链接1> <原文链接2>
```

3. 向用户确认将缺少的公众号加入书架。确认后生成无交互准备脚本：

```text
<python> scripts/build_console_script.py --output <临时JS> prepare \
  --book-id MP_WXS_123 --book-id MP_WXS_456 --open <公众号名称或Book-ID>
```

4. 在已登录的微信读书页面控制台执行临时 JS。脚本最多发送一次添加请求；即使接口超时
   或返回异常，也会读取一次实际书架。目标号已出现在书架即视为成功，不重复添加。
5. 从“我的书架”打开任意目标公众号，确认 URL 以 `/web/mp/reader/` 开头。若出现验证码，
   立即暂停，待用户完成后再继续。
6. 生成单号或多号导出脚本；单号只传一个 `--account`，多号重复该参数：

```text
<python> scripts/build_console_script.py --output <临时JS> export \
  --account <公众号1> --account <公众号2> \
  --start 2026-01-01 --end 2026-01-31
```

7. 在当前阅读器页控制台执行临时 JS。等待浏览器下载
   `微信公众号批量清单_开始日期_结束日期.json`；同一时间只运行一个导出任务。
8. 先验证清单，不下载正文：

```text
<python> scripts/download_manifest.py <清单.json> \
  --output <输出根目录> --validate-only
```

9. 报告每个公众号的文章数、日期边界和示例标题。需要筛选时先预览：

```text
<python> scripts/download_manifest.py <清单.json> \
  --output <输出根目录> --keyword <关键词1> --keyword <关键词2> --dry-run
```

10. 用户已明确要求下载且范围无误时，去掉 `--validate-only`/`--dry-run`，用同一命令
    单进程下载。网络权限被系统或沙箱阻止时，先申请公网权限，再原命令重跑；不要让每篇
    文章逐一失败。
11. 读取 `<输出根目录>/batch-report.json`，检查每个号的 `matched`、`saved`、
    `skipped_existing`、`failed`。抽查至少一篇 Markdown 的 frontmatter 和图片相对路径。

详细浏览器操作、跨平台差异、输出结构和错误处理见
[references/workflow.md](references/workflow.md)。

## 强制停止

- 验证码：用户本人处理，完成前不继续。
- `-2012`/`-2010`：重新登录；只刷新当前阅读器页一次，然后重新检查书架。
- `-2041`：页面上下文错误；从“我的书架”重开阅读器，本轮不重试。
- 白屏、HTTP 403/429、分页重复、响应结构变化、达到 200 页：停止并如实报告。
- 添加书架请求超时：只核验一次实际书架；已存在则继续，缺失则停止，不重复 POST。
- 正文超时或 HTTP 5xx：最多重试 1 次；单篇 404/已删除记录失败后继续。
- 一次最多 20 个公众号；回溯一年建议每批不超过 5 个。

## 输出约定

```text
<输出根目录>/<公众号>/<开始日期>_<结束日期>/
├── YYYY-MM-DD_文章标题_文章ID.md
├── YYYY-MM-DD_文章标题_文章ID_assets/
├── manifest.json
├── manifest.csv
└── download-state.json
```

Markdown frontmatter 包含 `title`、`account`、`date`、`source_url`、`article_id`、
`source`；只本地化腾讯/微信 HTTPS 域名上的 JPEG、PNG、GIF 和 WebP 图片，
并使用相对路径。批次根目录另写 `batch-report.json`。原命令重跑会跳过非空
Markdown，可用于安全续传。
