"""本地演示一键启动（实现补充，非 PRD/TechDesign 定义）：

无需 MySQL、无需 AI Key，用 SQLite 文件库 + Mock AI 跑通全部闭环，
便于在微信开发者工具联调前先验证后端接口。

用法：python run_demo.py   →  http://localhost:8000
切换到正式 MySQL：见 docs/DEPLOY.md（设置 DATABASE_URL / AI_MOCK=0 等）。
"""
import os

from app import create_app
from app.config import Config


class DemoConfig(Config):
    # SQLite 文件库：免安装 MySQL；数据库文件在 backend/ 下，可随时删除重建
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "demo.db"
    )
    SQLALCHEMY_ENGINE_OPTIONS = {}
    AI_MOCK = True
    UPLOAD_FOLDER = "uploads_demo"


if __name__ == "__main__":
    print("演示模式：SQLite + Mock AI，无需 MySQL / API Key")
    print("接口地址：http://localhost:8000/api/v1")
    create_app(DemoConfig).run(host="0.0.0.0", port=8000, debug=False)
