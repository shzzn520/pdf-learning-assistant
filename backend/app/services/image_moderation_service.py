"""图片上传内容审核。

两层过滤：
1. 文件名黑名单：无需模型即可拦住明显的违规/无关命名；
2. 视觉模型判定：把图片归为 study / unsafe / unrelated；
   模型通道不可用时退回保守的像素启发式（只拦非常明确的生活照），
   避免审核服务故障阻断正常学习资料上传。
"""

import io
import re

from flask import current_app

from . import ai_service

BLOCK_MESSAGE = "请上传学习有关的图片或知识"

# 明显低俗/色情的文件名（含常见中英文缩写）
_UNSAFE_NAME = re.compile(r"色情|淫秽|裸照|裸体|成人|性爱|porn|nude|sex|xxx|erotic", re.I)
# 明显与学习无关的文件名
_UNRELATED_NAME = re.compile(r"自拍|头像|表情包|壁纸|风景|宠物|性感|meimei|selfie|meme", re.I)


def _local_heuristic(image_bytes: bytes):
    """模型不可用时的保守兜底：仅识别高肤色占比的生活照。

    返回 'unsafe' / 'unrelated' / None；None 表示无法判定，按允许处理。
    """
    try:
        try:
            import pymupdf as fitz
        except ImportError:  # pragma: no cover - 兼容旧版包名
            import fitz

        doc = fitz.open(stream=image_bytes, filetype=None)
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

        skin = 0
        white = 0
        neutral = 0
        for i in range(0, len(samples), 3):
            r, g, b = samples[i], samples[i + 1], samples[i + 2]
            if r > 95 and g > 40 and b > 20 and r > g > b and (r - b) > 15:
                skin += 1
            if r > 225 and g > 225 and b > 225:
                white += 1
            if max(r, g, b) - min(r, g, b) < 24:
                neutral += 1

        skin_ratio = skin / total
        white_ratio = white / total
        neutral_ratio = neutral / total
        if skin_ratio > 0.45 and white_ratio < 0.25:
            return "unsafe"
        # 彩色生活照：几乎无白底、无中性色，同时存在较明显肤色
        if white_ratio < 0.06 and neutral_ratio < 0.16 and skin_ratio > 0.18:
            return "unrelated"
        return None
    except Exception as exc:  # pragma: no cover - 审核兜底不能影响上传
        current_app.logger.warning("图片本地初审跳过：%s", exc)
        return None


def check_image(image_bytes: bytes, filename: str = "") -> bool:
    """判断图片是否允许上传；不允许时由调用方抛 BizError(IMAGE_REJECTED)。"""
    name = filename or ""
    if _UNSAFE_NAME.search(name) or _UNRELATED_NAME.search(name):
        return False

    label = None
    # Mock 模式（答辩默认）不触发外部模型调用，避免断网时卡住上传。
    if (current_app.config.get("AI_MODE") or "mock").lower() != "mock":
        try:
            label = ai_service.moderate_image(image_bytes)
        except Exception as exc:
            # 审核通道故障只记录日志，退回本地启发式，不阻断正常上传
            current_app.logger.warning("图片模型审核不可用，改用本地初审：%s", exc)
    if label is None:
        label = _local_heuristic(image_bytes)

    return label not in ("unsafe", "unrelated")
