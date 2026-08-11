# 执行手册

## 目录

1. 安装与跨平台预检
2. 准备输入和登录
3. 解析公众号并加入书架
4. 在浏览器导出单号或多号清单
5. 验证、筛选和下载
6. 验收与续传
7. 浏览器和操作系统差异
8. 错误判定

## 1. 安装与跨平台预检

将完整的 `wechat-mp-downloader/` 文件夹放入 Codex 可发现的 skills 目录；文件夹名、
`SKILL.md` 的 `name` 和调用名都保持 `wechat-mp-downloader`。不要只复制 `SKILL.md`，
必须同时保留 `scripts/`、`references/`、`agents/` 和 `requirements.txt`。

运行条件：

- Python 3.10 或更高版本。
- `beautifulsoup4>=4.12,<5`。
- 当前版 Chrome、Edge 或 Safari，能打开开发者工具控制台。
- 可访问 `weread.qq.com`、`mp.weixin.qq.com` 和公众号图片域名。
- 用户本人可以完成微信扫码登录与腾讯验证码。

选择本机 Python 命令：

| 系统 | 常见命令 |
|---|---|
| macOS | `python3` |
| Linux | `python3` |
| Windows | `py -3` 或 `python` |

从 Skill 根目录运行：

```text
<python> scripts/preflight.py --output <输出根目录>
<python> -m pip install -r requirements.txt
<python> scripts/self_test.py
```

需要验证公网权限时增加 `--network`。预检不会登录微信读书，也不会读取或保存 Cookie。
Windows 没有 IANA 时区数据库时，默认 `Asia/Shanghai` 会自动使用 UTC+8；其他自定义时区
可安装 `tzdata`。

## 2. 准备输入和登录

开始前记录：

- 1 至 20 个公众号准确名称。
- 统一开始日期和结束日期，包含首尾两天。
- 未订阅公众号各自的一篇公开原文链接。
- 可选标题关键词；多个关键词按“任一命中”。
- 输出根目录；未指定时使用当前项目的 `outputs/wechat_mp_downloads/`。

打开 `https://weread.qq.com/`。若写接口返回 `-2012` 或 `-2010`，即使首页仍显示头像和
缓存书架，也视为登录超时：用户退出失效会话并重新扫码；登录成功后只刷新当前阅读器页
一次。不要复制 Cookie，不要保存 `x-wr-ticket`。

## 3. 解析公众号并加入书架

先查看“我的书架”。已在书架的目标无需再次添加。未在书架的目标，用公开文章解析：

```text
<python> scripts/resolve_book_id.py \
  'https://mp.weixin.qq.com/s/第一篇文章' \
  'https://mp.weixin.qq.com/s/第二篇文章'
```

输出必须同时包含原文地址、公众号名称和 `MP_WXS_` Book ID。向用户展示目标名称和 Book
ID，并在真正写入书架前取得确认。

生成无交互控制台脚本：

```text
<python> scripts/build_console_script.py --output <临时JS> prepare \
  --book-id MP_WXS_123 \
  --book-id MP_WXS_456 \
  --open MP_WXS_123
```

在已登录的微信读书页面控制台执行临时 JS。脚本执行顺序固定：

1. 读取一次书架，跳过已存在的目标。
2. 对缺少的 Book ID 只发送一次 `addToShelf` 请求，20 秒超时。
3. 无论写接口成功、报错还是超时，都只再读取一次实际书架。
4. 目标 Book ID 全部出现即成功；否则停止并报告缺少项。
5. 从书架 `deepLink` 打开一个 `/web/mp/reader/` 页面。

因此，“接口无响应但目标已在书架”属于成功，不要重复 POST。若出现验证码，用户本人完成；
完成后重新读取页面状态，不连续刷新。

## 4. 在浏览器导出单号或多号清单

必须在 URL 以 `/web/mp/reader/` 开头的页面执行，不能在微信读书首页执行。

单号示例：

```text
<python> scripts/build_console_script.py --output <临时JS> export \
  --account <公众号名称> \
  --start 2026-01-01 --end 2026-01-31
```

多号示例：

```text
<python> scripts/build_console_script.py --output <临时JS> export \
  --account <公众号1> --account <公众号2> --account <公众号3> \
  --start 2026-01-01 --end 2026-01-31
```

将生成的整个 JS 文件作为一个脚本执行。不要手工改脚本中的 JSON 配置。脚本会：

- 从书架精确解析名称或 Book ID；包含匹配必须唯一。
- 每个公众号最多 200 页；页间隔 2.5 秒，公众号间隔 8 秒。
- 每个列表请求 30 秒超时，不自动重试。
- 展开每次群发的全部 `subReviews`。
- 按 Review ID 或原文 URL 去重。
- 当前页最早日期早于开始日期后停止。
- 空页正常结束；重复页、页数上限和响应变化立即失败。
- 成功后下载 `微信公众号批量清单_开始日期_结束日期.json`。

