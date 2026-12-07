"""文档解析服务：按文件类型分派解析，统一输出「页/节/图」文本列表。

支持五类来源（PRD 5/9 原将 OCR 与非 PDF 列为范围外，经确认纳入本期）：
1. PDF    —— PyMuPDF 提取文字；文字不足（扫描件）时自动转图片走 OCR
2. DOCX   —— python-docx 提取段落与表格，按标题层级分节
3. Markdown —— 自研标题解析，按 `#` 层级分节
4. 图片   —— PNG/JPG/JPEG/WEBP/BMP/GIF，视觉模型 OCR + 图表语义理解
5. 纯文本 —— 页面粘贴的正文，按空行分段

统一约定：返回的每个元素是一「页」（PDF 为真实页）、「节」（docx/md 为章节）、
一「图」（单张图片）或一「段」（粘贴的纯文本）。
下游知识点抽取只消费文本列表，无需感知来源类型。
"""

import io
import os
import re
from typing import List, Tuple

try:                       # PyMuPDF 1.24+ 推荐新包名
    import pymupdf
except ImportError:        # 兼容旧版
    import fitz as pymupdf

from ..errors import BizError, ErrorCode

# 有效文字少于该阈值视为扫描件/空文档（沿用 pdf_service 的历史阈值）
MIN_TEXT_CHARS = 20

# 对外展示的支持格式（比扩展名清单更易读）
SUPPORTED_HINT = "PDF、Word(.docx)、Markdown(.md)、纯文本(.txt)、图片(.png/.jpg/.webp)"

# 允许上传的扩展名 → 内部格式标识
SUPPORTED_EXTENSIONS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".md": "md",
    ".txt": "text",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".bmp": "image",
    ".gif": "image",
}

# 各格式的魔数特征（防改扩展名）
_MAGIC = {
    "pdf": (b"%PDF",),
    "docx": (b"PK\x03\x04",),          # OOXML 是 zip 容器
    "image": (
        b"\x89PNG\r\n\x1a\n",          # PNG
        b"\xff\xd8\xff",              # JPEG
        b"RIFF",                       # WEBP（容器，后续再校验 WEBP 标记）
        b"BM",                         # BMP
        b"GIF8",                       # GIF
    ),
}

# WEBP 需要额外确认容器内的 WEBP 标记（RIFF 也用于 WAV/AVI）
_WEBP_MARK = b"WEBP"

# 图片识别前的最大边长（像素）。手机照片常达 4000px，缩到 2000px 可显著降低
# base64 体积与模型耗时，同时保留可读文字精度（实测 2000px 内识别准确）。
IMAGE_MAX_SIDE = 2000

# 图片识别时的目标渲染 DPI（图片按像素尺寸解释，与 PDF 页不同）
IMAGE_DPI = 150


def detect_format(filename: str, head: bytes) -> str:
    """按扩展名 + 文件头判定真实格式，判定失败抛 1008。

    扩展名优先；但小程序 chooseImage 返回的临时路径没有扩展名
    （如 wxfile://tmp_xxx），此时按魔数嗅探真实类型。
    """
    ext = os.path.splitext(filename or "")[1].lower()
    fmt = SUPPORTED_EXTENSIONS.get(ext)

    if fmt is None:
        # 只有「完全没有扩展名」才按魔数嗅探（小程序 chooseImage 的临时路径如此）；
        # 若文件名带了不支持的扩展名，说明用户传的就是别的格式，必须拒绝，
        # 否则 pptx（同样是 zip 容器）会被误判成 docx。
        if not ext:
            sniffed = _sniff_format(head)
            if sniffed:
                return sniffed
            raise BizError(
                ErrorCode.PDF_INVALID,
                f"无法识别文件类型，仅支持 {SUPPORTED_HINT}",
                400,
            )
        raise BizError(ErrorCode.PDF_INVALID, f"仅支持 {SUPPORTED_HINT}", 400)

    if fmt == "md":
        # 纯文本格式，UTF-8 编码即可；不强制校验魔数（Markdown 无固定头）
        return fmt

    if fmt == "text":
        # .txt 同样无固定头，交给解析层做编码识别；这里只挡住明显的二进制
        if b"\x00" in head:
            raise BizError(ErrorCode.PDF_INVALID, "这不是纯文本文件", 400)
        return fmt

    for magic in _MAGIC.get(fmt, ()):
        if head.startswith(magic):
            if fmt == "image" and magic == b"RIFF" and _WEBP_MARK not in head[:16]:
                # RIFF 容器还可能是 WAV/AVI，必须确认是 WEBP
                raise BizError(ErrorCode.PDF_INVALID, "文件格式与扩展名不符，可能已损坏或被改扩展名", 400)
            return fmt

    if fmt == "docx" and head.startswith(b"\xd0\xcf\x11\xe0"):
        raise BizError(
            ErrorCode.PDF_INVALID,
            "这是旧版 .doc 格式，请另存为 .docx 后再上传",
            400,
        )
    raise BizError(ErrorCode.PDF_INVALID, "文件格式与扩展名不符，可能已损坏或被改扩展名", 400)


