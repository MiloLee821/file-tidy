#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tidy.py —— 命令行文件整理工具（仅用标准库，无需安装任何依赖）

四个子命令：
    scan      按文件类型统计某个目录
    organize  按类型把文件归类到子文件夹（默认只预览，加 --apply 才真正移动）
    undo      按移动日志把上一次整理回滚（默认只预览，加 --apply 才真正移动）
    dup       用内容哈希找出重复文件

用法示例：
    python tidy.py scan     D:\\Downloads
    python tidy.py organize D:\\Downloads
    python tidy.py organize D:\\Downloads --apply
    python tidy.py undo     D:\\Downloads --apply
    python tidy.py dup      D:\\Downloads
    python tidy.py dup      D:\\Downloads --csv 重复清单.csv
"""

import argparse
import csv
import hashlib
import json
import shutil
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# 移动日志文件名，写在被整理的目录里，记录"谁被移到了哪里"
LOG_NAME = ".tidy.log"

# 扩展名 -> 分类名。新增类型只要往对应集合里加扩展名即可。
CATEGORIES = {
    "图片": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".heic", ".ico"},
    "文档": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
             ".txt", ".md", ".csv", ".epub"},
    "视频": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"},
    "音频": {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg"},
    "压缩包": {".zip", ".rar", ".7z", ".tar", ".gz", ".xz"},
    "代码": {".py", ".js", ".ts", ".java", ".go", ".c", ".cpp", ".h",
             ".html", ".css", ".json", ".yml", ".yaml", ".sh", ".sql"},
    "安装包": {".exe", ".msi", ".apk", ".dmg", ".deb"},
}
OTHER = "其他"


def category_of(path: Path) -> str:
    """根据扩展名返回分类名，未收录的归到“其他”。"""
    suffix = path.suffix.lower()
    for name, suffixes in CATEGORIES.items():
        if suffix in suffixes:
            return name
    return OTHER


def pad(text: str, width: int, align: str = "left") -> str:
    """按终端显示宽度补空格。中文占两格，用 len() 直接算会导致表格错位。"""
    display = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    gap = max(width - display, 0)
    return text + " " * gap if align == "left" else " " * gap + text


def human_size(num: int) -> str:
    """把字节数转换成便于阅读的单位。"""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{num:.1f} {unit}" if unit != "B" else f"{num} B"
        num /= 1024
    return f"{num:.1f} TB"


def iter_files(root: Path):
    """只遍历顶层普通文件，跳过隐藏文件，避免误动子目录里的东西。"""
    for item in sorted(root.iterdir()):
        if item.is_file() and not item.name.startswith("."):
            yield item


def file_digest(path: Path, chunk: int = 1 << 20) -> str:
    """分块读取计算 SHA-256，大文件也不会一次性吃满内存。"""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def cmd_scan(args) -> int:
    root = Path(args.path).expanduser()
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 1

    counter = defaultdict(int)
    sizes = defaultdict(int)
    total = 0
    for f in iter_files(root):
        cat = category_of(f)
        size = f.stat().st_size
        counter[cat] += 1
        sizes[cat] += size
        total += size

    if not counter:
        print("目录里没有可统计的文件。")
        return 0

    print(f"目录：{root}")
    print(f"文件总数：{sum(counter.values())}    合计：{human_size(total)}\n")
    print(f"{pad('分类', 10)}{pad('数量', 8, 'right')}{pad('占用', 14, 'right')}")
    print("-" * 32)
    for cat, cnt in sorted(counter.items(), key=lambda kv: sizes[kv[0]], reverse=True):
        print(f"{pad(cat, 10)}{pad(str(cnt), 8, 'right')}{pad(human_size(sizes[cat]), 14, 'right')}")
    return 0


def cmd_organize(args) -> int:
    root = Path(args.path).expanduser()
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 1

    plan = []
    for f in iter_files(root):
        cat = category_of(f)
        target_dir = root / cat
        if f.parent == target_dir:  # 已经在正确的分类文件夹里，跳过
            continue
        plan.append((f, target_dir / f.name))

    if not plan:
        print("没有需要整理的文件。")
        return 0

    mode = "正式移动" if args.apply else "预览（不会改动任何文件）"
    print(f"目录：{root}    模式：{mode}\n")

    moved = 0
    records = []
    for src, dst in plan:
        if args.apply:
            dst.parent.mkdir(exist_ok=True)
            dst = unique_path(dst)  # 目标重名时自动加序号，绝不覆盖
            shutil.move(str(src), str(dst))
            # 记录相对路径，目录整体搬家后日志依然可用
            records.append({
                "time": datetime.now().isoformat(timespec="seconds"),
                "from": src.relative_to(root).as_posix(),
                "to": dst.relative_to(root).as_posix(),
            })
            moved += 1
        print(f"  {src.name}  ->  {dst.parent.name}/{dst.name}")

    if args.apply:
        append_log(root, records)
        print(f"\n完成，共移动 {moved} 个文件。想反悔可以执行 undo。")
    else:
        print(f"\n预览结束，共 {len(plan)} 个文件待整理。确认无误后加 --apply 真正执行。")
    return 0


def append_log(root: Path, records: list) -> None:
    """把这一轮的移动记录追加进日志。

    用 JSON Lines（一行一条）而不是一个大 JSON 数组：
    追加时不用读全文再整体回写，日志被写到一半中断也只坏最后一行。
    """
    if not records:
        return
    with (root / LOG_NAME).open("a", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_log(root: Path) -> list:
    """读取日志；单行损坏只跳过那一行，不让整份日志作废。"""
    log = root / LOG_NAME
    if not log.is_file():
        return []
    records = []
    for line in log.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def cmd_undo(args) -> int:
    """按日志倒序把文件移回原位。

    倒序是必须的：同日多次整理可能把同一个文件移动过两次，
    正序回滚会让它停在中间位置。
    """
    root = Path(args.path).expanduser()
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 1

    records = read_log(root)
    if not records:
        print("没有可回滚的整理记录（找不到 .tidy.log）。")
        return 0

    mode = "正式回滚" if args.apply else "预览（不会改动任何文件）"
    print(f"目录：{root}    模式：{mode}\n")

    restored = 0
    skipped = 0
    for record in reversed(records):
        src = root / record["from"]
        dst = root / record["to"]

        if not dst.exists():
            print(f"  跳过 {record['to']}：文件已不在移动后的位置")
            skipped += 1
            continue
        if src.exists():
            print(f"  跳过 {record['from']}：原位置已被其他文件占用")
            skipped += 1
            continue

        if args.apply:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
            restored += 1
        print(f"  {record['to']}  ->  {record['from']}")

    if args.apply:
        (root / LOG_NAME).unlink(missing_ok=True)
        tail = f"，跳过 {skipped} 个" if skipped else ""
        print(f"\n完成，共回滚 {restored} 个文件{tail}。")
    else:
        print(f"\n预览结束，共 {len(records) - skipped} 个文件可回滚。确认后加 --apply 真正执行。")
    return 0


def unique_path(path: Path) -> Path:
    """如果目标已存在，就在文件名后追加 (1)、(2)……直到不冲突。"""
    if not path.exists():
        return path
    stem, suffix, n = path.stem, path.suffix, 1
    while True:
        candidate = path.with_name(f"{stem} ({n}){suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def cmd_dup(args) -> int:
    root = Path(args.path).expanduser()
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 1

    by_size = defaultdict(list)
    for f in root.rglob("*"):
        if f.is_file() and not f.name.startswith("."):
            by_size[f.stat().st_size].append(f)

    # 只有大小相同的文件才值得算哈希，能省掉大量无用的磁盘读取
    # 每组存成 (单个文件大小, 哈希, 文件列表)，导出 CSV 时直接复用
    groups = []
    for size, files in by_size.items():
        if len(files) < 2:
            continue
        by_hash = defaultdict(list)
        for f in files:
            by_hash[file_digest(f)].append(f)
        for digest, same in by_hash.items():
            if len(same) > 1:
                groups.append((size, digest, same))

    groups.sort(key=lambda g: g[0], reverse=True)

    if not groups:
        print("没有发现重复文件。")
        if args.csv:
            written = write_dup_csv(Path(args.csv).expanduser(), [])
            print(f"已导出空表头到 {written}")
        return 0

    wasted = 0
    for size, digest, same in groups:
        wasted += size * (len(same) - 1)
        print(f"\n重复 × {len(same)}    单个 {human_size(size)}")
        for f in same:
            print(f"    {f}")

    print(f"\n共 {len(groups)} 组重复，可释放约 {human_size(wasted)}。")
    print("本命令只做检测，不会删除任何文件。")

    if args.csv:
        written = write_dup_csv(Path(args.csv).expanduser(), groups)
        rows = sum(len(same) for _, _, same in groups)
        print(f"已导出 {len(groups)} 组 / {rows} 行到 {written}（每组第一个标 keep，其余标 duplicate）")
    return 0


def write_dup_csv(target: Path, groups: list) -> Path:
    """把查重结果写成 CSV。

    编码用 utf-8-sig：带 BOM，Excel 双击打开中文不会变乱码。
    组内第一个文件标 keep，其余标 duplicate，方便之后再按状态批量处理。
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["组号", "状态", "文件路径", "大小(字节)", "哈希"])
        for index, (size, digest, same) in enumerate(groups, start=1):
            for i, path in enumerate(same):
                writer.writerow([
                    index,
                    "keep" if i == 0 else "duplicate",
                    str(path.resolve()),
                    size,
                    digest,
                ])
    return target.resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tidy.py",
        description="命令行文件整理工具：统计、归类、查重",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="按类型统计目录")
    p_scan.add_argument("path", help="要统计的目录")
    p_scan.set_defaults(func=cmd_scan)

    p_org = sub.add_parser("organize", help="按类型归类文件")
    p_org.add_argument("path", help="要整理的目录")
    p_org.add_argument("--apply", action="store_true", help="真正执行移动，不加则只预览")
    p_org.set_defaults(func=cmd_organize)

    p_undo = sub.add_parser("undo", help="按日志回滚上一次整理")
    p_undo.add_argument("path", help="要回滚的目录")
    p_undo.add_argument("--apply", action="store_true", help="真正执行回滚，不加则只预览")
    p_undo.set_defaults(func=cmd_undo)

    p_dup = sub.add_parser("dup", help="查找重复文件")
    p_dup.add_argument("path", help="要检查的目录")
    p_dup.add_argument("--csv", metavar="文件", help="把结果导出成 CSV（Excel 可直接打开）")
    p_dup.set_defaults(func=cmd_dup)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())