"""从备份库中恢复单个用户的全部学习数据。

典型场景：demo / 测试账号清理脚本按规则批量删除时误伤真实账号，
而清理前的备份（demo.db.bak-clean-*）仍保留完整数据。

恢复链条：users -> courses -> documents -> knowledge_points -> questions
          -> answer_records / review_tasks / checkins / flashcards 等。

主键处理：目标库 id 空闲时沿用原 id；冲突时改为自增，并同步重映射引用
（course_id / document_id / knowledge_point_id / question_id）。

用法:
    # 先看会恢复什么（不写库）
    python tools/restore_user_from_backup.py --backup demo.db.bak-clean-20261208-005406 --nickname 111 --dry-run

    # 正式恢复
    python tools/restore_user_from_backup.py --backup demo.db.bak-clean-20261208-005406 --nickname 111
"""

import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def table_cols(conn, table):
    return [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]


def has_table(conn, table):
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def copy_rows(dst, table, rows, remap=None, id_map=None, keep_id=True):
    """把 rows 插入 dst，处理主键冲突与引用重映射，返回 (插入行数, 新id映射)。"""
    if not rows:
        return 0, {}
    remap = remap or {}
    dst_cols = table_cols(dst, table)
    inserted = 0
    local_map = {}
    for row in rows:
        row = dict(row)
        for col, mapping in remap.items():
            if col in row and row[col] in mapping:
                row[col] = mapping[row[col]]
        old_id = row.get("id")
        payload = {k: v for k, v in row.items() if k in dst_cols}
        if keep_id and old_id is not None:
            taken = dst.execute(
                "SELECT 1 FROM %s WHERE id=?" % table, (old_id,)
            ).fetchone()
            if taken:
                payload.pop("id", None)
        elif not keep_id:
            payload.pop("id", None)
        sql = "INSERT INTO %s (%s) VALUES (%s)" % (
            table,
            ",".join(payload.keys()),
            ",".join("?" * len(payload)),
        )
        dst.execute(sql, list(payload.values()))
        new_id = payload.get("id")
        if new_id is None:
            new_id = dst.execute("SELECT last_insert_rowid()").fetchone()[0]
        if old_id is not None:
            local_map[old_id] = new_id
            if id_map is not None:
                id_map[old_id] = new_id
        inserted += 1
    return inserted, local_map


