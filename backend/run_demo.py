"""答辩演示入口：SQLite + 免密钥云服务 AI，无需 MySQL 与模型密钥。

用法：python run_demo.py
监听 0.0.0.0:8000，与 frontend/src/api/config.ts 的 BASE_URL 保持一致。

AI 模式取自 backend/.env（默认 workbuddy 免密钥云服务）；
若 .env 未配置 AI_MODE，则退回 mock，保证断网也能演示。
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# 必须在导入 app 之前设置，Config 类在导入时读取环境变量。
# 注意：.env 优先于这里的兜底值 —— 先加载 .env，再用 setdefault 补齐缺省项，
# 否则 .env 里的 AI_MODE=workbuddy 会被 mock 覆盖（历史缺陷）。
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # 缺少 python-dotenv 时按无 .env 处理
    pass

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
