# -*- coding: utf-8 -*-
"""命令行入口：不打开窗口也能干活（录视频/批量处理时更方便）。

用法示例：
    python -m app.cli list
    python -m app.cli watermark 合同.pdf --text "内部资料 请勿外传" --size 52
    python -m app.cli compress 合同.pdf --level "均衡（推荐）"
    python -m app.cli merge a.pdf b.pdf c.pdf
"""
from __future__ import annotations

import sys

from app import tools as toolkit
from app.core import pdf_engine as eng


def _usage():
    """打印用法（用中文，说人话）。"""
    print("顺手 PDF 命令行\n")
    print("用法：python -m app.cli <工具> <文件...> [--参数 值 ...]\n")
    print("可用工具：")
    for t in toolkit.build_tools():
        fields = ""
        if t.fields:
            fields = "  [" + ", ".join(f"--{f.key}" for f in t.fields) + "]"
        print(f"  {t.key:<12} {t.title}{fields}")
    print("\n例：python -m app.cli watermark 合同.pdf --text 内部资料 --size 52")


def _parse(argv: list) -> tuple:
    """把命令行参数拆成「位置参数」和「--键 值」。"""
    positional, opts = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            # --key=value 和 --key value 两种写法都认
            if "=" in key:
                key, val = key.split("=", 1)
                opts[key] = val
                i += 1
            else:
                # 后面没值就当开关（空字符串），有值就取走
                if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                    opts[key] = argv[i + 1]
                    i += 2
                else:
                    opts[key] = ""
                    i += 1
        else:
            positional.append(a)
            i += 1
    return positional, opts


def main(argv=None) -> int:
    """命令行主入口；返回退出码（0 成功，1 失败），便于脚本判断。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        _usage()
        return 0

    if argv[0] == "list":
        _usage()
        return 0

    key = argv[0]
    try:
        tool = toolkit.get_tool(key)
    except KeyError:
        print(f"没有这个工具：{key}（跑 python -m app.cli list 看全部）")
        return 1

    positional, opts = _parse(argv[1:])
    if not positional:
        print("要给出文件路径")
        return 1

    # 命令行里的 --参数 直接当工具入参；没给的由 coerce_fields 补默认值
    vals = dict(opts)
    if tool.multi:
        vals["files"] = positional
    else:
        if len(positional) > 1:
            print(f"「{tool.title}」一次只处理 1 个文件，你给了 {len(positional)} 个")
            return 1
        vals["file"] = positional[0]

    try:
        vals = {**vals, **toolkit.coerce_fields(tool, vals)}
        outs = toolkit.run_tool(key, vals)
    except eng.PdfToolError as e:
        print(f"没做成：{e}")
        return 1

    print(f"完成，共 {len(outs)} 个文件：")
    for o in outs:
        print("  " + str(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
