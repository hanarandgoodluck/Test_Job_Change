"""简历文件导入：把 .docx / .pdf / .txt 读成纯文本，交给 resume.parse 拆解。

只做「取出文字」这一件事，不解析排版、不做 OCR：
- PDF 没有文字层（扫描件、图片导出的）直接报错，不硬猜；
- 老式 .doc 是二进制复合文档，标准库读不动，提示另存为 .docx；
- 表格里的内容按行展开、单元格之间用 ` | ` 分隔，这样「工作经历」那种表格式简历
  不会整段丢掉。

读出来的文本一定会先给人看一眼再入库（前端是「带出草稿 → 确认保存」），
因为 PDF 的断行和双栏顺序只有人眼能判对错。
"""

from __future__ import annotations

import io
import re
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024  # 10MB，简历不会比这更大
SUFFIXES = {".txt", ".md", ".markdown", ".docx", ".pdf"}


class DocumentError(Exception):
    """读不出来，消息直接给用户看。"""


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u3000", " ").replace("\u00a0", " ")
    text = text.replace("\ufeff", "").replace("\u200b", "")
    lines = [line.rstrip() for line in text.split("\n")]
    out: list[str] = []
    blank = 0
    for line in lines:
        if line.strip():
            blank = 0
            out.append(line)
        else:
            blank += 1
            if blank <= 1:  # 连续空行压成一个
                out.append("")
    return "\n".join(out).strip()


def _from_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentError("这个文本文件编码认不出来。用 UTF-8 另存一份再试。")


def _from_docx(data: bytes) -> tuple[str, list[str]]:
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("服务端没装 python-docx，跑一次 pip install -r requirements.txt") from exc

    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:  # 加密、损坏、其实不是 docx
        raise DocumentError(f"这个 .docx 打不开（{type(exc).__name__}）。如果设了打开密码，先去掉密码再导。") from exc

    lines: list[str] = []
    table_rows = 0
    body = document.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            text = Paragraph(child, document).text.strip()
            if text:
                lines.append(text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, document)
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                merged = " | ".join(c for c in cells if c)
                if merged:
                    lines.append(merged)
                    table_rows += 1

    warnings = []
    if table_rows:
        warnings.append(f"表格内容按行展开（{table_rows} 行），单元格之间用 | 分隔，格式化表格可能有点错位。")
    return "\n".join(lines), warnings


def _from_pdf(data: bytes) -> tuple[str, list[str], int]:
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("服务端没装 pymupdf，跑一次 pip install -r requirements.txt") from exc

    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentError(f"这个 PDF 打不开（{type(exc).__name__}）。文件可能下载不完整。") from exc

    if document.needs_pass:
        raise DocumentError("这个 PDF 有打开密码，先解锁再导。")

    pages = document.page_count
    texts: list[str] = []
    empty_pages: list[int] = []
    for index, page in enumerate(document):
        text = page.get_text("text") or ""
        if len(re.sub(r"\s", "", text)) < 10:
            empty_pages.append(index + 1)
        texts.append(text)
    document.close()

    body = "\n".join(texts)
    plain_chars = len(re.sub(r"\s", "", body))
    # 每页平均不到 20 个字，基本可以断定没有文字层
    if plain_chars < max(20, pages * 20):
        raise DocumentError(
            "这份 PDF 里没有文字层——多半是扫描件或图片导出的，导进来也只是一堆空白。"
            "得用 Word 原件，或者找个能 OCR 的工具先转成文字。"
        )

    warnings = []
    if empty_pages:
        warnings.append(
            f"第 {'、'.join(str(p) for p in empty_pages[:5])} 页几乎没有文字（可能是扫描页或纯图片页），已跳过。"
        )
    if pages > 1:
        warnings.append("多页 PDF 是按页顺序拼的，双栏排版可能串行——导完先看一眼对不对。")
    return body, warnings, pages


def extract(filename: str, data: bytes) -> dict:
    """把文件读成纯文本。读不出来抛 DocumentError，消息直接展示给用户。"""
    if not data:
        raise DocumentError("这个文件是空的")

    suffix = Path(filename or "").suffix.lower()
    if suffix == ".doc":
        raise DocumentError("老式 .doc 是二进制格式，读不准。用 Word 打开「另存为」.docx 再导。")
    if suffix not in SUFFIXES:
        raise DocumentError(f"只支持 .docx / .pdf / .txt / .md，这个是 {suffix or '没有后缀'} 的文件。")
    if len(data) > MAX_BYTES:
        raise DocumentError(f"文件 {len(data) / 1024 / 1024:.1f}MB，超过 10MB 上限了——简历不该这么大。")

    warnings: list[str] = []
    pages = 0
    if suffix == ".pdf":
        raw, warnings, pages = _from_pdf(data)
        kind = "pdf"
    elif suffix == ".docx":
        raw, warnings = _from_docx(data)
        kind = "docx"
    else:
        raw = _from_text(data)
        kind = "text"

    text = _clean(raw)
    chars = len(re.sub(r"\s", "", text))
    if chars < 20:
        raise DocumentError("读出来的字太少（不到 20 个），大概是空文件或者内容其实是图片。")

    if kind == "docx" and chars < 200:
        warnings.append("这份 Word 读出来只有一点字，检查一下是不是把简历做成了截图插进去的。")

    return {
        "filename": Path(filename).name,
        "kind": kind,
        "pages": pages,
        "chars": chars,
        "text": text,
        "warnings": warnings,
    }