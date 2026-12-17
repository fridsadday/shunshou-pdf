# -*- coding: utf-8 -*-
"""所有「对 PDF 动手」的功能都在这里，界面只负责收参数和显示结果。

为什么把功能全放在一个文件、且都不碰界面：
    1) 功能能不能用，可以脱离窗口单独跑测试（不用人点）；
    2) 以后要出命令行版或批量版，直接 import 这几个函数，不用再抄一遍；
    3) 一个功能出错时，能一眼看出是「处理错了」还是「界面传错参数」。

约定：
    - 所有函数只吃「路径 + 普通参数」，返回结果路径（或结果列表），不 print、不弹窗；
    - 出错抛 PdfToolError，带中文原因，界面直接把这句话显示给用户；
    - 绝不覆盖原文件：输出路径由调用方给，或由 make_output_path 统一生成。
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import fitz  # PyMuPDF：读写 PDF 的主引擎

from app import config


class PdfToolError(Exception):
    """给用户看的错误：message 必须是人话，不说哪个库报了什么。"""


# ============================================================
# 通用小工具
# ============================================================

def open_pdf(path) -> fitz.Document:
    """打开 PDF 并做基本检查；打不开就抛中文原因，不把底层异常抛给界面。"""
    p = Path(path)
    # 先查文件是否存在，这一步比等 PyMuPDF 报「cannot open」更容易看懂
    if not p.exists():
        raise PdfToolError(f"找不到文件：{p}")
    # 空文件（0 字节）在 PyMuPDF 里会报奇怪的格式错，先拦下来
    if p.stat().st_size == 0:
        raise PdfToolError(f"文件是空的（0 字节）：{p.name}")
    try:
        doc = fitz.open(str(p))
    except Exception as e:  # noqa: BLE001 —— 底层异常类型不稳定，统一翻译
        raise PdfToolError(f"这个文件打不开，可能不是 PDF 或已损坏：{p.name}") from e
    # 加密文件没密码时，先问界面要密码；这里先抛一个能认出来的错误
    if doc.needs_pass:
        doc.close()
        raise PdfToolError(f"这个 PDF 有密码，请先用「解密」功能处理：{p.name}")
    # 0 页 PDF 罕见但存在（例如只含附件的空壳），后面算页数会除零
    if doc.page_count == 0:
        doc.close()
        raise PdfToolError(f"这个 PDF 里一页都没有：{p.name}")
    return doc


def make_output_path(src, suffix: str, ext: str = ".pdf") -> Path:
    """在源文件旁边生成一个不重名的输出路径：原名 + 后缀 + .pdf。

    为什么不用「覆盖原文件」：用户大多不是程序员，覆盖后没法回头，
    而多存一份的成本几乎为零。
    """
    src = Path(src)
    base = src.with_suffix("")
    candidate = Path(f"{base}{suffix}{ext}")
    # 万一同名文件已存在（比如同一份文件处理了两次），追加 _2、_3 直到空位
    n = 2
    while candidate.exists():
        candidate = Path(f"{base}{suffix}_{n}{ext}")
        n += 1
    return candidate


def parse_page_ranges(spec: str, total: int) -> list[int]:
    """把「1-3,5,8-」这类页码写法变成从 1 开始的页码列表。

    支持：单页 5 / 区间 1-3 / 到末尾 8- / 混写 1-3,5,8-
    用户按纸面习惯从 1 数（不是从 0），这里统一转好。
    """
    spec = (spec or "").strip()
    if not spec:
        # 没填就当成「全部页」，这是最不容易出错的默认
        return list(range(1, total + 1))

    pages: list[int] = []
    # 只接受数字、逗号、连字符和空格；其它字符多半是中文逗号或打错
    for part in re.split(r"[,，]", spec):
        part = part.strip()
        if not part:
            continue
        # 区间写法：a-b，其中 b 可以省（省了就到最后一页）
        m = re.fullmatch(r"(\d+)\s*[-–~]\s*(\d*)", part)
        if m:
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else total
            # 反着写（3-1）也认，省得用户被报错拦住
            if start > end:
                start, end = end, start
            pages.extend(range(start, end + 1))
            continue
        # 单页写法
        if part.isdigit():
            pages.append(int(part))
            continue
        raise PdfToolError(f"页码写法看不懂：{part}（示例：1-3,5,8-）")

    # 去掉越界的页号再排重；越界说明用户数错了，直接报出来
    bad = [x for x in pages if x < 1 or x > total]
    if bad:
        raise PdfToolError(f"这份 PDF 只有 {total} 页，但你写了第 {bad[0]} 页")
    # 用 set 去重会打乱顺序；保持第一次出现的顺序更符合直觉
    seen, ordered = set(), []
    for x in pages:
        if x not in seen:
            seen.add(x)
            ordered.append(x)
    if not ordered:
        raise PdfToolError("没有选中任何一页")
    return ordered


# ============================================================
# 1. 合并
# ============================================================

def merge_pdfs(files: list, out_path) -> Path:
    """把多个 PDF 按给定顺序合成一个。"""
    files = [Path(f) for f in files]
    if len(files) < 2:
        raise PdfToolError("合并至少要选 2 个 PDF")
    out = Path(out_path)
    merged = fitz.open()
    try:
        for f in files:
            # 每个都单独 open 一次，坏文件能准确报出是哪一个
            doc = open_pdf(f)
            try:
                merged.insert_pdf(doc)
            finally:
                doc.close()
        merged.save(str(out), garbage=4, deflate=True)
    finally:
        merged.close()
    return out


# ============================================================
# 2. 拆分 / 提取 / 删页
# ============================================================

def split_pdf(src, out_dir, spec: str) -> list:
    """按「1-3,4-6」这种写法把一份 PDF 切成若干个文件。"""
    doc = open_pdf(src)
    try:
        pages = parse_page_ranges(spec, doc.page_count)
        src = Path(src)
        groups: list[list[int]] = []
        # 逗号分开的每一段 = 一个输出文件；只有一段（如 1-3）就是整份另存
        for part in re.split(r"[,，]", spec.strip()):
            part = part.strip()
            if part:
                groups.append(parse_page_ranges(part, doc.page_count))
        if not groups:
            # 没填 spec 时上面 parse 会给出全部页，按「每页一个文件」拆
            groups = [[p] for p in pages]
        outs = []
        for i, g in enumerate(groups, 1):
            part_doc = fitz.open()
            try:
                for p in g:
                    part_doc.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
                target = Path(out_dir) / f"{src.stem}_part{i}.pdf"
                # 重名就往后加编号，不覆盖老文件
                n = 2
                while target.exists():
                    target = Path(out_dir) / f"{src.stem}_part{i}_{n}.pdf"
                    n += 1
                part_doc.save(str(target), garbage=4, deflate=True)
                outs.append(target)
            finally:
                part_doc.close()
        return outs
    finally:
        doc.close()


def extract_pages(src, out_path, spec: str) -> Path:
    """只保留指定的页，另存成一个新文件。"""
    doc = open_pdf(src)
    try:
        pages = parse_page_ranges(spec, doc.page_count)
        out_doc = fitz.open()
        try:
            for p in pages:
                out_doc.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
            out_doc.save(str(out_path), garbage=4, deflate=True)
        finally:
            out_doc.close()
        return Path(out_path)
    finally:
        doc.close()


def delete_pages(src, out_path, spec: str) -> Path:
    """删掉指定的页，剩下的另存。"""
    doc = open_pdf(src)
    try:
        drop = set(parse_page_ranges(spec, doc.page_count))
        keep = [i for i in range(1, doc.page_count + 1) if i not in drop]
        # 全删光会得到一个 0 页文件，直接拦住并说人话
        if not keep:
            raise PdfToolError("你把所有页都选中删掉了，那什么都不剩了")
        out_doc = fitz.open()
        try:
            for p in keep:
                out_doc.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
            out_doc.save(str(out_path), garbage=4, deflate=True)
        finally:
            out_doc.close()
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 3. 旋转
# ============================================================

def rotate_pages(src, out_path, angle: int, pages_spec: str = "") -> Path:
    """按角度旋转页面（90/180/270），不填页码就是整份都转。"""
    doc = open_pdf(src)
    try:
        # 只接受 90 的整数倍，否则 PDF 里算出来的方向是错的
        if angle % 90 != 0:
            raise PdfToolError("旋转角度只能是 90、180 或 270")
        targets = parse_page_ranges(pages_spec, doc.page_count) if pages_spec else list(
            range(1, doc.page_count + 1))
        for p in targets:
            page = doc[p - 1]
            # 「转 90 度」= 在原来的旋转基础上再加 90，方向按顺时针
            page.set_rotation((page.rotation + angle) % 360)
        doc.save(str(out_path), garbage=4, deflate=True)
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 4. 压缩
# ============================================================

def compress_pdf(src, out_path, level: str = None) -> Path:
    """压缩：把里面的图片降到合适分辨率并重压，文字层不动。"""
    level = level or config.DEFAULT_COMPRESS_LEVEL
    if level not in config.COMPRESS_LEVELS:
        raise PdfToolError(f"不认识的压缩档位：{level}")
    cfg = config.COMPRESS_LEVELS[level]
    doc = open_pdf(src)
    try:
        # rewrite_images 只动图片：高于 dpi_threshold 的才重采样，
        # 低于它的（比如本来就是 96dpi 的截图）保持原样，避免越压越糊
        doc.rewrite_images(
            dpi_threshold=cfg["dpi_threshold"],
            dpi_target=cfg["dpi_target"],
            quality=cfg["quality"],
            lossy=True, lossless=True, bitonal=True, color=True, gray=True,
        )
        # garbage=4 清掉不再被引用的对象，deflate 再压一层结构
        doc.save(str(out_path), garbage=4, deflate=True, clean=True)
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 5. 水印
# ============================================================

def add_watermark(src, out_path, text: str, size: int = None, opacity: float = None,
                  angle: int = None, color_key: str = "灰色",
                  pages_spec: str = "") -> Path:
    """给每页盖一行斜着的水印文字（居中）。

    做法：算出旋转后的文字框中心落在页面正中，再把文字按角度旋转着写上去。
    水印是用「文字」画的，不是图片——放大不糊，而且删不掉（除非重新生成）。
    """
    text = (text or "").strip()
    if not text:
        raise PdfToolError("水印文字不能是空的")
    size = size or config.DEFAULT_WATERMARK_SIZE
    opacity = config.DEFAULT_WATERMARK_OPACITY if opacity is None else opacity
    angle = config.DEFAULT_WATERMARK_ANGLE if angle is None else angle
    color = config.WATERMARK_COLORS.get(color_key, config.WATERMARK_COLORS["灰色"])

    doc = open_pdf(src)
    try:
        targets = parse_page_ranges(pages_spec, doc.page_count) if pages_spec else list(
            range(1, doc.page_count + 1))
        for p in targets:
            page = doc[p - 1]
            w, h = page.rect.width, page.rect.height
            # 中文不能直接用默认字体，必须挂内置的中文字体（china-s）
            tw = fitz.get_text_length(text, fontname="china-s", fontsize=size)
            # 令文字框中心 = 页面中心：先把「中心到起点」的向量按角度转过去
            rad = math.radians(angle)
            cosv, sinv = math.cos(rad), math.sin(rad)
            # 0.4*size 是文字的「视觉半高」（英文字母的基线偏上，这里补回来）
            bx = w / 2 - tw / 2 * cosv + 0.4 * size * sinv
            by = h / 2 + tw / 2 * sinv + 0.4 * size * cosv
            pt = fitz.Point(bx, by)
            page.insert_text(pt, text, fontname="china-s", fontsize=size, color=color,
                             fill_opacity=opacity, morph=(pt, fitz.Matrix(angle)))
        doc.save(str(out_path), garbage=4, deflate=True)
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 6. 页码
# ============================================================

def add_page_numbers(src, out_path, template: str = None, size: int = None,
                     start: int = None) -> Path:
    """在每页底部居中加页码。模板里 {n}=当前页 {total}=总页数。"""
    template = template or config.DEFAULT_PAGENUM_TEMPLATE
    size = size or config.DEFAULT_PAGENUM_SIZE
    start = config.DEFAULT_PAGENUM_START if start is None else start
    if "{n}" not in template:
        raise PdfToolError("页码文字里要有 {n}，比如：第 {n} 页")

    doc = open_pdf(src)
    try:
        total = doc.page_count
        for i, page in enumerate(doc):
            label = template.replace("{n}", str(start + i)).replace("{total}", str(total))
            w, h = page.rect.width, page.rect.height
            tw = fitz.get_text_length(label, fontname="china-s", fontsize=size)
            # 放页面底部：左右居中，距离下边 28pt（约 1cm，打印不会被裁掉）
            y = h - 28
            x = (w - tw) / 2
            page.insert_text(fitz.Point(x, y), label, fontname="china-s", fontsize=size,
                             color=(0.25, 0.25, 0.25))
        doc.save(str(out_path), garbage=4, deflate=True)
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 7. PDF 转图片
# ============================================================

def pdf_to_images(src, out_dir, dpi: int = None, fmt: str = "png",
                  pages_spec: str = "") -> list:
    """把每页渲染成一张图片（默认 150dpi 的 png）。"""
    dpi = dpi or config.DEFAULT_IMAGE_DPI
    doc = open_pdf(src)
    try:
        targets = parse_page_ranges(pages_spec, doc.page_count) if pages_spec else list(
            range(1, doc.page_count + 1))
        stem = Path(src).stem
        outs = []
        for p in targets:
            pix = doc[p - 1].get_pixmap(dpi=dpi)
            target = Path(out_dir) / f"{stem}_{p}.{fmt}"
            # xref 的 0 号是「整页页面」引用，pix 直接写到文件
            pix.save(str(target))
            outs.append(target)
        return outs
    finally:
        doc.close()


# ============================================================
# 8. 图片转 PDF
# ============================================================

def images_to_pdf(files: list, out_path) -> Path:
    """把多张图片（jpg/png/bmp/webp）合成一个 PDF，一图一页。"""
    files = [Path(f) for f in files]
    if not files:
        raise PdfToolError("请至少选一张图片")
    out = fitz.open()
    try:
        for f in files:
            if not f.exists():
                raise PdfToolError(f"找不到图片：{f}")
            # 图片尺寸不一：统一放进 A4 纸中央、等比缩放（不裁掉内容）
            img = fitz.open(str(f))
            try:
                iw, ih = img[0].rect.width, img[0].rect.height
                page = out.new_page(width=config.A4_WIDTH, height=config.A4_HEIGHT)
                margin = config.IMAGE_PAGE_MARGIN
                box = fitz.Rect(margin, margin, config.A4_WIDTH - margin,
                                config.A4_HEIGHT - margin)
                # 等比缩放到框里：取宽、高两个缩放比里小的那个
                scale = min(box.width / iw, box.height / ih)
                nw, nh = iw * scale, ih * scale
                # 在框里居中
                x0 = box.x0 + (box.width - nw) / 2
                y0 = box.y0 + (box.height - nh) / 2
                page.insert_image(fitz.Rect(x0, y0, x0 + nw, y0 + nh), filename=str(f))
            finally:
                img.close()
        out.save(str(out_path), garbage=4, deflate=True)
        return Path(out_path)
    finally:
        out.close()


# ============================================================
# 9. 加密 / 解密
# ============================================================

def encrypt_pdf(src, out_path, user_pw: str, owner_pw: str = "") -> Path:
    """给 PDF 设打开密码（用户必须输入这个密码才能打开）。"""
    user_pw = (user_pw or "").strip()
    if len(user_pw) < 4:
        raise PdfToolError("密码至少 4 位，太短等于没设")
    # 没填 owner 密码就用同一个：打开了也改不了权限，最省事的默认
    owner_pw = (owner_pw or "").strip() or user_pw
    doc = open_pdf(src)
    try:
        # permissions=0 表示不允许打印/复制/修改（只读）；要允许改就传对应常量
        doc.save(str(out_path), encryption=fitz.PDF_ENCRYPT_AES_256,
                 owner_pw=owner_pw, user_pw=user_pw, permissions=0)
        return Path(out_path)
    finally:
        doc.close()


def decrypt_pdf(src, out_path, password: str) -> Path:
    """输入密码，另存一份不带密码的文件。"""
    p = Path(src)
    if not p.exists():
        raise PdfToolError(f"找不到文件：{p}")
    doc = fitz.open(str(p))
    try:
        # authenticate 返回 0=失败，2=用户密码通过，4=拥有者密码通过
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise PdfToolError("密码不对，打不开")
        doc.save(str(out_path), garbage=4, deflate=True)
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 10. 提取文字
# ============================================================

def pdf_to_text(src, out_path, pages_spec: str = "") -> Path:
    """把 PDF 里的文字按页抽出来存成 txt（扫描件没有文字层，会抽到空）。"""
    doc = open_pdf(src)
    try:
        targets = parse_page_ranges(pages_spec, doc.page_count) if pages_spec else list(
            range(1, doc.page_count + 1))
        lines = []
        # 逐页抽文字：任何一页抽到字就算成功，全空才判成扫描件
        for p in targets:
            lines.append(f"\n===== 第 {p} 页 =====\n")
            lines.append(doc[p - 1].get_text())
        content = "".join(lines).strip()
        # 去掉页眉标记后如果啥都没剩，说明是扫描件（只有图没有文字层）。
        # 这里用「有没有出现任何一个非空白字符」来判断，不能靠长度——
        # 页眉标记本身就有字符，会永远判成「有字」。
        body_text = "".join(doc[p - 1].get_text() for p in targets).strip()
        if not body_text:
            raise PdfToolError("这份 PDF 里没有可提取的文字（可能是扫描件或图片）")
        Path(out_path).write_text(content, encoding="utf-8")
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 11. PDF 转 Word（文字可编辑的 .docx）
# ============================================================

def pdf_to_docx(src, out_path, pages_spec: str = "") -> Path:
    """把 PDF 的文字导出成可编辑的 Word 文档（只导文字，不含排版和图片）。"""
    from docx import Document  # 延迟导入：没装 python-docx 时其他功能不受影响

    doc = open_pdf(src)
    try:
        targets = parse_page_ranges(pages_spec, doc.page_count) if pages_spec else list(
            range(1, doc.page_count + 1))
        word = Document()
        got_text = False
        for p in targets:
            # 每页单独起一节，页码信息以「第 N 页」小标题的形式留着
            word.add_heading(f"第 {p} 页", level=2)
            text = doc[p - 1].get_text().strip()
            if text:
                got_text = True
                for para in text.split("\n"):
                    # 空行（连续换行）在 Word 里会变成空段落，直接跳过更干净
                    if para.strip():
                        word.add_paragraph(para.strip())
        if not got_text:
            raise PdfToolError("这份 PDF 里没有可提取的文字（可能是扫描件或图片）")
        word.save(str(out_path))
        return Path(out_path)
    finally:
        doc.close()


# ============================================================
# 12. 页面信息（给界面显示「多少页、多大」用）
# ============================================================

def pretty_size(num_bytes: int) -> str:
    """把字节数变成人话：小于 1MB 说 KB，否则说 MB。

    为什么不留「0.0 MB」：一份 3KB 的 PDF 显示成 0.0 MB，用户会以为文件坏了。
    """
    if num_bytes < 1024 * 1024:
        return f"{max(1, round(num_bytes / 1024))} KB"
    return f"{num_bytes / 1048576:.1f} MB"


def pdf_info(src) -> dict:
    """读一份 PDF 的基本信息：页数、纸张大小、是否加密。"""
    doc = open_pdf(src)
    try:
        first = doc[0].rect
        raw = Path(src).stat().st_size
        return {
            "pages": doc.page_count,
            "width": round(first.width),
            "height": round(first.height),
            # 保留字节数与 MB 两种形式：界面显示用 pretty，算比例用 MB
            "size_bytes": raw,
            "size_mb": round(raw / 1048576, 3),
            "size_text": pretty_size(raw),
        }
    finally:
        doc.close()
