# -*- coding: utf-8 -*-
"""双击启动入口：什么都不用配，直接开窗口。

为什么要这么一层：`python main.py` 能跑的地方，双击 bat 也要能跑，
所以把「当前目录加进 import 路径」和「起窗口」都收到这一个文件里。
"""
import os
import sys

# 从任意位置双击启动时，工作目录可能不在本文件所在目录；
# 先把本目录放进 import 路径，`from app import ...` 才找得到。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.ui import main  # noqa: E402  # 必须在 sys.path 调整之后再导入

if __name__ == "__main__":
    main()