浏览器可能把重名文件改为带序号的名称。使用本轮最新生成、日期范围匹配的 JSON。一次只
运行一个批次，不为每个号反复打开阅读器标签。

## 5. 验证、筛选和下载

先验证，不下载正文：

```text
<python> scripts/download_manifest.py <清单.json> \
  --output <输出根目录> --validate-only
```

检查公众号数、文章总数、各号最早/最新日期和示例标题。按标题关键词预览：

```text
<python> scripts/download_manifest.py <清单.json> \
  --output <输出根目录> \
  --keyword 景迈山 --keyword 茶文化 --dry-run
```

多个关键词为“任一命中”。用于小规模流程证明可加 `--limit-per-account 1`。用户已明确
要求下载且命中范围无误时，去掉 `--validate-only`/`--dry-run` 运行同一命令。

下载器单进程执行。正文请求超时 45 秒，网络超时或 HTTP 5xx 最多重试 1 次。系统或沙箱
返回 `Operation not permitted`/`Permission denied` 时立即停止整个批次；允许公网访问后
原命令重跑，不让其逐篇失败。HTTP 403/429 立即停止整个批次。只本地化腾讯/微信
HTTPS 域名的 JPEG、PNG、GIF 和 WebP；非信任域名、SVG 和超出单篇资源上限的图片会
跳过并记录警告。

## 6. 验收与续传

读取 `<输出根目录>/batch-report.json` 并检查：

- 公众号数量与用户选择一致。
- 每个号的 `matched`、`saved`、`skipped_existing`、`failed`。
- 每个账号目录包含 `manifest.json`、`manifest.csv` 和 `download-state.json`。
- Markdown frontmatter 的账号、日期、原文链接和文章 ID 正确。
- 至少抽查一篇含图片文章：`_assets/` 存在，Markdown 使用相对路径。
- `failed` 非零时逐条报告，不把部分成功描述为全部成功。

输出结构：

```text
<输出根目录>/<公众号>/<开始日期>_<结束日期>/
├── YYYY-MM-DD_文章标题_文章ID.md
├── YYYY-MM-DD_文章标题_文章ID_assets/
├── manifest.json
├── manifest.csv
└── download-state.json
```

每篇完成后原子更新状态。已有且非空的 Markdown 会被跳过；Ctrl-C 或会话中断后，原命令
重跑即可续传。

## 7. 浏览器和操作系统差异

| 环境 | 操作要点 |
|---|---|
| Chrome / Edge | 在目标标签打开 DevTools Console；若浏览器显示防止粘贴脚本的安全提示，由用户本人按浏览器说明解除后再粘贴。 |
| Safari | 先在设置中启用“开发”菜单，再打开网页检查器的“控制台”；多行脚本需确认已真正执行，而不是只插入换行。 |
| macOS / Linux | 通常使用 `python3`；输出路径可使用 POSIX 路径。 |
| Windows | 使用 `py -3` 或 `python`；脚本已处理保留文件名和默认上海时区，建议选择较短的输出根目录。 |
| Codex Computer Use | 使用可用的浏览器控制工具把生成的完整 JS 写入控制台；每次动作后重新读取页面状态，不复用旧元素索引。 |

浏览器下载目录可能不是系统默认“下载”文件夹；应从浏览器下载记录或当前配置定位清单。
Skill 中不得写死 `/Users/...`、`C:\\Users\\...` 或某个用户主目录。

## 8. 错误判定

| 现象 | 动作 |
|---|---|
| 验证码 | 用户本人完成；完成前不继续 |
| `-2012` / `-2010` | 登录超时；重新登录，只刷新当前阅读器页一次 |
| `-2041` | 上下文无效；从“我的书架”重开阅读器，本轮不重试 |
| 添加接口超时但书架已有目标 | 视为成功，继续 |
| 添加接口超时且书架缺少目标 | 停止，不重复 POST |
| 导出请求超过 30 秒 | 停止本轮，不重试 |
| 白屏 | 停止数小时，保留原标签页 |
| 重复分页 / 达到 200 页 | 停止，不输出伪完整清单 |
| HTTP 403/429 | 停止正文下载，不换接口绕过 |
| 网络权限被系统或沙箱阻止 | 申请权限后原命令重跑 |
| 单篇 404/正文已删除 | 记录失败，继续下一篇 |
| Ctrl-C | 状态已逐篇保存；原命令重跑续传 |

不允许回退到 `down.mptext`、公众号后台跨账号搜索、Cookie 导出、PDF 转换、并发正文下载
或无上限重试。
