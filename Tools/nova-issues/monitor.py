"""nova-issues 采集监控层。

提供协议 v2 心跳接入、断流检测、版本滞后诊断、跨组访问识别、告警汇总，
以及供 AI 同事和自动化工具使用的 API 凭据管理。
"""

from contextlib import closing
import hashlib
import hmac
import json
import logging
import secrets
import sqlite3
import threading
import time
from pathlib import Path

import calendar_update
import heartbeat_store
import identity
import patrol_rules
import patrol_report
import patrol_versions
from report_time import OFFSET, beijing_day
from registries import package_version
from work_calendar import WorkCalendar

HEARTBEAT_STALE_SECONDS = 8 * 3600
LATEST_FRAMEWORK_PACKAGE = "com.solotopia.nova.framework"

DEFAULT_SETTINGS = {
    "heartbeat_interval_seconds": 180,
    "heartbeat_check_seconds": 60,
    "heartbeat_window_seconds": 86400,
    "heartbeat_stale_seconds": HEARTBEAT_STALE_SECONDS,
    "heartbeat_warning_seconds": 4 * 3600,
    "patrol_interval_seconds": 300,
    "cold_module_days": 30,
    "cross_group_percent": 20,
    "version_lag_releases": 3,
    "major_fix_versions": [],
}

# 只匹配已核对的发行包。开发包可能同号，收到心跳时不能单凭版本认定发生过 401。
REPORTING_DEFECTS = {
    LATEST_FRAMEWORK_PACKAGE: {
        "0.7.27": {"reason": "发行包未包含 v2 心跳。若使用回移的心跳代码，请检查凭据引号导致的 HTTP 401。",
                   "fixedIn": "待发布（0.7.29 后续版本）"},
        "0.7.28": {"reason": "发行包未包含 v2 心跳。", "fixedIn": "待发布（0.7.29 后续版本）"},
        "0.7.29": {"reason": "发行包心跳凭据携带引号会触发 HTTP 401，需核对实际加载的包。",
                   "fixedIn": "待发布（0.7.29 后续版本）"},
    }
}


def _known_defect(framework):
    defect = REPORTING_DEFECTS[LATEST_FRAMEWORK_PACKAGE].get(framework)
    if defect:
        return {"label": "疑似已知缺陷版本", "package": LATEST_FRAMEWORK_PACKAGE,
                "version": framework, **defect}
    return None


def _display_framework(records, now):
    """从覆盖率统计的同一批工作区中，选出仍在使用的最高版本及其采集依据。"""
    workspaces = patrol_versions.current_workspaces(records, now)
    # 工作区已按采集时间倒序排列。同一版本取最近依据，等优先级的构建标签按名称稳定选择。
    selected = max(workspaces, default={}, key=lambda w: (package_version(w["framework"]) or (), w["framework"]))
    return dict(framework=selected.get("framework"), source=selected.get("source"),
                observed_at=selected.get("observed_at"), workspaces=workspaces,
                coverage=patrol_versions.device_coverage(workspaces, selected.get("framework")))


def monitor_settings(path):
    """只在启动时读取巡检配置，缺省沿用旧值，拒绝无效配置以免静默改变告警。"""
    settings = DEFAULT_SETTINGS.copy()
    if path.exists():
        overrides = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(overrides, dict) and "major_fix_versions" in overrides:
            fixes = overrides.pop("major_fix_versions")
            if not isinstance(fixes, list) or any(
                    not (order := package_version(v)) or not order[3] or "+" in v for v in fixes):
                raise ValueError("major_fix_versions 只接受正式版号列表。")
            settings["major_fix_versions"] = list(dict.fromkeys(fixes))
        limits = {"heartbeat_window_seconds": 86400, "cold_module_days": 3650,
                  "cross_group_percent": 100, "version_lag_releases": 10000}
        if not isinstance(overrides, dict) or any(
                key not in settings or type(value) is not int or not 1 <= value <= limits.get(key, 31536000)
                for key, value in overrides.items()):
            raise ValueError("monitor.json 仅接受已知配置项，请检查整数范围和单位。")
        settings.update(overrides)
        if settings["heartbeat_warning_seconds"] >= settings["heartbeat_stale_seconds"]:
            raise ValueError("心跳预警阈值必须小于断流阈值。")
    return settings


# 关键修复里程碑：版本 → 修复内容。维护者可按发版节奏在此追加，后续可迁移到后台配置。
CRITICAL_FIXES = (
    ("0.7.23", ("AppsFlyer 归因修复：数数访客 ID 作 Customer User ID",)),
    ("0.7.24", ("Windows 钩子黑窗修复：无窗口静默运行",)),
    ("0.7.25", ("钩子回执中文乱码修复", "Game Studios 玩法制作能力体系")),
    ("0.7.27", ("Reloading Domain 卡死修复（AgentSkills 检查线程退出）",)),
)

HEARTBEAT_RULES = ("no-heartbeat", "stream-broken", "send-failures")
ALERT_RULES = ("stream-broken", "no-heartbeat", "version-lag", "send-failures", "cross-group",
               "hook-trust", "cold-modules", "major-fix")
ALERT_SEVERITIES = {"high", "medium", "low", "info"}


