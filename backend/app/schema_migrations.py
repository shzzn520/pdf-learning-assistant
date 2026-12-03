"""轻量 schema 自愈：应用启动时补齐模型新增但数据库缺失的列。

背景：MVP 用 `db.create_all()` 建表，它只建「不存在的表」，不会给已存在的表补列。
新增字段后旧库会报 `no such column`，这里在启动时比对模型与实际列并补齐，
避免每次改字段都要手工跑 SQL（SQLite 与 MySQL 都支持）。

原则：
- 只做「加列」，不做删列/改类型，避免破坏性变更；
- 补列前先检查是否存在，存在则跳过（幂等）；
- 失败只记警告不阻断启动——生产环境应走正式 migration。
"""

from typing import Dict, List

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from .extensions import db


def _column_type_sql(column, dialect_name: str) -> str:
    """把 SQLAlchemy 列类型翻译成 DDL 片段。"""
    try:
        return column.type.compile(dialect=db.engine.dialect)
    except Exception:
        return "TEXT"


def _default_sql(column) -> str:
    """列默认值 DDL 片段；无默认值返回空串。"""
    default = column.default
    if default is None or getattr(default, "is_callable", False):
        return ""
    value = getattr(default, "arg", None)
    if value is None:
        return ""
    if isinstance(value, bool):
        return " DEFAULT 1" if value else " DEFAULT 0"
    if isinstance(value, (int, float)):
        return f" DEFAULT {value}"
    if isinstance(value, str):
        # 字符串默认值（如 Friendship.status='accepted'）必须带引号，
        # 否则存量行补列后为 NULL，会让按 status 过滤的查询漏掉历史数据。
        return " DEFAULT '" + value.replace("'", "''") + "'"
    return ""


def missing_columns() -> Dict[str, List[tuple]]:
    """找出每个模型表缺失的列，返回 {表名: [(列名, DDL片段), ...]}。"""
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    result: Dict[str, List[tuple]] = {}

    for table in db.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue        # 表不存在由 create_all 负责
        try:
            present = {col["name"] for col in inspector.get_columns(table.name)}
        except Exception:
            continue
        missing = []
        for column in table.columns:
            if column.name in present:
                continue
            ddl = f"{column.name} {_column_type_sql(column, db.engine.dialect.name)}"
            ddl += _default_sql(column)
            if not column.nullable and column.default is None:
                # 非空且无默认值的列在存量表上无法安全补（历史行无值）
                ddl = f"{column.name} {_column_type_sql(column, db.engine.dialect.name)} NULL"
            missing.append((column.name, ddl))
        if missing:
            result[table.name] = missing
    return result


def apply_migrations() -> int:
    """补齐缺失列，返回补齐的列数。"""
    try:
        pending = missing_columns()
    except Exception as exc:            # 检查失败不阻断启动
        db.session.execute(text("SELECT 1"))  # 确保连接可用
        current_app_logger_warning(exc)
        return 0

    total = 0
    for table_name, columns in pending.items():
        for column_name, ddl in columns:
            try:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {ddl}"))
                total += 1
            except Exception as exc:
                current_app_logger_warning(
                    Exception(f"补列失败 {table_name}.{column_name}: {exc}")
                )
    return total


def current_app_logger_warning(exc: Exception) -> None:
    """记录迁移告警（延迟导入避免循环依赖）。"""
    try:
        from flask import current_app

        current_app.logger.warning("schema 自愈：%s", exc)
    except Exception:
        pass
