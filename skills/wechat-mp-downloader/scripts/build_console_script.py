#!/usr/bin/env python3
"""Build prompt-free browser-console scripts for the WeRead workflow."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path


CONFIG_KEY = "__WECHAT_MP_DOWNLOADER_CONFIG__"
SCRIPT_DIR = Path(__file__).resolve().parent


def valid_date(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("日期必须为 YYYY-MM-DD") from exc


def book_id(value: str) -> str:
    normalized = value.strip()
    if not re.fullmatch(r"MP_WXS_\d+", normalized):
        raise argparse.ArgumentTypeError("Book ID 必须匹配 MP_WXS_数字")
    return normalized


def build_script(mode: str, config: dict[str, object]) -> str:
    source_name = "prepare_reader.js" if mode == "prepare" else "export_weread_batch.js"
    source = (SCRIPT_DIR / source_name).read_text(encoding="utf-8")
    prefix = f"globalThis.{CONFIG_KEY} = {json.dumps(config, ensure_ascii=False)};\n"
    return prefix + source.rstrip() + "\n"


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="生成可直接粘贴到微信读书阅读器控制台的无交互脚本"
    )
    root.add_argument("--output", type=Path, help="写入文件；省略时输出到标准输出")
    commands = root.add_subparsers(dest="mode", required=True)

    prepare = commands.add_parser("prepare", help="核验书架、添加公众号并打开阅读器")
    prepare.add_argument("--book-id", action="append", type=book_id, default=[])
    prepare.add_argument("--open", default="", help="要打开的公众号准确名称或 Book ID")

    export = commands.add_parser("export", help="导出单个或多个公众号的文章清单")
    export.add_argument("--account", action="append", required=True, help="公众号准确名称或 Book ID")
    export.add_argument("--start", type=valid_date, required=True)
    export.add_argument("--end", type=valid_date, required=True)
    return root


def main() -> int:
    args = parser().parse_args()
    if args.mode == "prepare":
        config: dict[str, object] = {
            "bookIds": list(dict.fromkeys(args.book_id)),
            "open": args.open.strip(),
        }
    else:
        accounts = list(dict.fromkeys(value.strip() for value in args.account if value.strip()))
        if not accounts or len(accounts) > 20:
            raise SystemExit("公众号数量必须为 1 至 20")
        if args.start > args.end:
            raise SystemExit("开始日期不能晚于结束日期")
        config = {"accounts": accounts, "startDate": args.start, "endDate": args.end}

    output = build_script(args.mode, config)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
        print(args.output.resolve())
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
