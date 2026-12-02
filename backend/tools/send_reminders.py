"""批量下发复习提醒。

用途：本地演示或服务器计划任务（cron / Windows 计划任务）定时跑一次，
给「还有订阅额度」且「今天有待复习任务」的用户各发一条。

用法：
    python tools/send_reminders.py           # 真实下发
    python tools/send_reminders.py --dry     # 只列出目标用户，不调用微信

注意：微信订阅消息是一次性的，每发一条额度减一，发完需用户重新授权。
所以这个脚本的产出通常是「今天能发几条」，而不是「每天都能发」。
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# 允许直接 `python tools/send_reminders.py` 运行时找到 app 包
sys.path.insert(0, str(BASE_DIR))

# 与 run_demo.py 保持一致：先读 .env，再用 setdefault 兜底为 SQLite。
# 这样本地演示不必先装 MySQL，生产环境只要在 .env 配了 DATABASE_URL 就会用它。
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:
    pass

os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'demo.db').as_posix()}")

from app import create_app  # noqa: E402
from app.errors import BizError  # noqa: E402
from app.services import notification_service, wechat_service  # noqa: E402


def main() -> int:
    dry = "--dry" in sys.argv
    app = create_app()

    with app.app_context():
        if not wechat_service.is_reminder_ready():
            print("[跳过] 未配置 WX_APPID / WX_APP_SECRET / WX_REVIEW_TMPL_ID")
            return 1

        targets = notification_service.users_need_reminder()
        print(f"待下发用户：{len(targets)} 个")
        if not targets:
            print("没有需要提醒的用户（要么没额度，要么今天没有待复习任务）")
            return 0

        sent, failed = 0, 0
        for item in targets:
            label = f"user={item['user_id']} 待复习={item['count']} 逾期={item['overdue']}"
            if dry:
                print(f"[dry] {label}")
                continue
            try:
                result = notification_service.send_now(item["user_id"])
                print(f"[ok] {label} → 剩余额度 {result['quota']}")
                sent += 1
            except BizError as exc:
                print(f"[fail] {label} → {exc.message}")
                failed += 1

        if not dry:
            print(f"\n完成：成功 {sent} 条，失败 {failed} 条")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
