"""知识点落库：PDF 分段 → AI 生成 → 校验 → 写库（含页码范围、摘要）。"""
from ..models import KnowledgePoint
from ..services import ai_service, pdf_service


def build_knowledge_from_pdf(document) -> list[KnowledgePoint]:
    """同步执行 PDF 解析与知识点生成（MVP 同步，后续可切 Celery）。"""
    pages = pdf_service.extract_pages(document.file_path)
    if not pdf_service.has_extractable_text(pages):
        raise pdf_service.PdfParseError("未提取到可识别文字，疑似扫描件；首版仅支持文字型 PDF")
    chunks = pdf_service.split_into_chunks(pages)
    if not chunks:
        raise pdf_service.PdfParseError("PDF 未解析出可用文本分段")

    generated = ai_service.generate_knowledge(chunks)
    result = []
    for item in generated:
        kp = KnowledgePoint(
            document_id=document.id,
            title=item.title,
            content=item.content,
            summary=item.summary,
            page_start=item.page_start if item.page_start is not None else chunks[0]["page_start"],
            page_end=item.page_end if item.page_end is not None else chunks[0]["page_end"],
            section_title=item.section_title,
        )
        result.append(kp)
    return result
