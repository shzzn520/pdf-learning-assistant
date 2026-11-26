"""PDF 解析服务：校验文件头、逐页提取文字，扫描件与加密件优雅失败。"""

import os
from typing import List, Tuple

try:                       # PyMuPDF 1.24+ 推荐新包名
    import pymupdf
except ImportError:        # 兼容旧版
    import fitz as pymupdf

from ..errors import BizError, ErrorCode

# 有效文字少于该阈值视为扫描件/空文档（AGENTS：不假设 PDF 一定有文字）
MIN_TEXT_CHARS = 20


def validate_upload(filename: str, size: int, head: bytes, max_bytes: int) -> None:
    """上传前置校验：扩展名、大小、文件头三者缺一不可。"""
    if not filename or not filename.lower().endswith(".pdf"):
        raise BizError(ErrorCode.PDF_INVALID, "仅支持 PDF 文件", 400)
    if size <= 0:
        raise BizError(ErrorCode.PDF_INVALID, "文件内容为空", 400)
    if size > max_bytes:
        raise BizError(
            ErrorCode.FILE_TOO_LARGE,
            f"文件超过 {max_bytes // (1024 * 1024)}MB 限制",
            413,
        )
    if not head.startswith(b"%PDF"):
        raise BizError(ErrorCode.PDF_INVALID, "文件头不是 %PDF，可能已损坏或被改扩展名", 400)


def extract_pages(path: str) -> Tuple[List[str], int]:
    """逐页提取文本，返回 (每页文本, 总页数)。"""
    if not os.path.exists(path):
        raise BizError(ErrorCode.PDF_INVALID, "文件不存在或已损坏", 400)

    try:
        doc = pymupdf.open(path)
    except Exception as exc:                     # 损坏、加密、非 PDF
        raise BizError(ErrorCode.PDF_INVALID, "PDF 无法打开，文件可能已损坏或加密", 400) from exc

    try:
        if doc.needs_pass:
            raise BizError(ErrorCode.PDF_INVALID, "PDF 已加密，请上传未加密文件", 400)
        page_count = doc.page_count
        if page_count <= 0:
            raise BizError(ErrorCode.PDF_INVALID, "PDF 没有有效页面", 400)
        pages = [(page.get_text("text") or "") for page in doc]
    except BizError:
        raise
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "PDF 解析失败，请更换文件", 400) from exc
    finally:
        doc.close()

    total_chars = sum(len(p.strip()) for p in pages)
    if total_chars < MIN_TEXT_CHARS:
        raise BizError(
            ErrorCode.PDF_INVALID,
            "未提取到有效文字，可能是扫描版 PDF，请先 OCR 或上传文字型 PDF",
            422,
        )
    return pages, page_count