def _sniff_format(head: bytes) -> str:
    """仅凭文件头嗅探格式（用于无扩展名的场景）。识别不出返回 None。"""
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        return "docx"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if head.startswith(b"\xff\xd8\xff"):
        return "image"
    if head.startswith(b"RIFF") and _WEBP_MARK in head[:16]:
        return "image"
    if head.startswith(b"BM"):
        return "image"
    if head.startswith(b"GIF8"):
        return "image"
    return None


def validate_upload(filename: str, size: int, head: bytes, max_bytes: int) -> str:
    """上传前置校验：扩展名、大小、文件头三者缺一不可。返回判定出的格式。"""
    if not filename:
        raise BizError(ErrorCode.PDF_INVALID, "缺少文件名", 400)
    if size <= 0:
        raise BizError(ErrorCode.PDF_INVALID, "文件内容为空", 400)
    if size > max_bytes:
        raise BizError(
            ErrorCode.FILE_TOO_LARGE,
            f"文件超过 {max_bytes // (1024 * 1024)}MB 限制",
            413,
        )
    return detect_format(filename, head)


# --------------------------------------------------------------------------- #
# OCR 结果归一化
# --------------------------------------------------------------------------- #
# 视觉模型对空白页常返回「（图片中无可识别的文字）」这类说明，而不是空串。
# 若把它当作正文，空白扫描件会被误判为解析成功，并污染后续知识点与出题。
_NO_TEXT_HINT = re.compile(
    r"(无可识别的文字|没有可识别的文字|未识别到.{0,4}文字|未能识别.{0,4}文字|"
    r"没有文字|无文字|空白页|图片为空|无内容|"
    r"no\s+(?:readable\s+)?text|blank\s+page|empty\s+image)",
    re.IGNORECASE,
)


def _ocr_text_or_empty(text: str) -> str:
    """把模型的「无文字」占位回复归一为空串，保留正常识别结果。

    仅当整段回复很短、命中无内容提示且不含冒号/换行时才判空；
    这样不会误杀「无文字，但图中表格为……」这类包含有效内容的混合输出。
    """
    value = (text or "").strip()
    if not value:
        return ""
    if len(value) <= 60 and _NO_TEXT_HINT.search(value) and not any(
        ch in value for ch in "：:\n"
    ):
        return ""
    return value


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

def _pdf_pages(path: str) -> List[str]:
    """提取 PDF 每页文字；扫描件（文字不足）自动 OCR 补齐。"""
    if not os.path.exists(path):
        raise BizError(ErrorCode.PDF_INVALID, "文件不存在或已损坏", 400)

    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "PDF 无法打开，文件可能已损坏或加密", 400) from exc

    try:
        if doc.needs_pass:
            raise BizError(ErrorCode.PDF_INVALID, "PDF 已加密，请上传未加密文件", 400)
        if doc.page_count <= 0:
            raise BizError(ErrorCode.PDF_INVALID, "PDF 没有有效页面", 400)
        pages = [(page.get_text("text") or "") for page in doc]
    except BizError:
        raise
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "PDF 解析失败，请更换文件", 400) from exc
    finally:
        doc.close()

    # 文字太少 → 判定为扫描件，走 OCR
    total_chars = sum(len(p.strip()) for p in pages)
    if total_chars < MIN_TEXT_CHARS:
        return _ocr_pdf(path)

    return pages


def _ocr_pdf(path: str) -> List[str]:
    """把 PDF 逐页渲染为图片，调用视觉模型识别文字。"""
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "PDF 无法打开，文件可能已损坏或加密", 400) from exc

    try:
        results: List[str] = []
        for index, page in enumerate(doc):
            try:
                pix = page.get_pixmap(dpi=150)
                image_bytes = pix.tobytes("png")
            except Exception:
                results.append("")
                continue
            text = ocr_image(image_bytes)
            results.append(_ocr_text_or_empty(text))
        if not any(text.strip() for text in results):
            raise BizError(
                ErrorCode.PDF_INVALID,
                "未提取到有效文字，且 OCR 识别失败，请确认文件清晰或上传文字版",
                422,
            )
        return results
    finally:
        doc.close()


