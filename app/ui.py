# -*- coding: utf-8 -*-
"""界面层：左边一排工具、右边一块操作区。

为什么界面只做「收参数 → 调 pdf_engine → 显示结果」三件事：
    功能逻辑全在 pdf_engine 里，界面一坏功能还在（测试也能直接调），
    以后加一个工具只用在 TOOLS 列表里多写一条，不用改窗口骨架。
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import traceback
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from app import config
from app.core import pdf_engine as eng


# ============================================================
# 小部件：一行「标签 + 输入框」
# ============================================================
class Field:
    """一行业务参数：标签、是否只读、是否是下拉。"""

    def __init__(self, key: str, label: str, default: str = "", kind: str = "entry",
                 options=None, hint: str = ""):
        self.key = key          # 取值用的键名，结果存在 self.values[key]
        self.label = label
        self.default = default
        self.kind = kind        # entry / combo
        self.options = options or []
        self.hint = hint        # 灰色小字，写明「不填会怎样」
        self.var = None         # 建好界面后回填 tk 变量
        self.widget = None


# ============================================================
# 工具页的通用骨架
# ============================================================
class ToolPage(ttk.Frame):
    """一个工具的操作页：说明 + 选文件 + 参数 + 开始按钮 + 日志。"""

    def __init__(self, parent, tool: dict, app):
        super().__init__(parent)
        self.tool = tool
        self.app = app
        # 每个工具都有一份自己的参数变量
        self.fields: dict[str, Field] = {}
        self._build()

    # -------- 建界面 --------
    def _build(self):
        pad = {"padx": 16, "pady": (0, 8)}

        # 标题行
        head = ttk.Frame(self)
        head.pack(fill="x", **pad)
        ttk.Label(head, text=self.tool["title"], style="H1.TLabel").pack(anchor="w")
        ttk.Label(head, text=self.tool["desc"], style="Note.TLabel",
                  wraplength=760, justify="left").pack(anchor="w", pady=(4, 0))

        # 选文件区：merge / images 允许多选，其余单选
        pick = ttk.Frame(self)
        pick.pack(fill="x", **pad)
        self.file_var = tk.StringVar()
        ttk.Label(pick, text=self.tool["file_label"], style="Field.TLabel").pack(anchor="w")
        row = ttk.Frame(pick)
        row.pack(fill="x", pady=(4, 0))
        self.file_entry = ttk.Entry(row, textvariable=self.file_var, state="readonly")
        self.file_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="选择…", command=self._choose).pack(side="left", padx=(8, 0))
        if self.tool.get("multi"):
            # 多选时显示成「3 个文件」更短，点一下能看全部
            ttk.Button(row, text="清空", command=self._clear).pack(side="left", padx=(8, 0))

        # 参数区
        if self.tool.get("fields"):
            box = ttk.LabelFrame(self, text="参数", padding=(12, 8))
            box.pack(fill="x", **pad)
            for i, f in enumerate(self.tool["fields"]):
                self.fields[f.key] = f
                lbl = ttk.Label(box, text=f.label, style="Field.TLabel", width=16)
                lbl.grid(row=i, column=0, sticky="w", pady=4)
                f.var = tk.StringVar(value=f.default)
                if f.kind == "combo":
                    w = ttk.Combobox(box, textvariable=f.var, values=f.options,
                                     state="readonly", width=26)
                else:
                    w = ttk.Entry(box, textvariable=f.var, width=28)
                w.grid(row=i, column=1, sticky="w", pady=4, padx=(0, 12))
                f.widget = w
                if f.hint:
                    ttk.Label(box, text=f.hint, style="Hint.TLabel").grid(
                        row=i, column=2, sticky="w")
            # 输入框回车就执行，符合「点了就完」的直觉
            for f in self.tool["fields"]:
                if f.widget is not None:
                    f.widget.bind("<Return>", lambda e: self.run())

        # 执行区
        act = ttk.Frame(self)
        act.pack(fill="x", padx=16, pady=(4, 8))
        self.run_btn = ttk.Button(act, text="开始处理", style="Accent.TButton",
                                  command=self.run)
        self.run_btn.pack(side="left")
        self.open_btn = ttk.Button(act, text="打开结果所在文件夹", state="disabled",
                                   command=self._open_out)
        self.open_btn.pack(side="left", padx=(10, 0))

        # 结果区（日志）
        self.log = tk.Text(self, height=10, wrap="word", relief="flat",
                           bg=config.COLOR_LOG_BG, fg=config.COLOR_TEXT,
                           font=(config.UI_FONT, 9), padx=10, pady=8)
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        self.log.configure(state="disabled")
        # 上一次输出的路径，给「打开文件夹」用
        self.last_out = None

    # -------- 选文件 --------
    def _choose(self):
        """弹出系统文件选择框；选完把路径显示在只读框里。"""
        if self.tool["file_kind"] == "dir":
            # 少数工具要选文件夹（比如「批量转图片到某个目录」），暂未用到
            p = filedialog.askdirectory(title=self.tool["file_label"])
            if p:
                self.file_var.set(p)
            return
        ft = self.tool.get("filetypes", [("PDF 文件", "*.pdf")])
        if self.tool.get("multi"):
            paths = filedialog.askopenfilenames(title=self.tool["file_label"], filetypes=ft)
            if paths:
                self.file_var.set("|".join(paths))
                self._write_log(f"已选 {len(paths)} 个文件", "ok")
            return
        p = filedialog.askopenfilename(title=self.tool["file_label"], filetypes=ft)
        if p:
            self.file_var.set(p)
            # 选完立刻显示页数/大小，用户不用瞎猜选没选对
            try:
                info = eng.pdf_info(p) if self.tool.get("is_pdf", True) else None
                if info:
                    self._write_log(f"{os.path.basename(p)}：共 {info['pages']} 页，"
                                    f"{info['size_text']}")
            except Exception as e:  # noqa: BLE001  # 选到坏文件不该挡着选
                self._write_log(str(e), "err")

    def _clear(self):
        self.file_var.set("")

    # -------- 取值 --------
    def _inputs(self) -> dict:
        """把界面上的值收成一个 dict，交给 tool['action']。"""
        d = {f.key: (f.var.get() if f.var is not None else f.default)
             for f in self.tool.get("fields", [])}
        raw = self.file_var.get()
        if self.tool.get("multi"):
            d["files"] = [x for x in raw.split("|") if x] if raw else []
        else:
            d["file"] = raw
        return d

    # -------- 执行 --------
    def run(self):
        """点「开始处理」：先做界面层的基本校验，再开线程跑。"""
        if self.run_btn["state"] == "disabled":
            # 正在跑时再点一下不排队，防止同一份文件被处理两次
            return
        vals = self._inputs()
        # 没选文件就直接提示，不用抛异常
        if self.tool.get("multi"):
            if not vals["files"]:
                messagebox.showinfo("还没选文件", self.tool["file_label"])
                return
        elif not vals["file"]:
            messagebox.showinfo("还没选文件", self.tool["file_label"])
            return
        # 参数按工具自己定义的转换函数转成数字/浮点，转不了就提示
        try:
            for key, conv in self.tool.get("convert", {}).items():
                vals[key] = conv(vals[key])
        except Exception:
            messagebox.showinfo("参数不对", "请检查输入的是不是数字")
            return

        self.run_btn.configure(state="disabled")
        self._write_log("开始处理…")
        # 用线程跑，大文件处理时界面不会「未响应」卡死
        threading.Thread(target=self._worker, args=(vals,), daemon=True).start()

    def _worker(self, vals):
        """后台线程：真正干活，把结果/错误放进队列交给界面线程。"""
        try:
            outs = self.tool["action"](vals, self)
            self.app.q.put(("done", self, outs))
        except eng.PdfToolError as e:
            # 业务错误：message 本来就是人话，直接显示
            self.app.q.put(("fail", self, str(e)))
        except Exception:  # noqa: BLE001  # 意料之外的错：把堆栈写进日志便于排查
            self.app.q.put(("crash", self, traceback.format_exc()))

    # -------- 结果 --------
    def finish(self, kind, payload):
        """界面线程收到结果后：恢复按钮、打印日志、开启「打开文件夹」。"""
        self.run_btn.configure(state="normal")
        if kind == "done":
            outs = payload or []
            if isinstance(outs, (str, os.PathLike)):
                outs = [outs]
            self.last_out = str(outs[0]) if outs else None
            for o in outs:
                self._write_log(f"完成：{o}", "ok")
            if self.last_out:
                self.open_btn.configure(state="normal")
        elif kind == "fail":
            self._write_log(f"没做成：{payload}", "err")
        else:
            self._write_log("出错了（下面这段可发给开发者看）：", "err")
            self._write_log(payload, "err")

    def _open_out(self):
        """在资源管理器里打开结果所在目录，并选中那个文件。"""
        if not self.last_out:
            return
        try:
            # /select 会打开文件夹并把文件高亮，比单纯打开文件夹更好找
            os.system(f'explorer /select,"{self.last_out}"')
        except Exception:  # noqa: BLE001  # 打不开文件夹不算错误，静默即可
            pass

    def _write_log(self, text: str, kind: str = ""):
        """往日志框追加一行；kind=ok/err 只改颜色。"""
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        if kind == "ok":
            self.log.tag_add("ok", "end-2l", "end-1c")
            self.log.tag_config("ok", foreground=config.COLOR_OK)
        elif kind == "err":
            self.log.tag_add("err", "end-2l", "end-1c")
            self.log.tag_config("err", foreground=config.COLOR_ERR)
        self.log.see("end")
        self.log.configure(state="disabled")


# ============================================================
# 各工具「点完按钮之后干什么」
# ============================================================
def act_merge(v, page):
    """合并：按顺序合到一个文件，放在第一个文件旁边。"""
    files = v["files"]
    out = eng.make_output_path(files[0], "_合并")
    return [eng.merge_pdfs(files, out)]


def act_split(v, page):
    """拆分：按页码段切成多个文件，放在原文件旁边。"""
    src = v["file"]
    out_dir = os.path.dirname(src) or "."
    return eng.split_pdf(src, out_dir, v["pages"])


def act_extract(v, page):
    """提取：只留选中的页。"""
    out = eng.make_output_path(v["file"], "_提取")
    return [eng.extract_pages(v["file"], out, v["pages"])]


def act_delete(v, page):
    """删页：去掉选中的页。"""
    out = eng.make_output_path(v["file"], "_删页")
    return [eng.delete_pages(v["file"], out, v["pages"])]


def act_rotate(v, page):
    """旋转：按角度转，旋转完另存。"""
    out = eng.make_output_path(v["file"], "_旋转")
    angle = int(v["angle"].replace("°", ""))
    return [eng.rotate_pages(v["file"], out, angle, v.get("pages", ""))]


def act_compress(v, page):
    """压缩：按档位压，另存。"""
    out = eng.make_output_path(v["file"], "_压缩")
    return [eng.compress_pdf(v["file"], out, v["level"])]


def act_watermark(v, page):
    """加水印。"""
    out = eng.make_output_path(v["file"], "_水印")
    return [eng.add_watermark(v["file"], out, v["text"],
                              int(v["size"]), float(v["opacity"]),
                              int(v["angle"]), v["color"], v.get("pages", ""))]


def act_pagenum(v, page):
    """加页码。"""
    out = eng.make_output_path(v["file"], "_页码")
    return [eng.add_page_numbers(v["file"], out, v["template"],
                                  int(v["size"]), int(v["start"]))]


def act_to_images(v, page):
    """PDF 转图片：每页一张 png，放在原文件旁边的同名文件夹里。"""
    src = v["file"]
    out_dir = os.path.join(os.path.dirname(src) or ".",
                           os.path.splitext(os.path.basename(src))[0] + "_图片")
    os.makedirs(out_dir, exist_ok=True)
    fmt = "jpg" if v["format"] == "JPG" else "png"
    return eng.pdf_to_images(src, out_dir, int(v["dpi"]), fmt, v.get("pages", ""))


def act_images_to_pdf(v, page):
    """图片转 PDF。"""
    out = eng.make_output_path(v["files"][0], "_图片转PDF")
    return [eng.images_to_pdf(v["files"], out)]


def act_encrypt(v, page):
    """加密：设打开密码。"""
    out = eng.make_output_path(v["file"], "_加密")
    return [eng.encrypt_pdf(v["file"], out, v["password"])]


def act_decrypt(v, page):
    """解密：输对密码后另存一份无密码的。"""
    out = eng.make_output_path(v["file"], "_解密")
    return [eng.decrypt_pdf(v["file"], out, v["password"])]


def act_to_text(v, page):
    """提取文字。"""
    out = eng.make_output_path(v["file"], "_文字", ".txt")
    return [eng.pdf_to_text(v["file"], out, v.get("pages", ""))]


def act_to_docx(v, page):
    """转 Word。"""
    out = eng.make_output_path(v["file"], "_转Word", ".docx")
    return [eng.pdf_to_docx(v["file"], out, v.get("pages", ""))]


# ============================================================
# 工具清单：加新工具只改这里
# ============================================================
def build_tools() -> list:
    """所有可用工具。界面上的顺序 = 这个列表的顺序。"""
    return [
        {
            "key": "merge", "title": "合并 PDF",
            "desc": "几个 PDF 合成一个，顺序按你选的来。",
            "file_label": "选要合并的 PDF（可多选）", "multi": True,
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [],
            "action": act_merge,
        },
        {
            "key": "split", "title": "拆分 PDF",
            "desc": "按页切成多个文件。页码写法：1-3,4-6（逗号隔开 = 每个文件一份）。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("pages", "怎么切", "1-3,4-6",
                             hint="留空 = 每页拆成一个文件")],
            "action": act_split,
        },
        {
            "key": "extract", "title": "提取指定页",
            "desc": "只留你要的那几页，另存一份新文件。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("pages", "要哪几页", "1-3", hint="例如：1-3,5,8-")],
            "action": act_extract,
        },
        {
            "key": "delete", "title": "删除指定页",
            "desc": "把不要的页删掉，剩下的另存一份。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("pages", "删哪几页", "1", hint="例如：2,5-7")],
            "action": act_delete,
        },
        {
            "key": "rotate", "title": "旋转页面",
            "desc": "整份或其中几页转 90/180/270 度。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [
                Field("angle", "转多少度", "90°", kind="combo", options=config.ROTATE_ANGLES),
                Field("pages", "转哪几页", "", hint="留空 = 整份都转"),
            ],
            "action": act_rotate,
        },
        {
            "key": "compress", "title": "压缩 PDF",
            "desc": "把图片压小，文字不动。适合微信/邮件发不出去的大文件。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("level", "压缩力度", config.DEFAULT_COMPRESS_LEVEL,
                             kind="combo", options=list(config.COMPRESS_LEVELS.keys()))],
            "action": act_compress,
        },
        {
            "key": "watermark", "title": "加水印",
            "desc": "每页居中盖一行斜着的字，比如「内部资料 请勿外传」。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [
                Field("text", "水印文字", config.DEFAULT_WATERMARK_TEXT),
                Field("size", "字号", str(config.DEFAULT_WATERMARK_SIZE)),
                Field("opacity", "透明度", str(config.DEFAULT_WATERMARK_OPACITY),
                      hint="0~1，越小越淡"),
                Field("angle", "倾斜角度", str(config.DEFAULT_WATERMARK_ANGLE)),
                Field("color", "颜色", "灰色", kind="combo",
                      options=list(config.WATERMARK_COLORS.keys())),
                Field("pages", "哪几页", "", hint="留空 = 每页都有"),
            ],
            "action": act_watermark,
            "convert": {"size": int, "opacity": float, "angle": int},
        },
        {
            "key": "pagenum", "title": "加页码",
            "desc": "每页底部居中加页码，{n} 是当前页，{total} 是总页数。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [
                Field("template", "页码文字", config.DEFAULT_PAGENUM_TEMPLATE),
                Field("size", "字号", str(config.DEFAULT_PAGENUM_SIZE)),
                Field("start", "从几开始", str(config.DEFAULT_PAGENUM_START)),
            ],
            "action": act_pagenum,
            "convert": {"size": int, "start": int},
        },
        {
            "key": "to_images", "title": "PDF 转图片",
            "desc": "每页导出一张图片，放在原文件旁边的同名文件夹里。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [
                Field("dpi", "清晰度 (dpi)", str(config.DEFAULT_IMAGE_DPI),
                      hint="商品详情图 150，印刷 300"),
                Field("format", "格式", "PNG", kind="combo", options=["PNG", "JPG"]),
                Field("pages", "哪几页", "", hint="留空 = 全部页"),
            ],
            "action": act_to_images,
            "convert": {"dpi": int},
        },
        {
            "key": "images_to_pdf", "title": "图片转 PDF",
            "desc": "多张图片合成一个 PDF，一张一页，自动缩放居中不裁图。",
            "file_label": "选图片（可多选）", "multi": True, "is_pdf": False,
            "filetypes": [("图片", "*.png;*.jpg;*.jpeg;*.bmp;*.webp;*.tif;*.tiff")],
            "fields": [],
            "action": act_images_to_pdf,
        },
        {
            "key": "encrypt", "title": "加密 PDF",
            "desc": "给 PDF 设一个打开密码（AES-256）。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("password", "打开密码", "", hint="至少 4 位")],
            "action": act_encrypt,
        },
        {
            "key": "decrypt", "title": "解密 PDF",
            "desc": "输入密码，另存一份不带密码的。",
            "file_label": "选一个带密码的 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("password", "密码", "")],
            "action": act_decrypt,
        },
        {
            "key": "to_text", "title": "提取文字",
            "desc": "把 PDF 里的文字导出成 txt（扫描件没有文字层，抽不出来）。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("pages", "哪几页", "", hint="留空 = 全部页")],
            "action": act_to_text,
        },
        {
            "key": "to_docx", "title": "PDF 转 Word",
            "desc": "把文字导出成可编辑的 Word（只带文字，不带原排版和图片）。",
            "file_label": "选一个 PDF",
            "filetypes": [("PDF 文件", "*.pdf")],
            "fields": [Field("pages", "哪几页", "", hint="留空 = 全部页")],
            "action": act_to_docx,
        },
    ]


# ============================================================
# 主窗口
# ============================================================
class App(tk.Tk):
    """主窗口：左边工具导航，右边当前工具页，底部状态栏。"""

    def __init__(self):
        super().__init__()
        self.title(f"{config.APP_NAME} {config.APP_VERSION}")
        self.geometry("{}x{}".format(*config.WINDOW_SIZE))
        self.minsize(*config.WINDOW_MIN_SIZE)
        self.configure(bg=config.COLOR_WINDOW)
        # 界面线程与工作线程之间传结果的队列（tk 控件不能跨线程改）
        self.q: queue.Queue = queue.Queue()

        self._style()
        self._build()
        # 每 100ms 看一下有没有后台结果回来
        self.after(100, self._poll)

    # -------- 样式 --------
    def _style(self):
        """统一样式：字体、颜色只在这里定一次，别处不再写魔法值。"""
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TFrame", background=config.COLOR_WINDOW)
        s.configure("Panel.TFrame", background=config.COLOR_PANEL)
        s.configure("TLabel", background=config.COLOR_WINDOW,
                    foreground=config.COLOR_TEXT, font=(config.UI_FONT, config.UI_FONT_SIZE))
        s.configure("H1.TLabel", font=(config.UI_FONT, 16, "bold"), background=config.COLOR_WINDOW)
        s.configure("Note.TLabel", foreground=config.COLOR_MUTED,
                    font=(config.UI_FONT, 9), background=config.COLOR_WINDOW)
        s.configure("Hint.TLabel", foreground=config.COLOR_MUTED,
                    font=(config.UI_FONT, 9), background=config.COLOR_WINDOW)
        s.configure("Field.TLabel", font=(config.UI_FONT, 10), background=config.COLOR_WINDOW)
        s.configure("Title.TLabel", font=(config.UI_FONT, 18, "bold"), background=config.COLOR_WINDOW)
        s.configure("Tag.TLabel", font=(config.UI_FONT, 9), foreground=config.COLOR_MUTED,
                    background=config.COLOR_WINDOW)
        s.configure("Accent.TButton", font=(config.UI_FONT, 10, "bold"))
        s.configure("TButton", font=(config.UI_FONT, 10))
        s.configure("Nav.TButton", font=(config.UI_FONT, 10), anchor="w", width=18)
        s.configure("TLabelframe", background=config.COLOR_WINDOW, relief="flat")
        s.configure("TLabelframe.Label", background=config.COLOR_WINDOW,
                    foreground=config.COLOR_MUTED, font=(config.UI_FONT, 9))

    # -------- 布局 --------
    def _build(self):
        # 顶部标题条
        top = ttk.Frame(self)
        top.pack(fill="x", padx=18, pady=(14, 8))
        ttk.Label(top, text=config.APP_NAME, style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="  " + config.TAGLINE, style="Tag.TLabel").pack(side="left")
        ttk.Label(top, text=f"v{config.APP_VERSION}", style="Tag.TLabel").pack(side="right")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        # 左边：工具导航
        left = ttk.Frame(body, width=190)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="工具", style="Note.TLabel").pack(anchor="w", pady=(0, 6))
        self.nav_buttons = {}
        for t in build_tools():
            b = ttk.Button(left, text=t["title"], style="Nav.TButton",
                           command=lambda k=t["key"]: self.show_tool(k))
            b.pack(fill="x", pady=1)
            self.nav_buttons[t["key"]] = b

        # 右边：当前工具页（用容器盛，切换时隐藏旧的）
        self.right = ttk.Frame(body)
        self.right.pack(side="left", fill="both", expand=True, padx=(20, 0))
        self.pages: dict[str, ToolPage] = {}
        for t in build_tools():
            page = ToolPage(self.right, t, self)
            page.place(x=0, y=0, relwidth=1, relheight=1)
            page.lower()          # 先全部压在下面，切到谁再抬起来
            self.pages[t["key"]] = page

        # 默认打开第一个工具
        self.show_tool("merge")

    def show_tool(self, key: str):
        """切到某个工具页：把它的整块抬到最上面。"""
        self.pages[key].lift()
        # 导航上把当前工具标成「正在用」，用户一眼知道在哪
        for k, b in self.nav_buttons.items():
            b.configure(text=("›  " if k == key else "    ") + self._title_of(k))

    def _title_of(self, key: str) -> str:
        for t in build_tools():
            if t["key"] == key:
                return t["title"]
        return key

    # -------- 结果轮询 --------
    def _poll(self):
        """把后台线程的结果搬到界面线程来更新控件（tk 只有主线程能改）。"""
        try:
            while True:
                kind, page, payload = self.q.get_nowait()
                page.finish(kind, payload)
        except queue.Empty:
            pass
        self.after(100, self._poll)


def main():
    """程序入口：起窗口。"""
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
