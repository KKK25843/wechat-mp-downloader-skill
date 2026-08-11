#!/usr/bin/env python3
"""Offline regression checks for the bundled downloader scripts."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPT_DIR / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load_module("wechat_builder", "build_console_script.py")
resolver = load_module("wechat_resolver", "resolve_book_id.py")
downloader = load_module("wechat_downloader", "download_manifest.py")
preflight = load_module("wechat_preflight", "preflight.py")


class SkillSelfTest(unittest.TestCase):
    def test_book_id_resolution(self) -> None:
        self.assertEqual(resolver.biz_to_book_id("MzIxNDU2NjE3MA=="), "MP_WXS_3214566170")

    def test_prompt_free_export_builder(self) -> None:
        script = builder.build_script(
            "export",
            {
                "accounts": ["示例公众号", "MP_WXS_123"],
                "startDate": "2026-01-01",
                "endDate": "2026-01-07",
            },
        )
        first_line = script.splitlines()[0]
        config = json.loads(first_line.split(" = ", 1)[1].rstrip(";"))
        self.assertEqual(config["accounts"], ["示例公众号", "MP_WXS_123"])
        self.assertIn("REQUEST_TIMEOUT_MS", script)

    def test_cross_platform_filename(self) -> None:
        self.assertEqual(downloader.safe_filename("CON"), "_CON")
        self.assertNotIn("?", downloader.safe_filename("标题?测试"))
        self.assertLessEqual(len(downloader.safe_filename("长" * 200)), 80)

    def test_multi_account_manifest(self) -> None:
        payload = {
            "schemaVersion": 2,
            "source": "weread-browser",
            "startDate": "2026-01-01",
            "endDate": "2026-01-07",
            "accounts": [
                {
                    "account": "甲",
                    "bookId": "MP_WXS_1",
                    "articles": [
                        {
                            "reviewId": "a1",
                            "title": "文章甲",
                            "url": "https://mp.weixin.qq.com/s/example-a",
                            "publishedDate": "2026-01-03",
                        }
                    ],
                },
                {
                    "account": "乙",
                    "bookId": "MP_WXS_2",
                    "articles": [
                        {
                            "reviewId": "b1",
                            "title": "文章乙",
                            "url": "https://mp.weixin.qq.com/s/example-b",
                            "publishedDate": "2026-01-04",
                        }
                    ],
                },
            ],
        }
        normalized = downloader.normalize_manifest(payload, "Asia/Shanghai", "", "")
        report = downloader.preview(normalized, [], 0)
        self.assertEqual(report["accountCount"], 2)
        self.assertEqual(report["articleCount"], 2)

    def test_preflight_output_check(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = preflight.run(Path(directory) / "nested" / "output", False, 3)
        self.assertTrue(report["python"]["ok"])
        self.assertTrue(report["output"]["ok"])

    def test_preflight_cli_handles_legacy_console_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(os.environ)
            environment["PYTHONIOENCODING"] = "cp1252"
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_DIR / "preflight.py"),
                    "--output",
                    str(Path(directory) / "output"),
                ],
                env=environment,
                capture_output=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertIn("输出目录基路径".encode(), result.stdout)

    def test_network_permission_is_fatal(self) -> None:
        denied = downloader.urllib.error.URLError(PermissionError(1, "Operation not permitted"))
        with mock.patch.object(downloader.urllib.request, "urlopen", side_effect=denied):
            with self.assertRaises(downloader.DownloadError) as raised:
                downloader.fetch_bytes(
                    "https://mp.weixin.qq.com/s/example",
                    timeout=5,
                    accept="text/html",
                    referer="https://mp.weixin.qq.com/",
                )
        self.assertTrue(raised.exception.fatal)

    def test_image_urls_are_restricted_to_https_tencent_hosts(self) -> None:
        article = "https://mp.weixin.qq.com/s/example"
        self.assertEqual(
            downloader.trusted_image_url("//mmbiz.qpic.cn/example.jpg", article),
            "https://mmbiz.qpic.cn/example.jpg",
        )
        self.assertEqual(downloader.trusted_image_url("http://mmbiz.qpic.cn/example.jpg", article), "")
        self.assertEqual(downloader.trusted_image_url("https://127.0.0.1/private", article), "")
        self.assertEqual(downloader.trusted_image_url("file:///etc/passwd", article), "")

    def test_only_raster_image_formats_are_saved(self) -> None:
        self.assertEqual(downloader.raster_image_extension(b"\x89PNG\r\n\x1a\nrest"), ".png")
        with self.assertRaises(downloader.DownloadError):
            downloader.raster_image_extension(b"<svg><script>alert(1)</script></svg>")

    def test_unsafe_markdown_links_are_removed(self) -> None:
        self.assertEqual(downloader.safe_markdown_link("javascript:alert(1)"), "")
        self.assertEqual(downloader.safe_markdown_link("https://example.com/path"), "https://example.com/path")


if __name__ == "__main__":
    unittest.main(verbosity=2)
