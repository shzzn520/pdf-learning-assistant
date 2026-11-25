"""PDF 解析：PyMuPDF 按页提取文字，清洗与分段（TechDesign 6 / PRD 4.2）。

AGENTS：不把 PDF 二进制写入 MySQL；首版只保证文字型 PDF，不把 OCR 作为核心依赖。
解析失败抛出 PdfParseError，由上层转换为 status=failed 并保存 error_message。
"""
import re

from ..errors import ERR_PDF, ApiError


class PdfParseError(Exception):
    pass


def extract_pages(file_path: str) -> list[dict]:
    """返回 [{"page": 页码(1起), "text": 文本}]；无文字页保留但 text 为空。"""
    try:
        import pymupdf as fitz  # PyMuPDF（新版推荐导入名，避免 fitz 弃用告警）
    except ImportError as exc:  # pragma: no cover - 环境未安装依赖时给出明确提示
        raise ApiError(ERR_PDF, "服务端缺少 PDF 解析依赖 PyMuPDF", 500) from exc

    try:
        doc = fitz.open(file_path)
    except Exception as exc:
        raise PdfParseError(f"无法打开 PDF：{exc}") from exc

    pages = []
    try:
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            pages.append({"page": idx, "text": text})
    finally:
        doc.close()

    if not pages:
        raise PdfParseError("PDF 没有任何页面")
    return pages


def clean_text(text: str) -> str:
    """基础清洗：统一空白、去页眉页脚式空行。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def has_extractable_text(pages: list[dict], min_chars: int = 20) -> bool:
    """判断是否含可提取文字（低于阈值视为疑似扫描件）。"""
    return sum(len(clean_text(p["text"])) for p in pages) >= min_chars


def split_into_chunks(pages: list[dict], max_chars: int = 1200) -> list[dict]:
    """按页内固定字数切分，保留页码范围与章节标题（TechDesign 6：清洗和分段）。"""
    chunks = []
    for p in pages:
        text = clean_text(p["text"])
        if not text:
            continue
        paragraphs = [x.strip() for x in re.split(r"\n{2,}", text) if x.strip()]
        buf = ""
        section_title = None
        for para in paragraphs:
            if len(para) <= 40 and not para.endswith(("。", "；", "：", ".", ";")) and section_title is None:
                section_title = para  # 短独立行视为小标题
            if len(buf) + len(para) + 1 > max_chars and buf:
                chunks.append({
                    "text": buf.strip(),
                    "page_start": p["page"],
                    "page_end": p["page"],
                    "section_title": section_title,
                })
                buf = ""
                section_title = None
            buf += para + "\n"
        if buf.strip():
            chunks.append({
                "text": buf.strip(),
                "page_start": p["page"],
                "page_end": p["page"],
                "section_title": section_title,
            })
    return chunks
