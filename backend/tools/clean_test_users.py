"""清理 demo.db 中的联调/测试脏账号，为答辩现场准备干净数据。

用途
----
backend/demo.db 被 e2e_smoke、联调脚本反复写入后会残留几十个测试账号
（"探活"、"E2E云服务"、"格式验证"、"联调-140059"、"同学-160317"…）。
答辩现场用「测试登录」按昵称复用账号，这些昵称会直接暴露给评审。

本脚本：
1. **保留**带真实微信 openid 的账号（真实用户登录产生，不可删）。
2. **删除**其余 openid IS NULL 的账号，以及它们关联的全部业务数据。
3. **保留**「答辩演示」及其 buddy 账号（若已由 seed_demo.py 建立）。
4. 最后对剩余账号做一次悬空引用体检。

安全设计
--------
* 全程只读校验 + 显式 DELETE，绝不 DROP TABLE；
* 删除前自动备份 demo.db 到 demo.db.bak-<时间戳>；
* 按外键依赖顺序删除（先引用表、后被引用表）；
* --dry-run 只报告不删除，默认需 --yes 才会实际执行。

用法
----
    python tools/clean_test_users.py --dry-run    # 只看会删什么
    python tools/clean_test_users.py --yes        # 实际执行
    python tools/clean_test_users.py --yes --keep 答辩演示,同组同学
"""

import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# 可用环境变量 DEMO_DB_PATH 覆盖，便于在副本上试跑
DB_PATH = Path(os.getenv("DEMO_DB_PATH") or (BASE_DIR / "demo.db"))

# 保留的昵称（默认保留这两个演示账号；答辩演示由 seed_demo.py 建立）
DEFAULT_KEEP = ("答辩演示", "同组同学")

# 需要连带清理的引用表 -> (列名, 说明)
# 顺序即删除顺序：先删引用表，最后删 users。
CASCADE_TABLES = (
    ("answer_records", "user_id"),
    ("checkins", "user_id"),
    ("focus_sessions", "user_id"),
    ("point_ledgers", "user_id"),
    ("review_tasks", "user_id"),
    ("notify_subscriptions", "user_id"),
    ("friendships", "user_id"),
    ("friendships", "friend_id"),
    ("tutor_messages", "user_id"),
    ("tutor_sessions", "user_id"),
    ("document_notes", "user_id"),
    ("favorites", "user_id"),
)

# 聊天模块的表需要按「会话」处理，单独一段：
# chat_conversations 通过 user_id / peer_id 引用 users，
# chat_messages 通过 conversation_id 引用会话、通过 sender_id / reader_id 引用 users。
# 先按会话外键删消息，再删会话，最后由通用流程删用户。
CHAT_CONVERSATION_TABLES = (
    ("chat_conversations", ("user_id", "peer_id")),
    ("chat_messages", ("sender_id", "reader_id")),
)

# 这些表不按 user_id 关联，需按知识点/题目归属间接清理
KNOWLEDGE_CASCADE = ("document_notes", "favorites", "flashcards", "questions")
COURSE_CASCADE = ("courses", "documents", "knowledge_points")


def table_columns(cur: sqlite3.Cursor, table: str) -> list:
    """返回表的所有列名。"""
    return [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]


def find_deletable_users(cur: sqlite3.Cursor, keep_names: set) -> list:
    """找出待删除账号：openid IS NULL 且昵称不在保留名单中的用户。

    带真实 openid 的账号一律保留（真实微信用户，不可动）。
    """
    rows = cur.execute(
        "SELECT id, nickname FROM users "
        "WHERE openid IS NULL AND nickname NOT IN ({}) "
        "ORDER BY id".format(",".join("?" * len(keep_names)) if keep_names else "''"),
        tuple(keep_names),
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


def collect_related_ids(cur: sqlite3.Cursor, user_ids: list) -> dict:
    """统计每个用户牵连的数据量，供报告展示。"""
    stats = {}
    marks = ",".join("?" * len(user_ids))
    for table, col in CASCADE_TABLES:
        try:
            cols = table_columns(cur, table)
        except sqlite3.Error:
            continue
        if col not in cols:
            continue
        n = cur.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {col} IN ({marks})", user_ids
        ).fetchone()[0]
        if n:
            stats[f"{table}.{col}"] = n
    return stats


