"""SQLite -> MySQL 数据迁移脚本（服务器端一次性使用）。

职责：
1. 用 ORM 模型在 MySQL 侧建表（保证结构与代码一致）；
2. 反射 SQLite 库结构，按列名映射把数据写入 MySQL；
3. 逐表比对行数，输出结果。

安全约束：
- 源库以只读方式打开（file:...?mode=ro），绝不写入 SQLite；
- 迁移期间临时关闭 MySQL 外键检查，插入完成后恢复并做一致性校验。
"""

import json
import sys

sys.path.insert(0, "/opt/pdflearning")

from sqlalchemy import MetaData, create_engine, inspect, select, text  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app import models  # noqa: E402

SQLITE_PATH = "/opt/pdflearning/demo.db"
PW_PATH = "/opt/pdflearning/.mysql_pw"
MYSQL_DB = "pdf_learning"


def build_mysql_uri() -> str:
    """读取服务器本地保存的随机密码，拼出 MySQL 连接串（密码为十六进制，无需转义）。"""
    pw = open(PW_PATH, encoding="utf-8").read().strip()
    return f"mysql+pymysql://pdflearn:{pw}@127.0.0.1:3306/{MYSQL_DB}?charset=utf8mb4"


def coerce_json_value(value):
    """JSON 列兜底：SQLite 读出可能是 JSON 文本，转成对象再写 MySQL JSON 列。"""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return value
    return value


def main() -> int:
    mysql_uri = build_mysql_uri()
    # SQLAlchemy 的 SQLite 方言需用 uri=true 才会把 file: 前缀交给 sqlite3 驱动解析
    sqlite_uri = "sqlite:///file:/opt/pdflearning/demo.db?mode=ro&uri=true"

    engine_mysql = create_engine(mysql_uri, future=True, pool_pre_ping=True)
    engine_sqlite = create_engine(sqlite_uri, future=True)

    # 1) 用 ORM 元数据在 MySQL 侧建表（幂等：已存在则跳过）
    models.db.metadata.create_all(engine_mysql)
    print("[1/3] MySQL 表结构已按 ORM 模型创建")

    # 2) 反射 SQLite 表
    meta_src = MetaData()
    meta_src.reflect(bind=engine_sqlite)
    src_tables = set(meta_src.tables.keys()) - {"sqlite_sequence"}

    target_tables = models.db.metadata.tables
    print(f"[2/3] 源库表 {len(src_tables)} 张，目标模型表 {len(target_tables)} 张")

    # 3) 迁移数据
    report = []
    with engine_sqlite.connect() as sconn, engine_mysql.connect() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        try:
            for name, src_table in meta_src.tables.items():
                if name not in target_tables:
                    report.append((name, "跳过", "目标模型无此表"))
                    continue
                tgt_table = target_tables[name]

                # 只迁移两库共有的列，避免 sqlite_sequence 等额外列
                common = [c for c in tgt_table.columns.keys() if c in src_table.columns.keys()]
                if not common:
                    report.append((name, "跳过", "无共有列"))
                    continue

                try:
                    # 走类型层读取：DateTime / JSON 会被自动转换
                    rows = sconn.execute(select(src_table)).mappings().all()
                    payload = [{c: r[c] for c in common} for r in rows]
                except (SQLAlchemyError, ValueError):
                    # JSON 反序列化失败时退回原始文本读取，并手动解析
                    raw = sconn.execute(text(f'SELECT * FROM "{name}"')).mappings().all()
                    payload = []
                    for r in raw:
                        item = {}
                        for c in common:
                            val = r[c]
                            col = tgt_table.columns[c]
                            if "JSON" in str(col.type):
                                val = coerce_json_value(val)
                            item[c] = val
                        payload.append(item)

                if payload:
                    conn.execute(tgt_table.insert(), payload)

                src_count = sconn.execute(
                    text(f'SELECT COUNT(*) FROM "{name}"')
                ).scalar_one()
                tgt_count = conn.execute(
                    text(f"SELECT COUNT(*) FROM `{name}`")
                ).scalar_one()
                report.append((name, "已迁移", f"源 {src_count} → 目标 {tgt_count}"))
        finally:
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        conn.commit()

    # 4) 输出逐表比对结果
    print("[3/3] 迁移结果：")
    failed = []
    for name, status, detail in report:
        print(f"  {name:28s} {status:6s} {detail}")
        if status == "已迁移" and "→" in detail:
            a, b = detail.replace("源 ", "").replace("目标 ", "").split(" → ")
            if a.strip() != b.strip():
                failed.append(name)

    if failed:
        print("行数不一致的表：", failed)
        return 1
    print("全部表行数一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
