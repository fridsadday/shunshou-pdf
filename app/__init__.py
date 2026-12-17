# -*- coding: utf-8 -*-
"""顺手 PDF —— 打包结构说明。

app/           程序本体
  config.py    界面外观 + 各工具默认值（所有数字都在这儿）
  ui.py        窗口 + 各工具页（只管收参数、显示结果）
  core/pdf_engine.py   真正的处理逻辑（不依赖界面，可单独测试）
tests/         自动化测试（跑 python -m pytest tests）
"""
