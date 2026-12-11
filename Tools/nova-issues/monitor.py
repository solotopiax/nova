"""nova-issues 采集监控层。

提供协议 v2 心跳接入、断流检测、版本滞后诊断、跨组访问识别、告警汇总，
以及供 AI 同事和自动化工具使用的只读 API 凭据管理。
"""

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from registries import package_version

HEARTBEAT_STALE_SECONDS = 24 * 3600
LATEST_FRAMEWORK_PACKAGE = "com.solotopia.nova.framework"

# 关键修复里程碑：版本 → 修复内容。维护者可按发版节奏在此追加，后续可迁移到后台配置。
CRITICAL_FIXES = (
    ("0.7.23", ("AppsFlyer 归因修复：数数访客 ID 作 Customer User ID",)),
    ("0.7.24", ("Windows 钩子黑窗修复：无窗口静默运行",)),
    ("0.7.25", ("钩子回执中文乱码修复", "Game Studios 玩法制作能力体系")),
    ("0.7.27", ("Reloading Domain 卡死修复（AgentSkills 检查线程退出）",)),
)

ALERT_RULES = ("stream-broken", "no-heartbeat", "version-lag", "send-failures", "cross-group")
ALERT_SEVERITIES = {"high", "medium", "low", "info"}


class Monitor:
    """心跳与告警数据独立存储，不侵入主库结构。"""

    def __init__(self, database, path, latest_framework=None, stale_seconds=HEARTBEAT_STALE_SECONDS):
        self.database = database
        self.path = Path(path)
        self.latest_framework = latest_framework
        self.stale_seconds = stale_seconds
        self.lock = threading.Lock()
        self._init()

    # ---- 存储 ----

    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, self.connect() as db:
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

    def record_heartbeat(self, project, event):
        data = event["data"]
        with self.lock, self.connect() as db:
            db.execute(
                """INSERT INTO heartbeats(project, workspace, framework, unity, reporter, os, session,
                                          package_name, failure_reasons, observed_at, received_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (project, event["workspace"], data["framework"], data["unity"], data["reporter"],
                 data["os"], data.get("session", "editor"), data.get("package_name"),
                 json.dumps(data.get("failure_reasons", ()), ensure_ascii=False),
                 event["observed_at"], int(time.time())),
            )
        return True

    # ---- 查询 ----

    def _latest_heartbeat_rows(self, db, since):
        return db.execute(
            """SELECT project, MAX(observed_at) AS last_at, COUNT(*) AS beats
               FROM heartbeats WHERE observed_at>=? GROUP BY project""",
            (since,),
        ).fetchall()

    def _latest_heartbeat(self, db, project):
        return db.execute(
            """SELECT * FROM heartbeats WHERE project=? ORDER BY observed_at DESC, id DESC LIMIT 1""",
            (project,),
        ).fetchone()

    def project_health(self, project_id, name, team, heartbeat):
        """生成单个项目的健康摘要，供总览卡片与告警使用。"""
        health = {
            "id": project_id, "name": name, "team": team,
            "heartbeat_at": None, "heartbeat_age": None,
            "framework": None, "unity": None, "reporter": None, "os": None,
            "failure_codes": [], "cross_group": False,
            "version_lag": None,
        }
        if heartbeat is None:
            return health
        age = max(0, int(time.time()) - heartbeat["observed_at"])
        health.update(
            heartbeat_at=heartbeat["observed_at"],
            heartbeat_age=age,
            framework=heartbeat["framework"],
            unity=heartbeat["unity"],
            reporter=heartbeat["reporter"],
            os=heartbeat["os"],
            session=heartbeat["session"],
        )
        failures = json.loads(heartbeat["failure_reasons"] or "[]")
        health["failure_codes"] = sorted({item.get("code") for item in failures})
        latest = self.latest_framework() if self.latest_framework else None
        if latest and package_version(heartbeat["framework"]) and package_version(latest):
            if package_version(heartbeat["framework"]) < package_version(latest):
                installed_order = package_version(heartbeat["framework"])
                missed = []
                for version, fixes in CRITICAL_FIXES:
                    order = package_version(version)
                    if order and order > installed_order:
                        missed.extend(fixes)
                health["version_lag"] = {
                    "installed": heartbeat["framework"], "latest": latest,
                    "missed_fixes": missed,
                }
        health["cross_group"] = self._cross_group(project_id, heartbeat["reporter"])
        return health

    def _cross_group(self, project, reporter):
        """成员主要活跃项目不是当前项目时标记跨组访问。"""
        with self.connect() as db:
            row = db.execute(
                """SELECT project FROM heartbeats WHERE reporter=?
                   GROUP BY project ORDER BY COUNT(*) DESC, MAX(observed_at) DESC LIMIT 1""",
                (reporter,),
            ).fetchone()
        return bool(row and row["project"] != project)

    def alerts(self):
        """计算当前全部告警。断流与无心跳按项目生成，版本滞后等按最新心跳判定。"""
        now = int(time.time())
        alerts, summary = [], {"high": 0, "medium": 0, "low": 0, "info": 0}
        projects = self.database.overview(1, include_lists=False).get("projects", ())
        with self.connect() as db:
            for project in projects:
                project_id, name, team = project["id"], project["name"], project.get("team") or ""
                heartbeat = self._latest_heartbeat(db, project_id)
                if heartbeat is None:
                    item = self._alert("no-heartbeat", "low", project_id, name, team,
                                       "尚无心跳数据", "项目已登记但从未收到协议 v2 心跳上报。", {})
                    alerts.append(item)
                    summary["low"] += 1
                    continue
                age = max(0, now - heartbeat["observed_at"])
                if age > self.stale_seconds:
                    item = self._alert(
                        "stream-broken", "high", project_id, name, team,
                        "疑似上报断流",
                        f"最后心跳距今 {age // 3600} 小时（框架 {heartbeat['framework']}），"
                        f"请核对客户端上报链路。",
                        {"last_heartbeat_at": heartbeat["observed_at"],
                         "framework": heartbeat["framework"], "unity": heartbeat["unity"]},
                    )
                    alerts.append(item)
                    summary["high"] += 1
                health = self.project_health(project_id, name, team, heartbeat)
                lag = health.get("version_lag")
                if lag:
                    missed = "；".join(lag["missed_fixes"][:4])
                    detail = f"当前 {lag['installed']}，最新 {lag['latest']}。"
                    if missed:
                        detail += f" 错过：{missed}。"
                    item = self._alert("version-lag", "medium", project_id, name, team,
                                       "框架版本滞后", detail, lag)
                    alerts.append(item)
                    summary["medium"] += 1
                if health["failure_codes"]:
                    codes = "、".join(health["failure_codes"][:6])
                    item = self._alert(
                        "send-failures", "medium", project_id, name, team,
                        "本地上报失败",
                        f"最近心跳携带失败原因：{codes}。",
                        {"codes": health["failure_codes"]},
                    )
                    alerts.append(item)
                    summary["medium"] += 1
                if health["cross_group"]:
                    item = self._alert(
                        "cross-group", "info", project_id, name, team,
                        "存在跨组访问",
                        f"上报人 {heartbeat['reporter']} 的主要活跃项目不是本项目，"
                        f"使用数据可能混入参考活动。",
                        {"reporter": heartbeat["reporter"]},
                    )
                    alerts.append(item)
                    summary["info"] += 1
        alerts.sort(key=lambda item: ({"high": 0, "medium": 1, "low": 2, "info": 3}[item["severity"]],
                                      item["observed_at"]), reverse=False)
        with self.connect() as db:
            states = {row["alert_id"]: dict(row) for row in db.execute("SELECT * FROM alert_states")}
        self._auto_resolve(states, {item["id"] for item in alerts})
        for item in alerts:
            state = states.get(item["id"])
            item["state"] = state["status"] if state else "open"
            item["assignee"] = state["assignee"] if state else None
            item["until"] = state["until"] if state else None
            item["note"] = state["note"] if state else None
        return {"alerts": alerts, "summary": summary, "generated_at": now}

    # ---- 告警处置闭环 ----

    ALERT_ACTIONS = {"assign": "assigned", "notify": "notified", "ignore": "ignored",
                     "resolve": "resolved", "reopen": "open"}

    def _auto_resolve(self, states, current_ids):
        """有人跟进过的告警在条件消失后自动核销，留下可追溯历史。"""
        now = int(time.time())
        stale = [state for state in states.values()
                 if state["status"] in ("assigned", "notified") and state["alert_id"] not in current_ids]
        if not stale:
            return
        with self.lock, self.connect() as db:
            for state in stale:
                db.execute("UPDATE alert_states SET status='resolved',updated_by='system',updated_at=? WHERE alert_id=?",
                           (now, state["alert_id"]))
                db.execute("INSERT INTO alert_events(alert_id,action,actor,detail,created_at) VALUES(?,?,?,?,?)",
                           (state["alert_id"], "resolved", "system", "告警条件已消失，自动核销", now))

    def act(self, alert_id, action, actor, title="", project_name="", assignee=None, note=None, days=7):
        """执行告警处置动作并写入事件历史，返回新状态。"""
        status = self.ALERT_ACTIONS[action]
        now = int(time.time())
        until = now + days * 86400 if action == "ignore" else None
        with self.lock, self.connect() as db:
            db.execute(
                """INSERT INTO alert_states(alert_id,status,assignee,note,until,updated_by,updated_at,title,project_name)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(alert_id) DO UPDATE SET status=excluded.status,
                     assignee=COALESCE(excluded.assignee,alert_states.assignee),
                     note=COALESCE(excluded.note,alert_states.note),
                     until=excluded.until,updated_by=excluded.updated_by,updated_at=excluded.updated_at,
                     title=excluded.title,project_name=excluded.project_name""",
                (alert_id, status, assignee, note, until, actor, now, title, project_name))
            db.execute("INSERT INTO alert_events(alert_id,action,actor,detail,created_at) VALUES(?,?,?,?,?)",
                       (alert_id, action, actor, note or assignee or "", now))
        return status

    def alert_history(self, days=7):
        """近 N 天已核销与已忽略的告警，供工作台折叠区回顾。"""
        since = int(time.time()) - days * 86400
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT alert_id AS id,title,project_name,status,assignee,note,until,updated_by,updated_at
                   FROM alert_states WHERE status IN ('resolved','ignored') AND updated_at>=?
                   ORDER BY updated_at DESC LIMIT 50""", (since,))]

    def workbench(self):
        """工作台聚合：待办告警、已忽略、待处理问题与闭环历史，一次拉取。"""
        result = self.alerts()
        now = int(time.time())
        active, ignored = [], []
        for alert in result["alerts"]:
            if alert["state"] == "ignored" and (alert["until"] or 0) > now:
                ignored.append(alert)
            else:
                active.append(alert)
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
                "summary": summary, "generated_at": now}

    def alerts_summary(self):
        """总览卡片所需的各项目健康状态。"""
        result = self.alerts()
        projects = self.database.overview(1, include_lists=False).get("projects", ())
        health_rows = []
        with self.connect() as db:
            for project in projects:
                heartbeat = self._latest_heartbeat(db, project["id"])
                health_rows.append(self.project_health(project["id"], project["name"],
                                                       project.get("team") or "", heartbeat))
        return {"projects": health_rows, "summary": result["summary"], "generated_at": result["generated_at"]}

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

    def create_token(self, name, actor):
        token = secrets.token_urlsafe(24)
        with self.lock, self.connect() as db:
            db.execute(
                "INSERT INTO api_tokens(name, token_hash, created_by, created_at) VALUES(?,?,?,?)",
                (name, self._token_hash(token), actor, int(time.time())),
            )
        return token

    def list_tokens(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT id, name, created_by, created_at, last_used_at FROM api_tokens ORDER BY id")]

    def revoke_token(self, token_id):
        with self.lock, self.connect() as db:
            db.execute("DELETE FROM api_tokens WHERE id=?", (token_id,))
            return db.total_changes > 0

    def authorize(self, token):
        if not token:
            return False
        digest = self._token_hash(token)
        with self.connect() as db:
            row = db.execute("SELECT id, last_used_at FROM api_tokens WHERE token_hash=?", (digest,)).fetchone()
        if row is None:
            return False
        with self.lock, self.connect() as db:
            db.execute("UPDATE api_tokens SET last_used_at=? WHERE id=?", (int(time.time()), row["id"]))
        return True
