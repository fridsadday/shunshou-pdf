# -*- coding: utf-8 -*-
"""窗口界面：左边一排工具、右边一块操作区。

为什么界面只做「收参数 → 调 app.tools → 显示结果」三件事：
    工具清单和动作都在 app/tools.py，网页端和命令行读的是同一份；
    窗口只负责画出来、把值收回来 —— 界面坏了功能还在。
"""
from __future__ import annotations

import os
import queue
import threading
import traceback
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

from app import config
from app import tools as toolkit
from app.core import pdf_engine as eng


class ToolPage(ttk.Frame):
    """一个工具的操作页：说明 + 选文件 + 参数 + 开始按钮 + 日志。"""

    def __init__(self, parent, tool, app):
        super().__init__(parent)
        self.tool = tool
        self.app = app
        # 每个参数的输入控件 / 变量都放这儿，取值时按 key 找
        self.vars: dict[str, tk.StringVar] = {}
        self.widgets: dict[str, tk.Widget] = {}
        self._build()

    # -------- 建界面 --------
    def _build(self):
        pad = {"padx": 16, "pady": (0, 8)}

        head = ttk.Frame(self)
        head.pack(fill="x", **pad)
        ttk.Label(head, text=self.tool.title, style="H1.TLabel").pack(anchor="w")
        ttk.Label(head, text=self.tool.desc, style="Note.TLabel",
                  wraplength=760, justify="left").pack(anchor="w", pady=(4, 0))

        # 选文件区
        pick = ttk.Frame(self)
        pick.pack(fill="x", **pad)
        self.file_var = tk.StringVar()
        ttk.Label(pick, text=self.tool.file_label, style="Field.TLabel").pack(anchor="w")
        row = ttk.Frame(pick)
        row.pack(fill="x", pady=(4, 0))
        self.file_entry = ttk.Entry(row, textvariable=self.file_var, state="readonly")
        self.file_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="选择…", command=self._choose).pack(side="left", padx=(8, 0))
        if self.tool.multi:
            ttk.Button(row, text="清空", command=lambda: self.file_var.set("")).pack(
                side="left", padx=(8, 0))

        # 参数区
        if self.tool.fields:
            box = ttk.LabelFrame(self, text="参数", padding=(12, 8))
            box.pack(fill="x", **pad)
            for i, f in enumerate(self.tool.fields):
                ttk.Label(box, text=f.label, style="Field.TLabel", width=16).grid(
                    row=i, column=0, sticky="w", pady=4)
                var = tk.StringVar(value=f.default)
                self.vars[f.key] = var
                if f.kind == "combo":
                    w = ttk.Combobox(box, textvariable=var, values=f.options,
                                     state="readonly", width=26)
                elif f.kind == "password":
                    w = ttk.Entry(box, textvariable=var, width=28, show="•")
                else:
                    w = ttk.Entry(box, textvariable=var, width=28)
                w.grid(row=i, column=1, sticky="w", pady=4, padx=(0, 12))
                w.bind("<Return>", lambda e: self.run())
                self.widgets[f.key] = w
                if f.hint:
                    ttk.Label(box, text=f.hint, style="Hint.TLabel").grid(
                        row=i, column=2, sticky="w")

        # 执行区
        act = ttk.Frame(self)
        act.pack(fill="x", padx=16, pady=(4, 8))
        self.run_btn = ttk.Button(act, text="开始处理", style="Accent.TButton",
                                  command=self.run)
        self.run_btn.pack(side="left")
        self.open_btn = ttk.Button(act, text="打开结果所在文件夹", state="disabled",
                                   command=self._open_out)
        self.open_btn.pack(side="left", padx=(10, 0))

        # 日志
        self.log = tk.Text(self, height=10, wrap="word", relief="flat",
                           bg=config.COLOR_LOG_BG, fg=config.COLOR_TEXT,
                           font=(config.UI_FONT, 9), padx=10, pady=8)
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        self.log.configure(state="disabled")
        self.last_out = None

    # -------- 选文件 --------
    def _choose(self):
        """弹系统选文件框；选完顺手把页数/大小显示出来，用户不用猜选没选对。"""
        if self.tool.multi:
            paths = filedialog.askopenfilenames(title=self.tool.file_label,
                                                filetypes=self._filetypes())
            if paths:
                self.file_var.set("|".join(paths))
                self._write_log(f"已选 {len(paths)} 个文件", "ok")
            return
        p = filedialog.askopenfilename(title=self.tool.file_label, filetypes=self._filetypes())
        if not p:
            return
        self.file_var.set(p)
        if self.tool.is_pdf:
            try:
                info = eng.pdf_info(p)
                self._write_log(f"{os.path.basename(p)}：共 {info['pages']} 页，"
                                f"{info['size_text']}")
            except eng.PdfToolError as e:
                self._write_log(str(e), "err")

    def _filetypes(self):
        """把 .pdf / .png,.jpg 变成 tkinter 要的格式。"""
        exts = [e.strip() for e in self.tool.accept.split(",") if e.strip()]
        return [(k, " ".join("*" + e for e in exts)) for k in ("按类型", "全部文件")]

    # -------- 取值 --------
    def _inputs(self) -> dict:
        """屏幕上填的所有东西，收成一个 dict 交给 tools。"""
        d = {k: v.get() for k, v in self.vars.items()}
        raw = self.file_var.get()
        if self.tool.multi:
            d["files"] = [x for x in raw.split("|") if x] if raw else []
        else:
            d["file"] = raw
        return d

    # -------- 执行 --------
    def run(self):
        """点「开始处理」：先查有没有选文件，再转参数、开线程。"""
        if self.run_btn["state"] == "disabled":
            return
        vals = self._inputs()
        if self.tool.multi:
            if not vals["files"]:
                messagebox.showinfo("还没选文件", self.tool.file_label)
                return
        elif not vals["file"]:
            messagebox.showinfo("还没选文件", self.tool.file_label)
            return
        # 数字参数转不过去就提示，别一路走到引擎里再报错
        try:
            vals = {**vals, **toolkit.coerce_fields(self.tool, vals)}
        except eng.PdfToolError as e:
            messagebox.showinfo("参数不对", str(e))
            return

        self.run_btn.configure(state="disabled")
        self._write_log("开始处理…")
        threading.Thread(target=self._worker, args=(vals,), daemon=True).start()

    def _worker(self, vals):
        """后台线程：干活 → 把结果/错误丢进队列，由界面线程更新控件。"""
        try:
            outs = toolkit.run_tool(self.tool.key, vals)
            self.app.q.put(("done", self, outs))
        except eng.PdfToolError as e:
            self.app.q.put(("fail", self, str(e)))
        except Exception:  # noqa: BLE001  # 意料之外的错，把堆栈写日志便于排查
            self.app.q.put(("crash", self, traceback.format_exc()))

    def finish(self, kind, payload):
        """结果回到界面线程：恢复按钮、打日志、打开「打开文件夹」。"""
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
        """在资源管理器里打开结果所在目录并选中文件。"""
        if self.last_out:
            try:
                os.system(f'explorer /select,"{self.last_out}"')
            except Exception:  # noqa: BLE001  # 打不开文件夹不算失败
                pass

    def _write_log(self, text: str, kind: str = ""):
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


