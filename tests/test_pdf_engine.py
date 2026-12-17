# -*- coding: utf-8 -*-
"""自动化测试：把 app/core/pdf_engine.py 的每个功能都跑一遍。

为什么测这个而不是测界面：界面只是「把参数传给引擎再显示结果」，
功能对不对全在引擎里 —— 引擎过了，窗口里看到的才会有意义。

覆盖三段（和项目规矩一致）：
  ① 新功能对不对（每个工具的正例 + 错误输入的反例）
  ② 旧的关联功能没退化（多次调用互不污染、原文件不被改动）
  ③ 核心流程串联（合并 → 拆分 → 压缩 → 水印 → 加密 → 解密 → 转文字）
"""
import os
import sys
from pathlib import Path

import pytest
import fitz  # 造测试用的 PDF

# 让测试从项目根目录 import app
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.core import pdf_engine as eng  # noqa: E402


# ============================================================
# 造测试文件：用 reportlab 写中文，避免依赖本机字体
# ============================================================
def make_pdf(path, pages=3, text="第{n}页 测试内容", with_image=False):
    """造一份测试 PDF：pages 页，每页一行可读文字。"""
    doc = fitz.open()
    for i in range(1, pages + 1):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), text.format(n=i), fontname="china-s", fontsize=14)
        if with_image:
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 400, 300), False)
            pix.set_rect(pix.irect, (200, 120, 40))
            page.insert_image(fitz.Rect(60, 200, 460, 500), pixmap=pix)
    doc.save(str(path))
    doc.close()
    return Path(path)


@pytest.fixture
def sample(tmp_path):
    """一份 3 页的 PDF。"""
    return make_pdf(tmp_path / "a.pdf", pages=3)


@pytest.fixture
def sample2(tmp_path):
    """另一份 2 页的 PDF（合并用）。"""
    return make_pdf(tmp_path / "b.pdf", pages=2, text="另一份第{n}页")


# ============================================================
# ① 新功能对不对
# ============================================================

def test_merge(sample, sample2, tmp_path):
    """合并：顺序对、页数对。"""
    out = eng.merge_pdfs([sample, sample2], tmp_path / "out.pdf")
    doc = fitz.open(str(out))
    try:
        assert doc.page_count == 5
        # 第一页应该是 sample 的第 1 页，而不是 sample2 的
        assert "第1页" in doc[0].get_text().replace(" ", "")
    finally:
        doc.close()


def test_merge_rejects_single(sample, tmp_path):
    """反例：只选 1 个文件就合并，要给人话报错。"""
    with pytest.raises(eng.PdfToolError, match="至少要选 2 个"):
        eng.merge_pdfs([sample], tmp_path / "x.pdf")


def test_parse_page_ranges():
    """页码写法：区间 / 单页 / 到末尾 / 中文逗号 / 乱序。"""
    assert eng.parse_page_ranges("1-3", 10) == [1, 2, 3]
    assert eng.parse_page_ranges("1-3,5", 10) == [1, 2, 3, 5]
    assert eng.parse_page_ranges("8-", 10) == [8, 9, 10]
    assert eng.parse_page_ranges("1，3", 10) == [1, 3]       # 中文逗号也认
    assert eng.parse_page_ranges("3-1", 10) == [1, 2, 3]     # 反着写也认
    assert eng.parse_page_ranges("", 4) == [1, 2, 3, 4]      # 空 = 全部


def test_parse_page_ranges_bad():
    """反例：越界、写错、空结果。"""
    with pytest.raises(eng.PdfToolError, match="只有 3 页"):
        eng.parse_page_ranges("5", 3)
    with pytest.raises(eng.PdfToolError, match="看不懂"):
        eng.parse_page_ranges("abc", 3)


def test_split(sample, tmp_path):
    """拆分：1-2,3 应该出来 2 个文件，页数分别是 2 和 1。"""
    outs = eng.split_pdf(sample, tmp_path, "1-2,3")
    assert len(outs) == 2
    d1, d2 = fitz.open(str(outs[0])), fitz.open(str(outs[1]))
    try:
        assert (d1.page_count, d2.page_count) == (2, 1)
    finally:
        d1.close()
        d2.close()


def test_extract_and_delete(sample, tmp_path):
    """提取 1-2 页剩 2 页；删掉第 2 页剩 2 页，且删掉的文字不在。"""
    got = eng.extract_pages(sample, tmp_path / "got.pdf", "1-2")
    d = fitz.open(str(got))
    try:
        assert d.page_count == 2
    finally:
        d.close()

    left = eng.delete_pages(sample, tmp_path / "left.pdf", "2")
    d = fitz.open(str(left))
    try:
        assert d.page_count == 2
        assert "第2页" not in d[1].get_text().replace(" ", "")
    finally:
        d.close()


