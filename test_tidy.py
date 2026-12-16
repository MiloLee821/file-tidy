#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tidy.py 的单元测试。

直接运行：
    python test_tidy.py
也可以用 unittest 的常规写法：
    python -m unittest test_tidy -v

覆盖两块新功能：
    - 自定义分类规则（~/.tidy.toml 的合并与优先级）
    - dup 的 CSV 导出（列、BOM、keep/duplicate 标记）
"""

import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tidy

HERE = Path(__file__).resolve().parent


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class RulesTest(unittest.TestCase):
    """自定义规则：读配置、合并、优先级、坏配置兜底。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def tearDown(self):
        # 每个用例结束都把规则还原成内置，避免串味
        os.environ["TIDY_CONFIG"] = str(self.root / "__none__")
        tidy.prepare_rules()
        os.environ.pop("TIDY_CONFIG", None)
        tidy.prepare_rules()

    def use_config(self, text: str) -> Path:
        cfg = write(self.root / "tidy.toml", text)
        os.environ["TIDY_CONFIG"] = str(cfg)
        return cfg

    def test_no_config_uses_builtin(self):
        os.environ["TIDY_CONFIG"] = str(self.root / "missing.toml")
        tidy.prepare_rules()
        self.assertIsNone(tidy.CONFIG_PATH)
        self.assertEqual(tidy.category_of(Path("a.png")), "图片")
        self.assertEqual(tidy.category_of(Path("a.unknownext")), tidy.OTHER)

    def test_custom_category_added(self):
        self.use_config(
            "[categories]\n"
            "设计稿 = ['.fig', '.sketch']\n"
            "日志 = ['.log']\n"
        )
        notice = tidy.prepare_rules()
        self.assertIn("自定义 2 类", notice)
        self.assertEqual(tidy.category_of(Path("home.fig")), "设计稿")
        self.assertEqual(tidy.category_of(Path("home.SKETCH")), "设计稿")
        self.assertEqual(tidy.category_of(Path("app.log")), "日志")
        # 内置规则仍然在
        self.assertEqual(tidy.category_of(Path("a.png")), "图片")

    def test_custom_overrides_builtin_by_extension(self):
        self.use_config("[categories]\n设计稿 = ['.png']\n")
        tidy.prepare_rules()
        self.assertEqual(tidy.category_of(Path("ui.png")), "设计稿")
        # 同一分类里的其他扩展名不受影响
        self.assertEqual(tidy.category_of(Path("photo.jpg")), "图片")

    def test_same_name_category_merges(self):
        self.use_config("[categories]\n图片 = ['.raw']\n")
        tidy.prepare_rules()
        self.assertEqual(tidy.category_of(Path("photo.png")), "图片")
        self.assertEqual(tidy.category_of(Path("photo.raw")), "图片")
        self.assertEqual(tidy.CATEGORY_ORIGIN["图片"], "内置+自定义")

    def test_extension_without_dot_is_normalized(self):
        self.use_config("[categories]\n设计稿 = ['fig']\n")
        tidy.prepare_rules()
        self.assertEqual(tidy.category_of(Path("a.fig")), "设计稿")

    def test_broken_config_falls_back(self):
        self.use_config("[categories\n这个不是合法的 toml = = =\n")
        tidy.prepare_rules()  # 不应抛异常，也不能让规则为空
        self.assertEqual(tidy.category_of(Path("a.png")), "图片")
        self.assertIsNone(tidy.CONFIG_PATH)

    def test_fallback_parser_handles_multiline_array(self):
        text = (
            "# 注释行\n"
            "[categories]\n"
            "设计稿 = [\n"
            "  '.fig',   # 行尾注释\n"
            "  '.sketch',\n"
            "]\n"
            "日志 = '.log'\n"
        )
        data = tidy._parse_categories_fallback(text)
        self.assertEqual(data["categories"]["设计稿"], [".fig", ".sketch"])
        self.assertEqual(data["categories"]["日志"], [".log"])

    def test_fallback_parser_ignores_other_sections(self):
        text = "[other]\nfoo = ['.x']\n[categories]\n设计稿 = ['.fig']\n"
        data = tidy._parse_categories_fallback(text)
        self.assertEqual(list(data["categories"]), ["设计稿"])

    def test_rules_command_lists_sources(self):
        self.use_config("[categories]\n设计稿 = ['.fig']\n")
        out = subprocess.run(
            [sys.executable, str(HERE / "tidy.py"), "rules"],
            capture_output=True, text=True, encoding="utf-8", cwd=str(HERE),
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("设计稿", out.stdout)
        self.assertIn("自定义", out.stdout)
        self.assertIn("内置", out.stdout)


class DupCsvTest(unittest.TestCase):
    """CSV 导出：列结构、BOM、keep/duplicate 标记、无重复时的空表。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make_duplicates(self) -> Path:
        write(self.root / "a.txt", "same content")
        write(self.root / "b.txt", "same content")
        write(self.root / "sub" / "c.txt", "same content")
        write(self.root / "unique.txt", "only one")
        return self.root

    def test_csv_columns_and_flags(self):
        root = self.make_duplicates()
        out = root / "report" / "dups.csv"
        code = tidy.main.__wrapped__ if hasattr(tidy.main, "__wrapped__") else None
        self.assertIsNone(code)

        with mock.patch.object(sys, "argv", ["tidy.py", "dup", str(root), "--csv", str(out)]):
            self.assertEqual(tidy.main(), 0)

        self.assertTrue(out.is_file())
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "CSV 必须带 BOM，Excel 才不乱码")

        with out.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["组号", "状态", "文件路径", "大小(字节)", "哈希"])
        self.assertEqual(len(rows), 4)  # 表头 + 3 个同内容文件

        body = rows[1:]
        self.assertEqual({r[0] for r in body}, {"1"})
        self.assertEqual(sum(1 for r in body if r[1] == "keep"), 1)
        self.assertEqual(sum(1 for r in body if r[1] == "duplicate"), 2)
        self.assertEqual(body[0][1], "keep", "组内第一个必须是 keep")
        self.assertEqual({r[4] for r in body}.__len__(), 1, "同组哈希应一致")
        self.assertTrue(all(Path(r[2]).is_absolute() for r in body))

    def test_no_duplicates_writes_header_only(self):
        write(self.root / "only.txt", "x")
        out = self.root / "dups.csv"
        with mock.patch.object(sys, "argv", ["tidy.py", "dup", str(self.root), "--csv", str(out)]):
            self.assertEqual(tidy.main(), 0)
        self.assertTrue(out.is_file())
        with out.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(len(rows), 1)

    def test_output_unchanged_without_csv(self):
        root = self.make_duplicates()
        with mock.patch.object(sys, "argv", ["tidy.py", "dup", str(root)]):
            self.assertEqual(tidy.main(), 0)
        self.assertFalse(any(p.suffix == ".csv" for p in root.rglob("*.csv")))


if __name__ == "__main__":
    unittest.main(verbosity=2)