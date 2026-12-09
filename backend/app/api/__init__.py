"""接口蓝图注册：全部挂在 /api/v1 下（AGENTS 后端规范）。"""

from .admin_api import bp as admin_bp
from .auth_api import bp as auth_bp
from .chat_api import bp as chat_bp
from .course_api import bp as course_bp
from .document_api import bp as document_bp
from .knowledge_api import bp as knowledge_bp
from .learning_api import bp as learning_bp
from .notification_api import bp as notification_bp
from .question_api import bp as question_bp
from .review_api import bp as review_bp
from .social_api import bp as social_bp
from .stats_api import bp as stats_bp

BLUEPRINTS = (
    admin_bp,
    auth_bp,
    chat_bp,
    course_bp,
    document_bp,
    knowledge_bp,
    learning_bp,
    notification_bp,
    question_bp,
    review_bp,
    social_bp,
    stats_bp,
)


def register_blueprints(app, prefix: str = "/api/v1") -> None:
    """统一注册，避免每个蓝图各自拼前缀。"""
    for bp in BLUEPRINTS:
        app.register_blueprint(bp, url_prefix=prefix)
