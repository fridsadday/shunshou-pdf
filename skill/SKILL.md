---
name: shunshou-pdf
description: 顺手 PDF —— 本地 PDF 小工具（14 个功能）：合并/拆分/提取/删页/旋转/压缩/加水印/加页码/PDF转图片/图片转PDF/加密/解密/提取文字/转Word。全部本地处理、不上传、不登录。用户说「帮我合并这几个 PDF」「加水印」「压缩一下」「转成 Word」「转成图片」「加密码」这类请求时用。也支持网页端（python -m app.web）和桌面窗口（启动顺手PDF.bat）。
---

# 顺手 PDF：14 个 PDF 小工具，全本地

## 一句话

**给 PDF，点一下，出结果。** 不登录、不上传、不花钱。

## 什么时候用

- 「把这几份 PDF 合并成一个」
- 「给这份文件加水印：内部资料 请勿外传」
- 「这个 PDF 太大了，压一下」
- 「PDF 转 Word / 转图片 / 提取文字」
- 「帮我加密这个 PDF / 解密」
- 「把这个 PDF 的第 2-5 页单独拿出来」

## 怎么用（三个入口，功能完全一样）

### ① 命令行（AI 直接调这个最省事）

```bash
python "D:\deepseek工作区\shunshou-pdf\skill\scripts\pdf.py" list
python "D:\deepseek工作区\shunshou-pdf\skill\scripts\pdf.py" watermark 合同.pdf --text "内部资料 请勿外传" --size 52
python "D:\deepseek工作区\shunshou-pdf\skill\scripts\pdf.py" compress 合同.pdf --level "均衡（推荐）"
python "D:\deepseek工作区\shunshou-pdf\skill\scripts\pdf.py" merge a.pdf b.pdf c.pdf
```

### ② 网页端（录视频最好看）

```bash
cd D:\deepseek工作区\shunshou-pdf
python -m app.web            # 打开 http://127.0.0.1:8000
```

浏览器里：左边点工具 → 拖文件进去 → 点「开始处理」→ 下载结果。

### ③ 桌面窗口（双击就能用）

```
D:\deepseek工作区\shunshou-pdf\启动顺手PDF.bat
```

## 14 个工具一览

| key | 干什么 | 参数 |
|---|---|---|
| `merge` | 几个 PDF 合成一个 | 多选文件 |
| `split` | 按页切成多个文件 | `--pages 1-3,4-6` |
| `extract` | 只留选的页 | `--pages 1-3,5` |
| `delete` | 删掉选的页 | `--pages 2,5-7` |
| `rotate` | 转 90/180/270 | `--angle 90°` `--pages 1` |
| `compress` | 压图片，文字不动 | `--level 轻度/均衡/极限` |
| `watermark` | 每页居中斜着盖字 | `--text 内部资料` `--size 52` `--opacity 0.28` `--angle 45` `--color 灰色|红色|蓝色|黑色` |
| `pagenum` | 底部居中页码 | `--template "第 {n} 页 / 共 {total} 页"` |
| `to_images` | 每页导出一张图 | `--dpi 150` `--format PNG|JPG` |
| `images_to_pdf` | 多图合成 PDF，一图一页 | 多选文件 |
| `encrypt` | 设打开密码（AES-256） | `--password 1234` |
| `decrypt` | 输密码另存无密码版 | `--password ...` |
| `to_text` | 导出 txt | `--pages 1-3` |
| `to_docx` | 导出可编辑 Word | `--pages 1-3` |

**页码写法**：`1-3,5,8-`（逗号分隔，`8-` 表示到最后一页）。不填就是全部页。

## 输出在哪

**永远在源文件旁边**，名字带后缀，比如 `合同_水印.pdf`、`合同_压缩.pdf`。
重名自动加 `_2`。**绝不覆盖原文件。**
`to_images` 会在源文件旁建一个 `同名_图片` 文件夹。

## 三条要记住的

1. **扫描件抽不出字**：`to_text` / `to_docx` 遇到纯图片 PDF 会报「没有可提取的文字」——这不是 bug，是这份文件本来就没有文字层。
2. **PDF 转 Word 只带文字**：不带原排版、不带图片，出来的是干净可编辑的文字稿。
3. **网页端默认只监听本机**（127.0.0.1）；要让手机访问加 `--host 0.0.0.0`。

## 依赖（这台机器已装好）

| 库 | 用途 | 检查 |
|---|---|---|
| PyMuPDF | 读写 PDF | `python -c "import fitz"` |
| python-docx | 导出 Word | `python -c "import docx"` |
| Flask | 网页端 | `python -c "import flask"` |

## 项目在哪

`D:\deepseek工作区\shunshou-pdf`（也可用环境变量 `SHUNSHOU_PDF_HOME` 指过去）