def test_delete_all_pages_fails(sample, tmp_path):
    """反例：把所有页删光要报错，不能生成 0 页文件。"""
    with pytest.raises(eng.PdfToolError, match="都选中删掉了"):
        eng.delete_pages(sample, tmp_path / "empty.pdf", "1-3")


def test_rotate(sample, tmp_path):
    """旋转：选中的页 rotation 变了，没选的没变。"""
    out = eng.rotate_pages(sample, tmp_path / "rot.pdf", 90, "1")
    d = fitz.open(str(out))
    try:
        assert d[0].rotation == 90
        assert d[1].rotation == 0
    finally:
        d.close()


def test_compress_reduces_size(tmp_path):
    """压缩：带图的 PDF 压完要明显变小，页数不变。"""
    big = make_pdf(tmp_path / "big.pdf", pages=2, with_image=True)
    out = eng.compress_pdf(big, tmp_path / "small.pdf")
    size_before, size_after = big.stat().st_size, out.stat().st_size
    assert size_before > size_after
    d = fitz.open(str(out))
    try:
        assert d.page_count == 2
    finally:
        d.close()


def test_watermark_adds_text(sample, tmp_path):
    """水印：每页都有这行字，且原文字没被弄丢。"""
    out = eng.add_watermark(sample, tmp_path / "wm.pdf", "内部资料", 40, 0.3, 45, "红色")
    d = fitz.open(str(out))
    try:
        for page in d:
            t = page.get_text().replace(" ", "")
            assert "内部资料" in t
            assert "第" in t          # 原文还在
    finally:
        d.close()


def test_watermark_empty_text_fails(sample, tmp_path):
    """反例：水印文字空。"""
    with pytest.raises(eng.PdfToolError, match="水印文字不能是空的"):
        eng.add_watermark(sample, tmp_path / "w.pdf", "   ")


def test_page_numbers(sample, tmp_path):
    """页码：模板占位符被替换成真实页号/总数。"""
    out = eng.add_page_numbers(sample, tmp_path / "num.pdf", "第 {n} 页 / 共 {total} 页")
    d = fitz.open(str(out))
    try:
        t0 = d[0].get_text().replace(" ", "")
        assert "第1页/共3页" in t0
        assert "第3页/共3页" in d[2].get_text().replace(" ", "")
    finally:
        d.close()


def test_page_numbers_requires_placeholder(sample, tmp_path):
    """反例：模板里没有 {n} → 会一张页号都不显示，必须先拦住。"""
    with pytest.raises(eng.PdfToolError, match="要有 \\{n\\}"):
        eng.add_page_numbers(sample, tmp_path / "num.pdf", "第 页")


def test_pdf_to_images(sample, tmp_path):
    """转图片：3 页出 3 张 png，文件都存在且不是空的。"""
    outs = eng.pdf_to_images(sample, tmp_path, 100, "png")
    assert len(outs) == 3
    assert all(Path(o).exists() and Path(o).stat().st_size > 0 for o in outs)


def test_pdf_to_images_jpg(sample, tmp_path):
    """转图片：jpg 也能出。"""
    outs = eng.pdf_to_images(sample, tmp_path, 80, "jpg")
    assert len(outs) == 3
    assert all(str(o).lower().endswith(".jpg") for o in outs)


def test_images_to_pdf(tmp_path):
    """图片转 PDF：2 张图 → 2 页，纸张是 A4。"""
    imgs = []
    for i in range(2):
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 300, 200), False)
        pix.set_rect(pix.irect, (10 * i, 80, 160))
        p = tmp_path / f"img{i}.png"
        pix.save(str(p))
        imgs.append(p)
    out = eng.images_to_pdf(imgs, tmp_path / "imgs.pdf")
    d = fitz.open(str(out))
    try:
        assert d.page_count == 2
        assert round(d[0].rect.width) == config.A4_WIDTH
    finally:
        d.close()


def test_encrypt_and_decrypt(sample, tmp_path):
    """加密后要密码才能打开；输对密码解密能回到无密码状态。"""
    enc = eng.encrypt_pdf(sample, tmp_path / "enc.pdf", "1234")
    d = fitz.open(str(enc))
    try:
        assert d.needs_pass
        d.authenticate("1234")
        assert d.page_count == 3
    finally:
        d.close()

    dec = eng.decrypt_pdf(enc, tmp_path / "dec.pdf", "1234")
    d = fitz.open(str(dec))
    try:
        assert not d.needs_pass
    finally:
        d.close()


