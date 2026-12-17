# -*- coding: utf-8 -*-
"""网页端：浏览器打开就能用，不用装任何东西。

为什么除了双击窗口之外还要有网页端：
    1) 录视频时浏览器里操作「拖文件 → 点一下 → 下载」更好看、更好讲；
    2) 手机上（连着家里电脑）也能用，不想再装客户端；
    3) 别人拿到链接就能试，不用先装 Python。

怎么跑：python -m app.web  （默认 127.0.0.1:8000，只监听本机）
"""
from __future__ import annotations

import io
import os
import shutil
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from flask import Flask, jsonify, request, send_file

from app import config
from app import tools as toolkit
from app.core import pdf_engine as eng

# 上传大小上限：一份「大」PDF 也就几十兆，50MB 够用；再大就不该走网页端了
MAX_UPLOAD_MB = 50

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

# 结果文件放这儿，按「一次处理 = 一个 id」分目录，隔一段时间自动清
JOBS_ROOT = Path(tempfile.gettempdir()) / "shunshou_pdf_jobs"
JOBS_ROOT.mkdir(parents=True, exist_ok=True)
JOB_TTL_SECONDS = 3600        # 结果留 1 小时，够录视频、够下载，不占盘


# ============================================================
# 清理：别让临时文件越堆越多
# ============================================================

def cleanup_old_jobs():
    """删掉 1 小时前的处理结果目录。"""
    now = time.time()
    for d in JOBS_ROOT.iterdir():
        # 只动自己的目录，别的文件不碰
        if not d.is_dir():
            continue
        try:
            if now - d.stat().st_mtime > JOB_TTL_SECONDS:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            # 删不掉（比如正被打开）就下次再删，不影响这次请求
            continue


# ============================================================
# 页面
# ============================================================

@app.get("/")
def index():
    """单页应用：工具清单直接塞进 HTML，前端不用再请求一次。"""
    page = (Path(__file__).parent / "web_page.html").read_text(encoding="utf-8")
    # 工具清单来自同一份 build_tools()，所以网页和窗口上的工具永远一致
    import json
    meta = [{
        "key": t.key, "title": t.title, "desc": t.desc,
        "file_label": t.file_label, "multi": t.multi, "accept": t.accept,
        "fields": [{"key": f.key, "label": f.label, "default": f.default,
                    "kind": f.kind, "options": f.options, "hint": f.hint}
                   for f in t.fields],
    } for t in toolkit.build_tools()]
    return page.replace("__TOOLS_JSON__", json.dumps(meta, ensure_ascii=False)) \
               .replace("__APP_NAME__", config.APP_NAME) \
               .replace("__TAGLINE__", config.TAGLINE) \
               .replace("__VERSION__", config.APP_VERSION)


# ============================================================
# 处理
# ============================================================

@app.post("/api/run")
def api_run():
    """接住表单：工具 key + 上传的文件 + 参数 → 处理 → 返回结果清单。"""
    cleanup_old_jobs()

    key = request.form.get("tool", "").strip()
    try:
        tool = toolkit.get_tool(key)
    except KeyError:
        return jsonify(ok=False, error=f"没有这个工具：{key}"), 400

    uploads = request.files.getlist("files")
    if not uploads:
        return jsonify(ok=False, error="没有收到文件"), 400

    # 一次处理单独一个目录：进来的原文件、出去的成品都在这儿，
    # 处理完整个目录打包给用户下载，互不干扰
    job_id = uuid.uuid4().hex[:12]
    job_dir = JOBS_ROOT / job_id
    in_dir = job_dir / "in"
    out_dir = job_dir / "out"
    in_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)

    saved = []
    try:
        for f in uploads:
            # 文件名只取最后一段，防「../../xx」这种越界路径
            name = os.path.basename(f.filename or "upload")
            if not name:
                continue
            target = in_dir / name
            f.save(str(target))
            saved.append(str(target))

        if not saved:
            return jsonify(ok=False, error="上传的文件名都是空的"), 400

        # 把参数按工具定义转成数字；参数不对直接告诉用户哪一项错了
        raw = {k: v for k, v in request.form.items() if k != "tool"}
        try:
            vals = toolkit.coerce_fields(tool, raw)
        except eng.PdfToolError as e:
            return jsonify(ok=False, error=str(e)), 400

        if tool.multi:
            vals["files"] = saved
        else:
            if len(saved) > 1:
                return jsonify(ok=False, error=f"「{tool.title}」一次只能处理 1 个文件"), 400
            vals["file"] = saved[0]

        try:
            outs = toolkit.run_tool(key, vals)
        except eng.PdfToolError as e:
            # 业务错误：人话，直接给用户
            return jsonify(ok=False, error=str(e)), 400

        # 把结果搬到 out/，顺便改名（去掉临时目录里的随机路径感）
        results = []
        for idx, o in enumerate(outs):
            src = Path(o)
            if not src.exists():
                continue
            # 转图片会产出一个文件夹：整个搬过去
            if src.is_dir():
                dst = out_dir / src.name
                shutil.copytree(src, dst, dirs_exist_ok=True)
                results.append({"name": src.name + "/", "dir": True})
            else:
                dst = out_dir / src.name
                if dst.exists():
                    dst = out_dir / f"{src.stem}_{idx}{src.suffix}"
                shutil.copy2(src, dst)
                results.append({
                    "name": dst.name,
                    "size": dst.stat().st_size,
                    "size_text": eng.pretty_size(dst.stat().st_size),
                })

        # 下载用：单个文件直接给，多个或文件夹打个 zip
        items = [p for p in out_dir.rglob("*") if p.is_file()]
        if len(items) == 1:
            dl_url = f"/download/{job_id}?single=1"
        else:
            dl_url = f"/download/{job_id}"

        return jsonify(ok=True, job=job_id, results=results, download=dl_url)

    finally:
        # 上传的原文件不用留（结果在 out/ 里）；删了省盘，也避免「源文件被改」
        shutil.rmtree(in_dir, ignore_errors=True)


@app.get("/download/<job_id>")
def download(job_id: str):
    """下载结果：只有一个文件就直接给文件，多个文件打成一个 zip。"""
    # job_id 只允许十六进制，防止拿它去拼别的路径
    if not all(c in "0123456789abcdef" for c in job_id) or len(job_id) > 32:
        return jsonify(ok=False, error="文件名不对"), 400

    job_dir = JOBS_ROOT / job_id / "out"
    if not job_dir.exists():
        return jsonify(ok=False, error="结果已过期，请重新处理一下"), 404

    items = [p for p in job_dir.rglob("*") if p.is_file()]
    if not items:
        return jsonify(ok=False, error="这次没有产出文件"), 404

    single = request.args.get("single") == "1" and len(items) == 1
    if single:
        return send_file(str(items[0]), as_attachment=True, download_name=items[0].name)

    # 多个文件：内存里打个 zip 一起给
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in items:
            z.write(str(p), arcname=str(p.relative_to(job_dir)))
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=f"{config.APP_NAME}_结果.zip",
                     mimetype="application/zip")


@app.post("/api/cleanup")
def api_cleanup():
    """手动清一次临时文件（网页上「清空」按钮用）。"""
    cleanup_old_jobs()
    return jsonify(ok=True)


def main(host: str = "127.0.0.1", port: int = 8000):
    """起服务。默认只监听本机——要手机访问用 --host 0.0.0.0。"""
    print(f"{config.APP_NAME} 网页端：http://{host}:{port}")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    main(args.host, args.port)
