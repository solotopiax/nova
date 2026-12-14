"""nova-issues 采集监控层。

提供协议 v2 心跳接入、断流检测、版本滞后诊断、跨组访问识别、告警汇总，
以及供 AI 同事和自动化工具使用的只读 API 凭据管理。
"""

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import secrets
import sqlite3
import threading
import time
from pathlib import Path

import identity
import patrol_rules
import patrol_report
from registries import package_version

HEARTBEAT_STALE_SECONDS = 24 * 3600
LATEST_FRAMEWORK_PACKAGE = "com.solotopia.nova.framework"

DEFAULT_SETTINGS = {
    "heartbeat_interval_seconds": 1800,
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
        limits = {"cold_module_days": 3650, "cross_group_percent": 100, "version_lag_releases": 10000}
        if not isinstance(overrides, dict) or any(
                key not in settings or type(value) is not int or not 1 <= value <= limits.get(key, 31536000)
                for key, value in overrides.items()):
            raise ValueError("monitor.json 仅接受已知配置项，请检查整数范围和单位。")
        settings.update(overrides)
    return settings


# 关键修复里程碑：版本 → 修复内容。维护者可按发版节奏在此追加，后续可迁移到后台配置。
CRITICAL_FIXES = (
    ("0.7.23", ("AppsFlyer 归因修复：数数访客 ID 作 Customer User ID",)),
    ("0.7.24", ("Windows 钩子黑窗修复：无窗口静默运行",)),
    ("0.7.25", ("钩子回执中文乱码修复", "Game Studios 玩法制作能力体系")),
    ("0.7.27", ("Reloading Domain 卡死修复（AgentSkills 检查线程退出）",)),
)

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
        self.thread = None
        self.last_error = None
        self.last_patrol = None
        self.lock = threading.Lock()
        self._init()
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
            row = db.execute("SELECT generated_at FROM patrol_snapshot WHERE id=1").fetchone()
            self.last_patrol = row[0] if row else None

    def start(self):
        """启动时立即巡检，失败保留上次完整结果，下一周期自动重试。"""
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, name="nova-issues-patrol", daemon=True)
            self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                self.patrol()
            except Exception as exc:
                self.last_error = type(exc).__name__
                logging.exception("采集巡检失败，将在下一周期重试")
            self.stop.wait(self.settings["patrol_interval_seconds"])

    def close(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join()

    def record_heartbeat(self, project, event):
        data = event["data"]
        with self.lock, closing(self.connect()) as db, db:
            db.execute(
                """INSERT INTO heartbeats(project, workspace, framework, unity, reporter, os, session,
                                          package_name, failure_reasons, observed_at, received_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (project, event["workspace"], data["framework"], data["unity"], data["reporter"],
                 data["os"], data.get("session", "editor"), data.get("package_name"),
                 json.dumps(data.get("failure_reasons", ()), ensure_ascii=False),
                 event["observed_at"], int(time.time())),
            )
        self.sync_identity()
        return True

    # ---- 查询 ----

    @staticmethod
    def _include_report_heartbeats(db, reports):
        """普通入口接收的少量 v2 心跳只投影到本轮临时表，不挂接主库。"""
        db.execute("""CREATE TEMP TABLE report_beats AS SELECT id,project,workspace,observed_at,received_at,
                      framework,unity,reporter,os,session,failure_reasons FROM heartbeats WHERE 0""")
        db.executemany("INSERT INTO report_beats VALUES(?,?,?,?,?,?,?,?,?,?,?)", reports)
        db.execute("""CREATE TEMP VIEW patrol_beats AS
            SELECT id,project,workspace,observed_at,received_at,framework,unity,reporter,os,session,failure_reasons
            FROM heartbeats UNION ALL SELECT * FROM report_beats""")

    def _quality(self, db, project, now):
        """按项目统计最近一个断流窗口，同一时段多工作区只算一次覆盖。"""
        interval = self.settings["heartbeat_interval_seconds"]
        expected = (self.stale_seconds + interval - 1) // interval
        slots, reasons = set(), {}
        total = clean = 0
        for row in db.execute("""SELECT observed_at, failure_reasons FROM patrol_beats
                                 WHERE project=? AND observed_at>? AND observed_at<=?""",
                              (project, now - self.stale_seconds, now)):
            total += 1
            slots.add((now - row["observed_at"]) // interval)
            failures = json.loads(row["failure_reasons"] or "[]")
            if not failures:
                clean += 1
            for failure in failures:
                key = failure["code"], failure["target"]
                item = reasons.setdefault(key, {"code": key[0], "target": key[1], "count": 0, "last_observed_at": 0})
                item["count"] += 1
                item["last_observed_at"] = max(item["last_observed_at"],
                                               failure.get("last_observed_at", row["observed_at"]))
        # 客户端仅提供当前失败状态，不能据此反推真实请求总数。
        return {"window_seconds": self.stale_seconds, "heartbeat_count": total,
                "expected_slots": expected, "received_slots": len(slots),
                "heartbeat_delivery_rate": round(len(slots) / expected, 4),
                "clean_heartbeat_rate": round(clean / total, 4) if total else None,
                "failure_reasons": [reasons[key] for key in sorted(reasons)]}

    @staticmethod
    def _projects(db):
        """缺失心跳时，优先用最近环境快照中实际载入的版本诊断，不把快照当作心跳。"""
        return db.execute("""
                SELECT p.id,p.name,p.team,r.observed_at,r.kind,
                       COALESCE(NULLIF(NULLIF(json_extract(r.payload,'$.editor_framework'),''),'unknown'),
                                json_extract(r.payload,'$.framework')) AS framework
                FROM projects p LEFT JOIN reports r ON r.rowid=(
                    SELECT s.rowid FROM reports s WHERE s.project_id=p.id
                        AND s.kind IN ('snapshot','implementation','issue')
                        AND (json_extract(s.payload,'$.editor_framework') NOT IN ('','unknown')
                             OR json_extract(s.payload,'$.framework') NOT IN ('','unknown'))
                    ORDER BY s.observed_at DESC,s.received_at DESC,s.rowid DESC LIMIT 1)
                WHERE p.screened=0 ORDER BY p.name,p.id""").fetchall()

    def _latest_heartbeat(self, db, project):
        return db.execute(
            """SELECT * FROM patrol_beats WHERE project=? ORDER BY observed_at DESC, received_at DESC, id DESC LIMIT 1""",
            (project,),
        ).fetchone()

    def _project_health(self, db, project, now, latest, versions):
        """以同一巡检时刻计算心跳年龄、失败分布及版本证据。"""
        project_id = project["id"]
        heartbeat = self._latest_heartbeat(db, project_id)
        age = max(0, now - heartbeat["observed_at"]) if heartbeat else None
        stale = age is None or age > self.stale_seconds
        framework = heartbeat["framework"] if heartbeat else None
        source = "heartbeat" if heartbeat else None
        if project["framework"] and (not heartbeat or framework == "unknown" or
                                     (stale and project["observed_at"] > heartbeat["observed_at"])):
            framework, source = project["framework"], project["kind"]
        defect = REPORTING_DEFECTS[LATEST_FRAMEWORK_PACKAGE].get(framework)
        health = {
            "id": project_id, "name": project["name"], "team": project["team"],
            "heartbeat_stale": stale, "heartbeat_warning": age is not None and age > self.settings["heartbeat_warning_seconds"],
            "quality": self._quality(db, project_id, now),
            "framework_source": source,
            "known_defect": ({"label": "疑似已知缺陷版本", "package": LATEST_FRAMEWORK_PACKAGE,
                              "version": framework, **defect} if defect else None),
            "heartbeat_at": None, "heartbeat_age": None,
            "framework": framework, "unity": None, "reporter": None, "os": None,
            "failure_codes": [], "cross_group": False,
            "version_lag": patrol_rules.version_gap(framework, latest, versions, CRITICAL_FIXES,
                                                    self.settings["version_lag_releases"]),
        }
        if heartbeat is None:
            return health
        health.update(
            heartbeat_at=heartbeat["observed_at"],
            heartbeat_age=age,
            unity=heartbeat["unity"],
            reporter=heartbeat["reporter"],
            os=heartbeat["os"],
            session=heartbeat["session"],
        )
        failures = json.loads(heartbeat["failure_reasons"] or "[]")
        health["failure_codes"] = sorted({item.get("code") for item in failures})
        return health

    def patrol(self):
        """只由巡检任务计算规则，所有读者共享最近一次完整结果。"""
        latest = self.latest_framework() if self.latest_framework else None
        versions = self.framework_releases() if latest and self.framework_releases else None
        now = int(time.time())
        alerts, rows, checked = [], [], set()
        self.sync_identity()
        with self.database.connect() as main:
            main.execute("BEGIN")
            projects = self._projects(main)
            hooks = patrol_rules.hook_status(main, now)
            ratios = patrol_rules.access_ratios(main, now, self.settings["cross_group_percent"])
            cold = patrol_rules.cold_modules(main, now, self.settings["cold_module_days"])
            reports = main.execute("""
                SELECT rowid,project_id,workspace,observed_at,received_at,json_extract(payload,'$.framework'),
                       json_extract(payload,'$.unity'),json_extract(payload,'$.reporter'),
                       json_extract(payload,'$.os'),COALESCE(json_extract(payload,'$.session'),'editor'),
                       json_extract(payload,'$.failure_reasons')
                FROM reports WHERE kind='heartbeat'""").fetchall()
        with closing(self.connect()) as db:
            self._include_report_heartbeats(db, reports)
            for project in projects:
                project_id, name, team = project["id"], project["name"], project["team"]
                health = self._project_health(db, project, now, latest, versions)
                health.update(hook_trust=hooks[project_id], cross_group_ratio=ratios.get(project_id),
                              cold_modules=cold.get(project_id))

                def alert(rule, severity, title, detail, evidence):
                    alerts.append(self._alert(rule, severity, project_id, name, team, title, detail, evidence))

                def check(rule):
                    checked.add(f"{rule}:{project_id}")

                rows.append(health)
                age = health["heartbeat_age"]
                check("no-heartbeat")
                if age is not None:
                    check("stream-broken")
                    check("send-failures")
                if health["heartbeat_stale"]:
                    defect = health["known_defect"]
                    rule = "no-heartbeat" if age is None else "stream-broken"
                    severity = "low" if age is None else "high"
                    title = "尚无心跳数据" if age is None else "疑似上报断流"
                    detail = ("项目已登记但从未收到协议 v2 心跳上报。" if age is None else
                              f"最后心跳距今 {age // 60} 分钟，请核对客户端上报链路。")
                    evidence = {"last_heartbeat_at": health["heartbeat_at"], "framework": health["framework"],
                                "framework_source": health["framework_source"], "unity": health["unity"]}
                    if defect:
                        title = defect["label"]
                        detail += (f" Framework {health['framework']}：{defect['reason']}"
                                   f"修复版本：{defect['fixedIn']}。不能据此判定项目离线。")
                        evidence["known_defect"] = defect
                    alert(rule, severity, title, detail, evidence)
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
                if health["failure_codes"]:
                    codes = "、".join(health["failure_codes"][:6])
                    alert("send-failures", "medium", "本地上报失败", f"最近心跳携带失败原因：{codes}。",
                          {"codes": health["failure_codes"]})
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
        alerts.sort(key=lambda item: ({"high": 0, "medium": 1, "low": 2, "info": 3}[item["severity"]],
                                      item["observed_at"]), reverse=False)
        snapshot = {"alerts": alerts, "projects": rows, "generated_at": now, "settings": self.settings}
        with self.lock, closing(self.connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO patrol_snapshot(id,generated_at,payload) VALUES(1,?,?)",
                       (now, json.dumps(snapshot, ensure_ascii=False)))
            self._auto_resolve(db, alerts, now, checked, rows)
        self.last_patrol, self.last_error = now, None

    def snapshot(self, *, board=False, center=False, report_project=None):
        """只读上次成功巡检。即时排除新屏蔽项目，并合并最新人工处置状态。"""
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT payload FROM patrol_snapshot WHERE id=1").fetchone()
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
            sql = "SELECT id,name FROM projects WHERE screened=0"
            if report_project:
                sql += " AND id=?"
            visible = {r[0]: r[1] for r in db.execute(sql + " ORDER BY name,id", (report_project,) if report_project else ())}
        if board:
            result["registry"] = [{"id": pid, "name": name} for pid, name in visible.items()]
        result["projects"] = [item for item in result["projects"] if item["id"] in visible]
        alerts = [item for item in result["alerts"] if item["project"] in visible]
        summary = dict.fromkeys(("high", "medium", "low", "info"), 0)
        for item in alerts:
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
        since = (now // 86400 - days + 1) * 86400
        active, _ = self._pending_alerts(snapshot["alerts"], now)
        names = {p["id"]: p["name"] for p in snapshot["registry"]}
        args = {"since": since, "now": now, "projects": json.dumps(list(names))}
        scope = """e.created_at BETWEEN :since AND :now
                   AND substr(e.alert_id,instr(e.alert_id,':')+1) IN (SELECT value FROM json_each(:projects))"""
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            totals = {r["day"]: r for r in db.execute(f"""
                SELECT e.created_at / 86400 AS day, SUM(e.action='discovered') AS found,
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
            row = totals.get(timestamp // 86400)
            day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
            daily.append({"date": day, **{k: row[k] if row else 0 for k in ("found", "resolved", "ignored")}})
        with self.database.connect() as main:
            issues = self.database.issue_counts(main)
        return {"through": now, "overview": patrol_report.overview(snapshot), "projects": snapshot["projects"],
                "alerts": active, "issue_counts": issues, "daily": daily, "history": history}

    def workbench(self):
        """工作台聚合：待办告警、已忽略、待处理问题与闭环历史，一次拉取。"""
        result = self.snapshot(board=True)
        active, ignored = self._pending_alerts(result["alerts"], int(time.time()))
        issues, pagination = self.database.list_issues(status="open", sort="latest", page=(1, 20))
        history = self.alert_history(7)
        summary = {
            "active": len(active),
            "high": sum(1 for item in active if item["severity"] == "high"),
            "medium": sum(1 for item in active if item["severity"] == "medium"),
            "low": sum(1 for item in active if item["severity"] == "low"),
            "info": sum(1 for item in active if item["severity"] == "info"),
            "open_issues": pagination.get("total", len(issues)) if isinstance(pagination, dict) else len(issues),
            "ignored": len(ignored),
            "resolved_week": sum(1 for item in history if item["status"] == "resolved"),
        }
        return {"alerts": active, "ignored": ignored, "issues": issues, "history": history,
                "overview": patrol_report.overview(result), "projects": result["projects"],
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

    # ---- 只读 API 凭据 ----

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create_token(self, name, actor, project_id=None):
        token = secrets.token_urlsafe(24)
        # 老服务只按裸摘要匹配。给项目凭据的存储值加前缀，回滚后也不会被当作全局凭据。
        digest = self._token_hash(token)
        if project_id is not None:
            digest = "project:" + digest
        with self.lock, closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO api_tokens(name, token_hash, created_by, created_at, project_id) VALUES(?,?,?,?,?)",
                (name, digest, actor, int(time.time()), project_id),
            )
        return token

    def list_tokens(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id, name, created_by, created_at, last_used_at, project_id FROM api_tokens ORDER BY id")]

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