class Monitor:
    """心跳与告警数据独立存储，不侵入主库结构。"""

    def __init__(self, database, path, latest_framework=None, stale_seconds=None, *, framework_releases=None):
        self.database = database
        self.path = Path(path)
        self.latest_framework = latest_framework
        self.framework_releases = framework_releases
        self.settings = monitor_settings(self.path.with_name("monitor.json"))
        if stale_seconds is not None:
            self.settings["heartbeat_stale_seconds"] = stale_seconds
        self.stale_seconds = self.settings["heartbeat_stale_seconds"]
        self.stop = threading.Event()
        self._patrol_requested = threading.Event()
        self.thread = None
        self.last_error = None
        self.last_patrol = None
        self.lock = threading.Lock()
        self._round_lock = threading.Lock()
        self._pending_calendar = None
        self.metrics = {"interval_seconds": self.settings["patrol_interval_seconds"],
                        "heartbeat_check_seconds": self.settings["heartbeat_check_seconds"],
                        "warning_seconds": self.settings["heartbeat_warning_seconds"],
                        "stale_seconds": self.stale_seconds,
                        "full_at": None, "heartbeat_at": None, "full_ms": None, "heartbeat_ms": None}
        self._init()
        self.calendar_updater = calendar_update.Updater(self.connect, self._on_calendar_update)
        self.sync_identity()

    def sync_identity(self):
        """监控库独立提交后只读提取身份，主库暂不可写时由巡检从已提交游标重试。"""
        if self.database is None:
            return
        try:
            with closing(self.connect()) as db:
                identity.sync_heartbeats(self.database, db)
        except sqlite3.Error:
            logging.exception("心跳身份同步失败，保留原始心跳等待下轮巡检")

    # ---- 存储 ----

    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cursor = 0
        if self.database is not None:
            with self.database.connect() as main:
                cursor = main.execute("SELECT heartbeat_id FROM identity_sync WHERE id=1").fetchone()[0]
        with self.lock, closing(self.connect()) as db, db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS heartbeats(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT NOT NULL,
                    workspace TEXT NOT NULL,
                    framework TEXT NOT NULL,
                    unity TEXT NOT NULL,
                    reporter TEXT NOT NULL,
                    os TEXT NOT NULL,
                    session TEXT NOT NULL DEFAULT 'editor',
                    package_name TEXT,
                    failure_reasons TEXT,
                    observed_at INTEGER NOT NULL,
                    received_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_heartbeats_project
                    ON heartbeats(project, observed_at);
                CREATE INDEX IF NOT EXISTS idx_heartbeats_reporter
                    ON heartbeats(reporter, observed_at);
                CREATE TABLE IF NOT EXISTS patrol_snapshot(
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    generated_at INTEGER NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS patrol_versions(
                    project TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS api_tokens(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    token_hash TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    last_used_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS alert_states(
                    alert_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'open',
                    assignee TEXT,
                    note TEXT,
                    until INTEGER,
                    updated_by TEXT,
                    updated_at INTEGER NOT NULL,
                    title TEXT,
                    project_name TEXT
                );
                CREATE TABLE IF NOT EXISTS alert_events(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    detail TEXT,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_alert_events_alert ON alert_events(alert_id, id);
                """
            )

            if "project_id" not in {r[1] for r in db.execute("PRAGMA table_info(api_tokens)")}:
                db.execute("ALTER TABLE api_tokens ADD COLUMN project_id TEXT")
            if "pending_hooks" not in {r[1] for r in db.execute("PRAGMA table_info(alert_states)")}:
                db.execute("ALTER TABLE alert_states ADD COLUMN pending_hooks TEXT")
            if "context" not in {r[1] for r in db.execute("PRAGMA table_info(alert_events)")}:
                db.execute("ALTER TABLE alert_events ADD COLUMN context TEXT")
            self.calendar = WorkCalendar.install(db)
            calendar_update.install(db)
            heartbeat_store.install(db, self.calendar, identity_cursor=cursor)
            self.calendar_warning = calendar_update.warning(db, int(time.time()))
            row = db.execute("SELECT generated_at,payload FROM patrol_snapshot WHERE id=1").fetchone()
            if row:
                self.last_patrol = row[0]
                previous = json.loads(row[1])
                self.metrics.update(full_at=previous.get("full_generated_at", row[0]), heartbeat_at=row[0])

    def _on_calendar_update(self, calendar):
        # 只在轮次之间替换日历，同一轮内项目、版本和覆盖率共用相同工作时段。
        with self.lock:
            self._pending_calendar = calendar
        self.request_patrol()

    def calendar_report(self, year):
        with closing(self.connect()) as db:
            data = calendar_update.report(db, year, int(time.time()))
        return dict(data, patrol=self.metrics)

    def start(self):
        """启动时立即巡检，失败保留上次完整结果，下一周期自动重试。"""
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, name="nova-issues-patrol", daemon=True)
            self.thread.start()

    def request_patrol(self):
        """快照提交后唤醒唯一的巡检线程，上报请求不等待巡检。"""
        self._patrol_requested.set()

    def _run(self):
        """唯一调度线程。定时心跳复查不推迟全量巡检，也不重复核销无关规则。"""
        full_due = heartbeat_due = 0
        while not self.stop.is_set():
            delay = min(full_due, heartbeat_due) - time.monotonic()
            if delay > 0 and self._patrol_requested.wait(delay):
                # 从首次唤醒起合并一秒内的连续上报，持续写入也不会推迟巡检。
                self.stop.wait(min(1, max(0, full_due - time.monotonic())))
            full = time.monotonic() >= full_due or self._patrol_requested.is_set()
            if full:
                self._patrol_requested.clear()
            if self.stop.is_set():
                return
            try:
                if full:
                    self.patrol()
                else:
                    self.check_heartbeats()
            except Exception as exc:
                self.last_error = type(exc).__name__
                logging.exception("采集巡检失败，将在下一周期重试")
            now = time.monotonic()
            if full:
                full_due = now + self.settings["patrol_interval_seconds"]
            heartbeat_due = now + self.settings["heartbeat_check_seconds"]
            try:
                self.calendar_updater.check(int(time.time()))
            except Exception:
                logging.exception("工作日历更新检查失败")

    def close(self):
        self.stop.set()
        self._patrol_requested.set()
        if self.thread is not None:
            self.thread.join()
        self.calendar_updater.close()

    def record_heartbeat(self, project, event):
        with self.lock, closing(self.connect()) as db, db:
            now = int(time.time())
            previous = db.execute("SELECT framework,observed_at FROM heartbeats WHERE project=? AND workspace=?",
                                  (project, event["workspace"])).fetchone()
            added = heartbeat_store.record(db, project, event, now)
        self.sync_identity()
        # 工作区首次出现或换版时重建分组。日常同版心跳走轻量复查，迟到的心跳不能切回旧版。
        if (added and event["observed_at"] <= now and
                (not previous or (previous["framework"] != event["data"]["framework"] and
                                  previous["observed_at"] <= event["observed_at"]))):
            self.request_patrol()
        return added

    @staticmethod
    def _reports(main):
        """兼容普通上报入口。先持久化聚合及待确认项，再用回执替换主库中的原始心跳。"""
        return main.execute("""
            SELECT rowid,project_id,workspace,observed_at,received_at,json_extract(payload,'$.framework'),
                   json_extract(payload,'$.unity'),json_extract(payload,'$.reporter'),
                   json_extract(payload,'$.os'),COALESCE(json_extract(payload,'$.session'),'editor'),
                   json_extract(payload,'$.failure_reasons'),json_extract(payload,'$.environment_snapshot_id'),
                   json_extract(payload,'$.environment_checked_at'),id,digest,json_extract(payload,'$.package_name'),
                   COALESCE(json_extract(payload,'$.__identity_deferred'),0),
                   CASE WHEN json_extract(payload,'$.__identity_deferred') THEN
                       json_object('device_id',json_extract(payload,'$.device_id'),
                                   'project_name',json_extract(payload,'$.project_name'),
                                   'application_identifiers',json_extract(payload,'$.application_identifiers')) END
            FROM reports WHERE kind='heartbeat' ORDER BY rowid""").fetchall()

    def _prepare(self, db, now):
        with self.database.connect() as main:
            reports = self._reports(main)
        with self.lock, db:
            pending = heartbeat_store.pending_receipts(db)
            receipts = list(dict.fromkeys([*pending, *heartbeat_store.prepare(db, reports, now)]))
            self.calendar_warning = calendar_update.warning(db, now)
        if receipts:
            self.database.acknowledge_heartbeats(receipts)
            with self.lock, db:
                heartbeat_store.acknowledge(db, receipts)
        self.sync_identity()
        db.execute("BEGIN")

    @staticmethod
    def _activity(main, now):
        # 每个来源各取一条。心跳和 MCP 保活不能证明有人在操作，压缩过的调用仍要算。
        return dict(main.execute("""
            SELECT p.id, NULLIF(MAX(
                COALESCE((SELECT r.observed_at FROM reports r
                    WHERE r.project_id=p.id AND r.observed_at<=:now
                      AND r.kind IN ('snapshot','usage','implementation','workflow','issue','task')
                      AND (r.kind!='implementation' OR COALESCE(json_extract(r.payload,'$.stage'),'')!='unity-mcp-connection')
                    ORDER BY r.observed_at DESC LIMIT 1),0),
                COALESCE((SELECT MAX(last_used) FROM usage_rollups WHERE project_id=p.id AND last_used<=:now),0),
                COALESCE((SELECT MAX(observed_at) FROM studio_events WHERE project_id=p.id AND observed_at<=:now),0)
            ),0) FROM projects p WHERE p.screened=0""", {"now": now}))

    @staticmethod
    def _projects(db, now):
        """按快照列表的顺序取最近有效版本，缺少快照时才用实施或问题记录。"""
        # 两次按时间倒查，找到有效快照就不再查后备记录，避免把所有历史上报按类型重排。
        latest = """SELECT s.rowid FROM reports s WHERE s.project_id=p.id AND s.kind IN ({kinds}) AND s.observed_at<=:now
                    AND (json_extract(s.payload,'$.editor_framework') NOT IN ('','unknown')
                         OR json_extract(s.payload,'$.framework') NOT IN ('','unknown'))
                    ORDER BY s.observed_at DESC,s.received_at DESC,s.rowid DESC LIMIT 1"""
        return db.execute(f"""
                SELECT p.id,p.name,p.team,r.observed_at,r.received_at,r.kind,
                       json_extract(r.payload,'$.unity') AS unity,
                       COALESCE(NULLIF(NULLIF(json_extract(r.payload,'$.editor_framework'),''),'unknown'),
                                json_extract(r.payload,'$.framework')) AS framework
                FROM projects p LEFT JOIN reports r ON r.rowid=COALESCE(
                    ({latest.format(kinds=":snapshot")}), ({latest.format(kinds=":implementation,:issue")}))
                WHERE p.screened=0 ORDER BY p.name,p.id""",
                {"now": now, "snapshot": "snapshot", "implementation": "implementation", "issue": "issue"}).fetchall()

    def workspace_frameworks(self, scopes, through):
        """问题详情只取报错工作区最近一次真实心跳的 Framework 版本。"""
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT h.project,h.workspace,h.observed_at,h.received_at,h.framework
                FROM json_each(?) s JOIN heartbeats h
                  ON h.project=json_extract(s.value,'$[0]') AND h.workspace=json_extract(s.value,'$[1]')
                WHERE h.observed_at<=?""", (json.dumps(list(scopes)), through))
            return {(r[0], r[1]): (r[2], r[3], r[4]) for r in rows}

    def _latest_heartbeat(self, db, project, now):
        """与分版本巡检使用相同观察截止时间，未来心跳不能提前解除断流。"""
        return db.execute(
            """SELECT * FROM heartbeats WHERE project=? AND observed_at<=?
               ORDER BY observed_at DESC, received_at DESC, id DESC LIMIT 1""",
            (project, now),
        ).fetchone()

    def _heartbeat_health(self, db, project_id, now, activity):
        heartbeat = self._latest_heartbeat(db, project_id, now)
        at = heartbeat["observed_at"] if heartbeat else None
        work_age = self.calendar.seconds(at, now) if heartbeat else None
        stale = work_age is None or work_age >= self.stale_seconds
        warning = work_age is not None and work_age >= self.settings["heartbeat_warning_seconds"]
        active = activity is not None and (at is None or activity > at) and (
            self.calendar.seconds(activity, now) < self.stale_seconds)
        status = ("missing" if at is None else "channel-failure" if stale and active else
                  "inactive" if stale else "warning" if warning else "normal")
        failures = json.loads(heartbeat["failure_reasons"] or "[]") if heartbeat else []
        return heartbeat, dict(
            heartbeat_at=at, heartbeat_age=now - at if at is not None else None,
            heartbeat_work_age=work_age, heartbeat_warning=warning, heartbeat_stale=stale,
            heartbeat_status=status, last_activity_at=activity,
            quality=heartbeat_store.quality(db, project_id, now, self.settings, self.calendar),
            reporter=heartbeat["reporter"] if heartbeat else None, os=heartbeat["os"] if heartbeat else None,
            session=heartbeat["session"] if heartbeat else None,
            failure_codes=sorted({item["code"] for item in failures}))

    def _project_health(self, db, project, now, latest, versions, activity):
        """以同一巡检时刻计算心跳年龄、失败分布及版本证据。"""
        project_id = project["id"]
        heartbeat, health = self._heartbeat_health(db, project_id, now, activity)
        stale = health["heartbeat_stale"]
        # 版本看采样时间，心跳覆盖和断流只看真实心跳。补发旧快照不能回退版本。
        version, source = heartbeat, "heartbeat" if heartbeat else None
        if project["framework"]:
            newer = not heartbeat or (project["observed_at"], project["received_at"]) > (
                heartbeat["observed_at"], heartbeat["received_at"])
            if not heartbeat or heartbeat["framework"] == "unknown" or (newer and (project["kind"] == "snapshot" or stale)):
                version, source = project, project["kind"]
        framework = version["framework"] if version else None
        health.update({
            "id": project_id, "name": project["name"], "team": project["team"],
            "framework_source": source,
            "framework_observed_at": version["observed_at"] if version else None,
            "known_defect": _known_defect(framework),
            "framework": framework, "unity": version["unity"] if version else None, "cross_group": False,
            "version_lag": patrol_rules.version_gap(framework, latest, versions, CRITICAL_FIXES,
                                                    self.settings["version_lag_releases"]),
        })
        return health

    def _heartbeat_alerts(self, health, alerts, checked):
        pid, name, team = health["id"], health["name"], health["team"]
        at = health["heartbeat_at"]
        checked.add(f"no-heartbeat:{pid}")
        if at is not None:
            checked.update((f"stream-broken:{pid}", f"send-failures:{pid}"))
        if health["heartbeat_stale"]:
            rule = "no-heartbeat" if at is None else "stream-broken"
            severity = "low" if at is None else "high"
            if at is None:
                title, detail = "尚无心跳数据", "项目已登记但从未收到协议 v2 心跳上报。"
            else:
                detail = f"最近一次心跳后已累计 {health['heartbeat_work_age'] // 60} 分钟工作时间。"
                if health["heartbeat_status"] == "channel-failure":
                    title = "心跳链路异常"
                    detail += "仍有其他操作或快照上报，请优先检查心跳发送和鉴权。"
                else:
                    title = "疑似上报断流"
                    detail += "近期也未观察到其他活动，请先确认项目是否仍在使用。"
            evidence = {"last_heartbeat_at": at, "framework": health["framework"],
                        "framework_source": health["framework_source"], "unity": health["unity"],
                        "last_activity_at": health["last_activity_at"], "status": health["heartbeat_status"]}
            defect = health["known_defect"]
            if defect:
                title = defect["label"]
                detail += (f" Framework {health['framework']}：{defect['reason']}"
                           f"修复版本：{defect['fixedIn']}。不能据此判定项目离线。")
                evidence["known_defect"] = defect
            alerts.append(self._alert(rule, severity, pid, name, team, title, detail, evidence))
        if health["failure_codes"]:
            codes = "、".join(health["failure_codes"][:6])
            alerts.append(self._alert("send-failures", "medium", pid, name, team, "本地上报失败",
                                      f"最近心跳携带失败原因：{codes}。", {"codes": health["failure_codes"]}))

    def check_heartbeats(self):
        """轻量复查沿用上轮非心跳结果，不访问包仓库、历史快照或模块排行。"""
        with self._round_lock:
            started = time.monotonic()
            now = int(time.time())
            with closing(self.connect()) as db:
                self._prepare(db, now)
                with self.database.connect() as main:
                    activities = self._activity(main, now)
                    devices = patrol_versions.device_groups(main)
                prior = db.execute("SELECT payload FROM patrol_snapshot WHERE id=1").fetchone()
                if not prior:
                    return
                snapshot = json.loads(prior[0])
                rows = [p for p in snapshot["projects"] if p["id"] in activities]
                alerts = [a for a in snapshot["alerts"] if a["project"] in activities
                          and a["rule"] not in HEARTBEAT_RULES]
                checked = set()
                for row in rows:
                    pid = row["id"]
                    latest, heartbeat = self._heartbeat_health(db, pid, now, activities[pid])
                    row.update(heartbeat)
                    if latest and latest["observed_at"] > (row.get("framework_observed_at") or 0):
                        if latest["framework"] == row.get("framework"):
                            row.update(framework_source="heartbeat", framework_observed_at=latest["observed_at"],
                                       unity=latest["unity"])
                        elif latest["framework"] != "unknown":
                            # 普通上报入口及延后生效的心跳也可能首次带来新版本。
                            self.request_patrol()
                    self._heartbeat_alerts(row, alerts, checked)
                version_rows = list(patrol_versions.refresh_heartbeats(db, now, self.calendar, devices))
            self._save(alerts, rows, checked, now, version_rows, started,
                       full_at=snapshot.get("full_generated_at", snapshot["generated_at"]))

    def patrol(self):
        """完整巡检也包含本轮心跳判断。"""
        with self._round_lock:
            with self.lock:
                if self._pending_calendar is not None:
                    self.calendar, self._pending_calendar = self._pending_calendar, None
            self._full_patrol(time.monotonic())

    def _full_patrol(self, started):
        latest = self.latest_framework() if self.latest_framework else None
        versions = self.framework_releases() if latest and self.framework_releases else None
        now = int(time.time())
        alerts, rows, checked = [], [], set()
        with closing(self.connect()) as db:
            self._prepare(db, now)
            with self.database.connect() as main:
                main.execute("BEGIN")
                projects = self._projects(main, now)
                hooks = patrol_rules.hook_status(main, now)
                ratios = patrol_rules.access_ratios(main, now, self.settings["cross_group_percent"])
                cold = patrol_rules.cold_modules(main, now, self.settings["cold_module_days"])
                captured = patrol_versions.capture(main, now, self.settings)
                activities = self._activity(main, now)
            version_rows = list(patrol_versions.freeze(db, captured, now, latest, versions, CRITICAL_FIXES,
                                                       self.settings, self.calendar))
            for project in projects:
                project_id, name, team = project["id"], project["name"], project["team"]
                health = self._project_health(db, project, now, latest, versions, activities[project_id])
                health.update(hook_trust=hooks[project_id], cross_group_ratio=ratios.get(project_id),
                              cold_modules=cold.get(project_id))

                def alert(rule, severity, title, detail, evidence):
                    alerts.append(self._alert(rule, severity, project_id, name, team, title, detail, evidence))

                def check(rule):
                    checked.add(f"{rule}:{project_id}")

                rows.append(health)
                self._heartbeat_alerts(health, alerts, checked)
                lag = health["version_lag"]
                matched = bool(latest and versions and latest in versions and health["framework"] == latest
                               and package_version(latest) and package_version(latest)[3])
                health["release_count"] = lag["release_count"] if lag else 0 if matched else None
                if health["release_count"] is not None:
                    check("version-lag")
                    check("major-fix")
                major = [v for v in (lag and lag["versions"] or []) if v in self.settings["major_fix_versions"]]
                if major:
                    alert("major-fix", "high", "重大缺陷修复未送达",
                          f"当前 {lag['installed']}，尚未升级至含重大修复的正式版 {'、'.join(major)}。",
                          {"installed": lag["installed"], "major_fix_versions": major})
                if lag and lag["exceeded"]:
                    detail = f"当前 {lag['installed']}，落后 {lag['release_count']} 个正式版，最新 {latest}。"
                    if lag["missed_fixes"]:
                        detail += " 错过：" + "；".join(lag["missed_fixes"][:4])
                    alert("version-lag", "medium", "框架版本滞后", detail, lag)
                trust = health["hook_trust"]
                if trust["comparable"]:
                    check("hook-trust")
                if trust["gaps"]:
                    pending = sum(len(item["unapproved"]) for item in trust["gaps"])
                    alert("hook-trust", "medium", "钩子未完全生效",
                          f"{len(trust['gaps'])} 个工作区共 {pending} 项已安装钩子待授权。", trust)
                if project_id in cold:
                    check("cold-modules")
                if cold.get(project_id):
                    modules = "、".join(m["name"] for m in cold[project_id])
                    alert("cold-modules", "low", "冷门模块",
                          f"连续 {self.settings['cold_module_days']} 天无调用：{modules}。",
                          {"modules": cold[project_id], "window_days": self.settings["cold_module_days"]})
                ratio = ratios.get(project_id)
                if ratio and team and (ratio["external"] + ratio["unclaimed"]) * 100 <= (
                        ratio["active"] * ratio["threshold_percent"]):
                    check("cross-group")
                health["cross_group"] = bool(ratio and ratio["external"])
                if ratio and ratio["exceeded"]:
                    alert("cross-group", "low", "跨组工作区占比偏高",
                          f"近 {ratio['window_days']} 天 {ratio['external']}/{ratio['active']} 个活跃工作区跨组"
                          f"（{ratio['ratio']:.1%}），超过 {ratio['threshold_percent']}%。", ratio)
        self._save(alerts, rows, checked, now, version_rows, started)

    def _save(self, alerts, rows, checked, now, version_rows, started, *, full_at=None):
        full = full_at is None
        alerts.sort(key=lambda a: ({"high": 0, "medium": 1, "low": 2, "info": 3}[a["severity"]], a["observed_at"]))
        snapshot = {"alerts": alerts, "projects": rows, "generated_at": now, "settings": self.settings,
                    "full_generated_at": now if full else full_at}
        with self.lock, closing(self.connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO patrol_snapshot(id,generated_at,payload) VALUES(1,?,?)",
                       (now, json.dumps(snapshot, ensure_ascii=False)))
            if full:
                db.execute("DELETE FROM patrol_versions")
            db.executemany("INSERT OR REPLACE INTO patrol_versions(project,payload) VALUES(?,?)", version_rows)
            reviewed = alerts if full else [a for a in alerts if a["rule"] in HEARTBEAT_RULES]
            self._auto_resolve(db, reviewed, now, checked, rows)
        elapsed_ms = round((time.monotonic() - started) * 1000, 1)
        self.last_patrol = now
        if full:
            self.metrics = dict(self.metrics, full_at=now, heartbeat_at=now, full_ms=elapsed_ms)
            self.last_error = None
        else:
            self.metrics = dict(self.metrics, heartbeat_at=now, heartbeat_ms=elapsed_ms)

    def snapshot(self, *, board=False, center=False, report_project=None, include_versions=False):
        """只读上次成功巡检。即时应用项目现名和可见性，并合并最新人工处置状态。"""
        list_versions = board and include_versions and not report_project
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT payload FROM patrol_snapshot WHERE id=1").fetchone()
            versions = db.execute("SELECT payload FROM patrol_versions WHERE project=?", (report_project,)).fetchone() \
                if include_versions and report_project else None
            # 与项目主版本共用读事务，避免巡检刚好更新时混合两轮数据。
            groups = dict(db.execute("SELECT project,payload FROM patrol_versions")) if list_versions else {}
            # 单项目诊断只取巡检证据，不读取任何处置人和备注。
            states = {} if report_project else {
                item["alert_id"]: dict(item) for item in db.execute("SELECT * FROM alert_states")}
            if center:
                for r in db.execute("""SELECT s.alert_id,json_extract(e.context,'$.severity') FROM alert_states s
                    LEFT JOIN alert_events e ON e.id=(SELECT id FROM alert_events WHERE alert_id=s.alert_id
                        AND action='discovered' ORDER BY id DESC LIMIT 1)"""):
                    states[r[0]]["severity"] = r[1]
        if not row and not board:
            raise sqlite3.OperationalError("首次采集巡检尚未完成")
        result = json.loads(row[0]) if row else {"generated_at": None, "alerts": [], "projects": []}
        with self.database.connect() as db:
            sql = "SELECT id,name,team FROM projects WHERE screened=0"
            if report_project:
                sql += " AND id=?"
            registry = db.execute(sql + " ORDER BY name,id", (report_project,) if report_project else ()).fetchall()
        visible = {r["id"]: r["name"] for r in registry}
        if board:
            # 项目可能刚改组或尚未巡检，卡片归属以当前登记为准。
            result["registry"] = list(map(dict, registry))
        if versions and report_project in visible:
            result["version_records"] = json.loads(versions[0])
        result["projects"] = [item for item in result["projects"] if item["id"] in visible]
        for item in result["projects"]:
            item["name"] = visible[item["id"]]
        if list_versions:
            # 仅更新维护台读取的副本，告警、核销和总诊断仍使用原巡检记录。
            result["project_frameworks"] = {}
            for item in result["projects"]:
                records = json.loads(groups.get(item["id"], "{}"))
                info = _display_framework(records, result["generated_at"])
                result["project_frameworks"][item["id"]] = info
                version = info["framework"]
                group = records.get(version, {})
                item.update(framework=version, framework_source=info["source"],
                            framework_observed_at=info["observed_at"], known_defect=_known_defect(version),
                            version_lag=group.get("gap"), release_count=group.get("count"))
        alerts = [item for item in result["alerts"] if item["project"] in visible]
        summary = dict.fromkeys(("high", "medium", "low", "info"), 0)
        for item in alerts:
            item["project_name"] = visible[item["project"]]
            summary[item["severity"]] += 1
            state = states.get(item["id"])
            item["state"] = state["status"] if state else "open"
            item["assignee"] = state["assignee"] if state else None
            item["until"] = state["until"] if state else None
            item["note"] = state["note"] if state else None
        if center:
            found = {a["id"] for a in alerts}
            for item in alerts:
                item["current"] = True
                item["updated_at"] = states.get(item["id"], {}).get("updated_at", item["observed_at"])
            for aid, state in states.items():
                rule, _, pid = aid.partition(":")
                if pid not in visible or aid in found:
                    continue
                # 未进入本轮快照的已核销项和证据不足项也可复查，旧库缺级别时显示提示。
                alerts.append({"id": aid, "project": pid, "project_name": visible[pid], "rule": rule,
                               "severity": state.get("severity") or "info", "title": state["title"] or rule,
                               "state": state["status"], "assignee": state["assignee"], "note": state["note"],
                               "until": state["until"], "current": False, "observed_at": state["updated_at"],
                               "updated_at": state["updated_at"],
                               "detail": "已核销" if state["status"] == "resolved" else "待取得新的复验证据"})
        result.update(alerts=alerts, summary=summary)
        return result

    def alert_center(self, project=None):
        """每个项目和规则只保留当前状态，历史轮次在原时间线查看。"""
        result = self.snapshot(board=True, center=True)
        rows = [a for a in result["alerts"] if project is None or a["project"] == project]
        for item in rows:
            item.pop("evidence", None)
            item["group"] = {"assigned": "processing", "notified": "processing",
                             "resolved": "closed", "ignored": "ignored"}.get(item["state"], "pending")
        rows.sort(key=lambda a: (a["group"] == "closed", -a["updated_at"], a["id"]))
        return {"alerts": rows, "generated_at": result["generated_at"]}

    def alerts(self):
        """只读取最近一次巡检告警。"""
        result = self.snapshot()
        del result["projects"]
        return result

    # ---- 告警处置闭环 ----

    ALERT_ACTIONS = {"assign": "assigned", "notify": "notified", "ignore": "ignored",
                     "resolve": "resolved", "reopen": "open", "note": None}

    @staticmethod
    def _event(db, alert_id, action, actor, detail, now, context=None):
        db.execute("""INSERT INTO alert_events(alert_id,action,actor,detail,created_at,context)
                      VALUES(?,?,?,?,?,?)""", (alert_id, action, actor, detail, now,
                                              json.dumps(context, ensure_ascii=False) if context else None))

    def _auto_resolve(self, db, alerts, now, checked, projects):
        """与快照一起提交状态变化。没有可比证据的巡检不代表复验通过。"""
        current = {a["id"]: a for a in alerts}
        verified = {p["id"]: set(p["hook_trust"]["verified"]) for p in projects}
        states = {r["alert_id"]: r for r in db.execute("""
            SELECT s.*,e.action AS last_action FROM alert_states s LEFT JOIN alert_events e ON e.id=(
                SELECT id FROM alert_events WHERE alert_id=s.alert_id AND action!='note' ORDER BY id DESC LIMIT 1)""")}
        for alert_id, alert in current.items():
            state = states.get(alert_id)
            last = state["last_action"] if state else None
            if not state or last in ("resolved", "verified"):
                db.execute("""INSERT OR REPLACE INTO alert_states
                    (alert_id,status,updated_by,updated_at,title,project_name) VALUES(?,'open','system',?,?,?)""",
                           (alert_id, now, alert["title"], alert["project_name"]))
                self._event(db, alert_id, "discovered", "system", alert["detail"], now,
                            {"severity": alert["severity"], "evidence": alert["evidence"]})
            elif state["status"] == "ignored" and (state["until"] or 0) <= now:
                db.execute("""UPDATE alert_states SET status='open',until=NULL,updated_by='system',updated_at=?
                              WHERE alert_id=?""", (now, alert_id))
                self._event(db, alert_id, "reopen", "system", "忽略到期，恢复待办", now)
            elif last in ("assign", "notify", "resolve", "reopen"):
                self._event(db, alert_id, "rechecked", "system", "复验时仍满足告警条件", now)
            if alert["rule"] == "hook-trust":
                # 多工作区先后异常时，每一个都需要后续可信样本，不能由其他工作区代替复验。
                previous = set(json.loads(state["pending_hooks"] or "[]")) if state else set()
                gaps = {f"{g['workspace']}:{key}" for g in alert["evidence"]["gaps"] for key in g["unapproved"]}
                pending = (previous - verified[alert["project"]]) | gaps
                if pending != previous:
                    db.execute("UPDATE alert_states SET pending_hooks=? WHERE alert_id=?",
                               (json.dumps(sorted(pending)), alert_id))
        for alert_id, state in states.items():
            if alert_id in current or alert_id not in checked or state["last_action"] in ("verified", "resolved"):
                continue
            if state["pending_hooks"]:
                pending = set(json.loads(state["pending_hooks"]))
                remaining = pending - verified[alert_id.split(":", 1)[1]]
                if remaining:
                    if pending != remaining:
                        db.execute("UPDATE alert_states SET pending_hooks=? WHERE alert_id=?",
                                   (json.dumps(sorted(remaining)), alert_id))
                    continue
            self._event(db, alert_id, "verified", "system", "巡检复验通过，条件已消失", now)
            if state["status"] != "resolved":
                db.execute("""UPDATE alert_states SET status='resolved',until=NULL,updated_by='system',updated_at=?
                              WHERE alert_id=?""", (now, alert_id))
                self._event(db, alert_id, "resolved", "system", "告警条件已消失，自动核销", now)

    def timeline(self, alert_id):
        """按写入序号保留同秒操作的顺序，旧事件不补造发现时间。"""
        rule, _, project = alert_id.partition(":")
        with self.database.connect() as main:
            if rule not in ALERT_RULES or not main.execute(
                    "SELECT 1 FROM projects WHERE id=? AND screened=0", (project,)).fetchone():
                return None
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            state = db.execute("SELECT status,title,project_name FROM alert_states WHERE alert_id=?",
                               (alert_id,)).fetchone()
            events = [dict(row) for row in db.execute("""
                SELECT id,action,actor,detail,created_at,context FROM alert_events
                WHERE alert_id=? ORDER BY id""", (alert_id,))]
        if not state:
            return None
        previous = None
        for event in events:
            stamp = event["created_at"]
            event["elapsed_seconds"] = max(0, stamp - previous) if previous is not None else None
            event["context"] = json.loads(event["context"]) if event["context"] else None
            previous = stamp
        return dict(state, id=alert_id, events=events)

    def act(self, alert_id, action, actor, title="", project_name="", assignee=None, note=None, days=7):
        """执行告警处置动作并写入事件历史，返回新状态。"""
        status = self.ALERT_ACTIONS[action]
        now = int(time.time())
        until = now + days * 86400 if action == "ignore" else None
        with self.lock, closing(self.connect()) as db, db:
            if action == "note":
                current = db.execute("SELECT status FROM alert_states WHERE alert_id=?", (alert_id,)).fetchone()
                if not current or not note:
                    return None
                db.execute("UPDATE alert_states SET note=? WHERE alert_id=?", (note, alert_id))
                self._event(db, alert_id, action, actor, note, now)
                return current[0]
            # HTTP 校验和实际处置之间可能完成了一轮巡检，锁内再次确认，避免复活已恢复的告警。
            snapshot = db.execute("SELECT payload FROM patrol_snapshot WHERE id=1").fetchone()
            if not snapshot or not any(a["id"] == alert_id for a in json.loads(snapshot[0])["alerts"]):
                return None
            db.execute(
                """INSERT INTO alert_states(alert_id,status,assignee,note,until,updated_by,updated_at,title,project_name)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(alert_id) DO UPDATE SET status=excluded.status,
                     assignee=COALESCE(excluded.assignee,alert_states.assignee),
                     note=COALESCE(excluded.note,alert_states.note),
                     until=excluded.until,updated_by=excluded.updated_by,updated_at=excluded.updated_at,
                     title=COALESCE(NULLIF(excluded.title,''),alert_states.title),
                     project_name=COALESCE(NULLIF(excluded.project_name,''),alert_states.project_name)""",
                (alert_id, status, assignee, note, until, actor, now, title, project_name))
            self._event(db, alert_id, action, actor, note or assignee or "", now,
                        {"assignee": assignee, "note": note, "until": until})
        return status

    def alert_history(self, days=7):
        """近 N 天已核销与已忽略的告警，供工作台折叠区回顾。"""
        since = int(time.time()) - days * 86400
        with self.database.connect() as main:
            visible = [r[0] for r in main.execute("SELECT id FROM projects WHERE screened=0")]
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                """SELECT alert_id AS id,title,project_name,status,assignee,note,until,updated_by,updated_at
                   FROM alert_states WHERE status IN ('resolved','ignored') AND updated_at>=?
                   AND substr(alert_id,instr(alert_id,':')+1) IN (SELECT value FROM json_each(?))
                   ORDER BY updated_at DESC LIMIT 50""", (since, json.dumps(visible)))]

    @staticmethod
    def _pending_alerts(alerts, now):
        active, ignored = [], []
        for alert in alerts:
            if alert["state"] == "resolved":
                continue
            if alert["state"] == "ignored" and (alert["until"] or 0) > now:
                ignored.append(alert)
            else:
                active.append(alert)
        return active, ignored

    def period_report(self, days):
        """本轮风险沿用工作台。期间的发现、核销、忽略按实际事件统计，复验和备注不重复计数。"""
        snapshot = self.snapshot(board=True)
        now = int(time.time())
        since = ((now + OFFSET) // 86400 - days + 1) * 86400 - OFFSET
        active, _ = self._pending_alerts(snapshot["alerts"], now)
        names = {p["id"]: p["name"] for p in snapshot["registry"]}
        args = {"since": since, "now": now, "projects": json.dumps(list(names))}
        scope = """e.created_at BETWEEN :since AND :now
                   AND substr(e.alert_id,instr(e.alert_id,':')+1) IN (SELECT value FROM json_each(:projects))"""
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            totals = {r["day"]: r for r in db.execute(f"""
                SELECT (e.created_at + {OFFSET}) / 86400 AS day, SUM(e.action='discovered') AS found,
                       SUM(e.action IN ('resolve','resolved')) AS resolved, SUM(e.action='ignore') AS ignored
                FROM alert_events e WHERE {scope}
                  AND e.action IN ('discovered','resolve','resolved','ignore') GROUP BY day""", args)}
            history = [dict(r, project_name=names[r["id"].partition(":")[2]]) for r in db.execute(f"""
                SELECT e.alert_id AS id, s.title, e.action, e.actor, e.created_at
                FROM alert_events e LEFT JOIN alert_states s ON s.alert_id=e.alert_id
                WHERE {scope} AND e.action IN ('resolve','resolved','ignore')
                ORDER BY e.created_at DESC,e.id DESC LIMIT 50""", args)]
        daily = []
        for timestamp in range(since, now + 1, 86400):
            row = totals.get((timestamp + OFFSET) // 86400)
            day = beijing_day(timestamp).isoformat()
            daily.append({"date": day, **{k: row[k] if row else 0 for k in ("found", "resolved", "ignored")}})
        with self.database.connect() as main:
            issues = self.database.issue_counts(main)
        return {"through": now, "overview": patrol_report.overview(snapshot), "projects": snapshot["projects"],
                "alerts": active, "issue_counts": issues, "daily": daily, "history": history}

    def workbench(self, *, grouped=False):
        """工作台聚合：待办告警、已忽略、待处理问题与闭环历史，一次拉取。"""
        result = self.snapshot(board=True, include_versions=True)
        active, ignored = self._pending_alerts(result["alerts"], int(time.time()))
        issues, pagination = self.database.list_issues(status="open", sort="latest", page=(1, 20), grouped=grouped)
        history = self.alert_history(7)
        summary = {
            "active": len(active),
            "high": sum(1 for item in active if item["severity"] == "high"),
            "medium": sum(1 for item in active if item["severity"] == "medium"),
            "low": sum(1 for item in active if item["severity"] == "low"),
            "info": sum(1 for item in active if item["severity"] == "info"),
            "open_issues": pagination.get("issue_count", pagination["total"]) if pagination else len(issues),
            "ignored": len(ignored),
            "resolved_week": sum(1 for item in history if item["status"] == "resolved"),
        }
        return {"alerts": active, "ignored": ignored, "issues": issues, "history": history,
                "overview": patrol_report.overview(result), "projects": result["projects"],
                "project_frameworks": result["project_frameworks"],
                "summary": summary, "generated_at": result["generated_at"]}

    def alerts_summary(self):
        """总览卡片所需的各项目健康状态。"""
        result = self.snapshot()
        del result["alerts"]
        return result

    @staticmethod
    def _alert(rule, severity, project, name, team, title, detail, evidence):
        return {
            "id": f"{rule}:{project}", "rule": rule, "severity": severity,
            "project": project, "project_name": name, "team": team,
            "title": title, "detail": detail, "evidence": evidence,
            "observed_at": int(time.time()),
        }

    # ---- API 凭据 ----

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create_token(self, name, actor, project_id=None, *, access="read"):
        if access not in ("read", "analysis", "manage") or (project_id is not None and access != "read"):
            raise ValueError("凭据权限与项目范围不匹配。")
        token = secrets.token_urlsafe(24)
        # 每种用途使用独立前缀。旧服务只认裸摘要和 project:，回滚时新凭据自动失效。
        digest = self._token_hash(token)
        if project_id is not None:
            digest = "project:" + digest
        elif access != "read":
            digest = access + ":" + digest
        with self.lock, closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO api_tokens(name, token_hash, created_by, created_at, project_id) VALUES(?,?,?,?,?)",
                (name, digest, actor, int(time.time()), project_id),
            )
        return token

    def list_tokens(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                """SELECT id,name,created_by,created_at,last_used_at,project_id,
                          CASE WHEN token_hash GLOB 'analysis:*' THEN 'analysis'
                               WHEN token_hash GLOB 'manage:*' THEN 'manage' ELSE 'read' END AS access
                   FROM api_tokens ORDER BY id""")]

    def operations_scope(self, token):
        """远程分析及维护单独签发，不接受旧全局、项目只读或工作区上报凭据。"""
        digest = self._token_hash(token)
        with self.lock, closing(self.connect()) as db, db:
            row = db.execute("""SELECT id,created_by,substr(token_hash,1,instr(token_hash,':')-1) AS access
                                FROM api_tokens WHERE project_id IS NULL AND token_hash IN (?,?)""",
                             ("analysis:" + digest, "manage:" + digest)).fetchone()
            if row is None:
                return None
            db.execute("UPDATE api_tokens SET last_used_at=? WHERE id=?", (int(time.time()), row["id"]))
            return dict(row)

    def revoke_token(self, token_id):
        with self.lock, closing(self.connect()) as db, db:
            db.execute("DELETE FROM api_tokens WHERE id=?", (token_id,))
            return db.total_changes > 0

    def revoke_project_tokens(self, project_id):
        with self.lock, closing(self.connect()) as db, db:
            db.execute("DELETE FROM api_tokens WHERE project_id=?", (project_id,))

    def read_scope(self, token):
        """无效凭据返回 None。旧凭据的 project_id 为 NULL，保留全局读权限。"""
        if not token:
            return None
        with self.lock, closing(self.connect()) as db, db:
            digest = self._token_hash(token)
            row = db.execute("""SELECT id,project_id FROM api_tokens
                                WHERE (token_hash=? AND project_id IS NULL)
                                   OR (token_hash=? AND project_id IS NOT NULL)""",
                             (digest, "project:" + digest)).fetchone()
            if row is None:
                return None
            db.execute("UPDATE api_tokens SET last_used_at=? WHERE id=?", (int(time.time()), row["id"]))
            return dict(row)

    def authorize(self, token):
        scope = self.read_scope(token)
        return scope is not None and scope["project_id"] is None
