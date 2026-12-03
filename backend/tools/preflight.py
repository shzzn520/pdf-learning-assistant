"""答辩前自检：检查后端、演示数据、小程序产物是否就绪。

用法（在后端目录下）：
    python tools/preflight.py

全部通过返回退出码 0，任一失败返回 1。
不修改任何文件，纯只读检查。
"""

import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent   # backend/
ROOT = BASE_DIR.parent                              # 项目根

ok = True


def check(label: str, passed: bool, detail: str = "") -> None:
    """打印单项检查结果，任一失败即标记整体不通过。"""
    global ok
    print(f"[{'OK  ' if passed else 'FAIL'}] {label}" + (f"  {detail}" if detail else ""))
    if not passed:
        ok = False


def check_backend() -> None:
    """后端存活探测。401 也算存活——说明路由通了，只是没带 token。"""
    try:
        req = urllib.request.Request("http://127.0.0.1:8000/api/v1/courses")
        urllib.request.urlopen(req, timeout=5)
        alive = True
    except urllib.error.HTTPError:
        alive = True   # 有 HTTP 响应说明服务在跑
    except Exception:
        alive = False
    check("后端 8000 端口存活", alive, "" if alive else "-> cd backend && python run_demo.py")


def check_demo_data() -> None:
    """演示账号「答辩演示」及其关联数据是否齐全。"""
    db = BASE_DIR / "demo.db"
    if not db.exists():
        check("demo.db 存在", False, "-> cd backend && python run_demo.py（首次运行会自动创建）")
        return

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        row = conn.execute(
            "SELECT u.id, u.points,"
            " (SELECT COUNT(*) FROM courses WHERE user_id = u.id),"
            " (SELECT COUNT(*) FROM questions q JOIN knowledge_points k ON q.knowledge_point_id = k.id"
            "  JOIN documents d ON k.document_id = d.id JOIN courses c ON d.course_id = c.id"
            "  WHERE c.user_id = u.id),"
            " (SELECT COUNT(*) FROM answer_records WHERE user_id = u.id AND is_correct = 0),"
            " (SELECT COUNT(*) FROM review_tasks WHERE user_id = u.id AND status = 'pending')"
            " FROM users u WHERE u.nickname = '答辩演示'"
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        check("演示账号「答辩演示」存在", False,
              "-> cd backend && python tools/seed_demo.py")
        return

    check("演示账号「答辩演示」存在", True, f"uid={row[0]}")
    check("课程与题目数据完整", row[2] >= 2 and row[3] >= 5, f"课程 {row[2]} 门 / 题目 {row[3]} 道")
    check("积分余额 > 0", (row[1] or 0) > 0, f"{row[1]}")
    check("错题本有内容（用于演示）", row[4] >= 1, f"{row[4]} 道错题")
    check("复习任务已排期", row[5] >= 1, f"{row[5]} 条待复习")

    # buddy 账号用于演示加好友流程
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        buddy = conn.execute(
            "SELECT id FROM users WHERE nickname = '同组同学'"
        ).fetchone()
    finally:
        conn.close()
    check("好友演示账号「同组同学」存在", buddy is not None,
          "" if buddy else "-> cd backend && python tools/seed_demo.py")

    # 好友与聊天状态必须干净，否则现场演示「搜索 → 加好友 → 确认 → 聊一聊」会断链
    if buddy is not None:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            friend_rows = conn.execute(
                "SELECT COUNT(*) FROM friendships WHERE user_id IN (?, ?) OR friend_id IN (?, ?)",
                (row[0], buddy[0], row[0], buddy[0]),
            ).fetchone()[0]
            chat_rows = conn.execute(
                "SELECT COUNT(*) FROM chat_conversations WHERE user_id IN (?, ?) OR peer_id IN (?, ?)",
                (row[0], buddy[0], row[0], buddy[0]),
            ).fetchone()[0]
        finally:
            conn.close()
        check(
            "好友与聊天状态干净（可现场演示加好友）",
            friend_rows == 0 and chat_rows == 0,
            f"好友关系 {friend_rows} 行 / 会话 {chat_rows} 行"
            + ("" if (friend_rows == 0 and chat_rows == 0)
               else " -> cd backend && python tools/reset_demo_state.py --yes"),
        )


def check_frontend() -> None:
    """前端产物是否已构建。

    本地答辩用微信开发者工具打开 mp-weixin 产物；
    服务器部署用 H5 产物（/var/www/h5）。三者任一存在即认为前端就绪。
    """
    candidates = (
        (ROOT / "frontend" / "dist" / "build" / "mp-weixin" / "app.json",
         "-> cd frontend && npm run build:mp-weixin"),
        (ROOT / "frontend" / "dist" / "build" / "h5" / "index.html",
         "-> cd frontend && npm run build:h5"),
        (Path("/var/www/h5/index.html"), "-> 部署 H5 产物到 /var/www/h5"),
    )
    for path, hint in candidates:
        if path.exists():
            check("前端产物已构建", True, str(path))
            return
    check("前端产物已构建", False,
          "-> cd frontend && npm run build:mp-weixin（或部署 H5 到 /var/www/h5）")


def main() -> int:
    print("=" * 56)
    print("答辩前自检")
    print("=" * 56)
    check_backend()
    check_demo_data()
    check_frontend()
    print()
    if ok:
        print("全部通过，可以上台演示。")
        return 0
    print("存在失败项，请按上方提示处理后再上台。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
