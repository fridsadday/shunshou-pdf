# -*- coding: utf-8 -*-
"""工具清单 + 每个工具「拿到参数之后干什么」——桌面窗、网页、命令行三端共用这一个来源。

为什么从 ui.py 里抽出来：
    同一份能力要给三种入口用（双击窗口 / 浏览器 / 命令行 / Skill），
    如果清单写在 ui.py 里，网页和命令行就得把 14 个工具的描述再抄一遍，
    以后加一个工具要改三处、改漏一处就「网页有、窗口没有」。
    抽出来之后：加工具只改这一个文件。

这个文件不许 import tkinter —— 命令行和网页在没有图形界面的机器上也要能跑。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from app import config
from app.core import pdf_engine as eng


@dataclass
class FieldSpec:
    """一个参数：界面怎么显示、默认值多少、要不要转成数字。"""

    key: str
    label: str
    default: str = ""
    kind: str = "entry"       # entry | combo | password
    options: list = field(default_factory=list)
    hint: str = ""
    # "int" / "float"：命令行和网页传进来的都是字符串，统一在这里转
    convert: str = ""


@dataclass
class ToolSpec:
    """一个工具的全部描述。前端只认这几个字段，不用知道内部实现。"""

    key: str
    title: str
    desc: str
    file_label: str
    action: object                      # callable(vals: dict) -> list[Path]
    multi: bool = False                  # 是否可一次选多个文件
    accept: str = ".pdf"                 # 网页 <input accept> 与文件过滤用
    is_pdf: bool = True                  # 选完之后要不要读页数/大小
    fields: list = field(default_factory=list)


# ============================================================
# 每个工具的动作：吃 dict，吐结果文件路径列表
# 统一约定：输出写在源文件旁边，名字带后缀，绝不覆盖原文件
# ============================================================

def act_merge(v: dict) -> list:
    """合并：按选的顺序合成一个。"""
    files = v["files"]
    out = eng.make_output_path(files[0], "_合并")
    return [eng.merge_pdfs(files, out)]


def act_split(v: dict) -> list:
    """拆分：按页码段切成多个文件，放在原文件旁边。"""
    src = v["file"]
    out_dir = os.path.dirname(src) or "."
    return eng.split_pdf(src, out_dir, v["pages"])


def act_extract(v: dict) -> list:
    """提取：只留选中的页。"""
    out = eng.make_output_path(v["file"], "_提取")
    return [eng.extract_pages(v["file"], out, v["pages"])]


def act_delete(v: dict) -> list:
    """删页：去掉选中的页。"""
    out = eng.make_output_path(v["file"], "_删页")
    return [eng.delete_pages(v["file"], out, v["pages"])]


def act_rotate(v: dict) -> list:
    """旋转：下拉里的 90° 这类文字去掉度数再传下去。"""
    out = eng.make_output_path(v["file"], "_旋转")
    angle = int(str(v["angle"]).replace("°", ""))
    return [eng.rotate_pages(v["file"], out, angle, v.get("pages", ""))]


def act_compress(v: dict) -> list:
    """压缩：按档位压。"""
    out = eng.make_output_path(v["file"], "_压缩")
    return [eng.compress_pdf(v["file"], out, v["level"])]


def act_watermark(v: dict) -> list:
    """加水印。"""
    out = eng.make_output_path(v["file"], "_水印")
    return [eng.add_watermark(v["file"], out, v["text"], int(v["size"]),
                              float(v["opacity"]), int(v["angle"]),
                              v["color"], v.get("pages", ""))]


def act_pagenum(v: dict) -> list:
    """加页码。"""
    out = eng.make_output_path(v["file"], "_页码")
    return [eng.add_page_numbers(v["file"], out, v["template"],
                                  int(v["size"]), int(v["start"]))]


def act_to_images(v: dict) -> list:
    """PDF 转图片：每页一张，放进原文件旁边的同名文件夹。"""
    src = v["file"]
    out_dir = os.path.join(os.path.dirname(src) or ".",
                           os.path.splitext(os.path.basename(src))[0] + "_图片")
    os.makedirs(out_dir, exist_ok=True)
    fmt = "jpg" if str(v.get("format", "PNG")).upper() == "JPG" else "png"
    return eng.pdf_to_images(src, out_dir, int(v["dpi"]), fmt, v.get("pages", ""))


def act_images_to_pdf(v: dict) -> list:
    """图片转 PDF：一图一页。"""
    out = eng.make_output_path(v["files"][0], "_图片转PDF")
    return [eng.images_to_pdf(v["files"], out)]


def act_encrypt(v: dict) -> list:
    """加密：设打开密码。"""
    out = eng.make_output_path(v["file"], "_加密")
    return [eng.encrypt_pdf(v["file"], out, v["password"])]


def act_decrypt(v: dict) -> list:
    """解密：输对密码，另存一份没有密码的。"""
    out = eng.make_output_path(v["file"], "_解密")
    return [eng.decrypt_pdf(v["file"], out, v["password"])]


def act_to_text(v: dict) -> list:
    """提取文字：输出 .txt。"""
    out = eng.make_output_path(v["file"], "_文字", ".txt")
    return [eng.pdf_to_text(v["file"], out, v.get("pages", ""))]


def act_to_docx(v: dict) -> list:
    """转 Word：输出 .docx。"""
    out = eng.make_output_path(v["file"], "_转Word", ".docx")
    return [eng.pdf_to_docx(v["file"], out, v.get("pages", ""))]


# ============================================================
# 工具清单（顺序就是界面上的顺序）
# ============================================================

def build_tools() -> list:
    """返回 14 个工具的完整描述。加新工具只改这个列表。"""
    return [
        ToolSpec("merge", "合并 PDF", "几个 PDF 合成一个，顺序按你选的来。",
                 "选要合并的 PDF（可多选）", act_merge, multi=True),
        ToolSpec("split", "拆分 PDF",
                 "按页切成多个文件。页码写法：1-3,4-6（逗号隔开 = 每个文件一份）。",
                 "选一个 PDF", act_split,
                 fields=[FieldSpec("pages", "怎么切", "1-3,4-6", hint="留空 = 每页一个文件")]),
        ToolSpec("extract", "提取指定页", "只留你要的那几页，另存一份新文件。",
                 "选一个 PDF", act_extract,
                 fields=[FieldSpec("pages", "要哪几页", "1-3", hint="例如：1-3,5,8-")]),
        ToolSpec("delete", "删除指定页", "把不要的页删掉，剩下的另存一份。",
                 "选一个 PDF", act_delete,
                 fields=[FieldSpec("pages", "删哪几页", "1", hint="例如：2,5-7")]),
        ToolSpec("rotate", "旋转页面", "整份或其中几页转 90/180/270 度。",
                 "选一个 PDF", act_rotate,
                 fields=[
                     FieldSpec("angle", "转多少度", "90°", kind="combo",
                               options=list(config.ROTATE_ANGLES)),
                     FieldSpec("pages", "转哪几页", "", hint="留空 = 整份都转"),
                 ]),
        ToolSpec("compress", "压缩 PDF", "把图片压小，文字不动。适合微信/邮件发不出去的大文件。",
                 "选一个 PDF", act_compress,
                 fields=[FieldSpec("level", "压缩力度", config.DEFAULT_COMPRESS_LEVEL,
                                   kind="combo", options=list(config.COMPRESS_LEVELS.keys()))]),
        ToolSpec("watermark", "加水印", "每页居中盖一行斜着的字，比如「内部资料 请勿外传」。",
                 "选一个 PDF", act_watermark,
                 fields=[
                     FieldSpec("text", "水印文字", config.DEFAULT_WATERMARK_TEXT),
                     FieldSpec("size", "字号", str(config.DEFAULT_WATERMARK_SIZE), convert="int"),
                     FieldSpec("opacity", "透明度", str(config.DEFAULT_WATERMARK_OPACITY),
                               hint="0~1，越小越淡", convert="float"),
                     FieldSpec("angle", "倾斜角度", str(config.DEFAULT_WATERMARK_ANGLE),
                               convert="int"),
                     FieldSpec("color", "颜色", "灰色", kind="combo",
                               options=list(config.WATERMARK_COLORS.keys())),
                     FieldSpec("pages", "哪几页", "", hint="留空 = 每页都有"),
                 ]),
        ToolSpec("pagenum", "加页码", "每页底部居中加页码，{n} 是当前页，{total} 是总页数。",
                 "选一个 PDF", act_pagenum,
                 fields=[
                     FieldSpec("template", "页码文字", config.DEFAULT_PAGENUM_TEMPLATE),
                     FieldSpec("size", "字号", str(config.DEFAULT_PAGENUM_SIZE), convert="int"),
                     FieldSpec("start", "从几开始", str(config.DEFAULT_PAGENUM_START), convert="int"),
                 ]),
        ToolSpec("to_images", "PDF 转图片", "每页导出一张图片，放在原文件旁边的同名文件夹里。",
                 "选一个 PDF", act_to_images,
                 fields=[
                     FieldSpec("dpi", "清晰度 (dpi)", str(config.DEFAULT_IMAGE_DPI),
                               hint="商品详情图 150，印刷 300", convert="int"),
                     FieldSpec("format", "格式", "PNG", kind="combo", options=["PNG", "JPG"]),
                     FieldSpec("pages", "哪几页", "", hint="留空 = 全部页"),
                 ]),
        ToolSpec("images_to_pdf", "图片转 PDF", "多张图片合成一个 PDF，一张一页，自动缩放居中不裁图。",
                 "选图片（可多选）", act_images_to_pdf, multi=True,
                 accept=".png,.jpg,.jpeg,.bmp,.webp,.tif,.tiff", is_pdf=False),
        ToolSpec("encrypt", "加密 PDF", "给 PDF 设一个打开密码（AES-256）。",
                 "选一个 PDF", act_encrypt,
                 fields=[FieldSpec("password", "打开密码", "", kind="password", hint="至少 4 位")]),
        ToolSpec("decrypt", "解密 PDF", "输入密码，另存一份不带密码的。",
                 "选一个带密码的 PDF", act_decrypt,
                 fields=[FieldSpec("password", "密码", "", kind="password")]),
        ToolSpec("to_text", "提取文字", "把 PDF 里的文字导出成 txt（扫描件没有文字层，抽不出来）。",
                 "选一个 PDF", act_to_text,
                 fields=[FieldSpec("pages", "哪几页", "", hint="留空 = 全部页")]),
        ToolSpec("to_docx", "PDF 转 Word", "把文字导出成可编辑的 Word（只带文字，不带原排版和图片）。",
                 "选一个 PDF", act_to_docx,
                 fields=[FieldSpec("pages", "哪几页", "", hint="留空 = 全部页")]),
    ]


def get_tool(key: str) -> ToolSpec:
    """按 key 取一个工具；网页和命令行都靠它。取不到直接报人话。"""
    for t in build_tools():
        if t.key == key:
            return t
    raise KeyError(f"没有这个工具：{key}")


def coerce_fields(tool: ToolSpec, raw: dict) -> dict:
    """把「全是字符串」的入参转成数字，缺的用默认值补上。

    网页表单和命令行送进来的都是字符串（"52"），引擎要的是 int；
    转换集中在这里，三个入口就不会各转各的、转出三种结果。
    """
    out = {}
    for f in tool.fields:
        val = raw.get(f.key, None)
        # 没传（网页里是空字符串也算没传）就用默认值
        if val is None or val == "":
            val = f.default
        if f.convert == "int":
            try:
                val = int(float(val))          # "52.0" 也认，网页数字框常见
            except (TypeError, ValueError):
                raise eng.PdfToolError(f"「{f.label}」要填数字，收到：{raw.get(f.key)!r}")
        elif f.convert == "float":
            try:
                val = float(val)
            except (TypeError, ValueError):
                raise eng.PdfToolError(f"「{f.label}」要填数字，收到：{raw.get(f.key)!r}")
        out[f.key] = val
    return out


def run_tool(key: str, vals: dict) -> list:
    """三端共用的唯一入口：工具 key + 入参 → 结果文件列表。

    网页、命令行、Skill 都调它，保证「同样的输入得到同样的结果」。
    """
    tool = get_tool(key)
    return tool.action(vals)
