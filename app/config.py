# -*- coding: utf-8 -*-
"""全局设置：界面颜色/字号 + 各工具默认值，全部集中在这一处。

为什么单独放一份：界面和功能模块必须读同一个来源，
否则「界面显示的 150dpi」和「实际处理的 120dpi」会悄悄对不上，
用户按界面填的数字和拿到的结果不一致，比报错更难查。
"""

APP_NAME = "顺手 PDF"
TAGLINE = "本地处理 · 不上传 · 不登录 · 点一下就完"
APP_VERSION = "1.0.0"

# ---------- 界面主题（浅色） ----------
UI_FONT = "微软雅黑"
UI_FONT_SIZE = 10
WINDOW_SIZE = (1120, 760)
WINDOW_MIN_SIZE = (960, 640)

COLOR_WINDOW = "#f6f7f9"
COLOR_PANEL = "#ffffff"
COLOR_TEXT = "#1f2328"
COLOR_MUTED = "#6b7280"
COLOR_ACCENT = "#2563eb"
COLOR_ACCENT_FG = "#ffffff"
COLOR_BORDER = "#dfe3e8"
COLOR_LOG_BG = "#fbfcfd"
COLOR_OK = "#0f7b0f"
COLOR_ERR = "#b42318"

# ---------- 水印默认值 ----------
DEFAULT_WATERMARK_TEXT = "内部资料 请勿外传"
DEFAULT_WATERMARK_SIZE = 52
DEFAULT_WATERMARK_OPACITY = 0.28
DEFAULT_WATERMARK_ANGLE = 45

# 水印颜色给四档就够：太多反而没人挑。RGB 是 0~1 的浮点数（PyMuPDF 的约定）
WATERMARK_COLORS = {
    "灰色": (0.55, 0.55, 0.55),
    "红色": (0.85, 0.20, 0.20),
    "蓝色": (0.20, 0.40, 0.85),
    "黑色": (0.20, 0.20, 0.20),
}

# ---------- 页码默认值 ----------
DEFAULT_PAGENUM_TEMPLATE = "第 {n} 页 / 共 {total} 页"
DEFAULT_PAGENUM_SIZE = 10
DEFAULT_PAGENUM_START = 1

# ---------- 压缩三档 ----------
# dpi_threshold：只有「分辨率高于这个值」的图片才会被重采样，避免把小图放大变糊
# dpi_target：重采样后的目标分辨率；quality：JPEG 质量（1~100）
COMPRESS_LEVELS = {
    "轻度（小字还看得清）": {"dpi_threshold": 150, "dpi_target": 120, "quality": 78},
    "均衡（推荐）": {"dpi_threshold": 120, "dpi_target": 100, "quality": 60},
    "极限（压到最小）": {"dpi_threshold": 100, "dpi_target": 72, "quality": 42},
}
DEFAULT_COMPRESS_LEVEL = "均衡（推荐）"

# ---------- PDF 转图片的默认分辨率 ----------
# 150dpi 是「屏幕上看清楚」和「文件别太大」的折中；打印用 300 以上
DEFAULT_IMAGE_DPI = 150

# ---------- 页面旋转可选角度 ----------
ROTATE_ANGLES = ["90°", "180°", "270°"]

# ---------- 图片转 PDF 时用的纸张（A4，单位 pt）与页边距 ----------
A4_WIDTH = 595
A4_HEIGHT = 842
IMAGE_PAGE_MARGIN = 24