def test_decrypt_wrong_password(sample, tmp_path):
    """反例：密码错要报「密码不对」。"""
    enc = eng.encrypt_pdf(sample, tmp_path / "enc.pdf", "1234")
    with pytest.raises(eng.PdfToolError, match="密码不对"):
        eng.decrypt_pdf(enc, tmp_path / "dec.pdf", "9999")


def test_encrypt_short_password(sample, tmp_path):
    """反例：密码太短（<4 位）不让设。"""
    with pytest.raises(eng.PdfToolError, match="至少 4 位"):
        eng.encrypt_pdf(sample, tmp_path / "enc.pdf", "12")


def test_pdf_to_text(sample, tmp_path):
    """提取文字：txt 里能读到每页的内容。"""
    out = eng.pdf_to_text(sample, tmp_path / "t.txt")
    content = out.read_text(encoding="utf-8")
    assert "第1页" in content and "第3页" in content


def test_pdf_to_docx(sample, tmp_path):
    """转 Word：docx 存在，里面有文字。"""
    from docx import Document

    out = eng.pdf_to_docx(sample, tmp_path / "t.docx")
    doc = Document(str(out))
    texts = "\n".join(p.text for p in doc.paragraphs)
    assert "第1页" in texts


# ============================================================
# ② 旧功能不退化 / 边界
# ============================================================

def test_source_file_never_modified(sample):
    """任何操作都不许改原文件（字节级比对）。"""
    before = sample.read_bytes()
    eng.compress_pdf(sample, sample.parent / "c.pdf")
    eng.add_watermark(sample, sample.parent / "w.pdf", "测试")
    assert sample.read_bytes() == before


def test_output_name_never_overwrites(tmp_path):
    """输出重名时自动加 _2，不覆盖老文件。"""
    src = make_pdf(tmp_path / "x.pdf")
    first = eng.make_output_path(src, "_压缩")
    first.write_text("already here")           # 先占住名字
    second = eng.make_output_path(src, "_压缩")
    assert second.name != first.name
    assert second.name.endswith("_2.pdf")


def test_open_bad_files(tmp_path):
    """反例：不存在的文件、空文件、乱写的文件都要给中文报错。"""
    with pytest.raises(eng.PdfToolError, match="找不到文件"):
        eng.open_pdf(tmp_path / "nope.pdf")

    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(eng.PdfToolError, match="0 字节"):
        eng.open_pdf(empty)

    junk = tmp_path / "junk.pdf"
    junk.write_bytes(b"this is not a pdf at all")
    with pytest.raises(eng.PdfToolError, match="打不开"):
        eng.open_pdf(junk)


def test_pdf_info(sample):
    """信息查询：页数/纸张/大小都对。"""
    info = eng.pdf_info(sample)
    assert info["pages"] == 3
    assert info["width"] == 595 and info["height"] == 842
    # 小文件按 KB 显示（不能是「0.0 MB」），所以用 size_bytes 判断非空
    assert info["size_bytes"] > 0
    assert info["size_text"].endswith(("KB", "MB"))


# ============================================================
# ③ 核心流程串联：合并→拆分→压缩→水印→加密→解密→转文字
# ============================================================

def test_full_workflow(sample, sample2, tmp_path):
    """一条龙走下来，每一步都能接着上一步的结果继续。"""
    merged = eng.merge_pdfs([sample, sample2], tmp_path / "1_merged.pdf")      # 5 页
    parts = eng.split_pdf(merged, tmp_path, "1-3,4-5")                        # 3 页 + 2 页
    assert len(parts) == 2

    wm = eng.add_watermark(parts[0], tmp_path / "2_wm.pdf", "内部资料", 40, 0.25, 45)
    cm = eng.compress_pdf(wm, tmp_path / "3_cm.pdf")
    enc = eng.encrypt_pdf(cm, tmp_path / "4_enc.pdf", "abc123")
    dec = eng.decrypt_pdf(enc, tmp_path / "5_dec.pdf", "abc123")
    txt = eng.pdf_to_text(dec, tmp_path / "6_text.txt")

    body = txt.read_text(encoding="utf-8")
    # 水印和原文都该还在（水印是画上去的文字，压缩不改文字层）
    assert "内部资料" in body
    assert "第1页" in body
    d = fitz.open(str(dec))
    try:
        assert d.page_count == 3
    finally:
        d.close()