# --------------------------------------------------------------------------- #
# OCR（视觉模型）
# --------------------------------------------------------------------------- #

def ocr_image(image_bytes: bytes, describe_visual: bool = False) -> str:
    """调用 WorkBuddy 视觉模型识别图片中的文字，返回纯文本。

    describe_visual=True 时，除文字外还让模型理解图中图表/示意图的含义，
    用于「拍照学习资料」场景（图里的对比表、结构图也是考点）。
    """
    from . import ai_service

    return ai_service.vision_ocr(image_bytes, describe_visual=describe_visual)


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #

_HEADING_RE = re.compile(r"^\s*Heading\s*(\d+)\s*$", re.IGNORECASE)


def _docx_sections(data: bytes) -> List[str]:
    """提取 docx 文本并按标题分节；表格内容按行拼入当前节。"""
    try:
        import docx  # 延迟导入：未装 python-docx 时也能跑 pdf/md
    except ImportError as exc:
        raise BizError(
            ErrorCode.PDF_INVALID,
            "服务器缺少 Word 解析依赖（python-docx），请改用 PDF 或 Markdown",
            500,
        ) from exc

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "Word 文件无法解析，可能已损坏", 400) from exc

    sections: List[str] = []
    current: List[str] = []
    current_heading = ""

    def flush():
        """当前节落袋：有标题或正文才产出，避免产生大量空节。"""
        body = "\n".join(line for line in current if line.strip()).strip()
        if not body and not current_heading:
            return
        head = f"{current_heading}\n" if current_heading else ""
        sections.append((head + body).strip())

    for para in document.paragraphs:
        text = (para.text or "").strip()
        style_name = (para.style.name if para.style is not None else "") or ""
        is_heading = bool(_HEADING_RE.match(style_name)) or style_name.lower() in (
            "title", "subtitle",
        ) or style_name.lower().startswith("heading")

        if is_heading and text:
            flush()
            current = []
            current_heading = text
            continue

        if text:
            current.append(text)

    flush()

    # 表格按行拼进末尾（表格常是重点内容，如对比表）
    for table in document.tables:
        rows = []
        for row in table.rows:
            cells = [(c.text or "").strip() for c in row.cells]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            if sections:
                sections[-1] = sections[-1] + "\n" + "\n".join(rows)
            else:
                sections.append("\n".join(rows))

    cleaned = [s for s in (x.strip() for x in sections) if s]
    if not cleaned:
        raise BizError(ErrorCode.PDF_INVALID, "Word 文档中没有可解析的文字内容", 422)
    return cleaned


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def _md_sections(text: str) -> List[str]:
    """按 Markdown 标题层级分节；无标题时按空行分段。"""
    sections: List[str] = []
    current: List[str] = []
    current_heading = ""

    def flush():
        body = "\n".join(current).strip()
        if not body and not current_heading:
            return
        head = f"{current_heading}\n" if current_heading else ""
        sections.append((head + body).strip())

    for line in text.splitlines():
        matched = _MD_HEADING_RE.match(line)
        if matched:
            flush()
            current = []
            current_heading = matched.group(2).strip()
            continue
        current.append(line.rstrip())

    flush()

    cleaned = [s for s in (x.strip() for x in sections) if s]
    if not cleaned:
        raise BizError(ErrorCode.PDF_INVALID, "Markdown 文档中没有可解析的文字内容", 422)
    return cleaned


# --------------------------------------------------------------------------- #
# 图片（视觉模型 OCR + 图表语义）
# --------------------------------------------------------------------------- #

def _normalize_image(path: str) -> bytes:
    """打开图片并规范化为 PNG 字节：超长边等比缩放到 IMAGE_MAX_SIDE 以内。

    手机照片动辄 4000×3000，直接 base64 上传体积大且模型耗时高；
    缩到 2000px 以内实测文字识别精度不受影响。
    """
    if not os.path.exists(path):
        raise BizError(ErrorCode.PDF_INVALID, "文件不存在或已损坏", 400)

    try:
        img = pymupdf.open(path)
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "图片无法打开，可能已损坏或格式不支持", 400) from exc

    try:
        if img.page_count <= 0:
            raise BizError(ErrorCode.PDF_INVALID, "图片没有有效内容", 400)
        page = img[0]
        rect = page.rect
        longest = max(rect.width, rect.height) or 1
        zoom = min(1.0, IMAGE_MAX_SIDE / longest)
        # 低于 1 像素的极端图片会触发缩放异常
        if zoom <= 0:
            raise BizError(ErrorCode.PDF_INVALID, "图片尺寸无效", 400)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
        return pix.tobytes("png")
    except BizError:
        raise
    except Exception as exc:
        raise BizError(ErrorCode.PDF_INVALID, "图片解析失败，请更换文件", 400) from exc
    finally:
        img.close()


