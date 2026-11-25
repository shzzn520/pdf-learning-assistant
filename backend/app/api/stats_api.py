"""统计与打卡接口：首页概览、学习统计、每日打卡与连续天数。"""
from datetime import timedelta

from flask import Blueprint, g

from ..errors import ok
from ..extensions import db
from ..models import AnswerRecord, Checkin, Course, Document, Favorite, ReviewTask, utcnow
from ..services.auth_service import login_required

bp = Blueprint("stats", __name__)


@bp.get("/statistics/summary")
@login_required
def summary():
    uid = g.current_user.id
    now = utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_answers = db.session.query(AnswerRecord).filter_by(user_id=uid).count()
    correct_answers = db.session.query(AnswerRecord).filter_by(user_id=uid, is_correct=True).count()
    accuracy = round(correct_answers * 100 / total_answers, 1) if total_answers else 0.0
    today_review = db.session.query(ReviewTask).filter(
        ReviewTask.user_id == uid, ReviewTask.status == "pending", ReviewTask.due_at <= now
    ).count()
    favorites = db.session.query(Favorite).filter_by(user_id=uid).count()

    # 各课程学习进度：已解析文档数 / 文档总数
    courses = db.session.query(Course).filter_by(user_id=uid, deleted_at=None).all()
    course_progress = []
    for c in courses:
        docs = [d for d in c.documents if d.deleted_at is None]
        parsed = sum(1 for d in docs if d.status == "parsed")
        course_progress.append({
            "course_id": c.id, "name": c.name,
            "document_total": len(docs), "parsed_total": parsed,
            "progress": round(parsed * 100 / len(docs), 1) if docs else 0.0,
        })

    recent = db.session.query(Course).filter_by(user_id=uid, deleted_at=None).order_by(Course.id.desc()).limit(5).all()
    checkin_dates = [r.checkin_date for r in db.session.query(Checkin).filter_by(user_id=uid).all()]
    today_checked = now.date() in checkin_dates

    return ok({
        "today_review_count": today_review,
        "today_checked": today_checked,
        "total_answers": total_answers,
        "accuracy": accuracy,
        "favorite_count": favorites,
        "total_learning_days": len(checkin_dates),
        "continuous_days": _continuous_days(checkin_dates, now.date()),
        "recent_courses": [{"id": c.id, "name": c.name} for c in recent],
        "course_progress": course_progress,
    })


@bp.post("/checkin")
@login_required
def checkin():
    """每日打卡（幂等）：同日重复打卡返回已打卡。"""
    uid = g.current_user.id
    today = utcnow().date()
    existing = db.session.query(Checkin).filter_by(user_id=uid, checkin_date=today).first()
    if existing is None:
        db.session.add(Checkin(user_id=uid, checkin_date=today))
        db.session.commit()
    dates = [r.checkin_date for r in db.session.query(Checkin).filter_by(user_id=uid).all()]
    return ok({"checked": True, "continuous_days": _continuous_days(dates, today)})


def _continuous_days(dates, today):
    """连续打卡天数（从今天或昨天往前数）。"""
    if not dates:
        return 0
    s = set(dates)
    cursor = today if today in s else today - timedelta(days=1)
    if cursor not in s:
        return 0
    count = 0
    while cursor in s:
        count += 1
        cursor -= timedelta(days=1)
    return count
