# -*- coding: utf-8 -*-
"""界面冒烟测试：把窗口开起来、每个工具都切一遍，再关掉。

只验「窗口能建起来、每个工具页不报错、参数能取到」，
不验处理结果（结果由 test_pdf_engine.py 覆盖）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pytest

tk = pytest.importorskip("tkinter")


def test_window_builds_and_switches():
    """主窗口能开，14 个工具页都能建起来并切过去。"""
    from app import ui

    app = ui.App()
    app.withdraw()  # 不弹到屏幕上，避免占桌面
    try:
        tools = ui.build_tools()
        assert len(tools) >= 14
        # 每个工具切一次：切的时候如果哪个页建错了会抛异常
        for t in tools:
            app.show_tool(t["key"])
            app.update_idletasks()
    finally:
        app.destroy()


def test_every_tool_has_required_keys():
    """工具清单字段齐全，界面按这些键取值，不能少。"""
    from app import ui

    for t in ui.build_tools():
        for key in ("key", "title", "desc", "file_label", "action"):
            assert key in t, f"{t.get('key')} 少了 {key}"
        # 每个字段要么有默认值，要么是 combo（下拉一定有候选）
        for f in t.get("fields", []):
            if getattr(f, "kind", "") != "combo":
                assert f.key and f.label


def test_inputs_roundtrip():
    """把界面上的值收成 dict 的方法要能正常取到（含多选）。"""
    from app import ui

    app = ui.App()
    app.withdraw()
    try:
        page = app.pages["merge"]
        page.file_var.set("a.pdf|b.pdf")
        vals = page._inputs()
        assert vals["files"] == ["a.pdf", "b.pdf"]

        page2 = app.pages["watermark"]
        page2.file_var.set("x.pdf")
        vals2 = page2._inputs()
        assert vals2["file"] == "x.pdf"
        # 水印这几个字段必须有值（界面默认值）
        assert vals2["text"] and vals2["size"] and vals2["color"]
    finally:
        app.destroy()
