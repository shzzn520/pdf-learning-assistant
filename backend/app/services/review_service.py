"""复习算法：艾宾浩斯遗忘曲线的天级简化序列 + 简化 SM-2 难度因子。

用户确认：按艾宾浩斯遗忘曲线复习（PRD 的 1/3/7/15/30 与 TechDesign 的 1/3/7/15 冲突时，
改用经典天级序列 1/2/4/7/15/30 天）。TechDesign 8 的其余规则保留：
- 初始 ease_factor = 2.5
- 答对且连续答对时延长间隔；答错后安排次日复习
"""
from datetime import datetime, timedelta

# 艾宾浩斯经典天级复习间隔（用户确认采用）
EBBINGHAUS_INTERVALS = [1, 2, 4, 7, 15, 30]


def next_due(now: datetime, review_count: int, ease_factor: float, is_correct: bool) -> tuple[datetime, float, int]:
    """返回 (下一次到期时间, 新 ease_factor, 新 review_count)。

    - 答错：次日复习（1 天），ease_factor 略降但不低于 1.3，连续次数归零。
    - 答对：按当前 review_count 取序列间隔，乘 ease_factor 取整；连续次数 +1。
    """
    ef = float(ease_factor)
    if not is_correct:
        ef = max(1.3, round(ef - 0.2, 2))
        return now + timedelta(days=1), ef, 0

    ef = min(3.0, round(ef + 0.1, 2))
    idx = min(int(review_count), len(EBBINGHAUS_INTERVALS) - 1)
    days = max(1, round(EBBINGHAUS_INTERVALS[idx] * ef / 2.5))
    return now + timedelta(days=days), ef, int(review_count) + 1
