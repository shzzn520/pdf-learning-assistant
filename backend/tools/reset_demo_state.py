"""重置答辩演示状态：清空好友关系与聊天记录，保留用户与学习数据。

用途
----
答辩现场要完整演示「搜索 → 加好友 → 对方确认 → 聊一聊」，
因此 friendships / chat_conversations / chat_messages 必须处于"未开始"状态。
本地联调、e2e 冒烟、浏览器实测都会在这三张表留下数据，需要一键回到干净态。

本脚本与 clean_test_users.py 的分工：
* clean_test_users.py —— 删测试账号及其全部业务数据（保留真实微信用户）；
* reset_demo_state.py —— 不删任何账号，只把好友与聊天三张表恢复到初始态。

安全设计
--------
* 全程只 DELETE，不 DROP TABLE；
* 删除前自动备份 demo.db；
* 默认 --dry-run 只报告，显式 --yes 才实际执行。

用法
----
    python tools/reset_demo_state.py --dry-run    # 只看会删什么
    python tools/reset_demo_state.py --yes        # 实际执行
"""

import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("DEMO_DB_PATH") or (BASE_DIR / "demo.db"))

# 清空顺序：先消息，再会话（消息引用会话）
TABLES = ("chat_messages", "chat_conversations", "friendships")


def table_columns(cur: sqlite3.Cursor, table: str) -> list:
    """返回表的所有列名；表不存在时返回空列表。"""
    try:
        return [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]
    except sqlite3.Error:
        return []


def backup_db() -> Path:
    """备份数据库，返回备份文件路径。"""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = DB_PATH.with_name(f"demo.db.bak-reset-{stamp}")
    shutil.copy2(DB_PATH, dst)
    return dst


def main() -> int:
    parser = argparse.ArgumentParser(description="重置答辩演示的好友与聊天状态")
    parser.add_argument("--dry-run", action="store_true", help="只报告不删除")
    parser.add_argument("--yes", action="store_true", help="确认执行实际清空")
    parser.add_argument("--no-backup", action="store_true", help="不备份数据库")
    args = parser.parse_args()

    if not DB_PATH.exists():
        print(f"[error] 数据库不存在：{DB_PATH}")
        return 1

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    print(f"[scan] 数据库：{DB_PATH}")
    counts = {}
    for table in TABLES:
        try:
            counts[table] = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.Error:
            counts[table] = None
        label = counts[table] if counts[table] is not None else "表不存在"
        print(f"[scan] {table}: {label}")

    if args.dry_run:
        print("[dry-run] 未做任何修改。加 --yes 执行实际清空。")
        conn.close()
        return 0

    if not args.no_backup:
        bak = backup_db()
        print(f"[backup] 已备份 → {bak}")

    for table in TABLES:
        if not table_columns(cur, table):
            print(f"[skip] 表 {table} 不存在，跳过")
            continue
        cur.execute(f"DELETE FROM {table}")
        print(f"[clean] 已清空 {table}")

    conn.commit()

    # 校验
    print("[verify] 清空后行数：")
    for table in TABLES:
        try:
            n = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.Error:
            n = "表不存在"
        print(f"        {table}: {n}")

    users = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    print(f"[verify] 用户数（未受影响）：{users}")

    conn.close()
    print("[done] 演示状态已重置，可以从「搜索 → 加好友 → 确认 → 聊一聊」开始演示。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
