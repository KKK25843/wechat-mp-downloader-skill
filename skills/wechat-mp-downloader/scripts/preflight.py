#!/usr/bin/env python3
"""Cross-platform preflight for the WeChat MP downloader skill."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


MIN_PYTHON = (3, 10)
NETWORK_URLS = ("https://weread.qq.com/", "https://mp.weixin.qq.com/")


def configure_stdio() -> None:
    """Keep Chinese diagnostics printable on legacy Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def nearest_existing(path: Path) -> Path:
    current = path.expanduser().resolve()
    while not current.exists() and current != current.parent:
        current = current.parent
    return current


def browser_candidates() -> list[str]:
    system = platform.system()
    if system == "Darwin":
        paths = {
            "Safari": Path("/Applications/Safari.app"),
            "Google Chrome": Path("/Applications/Google Chrome.app"),
            "Microsoft Edge": Path("/Applications/Microsoft Edge.app"),
        }
        return [name for name, path in paths.items() if path.exists()]
    commands = ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge")
    found = [command for command in commands if shutil.which(command)]
    if system == "Windows":
        roots = [Path(os.environ.get(name, "")) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)")]
        known = {
            "Google Chrome": Path("Google/Chrome/Application/chrome.exe"),
            "Microsoft Edge": Path("Microsoft/Edge/Application/msedge.exe"),
        }
        for name, suffix in known.items():
            if any(root and (root / suffix).exists() for root in roots):
                found.append(name)
    return list(dict.fromkeys(found))


def network_check(url: str, timeout: int) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return {"url": url, "ok": True, "status": int(getattr(response, "status", 200))}
    except urllib.error.HTTPError as exc:
        return {"url": url, "ok": True, "status": exc.code}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"url": url, "ok": False, "error": str(getattr(exc, "reason", exc))}


def run(output: Path, check_network: bool, timeout: int) -> dict[str, Any]:
    python_ok = sys.version_info >= MIN_PYTHON
    try:
        import bs4  # type: ignore

        bs4_ok = True
        bs4_version = str(getattr(bs4, "__version__", "unknown"))
    except ImportError:
        bs4_ok = False
        bs4_version = ""

    writable_base = nearest_existing(output)
    output_ok = writable_base.is_dir() and os.access(writable_base, os.W_OK)
    browsers = browser_candidates()
    network = [network_check(url, timeout) for url in NETWORK_URLS] if check_network else []
    return {
        "ok": python_ok and bs4_ok and output_ok and all(item["ok"] for item in network),
        "platform": platform.platform(),
        "python": {
            "ok": python_ok,
            "version": platform.python_version(),
            "executable": sys.executable,
            "minimum": ".".join(map(str, MIN_PYTHON)),
        },
        "beautifulsoup4": {"ok": bs4_ok, "version": bs4_version},
        "output": {
            "ok": output_ok,
            "requested": str(output.expanduser()),
            "writableBase": str(writable_base),
        },
        "browsers": browsers,
        "network": network,
    }


def print_text(report: dict[str, Any]) -> None:
    mark = lambda value: "OK" if value else "FAIL"
    print(f"[{mark(report['python']['ok'])}] Python {report['python']['version']} ({report['python']['executable']})")
    print(f"[{mark(report['beautifulsoup4']['ok'])}] beautifulsoup4 {report['beautifulsoup4']['version'] or '未安装'}")
    print(f"[{mark(report['output']['ok'])}] 输出目录基路径 {report['output']['writableBase']}")
    print(f"[INFO] 可检测浏览器：{', '.join(report['browsers']) or '未自动检测；可手动使用当前浏览器'}")
    for item in report["network"]:
        detail = item.get("status", item.get("error", ""))
        print(f"[{mark(item['ok'])}] {item['url']} {detail}")
    if not report["beautifulsoup4"]["ok"]:
        print(f"安装依赖：{report['python']['executable']} -m pip install -r requirements.txt")


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="检查公众号 Markdown 下载 Skill 的本机运行条件")
    parser.add_argument("--output", type=Path, default=Path.cwd() / "outputs" / "wechat_mp_downloads")
    parser.add_argument("--network", action="store_true", help="同时检查微信读书与公众号域名连通性")
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = run(args.output, args.network, max(3, args.timeout))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_text(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
