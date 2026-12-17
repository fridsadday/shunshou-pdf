# -*- coding: utf-8 -*-
"""「工具清单 → 动作」这层接线的测试。

app/tools.py 是窗口、网页、命令行三端共用的唯一入口，所以这里把
每个工具的「入参 dict → 出文件」都验一遍：
  ① 参数从 dict 取对了、数字转了、默认值补了；
  ② 输出落在源文件旁边、名字带后缀、不覆盖原文件。
"""
import sys
from pathlib import Path

import fitz
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import tools as tk  # noqa: E402
from app.core import pdf_engine as eng  # noqa: E402


def make_pdf(path, pages=3):
    """造一份多页测试 PDF。"""
    doc = fitz.open()
    for i in range(1, pages + 1):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), f"第{i}页 测试", fontname="china-s", fontsize=14)
    doc.save(str(path))
    doc.close()
    return Path(path)


@pytest.fixture
def pdf(tmp_path):
    return make_pdf(tmp_path / "src.pdf")


@pytest.fixture
def pdf2(tmp_path):
    return make_pdf(tmp_path / "src2.pdf", pages=2)


def test_tool_catalog_complete():
    """14 个工具都在，key 不重复，必填字段齐。"""
    tools = tk.build_tools()
    assert len(tools) == 14
    keys = [t.key for t in tools]
    assert len(set(keys)) == 14
    for t in tools:
        assert t.title and t.desc and t.file_label and callable(t.action)


def test_get_tool_unknown():
    """反例：不存在的工具 key 要报错。"""
    with pytest.raises(KeyError):
        tk.get_tool("nope")


def test_coerce_fields_int_float():
    """字符串 → 数字；空值补默认；转不了报人话。"""
    wm = tk.get_tool("watermark")
    v = tk.coerce_fields(wm, {"size": "40", "opacity": "0.3", "angle": "45",
                              "text": "内部资料", "color": "红色", "pages": ""})
    assert v["size"] == 40 and isinstance(v["size"], int)
    assert v["opacity"] == 0.3 and isinstance(v["opacity"], float)
    # 空串要回落到默认值，不能变成 0
    v2 = tk.coerce_fields(wm, {"size": "", "opacity": "", "angle": "",
                               "text": "x", "color": "灰色", "pages": ""})
    assert v2["size"] == 52 and v2["opacity"] == 0.28

    with pytest.raises(eng.PdfToolError, match="要填数字"):
        tk.coerce_fields(wm, {"size": "很大", "text": "x"})


def test_act_merge(pdf, pdf2):
    """合并：输出落在第一个文件旁边，名字带 _合并。"""
    outs = tk.act_merge({"files": [str(pdf), str(pdf2)]})
    assert len(outs) == 1 and outs[0].name.endswith("_合并.pdf")
    assert outs[0].parent == pdf.parent
    d = fitz.open(str(outs[0]))
    try:
        assert d.page_count == 5
    finally:
        d.close()


def test_act_split(pdf):
    """拆分：1-2,3 出两个文件。"""
    outs = tk.act_split({"file": str(pdf), "pages": "1-2,3"})
    assert len(outs) == 2
    assert all(o.parent == pdf.parent and "_part" in o.name for o in outs)


def test_act_watermark(pdf):
    """水印：界面参数转成数字后传到引擎。"""
    outs = tk.act_watermark({
        "file": str(pdf), "text": "内部资料", "size": "40", "opacity": "0.3",
        "angle": "45", "color": "红色", "pages": "",
    })
    assert outs[0].name.endswith("_水印.pdf")
    d = fitz.open(str(outs[0]))
    try:
        assert "内部资料" in d[0].get_text().replace(" ", "")
    finally:
        d.close()


def test_act_rotate(pdf):
    """旋转：下拉里的 '90°' 要能转成 90。"""
    outs = tk.act_rotate({"file": str(pdf), "angle": "90°", "pages": "1"})
    d = fitz.open(str(outs[0]))
    try:
        assert d[0].rotation == 90
    finally:
        d.close()


def test_act_compress(pdf):
    """压缩：输出带 _压缩，页数不变。"""
    outs = tk.act_compress({"file": str(pdf), "level": "均衡（推荐）"})
    assert outs[0].name.endswith("_压缩.pdf")
    d = fitz.open(str(outs[0]))
    try:
        assert d.page_count == 3
    finally:
        d.close()


def test_act_pagenum(pdf):
    """页码：默认模板生效。"""
    outs = tk.act_pagenum({
        "file": str(pdf), "template": "第 {n} 页 / 共 {total} 页",
        "size": "10", "start": "1",
    })
    d = fitz.open(str(outs[0]))
    try:
        assert "共3页" in d[0].get_text().replace(" ", "")
    finally:
        d.close()


def test_act_to_text(pdf):
    """提取文字：输出 .txt。"""
    outs = tk.act_to_text({"file": str(pdf), "pages": ""})
    assert outs[0].suffix == ".txt"
    assert "第1页" in outs[0].read_text(encoding="utf-8")


def test_act_to_docx(pdf):
    """转 Word：输出 .docx。"""
    outs = tk.act_to_docx({"file": str(pdf), "pages": ""})
    assert outs[0].suffix == ".docx" and outs[0].exists()


def test_act_encrypt_decrypt(pdf):
    """加密 → 解密。"""
    enc = tk.act_encrypt({"file": str(pdf), "password": "abcd"})[0]
    dec = tk.act_decrypt({"file": str(enc), "password": "abcd"})[0]
    d = fitz.open(str(dec))
    try:
        assert not d.needs_pass
    finally:
        d.close()


def test_act_to_images(pdf):
    """PDF 转图片：在源文件旁建同名文件夹，里面 3 张图。"""
    outs = tk.act_to_images({"file": str(pdf), "dpi": "100", "format": "PNG",
                             "pages": ""})
    assert len(outs) == 3
    assert outs[0].parent.name == "src_图片"


def test_act_images_to_pdf(tmp_path):
    """图片转 PDF：两张图 → 两页。"""
    imgs = []
    for i in range(2):
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 200, 150), False)
        pix.set_rect(pix.irect, (30 * i, 90, 150))
        p = tmp_path / f"i{i}.png"
        pix.save(str(p))
        imgs.append(str(p))
    out = tk.act_images_to_pdf({"files": imgs})[0]
    d = fitz.open(str(out))
    try:
        assert d.page_count == 2
    finally:
        d.close()


def test_run_tool_single_entry(pdf):
    """三端共用的唯一入口：key + dict 能跑出结果。"""
    outs = tk.run_tool("compress", {"file": str(pdf), "level": "轻度（小字还看得清）"})
    assert outs and outs[0].exists()
