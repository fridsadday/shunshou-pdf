# -*- coding: utf-8 -*-
"""网页端测试：用 Flask 自带的测试客户端，不用真起服务器。

验三件：首页出得来（工具清单注入成功）、上传能处理并返回结果、
下载链接能拿回文件；以及 400 的人话错误。
"""
import io
import sys
from pathlib import Path

import fitz
import pytest
from werkzeug.datastructures import MultiDict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import web, tools  # noqa: E402
from app.core import pdf_engine as eng  # noqa: E402


def make_pdf_bytes(pages=2):
    """在内存里造一份 PDF，直接当上传文件用。"""
    doc = fitz.open()
    for i in range(1, pages + 1):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), f"第{i}页 测试", fontname="china-s", fontsize=14)
    raw = doc.tobytes()
    doc.close()
    return raw


@pytest.fixture
def client():
    web.app.config["TESTING"] = True
    return web.app.test_client()


def upload(client, tool_key, files, **params):
    """把「工具 + 若干文件 + 参数」拼成一次表单提交。

    多个文件必须用同一个字段名 files（后端 getlist("files")），
    所以用 MultiDict 才能把同名 key 传多次。
    """
    payload = MultiDict([("tool", tool_key)])
    for k, v in params.items():
        payload.add(k, v)
    for name, raw in files:
        payload.add("files", (io.BytesIO(raw), name))
    return client.post("/api/run", data=payload, content_type="multipart/form-data")


def test_index_renders_工具清单(client):
    """首页把 14 个工具都注入进去了，页面里能搜到。"""
    r = client.get("/")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    # 每个工具的标题都该出现在页面里（说明清单注入成功）
    for t in tools.build_tools():
        assert t.title in html
    assert "顺手 PDF" in html


def test_run_watermark_ok(client):
    """水印：上传 → 处理 → 结果里有文件、有下载链接。"""
    r = upload(client, "watermark", [("合同.pdf", make_pdf_bytes())],
               text="内部资料 请勿外传", size="40", opacity="0.3", angle="45",
               color="灰色", pages="")
    j = r.get_json()
    assert r.status_code == 200 and j["ok"], j
    assert j["results"], "应该至少有一个结果文件"
    assert j["download"].startswith("/download/")
    # 把下载链接拉一遍：应该 200 且是 PDF
    d = client.get(j["download"])
    assert d.status_code == 200
    assert d.data[:4] == b"%PDF"


def test_run_compress_ok(client):
    """压缩：结果文件名带 _压缩。"""
    r = upload(client, "compress", [("大文件.pdf", make_pdf_bytes(3))],
               level="均衡（推荐）")
    j = r.get_json()
    assert j["ok"]
    assert any("_压缩" in x["name"] for x in j["results"])


def test_run_no_file(client):
    """反例：没传文件 → 400 + 人话。"""
    r = client.post("/api/run", data={"tool": "compress"})
    assert r.status_code == 400
    assert "没有收到文件" in r.get_json()["error"]


def test_run_unknown_tool(client):
    """反例：工具 key 不存在 → 400。"""
    r = upload(client, "not-a-tool", [("a.pdf", make_pdf_bytes())])
    assert r.status_code == 400
    assert "没有这个工具" in r.get_json()["error"]


def test_run_business_error_is_human(client):
    """反例：业务错误（加密密码太短）要返回人话，不是 500。"""
    r = upload(client, "encrypt", [("a.pdf", make_pdf_bytes())], password="12")
    assert r.status_code == 400
    assert "至少 4 位" in r.get_json()["error"]


def test_run_multi_file_on_single_tool(client):
    """反例：单文件工具塞两个文件 → 400。"""
    r = upload(client, "compress", [("a.pdf", make_pdf_bytes()), ("b.pdf", make_pdf_bytes())])
    assert r.status_code == 400
    assert "一次只能处理 1 个文件" in r.get_json()["error"]


def test_download_bad_job_id(client):
    """反例：假的 job 编号 → 404 人话。"""
    r = client.get("/download/deadbeef0000")
    assert r.status_code == 404
    assert "过期" in r.get_json()["error"]


def test_merge_multi_and_zip(client):
    """合并两个文件 → 一个结果，走单文件下载。"""
    r = upload(client, "merge", [("a.pdf", make_pdf_bytes(2)), ("b.pdf", make_pdf_bytes(1))])
    j = r.get_json()
    assert j["ok"] and len(j["results"]) == 1
    d = client.get(j["download"])
    assert d.status_code == 200 and d.data[:4] == b"%PDF"


def test_split_out_multi_download(client):
    """拆分出多个结果时：下载应该是一个 zip。"""
    r = upload(client, "split", [("a.pdf", make_pdf_bytes(4))], pages="1-2,3-4")
    j = r.get_json()
    assert j["ok"] and len(j["results"]) == 2
    d = client.get(j["download"])
    assert d.status_code == 200
    # zip 文件头是 PK
    assert d.data[:2] == b"PK"
