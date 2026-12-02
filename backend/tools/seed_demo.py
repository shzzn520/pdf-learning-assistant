"""答辩演示数据准备脚本。

用途
----
demo.db 被 e2e 与联调脚本写入后，会残留大量测试账号（"探活"、"E2E云服务"、
"模拟器验证"…）。答辩现场使用「测试登录」按昵称复用账号，脏数据会直接暴露
给评审。本脚本额外创建一个**数据齐全、昵称专业**的专用演示账号，供现场
直接使用。

设计原则
--------
1. **只增不删**：不清空 demo.db，不动任何既有记录，避免误伤联调现场数据。
2. **幂等**：重复执行不会产生重复数据；昵称已存在则原地补齐。
3. **零外部依赖**：不调用 AI 服务、不访问网络，全部数据本地构造。
4. **可回退**：删除该昵称账号即彻底清除本脚本产生的全部数据。

用法
----
    python tools/seed_demo.py             # 默认昵称「答辩演示」
    python tools/seed_demo.py --nickname 演示账号
    python tools/seed_demo.py --reset     # 先删除同名账号再重建（彻底重来）

注意：本脚本直连 backend/demo.db，与 run_demo.py 使用同一个库。
运行前请确保后端未在启动（避免写入冲突）。
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# 项目根：backend/tools/seed_demo.py -> backend/
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "demo.db"

# 时间统一使用 UTC（与项目全局约定一致，见 docs/API.md）
UTC = timezone.utc


def now_utc() -> datetime:
    """当前 UTC 时间（不带时区后缀，与 models.utcnow 写入格式一致）。"""
    return datetime.now(UTC).replace(tzinfo=None)


def _dt(value) -> str:
    """把 datetime 转成 sqlite3 期望的字符串格式。

    Python 3.12 起 sqlite3 默认的 datetime 适配器已弃用，这里显式格式化，
    输出与历史默认适配器一致的 "YYYY-MM-DD HH:MM:SS.ffffff"。
    """
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S.%f")
    return value


def build_demo_data(nickname: str) -> dict:
    """构造演示账号的完整数据集。

    覆盖答辩主线的每个环节：课程 -> 文档 -> 知识点 -> 题目 -> 答题记录
    （含错题）-> 复习任务 -> 积分流水 -> 打卡 -> 专注记录 -> 好友关系。
    """
    ts = now_utc()
    created = ts - timedelta(days=14)

    return {
        "nickname": nickname,
        # 演示账号走「测试登录」通道，openid 必须为 NULL 才能被复用（见 seed() 内注释）
        "avatar_url": None,
        "points": 128,
        "courses": [
            {
                "name": "数据结构与算法",
                "description": "答辩演示课程：线性表、树、图与常用算法",
                "created_at": created,
            },
            {
                "name": "计算机组成原理",
                "description": "答辩演示课程：CPU、存储层次与指令系统",
                "created_at": created + timedelta(days=1),
            },
        ],
        "documents": [
            {
                "course_idx": 0,
                "filename": "数据结构复习提纲.pdf",
                "summary": "线性表、栈队列、树与二叉树、图、查找与排序五大部分的复习提纲。",
                "page_count": 4,
                "file_format": "pdf",
                "created_at": created + timedelta(hours=2),
                "knowledge_points": [
                    {
                        "title": "线性表与顺序存储",
                        "content": "线性表是由同一类型元素组成的有限序列。顺序存储在内存中分配连续空间，"
                                  "支持 O(1) 随机访问，但插入与删除需要移动元素，平均代价 O(n)。",
                        "summary": "连续空间、随机访问 O(1)、插删 O(n)",
                        "page_start": 1,
                        "page_end": 1,
                        "section_title": "第1页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "easy",
                                "question_text": "在顺序存储结构的线性表中，插入一个元素的时间复杂度是？",
                                "options": ["O(1)", "O(n)", "O(log n)", "O(n log n)"],
                                "answer_text": "B",
                                "explanation": "顺序表需要移动插入位置之后的元素，平均移动 n/2 个，故为 O(n)。",
                            },
                            {
                                "question_type": "boolean",
                                "difficulty": "easy",
                                "question_text": "顺序存储结构支持按下标随机访问元素。",
                                "options": [],
                                "answer_text": "正确",
                                "explanation": "由连续地址可直接计算元素地址，随机访问复杂度为 O(1)。",
                            },
                        ],
                    },
                    {
                        "title": "栈与队列的存储结构",
                        "content": "栈是后进先出（LIFO）的线性表，队列是先进先出（FIFO）的线性表。"
                                  "两者都可用顺序存储或链式存储实现，顺序栈设栈顶指针即可。",
                        "summary": "栈 LIFO、队列 FIFO，两者均可用顺序或链式实现",
                        "page_start": 2,
                        "page_end": 2,
                        "section_title": "第2页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "easy",
                                "question_text": "下列哪种数据结构遵循先进先出（FIFO）原则？",
                                "options": ["栈", "队列", "堆", "二叉搜索树"],
                                "answer_text": "B",
                                "explanation": "队列的队尾入队、队头出队，元素按进入顺序依次离开。",
                            },
                            {
                                "question_type": "single",
                                "difficulty": "medium",
                                "question_text": "使用顺序栈实现时，若栈满再入栈会发生什么？",
                                "options": [
                                    "自动扩容",
                                    "上溢（溢出）",
                                    "自动转移到队列",
                                    "忽略该操作",
                                ],
                                "answer_text": "B",
                                "explanation": "顺序栈容量固定，入栈时若已满则发生上溢，需要预设最大容量或改为链式。",
                            },
                        ],
                    },
                    {
                        "title": "二叉树的性质与遍历",
                        "content": "二叉树每个结点至多有两个子树。二叉树的重要性质：第 i 层最多有 2^(i-1) 个结点，"
                                  "深度为 k 的二叉树最多有 2^k - 1 个结点。遍历方式包括先序、中序、后序与层序。",
                        "summary": "第 i 层最多 2^(i-1) 个结点，深度 k 最多 2^k-1 个",
                        "page_start": 3,
                        "page_end": 3,
                        "section_title": "第3页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "medium",
                                "question_text": "深度为 k 的二叉树最多包含多少个结点？",
                                "options": ["2^k", "2^k - 1", "k^2", "2k"],
                                "answer_text": "B",
                                "explanation": "由每层最多结点数逐层求和可得：2^0 + 2^1 + ... + 2^(k-1) = 2^k - 1。",
                            },
                            {
                                "question_type": "multiple",
                                "difficulty": "medium",
                                "question_text": "以下哪些属于二叉树的遍历方式？",
                                "options": ["先序遍历", "中序遍历", "后序遍历", "层序遍历", "哈希遍历"],
                                "answer_text": "A,B,C,D",
                                "explanation": "二叉树有四种经典遍历：先序、中序、后序（深度优先）与层序（广度优先）。",
                            },
                        ],
                    },
                    {
                        "title": "图的存储与最小生成树",
                        "content": "图的邻接矩阵空间复杂度为 O(n^2)，邻接表为 O(n+e)。最小生成树可用 Prim 算法"
                                  "（适用于稠密图）与 Kruskal 算法（适用于稀疏图）求解。",
                        "summary": "邻接矩阵 O(n^2)、邻接表 O(n+e)；Prim 稠密、Kruskal 稀疏",
                        "page_start": 4,
                        "page_end": 4,
                        "section_title": "第4页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "medium",
                                "question_text": "Kruskal 算法更适合哪一类图？",
                                "options": ["稠密图", "稀疏图", "完全图", "有向图"],
                                "answer_text": "B",
                                "explanation": "Kruskal 按边权排序逐步合并连通分量，适合边数少的稀疏图；"
                                             "Prim 从顶点出发逐步扩展，更适合稠密图。",
                            },
                        ],
                    },
                ],
            },
            {
                # 第二门课也要有文档，否则知识图谱 / 记忆卡片页打开是空的
                "course_idx": 1,
                "filename": "计算机组成原理提纲.pdf",
                "summary": "计算机组成原理复习提纲：数据表示、存储系统、指令系统与 CPU。",
                "page_count": 3,
                "file_format": "pdf",
                "created_at": created + timedelta(days=1, hours=3),
                "knowledge_points": [
                    {
                        "title": "冯·诺依曼体系结构",
                        "content": "冯·诺依曼体系结构的核心特征是存储程序：程序与数据同样以二进制形式"
                                  "存放在存储器中，由 CPU 顺序取指执行，分为运算器、控制器、存储器与输入输出设备。",
                        "summary": "存储程序、程序数据同存、CPU 顺序取指执行",
                        "page_start": 1,
                        "page_end": 1,
                        "section_title": "第1页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "easy",
                                "question_text": "冯·诺依曼体系结构的核心思想是？",
                                "options": [
                                    "存储程序",
                                    "流水线并行",
                                    "多级缓存",
                                    "分布式存储",
                                ],
                                "answer_text": "A",
                                "explanation": "存储程序思想指程序指令与数据统一存放在存储器中，由 CPU 自动取指执行。",
                            },
                        ],
                    },
                    {
                        "title": "Cache 与存储层次",
                        "content": "存储器按速度与容量呈层次结构：寄存器最快最小，Cache 次之，主存再慢，"
                                  "外存最慢最大。Cache 利用程序访问的局部性原理提高命中率。",
                        "summary": "寄存器 > Cache > 主存 > 外存；依据局部性原理",
                        "page_start": 2,
                        "page_end": 2,
                        "section_title": "第2页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "medium",
                                "question_text": "Cache 能提高访存速度，主要依据的原理是？",
                                "options": [
                                    "程序访问的局部性原理",
                                    "流水线并行原理",
                                    "分布式计算原理",
                                    "数据冗余原理",
                                ],
                                "answer_text": "A",
                                "explanation": "时间局部性与空间局部性使得小容量 Cache 能缓存热点指令与数据。",
                            },
                        ],
                    },
                    {
                        "title": "指令周期与流水线",
                        "content": "一条指令的执行分为取指、分析与执行等阶段。若把各阶段重叠执行即形成流水线，"
                                  "理想情况下 n 级流水线执行 k 条指令需要 k + n - 1 个时钟周期。",
                        "summary": "n 级流水线执行 k 条指令耗时 k + n - 1 个周期",
                        "page_start": 3,
                        "page_end": 3,
                        "section_title": "第3页",
                        "questions": [
                            {
                                "question_type": "single",
                                "difficulty": "hard",
                                "question_text": "理想情况下，5 级流水线执行 20 条指令需要多少个时钟周期？",
                                "options": ["20", "24", "25", "100"],
                                "answer_text": "B",
                                "explanation": "流水线填充与排空需要 n-1 = 4 个额外周期，总计 20 + 5 - 1 = 24 个周期。",
                            },
                        ],
                    },
                ],
            },
        ],
        # 答题记录：前 4 题故意做错 2 题，用于演示错题本；其余做对
        "wrong_answer_indices": [1, 4],
        # 复习任务：2 条到期、1 条未到期
        "review_due_count": 2,
        # 积分流水
        "point_ledgers": [
            ("upload_document", 10, ts - timedelta(days=12)),
            ("answer_question", 5, ts - timedelta(days=11)),
            ("review_card", 5, ts - timedelta(days=10)),
            ("focus_session", 3, ts - timedelta(days=8)),
            ("daily_checkin", 2, ts - timedelta(days=6)),
            ("answer_question", 5, ts - timedelta(days=4)),
            ("review_card", 5, ts - timedelta(days=2)),
        ],
        # 打卡记录：连续 5 天
        "checkin_days": 5,
        # 专注记录
        "focus_sessions": [
            (25, 1500, 3, "completed", ts - timedelta(days=5, hours=2)),
            (30, 1800, 3, "completed", ts - timedelta(days=2, hours=1)),
        ],
        # 第二个账号：用于演示「添加好友 -> 对方确认」流程。
        # 昵称带「同组」便于现场搜索定位。
        "buddy": {
            "nickname": "同组同学",
            "points": 96,
            "course_name": "高等数学",
            "course_description": "同组同学的学习课程，用于演示好友与排行榜",
            "focus_sessions": [
                (45, 2700, 3, "completed", ts - timedelta(days=3, hours=4)),
            ],
        },
    }


def seed(nickname: str, reset: bool = False) -> int:
    """写入演示账号数据，返回新建（或补齐）的用户 id。"""
    if not DB_PATH.exists():
        print(f"[错误] 找不到数据库 {DB_PATH}，请先运行 run_demo.py 初始化。", file=sys.stderr)
        return 1

    data = build_demo_data(nickname)
    ts = now_utc()          # 统一时间基准，供答题/复习/积分等记录使用
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    try:
        cur.execute("PRAGMA foreign_keys = ON")

        # ---- 0. 可选：清理同名账号的旧数据（彻底重来）----
        if reset:
            # 主账号与 buddy 账号一起清理，保证 --reset 后是全新状态
            for target_nickname in (nickname, data["buddy"]["nickname"]):
                row = cur.execute(
                    "SELECT id FROM users WHERE nickname = ?", (target_nickname,)
                ).fetchone()
                if row:
                    uid = row[0]
                    print(f"[reset] 发现账号「{target_nickname}」id={uid}，清理其关联数据…")
                    _purge(cur, uid)
                    cur.execute("DELETE FROM users WHERE id = ?", (uid,))
            conn.commit()

        # ---- 1. 用户 ----
        row = cur.execute(
            "SELECT id FROM users WHERE nickname = ?", (nickname,)
        ).fetchone()
        if row:
            uid = row[0]
            print(f"[1/9] 用户已存在，沿用 id={uid}")
        else:
            # openid 必须为 NULL：auth_service.test_login 的复用条件是
            # 「openid IS NULL AND nickname = ?」，填了 openid 就复用不到，
            # 现场登录会另建一个空账号，导致课程/积分全为 0。
            cur.execute(
                "INSERT INTO users (openid, nickname, avatar_url, created_at, updated_at, points)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (None, nickname, None, _dt(now_utc()), _dt(now_utc()), 0),
            )
            uid = cur.lastrowid
            print(f"[1/9] 创建用户 id={uid} 昵称={nickname}")

        # ---- 2. 课程 ----
        course_ids = []
        for c in data["courses"]:
            exist = cur.execute(
                "SELECT id FROM courses WHERE user_id = ? AND name = ?", (uid, c["name"])
            ).fetchone()
            if exist:
                course_ids.append(exist[0])
            else:
                cur.execute(
                    "INSERT INTO courses (user_id, name, description, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (uid, c["name"], c["description"], _dt(c["created_at"]), _dt(c["created_at"])),
                )
                course_ids.append(cur.lastrowid)
        print(f"[2/9] 课程就绪：{len(course_ids)} 门")

        # ---- 3~6. 文档 / 知识点 / 题目 ----
        kp_ids: list[int] = []
        question_ids: list[int] = []
        for doc in data["documents"]:
            cur.execute(
                "INSERT INTO documents (course_id, filename, file_path, file_size, status,"
                " page_count, error_message, summary, created_at, updated_at, file_format)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    course_ids[doc["course_idx"]],
                    doc["filename"],
                    f"demo/{doc['filename']}",
                    2048,
                    "parsed",
                    doc["page_count"],
                    None,
                    doc["summary"],
                    _dt(doc["created_at"]),
                    _dt(doc["created_at"]),
                    doc["file_format"],
                ),
            )
            doc_id = cur.lastrowid
            for kp in doc["knowledge_points"]:
                cur.execute(
                    "INSERT INTO knowledge_points (document_id, title, content, summary,"
                    " page_start, page_end, section_title, created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        doc_id, kp["title"], kp["content"], kp["summary"],
                        kp["page_start"], kp["page_end"], kp["section_title"],
                        _dt(doc["created_at"]), _dt(doc["created_at"]),
                    ),
                )
                kp_id = cur.lastrowid
                kp_ids.append(kp_id)
                for q in kp["questions"]:
                    cur.execute(
                        "INSERT INTO questions (knowledge_point_id, question_type, difficulty,"
                        " question_text, options_json, answer_text, explanation, created_at, updated_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            kp_id, q["question_type"], q["difficulty"], q["question_text"],
                            json.dumps(q["options"], ensure_ascii=False),
                            q["answer_text"], q["explanation"],
                            _dt(doc["created_at"]), _dt(doc["created_at"]),
                        ),
                    )
                    question_ids.append(cur.lastrowid)
        print(f"[3/9] 文档与知识点就绪：知识点 {len(kp_ids)} 个")
        print(f"[4/9] 题目就绪：{len(question_ids)} 道")

        # ---- 7. 答题记录（含错题）----
        if cur.execute(
            "SELECT COUNT(*) FROM answer_records WHERE user_id = ?", (uid,)
        ).fetchone()[0] == 0:
            wrong_idx = set(data["wrong_answer_indices"])
            answered = ts - timedelta(days=3)
            for i, qid in enumerate(question_ids):
                is_correct = i not in wrong_idx
                user_answer = "A" if not is_correct else "B"
                cur.execute(
                    "INSERT INTO answer_records (user_id, question_id, user_answer,"
                    " is_correct, answered_at, removed_at) VALUES (?, ?, ?, ?, ?, NULL)",
                    (uid, qid, user_answer, 1 if is_correct else 0, _dt(answered)),
                )
            print(f"[5/9] 答题记录 {len(question_ids)} 条（含错题 {len(wrong_idx)} 条）")
        else:
            print("[5/9] 答题记录已存在，跳过")

        # ---- 8. 复习任务 ----
        if cur.execute(
            "SELECT COUNT(*) FROM review_tasks WHERE user_id = ?", (uid,)
        ).fetchone()[0] == 0:
            due_count = data["review_due_count"]
            for i, kp_id in enumerate(kp_ids):
                # 前 due_count 条已到期（今天零点前），其余在未来
                if i < due_count:
                    due = ts.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=1)
                    status = "pending"
                else:
                    due = ts + timedelta(days=3)
                    status = "pending"
                cur.execute(
                    "INSERT INTO review_tasks (user_id, knowledge_point_id, due_at, status,"
                    " ease_factor, review_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (uid, kp_id, _dt(due), status, 2.5, 0, _dt(ts - timedelta(days=5))),
                )
            print(f"[6/9] 复习任务 {len(kp_ids)} 条（其中 {due_count} 条已到期）")
        else:
            print("[6/9] 复习任务已存在，跳过")

        # ---- 9. 积分流水 / 打卡 / 专注 ----
        if cur.execute(
            "SELECT COUNT(*) FROM point_ledgers WHERE user_id = ?", (uid,)
        ).fetchone()[0] == 0:
            balance = 0
            for idx, (reason, amount, when) in enumerate(data["point_ledgers"]):
                balance += amount
                # ref_key 是防重复计分的幂等键（唯一约束 user_id+reason+ref_key），
                # 生产由 points_service 按业务主键生成，此处用可辨识的构造值。
                ref_key = f"seed:{reason}:{idx + 1}"
                cur.execute(
                    "INSERT INTO point_ledgers (user_id, amount, reason, ref_key,"
                    " balance_after, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (uid, amount, reason, ref_key, balance, _dt(when)),
                )
            cur.execute("UPDATE users SET points = ? WHERE id = ?", (balance, uid))
            print(f"[7/9] 积分流水 {len(data['point_ledgers'])} 条，余额 {balance}")
        else:
            print("[7/9] 积分流水已存在，跳过")

        if cur.execute(
            "SELECT COUNT(*) FROM checkins WHERE user_id = ?", (uid,)
        ).fetchone()[0] == 0:
            for i in range(data["checkin_days"]):
                day = (ts - timedelta(days=i)).date()
                cur.execute(
                    "INSERT INTO checkins (user_id, checkin_date, created_at) VALUES (?, ?, ?)",
                    (uid, day.isoformat(), _dt(ts)),
                )
            print(f"[8/9] 打卡记录 {data['checkin_days']} 天")
        else:
            print("[8/9] 打卡记录已存在，跳过")

        if cur.execute(
            "SELECT COUNT(*) FROM focus_sessions WHERE user_id = ?", (uid,)
        ).fetchone()[0] == 0:
            for planned, duration, points, status, when in data["focus_sessions"]:
                cur.execute(
                    "INSERT INTO focus_sessions (user_id, planned_minutes, duration_seconds,"
                    " points, status, started_at, finished_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        uid, planned, duration, points, status, _dt(when),
                        _dt(when + timedelta(seconds=duration)),
                    ),
                )
            print(f"[9/9] 专注记录 {len(data['focus_sessions'])} 条")
        else:
            print("[9/9] 专注记录已存在，跳过")

        # ---- 10. 同组同学（用于演示好友添加与确认流程）----
        buddy_uid = _seed_buddy(cur, data["buddy"], ts)
        print(f"[10/10] 同组同学账号就绪：uid={buddy_uid} 昵称={data['buddy']['nickname']}")

        conn.commit()
        print("")
        print("=" * 62)
        print(f"演示账号已就绪：昵称「{nickname}」  uid={uid}")
        print("演示时在登录页输入该昵称点「测试登录」即可。")
        print(f"好友流程演示用账号：「{data['buddy']['nickname']}」（搜索框输入「同组」可定位）")
        print("回退方式：python tools/seed_demo.py --nickname " + nickname + " --reset")
        print("=" * 62)
        return 0
    except Exception as exc:
        conn.rollback()
        print(f"[失败] {exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


def _seed_buddy(cur: sqlite3.Cursor, buddy: dict, ts: datetime) -> int:
    """创建「同组同学」账号，用于演示添加好友与确认流程。

    该账号预置：1 门课程、积分余额、1 条专注记录。
    不与主演示账号建立好友关系——好友需现场演示「发起 -> 确认」流程。
    """
    row = cur.execute(
        "SELECT id FROM users WHERE nickname = ?", (buddy["nickname"],)
    ).fetchone()
    if row:
        return row[0]

    # openid 同样为 NULL，保证「测试登录」能复用这个账号
    cur.execute(
        "INSERT INTO users (openid, nickname, avatar_url, created_at, updated_at, points)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (None, buddy["nickname"], None, _dt(ts - timedelta(days=10)), _dt(ts), buddy["points"]),
    )
    uid = cur.lastrowid

    cur.execute(
        "INSERT INTO courses (user_id, name, description, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            uid, buddy["course_name"], buddy["course_description"],
            _dt(ts - timedelta(days=10)), _dt(ts - timedelta(days=10)),
        ),
    )

    for planned, duration, points, status, when in buddy["focus_sessions"]:
        cur.execute(
            "INSERT INTO focus_sessions (user_id, planned_minutes, duration_seconds,"
            " points, status, started_at, finished_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                uid, planned, duration, points, status, _dt(when),
                _dt(when + timedelta(seconds=duration)),
            ),
        )

    # 一条积分流水，让「积分明细」页在好友视角下也有内容
    cur.execute(
        "INSERT INTO point_ledgers (user_id, amount, reason, ref_key, balance_after, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (uid, 3, "focus_session", "seed:buddy:focus:1", 3, _dt(ts - timedelta(days=3))),
    )
    return uid


def _purge(cur: sqlite3.Cursor, uid: int) -> None:
    """删除某用户的全部关联数据（--reset 用）。

    按外键依赖顺序级联清理：先删引用表，再删被引用表。
    """
    # 先取出该用户拥有的文档与知识点 id
    doc_ids = [
        r[0] for r in cur.execute(
            "SELECT d.id FROM documents d JOIN courses c ON d.course_id = c.id"
            " WHERE c.user_id = ?", (uid,)
        )
    ]
    kp_ids = [
        r[0] for r in cur.execute(
            "SELECT k.id FROM knowledge_points k JOIN documents d ON k.document_id = d.id"
            " JOIN courses c ON d.course_id = c.id WHERE c.user_id = ?", (uid,)
        )
    ]
    q_ids = [
        r[0] for r in cur.execute(
            "SELECT q.id FROM questions q JOIN knowledge_points k ON q.knowledge_point_id = k.id"
            " JOIN documents d ON k.document_id = d.id JOIN courses c ON d.course_id = c.id"
            " WHERE c.user_id = ?", (uid,)
        )
    ]

    def wipe(table: str, column: str, ids: list[int]) -> None:
        if not ids:
            return
        marks = ",".join("?" * len(ids))
        cur.execute(f"DELETE FROM {table} WHERE {column} IN ({marks})", ids)

    # 先删好友关系：friendships 引用 users，必须在删除用户之前清理，
    # 且要考虑双向引用（好友关系可能横跨两个待删账号）。
    cur.execute(
        "DELETE FROM friendships WHERE user_id = ? OR friend_id = ?", (uid, uid)
    )
    wipe("answer_records", "user_id", [uid])
    wipe("review_tasks", "user_id", [uid])
    wipe("point_ledgers", "user_id", [uid])
    wipe("checkins", "user_id", [uid])
    wipe("focus_sessions", "user_id", [uid])
    wipe("flashcards", "user_id", [uid])
    # 以下几张表按知识点归属，需在删除知识点之前清理（否则外键失败）
    wipe("flashcards", "knowledge_point_id", kp_ids)
    wipe("favorites", "user_id", [uid])
    wipe("favorites", "knowledge_point_id", kp_ids)
    wipe("tutor_sessions", "user_id", [uid])
    wipe("tutor_sessions", "knowledge_point_id", kp_ids)
    wipe("answer_records", "question_id", q_ids)
    wipe("mock_exam_items", "question_id", q_ids)
    wipe("questions", "id", q_ids)
    wipe("knowledge_points", "id", kp_ids)
    wipe("documents", "id", doc_ids)
    wipe("courses", "user_id", [uid])


def main() -> int:
    parser = argparse.ArgumentParser(description="答辩演示数据准备")
    parser.add_argument("--nickname", default="答辩演示", help="演示账号昵称（默认：答辩演示）")
    parser.add_argument("--reset", action="store_true", help="先删除同名账号再重建")
    args = parser.parse_args()

    print(f"目标数据库：{DB_PATH}")
    print(f"演示昵称：{args.nickname}")
    print("-" * 62)
    return seed(args.nickname, reset=args.reset)


if __name__ == "__main__":
    sys.exit(main())