def fetch(conn, sql, params=()):
    cur = conn.execute(sql, params)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def main():
    ap = argparse.ArgumentParser(description="从备份库恢复指定用户")
    ap.add_argument("--backup", required=True, help="备份库路径")
    ap.add_argument("--db", default=os.path.join(BASE_DIR, "demo.db"), help="目标库路径")
    ap.add_argument("--user-id", type=int, help="源库中的用户 id")
    ap.add_argument("--nickname", help="按昵称定位（openid 为空的测试账号）")
    ap.add_argument("--dry-run", action="store_true", help="只统计不写库")
    args = ap.parse_args()

    if not os.path.isabs(args.backup):
        args.backup = os.path.join(BASE_DIR, args.backup)
    if not os.path.exists(args.backup):
        sys.exit("备份库不存在: %s" % args.backup)

    src = sqlite3.connect(args.backup)
    if args.user_id:
        user = fetch(src, "SELECT * FROM users WHERE id=?", (args.user_id,))
    elif args.nickname:
        user = fetch(
            src,
            "SELECT * FROM users WHERE nickname=? AND openid IS NULL ORDER BY id LIMIT 1",
            (args.nickname,),
        )
    else:
        sys.exit("必须提供 --user-id 或 --nickname")
    if not user:
        sys.exit("备份库中未找到该用户")
    user = user[0]
    uid = user["id"]
    print("源用户: id=%s nickname=%s openid=%s created_at=%s" % (
        uid, user["nickname"], user["openid"], user["created_at"]))

    courses = fetch(src, "SELECT * FROM courses WHERE user_id=?", (uid,))
    course_ids = [c["id"] for c in courses]
    marks = ",".join("?" * len(course_ids)) or "NULL"
    documents = fetch(
        src, "SELECT * FROM documents WHERE course_id IN (%s)" % marks, course_ids) if course_ids else []
    doc_ids = [d["id"] for d in documents]
    dmarks = ",".join("?" * len(doc_ids)) or "NULL"
    kps = fetch(
        src, "SELECT * FROM knowledge_points WHERE document_id IN (%s)" % dmarks, doc_ids) if doc_ids else []
    kp_ids = [k["id"] for k in kps]
    kmarks = ",".join("?" * len(kp_ids)) or "NULL"
    questions = fetch(
        src, "SELECT * FROM questions WHERE knowledge_point_id IN (%s)" % kmarks, kp_ids) if kp_ids else []
    answers = fetch(src, "SELECT * FROM answer_records WHERE user_id=?", (uid,))
    reviews = fetch(src, "SELECT * FROM review_tasks WHERE user_id=?", (uid,))
    checkins = fetch(src, "SELECT * FROM checkins WHERE user_id=?", (uid,))

    print("待恢复: 课程 %d / 文档 %d / 知识点 %d / 题目 %d / 答题 %d / 复习 %d / 打卡 %d" % (
        len(courses), len(documents), len(kps), len(questions),
        len(answers), len(reviews), len(checkins)))

    if args.dry_run:
        print("[dry-run] 未写入任何数据")
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if os.path.exists(args.db):
        bak = "%s.bak-before-restore-%s" % (args.db, stamp)
        shutil.copy2(args.db, bak)
        print("已备份目标库 -> %s" % os.path.basename(bak))

    dst = sqlite3.connect(args.db)
    try:
        dst.execute("BEGIN")
        _, user_map = copy_rows(dst, "users", [user])
        _, course_map = copy_rows(dst, "courses", courses)
        _, doc_map = copy_rows(
            dst, "documents", documents, remap={"course_id": course_map})
        _, kp_map = copy_rows(
            dst, "knowledge_points", kps, remap={"document_id": doc_map})
        _, q_map = copy_rows(
            dst, "questions", questions, remap={"knowledge_point_id": kp_map})
        copy_rows(dst, "answer_records", answers,
                  remap={"question_id": q_map, "user_id": user_map})
        copy_rows(dst, "review_tasks", reviews,
                  remap={"knowledge_point_id": kp_map, "user_id": user_map})
        copy_rows(dst, "checkins", checkins, remap={"user_id": user_map})
        if has_table(dst, "flashcards"):
            cards = fetch(src, "SELECT * FROM flashcards WHERE user_id=?", (uid,))
            copy_rows(dst, "flashcards", cards,
                      remap={"knowledge_point_id": kp_map, "user_id": user_map})
        dst.commit()
        new_uid = user_map.get(uid, uid)
        print("恢复完成，用户 id=%s 登录昵称=%s" % (new_uid, user["nickname"]))
        print("核对: 课程 %d / 文档 %d / 知识点 %d / 题目 %d / 答题 %d / 复习 %d / 打卡 %d" % (
            dst.execute("SELECT COUNT(*) FROM courses WHERE user_id=?", (new_uid,)).fetchone()[0],
            dst.execute("SELECT COUNT(*) FROM documents WHERE course_id IN (%s)" % ",".join(
                str(c) for c in course_map.values()) if course_map else "SELECT 0").fetchone()[0] if course_map else 0,
            dst.execute("SELECT COUNT(*) FROM knowledge_points WHERE document_id IN (%s)" % ",".join(
                str(d) for d in doc_map.values()) if doc_map else "SELECT 0").fetchone()[0] if doc_map else 0,
            dst.execute("SELECT COUNT(*) FROM questions WHERE knowledge_point_id IN (%s)" % ",".join(
                str(k) for k in kp_map.values()) if kp_map else "SELECT 0").fetchone()[0] if kp_map else 0,
            dst.execute("SELECT COUNT(*) FROM answer_records WHERE user_id=?", (new_uid,)).fetchone()[0],
            dst.execute("SELECT COUNT(*) FROM review_tasks WHERE user_id=?", (new_uid,)).fetchone()[0],
            dst.execute("SELECT COUNT(*) FROM checkins WHERE user_id=?", (new_uid,)).fetchone()[0],
        ))
    except Exception:
        dst.rollback()
        raise
    finally:
        dst.close()


if __name__ == "__main__":
    main()
