from datetime import timedelta

from app import db
from app.models import ReviewTask, utc_now


def schedule_review(
    *, user_id, knowledge_point_id, accuracy, average_confidence
):
    now = utc_now()
    if accuracy >= 0.8 and average_confidence >= 4:
        quality = 5
    elif accuracy >= 0.8:
        quality = 4
    elif accuracy >= 0.6:
        quality = 3
    else:
        quality = 1

    task = ReviewTask.query.filter_by(
        user_id=user_id, knowledge_point_id=knowledge_point_id
    ).one_or_none()
    if task is None:
        task = ReviewTask(
            user_id=user_id,
            knowledge_point_id=knowledge_point_id,
            due_at=now,
            ease_factor=2.5,
        )
        db.session.add(task)

    if quality < 3:
        task.repetitions = 0
        task.interval_days = 1
    elif task.repetitions == 0:
        task.interval_days = 1
        task.repetitions = 1
    elif task.repetitions == 1:
        task.interval_days = 6
        task.repetitions = 2
    else:
        task.interval_days = max(
            1, round(task.interval_days * task.ease_factor)
        )
        task.repetitions += 1

    task.ease_factor = max(
        1.3,
        task.ease_factor
        + 0.1
        - (5 - quality) * (0.08 + (5 - quality) * 0.02),
    )
    task.last_quality = quality
    task.due_at = now + timedelta(days=task.interval_days)
    return task
