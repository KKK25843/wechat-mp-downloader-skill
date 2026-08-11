#!/usr/bin/env python3
"""Resolve WeRead MP book IDs from public WeChat article URLs."""

from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import unquote


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def extract_biz(text: str) -> str:
    patterns = (
        r"var\s+biz\s*=\s*[\"']([A-Za-z0-9+/=]+)[\"']",
        r"__biz=([A-Za-z0-9+/=%]+)",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return unquote(match.group(1))
    return ""


def biz_to_book_id(biz: str) -> str:
    try:
        padded = biz + "=" * (-len(biz) % 4)
        value = base64.b64decode(padded, validate=True).decode("ascii")
    except (ValueError, UnicodeDecodeError):
        return ""
    return f"MP_WXS_{value}" if value.isdigit() else ""


def fetch_text(url: str, timeout: int) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(8 * 1024 * 1024).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, PermissionError):
            raise RuntimeError("网络权限被系统或沙箱阻止，请允许本命令访问公网后重试") from exc
        raise RuntimeError(f"网络错误: {exc.reason}") from exc


def resolve(value: str, timeout: int) -> dict[str, str]:
    raw = value.strip()
    if re.fullmatch(r"MP_WXS_\d+", raw):
        return {"input": raw, "bookId": raw, "account": "", "source": "book-id"}
    biz = extract_biz(raw)
    page = ""
    if not biz:
        if not re.match(r"https://mp\.weixin\.qq\.com/s(?:/|\?|$)", raw):
            raise RuntimeError("请输入 MP_WXS_ Book ID 或 mp.weixin.qq.com/s 文章链接")
        page = fetch_text(raw, timeout)
        biz = extract_biz(page)
    book_id = biz_to_book_id(biz)
    if not book_id:
        raise RuntimeError("文章中未找到可解码的 __biz")
    account = ""
    if page:
        patterns = (
            r"nickname\s*=\s*htmlDecode\(\s*[\"']([^\"']+)[\"']",
            r"id=[\"']js_name[\"'][^>]*>\s*([^<]+?)\s*</",
        )
        for pattern in patterns:
            match = re.search(pattern, page)
            if match:
                account = html.unescape(match.group(1)).strip()
                break
    return {"input": raw, "bookId": book_id, "account": account, "source": "article"}


def main() -> int:
    parser = argparse.ArgumentParser(description="从公众号文章链接解析微信读书 Book ID")
    parser.add_argument("inputs", nargs="+", help="文章链接或 MP_WXS_ Book ID")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    results = []
    failed = False
    for value in args.inputs:
        try:
            results.append({"ok": True, **resolve(value, max(5, args.timeout))})
        except RuntimeError as exc:
            failed = True
            results.append({"ok": False, "input": value, "error": str(exc)})
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for item in results:
            if item["ok"]:
                label = f" ({item['account']})" if item.get("account") else ""
                print(f"{item['bookId']}{label}\t{item['input']}")
            else:
                print(f"失败\t{item['input']}\t{item['error']}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
