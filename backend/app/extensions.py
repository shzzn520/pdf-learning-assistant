"""Flask 扩展实例：集中定义，避免循环导入。"""

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
