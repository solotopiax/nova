"""维护台与可读报告使用北京时间，协议时间戳和存储日桶保持原口径。"""

from datetime import datetime, timedelta, timezone

BEIJING = timezone(timedelta(hours=8))
OFFSET = int(BEIJING.utcoffset(None).total_seconds())


def beijing_time(stamp):
    return datetime.fromtimestamp(stamp, BEIJING).strftime("%Y-%m-%d %H:%M:%S")


def beijing_day(stamp):
    return datetime.fromtimestamp(stamp, BEIJING).date()
