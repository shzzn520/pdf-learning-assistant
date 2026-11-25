"""API 蓝图注册（统一 /api/v1 前缀，TechDesign 7）。"""


def register_blueprints(app):
    from .auth_api import bp as auth_bp
    from .course_api import bp as course_bp
    from .document_api import bp as document_bp
    from .knowledge_api import bp as knowledge_bp
    from .question_api import bp as question_bp
    from .review_api import bp as review_bp
    from .stats_api import bp as stats_bp

    for bp in (auth_bp, course_bp, document_bp, knowledge_bp, question_bp, review_bp, stats_bp):
        app.register_blueprint(bp, url_prefix="/api/v1")
