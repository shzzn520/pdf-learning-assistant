"""数据库持久化的文档解析队列与轻量 worker。"""

import threading
import uuid
from datetime import timedelta

from sqlalchemy import or_, update

from .extensions import db
from .models import Document, ParseJob, utcnow

_LEASE = timedelta(minutes=30)


def start_worker(app) -> None:
    """在配置允许时启动单进程轮询器；多进程通过数据库条件更新竞争任务。"""
    if not app.config.get("PARSE_WORKER_ENABLED", True):
        return
    if app.extensions.get("parse_worker") is not None:
        return

    stop_event = threading.Event()
    thread = threading.Thread(
        target=run_worker,
        args=(app, stop_event),
        name="document-parse-worker",
        daemon=True,
    )
    app.extensions["parse_worker"] = {"thread": thread, "stop_event": stop_event}
    thread.start()


def stop_worker(app, timeout: float = 2.0) -> None:
    """测试与进程关闭时停止内嵌 worker。"""
    worker = app.extensions.get("parse_worker")
    if not worker:
        return
    worker["stop_event"].set()
    worker["thread"].join(timeout=timeout)
    app.extensions.pop("parse_worker", None)


def run_worker(app, stop_event: threading.Event = None) -> None:
    """轮询并处理数据库任务；可由应用内线程或独立 worker 进程调用。"""
    stop_event = stop_event or threading.Event()
    interval = max(0.1, float(app.config.get("PARSE_WORKER_POLL_SECONDS", 1)))
    while not stop_event.is_set():
        try:
            processed = process_next_job(app)
        except Exception:
            app.logger.exception("解析 worker 轮询失败")
            processed = False
        if not processed:
            stop_event.wait(interval)


def process_next_job(app) -> bool:
    """领取并执行一个任务；没有可运行任务时返回 False。"""
    with app.app_context():
        now = utcnow()
        claimable = or_(
            (ParseJob.status == ParseJob.STATUS_QUEUED)
            & (ParseJob.next_attempt_at <= now),
            (ParseJob.status == ParseJob.STATUS_RUNNING)
            & (ParseJob.lease_until < now),
        )
        job_id = db.session.execute(
            db.select(ParseJob.id)
            .where(claimable)
            .order_by(ParseJob.created_at.asc(), ParseJob.id.asc())
            .limit(1)
        ).scalar_one_or_none()
        if job_id is None:
            return False

        claimed = db.session.execute(
            update(ParseJob)
            .where(ParseJob.id == job_id, claimable)
            .values(
                status=ParseJob.STATUS_RUNNING,
                attempts=ParseJob.attempts + 1,
                lease_until=now + _LEASE,
                last_error=None,
            )
        )
        db.session.commit()
        if claimed.rowcount != 1:
            return False

        job = db.session.get(ParseJob, job_id)
        document = db.session.get(Document, job.document_id) if job else None
        if document is None or document.deleted_at is not None:
            _finish(job, ParseJob.STATUS_CANCELLED, "文档已删除")
            return True

        try:
            if not document.file_path:
                raise OSError("解析文件已不存在")
            import os

            path = os.path.join(app.config["UPLOAD_FOLDER"], document.file_path)
            with open(path, "rb") as source:
                raw_data = source.read()

            from .services import document_service

            document_service._parse(document, raw_data=raw_data)
            db.session.expire_all()
            job = db.session.get(ParseJob, job_id)
            document = db.session.get(Document, job.document_id)
            if document is None or document.deleted_at is not None:
                if document is not None:
                    document_service.purge_document_related(document)
                _finish(job, ParseJob.STATUS_CANCELLED, "文档已删除")
                return True

            if document.status == Document.STATUS_PARSED:
                _finish(job, ParseJob.STATUS_COMPLETED, None)
            elif _is_transient(document.error_message) and job.attempts < job.max_attempts:
                _retry(job, document, document.error_message)
            else:
                _finish(job, ParseJob.STATUS_FAILED, document.error_message or "解析失败")
            return True
        except Exception as exc:
            db.session.rollback()
            app.logger.exception("解析任务异常 job_id=%s", job_id)
            job = db.session.get(ParseJob, job_id)
            document = db.session.get(Document, job.document_id) if job else None
            message = f"解析任务异常：{exc.__class__.__name__}"
            if job and document and job.attempts < job.max_attempts:
                _retry(job, document, message)
            elif job:
                if document and document.deleted_at is None:
                    document.status = Document.STATUS_FAILED
                    document.error_message = message
                _finish(job, ParseJob.STATUS_FAILED, message)
            return True


def _is_transient(message: str) -> bool:
    text = (message or "").lower()
    return any(token in text for token in (
        "连接失败", "超时", "网络", "服务返回 5", "服务返回 429", "被中断",
        "urlerror", "timeouterror",
    ))


def _retry(job: ParseJob, document: Document, message: str) -> None:
    delay = min(300, 5 * (2 ** max(0, job.attempts - 1)))
    job.status = ParseJob.STATUS_QUEUED
    job.next_attempt_at = utcnow() + timedelta(seconds=delay)
    job.lease_until = None
    job.last_error = (message or "解析失败")[:500]
    document.status = Document.STATUS_PARSING
    document.error_message = None
    db.session.commit()


def _finish(job: ParseJob, status: str, message: str = None) -> None:
    if job is None:
        return
    job.status = status
    job.lease_until = None
    job.last_error = (message or "")[:500] or None
    job.completed_at = utcnow()
    db.session.commit()
