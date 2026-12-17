# -*- coding: utf-8 -*-
"""skill 入口：让 AI 直接调「顺手 PDF」的 14 个工具。

为什么包一层而不是让 AI 记 14 条命令：
    skill 只需要把「工具名 + 文件 + 参数」转成引擎调用，
    这样新增工具时 skill 不用改——只会 list 出新的。

怎么找到项目本体（按顺序试）：
    1) 环境变量 SHUNSHOU_PDF_HOME
    2) 本脚本往上两级（仓库里的 skill/scripts/ 结构）
    3) 默认 D:\\deepseek工作区\\shunshou-pdf
"""
import os
import sys
from pathlib import Path

# ---------- 找到「顺手 PDF」项目本体 ----------
def _find_project() -> Path:
    """返回项目根目录（含 app/ 的那一层）。"""
    cands = []
    env = os.environ.get("SHUNSHOU_PDF_HOME")
    if env:
        cands.append(Path(env))
    # 本文件在 <repo>/skill/scripts/pdf.py → 往上两级就是 repo
    here = Path(__file__).resolve()
    cands.append(here.parents[2])
    cands.append(here.parents[1])
    cands.append(Path(r"D:\deepseek工作区\shunshou-pdf"))
    for c in cands:
        if (c / "app" / "tools.py").exists():
            return c
    raise SystemExit("找不到『顺手 PDF』项目目录；请设置环境变量 SHUNSHOU_PDF_HOME 指向它")


ROOT = _find_project()
sys.path.insert(0, str(ROOT))

from app import tools as toolkit          # noqa: E402
from app.core import pdf_engine as eng     # noqa: E402


def cmd_list(args):
    """列出所有工具和它们的参数（给 AI 自己看）。"""
    for t in toolkit.build_tools():
        print(f"{t.key:<14} {t.title}")
        if t.fields:
            for f in t.fields:
                print(f"    --{f.key:<10} {f.label}  默认={f.default!r}"
                      + (f"  可选={f.options}" if f.options else ""))
    return 0


def main(argv=None):
    """命令行风格：pdf <工具> <文件> [--参数 值]。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help", "list"):
        return cmd_list(argv)

    key = argv[0]
    try:
        tool = toolkit.get_tool(key)
    except KeyError:
        print(f"没有这个工具：{key}")
        return 1

    # 解析 --key 值（也认 --key=值）
    positional, opts = [], {}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            k = a[2:]
            if "=" in k:
                k, v = k.split("=", 1)
                opts[k] = v
                i += 1
            elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                opts[k] = argv[i + 1]
                i += 2
            else:
                opts[k] = ""
                i += 1
        else:
            positional.append(a)
            i += 1

    if not positional:
        print("要给出文件路径")
        return 1

    vals = dict(opts)
    if tool.multi:
        vals["files"] = positional
    else:
        vals["file"] = positional[0]

    try:
        vals = {**vals, **toolkit.coerce_fields(tool, vals)}
        outs = toolkit.run_tool(key, vals)
    except eng.PdfToolError as e:
        print(f"没做成：{e}")
        return 1

    print(f"完成，共 {len(outs)} 个：")
    for o in outs:
        print("  " + str(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
