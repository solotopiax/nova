"""从中国政府网核对下一年度通知。检查失败时不推算假期，也不改动已入库的工作日。"""

from contextlib import closing
from datetime import date
import html
import json
import logging
import re
import threading
import unicodedata
from urllib.request import HTTPRedirectHandler, build_opener

from report_time import beijing_day
from work_calendar import HOURS, SOURCES, WorkCalendar, available_years


# 中国政府网“国务院文件”栏目使用此目录。只允许同站正式政策文件，禁止跟随重定向。
_INDEX = "https://www.gov.cn/zhengce/zhengceku/gwywj/TONGYONGGAILAN.json"
_DOCUMENT = re.compile(r"https://www\.gov\.cn/zhengce/zhengceku/(\d{6})/content_\d+\.htm")
_HOLIDAYS = {"元旦", "春节", "清明节", "劳动节", "端午节", "中秋节", "国庆节"}


class _NotPublished(LookupError):
    """官方目录中暂未找到指定年度的正式通知。"""


class _NoRedirect(HTTPRedirectHandler):
    """目录和正文都必须直接来自允许的地址。"""

    def redirect_request(self, *args, **kwargs):
        """拒绝重定向，由调用方按下载失败处理。"""
        return None


def _read(url):
    """按固定上限读取官方目录或通知，保留系统证书校验并限制单次等待时间。"""
    if url != _INDEX and not _DOCUMENT.fullmatch(url):
        raise ValueError("非官方通知地址")
    limit = 4 * 1024 * 1024 if url == _INDEX else 512 * 1024
    with build_opener(_NoRedirect).open(url, timeout=6) as response:
        data = response.read(limit + 1)
        if response.status != 200 or len(data) > limit:
            raise ValueError("通知响应异常")
        return data.decode("utf-8-sig")


def _date(year, text, month=None):
    """核实公历日期与通知标注的星期；只有假期结束日允许省略同月月份。"""
    match = re.fullmatch(r"(?:(\d{1,2})月)?(\d{1,2})日\((?:农历[^()]{1,12}、)?周([一二三四五六日])\)", text)
    if not match or not (match[1] or month):
        raise ValueError("日期缺失")
    day = date(year, int(match[1] or month), int(match[2]))
    if "一二三四五六日"[day.weekday()] != match[3]:
        raise ValueError("星期不一致")
    return day


def _parse(year, title, published, page):
    """仅接受完整的年度通知，逐项核实放假区间、总天数和周末补班，格式变化时停止入库。"""
    text = html.unescape(re.sub(r"<[^>]*>", "", page))
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))
    head, _, body = text.partition("放假调休日期的具体安排通知如下。")
    signed = re.search(r"国务院办公厅(\d{4})年(\d{1,2})月(\d{1,2})日", body)
    if not re.search(rf"{title}国办发明电〔{year-1}〕\d+号", head) or not signed:
        raise ValueError("缺少正式文号或落款")
    issued = date(*map(int, signed.groups()))
    if issued.year != year - 1 or issued > published:
        raise ValueError("落款日期不符")
    body = body[:signed.start()]
    schedule, _, footer = re.split(r"(鼓励单位|节假日期间)", body, maxsplit=1)
    if "上班" in footer or "调休" in footer:
        raise ValueError("另有调休安排")
    # 兼容中秋国庆合并、跨月放假、单日放假不调休等通知写法。
    entries = re.split(r"(?<=。)(?=[一二三四五六七]、)", schedule)
    holidays, makeups, names = [], set(), set()
    last = None
    for number, entry in enumerate(entries):
        if not entry.startswith("一二三四五六七"[number:number+1] + "、"):
            raise ValueError("假期序号缺失")
        name, times = entry[2:].split(":", 1)
        parts = name.split("、")
        combined = len(parts) == 2 and set(parts) == {"国庆节", "中秋节"}
        if (len(parts) > 1 and not combined) or names.intersection(parts):
            raise ValueError("假期重复或合并错误")
        names.update(parts)
        block, extra = times.split("。", 1)
        span = re.fullmatch(r"(.+?)放假(调休)?(?:,共)?(\d+)天(,不调休)?", block)
        if not span or bool(span[2]) != bool(extra) or (span[4] and extra):
            raise ValueError("假期或补班不完整")
        start, until, end = span[1].partition("至")
        first = _date(year, start)
        last_day = _date(year, end, first.month) if until else first
        count = (last_day - first).days + 1
        if (last and first <= last) or count <= 0 or count != int(span[3]):
            raise ValueError("放假区间或天数异常")
        last = last_day
        holidays.append((name, first.isoformat()[5:], last_day.isoformat()[5:]))
        if extra:
            if not extra.endswith("上班。"):
                raise ValueError("补班说明不完整")
            for value in extra[:-3].split("、"):
                day = _date(year, value)
                if day.weekday() < 5 or day in makeups:
                    raise ValueError("补班日期异常")
                makeups.add(day)
    shifts = tuple(day.isoformat()[5:] for day in sorted(makeups))
    if names != _HOLIDAYS or any(a <= d <= b for _, a, b in holidays for d in shifts):
        raise ValueError("假期缺失或和补班冲突")
    return tuple(holidays), shifts