def backup_db() -> Path:
    """备份数据库，返回备份文件路径。"""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = DB_PATH.with_name(f"demo.db.bak-clean-{stamp}")
    shutil.copy2(DB_PATH, dst)
    return dst


def collect_chat_ids(cur: sqlite3.Cursor, user_ids: list) -> dict:
    """统计待删用户牵连的会话与消息数量，供报告展示。"""
    stats = {}
    marks = ",".join("?" * len(user_ids))
    for table, cols in CHAT_CONVERSATION_TABLES:
        for col in cols:
            try:
                if col not in table_columns(cur, table):
                    continue
            except sqlite3.Error:
                continue
            n = cur.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {col} IN ({marks})", user_ids
            ).fetchone()[0]
            if n:
                stats[f"{table}.{col}"] = n
    return stats


def purge_chat_rows(cur: sqlite3.Cursor, user_ids: list) -> None:
    """删除与待删用户相关的聊天消息与会话。

    顺序：先按会话外键删 chat_messages，再删 chat_conversations。
    消息按 sender_id / reader_id 命中用户，或其会话将被删除，两种情况都要清掉，
    否则会留下指向已删用户的悬空消息。
    """
    marks = ",".join("?" * len(user_ids))

    # 1) 找出这些用户参与的所有会话 id
    conv_ids = []
    try:
        conv_cols = table_columns(cur, "chat_conversations")
        for col in ("user_id", "peer_id"):
            if col in conv_cols:
                rows = cur.execute(
                    f"SELECT id FROM chat_conversations WHERE {col} IN ({marks})",
                    user_ids,
                ).fetchall()
                conv_ids.extend(r[0] for r in rows)
    except sqlite3.Error:
        conv_ids = []

    # 2) 删消息：命中用户，或属于将被删除的会话
    try:
        msg_cols = table_columns(cur, "chat_messages")
        clauses = []
        params: list = []
        for col in ("sender_id", "reader_id"):
            if col in msg_cols:
                clauses.append(f"{col} IN ({marks})")
                params.extend(user_ids)
        if conv_ids and "conversation_id" in msg_cols:
            cm = ",".join("?" * len(conv_ids))
            clauses.append(f"conversation_id IN ({cm})")
            params.extend(conv_ids)
        if clauses:
            cur.execute(
                f"DELETE FROM chat_messages WHERE {' OR '.join(clauses)}", params
            )
    except sqlite3.Error:
        pass

    # 3) 删会话
    if conv_ids:
        cm = ",".join("?" * len(conv_ids))
        cur.execute(f"DELETE FROM chat_conversations WHERE id IN ({cm})", conv_ids)


