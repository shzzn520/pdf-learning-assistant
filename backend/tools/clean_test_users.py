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
    python tools/clean_test_users.py --yes --purge-orphans   # 一并清理孤儿记录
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
    ("flashcards", "user_id"),
    ("mock_exams", "user_id"),
)

# 聊天模块的表需要按「会话」处理，单独一段：
# chat_conversations 通过 user_id / peer_id 引用 users，
# chat_messages 通过 conversation_id 引用会话、通过 sender_id / reader_id 引用 users。
# 先按会话外键删消息，再删会话，最后由通用流程删用户。
CHAT_CONVERSATION_TABLES = (
    ("chat_conversations", ("user_id", "peer_id")),
    ("chat_messages", ("sender_id", "reader_id")),
)

# 课程关系链没有 user_id 列，必须逐级取主键：courses.user_id → documents.course_id
# → knowledge_points.document_id → questions/flashcards/favorites.knowledge_point_id。
# 这些表不适合放进 CASCADE_TABLES：若直接拿用户 ID 去匹配 course_id，
# 会把「用户 ID 空间」当成「课程 ID 空间」，从而误删其它账号的文档。


def table_columns(cur: sqlite3.Cursor, table: str) -> list:
    """返回表的所有列名。"""
    return [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]


DATA_TABLES = ("courses", "answer_records", "checkins", "flashcards",
               "mock_exams", "review_tasks", "focus_sessions", "tutor_sessions")


def user_has_data(cur: sqlite3.Cursor, uid: int) -> bool:
    """判断账号是否留下过任何学习痕迹（课程/答题/打卡/卡片等）。

    测试登录建的账号 openid 为空，与真实使用者的账号在 schema 上无法区分；
    因此不能再只凭「openid 为空」判定为测试号，必须看有没有学习数据。
    """
    for table in DATA_TABLES:
        try:
            cols = table_columns(cur, table)
        except sqlite3.Error:
            continue
        if "user_id" not in cols:
            continue
        if cur.execute(
            f"SELECT 1 FROM {table} WHERE user_id=? LIMIT 1", (uid,)
        ).fetchone():
            return True
    return False


def find_deletable_users(cur: sqlite3.Cursor, keep_names: set,
                         include_active: bool = False) -> tuple:
    """找出待删除账号：openid IS NULL、昵称不在保留名单、且无学习数据。

    带真实 openid 的账号一律保留（真实微信用户，不可动）。
    有课程/答题/打卡等数据的账号默认也保留，返回为 protected；
    确需清掉时显式加 --include-active。

    返回 (待删列表, 受保护列表)，元素均为 (id, nickname)。
    """
    rows = cur.execute(
        "SELECT id, nickname FROM users "
        "WHERE openid IS NULL AND nickname NOT IN ({}) "
        "ORDER BY id".format(",".join("?" * len(keep_names)) if keep_names else "''"),
        tuple(keep_names),
    ).fetchall()
    targets, protected = [], []
    for uid, nick in rows:
        if not include_active and user_has_data(cur, uid):
            protected.append((uid, nick))
        else:
            targets.append((uid, nick))
    return targets, protected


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