def _image_pages(path: str) -> List[str]:
    """识别单张图片：提取文字 + 理解图表语义，返回单元素列表（一张图 = 一「图」）。"""
    png_bytes = _normalize_image(path)
    # 先归一化「无文字」占位回复再判空，避免空白图被当作有效内容
    text = _ocr_text_or_empty(ocr_image(png_bytes, describe_visual=True))
    if not text:
        raise BizError(
            ErrorCode.PDF_INVALID,
            "未能从图片中识别出文字，请确认图片清晰、光照正常",
            422,
        )
    return [_clean_ocr_output(text)]


# 模型按「文字内容 / 图示说明」分段输出时留下的标记，需要清理，
# 否则这些标签会混进知识点正文，污染摘要与出题。
_OCR_SECTION_MARKERS = (
    "第一部分「文字内容」",
    "第二部分「图示说明」",
    "第一部分:",
    "第二部分:",
    "文字内容：",
    "图示说明：",
)


def _clean_ocr_output(text: str) -> str:
    """去掉 OCR 结果里的分段标记，保留正文。"""
    cleaned = text
    for marker in _OCR_SECTION_MARKERS:
        cleaned = cleaned.replace(marker, "")
    # 清理因删标记而留下的空行、孤立冒号与多余空白
    lines = []
    for line in cleaned.splitlines():
        line = line.rstrip()
        # 删标记后可能只剩一个冒号，这类残片直接丢弃
        if line.strip() in ("：", ":"):
            continue
        lines.append(line)
    joined = "\n".join(lines)
    while "\n\n\n" in joined:
        joined = joined.replace("\n\n\n", "\n\n")
    return joined.strip()


# --------------------------------------------------------------------------- #
# 纯文本（页面粘贴）
# --------------------------------------------------------------------------- #

def _text_sections(data: bytes) -> List[str]:
    """把粘贴的纯文本按空行分段，作为独立「段」列表。"""
    text = _decode_text(data)
    sections = [block.strip() for block in re.split(r"\n\s*\n+", text) if block.strip()]
    if not sections:
        raise BizError(ErrorCode.PDF_INVALID, "文本内容为空", 422)
    return sections


def _decode_text(data: bytes) -> str:
    """按 UTF-8 / UTF-8-BOM / GBK 依次尝试解码纯文本。"""
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise BizError(ErrorCode.PDF_INVALID, "文本编码无法识别，请使用 UTF-8", 400)


# --------------------------------------------------------------------------- #
# 统一入口
# --------------------------------------------------------------------------- #

def parse_document(path: str, fmt: str, raw_data: bytes = None) -> Tuple[List[str], int]:
    """按格式解析文档，返回 (页/节/图/段文本列表, 数量)。

    - pdf：真实页
    - docx / md：章节
    - image：单张图片（一「图」）
    - text：粘贴文本按空行分段（一「段」）
    """
    if fmt == "pdf":
        pages = _pdf_pages(path)
        return pages, len(pages)

    if fmt == "docx":
        if raw_data is None:
            with open(path, "rb") as fp:
                raw_data = fp.read()
        sections = _docx_sections(raw_data)
        return sections, len(sections)

    if fmt == "md":
        if raw_data is None:
            with open(path, "rb") as fp:
                raw_data = fp.read()
        try:
            text = raw_data.decode("utf-8")
        except UnicodeDecodeError:
            # 兼容 GBK 等中文编码
            try:
                text = raw_data.decode("gbk")
            except UnicodeDecodeError as exc:
                raise BizError(
                    ErrorCode.PDF_INVALID, "Markdown 文件编码无法识别，请另存为 UTF-8", 400
                ) from exc
        sections = _md_sections(text)
        return sections, len(sections)

    if fmt == "image":
        pages = _image_pages(path)
        return pages, len(pages)

    if fmt == "text":
        if raw_data is None:
            with open(path, "rb") as fp:
                raw_data = fp.read()
        sections = _text_sections(raw_data)
        return sections, len(sections)

    raise BizError(ErrorCode.PDF_INVALID, "不支持的文件格式", 400)