def clean(keep_names: set, dry_run: bool, do_backup: bool) -> int:
    if not DB_PATH.exists():
        print(f"[error] 数据库不存在：{DB_PATH}")
        return 1

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = OFF")
    cur = conn.cursor()

    targets = find_deletable_users(cur, keep_names)
    print(f"[scan] 数据库：{DB_PATH}")
    print(f"[scan] 保留昵称：{', '.join(sorted(keep_names)) or '（无）'}")
    print(f"[scan] 待删除账号：{len(targets)} 个")
    if targets:
        print("[scan] 明细：")
        for uid, nick in targets:
            print(f"        id={uid:<4} nickname={nick}")

    if not targets:
        print("[done] 无需清理。")
        conn.close()
        return 0

    user_ids = [t[0] for t in targets]
    stats = collect_related_ids(cur, user_ids)
    stats.update(collect_chat_ids(cur, user_ids))
    if stats:
        print("[scan] 将连带删除的数据：")
        for key, n in sorted(stats.items()):
            print(f"        {key}: {n} 行")

    if dry_run:
        print("[dry-run] 未做任何修改。加 --yes 执行实际清理。")
        conn.close()
        return 0

    if do_backup:
        bak = backup_db()
        print(f"[backup] 已备份 → {bak}")

    marks = ",".join("?" * len(user_ids))

    # 1) 删直接引用 users 的表
    for table, col in CASCADE_TABLES:
        try:
            cols = table_columns(cur, table)
        except sqlite3.Error:
            continue
        if col not in cols:
            continue
        cur.execute(f"DELETE FROM {table} WHERE {col} IN ({marks})", user_ids)

    # 2) 删归属于这些用户的知识点/题目下的从属数据
    kp_ids = []
    try:
        kp_cols = table_columns(cur, "knowledge_points")
        for owner in ("user_id", "course_id"):
            if owner in kp_cols:
                rows = cur.execute(
                    f"SELECT id FROM knowledge_points WHERE {owner} IN ({marks})", user_ids
                ).fetchall()
                kp_ids.extend(r[0] for r in rows)
    except sqlite3.Error:
        pass

    if kp_ids:
        km = ",".join("?" * len(kp_ids))
        for table in KNOWLEDGE_CASCADE:
            try:
                cols = table_columns(cur, table)
            except sqlite3.Error:
                continue
            for col in ("knowledge_id",):
                if col in cols:
                    cur.execute(f"DELETE FROM {table} WHERE {col} IN ({km})", kp_ids)

    # 3) 删课程 / 文档 / 知识点主表
    for table in COURSE_CASCADE:
        try:
            cols = table_columns(cur, table)
        except sqlite3.Error:
            continue
        for col in ("user_id", "course_id"):
            if col in cols:
                cur.execute(f"DELETE FROM {table} WHERE {col} IN ({marks})", user_ids)

    # 3.5) 删聊天消息与会话（必须在删 users 之前，否则留下悬空外键）
    purge_chat_rows(cur, user_ids)

    # 4) 最后删用户本体
    cur.execute(f"DELETE FROM users WHERE id IN ({marks})", user_ids)

    conn.commit()

    # 5) 体检：是否还有指向已删用户的悬空引用
    print("[verify] 剩余用户：")
    for uid, nick in cur.execute("SELECT id, nickname FROM users ORDER BY id"):
        print(f"        id={uid:<4} nickname={nick}")

    dangling = []
    for table, col in CASCADE_TABLES:
        try:
            cols = table_columns(cur, table)
        except sqlite3.Error:
            continue
        if col not in cols:
            continue
        n = cur.execute(
            f"SELECT COUNT(*) FROM {table} t "
            f"LEFT JOIN users u ON u.id = t.{col} "
            f"WHERE t.{col} IS NOT NULL AND u.id IS NULL"
        ).fetchone()[0]
        if n:
            dangling.append(f"{table}.{col}={n}")
    for table, cols in CHAT_CONVERSATION_TABLES:
        for col in cols:
            try:
                if col not in table_columns(cur, table):
                    continue
            except sqlite3.Error:
                continue
            n = cur.execute(
                f"SELECT COUNT(*) FROM {table} t "
                f"LEFT JOIN users u ON u.id = t.{col} "
                f"WHERE t.{col} IS NOT NULL AND u.id IS NULL"
            ).fetchone()[0]
            if n:
                dangling.append(f"{table}.{col}={n}")
    # 会话被删但消息还在（消息表不直接引用 users，需单独查）
    try:
        if "conversation_id" in table_columns(cur, "chat_messages"):
            n = cur.execute(
                "SELECT COUNT(*) FROM chat_messages m "
                "LEFT JOIN chat_conversations c ON c.id = m.conversation_id "
                "WHERE c.id IS NULL"
            ).fetchone()[0]
            if n:
                dangling.append(f"chat_messages.orphan={n}")
    except sqlite3.Error:
        pass

    if dangling:
        print(f"[warn] 仍有悬空引用：{', '.join(dangling)}")
    else:
        print("[verify] 无悬空引用。")

    conn.close()
    print(f"[done] 清理完成，已删除 {len(user_ids)} 个账号。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="清理 demo.db 测试脏账号")
    parser.add_argument("--keep", default=",".join(DEFAULT_KEEP), help="保留昵称，逗号分隔")
    parser.add_argument("--dry-run", action="store_true", help="只报告不删除")
    parser.add_argument("--yes", action="store_true", help="确认执行实际删除")
    parser.add_argument("--no-backup", action="store_true", help="跳过自动备份")
    args = parser.parse_args()

    keep_names = {s.strip() for s in args.keep.split(",") if s.strip()}

    if not args.dry_run and not args.yes:
        print("[guard] 需要 --yes 才会实际删除，或用 --dry-run 先看明细。")
        return 2

    return clean(keep_names, args.dry_run, not args.no_backup)


if __name__ == "__main__":
    sys.exit(main())
