import pymupdf as fitz


class PdfParseError(ValueError):
    pass


def chunk_pages(pages, max_chars=1200):
    if max_chars < 1:
        raise ValueError("max_chars 必须大于零")

    chunks = []
    current_parts = []
    current_length = 0
    page_start = None
    page_end = None
    page_fragment_counts = {}

    def flush():
        nonlocal current_parts, current_length, page_start, page_end
        if not current_parts:
            return
        title = (
            f"第 {page_start} 页"
            if page_start == page_end
            else f"第 {page_start}-{page_end} 页"
        )
        if page_start == page_end:
            fragment = page_fragment_counts.get(page_start, 0) + 1
            page_fragment_counts[page_start] = fragment
            if fragment > 1:
                title = f"{title}（续 {fragment}）"
        chunks.append(
            {
                "title": title,
                "content": "\n".join(current_parts),
                "page_start": page_start,
                "page_end": page_end,
            }
        )
        current_parts = []
        current_length = 0
        page_start = None
        page_end = None

    for page in pages:
        text = page["content"].strip()
        if not text:
            continue
        start = page["page_start"]
        end = page["page_end"]
        if current_parts and current_length + 1 + len(text) > max_chars:
            flush()

        remaining = text
        while remaining:
            if current_parts and current_length >= max_chars:
                flush()
            available = max_chars - current_length
            piece = remaining[:available]
            remaining = remaining[len(piece):]
            if page_start is None:
                page_start = start
            page_end = end
            current_parts.append(piece)
            current_length += len(piece)
            if remaining:
                flush()
    flush()
    return chunks


def extract_pages(file_path, max_pages=500):
    try:
        with fitz.open(file_path) as pdf:
            page_count = pdf.page_count
            if page_count > max_pages:
                raise PdfParseError(f"PDF 页数超过 {max_pages} 页限制")
            pages = []
            for page_number, page in enumerate(pdf, start=1):
                text = "\n".join(
                    line.strip()
                    for line in page.get_text("text").splitlines()
                    if line.strip()
                )
                if text:
                    pages.append(
                        {
                            "title": f"第 {page_number} 页",
                            "content": text,
                            "page_start": page_number,
                            "page_end": page_number,
                        }
                    )
    except PdfParseError:
        raise
    except (fitz.FileDataError, RuntimeError, ValueError) as error:
        raise PdfParseError("PDF 文件无法解析") from error

    if page_count == 0:
        raise PdfParseError("PDF 不包含页面")
    if not pages:
        raise PdfParseError("PDF 中未提取到可用文字，暂不支持扫描件")
    return page_count, pages
