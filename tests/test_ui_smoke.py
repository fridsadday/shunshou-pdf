# -*- coding: utf-8 -*-
"""窗口冒烟测试：窗口能开起来、每个工具页能建、能切，再关掉。

只验「窗口建得起来、切页不报错、参数能取到」；
功能对不对由 test_pdf_engine.py / test_tools_actions.py 覆盖。

注意：这个文件**整个模块只建一次窗口**（app fixture）。
原因：同一进程里 Tk 销毁后再建第二个，Tcl 会偶尔报
「Can't find a usable init.tcl」——是 Tcl 自己的清理时序问题，
不是程序的问题。共用一次窗口就没有这个抖动。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture(scope="module")
def app():
    """整个模块共用的一个主窗口（建一次、最后关一次）。"""
    from app import ui

    a = ui.App()
    a.withdraw()          # 不弹到屏幕上
    yield a
    a.destroy()


def test_window_builds_and_switches(app):
    """主窗口能开，14 个工具页都能建起来并切过去。"""
    from app import tools

    items = tools.build_tools()
    assert len(items) == 14
    # 每个工具切一次：哪一页建错了这里就会抛异常
    for t in items:
        app.show_tool(t.key)
        app.update_idletasks()


def test_every_tool_has_required_keys():
    """工具清单里的字段，界面按这些键取值，一个都不能少。"""
    from app import tools

    for t in tools.build_tools():
        assert t.key and t.title and t.desc and t.file_label
        assert callable(t.action)
        for f in t.fields:
            assert f.key and f.label
            # 下拉选项一定要有候选，否则用户点开是空的下拉框
            if f.kind == "combo":
                assert f.options


def test_inputs_roundtrip(app):
    """窗口上的值能收成 dict（含多选）。"""
    page = app.pages["merge"]
    page.file_var.set("a.pdf|b.pdf")
    vals = page._inputs()
    assert vals["files"] == ["a.pdf", "b.pdf"]

    page2 = app.pages["watermark"]
    page2.file_var.set("x.pdf")
    vals2 = page2._inputs()
    assert vals2["file"] == "x.pdf"
    assert vals2["text"] and vals2["size"] and vals2["color"]
