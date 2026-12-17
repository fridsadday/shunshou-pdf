# 顺手 PDF

把日常 PDF 杂活一件件做完的小工具。**本地处理、不上传、不登录、点一下就完。**

做它的起因很简单：市面上的 PDF 工具要开会员、要注册、要上传到别人服务器、还要装 Docker。
这些活其实就十来种，每种都是「选文件 → 点一下 → 拿结果」。

## 三个入口，同一套功能

| 入口 | 怎么开 | 适合 |
|---|---|---|
| **网页端** | `python -m app.web` → 打开 http://127.0.0.1:8000 | 录视频、拖拽、手机访问 |
| **桌面窗口** | 双击 `启动顺手PDF.bat` | 日常自己用，双击就开 |
| **命令行 / Skill** | `python -m app.cli <工具> <文件>` | 批量、脚本、AI 调用 |

三端读同一份工具清单（`app/tools.py`），所以不会「网页有、窗口没有」。

## 14 个工具

| 工具 | 做什么 |
|---|---|
| 合并 PDF | 几个合成一个，顺序按你选的来 |
| 拆分 PDF | 按页切成多个文件，`1-3,4-6` 这种写法 |
| 提取指定页 | 只留你要的页，另存 |
| 删除指定页 | 把不要的页删掉 |
| 旋转页面 | 整份或其中几页转 90 / 180 / 270 |
| 压缩 PDF | 把图片压小，文字不动 |
| 加水印 | 每页居中盖一行斜字，字号/透明度/角度/颜色可调 |
| 加页码 | 底部居中，`{n}` 当前页、`{total}` 总页数 |
| PDF 转图片 | 每页导出一张 png/jpg |
| 图片转 PDF | 多张图合成一个，一图一页，等比缩放居中 |
| 加密 PDF | 设打开密码（AES-256） |
| 解密 PDF | 输对密码，另存一份无密码的 |
| 提取文字 | 导出成 txt |
| PDF 转 Word | 导出可编辑的 .docx（只带文字，不带排版和图片） |

## 和别的 PDF 工具不一样的三处

1. **不登录、不联网**：打开就在本机跑，文件不出电脑。
2. **一键出结果，不问你「另存到哪」**：默认放在原文件旁边，名字带后缀，重名自动加 `_2`，**绝不覆盖原文件**。
3. **中文界面 + 中文水印**：水印直接写中文，用内置中文字体，不依赖另装字体。

## 怎么用

### 网页端

```bash
python -m app.web              # 只监听本机，别人访问不到
python -m app.web --host 0.0.0.0   # 想用手机连（注意同一局域网才通）
```

左边点工具 → 拖文件进去（或点一下选）→ 点「开始处理」→ 点「下载结果」。
结果多了会打成一个 zip。

### 桌面窗口

双击 `启动顺手PDF.bat`（自动用 pythonw，不弹黑框）。

### 命令行

```bash
python -m app.cli list
python -m app.cli watermark 合同.pdf --text "内部资料 请勿外传" --size 52
python -m app.cli compress 合同.pdf --level "均衡（推荐）"
python -m app.cli merge a.pdf b.pdf c.pdf
```

### Skill（给 AI 用）

`skill/SKILL.md` + `skill/scripts/pdf.py`。把 `skill/` 整个放进 agent 的 skills 目录即可；
或直接跑 `python skill/scripts/pdf.py list` 看全部命令。

## 依赖

```
pip install PyMuPDF python-docx flask
```

- `PyMuPDF`：读写 PDF（页面操作、图片重压、加密、渲染）
- `python-docx`：导出 Word
- `Flask`：网页端
- `tkinter`：桌面窗口，Python 自带

## 跑测试

```
python -m pytest tests -q
```

54 条：引擎功能 26 + 工具接线 15 + 窗口冒烟 3 + 网页端 10。

## 目录结构

```
main.py                桌面窗口入口（双击 bat 调它）
启动顺手PDF.bat          双击启动
app/config.py          界面外观 + 各工具默认值（所有数字都在这一处）
app/tools.py           工具清单 + 动作（网页/窗口/命令行三端共用）
app/ui.py              桌面窗口（只管收参数、显示结果）
app/web.py             网页端（Flask）
app/web_page.html      网页端页面（单页，无外部依赖）
app/cli.py             命令行
app/core/pdf_engine.py 真正的处理逻辑（不依赖界面，可单独测试）
skill/SKILL.md         给 AI 的技能说明书
skill/scripts/pdf.py   skill 的入口脚本
tests/                 自动化测试
screenshots/           界面截图
```