def purge_course_chain(cur: sqlite3.Cursor, user_ids: list) -> tuple:
    """按「课程 → 文档 → 知识点 → 题目/卡片」关系链清理，返回 (计数, 提示列表)。

    这些表没有 user_id 列（documents 只有 course_id，knowledge_points 只有
    document_id），必须逐级取主键后再删。删除顺序自底向上：先删从属数据，
    再删被引用的主表，避免中途留下悬空引用。

    对仍被「保留用户」引用的知识点/题目主动让路：宁可留下少量孤儿，
    也不能删掉用户自己的卡片、收藏、复习任务或答题记录。
    """
    marks = ",".join("?" * len(user_ids))
    counts: dict = {}
    notes: list = []

    # 1) 逐级取主键
    course_ids = [r[0] for r in cur.execute(
        f"SELECT id FROM courses WHERE user_id IN ({marks})", user_ids)]
    if not course_ids:
        return counts, notes
    cm = ",".join("?" * len(course_ids))
    doc_ids = [r[0] for r in cur.execute(
        f"SELECT id FROM documents WHERE course_id IN ({cm})", course_ids)]
    kp_ids = []
    if doc_ids:
        dm = ",".join("?" * len(doc_ids))
        kp_ids = [r[0] for r in cur.execute(
            f"SELECT id FROM knowledge_points WHERE document_id IN ({dm})", doc_ids)]

    # 2) 文档从属：笔记 → 文档
    if doc_ids:
        dm = ",".join("?" * len(doc_ids))
        if "document_id" in table_columns(cur, "document_notes"):
            cur.execute(f"DELETE FROM document_notes WHERE document_id IN ({dm})", doc_ids)
        cur.execute(f"DELETE FROM documents WHERE id IN ({dm})", doc_ids)
        counts["documents"] = len(doc_ids)

    # 3) 知识点从属：题目 / 卡片 / 收藏 / 题库标签
    if kp_ids:
        km = ",".join("?" * len(kp_ids))
        # 仍被保留用户引用（卡片、收藏、复习任务）的知识点不删
        protected = set()
        for table in ("flashcards", "favorites", "review_tasks"):
            try:
                cols = table_columns(cur, table)
            except sqlite3.Error:
                continue
            if "knowledge_point_id" in cols:
                protected.update(r[0] for r in cur.execute(
                    f"SELECT knowledge_point_id FROM {table} "
                    f"WHERE knowledge_point_id IN ({km})", kp_ids))

        # 题目被答题记录或模拟考引用时保留，否则删题会让引用方悬空
        cur.execute(
            f"DELETE FROM questions WHERE knowledge_point_id IN ({km}) "
            f"AND id NOT IN (SELECT question_id FROM answer_records) "
            f"AND id NOT IN (SELECT question_id FROM mock_exam_items)",
            kp_ids,
        )
        for table in ("flashcards", "favorites", "exam_question_tags"):
            try:
                cols = table_columns(cur, table)
            except sqlite3.Error:
                continue
            if "knowledge_point_id" in cols:
                cur.execute(f"DELETE FROM {table} WHERE knowledge_point_id IN ({km})", kp_ids)

        # 题目被保留的知识点同样不能删，否则题目成为孤儿
        leftover = {r[0] for r in cur.execute(
            f"SELECT DISTINCT knowledge_point_id FROM questions "
            f"WHERE knowledge_point_id IN ({km})", kp_ids)}
        deletable_kp = [k for k in kp_ids if k not in protected and k not in leftover]
        if deletable_kp:
            km2 = ",".join("?" * len(deletable_kp))
            cur.execute(f"DELETE FROM knowledge_points WHERE id IN ({km2})", deletable_kp)
        counts["knowledge_points"] = len(deletable_kp)
        skipped = len(kp_ids) - len(deletable_kp)
        if skipped:
            notes.append(f"{skipped} 个知识点因被保留用户的卡片/收藏/复习或题目引用而跳过")

    # 4) 最后删课程本体（此时文档已删，不会留下子记录）
    cur.execute(f"DELETE FROM courses WHERE id IN ({cm})", course_ids)
    counts["courses"] = len(course_ids)
    return counts, notes


def count_orphans(cur: sqlite3.Cursor) -> tuple:
    """返回 (孤儿文档数, 孤儿知识点数)，供 dry-run 报告。"""
    n_doc = cur.execute(
        "SELECT COUNT(*) FROM documents "
        "WHERE course_id NOT IN (SELECT id FROM courses)").fetchone()[0]
    n_kp = cur.execute(
        "SELECT COUNT(*) FROM knowledge_points "
        "WHERE document_id NOT IN (SELECT id FROM documents)").fetchone()[0]
    return n_doc, n_kp


