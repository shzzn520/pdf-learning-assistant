"""答辩演示入口：SQLite + Mock AI，无需 MySQL 与模型密钥。

用法：python run_demo.py
监听 0.0.0.0:8000，与 frontend/src/api/config.js 的 BASE_URL 保持一致。
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# 必须在导入 app 之前设置，Config 类在导入时读取环境变量
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'demo.db').as_posix()}")
os.environ.setdefault("AI_MODE", "mock")
os.environ.setdefault("UPLOAD_FOLDER", str(BASE_DIR / "uploads_demo"))

from app import create_app          # noqa: E402  环境变量就绪后再导入
from app.config import Config       # noqa: E402

app = create_app(Config)

if __name__ == "__main__":
    print("PDF 智能学习助手 - 演示后端")
    print("数据库：", app.config["SQLALCHEMY_DATABASE_URI"])
    print("AI 模式：", app.config["AI_MODE"])
    print("监听：http://0.0.0.0:8000/api/v1")
    app.run(host="0.0.0.0", port=8000, debug=False)
