# file-tidy

一个零依赖的命令行文件整理工具：把乱成一团的下载目录按类型归类，顺带找出重复文件。

只用 Python 标准库，无第三方依赖，单文件 `tidy.py`，拿到就能跑。

## 功能

| 命令 | 作用 |
| --- | --- |
| `scan` | 按类型统计目录，给出数量与占用空间 |
| `organize` | 按类型把文件移动进分类子文件夹，默认只预览 |
| `dup` | 用内容哈希查找重复文件，报告可释放空间 |

七个内置分类：图片、文档、视频、音频、压缩包、代码、安装包，其余归入「其他」。

## 快速开始

```bash
# 下载或克隆本仓库后直接运行，无需 pip install
python tidy.py scan     ~/Downloads
python tidy.py organize ~/Downloads           # 预览，不动文件
python tidy.py organize ~/Downloads --apply   # 确认后真正移动
python tidy.py dup      ~/Downloads
```

要求 Python 3.8 及以上。

## 实际效果

`scan` 输出（自动按显示宽度对齐，中文不会错位）：

```
目录：C:\Users\29872\Downloads
文件总数：8    合计：51 B

分类          数量          占用
--------------------------------
文档             3          17 B
图片             2          14 B
其他             1           9 B
代码             1           6 B
压缩包           1           5 B
```

`organize` 预览：

```
目录：C:\Users\29872\Downloads    模式：预览（不会改动任何文件）

  a.jpg  ->  图片/a.jpg
  app.py  ->  代码/app.py
  report.pdf  ->  文档/report.pdf
  notes.xyz  ->  其他/notes.xyz

预览结束，共 4 个文件待整理。确认无误后加 --apply 真正执行。
```

`dup` 查重：

```
重复 × 2    单个 7 B
    C:\Users\29872\Downloads\a.jpg
    C:\Users\29872\Downloads\b.png

共 1 组重复，可释放约 7 B。
本命令只做检测，不会删除任何文件。
```

## 设计要点

**默认只预览，`--apply` 才动手。** 涉及批量移动文件的工具，预览和执行的界限必须清楚，误操作代价太高。

**重名自动改名，永不覆盖。** 目标目录已有同名文件时，会存成 `cat (1).jpg`，两个文件都保留。

**只处理顶层文件。** 遍历时不进子目录、跳过隐藏文件，避免碰到 `node_modules`、`.git` 这类目录内部的东西。整理完再跑一次会提示「没有需要整理的文件」，可重复执行。

**查重先比大小再算哈希。** 大小不同的文件不可能相同，先用文件大小粗筛，只对候选文件计算 SHA-256，能省掉绝大部分磁盘读取。哈希分块计算，大文件不会一次性读进内存。

**表格按显示宽度对齐。** 中文在终端占两格，直接用 `len()` 算宽度会错位，所以用 `unicodedata.east_asian_width` 判断全角字符。

## 项目结构

```
file-tidy/
├── tidy.py        # 全部实现，约 230 行
├── README.md      # 本文件
└── .gitignore
```

## 可以继续扩展的方向

- 加 `--dry-run` 报告导出为 CSV
- 支持配置文件自定义分类规则
- 加 `undo` 子命令，记录移动日志以便回滚
- 增加文件修改时间归档模式（按年/月建文件夹）

## License

MIT