def purge_orphans(cur: sqlite3.Cursor) -> tuple:
    """清理关系链上的孤儿记录，返回 (计数, 提示列表)。

    旧版脚本曾把用户 ID 当 course_id 匹配，误删课程与文档，留下
    「文档指向已删课程」「知识点指向已删文档」的悬空数据。这类记录不属于
    任何账号，却会污染统计与列表接口，需要单独兜底清理。

    顺序：先删孤儿文档及其知识点/题目，再删剩余孤儿知识点；被答题记录、
    卡片、收藏、复习任务引用的题目/知识点一律保留，避免二次破坏用户数据。
    """
    counts = {"orphan_documents": 0, "orphan_knowledge_points": 0, "orphan_questions": 0}
    notes: list = []

    def _delete_kp_chain(kp_ids: list) -> None:
        """删知识点下的题目与从属记录，保留仍被引用的部分。"""
        if not kp_ids:
            return
        km = ",".join("?" * len(kp_ids))
        cur.execute(
            f"DELETE FROM questions WHERE knowledge_point_id IN ({km}) "
            f"AND id NOT IN (SELECT question_id FROM answer_records) "
            f"AND id NOT IN (SELECT question_id FROM mock_exam_items)",
            kp_ids,
        )
        counts["orphan_questions"] += cur.rowcount
        for table in ("flashcards", "favorites", "exam_question_tags"):
            try:
                cols = table_columns(cur, table)
            except sqlite3.Error:
                continue
            if "knowledge_point_id" in cols:
                cur.execute(f"DELETE FROM {table} WHERE knowledge_point_id IN ({km})", kp_ids)

        kept = {r[0] for r in cur.execute(
            f"SELECT DISTINCT knowledge_point_id FROM questions "
            f"WHERE knowledge_point_id IN ({km})", kp_ids)}
        for table in ("review_tasks", "flashcards", "favorites"):
            try:
                cols = table_columns(cur, table)
            except sqlite3.Error:
                continue
            if "knowledge_point_id" in cols:
                kept |= {r[0] for r in cur.execute(
                    f"SELECT knowledge_point_id FROM {table} "
                    f"WHERE knowledge_point_id IN ({km})", kp_ids)}
        deletable = [k for k in kp_ids if k not in kept]
        if deletable:
            km2 = ",".join("?" * len(deletable))
            cur.execute(f"DELETE FROM knowledge_points WHERE id IN ({km2})", deletable)
            counts["orphan_knowledge_points"] += len(deletable)
        if len(deletable) < len(kp_ids):
            notes.append(f"{len(kp_ids) - len(deletable)} 个孤儿知识点因仍被引用而保留")

    # 1) 孤儿文档：课程已不存在，连同其知识点一起清
    orphan_docs = [r[0] for r in cur.execute(
        "SELECT id FROM documents WHERE course_id NOT IN (SELECT id FROM courses)")]
    if orphan_docs:
        dm = ",".join("?" * len(orphan_docs))
        kp_of_docs = [r[0] for r in cur.execute(
            f"SELECT id FROM knowledge_points WHERE document_id IN ({dm})", orphan_docs)]
        _delete_kp_chain(kp_of_docs)
        if "document_id" in table_columns(cur, "document_notes"):
            cur.execute(f"DELETE FROM document_notes WHERE document_id IN ({dm})", orphan_docs)
        cur.execute(f"DELETE FROM documents WHERE id IN ({dm})", orphan_docs)
        counts["orphan_documents"] += len(orphan_docs)

    # 2) 剩余孤儿知识点：父文档不存在
    orphan_kps = [r[0] for r in cur.execute(
        "SELECT id FROM knowledge_points WHERE document_id NOT IN (SELECT id FROM documents)")]
    _delete_kp_chain(orphan_kps)
    return counts, notes


