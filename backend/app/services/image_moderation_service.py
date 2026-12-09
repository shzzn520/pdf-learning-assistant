"""图片上传内容审核。"""

import re

from flask import current_app

from . import ai_service

BLOCK_MESSAGE = "请上传学习有关的图片或知识"

_UNSAFE_NAME = re.compile(
    r"色情|淫秽|裸照|裸体|成人|性爱|porn|nude|sex|xxx|erotic", re.I
)
_UNRELATED_NAME = re.compile(
    r"自拍|头像|表情包|壁纸|风景|宠物|性感|meimei|selfie|meme", re.I
)


def _local_heuristic(image_bytes: bytes):
    """模型不可用时只拦截明显生活照；无法判定时允许上传。"""
    try:
        try:
            import pymupdf as fitz
        except ImportError:  # pragma: no cover
            import fitz

        doc = fitz.open(stream=image_bytes, filetype=None)
        try:
            if doc.page_count <= 0:
                return None
            page = doc[0]
            rect = page.rect
            scale = min(1.0, 320 / max(rect.width, rect.height, 1))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            samples = pix.samples
            total = pix.width * pix.height
            if not total:
                return None

            skin = white = neutral = 0
            for index in range(0, len(samples), 3):
                red, green, blue = samples[index:index + 3]
                if red > 95 and green > 40 and blue > 20 and red > green > blue and red - blue > 15:
                    skin += 1
                if red > 225 and green > 225 and blue > 225:
                    white += 1
                if max(red, green, blue) - min(red, green, blue) < 24:
                    neutral += 1

            skin_ratio = skin / total
            white_ratio = white / total
            neutral_ratio = neutral / total
            if skin_ratio > 0.45 and white_ratio < 0.25:
                return "unsafe"
            if white_ratio < 0.06 and neutral_ratio < 0.16 and skin_ratio > 0.18:
                return "unrelated"
            return None
        finally:
            doc.close()
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning("图片本地初审跳过：%s", exc)
        return None


def check_image(image_bytes: bytes, filename: str = "") -> bool:
    """判断图片是否允许上传；无法判定时不阻断学习资料上传。"""
    name = filename or ""
    if _UNSAFE_NAME.search(name) or _UNRELATED_NAME.search(name):
        return False

    label = None
    if (current_app.config.get("AI_MODE") or "mock").lower() != "mock":
        try:
            label = ai_service.moderate_image(image_bytes)
        except Exception as exc:
            current_app.logger.warning("图片模型审核不可用，改用本地初审：%s", exc)
    if label is None:
        label = _local_heuristic(image_bytes)
    return label not in ("unsafe", "unrelated")
