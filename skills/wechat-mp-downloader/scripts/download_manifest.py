#!/usr/bin/env python3
"""Download a WeRead browser manifest as Markdown with local images."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    from bs4 import BeautifulSoup, NavigableString, Tag
except ImportError as exc:  # pragma: no cover - environment preflight
    raise SystemExit("缺少 beautifulsoup4：请先运行 python3 -m pip install beautifulsoup4") from exc


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
MAX_ARTICLES = 20000
MAX_ARTICLE_BYTES = 32 * 1024 * 1024
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_ARTICLE_IMAGE_BYTES = 200 * 1024 * 1024
MAX_IMAGES_PER_ARTICLE = 100
TRUSTED_IMAGE_HOST_SUFFIXES = ("qpic.cn", "qlogo.cn", "gtimg.cn", "qq.com", "weixin.qq.com")
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}
STOPWORDS = {
    "一个", "一些", "这个", "这些", "那些", "我们", "你们", "他们", "关于", "如何",
    "为什么", "今天", "昨日", "明日", "最新", "通知", "公告", "公示", "活动", "工作",
    "发布", "进行", "开始", "来了", "全文", "详情", "重要", "相关", "正式", "关注",
    "一次", "一下", "的人", "什么", "我的", "终于", "个人", "不要", "自己", "就是",
    "文章", "文章一览", "月文章一览", "月文章", "为什", "怎么", "还是", "其实", "可能",
}
BAD_EDGE_CHARS = set("的一了是在我你他她它们个为什么不这那有和与也都就对上下中里时把被从到让又再才很")


class DownloadError(RuntimeError):
    def __init__(self, message: str, *, fatal: bool = False, retriable: bool = False):
        super().__init__(message)
        self.fatal = fatal
        self.retriable = retriable


def safe_filename(value: str, limit: int = 80) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", value).strip(" ._")
    cleaned = re.sub(r"\s+", " ", cleaned) or "untitled"
    cleaned = cleaned[:limit].rstrip(" ._") or "untitled"
    if cleaned.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def parse_date(value: str, label: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise DownloadError(f"{label}必须为 YYYY-MM-DD") from exc


def timestamp_date(value: Any, timezone_value: Any) -> str:
    try:
        timestamp = int(value or 0)
    except (TypeError, ValueError):
        return ""
    if timestamp > 1_000_000_000_000:
        timestamp //= 1000
    if timestamp <= 0:
        return ""
    try:
        return datetime.fromtimestamp(timestamp, timezone_value).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return ""


def normalize_article(item: dict[str, Any], account: str, timezone_value: Any) -> dict[str, Any] | None:
    title = str(item.get("title") or "").strip()
    url = str(item.get("url") or item.get("link") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "mp.weixin.qq.com" or not parsed.path.startswith("/s"):
        return None
    article_id = str(item.get("reviewId") or item.get("aid") or url).strip()
    published_at = item.get("publishedAt") or item.get("update_time") or 0
    date = str(item.get("publishedDate") or "").strip() or timestamp_date(published_at, timezone_value)
    if not title or not article_id or not date:
        return None
    try:
        timestamp = int(published_at or 0)
    except (TypeError, ValueError):
        timestamp = 0
    if timestamp > 1_000_000_000_000:
        timestamp //= 1000
    return {
        "aid": article_id,
        "title": title,
        "link": url,
        "published_at": timestamp,
        "date": date,
        "account": account,
        "cover": str(item.get("cover") or ""),
        "digest": str(item.get("digest") or ""),
        "source": "weread-browser",
    }


def normalize_manifest(payload: Any, timezone_name: str, start_override: str, end_override: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise DownloadError("清单不是 JSON 对象")
    if str(payload.get("source") or "weread-browser") != "weread-browser":
        raise DownloadError("清单来源不是 weread-browser")
    try:
        timezone_value = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        if timezone_name == "Asia/Shanghai":
            timezone_value = timezone(timedelta(hours=8), name="Asia/Shanghai")
        else:
            raise DownloadError(f"未知时区：{timezone_name}；Windows 可先安装 tzdata") from exc

    start = parse_date(start_override or str(payload.get("startDate") or ""), "开始日期")
    end = parse_date(end_override or str(payload.get("endDate") or ""), "结束日期")
    if start > end:
        raise DownloadError("开始日期不能晚于结束日期")

    raw_accounts = payload.get("accounts")
    if not isinstance(raw_accounts, list):
        raw_accounts = [
            {
                "account": payload.get("account") or "未命名公众号",
                "bookId": payload.get("bookId") or "",
                "articles": payload.get("articles") or [],
            }
        ]
    if not raw_accounts or len(raw_accounts) > 20:
        raise DownloadError("公众号数量必须为 1 至 20")

    accounts = []
    total = 0
    seen_book_ids: set[str] = set()
    for raw_account in raw_accounts:
        if not isinstance(raw_account, dict):
            continue
        account = str(raw_account.get("account") or raw_account.get("name") or "未命名公众号").strip()
        book_id = str(raw_account.get("bookId") or "").strip()
        identity = book_id or account
        if not identity or identity in seen_book_ids:
            continue
        seen_book_ids.add(identity)
        raw_articles = raw_account.get("articles")
        if not isinstance(raw_articles, list):
            raise DownloadError(f"{account} 的 articles 不是列表")
        articles = []
        seen: set[str] = set()
        for item in raw_articles:
            if not isinstance(item, dict):
                continue
            article = normalize_article(item, account, timezone_value)
            if article is None or article["aid"] in seen:
                continue
            seen.add(article["aid"])
            if start <= article["date"] <= end:
                articles.append(article)
        articles.sort(key=lambda item: (item["date"], item["published_at"], item["aid"]), reverse=True)
        total += len(articles)
        accounts.append({"account": account, "bookId": book_id, "articles": articles})
    if not accounts:
        raise DownloadError("清单中没有有效公众号")
    if total > MAX_ARTICLES:
        raise DownloadError(f"文章总数超过安全上限 {MAX_ARTICLES}")
    return {"startDate": start, "endDate": end, "timezone": timezone_name, "accounts": accounts}


def keyword_suggestions(articles: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    document_counts: Counter[str] = Counter()
    for article in articles:
        title = str(article.get("title") or "")
        tokens = set(re.findall(r"[A-Za-z][A-Za-z0-9+#._-]{1,}|[\u4e00-\u9fff]{2,}", title))
        expanded: set[str] = set()
        for token in tokens:
            if re.fullmatch(r"[\u4e00-\u9fff]+", token):
                expanded.update(token[index:index + size] for size in (2, 3, 4) for index in range(len(token) - size + 1))
            else:
                expanded.add(token)
        document_counts.update(
            token for token in expanded
            if token not in STOPWORDS
            and not token.isdigit()
            and len(token) >= 2
            and not any(stop in token or token in stop for stop in STOPWORDS if len(stop) >= 2)
            and not (re.fullmatch(r"[\u4e00-\u9fff]+", token) and (token[0] in BAD_EDGE_CHARS or token[-1] in BAD_EDGE_CHARS))
        )
    ranked = sorted(document_counts.items(), key=lambda item: (item[1], len(item[0]), item[0]), reverse=True)
    selected: list[dict[str, Any]] = []
    for token, count in ranked:
        if count < 2:
            continue
        if any(token in item["keyword"] and len(token) < len(item["keyword"]) for item in selected):
            continue
        selected.append({"keyword": token, "titleCount": count})
        if len(selected) >= limit:
            break
    return selected


def title_matches(title: str, keywords: list[str]) -> bool:
    lowered = title.lower()
    return not keywords or any(keyword.lower() in lowered for keyword in keywords)


def trusted_image_url(value: str, article_url: str) -> str:
    raw = html.unescape(value.strip())
    if raw.startswith("//"):
        raw = f"https:{raw}"
    elif raw.startswith("/"):
        raw = urljoin(article_url, raw)
    parsed = urlparse(raw)
    try:
        port = parsed.port
    except ValueError:
        return ""
    hostname = (parsed.hostname or "").lower().rstrip(".")
    trusted_host = any(
        hostname == suffix or hostname.endswith(f".{suffix}")
        for suffix in TRUSTED_IMAGE_HOST_SUFFIXES
    )
    if (
        parsed.scheme != "https"
        or not trusted_host
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
    ):
        return ""
    return raw


def raster_image_extension(body: bytes) -> str:
    if body.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if body.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(body) >= 12 and body.startswith(b"RIFF") and body[8:12] == b"WEBP":
        return ".webp"
    raise DownloadError("图片不是支持的 JPEG/PNG/GIF/WebP 格式")


def safe_markdown_link(value: str) -> str:
    href = html.unescape(value.strip())
    parsed = urlparse(href)
    if parsed.scheme and parsed.scheme not in {"http", "https", "mailto"}:
        return ""
    if any(character in href for character in "\r\n\x00"):
        return ""
    return href


def fetch_bytes(
    url: str,
    *,
    timeout: int,
    accept: str,
    referer: str,
    limit: int | None = None,
    fatal_access_limit: bool = True,
) -> tuple[bytes, str]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": referer,
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200))
            content_type = str(response.headers.get("Content-Type") or "").split(";", 1)[0]
            body = response.read((limit + 1) if limit else -1)
    except urllib.error.HTTPError as exc:
        if exc.code in {403, 429}:
            raise DownloadError(
                f"HTTP {exc.code}，疑似访问限制" + ("，批次已停止" if fatal_access_limit else ""),
                fatal=fatal_access_limit,
            ) from exc
        raise DownloadError(f"HTTP {exc.code}", retriable=500 <= exc.code < 600) from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, PermissionError) or getattr(reason, "errno", None) in {1, 13}:
            raise DownloadError(
                "网络权限被系统或沙箱阻止，请允许本命令访问公网后原命令重跑",
                fatal=True,
            ) from exc
        raise DownloadError(f"网络错误：{exc.reason}", retriable=True) from exc
    except TimeoutError as exc:
        raise DownloadError("请求超时", retriable=True) from exc
    if status in {403, 429}:
        raise DownloadError(
            f"HTTP {status}，疑似访问限制" + ("，批次已停止" if fatal_access_limit else ""),
            fatal=fatal_access_limit,
        )
    if status >= 500:
        raise DownloadError(f"HTTP {status}", retriable=True)
    if limit and len(body) > limit:
        raise DownloadError(f"响应超过 {limit} 字节")
    return body, content_type


def article_html(url: str, timeout: int) -> str:
    body, _ = fetch_bytes(
        url,
        timeout=timeout,
        accept="text/html,application/xhtml+xml,*/*",
        referer="https://mp.weixin.qq.com/",
        limit=MAX_ARTICLE_BYTES,
    )
    text = body.decode("utf-8", "replace")
    soup = BeautifulSoup(text, "html.parser")
    content = soup.select_one("#js_content") or soup.select_one(".rich_media_content")
    if content is None:
        page_text = soup.get_text(" ", strip=True)
        if re.search(r"验证码|访问过于频繁|环境异常|操作频繁", page_text):
            raise DownloadError("公众号原文出现验证或访问限制，批次已停止", fatal=True)
        raise DownloadError("原文没有可识别正文")
    for element in content.select("script, style, noscript"):
        element.decompose()
    return content.decode_contents()


def image_source(image: Tag) -> str:
    for key in ("data-src", "data-original", "data-backsrc", "src"):
        value = str(image.get(key) or "").strip()
        if value:
            return html.unescape(value)
    return ""


def localize_images(soup: BeautifulSoup, article: dict[str, Any], assets_dir: Path, timeout: int) -> list[str]:
    warnings = []
    localized: dict[str, str] = {}
    downloaded_bytes = 0
    for index, image in enumerate(soup.find_all("img"), start=1):
        raw_source = image_source(image)
        if not raw_source or raw_source.startswith("data:"):
            continue
        if index > MAX_IMAGES_PER_ARTICLE:
            image["src"] = ""
            warnings.append(f"跳过第 {index} 张及之后的图片：超过单篇上限 {MAX_IMAGES_PER_ARTICLE}")
            continue
        source = trusted_image_url(raw_source, article["link"])
        if not source:
            image["src"] = ""
            warnings.append(f"跳过非信任图片地址：{raw_source}")
            continue
        if source in localized:
            image["src"] = localized[source]
            continue
        try:
            body, _ = fetch_bytes(
                source,
                timeout=timeout,
                accept="image/*,*/*;q=0.8",
                referer=article["link"],
                limit=MAX_IMAGE_BYTES,
                fatal_access_limit=False,
            )
            if not body:
                raise DownloadError("图片响应为空")
            if downloaded_bytes + len(body) > MAX_ARTICLE_IMAGE_BYTES:
                raise DownloadError(f"单篇图片总量超过 {MAX_ARTICLE_IMAGE_BYTES} 字节")
            assets_dir.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha1(source.encode("utf-8")).hexdigest()[:10]
            target = assets_dir / f"{index:03d}_{digest}{raster_image_extension(body)}"
            target.write_bytes(body)
            downloaded_bytes += len(body)
            relative = f"{assets_dir.name}/{target.name}"
            localized[source] = relative
            image["src"] = relative
        except DownloadError as exc:
            if exc.fatal:
                raise
            image["src"] = source
            warnings.append(f"图片保留远程链接：{source}（{exc}）")
        for attribute in ("data-src", "data-original", "data-backsrc"):
            image.attrs.pop(attribute, None)
    return warnings


def render_node(node: Any) -> str:
    if isinstance(node, NavigableString):
        return re.sub(r"\s+", " ", str(node))
    if not isinstance(node, Tag):
        return ""
    name = node.name.lower()
    children = lambda: "".join(render_node(child) for child in node.contents)
    if name in {"script", "style", "noscript"}:
        return ""
    if name == "br":
        return "\n"
    if name == "img":
        source = str(node.get("src") or "").strip()
        alt = str(node.get("alt") or "图片").strip() or "图片"
        return f"![{alt}]({source})" if source else ""
    if name == "a":
        label = children().strip() or str(node.get("href") or "")
        href = safe_markdown_link(str(node.get("href") or ""))
        return f"[{label}]({href})" if href else label
    if name in {"strong", "b"}:
        value = children().strip()
        return f"**{value}**" if value else ""
    if name in {"em", "i"}:
        value = children().strip()
        return f"*{value}*" if value else ""
    if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        value = children().strip()
        return f"\n\n{'#' * int(name[1])} {value}\n\n" if value else ""
    if name == "blockquote":
        value = children().strip()
        return "\n\n" + "\n".join(f"> {line}" for line in value.splitlines()) + "\n\n" if value else ""
    if name == "pre":
        value = node.get_text("\n", strip=False).strip("\n")
        return f"\n\n```\n{value}\n```\n\n" if value else ""
    if name == "code":
        value = node.get_text(" ", strip=True)
        return f"`{value}`" if value else ""
    if name in {"ul", "ol"}:
        lines = []
        for index, item in enumerate(node.find_all("li", recursive=False), start=1):
            marker = f"{index}." if name == "ol" else "-"
            lines.append(f"{marker} {''.join(render_node(child) for child in item.contents).strip()}")
        return "\n\n" + "\n".join(lines) + "\n\n" if lines else ""
    value = children()
    if name in {"p", "div", "section", "article", "figure", "figcaption", "table", "tr"}:
        stripped = value.strip()
        return f"\n\n{stripped}\n\n" if stripped else ""
    if name in {"td", "th"}:
        return f" {value.strip()} " if value.strip() else ""
    return value


def html_to_markdown(soup: BeautifulSoup) -> str:
    text = "".join(render_node(node) for node in soup.contents).strip()
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text) + "\n" if text else ""


def write_markdown(article: dict[str, Any], content_html: str, target: Path, timeout: int) -> list[str]:
    soup = BeautifulSoup(content_html, "html.parser")
    assets_dir = target.parent / f"{target.stem}_assets"
    warnings = localize_images(soup, article, assets_dir, timeout)
    metadata = {
        "title": article["title"],
        "account": article["account"],
        "date": article["date"],
        "source_url": article["link"],
        "article_id": article["aid"],
        "source": article["source"],
    }
    frontmatter = ["---"]
    frontmatter.extend(f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in metadata.items())
    body = "\n".join(frontmatter + ["---", "", f"# {article['title']}", ""]) + html_to_markdown(soup)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(body.rstrip() + "\n", encoding="utf-8")
    temp.replace(target)
    return warnings


def article_filename(article: dict[str, Any]) -> str:
    return (
        f"{article['date']}_{safe_filename(article['title'])}_"
        f"{safe_filename(article['aid'], 20)}.md"
    )


def write_account_manifest(output_dir: Path, account: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    atomic_json(
        output_dir / "manifest.json",
        {"account": account["account"], "bookId": account["bookId"], "articles": rows},
    )
    with (output_dir / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "title", "source_url", "saved_file", "status", "error"])
        writer.writeheader()
        writer.writerows(
            {
                "date": row["date"],
                "title": row["title"],
                "source_url": row["link"],
                "saved_file": row.get("saved_file", ""),
                "status": row.get("status", "pending"),
                "error": row.get("error", ""),
            }
            for row in rows
        )


def download_account(
    account: dict[str, Any],
    articles: list[dict[str, Any]],
    output_dir: Path,
    *,
    timeout: int,
    retries: int,
    delay: float,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    state_path = output_dir / "download-state.json"
    state = {
        "schemaVersion": 1,
        "account": account["account"],
        "updatedAt": "",
        "completed": [],
        "failed": {},
    }
    if state_path.exists():
        try:
            existing = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict):
                state.update(existing)
        except (OSError, json.JSONDecodeError):
            pass
    completed = set(str(item) for item in state.get("completed") or [])
    failed: dict[str, str] = dict(state.get("failed") or {})
    saved = 0
    skipped = 0
    rows = []

    def checkpoint() -> None:
        state["completed"] = sorted(completed)
        state["failed"] = failed
        state["updatedAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
        atomic_json(state_path, state)

    for index, article in enumerate(articles, start=1):
        target = output_dir / article_filename(article)
        row = {**article, "saved_file": str(target), "status": "pending", "error": ""}
        rows.append(row)
        print(f"[{account['account']}] {index}/{len(articles)} {article['title']}", flush=True)
        if target.exists() and target.stat().st_size > 0:
            completed.add(article["aid"])
            failed.pop(article["aid"], None)
            row["status"] = "existing"
            skipped += 1
            checkpoint()
            continue

        last_error: DownloadError | None = None
        for attempt in range(retries + 1):
            try:
                content = article_html(article["link"], timeout)
                warnings = write_markdown(article, content, target, timeout)
                for warning in warnings:
                    print(f"  警告：{warning}", file=sys.stderr)
                last_error = None
                break
            except DownloadError as exc:
                last_error = exc
                if exc.fatal:
                    checkpoint()
                    raise
                if not exc.retriable or attempt >= retries:
                    break
                wait = min(2 ** attempt * 2, 4)
                print(f"  临时错误，{wait} 秒后进行最后一次重试：{exc}", file=sys.stderr)
                time.sleep(wait)

        if last_error is None:
            completed.add(article["aid"])
            failed.pop(article["aid"], None)
            row["status"] = "saved"
            saved += 1
        else:
            failed[article["aid"]] = str(last_error)
            row["status"] = "failed"
            row["error"] = str(last_error)
            print(f"  跳过：{last_error}", file=sys.stderr)
        checkpoint()
        if delay > 0 and index < len(articles):
            time.sleep(delay)

    write_account_manifest(output_dir, account, rows)
    return {
        "account": account["account"],
        "bookId": account["bookId"],
        "matched": len(articles),
        "saved": saved,
        "skipped_existing": skipped,
        "failed": sum(1 for row in rows if row["status"] == "failed"),
        "output": str(output_dir),
    }


def preview(normalized: dict[str, Any], keywords: list[str], limit_per_account: int) -> dict[str, Any]:
    report_accounts = []
    all_articles = []
    for account in normalized["accounts"]:
        matched = [item for item in account["articles"] if title_matches(item["title"], keywords)]
        if limit_per_account:
            matched = matched[:limit_per_account]
        all_articles.extend(matched)
        report_accounts.append(
            {
                "account": account["account"],
                "bookId": account["bookId"],
                "available": len(account["articles"]),
                "matched": len(matched),
                "newest": matched[0]["date"] if matched else "",
                "oldest": matched[-1]["date"] if matched else "",
                "sampleTitles": [item["title"] for item in matched[:10]],
            }
        )
    return {
        "startDate": normalized["startDate"],
        "endDate": normalized["endDate"],
        "keywords": keywords,
        "accountCount": len(report_accounts),
        "articleCount": len(all_articles),
        "accounts": report_accounts,
        "suggestedKeywords": keyword_suggestions(all_articles),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="把微信读书浏览器清单下载为 Markdown 与本地图片")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timezone", default="Asia/Shanghai")
    parser.add_argument("--start", default="")
    parser.add_argument("--end", default="")
    parser.add_argument("--keyword", action="append", default=[])
    parser.add_argument("--limit-per-account", type=int, default=0)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--retries", type=int, choices=(0, 1), default=1)
    parser.add_argument("--delay", type=float, default=1.0)
    args = parser.parse_args()

    try:
        payload = json.loads(args.manifest.read_text(encoding="utf-8"))
        normalized = normalize_manifest(payload, args.timezone, args.start, args.end)
        keywords = list(dict.fromkeys(value.strip() for value in args.keyword if value.strip()))
        limit = max(0, args.limit_per_account)
        report = preview(normalized, keywords, limit)
        if args.validate_only or args.dry_run:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        batch_results = []
        date_label = (
            normalized["startDate"] if normalized["startDate"] == normalized["endDate"]
            else f"{normalized['startDate']}_{normalized['endDate']}"
        )
        for account in normalized["accounts"]:
            articles = [item for item in account["articles"] if title_matches(item["title"], keywords)]
            if limit:
                articles = articles[:limit]
            output_dir = args.output / safe_filename(account["account"]) / date_label
            batch_results.append(
                download_account(
                    account,
                    articles,
                    output_dir,
                    timeout=max(5, args.timeout),
                    retries=args.retries,
                    delay=max(0, args.delay),
                )
            )
        final_report = {
            "finishedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
            "startDate": normalized["startDate"],
            "endDate": normalized["endDate"],
            "keywords": keywords,
            "accounts": batch_results,
            "totals": {
                "matched": sum(item["matched"] for item in batch_results),
                "saved": sum(item["saved"] for item in batch_results),
                "skipped_existing": sum(item["skipped_existing"] for item in batch_results),
                "failed": sum(item["failed"] for item in batch_results),
            },
        }
        atomic_json(args.output / "batch-report.json", final_report)
        print(json.dumps(final_report, ensure_ascii=False, indent=2))
        return 1 if final_report["totals"]["failed"] else 0
    except DownloadError as exc:
        print(f"停止：{exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("已中断；逐篇状态已保存，原命令重跑即可续传。", file=sys.stderr)
        return 130
    except (OSError, json.JSONDecodeError) as exc:
        print(f"清单读取失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
