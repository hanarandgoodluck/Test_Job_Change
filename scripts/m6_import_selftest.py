"""M6 简历导入自测：.docx / .pdf / .txt 读成纯文本，读不出来的要给出能看懂的错。

跑法：
    cd F:\\test\\Test_Job_Change
    .\\.venv\\Scripts\\python.exe scripts\\m6_import_selftest.py

现场生成测试文件（不依赖仓库里放二进制样例），跑完删临时目录。
"""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="zeqi_import_"))
os.environ["ZEQI_DATA_DIR"] = str(TMP)
os.environ["ZEQI_NO_SCHEDULER"] = "1"

from app import create_app                     # noqa: E402
from app.db import migrate                      # noqa: E402
from app.engine import docimport                # noqa: E402

PASS = 0
FAIL = 0

RESUME_TEXT = """张伟
男 | 33岁 | 重庆 | 13812345678

求职意向
测试开发工程师，期望 25-30K

专业技能
Python、pytest、JMeter、MySQL、Docker、K8s

工作经历
2021.03 - 至今 某汽车科技公司 测试经理
从 0 搭建自动化测试平台，回归时间从 3 天缩到 4 小时

教育背景
2013 - 2017 重庆大学 软件工程 本科
"""


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [ok] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def make_docx(path: Path) -> None:
    from docx import Document

    document = Document()
    for line in RESUME_TEXT.splitlines():
        document.add_paragraph(line)
    table = document.add_table(rows=2, cols=3)
    cells = [
        ("2021.03 - 至今", "某汽车科技公司", "测试经理"),
        ("2017.07 - 2021.02", "某软件公司", "测试工程师"),
    ]
    for row, values in zip(table.rows, cells):
        for cell, value in zip(row.cells, values):
            cell.text = value
    document.save(str(path))


def make_pdf(path: Path, blank: bool = False) -> None:
    import pymupdf

    document = pymupdf.open()
    page = document.new_page()
    if not blank:
        y = 72
        for line in RESUME_TEXT.splitlines():
            if line.strip():
                page.insert_text((60, y), line, fontname="china-s", fontsize=11)
            y += 18
    document.save(str(path))
    document.close()