class App(tk.Tk):
    """主窗口：左导航 + 右工具页。"""

    def __init__(self):
        super().__init__()
        self.title(f"{config.APP_NAME} {config.APP_VERSION}")
        self.geometry("{}x{}".format(*config.WINDOW_SIZE))
        self.minsize(*config.WINDOW_MIN_SIZE)
        self.configure(bg=config.COLOR_WINDOW)
        # 工作线程不能直接改 tk 控件，结果统一进这个队列，由主线程轮询取出
        self.q: queue.Queue = queue.Queue()

        self._style()
        self._build()
        self.after(100, self._poll)

    def _style(self):
        """字体和颜色只在这里定一次，别处不写魔法值。"""
        s = ttk.Style(self)
        s.theme_use("clam")
        f = config.UI_FONT
        s.configure("TFrame", background=config.COLOR_WINDOW)
        s.configure("TLabel", background=config.COLOR_WINDOW, foreground=config.COLOR_TEXT,
                    font=(f, config.UI_FONT_SIZE))
        s.configure("H1.TLabel", font=(f, 16, "bold"), background=config.COLOR_WINDOW)
        s.configure("Title.TLabel", font=(f, 18, "bold"), background=config.COLOR_WINDOW)
        s.configure("Note.TLabel", foreground=config.COLOR_MUTED, font=(f, 9),
                    background=config.COLOR_WINDOW)
        s.configure("Hint.TLabel", foreground=config.COLOR_MUTED, font=(f, 9),
                    background=config.COLOR_WINDOW)
        s.configure("Field.TLabel", font=(f, 10), background=config.COLOR_WINDOW)
        s.configure("Tag.TLabel", font=(f, 9), foreground=config.COLOR_MUTED,
                    background=config.COLOR_WINDOW)
        s.configure("Accent.TButton", font=(f, 10, "bold"))
        s.configure("TButton", font=(f, 10))
        s.configure("Nav.TButton", font=(f, 10), anchor="w", width=18)
        s.configure("TLabelframe", background=config.COLOR_WINDOW, relief="flat")
        s.configure("TLabelframe.Label", background=config.COLOR_WINDOW,
                    foreground=config.COLOR_MUTED, font=(f, 9))

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=18, pady=(14, 8))
        ttk.Label(top, text=config.APP_NAME, style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="  " + config.TAGLINE, style="Tag.TLabel").pack(side="left")
        ttk.Label(top, text=f"v{config.APP_VERSION}", style="Tag.TLabel").pack(side="right")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        left = ttk.Frame(body, width=190)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="工具", style="Note.TLabel").pack(anchor="w", pady=(0, 6))
        self.tools = toolkit.build_tools()
        self.nav_buttons = {}
        for t in self.tools:
            b = ttk.Button(left, text=t.title, style="Nav.TButton",
                           command=lambda k=t.key: self.show_tool(k))
            b.pack(fill="x", pady=1)
            self.nav_buttons[t.key] = b

        self.right = ttk.Frame(body)
        self.right.pack(side="left", fill="both", expand=True, padx=(20, 0))
        self.pages = {}
        for t in self.tools:
            page = ToolPage(self.right, t, self)
            page.place(x=0, y=0, relwidth=1, relheight=1)
            page.lower()
            self.pages[t.key] = page

        self.show_tool(self.tools[0].key)

    def show_tool(self, key: str):
        """切页：把那一页抬到最上面，导航上标出当前这一项。"""
        self.pages[key].lift()
        for t in self.tools:
            mark = "›  " if t.key == key else "    "
            self.nav_buttons[t.key].configure(text=mark + t.title)

    def _poll(self):
        """每 100ms 取一次后台结果，交回界面线程更新。"""
        try:
            while True:
                kind, page, payload = self.q.get_nowait()
                page.finish(kind, payload)
        except queue.Empty:
            pass
        self.after(100, self._poll)


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
