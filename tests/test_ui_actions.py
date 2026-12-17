# -*- coding: utf-8 -*-
"""界面「按钮点下去之后干什么」的接线测试。

ui.py 里每个 act_* 函数是「窗口参数 dict → 引擎调用」的那一层。
窗口本身不用开（不依赖 tk），直接传 dict 进来，验证：
  ① 参数从界面 dict 取对了、传给了引擎；
  ② 输出文件落在源文件旁边、名字带后缀、不覆盖原文件。
"""
import sys
from pathlib import Path

import fitz
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import ui  # noqa: E402
from app.core import pdf_engine as eng  # noqa: E402


def make_pdf(path, pages=3):
    """造一份 3 页测试 PDF。"""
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


def _vals(**kw):
    """界面传过来的 dict 形状：字段 + file / files。"""
    return kw


def test_act_merge(pdf, pdf2):
    """合并：输出落在第一个文件旁边，名字带 _合并。"""
    outs = ui.act_merge({"files": [str(pdf), str(pdf2)]}, None)
    assert len(outs) == 1 and outs[0].name.endswith("_合并.pdf")
    assert outs[0].parent == pdf.parent
    d = fitz.open(str(outs[0]))
    try:
        assert d.page_count == 5
    finally:
        d.close()


def test_act_split(pdf):
    """拆分：1-2,3 出两个文件，落在原文件旁边。"""
    outs = ui.act_split({"file": str(pdf), "pages": "1-2,3"}, None)
    assert len(outs) == 2
    assert all(o.parent == pdf.parent and "_part" in o.name for o in outs)


def test_act_watermark(pdf):
    """水印：界面参数转成数字后传给引擎，输出带 _水印。"""
    outs = ui.act_watermark({
        "file": str(pdf), "text": "内部资料", "size": "40", "opacity": "0.3",
        "angle": "45", "color": "红色", "pages": "",
    }, None)
    assert outs[0].name.endswith("_水印.pdf")
    d = fitz.open(str(outs[0]))
    try:
        assert "内部资料" in d[0].get_text().replace(" ", "")
    finally:
        d.close()


def test_act_rotate(pdf):
    """旋转：下拉里的 '90°' 要能转成 90。"""
    outs = ui.act_rotate({"file": str(pdf), "angle": "90°", "pages": "1"}, None)
    d = fitz.open(str(outs[0]))
    try:
        assert d[0].rotation == 90
    finally:
        d.close()


def test_act_compress(pdf):
    """压缩：输出带 _压缩，页数不变。"""
    outs = ui.act_compress({"file": str(pdf), "level": "均衡（推荐）"}, None)
    assert outs[0].name.endswith("_压缩.pdf")
    d = fitz.open(str(outs[0]))
    try:
        assert d.page_count == 3
    finally:
        d.close()


def test_act_pagenum(pdf):
    """页码：默认模板生效。"""
    outs = ui.act_pagenum({
        "file": str(pdf), "template": "第 {n} 页 / 共 {total} 页",
        "size": "10", "start": "1",
    }, None)
    d = fitz.open(str(outs[0]))
    try:
        assert "共3页" in d[0].get_text().replace(" ", "")
    finally:
        d.close()


def test_act_to_text(pdf):
    """提取文字：输出 .txt。"""
    outs = ui.act_to_text({"file": str(pdf), "pages": ""}, None)
    assert outs[0].suffix == ".txt"
    assert "第1页" in outs[0].read_text(encoding="utf-8")


def test_act_to_docx(pdf):
    """转 Word：输出 .docx。"""
    outs = ui.act_to_docx({"file": str(pdf), "pages": ""}, None)
    assert outs[0].suffix == ".docx" and outs[0].exists()


def test_act_encrypt_decrypt(pdf, tmp_path):
    """加密 → 解密：界面层也能一路走通。"""
    enc = ui.act_encrypt({"file": str(pdf), "password": "abcd"}, None)[0]
    dec = ui.act_decrypt({"file": str(enc), "password": "abcd"}, None)[0]
    d = fitz.open(str(dec))
    try:
        assert not d.needs_pass
    finally:
        d.close()


def test_act_to_images(pdf):
    """PDF 转图片：在源文件旁建同名文件夹，里面 3 张图。"""
    outs = ui.act_to_images({"file": str(pdf), "dpi": "100", "format": "PNG",
                             "pages": ""}, None)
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
    out = ui.act_images_to_pdf({"files": imgs}, None)[0]
    d = fitz.open(str(out))
    try:
        assert d.page_count == 2
    finally:
        d.close()