def main() -> int:
    migrate.upgrade()
    app = create_app()
    client = app.test_client()

    docx_path = TMP / "张伟-简历.docx"
    pdf_path = TMP / "张伟-简历.pdf"
    blank_pdf = TMP / "扫描件.pdf"
    txt_path = TMP / "resume.txt"
    gbk_path = TMP / "gbk.txt"
    big_path = TMP / "huge.pdf"
    old_doc = TMP / "old.doc"
    image = TMP / "photo.png"

    make_docx(docx_path)
    make_pdf(pdf_path)
    make_pdf(blank_pdf, blank=True)
    txt_path.write_text(RESUME_TEXT, encoding="utf-8")
    gbk_path.write_bytes(RESUME_TEXT.encode("gb18030"))
    big_path.write_bytes(b"%PDF-1.4" + b"0" * (11 * 1024 * 1024))
    old_doc.write_bytes(b"\xd0\xcf\x11\xe0fakebinary")
    image.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    # ---------------- 1. docx ----------------
    section("1. .docx")
    result = docimport.extract(docx_path.name, docx_path.read_bytes())
    check("读出来了", result["chars"] > 100, str(result["chars"]))
    check("正文段落没丢", "自动化测试平台" in result["text"])
    check("表格按行展开", "某汽车科技公司 | 测试经理" in result["text"] or "| 测试经理" in result["text"],
          result["text"][-160:].replace("\n", "/"))
    check("表格有提示", any("表格" in w for w in result["warnings"]), str(result["warnings"]))

    # ---------------- 2. pdf ----------------
    section("2. .pdf")
    result = docimport.extract(pdf_path.name, pdf_path.read_bytes())
    check("文字版 PDF 读出来了", result["chars"] > 100, str(result["chars"]))
    check("中文没乱码", "测试" in result["text"], result["text"][:60])
    check("页数记录", result["pages"] == 1, str(result["pages"]))
    check("kind 是 pdf", result["kind"] == "pdf")

    try:
        docimport.extract(blank_pdf.name, blank_pdf.read_bytes())
        check("没有文字层的 PDF 报错", False, "居然没报错")
    except docimport.DocumentError as exc:
        check("没有文字层的 PDF 报错", "扫描件" in str(exc) or "文字层" in str(exc), str(exc))

    # ---------------- 3. 纯文本 ----------------
    section("3. .txt / 编码")
    result = docimport.extract(txt_path.name, txt_path.read_bytes())
    check("UTF-8 文本", "测试开发工程师" in result["text"])
    result = docimport.extract(gbk_path.name, gbk_path.read_bytes())
    check("GBK 文本自动认编码", "测试开发工程师" in result["text"], result["text"][:40])

    # ---------------- 4. 拒绝的分支 ----------------
    section("4. 该拒绝的")
    for name, path, keyword in [
        (".doc 提示另存", old_doc, ".docx"),
        (".png 不支持", image, "只支持"),
        ("超大文件被挡", big_path, "10MB"),
    ]:
        try:
            docimport.extract(path.name, path.read_bytes())
            check(name, False, "居然没报错")
        except docimport.DocumentError as exc:
            check(name, keyword in str(exc), str(exc))

    try:
        docimport.extract("empty.txt", b"")
        check("空文件报错", False)
    except docimport.DocumentError as exc:
        check("空文件报错", "空" in str(exc), str(exc))

    try:
        docimport.extract("tiny.txt", "太短".encode("utf-8"))
        check("读出来字太少报错", False)
    except docimport.DocumentError as exc:
        check("读出来字太少报错", "太少" in str(exc), str(exc))

    # ---------------- 5. 接口 ----------------
    section("5. 接口 /api/resumes/import")
    resp = client.post(
        "/api/resumes/import",
        data={"file": (io.BytesIO(docx_path.read_bytes()), docx_path.name)},
        content_type="multipart/form-data",
    ).get_json()
    check("docx 导入成功", resp["code"] == 0, str(resp)[:140])
    check("接口顺带给了拆解结果", len(resp["data"]["sections"]) >= 3, str(resp["data"]["sections"])[:120])
    check("接口认出技能", "Python" in resp["data"]["skills"], str(resp["data"]["skills"]))
    check("建议名字去掉后缀", resp["data"]["suggest_name"] == "张伟-简历", resp["data"]["suggest_name"])

    resp = client.post(
        "/api/resumes/import",
        data={"file": (io.BytesIO(blank_pdf.read_bytes()), blank_pdf.name)},
        content_type="multipart/form-data",
    ).get_json()
    check("扫描件走错误分支", resp["code"] != 0, str(resp))
    check("错误消息是给人看的", "文字层" in (resp.get("message") or ""), str(resp.get("message")))

    resp = client.post("/api/resumes/import", data={}, content_type="multipart/form-data").get_json()
    check("没传文件报错", resp["code"] != 0)

    # 导入只是读出草稿，不该自己建记录
    check("导入不落库", client.get("/api/resumes").get_json()["data"]["total"] == 0)

    # 读出来的文本能直接喂给建库接口
    imported = client.post(
        "/api/resumes/import",
        data={"file": (io.BytesIO(pdf_path.read_bytes()), pdf_path.name)},
        content_type="multipart/form-data",
    ).get_json()["data"]
    created = client.post("/api/resumes", json={"name": "导入的", "raw_text": imported["text"]}).get_json()
    check("导入文本能直接存成简历", created["code"] == 0, str(created)[:120])
    check("存下来的板块数一致", len(created["data"]["resume"]["sections"]) == len(imported["sections"]),
          f'{len(created["data"]["resume"]["sections"])} vs {len(imported["sections"])}')

    print(f"\n结果：{PASS} 通过，{FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)