def _fetch(year, today):
    """由目录唯一标题定位通知，核实发布时间与链接，再下载正文。"""
    title = f"国务院办公厅关于{year}年部分节假日安排的通知"
    entries = [row for row in json.loads(_read(_INDEX)) if row.get("TITLE") == title]
    if not entries:
        raise _NotPublished("目录尚无本年度通知")
    row, = entries
    url = row["URL"]
    published = date.fromisoformat(row["DOCRELPUBTIME"])
    match = _DOCUMENT.fullmatch(url)
    if not match or match[1] != published.strftime("%Y%m") or published.year != year - 1 or published > today:
        raise ValueError("通知来源或发布日期不符")
    return url, _parse(year, title, published, _read(url))


def install(db):
    """每个待补年度只留一行更新状态，服务重启也不重复访问。"""
    db.execute("""CREATE TABLE IF NOT EXISTS work_calendar_updates(
        year INTEGER PRIMARY KEY, checked_day TEXT NOT NULL, warning TEXT NOT NULL,
        source TEXT, updated_at INTEGER)""")


def _missing(years, today):
    """当年优先，11 月起提前检查下一年，不外推未公布日期。"""
    if today.year not in years:
        return today.year
    if today.month >= 11 and today.year + 1 not in years:
        return today.year + 1
    return None


def warning(db, now):
    """供巡检和设置页共用年度缺表状态，不发起网络请求。"""
    missing = _missing(available_years(db), beijing_day(now))
    if not missing:
        return ""
    row = db.execute("SELECT warning FROM work_calendar_updates WHERE year=?", (missing,)).fetchone()
    reason = row[0] if row and row[0] else "等待核验国务院办公厅通知"
    return f"{missing} 年日历暂缺，{reason}。缺失日期暂停累计工作时长，每天自动检查一次。"


def report(db, year, now):
    """供维护台只读查询整年日历。展示所选年度来源，即使查看往年也提示当年或次年缺表。"""
    years = available_years(db)
    rows = db.execute("""SELECT day,national,spring_early,hours FROM work_calendar
                       WHERE day BETWEEN ? AND ? ORDER BY day""", (f"{year}-01-01", f"{year}-12-31"))
    days = [dict(day=d, national=n, spring_early=bool(e), hours=h) for d, n, e, h in rows] if year in years else []
    source, updated = db.execute("SELECT source,updated_at FROM work_calendar_updates WHERE year=?",
                                 (year,)).fetchone() or (None, None)
    if not _DOCUMENT.fullmatch(source or ""):
        source, updated = SOURCES.get(year, ""), None
    message = warning(db, now) or ("" if days else f"{year} 年日历尚未录入。")
    return dict(year=year, years=years, hours=HOURS, days=days, source=source, updated_at=updated, warning=message)


class Updater:
    """由真实巡检线程唤醒，网络与写库都在独立线程执行，不阻塞巡检。"""

    def __init__(self, connect, on_update):
        """接收监控库连接工厂，以及提交成功后替换内存日历的回调。"""
        self.connect, self.on_update = connect, on_update
        self._day = self._thread = None
        self._closed = threading.Event()

    def check(self, now):
        """同一北京时间日期最多启动一次后台检查，已完整入库时无需联网。"""
        today = beijing_day(now)
        if self._closed.is_set() or self._day == today or (self._thread and self._thread.is_alive()):
            return
        self._day = today
        self._thread = threading.Thread(target=self._run, args=(today, now), name="nova-issues-calendar", daemon=True)
        self._thread.start()

    def _run(self, today, now):
        """先提交当日查询标记再联网，校验成功后同事务写入完整年度和来源。"""
        try:
            with closing(self.connect()) as db:
                with db:
                    year = _missing(available_years(db), today)
                    if not year:
                        return
                    # 当年补齐后若当日重启，也不立即请求下一年。
                    claimed = db.execute("""INSERT INTO work_calendar_updates(year,checked_day,warning)
                        SELECT ?1,?2,'' WHERE NOT EXISTS (SELECT 1 FROM work_calendar_updates WHERE checked_day=?2)
                        ON CONFLICT(year) DO UPDATE SET checked_day=excluded.checked_day""", (year, today.isoformat()))
                    if not claimed.rowcount:
                        return
                try:
                    url, notice = _fetch(year, today)
                except Exception as exc:
                    if isinstance(exc, _NotPublished):
                        reason = "中国政府网尚未收录年度通知"
                    elif isinstance(exc, OSError):
                        reason = "暂时无法连接中国政府网"
                    else:
                        reason = "官方通知格式或日期未通过核验，请检查原文"
                    logging.warning("%s 年工作日历更新失败，%s（%s）", year, reason, type(exc).__name__)
                    with db:
                        db.execute("UPDATE work_calendar_updates SET warning=? WHERE year=?", (reason, year))
                    return
                if self._closed.is_set():
                    return
                with db:
                    calendar = WorkCalendar.install(db, {year: notice})
                    db.execute("UPDATE work_calendar_updates SET source=?,updated_at=?,warning='' WHERE year=?",
                               (url, int(now), year))
            self.on_update(calendar)
        except Exception:
            logging.exception("工作日历更新失败，保留已提交的年度数据")

    def close(self):
        """服务退出时停止新检查，并等待当前检查释放数据库连接。"""
        self._closed.set()
        if self._thread:
            self._thread.join()
