# file-tidy

一个零依赖的命令行文件整理工具：把乱成一团的下载目录按类型归类，顺带找出重复文件。

只用 Python 标准库，无第三方依赖，单文件 `tidy.py`，拿到就能跑。

## 功能

| 命令 | 作用 |
| --- | --- |
| `scan` | 按类型统计目录，给出数量与占用空间 |
| `organize` | 按类型把文件移动进分类子文件夹，默认只预览 |
| `undo` | 按移动日志把上一次整理回滚，默认只预览 |
| `dup` | 用内容哈希查找重复文件，报告可释放空间，可导出 CSV |

七个内置分类：图片、文档、视频、音频、压缩包、代码、安装包，其余归入「其他」。

## 快速开始

```bash
# 下载或克隆本仓库后直接运行，无需 pip install
python tidy.py scan     ~/Downloads
python tidy.py organize ~/Downloads           # 预览，不动文件
python tidy.py organize ~/Downloads --apply   # 确认后真正移动
python tidy.py undo     ~/Downloads --apply   # 反悔了，一键移回原位
python tidy.py dup      ~/Downloads
python tidy.py dup      ~/Downloads --csv 重复清单.csv   # 顺便导出成表格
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

`undo` 回滚（整理完发现分错了，一条命令还原）：

```
目录：C:\Users\29872\Downloads    模式：正式回滚

  代码/d.py  ->  d.py
  文档/report.pdf  ->  report.pdf
  图片/a.jpg  ->  图片/a.jpg

完成，共回滚 3 个文件。
```

`dup` 查重：

```
重复 × 2    单个 7 B
    C:\Users\29872\Downloads\a.jpg
    C:\Users\29872\Downloads\b.png

共 1 组重复，可释放约 7 B。
本命令只做检测，不会删除任何文件。
```

`dup --csv` 导出（Excel 双击打开，中文不乱码）：

```
组号,状态,文件路径,大小(字节),哈希
1,keep,C:\Users\29872\Downloads\a.jpg,7,5e1940…8fad0
1,duplicate,C:\Users\29872\Downloads\b.png,7,5e1940…8fad0
```

每组第一个文件标 `keep`，其余标 `duplicate`，后续想批量删重复时按状态筛就行。不加 `--csv` 时输出与原来完全一致。

## 设计要点

**默认只预览，`--apply` 才动手。** 涉及批量移动文件的工具，预览和执行的界限必须清楚，误操作代价太高。

**重名自动改名，永不覆盖。** 目标目录已有同名文件时，会存成 `cat (1).jpg`，两个文件都保留。

**每次整理都留日志，出错能回滚。** `organize --apply` 会把「从哪移到哪」逐条追加到被整理目录下的 `.tidy.log`（JSON Lines，一行一条）。`undo` 读这份日志**倒序**移回原处——倒序是必须的：同一天整理两次可能让同一个文件移动过两回，正序回滚会让它停在中间位置。回滚时如果发现文件已被手动挪走、或原位置已被别的文件占用，会跳过并提示，绝不覆盖。日志读完即删除，重复执行 `undo` 会明确告诉你没有记录。

**只处理顶层文件。** 遍历时不进子目录、跳过隐藏文件，避免碰到 `node_modules`、`.git` 这类目录内部的东西。整理完再跑一次会提示「没有需要整理的文件」，可重复执行。

**查重先比大小再算哈希。** 大小不同的文件不可能相同，先用文件大小粗筛，只对候选文件计算 SHA-256，能省掉绝大部分磁盘读取。哈希分块计算，大文件不会一次性读进内存。

**导出的 CSV 带 BOM。** 用 `utf-8-sig` 而不是纯 `utf-8`，Excel 双击打开中文表头不会变成乱码；代价是非 Excel 程序读第一格时会看到 BOM，这是为「直接在 Windows 上双击」做的取舍。

**表格按显示宽度对齐。** 中文在终端占两格，直接用 `len()` 算宽度会错位，所以用 `unicodedata.east_asian_width` 判断全角字符。

## 项目结构

```
file-tidy/
├── tidy.py        # 全部实现，约 330 行
├── README.md      # 本文件
└── .gitignore
```

整理时会在目标目录生成 `.tidy.log`（移动日志），回滚成功后自动删除。它是运行时产物，已加入 `.gitignore`。

## 可以继续扩展的方向

- 支持配置文件自定义分类规则
- 增加文件修改时间归档模式（按年/月建文件夹）

## License

MIT