"""把国务院年度放假、调休安排与公司作息合并到监控库。全部按北京时间。"""

from bisect import bisect_right
from calendar import isleap
from datetime import date, datetime, timedelta

from report_time import BEIJING, beijing_day


# 离线基线。日期为月日，假期含首尾两天，补班独立列出以保留冲突依据。
SOURCES = {
    2026: "https://www.gov.cn/zhengce/zhengceku/202511/content_7047091.htm",
    2027: "https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm",
}
NOTICES = {
    2026: (
        (("元旦", "01-01", "01-03"), ("春节", "02-15", "02-23"), ("清明节", "04-04", "04-06"),
         ("劳动节", "05-01", "05-05"), ("端午节", "06-19", "06-21"), ("中秋节", "09-25", "09-27"),
         ("国庆节", "10-01", "10-07")),
        ("01-04", "02-14", "02-28", "05-09", "09-20", "10-10"),
    ),
    2027: (
        (("元旦", "01-01", "01-03"), ("春节", "02-05", "02-13"), ("清明节", "04-03", "04-05"),
         ("劳动节", "05-01", "05-05"), ("端午节", "06-09", "06-09"), ("中秋节", "09-15", "09-15"),
         ("国庆节", "10-01", "10-07")),
        ("01-31", "02-14", "05-08", "09-26", "10-09"),
    ),
}
HOURS = "10:00-12:00,13:30-19:30"
EARLY_DAYS = 3


def _days(notices):
    """逐日保留国家安排、春节提前休假标志和最终生效时段，提前休假优先于补班。"""
    for year, (holidays, makeups) in notices.items():
        spring = next(start for name, start, end in holidays if name == "春节")
        first = date.fromisoformat(f"{year}-{spring}")
        day = date(year, 1, 1)
        while day.year == year:
            key = day.isoformat()[5:]
            normal = "工作日" if day.weekday() < 5 else "周末"
            national = next((name for name, start, end in holidays if start <= key <= end),
                            "调休上班" if key in makeups else normal)
            early = 0 < (first - day).days <= EARLY_DAYS
            works = national in ("工作日", "调休上班") and not early
            yield day.isoformat(), national, int(early), HOURS if works else ""
            day += timedelta(days=1)


def available_years(db):
    """健康检查、设置页和自动更新统一按全年记录判断，缺日的年份暂停使用。"""
    rows = db.execute("SELECT CAST(substr(day,1,4) AS INTEGER),count(*) FROM work_calendar GROUP BY 1 ORDER BY 1")
    return [year for year, count in rows if count == 365 + isleap(year)]


class WorkCalendar:
    """启动时一次性读取日历，累计工作秒数供项目巡检和版本明细共用。"""

    @classmethod
    def install(cls, db, notices=NOTICES):
        """在调用者事务内补齐内置年份或已核验的新年度。相同日期和规则不重写。"""
        db.execute("""CREATE TABLE IF NOT EXISTS work_calendar(
                   day TEXT PRIMARY KEY, national TEXT NOT NULL, spring_early INTEGER NOT NULL,
                   hours TEXT NOT NULL)""")
        db.executemany("""INSERT INTO work_calendar(day,national,spring_early,hours) VALUES(?,?,?,?)
                       ON CONFLICT(day) DO UPDATE SET national=excluded.national,
                           spring_early=excluded.spring_early,hours=excluded.hours
                       WHERE (national,spring_early,hours) != (excluded.national,excluded.spring_early,excluded.hours)""",
                       _days(notices))
        years = set(available_years(db))
        rows = db.execute("SELECT day,hours FROM work_calendar ORDER BY day")
        return cls((day, hours) for day, hours in rows if int(day[:4]) in years)

    def __init__(self, rows):
        """按日期建立工作段前缀和，跨周末、节假日或跨年时也只查两次边界。"""
        self.years = set()
        self._starts, self._ends, self._before = [], [], []
        total = 0
        for day, hours in rows:
            self.years.add(int(day[:4]))
            if not hours:
                continue
            for period in hours.split(","):
                start, end = (int(datetime.fromisoformat(f"{day}T{value}").replace(tzinfo=BEIJING).timestamp())
                              for value in period.split("-"))
                if end <= start or (self._ends and self._ends[-1] > start):
                    raise ValueError(f"工作时段无效或重叠：{day} {period}")
                self._starts.append(start)
                self._ends.append(end)
                self._before.append(total)
                total += end - start

    def active(self, stamp):
        """上班时刻计入，午休和下班时刻起排除。未录入年份不猜测调休。"""
        i = bisect_right(self._starts, stamp) - 1
        return i >= 0 and stamp < self._ends[i]

    def _elapsed(self, stamp):
        """返回日历起点到指定时间之前累计的工作秒数。"""
        i = bisect_right(self._starts, stamp) - 1
        if i < 0:
            return 0
        return self._before[i] + min(stamp, self._ends[i]) - self._starts[i]

    def seconds(self, start, end):
        """仅累计 [start, end) 内的工作时间。未来时间戳不产生负值。"""
        return max(0, self._elapsed(end) - self._elapsed(start))

    def status(self, stamp):
        """供健康检查识别跨年缺表，不对外返回内部排班明细。"""
        return {"years": sorted(self.years), "current": beijing_day(stamp).year in self.years}
