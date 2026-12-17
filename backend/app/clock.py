"""统一「按天」语义的时区口径：业务上的今天一律按北京时间（UTC+8）计算。

背景
----
数据库统一存 naive UTC（见 models.utcnow），因为时间戳是绝对时刻；
但「今日新增」「今天打卡」「日趋势」这类**按天**的语义必须以用户所在时区为准。
此前 store 用 UTC、过滤用 date.today()（服务器本地日），在 UTC+8 的
00:00–08:00 之间会错位一天：凌晨打卡被记到昨天、后台「今日」指标少算。

约定
----
* 绝对时刻（created_at / due_at 等）继续用 utcnow 存 UTC；
* 所有「今天/某天」的判断与区间过滤，统一走本模块。
"""

from datetime import date, datetime, time, timedelta, timezone

# 中国固定 UTC+8，自 1991 年起无夏令时，用固定偏移即可，不依赖 tzdata
LOCAL_OFFSET = timedelta(hours=8)


def local_now() -> datetime:
    """当前北京时间（naive，便于与库中的 naive UTC 直接做加减）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None) + LOCAL_OFFSET


def local_today() -> date:
    """今天的本地日期（业务口径的唯一来源）。"""
    return local_now().date()


def local_day_bounds(day: date) -> tuple[datetime, datetime]:
    """本地某天对应的 UTC 区间 [start, end)，用于过滤 naive UTC 字段。"""
    start = datetime.combine(day, time.min) - LOCAL_OFFSET
    return start, start + timedelta(days=1)


def to_local(utc_value: datetime | None) -> datetime | None:
    """把库里的 naive UTC 时间转成本地 naive 时间，供展示层使用。"""
    if utc_value is None:
        return None
    return utc_value + LOCAL_OFFSET


def utc_iso(value: datetime | None) -> str | None:
    """把库里的 naive UTC 时间序列化为带时区标识的 ISO 8601 字符串（如 ...T08:14:11Z）。

    MySQL DATETIME 本身不保存时区，库里继续统一存 naive UTC；
    接口层输出统一补上 UTC 标识（Z），前端与第三方调用方不需要再猜时区或手工加减 8 小时。
    已带时区的 datetime 会先换算成 UTC，避免出现 +08:00 混入。
    """
    if value is None:
        return None
    aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return aware.isoformat().replace("+00:00", "Z")


def iso_or_date(value):
    """通用序列化：datetime 带 Z 的 UTC 时间戳；date 保持 YYYY-MM-DD；None 原样返回。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return utc_iso(value)
    return value.isoformat()