def clean(keep_names: set, dry_run: bool, do_backup: bool, purge_orphan: bool = False,
          include_active: bool = False) -> int:
    if not DB_PATH.exists():
        print(f"[error] 数据库不存在：{DB_PATH}")
        return 1

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = OFF")
    cur = conn.cursor()

    targets, protected = find_deletable_users(cur, keep_names, include_active)
    print(f"[scan] 数据库：{DB_PATH}")
    print(f"[scan] 保留昵称：{', '.join(sorted(keep_names)) or '（无）'}")
    print(f"[scan] 待删除账号：{len(targets)} 个")
    if targets:
        print("[scan] 明细：")
        for uid, nick in targets:
            print(f"        id={uid:<4} nickname={nick}")
    if protected:
        print(f"[scan] 受保护账号：{len(protected)} 个（有学习数据，默认不删，需 --include-active）")
        for uid, nick in protected:
            print(f"        id={uid:<4} nickname={nick}")

    if not targets:
        # 没有待删账号，但可能仍有历史遗留的孤儿记录需要兜底清理
        if not purge_orphan:
            print("[done] 无需清理。")
            conn.close()
            return 0
        n_doc, n_kp = count_orphans(cur)
        if dry_run:
            print(f"[dry-run] 孤儿文档 {n_doc} 个、孤儿知识点 {n_kp} 个将被清理")
            print("[dry-run] 未做任何修改。加 --yes 执行实际清理。")
            conn.close()
            return 0
        if do_backup:
            print(f"[backup] 已备份 → {backup_db()}")
        orphan_counts, orphan_notes = purge_orphans(cur)
        print("[clean] 孤儿清理：" + "，".join(
            f"{k} {v}" for k, v in orphan_counts.items()))
        for note in orphan_notes:
            print(f"[warn] {note}")
        conn.commit()
        left_doc, left_kp = count_orphans(cur)
        if left_doc or left_kp:
            print(f"[warn] 仍有孤儿：文档 {left_doc}、知识点 {left_kp}（多因被引用而保留）")
        else:
            print("[verify] 无孤儿记录。")
        conn.close()
        print("[done] 孤儿清理完成，未删除任何账号。")
        return 0

    user_ids = [t[0] for t in targets]
    stats = collect_related_ids(cur, user_ids)
    stats.update(collect_chat_ids(cur, user_ids))
    if stats:
        print("[scan] 将连带删除的数据：")
        for key, n in sorted(stats.items()):
            print(f"        {key}: {n} 行")

    if dry_run:
        if purge_orphan:
            n_doc, n_kp = count_orphans(cur)
            print(f"[dry-run] 孤儿文档 {n_doc} 个、孤儿知识点 {n_kp} 个将被清理")
        print("[dry-run] 未做任何修改。加 --yes 执行实际清理。")
        conn.close()
        return 0

    if do_backup:
        bak = backup_db()
        print(f"[backup] 已备份 → {bak}")

    marks = ",".join("?" * len(user_ids))

    # 1) 模拟考子表：mock_exam_items 通过 exam_id 关联，必须先于 mock_exams 删除
    try:
        exam_ids = [r[0] for r in cur.execute(
            f"SELECT id FROM mock_exams WHERE user_id IN ({marks})", user_ids)]
        if exam_ids:
            em = ",".join("?" * len(exam_ids))
            cur.execute(f"DELETE FROM mock_exam_items WHERE exam_id IN ({em})", exam_ids)
    except sqlite3.Error:
        pass

    # 2) 删直接引用 users 的表（含 flashcards、mock_exams）
    for table, col in CASCADE_TABLES:
        try:
            cols = table_columns(cur, table)
        except sqlite3.Error:
            continue
        if col not in cols:
            continue
        cur.execute(f"DELETE FROM {table} WHERE {col} IN ({marks})", user_ids)

    # 3) 课程关系链：courses → documents → knowledge_points → questions/卡片
    #    不能拿用户 ID 去匹配 course_id / document_id，主键空间混用会误删他人数据
    chain_counts, chain_notes = purge_course_chain(cur, user_ids)
    if chain_counts:
        print("[clean] 关系链删除：" + "，".join(
            f"{k} {v}" for k, v in chain_counts.items()))
    for note in chain_notes:
        print(f"[warn] {note}")

    # 3.5) 删聊天消息与会话（必须在删 users 之前，否则留下悬空外键）
    purge_chat_rows(cur, user_ids)

    # 4) 最后删用户本体
    cur.execute(f"DELETE FROM users WHERE id IN ({marks})", user_ids)

    # 4.5) 兜底：清理历史遗留的孤儿文档/知识点（旧版脚本误删产生）
    if purge_orphan:
        orphan_counts, orphan_notes = purge_orphans(cur)
        print("[clean] 孤儿清理：" + "，".join(
            f"{k} {v}" for k, v in orphan_counts.items()))
        for note in orphan_notes:
            print(f"[warn] {note}")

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

    # 关系链一致性体检：文档→课程、知识点→文档、题目→知识点、引用→题目
    chain_checks = (
        ("documents→courses",
         "SELECT COUNT(*) FROM documents d LEFT JOIN courses c "
         "ON c.id=d.course_id WHERE c.id IS NULL"),
        ("knowledge_points→documents",
         "SELECT COUNT(*) FROM knowledge_points k LEFT JOIN documents d "
         "ON d.id=k.document_id WHERE d.id IS NULL"),
        ("questions→knowledge_points",
         "SELECT COUNT(*) FROM questions q LEFT JOIN knowledge_points k "
         "ON k.id=q.knowledge_point_id WHERE k.id IS NULL"),
        ("answer_records→questions",
         "SELECT COUNT(*) FROM answer_records a LEFT JOIN questions q "
         "ON q.id=a.question_id WHERE q.id IS NULL"),
        ("flashcards→knowledge_points",
         "SELECT COUNT(*) FROM flashcards f LEFT JOIN knowledge_points k "
         "ON k.id=f.knowledge_point_id WHERE k.id IS NULL"),
    )
    for label, sql in chain_checks:
        try:
            n = cur.execute(sql).fetchone()[0]
        except sqlite3.Error:
            continue
        if n:
            dangling.append(f"{label}={n}")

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
    parser.add_argument("--purge-orphans", action="store_true",
                        help="一并清理指向已删课程/文档的孤儿记录")
    parser.add_argument("--include-active", action="store_true",
                        help="连有学习数据（课程/答题/打卡等）的账号也删，危险，需配合 --keep 明确范围")
    args = parser.parse_args()

    keep_names = {s.strip() for s in args.keep.split(",") if s.strip()}

    if not args.dry_run and not args.yes:
        print("[guard] 需要 --yes 才会实际删除，或用 --dry-run 先看明细。")
        return 2

    return clean(keep_names, args.dry_run, not args.no_backup,
                 args.purge_orphans, args.include_active)


if __name__ == "__main__":
    sys.exit(main())
