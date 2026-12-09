"""运行持久化文档解析 worker：python run_worker.py。"""

from app import create_app
from app.config import Config
from app.parse_queue import run_worker


class WorkerConfig(Config):
    PARSE_WORKER_ENABLED = False


if __name__ == "__main__":
    application = create_app(WorkerConfig)
    try:
        run_worker(application)
    except KeyboardInterrupt:
        pass
