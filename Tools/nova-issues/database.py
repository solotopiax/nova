"""Durable server storage and project-scoped ingestion."""

from collections import OrderedDict
from contextlib import contextmanager
import hashlib
import hmac
from itertools import groupby
import json
from pathlib import Path
import re
import secrets
import sqlite3
from threading import Condition, Lock
import time

import compact_usage
import compilation_review
import identity
import studio
from protocol import INSPECTOR_OPERATIONS, RETIRED_SDK_ISSUE, VERSION, retired_feedback, validate_issue_attribution
from registries import package_version
from snapshot_reasons import hook_execution_hint, snapshot_reasons


# 维护台按两种状态读取历史记录，旧版上报和项目查询继续使用原有字段。
CLOSED_ISSUE_STATES = "('closed', 'duplicate')"
MAINTAINER_ISSUE_STATUS = f"CASE WHEN status IN {CLOSED_ISSUE_STATES} THEN 'closed' ELSE 'open' END"
# 远程登记只追加发生记录。旧库与新库都通过这条自动备注区分登记与人工处理。
ISSUE_REGISTRATION_PREFIX = "远程登记发生记录 "
# 未登记修复版本时沿用实际发生时间；登记后按所属包最后一次达到修复版本的时间提醒。
ISSUE_ELIGIBLE_AT = "(CASE WHEN i.fixed_version='' THEN i.last_seen ELSE i.last_at_fix END)"
ISSUE_RECURRED = f"(i.status='closed' AND i.duplicate_of IS NULL AND COALESCE({ISSUE_ELIGIBLE_AT}>i.handled_through,0))"
ISSUE_DISPLAY_AT = f"(CASE WHEN {ISSUE_RECURRED} THEN {ISSUE_ELIGIBLE_AT} ELSE i.last_seen END)"
ISSUE_FIX_MATCH = "(i.fixed_version='' OR issue_reaches_fix(r.payload,i.package_id,i.fixed_version))"
ISSUE_NOTIFY = f"(i.status!='closed' OR i.fixed_version='' OR (r.observed_at>i.handled_through AND {ISSUE_FIX_MATCH}))"
FRAMEWORK_PACKAGE = "com.solotopia.nova.framework"
ISSUE_PACKAGE_LOCATION = re.compile(rf"Packages/({re.escape(FRAMEWORK_PACKAGE)}(?:\.[a-z0-9_.-]+)?)/[^\r\n]+")
ISSUE_PACKAGE_VERSION = re.compile(r"包版本 ([a-zA-Z0-9.+-]+)。")
ISSUE_LATEST_PAYLOAD = f"""(
    SELECT r.payload FROM current_reports r WHERE r.issue_id=i.id AND r.kind='issue'
    AND r.observed_at={ISSUE_DISPLAY_AT} AND (NOT {ISSUE_RECURRED} OR {ISSUE_FIX_MATCH})
    ORDER BY r.received_at DESC,r.rowid DESC LIMIT 1
)"""
ACTIVITY_SECTIONS = ("projects", "issues", "usage")
DEVELOPMENT_ENTRIES = ("action", "unity-cli", "nova-cli", "inspector", "unity-mcp", "skill")
MODULE_ALIASES = {"persist": "persistence", "vibrate": "vibration"}
RECENT_REPORT_DAYS = 30
ARCHIVE_REPORT_DAYS = 365
DATABASE_WAIT_SECONDS = 5

WORKFLOW_GAPS = ("unmatched", "missing_terminal", "missing_execution_receipt")

# 一轮收尾时已明确缺回执的事实予以保留；同名执行可能是另一调用，不能覆盖该检查。
def workflow_traces_sql(by_framework=False, *, project_scope=False):
    """普通协作记录按轮合并；版本诊断仅关联同一版本的阶段。"""
    partition = "workspace,framework,trace" if by_framework else "workspace,trace"
    # 离线报告库仅有原始表。服务端分析须使用项目视图，排除已确认的跨组工作区。
    source = "reports" if by_framework and not project_scope else "project_events"
    return f"""
WITH events AS (
    SELECT workspace, observed_at, received_at, rowid AS seq, json_extract(payload,'$.trace') AS trace,
           COALESCE(NULLIF(json_extract(payload,'$.framework'),''),'unknown') AS framework,
           json_extract(payload,'$.stage') AS stage, json_extract(payload,'$.reason') AS reason,
           json_extract(payload,'$.operation') AS operation, json_extract(payload,'$.outcome') AS outcome
    FROM {source} WHERE project_id=:project AND kind='workflow' AND observed_at BETWEEN :since AND :through
          AND json_extract(payload,'$.source')='codex'
), evidence AS (
    SELECT *, stage='started' AND reason IN ('prompt-matched','prompt-unmatched') AS is_prompt,
           CASE WHEN stage='finished' THEN COALESCE(reason,'unspecified')
                WHEN stage='interrupted' AND reason IS NULL THEN 'interrupted' END AS terminal_reason,
           stage='execute' AND outcome IN ('executed','success','partial','blocked','failed','cancelled') AS execution,
           stage='check' AND reason IS 'execution-receipt-missing' AS receipt_gap
    FROM events
), stages AS (
    SELECT *, FIRST_VALUE(terminal_reason) OVER (PARTITION BY {partition}
               ORDER BY (terminal_reason IS NOT NULL) DESC,observed_at DESC,(stage='finished') DESC,
                        received_at DESC,seq DESC) AS terminal
    FROM evidence
), traces AS (
    SELECT {partition},terminal,MAX(observed_at) AS event_at,
           MIN(CASE WHEN is_prompt THEN observed_at END) AS first_prompt_at,
           MAX(CASE WHEN is_prompt THEN observed_at END) AS prompt_at,
           MAX(CASE WHEN terminal_reason IS NOT NULL THEN observed_at END) AS terminal_at,
           MAX(CASE WHEN stage='entry' THEN observed_at END) AS entry_at,
           MAX(CASE WHEN stage='lookup' THEN observed_at END) AS lookup_at,
           MAX(CASE WHEN execution THEN observed_at END) AS execution_at,
           MAX(CASE WHEN receipt_gap THEN observed_at END) AS receipt_gap_at,
           MAX(CASE WHEN is_prompt THEN 1 ELSE 0 END) AS prompt,
           MAX(CASE WHEN stage='started' AND reason='prompt-matched' THEN 1 ELSE 0 END) AS matched,
           MAX(stage='started') AS started, MAX(stage='entry') AS entry, MAX(execution) AS executed,
           MAX(receipt_gap) AS receipt_missing,
           MIN(CASE WHEN receipt_gap THEN operation END) AS missing_operation,
           MAX(CASE WHEN stage='check' AND operation='nova-task' AND reason='prompt-not-observed'
                    THEN 1 ELSE 0 END) AS missing,
           MAX(CASE WHEN stage='check' AND operation='nova-task' AND reason='hook-identity-missing'
                    THEN observed_at END) AS identity_gap
    FROM stages GROUP BY {partition},terminal
), flags AS (
    SELECT *, prompt AND NOT matched AS unmatched, prompt AND terminal IS NULL AS missing_terminal,
           prompt AND receipt_missing AS missing_execution_receipt
    FROM traces
)
"""


WORKFLOW_TRACES = workflow_traces_sql()


def action_key_sql(alias=""):
    """旧本地 Action 补发记录使用执行摘要作为上报编号。仅该入口允许用编号对齐回执。"""
    prefix = f"{alias}." if alias else ""
    payload = prefix + "payload"
    return f"""COALESCE(json_extract({payload},'$.action_operation'), CASE
        WHEN json_type({payload},'$.driver') IS NULL AND json_extract({payload},'$.source')='editor'
         AND json_extract({payload},'$.entry')='action'
         AND json_extract({payload},'$.operation') GLOB ('nova.project.' || json_extract({payload},'$.module') || '.?*')
        THEN {prefix}id END)"""


def latest_action_verification(receipt, executed_at, checks):
    """按发生时间选同次执行最后的复核；同秒结果矛盾时保留冲突。"""
    matching = [row for row in checks if receipt and row["observed_at"] >= executed_at]
    if not matching:
        return ("not-observed" if receipt else "no-receipt"), []
    last = max(row["observed_at"] for row in matching)
    latest = [row for row in matching if row["observed_at"] == last]
    states = {row["outcome"] for row in latest}
    return (next(iter(states)) if len(states) == 1 else "conflicting"), latest


# 同一次 Action 沿用首次接收的编号；Editor 的终态保留实际发生时间，Codex 观察可确认发起方。
def current_usage_select(with_version_conflicts=False):
    """按同一执行去重，诊断时同时给出两端记录的版本范围。"""
    version_fields = ",version_min,version_max" if with_version_conflicts else ""
    version_window = "" if not with_version_conflicts else """
           MIN(json_extract(payload,'$.framework')) OVER operation AS version_min,
           MAX(json_extract(payload,'$.framework')) OVER operation AS version_max,"""
    return f"""
WITH observed_actions AS (
    SELECT r.*, {action_key_sql('r')} AS operation_id
    FROM {{report_source}} r WHERE r.kind='usage'
)
SELECT rowid,project_id,workspace,observed_at,received_at,activity_id,operation_id{version_fields},
       CASE WHEN codex_seen=1 THEN json_set(payload,'$.driver','codex') ELSE payload END AS payload
FROM (
    SELECT r.*, MIN(a.id) OVER operation AS activity_id,{version_window}
           MAX(CASE WHEN json_extract(payload,'$.source')='codex' AND r.operation_id IS NOT NULL
                    THEN 1 ELSE 0 END) OVER operation AS codex_seen,
           ROW_NUMBER() OVER (operation ORDER BY (json_extract(payload,'$.source') IS 'editor') DESC,
                             (json_extract(payload,'$.driver') IN ('editor','codex')) IS TRUE DESC,
                             (json_type(payload,'$.driver') IS NOT NULL) DESC,observed_at,received_at,r.rowid) AS n
    FROM observed_actions r JOIN activity_receipts a ON a.project_id=r.project_id AND a.report_id=r.id
    WHERE NOT EXISTS (
        SELECT 1 FROM archived_actions past WHERE past.project_id=r.project_id AND past.workspace=r.workspace
        AND past.operation_id=r.operation_id
    ) AND NOT EXISTS (
        SELECT 1 FROM archived_action_drivers past WHERE past.project_id=r.project_id AND past.workspace=r.workspace
        AND past.operation_id=r.operation_id
        AND past.module=json_extract(r.payload,'$.module') AND past.operation=json_extract(r.payload,'$.operation')
    )
    WINDOW operation AS (PARTITION BY r.project_id,workspace,json_extract(payload,'$.module'),json_extract(payload,'$.operation'),
                         r.operation_id IS NOT NULL,COALESCE(r.operation_id,r.id))
) WHERE n=1
"""
CURRENT_USAGE_SELECT = current_usage_select()
CURRENT_USAGE = "CREATE VIEW IF NOT EXISTS current_usage AS\n" + CURRENT_USAGE_SELECT.format(report_source="current_reports")

# 列表与未读记录共用分组字段和历史入口识别规则。
USAGE_GROUP = "project_id,module,operation,outcome,framework,source,entry"
EDITOR_PLAY_MODULE_USAGE = "entry='play' AND operation='editor-module'"
SUCCESSFUL_PLAY = "(entry='play' AND outcome='success')"
def canonical_module_sql(column):
    aliases = " ".join(f"WHEN '{old}' THEN '{new}'" for old, new in MODULE_ALIASES.items())
    return f"CASE {column} {aliases} ELSE {column} END"


CANONICAL_MODULE = canonical_module_sql("module")
USAGE_ATTENTION_KEY = f"json_array(project_id,{CANONICAL_MODULE},operation,source,entry,outcome)"
# 通过项目、工作区及实际采到的快照解释环境；rollup 中的次数已加权。
ROLLUP_USAGE = f"""
SELECT r.project_id,r.workspace,r.day,r.module,r.operation,r.source,r.entry,r.outcome,r.framework,
       COALESCE(NULLIF(NULLIF(r.unity,''),'unknown'),json_extract(s.payload,'$.unity')) AS unity,
       r.last_used AS observed_at,r.last_received,r.last_report_id AS report_id,s.rowid AS snapshot_rowid,
       (SELECT id FROM activity_receipts a WHERE a.project_id=r.project_id AND a.kind='usage-group'
        AND a.project_fields=json_array(r.project_id,{canonical_module_sql('r.module')},r.operation,r.source,r.entry,r.outcome)) AS activity_id,
       r.reports AS report_count,r.development_calls AS development_call,
       CASE WHEN r.play_calls>0 THEN r.play_calls END AS play_calls,r.unmeasured_sessions AS session_only,
       json_extract(s.payload,'$.git_user_name') AS git_user_name,
       json_extract(s.payload,'$.gitlab_username') AS gitlab_username,
       json_extract(s.payload,'$.operating_system') AS operating_system,s.observed_at AS snapshot_at
FROM project_rollups r JOIN projects p ON p.id=r.project_id AND p.screened=0
LEFT JOIN reports s ON s.project_id=r.project_id AND s.id=r.snapshot_id AND s.kind='snapshot'
"""
USAGE_OCCURRENCE_ORDER = "usage.observed_at DESC,usage.activity_id DESC,usage.play_calls DESC,usage.workspace"
USAGE_SNAPSHOT_QUERY = """
SELECT candidate.rowid FROM reports AS candidate
WHERE candidate.kind='snapshot' AND candidate.project_id=usage.project_id
  AND candidate.workspace=usage.workspace AND candidate.observed_at<=usage.observed_at
  {receipt_scope}
ORDER BY candidate.observed_at DESC,candidate.received_at DESC,candidate.rowid DESC LIMIT 1
"""
USAGE_SNAPSHOT_REPORT = USAGE_SNAPSHOT_QUERY.format(receipt_scope="")

# 逐次时间按同一批内连续的相同秒保存区间。即使数万次调用发生在同一秒，分页也只读所需行。
TIMELINE_ORDER = "observed_at DESC, activity_id DESC, project_id, report_id, last_index DESC"
USAGE_SCOPE = """
    observed_at>=:since AND (:project='' OR project_id=:project)
    AND (:module='' OR module=:module OR module=CASE :module
        WHEN 'persistence' THEN 'persist' WHEN 'persist' THEN 'persistence'
        WHEN 'vibration' THEN 'vibrate' WHEN 'vibrate' THEN 'vibration' END)
    AND (:source='' OR source=:source) AND (:entry IS NULL OR entry=:entry)
"""
USAGE_ENTRIES_SELECT = f"""
WITH recorded AS (
    SELECT project_id,json_extract(payload,'$.module') AS module,
           json_extract(payload,'$.operation') AS operation,json_extract(payload,'$.outcome') AS outcome,
           json_extract(payload,'$.framework') AS framework,json_extract(payload,'$.source') AS recorded_source,
           json_extract(payload,'$.entry') AS recorded_entry,json_extract(payload,'$.driver') AS driver,
           operation_id,observed_at,activity_id,workspace
    FROM {{usage_source}}
), editor_entries AS (
    SELECT *, CASE
        WHEN recorded_source='editor' AND COALESCE(recorded_entry,'inspector')='inspector'
             AND operation IN {INSPECTOR_OPERATIONS} AND operation GLOB ('editor.' || module || '.export-*') THEN 'inspector'
        WHEN recorded_entry IS NOT NULL OR COALESCE(recorded_source,'editor')!='editor' THEN NULL
        WHEN operation GLOB ('nova.project.' || module || '.?*') AND outcome!='executed' THEN 'action'
    END AS editor_entry FROM recorded
)
SELECT project_id,module,operation,outcome,framework,observed_at,activity_id,
       CASE WHEN driver IN ('codex','editor') THEN driver
            WHEN driver IS NULL AND recorded_source='codex' THEN 'codex'
            WHEN driver IS NULL AND editor_entry='inspector' THEN 'editor' ELSE 'legacy' END AS source,
       COALESCE(recorded_entry, editor_entry, '') AS entry,workspace,operation_id
FROM editor_entries
"""
USAGE_ENTRIES = "CREATE VIEW IF NOT EXISTS usage_entries AS\n" + USAGE_ENTRIES_SELECT.format(usage_source="current_usage")

# 这四种 Action 的实际执行由专项工具上报，模块汇总只计执行回执。
MODULE_DEVELOPMENT_CALL = """CASE WHEN entry IS NOT 'skill' AND operation IN (
    'nova.project.config.export-runtime','nova.project.pipify.run-batch',
    'nova.project.bundle.build-asset','nova.project.bundle.build-raw-file'
) THEN 0 ELSE 1 END"""
USAGE_DEVELOPMENT_CALL = f"CASE WHEN entry IN {DEVELOPMENT_ENTRIES} THEN {MODULE_DEVELOPMENT_CALL} ELSE 0 END"

# 模块排行和项目详情共用执行证据。没有 calls 的旧记录只提供场次。
USAGE_STAGES = (*compact_usage.TOOL_MODULES, "editor-module")


def usage_module_sql(stage, step):
    cases = " ".join(f"WHEN '{key}' THEN '{module}'" for key, module in compact_usage.TOOL_MODULES.items())
    return f"CASE {stage} {cases} ELSE {step} END"


MODULE_COLUMN = usage_module_sql("json_extract(payload,'$.stage')", "json_extract(payload,'$.step')")
MODULE_RECORD = f"""kind='implementation' AND json_extract(payload,'$.stage') IN {USAGE_STAGES}
    AND (json_extract(payload,'$.stage')!='editor-module' OR json_extract(payload,'$.outcome')='success')"""
MODULE_IMPLEMENTATION_SELECT = """
SELECT project_id,report_id,workspace,observed_at,framework,outcome,stage,
       COALESCE(CASE WHEN parent_id IS NOT NULL THEN (
           SELECT CASE WHEN COUNT(DISTINCT json_array(module,action))=1 THEN MIN(source) END FROM (
               SELECT json_extract(parent.payload,'$.module') AS module,json_extract(parent.payload,'$.operation') AS action,
                      CASE WHEN json_extract(parent.payload,'$.source')='codex' OR json_extract(parent.payload,'$.driver')='codex'
                           THEN 'codex' WHEN json_extract(parent.payload,'$.driver')='editor' THEN 'editor' END AS source
               FROM {parent_source} parent WHERE parent.kind='usage' AND parent.project_id=event.project_id
               AND parent.workspace=event.workspace AND {parent_key}=event.parent_id
               UNION ALL
               SELECT module,operation,NULLIF(parent_source,'legacy') FROM usage_rollup_actions parent
               WHERE parent.linked AND parent.project_id=event.project_id AND parent.workspace=event.workspace AND parent.operation_id=event.parent_id
               UNION ALL
               SELECT module,operation,NULLIF(source,'legacy') FROM archived_action_drivers parent
               WHERE parent.project_id=event.project_id AND parent.workspace=event.workspace AND parent.operation_id=event.parent_id
           )
       ) END, CASE WHEN driver IN ('codex','editor') THEN driver
                   WHEN driver IS NULL AND stage IN ('editor-module','config-load','plugpals-query') THEN 'editor'
                   ELSE 'legacy' END) AS source,
       {usage_module} AS module,
       CASE WHEN stage IN ('config-export','pipify-batch','plugpals-query','bundle-build')
            THEN 1 ELSE 0 END AS development_call,
       CASE WHEN stage='editor-module' AND outcome='success' AND calls IS NULL
            THEN 1 ELSE 0 END AS play_session,
       CASE WHEN stage='editor-module' AND outcome='success' THEN calls
            WHEN stage='config-load' AND outcome='success' THEN 1 END AS play_calls,
       unity
FROM (
    SELECT project_id,id AS report_id,workspace,observed_at,json_extract(payload,'$.framework') AS framework,
           json_extract(payload,'$.stage') AS stage,json_extract(payload,'$.step') AS step,
           json_extract(payload,'$.outcome') AS outcome,json_extract(payload,'$.calls') AS calls,
           json_extract(payload,'$.unity') AS unity,json_extract(payload,'$.driver') AS driver,
           json_extract(payload,'$.parent_action_operation') AS parent_id
    FROM {report_source} WHERE kind='implementation'
) event
WHERE stage IN {usage_stages}
"""
def implementation_events_sql(report_source, parent_source="reports"):
    return MODULE_IMPLEMENTATION_SELECT.format(report_source=report_source, parent_source=parent_source,
                                             parent_key=action_key_sql("parent"), usage_module=usage_module_sql("stage", "step"),
                                             usage_stages=USAGE_STAGES)


MODULE_IMPLEMENTATION_EVENTS = implementation_events_sql("current_reports")

# 把已计入模块统计的执行上报投影为明细。旧上报可查询，现有已读进度沿用接收编号。
IMPLEMENTATION_USAGE_SELECT = """
SELECT e.project_id,e.report_id,e.module,e.stage AS operation,e.outcome,e.framework,e.observed_at,
       a.id AS activity_id,e.source,CASE WHEN e.development_call THEN 'editor-tool' ELSE 'play' END AS entry,
       e.development_call,e.play_calls,e.workspace,e.unity
FROM ({implementation_events}) e
LEFT JOIN activity_receipts a ON a.project_id=e.project_id AND a.report_id=e.report_id
WHERE e.development_call OR e.play_session OR e.play_calls IS NOT NULL OR e.stage='config-load'
"""

IMPLEMENTATION_USAGE = ("CREATE VIEW IF NOT EXISTS implementation_usage AS\n" +
                        IMPLEMENTATION_USAGE_SELECT.format(implementation_events=MODULE_IMPLEMENTATION_EVENTS))

# 同一个明细来源同时提供上报条数、开发次数和 Play 调用次数。
MAINTAINER_USAGE = f"""
CREATE VIEW IF NOT EXISTS maintainer_usage AS
SELECT project_id,module,operation,outcome,framework,observed_at,activity_id,source,entry,
       {USAGE_DEVELOPMENT_CALL} AS development_call,
       NULL AS play_calls,workspace,NULL AS unity
FROM usage_entries
UNION ALL
SELECT project_id,module,operation,outcome,framework,observed_at,activity_id,source,entry,
       development_call,play_calls,workspace,unity FROM implementation_usage
"""

# 全量接收记录独立于列表筛选和显示上限。自动登记与首次环境上报只计一次。
MAINTAINER_ACTIVITY = f"""
CREATE VIEW IF NOT EXISTS maintainer_activity AS
WITH first_reports AS (
    SELECT project_id, MIN(rowid) AS first_report FROM current_reports GROUP BY project_id
), registered_with_environment AS (
    SELECT f.project_id FROM first_reports f JOIN reports r ON r.rowid=f.first_report
    WHERE r.kind IN ('snapshot', 'hook_activity') AND EXISTS (
        SELECT 1 FROM automatic_workspaces w WHERE w.project_id=f.project_id
    )
)
SELECT a.id, 'projects' AS section, a.project_id AS item FROM activity_receipts a
JOIN projects p ON p.id=a.project_id AND p.screened=0
WHERE a.kind IN ('snapshot', 'hook_activity', 'project-change')
   OR (a.kind='project' AND a.project_id NOT IN (SELECT project_id FROM registered_with_environment))
UNION ALL
SELECT a.id, 'issues', CAST(r.issue_id AS TEXT)
FROM current_reports r JOIN activity_receipts a ON a.project_id=r.project_id AND a.report_id=r.id
JOIN issues i ON i.id=r.issue_id WHERE r.kind='issue' AND {ISSUE_NOTIFY}
UNION ALL
SELECT activity_id, 'usage', json_array({USAGE_GROUP}) FROM usage_entries WHERE NOT {SUCCESSFUL_PLAY}
"""

DASHBOARD_ACTIVITY = f"""
CREATE VIEW IF NOT EXISTS dashboard_activity AS
SELECT id,section,item FROM maintainer_activity WHERE section!='usage'
UNION ALL
SELECT MAX(id),'usage',item FROM (
    SELECT activity_id AS id,{USAGE_ATTENTION_KEY} AS item FROM project_usage WHERE NOT {SUCCESSFUL_PLAY}
    UNION ALL
    SELECT a.id,a.project_fields FROM activity_receipts a JOIN (
        SELECT DISTINCT {USAGE_ATTENTION_KEY} AS item FROM project_rollups r
        JOIN projects p ON p.id=r.project_id AND p.screened=0
    ) current ON current.item=a.project_fields WHERE a.kind='usage-group'
) WHERE id IS NOT NULL GROUP BY item
"""

# editor-module 只有成功的 Play 进入统计，永远没有未读。LIMIT -1 保持阶段索引优先于外层时间条件。
NOTICE_REPORTS = f"""(SELECT * FROM current_reports WHERE kind='implementation'
                    AND json_extract(payload,'$.stage') IN {tuple(compact_usage.TOOL_MODULES)} LIMIT -1)"""
NOTICE_IMPLEMENTATIONS = IMPLEMENTATION_USAGE_SELECT.format(implementation_events=implementation_events_sql(NOTICE_REPORTS))

# 一个逻辑使用组只保留最新提醒；成功 Play、已过时间窗和已撤回来源的组都不产生红点。
RECENT_USAGE_ACTIVITY = f"""
WITH notices AS (
    SELECT project_id,workspace,module,operation,source,entry,outcome,activity_id,observed_at FROM usage_entries
    UNION ALL
    SELECT project_id,workspace,module,operation,source,entry,outcome,activity_id,observed_at FROM ({NOTICE_IMPLEMENTATIONS})
)
SELECT MAX(id) AS id,'usage' AS section,item FROM (
    SELECT activity_id AS id,{USAGE_ATTENTION_KEY} AS item
    FROM notices n WHERE observed_at>=:usage_unread_since AND NOT {SUCCESSFUL_PLAY}
    AND NOT EXISTS (SELECT 1 FROM cross_workspaces x WHERE x.project_id=n.project_id AND x.workspace=n.workspace)
    UNION ALL
    SELECT a.id,a.project_fields FROM activity_receipts a JOIN (
    SELECT DISTINCT {USAGE_ATTENTION_KEY} AS item FROM project_rollups r
        JOIN projects p ON p.id=r.project_id AND p.screened=0
        WHERE day>=:usage_day_since AND last_used<=:usage_until AND NOT {SUCCESSFUL_PLAY}
    ) current ON current.item=a.project_fields WHERE a.kind='usage-group'
) WHERE id IS NOT NULL GROUP BY item
"""

UNREAD_IDS = """
id>:unread_after AND id<=:unread_through
  AND id NOT IN (SELECT value FROM json_each(:unread_viewed))
"""

UNREAD_SCOPE = f"""
FROM dashboard_activity WHERE section=:unread_section AND {UNREAD_IDS}
"""

CURRENT_REPORTS = f"""CREATE VIEW IF NOT EXISTS current_reports AS
SELECT r.rowid, r.* FROM reports r JOIN projects p ON p.id=r.project_id AND p.screened=0
WHERE CASE r.kind
    WHEN 'heartbeat' THEN 0
    WHEN 'usage' THEN COALESCE(json_extract(r.payload,'$.operation'),'')!='editor.preload.sdk'
    WHEN 'issue' THEN COALESCE(json_extract(r.payload,'$.code'),'')!='{RETIRED_SDK_ISSUE}'
    WHEN 'implementation' THEN COALESCE(json_extract(r.payload,'$.stage'),'') NOT IN ('sdk-device','sdk-preload')
        AND NOT (COALESCE(json_extract(r.payload,'$.stage'),'')='startup-stage'
                 AND COALESCE(json_extract(r.payload,'$.step'),'')='sdk')
    ELSE 1 END"""

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, team TEXT NOT NULL, token_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL, last_seen INTEGER,
    screened INTEGER NOT NULL DEFAULT 0 CHECK(screened IN (0,1))
);
CREATE TABLE IF NOT EXISTS automatic_workspaces (
    workspace TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), token_hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS automatic_workspaces_project ON automatic_workspaces(project_id);
-- 独立附表让旧库增量启用，不改变工作区凭据、成员视图或原始报告。
CREATE TABLE IF NOT EXISTS workspace_devices (
    project_id TEXT NOT NULL, workspace TEXT NOT NULL, device_id TEXT,
    PRIMARY KEY(project_id,workspace),
    FOREIGN KEY(project_id,workspace) REFERENCES workspace_facts(project_id,workspace) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS workspace_settings (
    project_id TEXT NOT NULL, workspace TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL, observed_at INTEGER NOT NULL,
    PRIMARY KEY(project_id,workspace,field),
    FOREIGN KEY(project_id,workspace) REFERENCES workspace_facts(project_id,workspace) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS project_settings (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, field TEXT NOT NULL,
    value TEXT NOT NULL, previous_value TEXT, observed_at INTEGER NOT NULL,
    PRIMARY KEY(project_id,field)
);
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE, code TEXT NOT NULL, area TEXT NOT NULL,
    title TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
    assignee TEXT NOT NULL DEFAULT '', fixed_version TEXT NOT NULL DEFAULT '',
    duplicate_of INTEGER REFERENCES issues(id), revision INTEGER NOT NULL DEFAULT 1,
    first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL, handled_through INTEGER,
    package_id TEXT, last_at_fix INTEGER
);
CREATE TABLE IF NOT EXISTS issue_sequence (
    singleton INTEGER PRIMARY KEY CHECK (singleton=1), last_id INTEGER NOT NULL
);
INSERT OR IGNORE INTO issue_sequence SELECT 1, COALESCE(MAX(id),0) FROM issues;
-- 只为启用通知后新建的问题排队。待确认的发送保留编号，问题删除时一并清理。
CREATE TABLE IF NOT EXISTS dawei_notifications (
    issue_id INTEGER PRIMARY KEY REFERENCES issues(id) ON DELETE CASCADE,
    message_id TEXT NOT NULL UNIQUE, attempts INTEGER NOT NULL DEFAULT 0, next_at INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reports (
    project_id TEXT NOT NULL REFERENCES projects(id), id TEXT NOT NULL, workspace TEXT NOT NULL,
    kind TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL, observed_at INTEGER NOT NULL,
    received_at INTEGER NOT NULL, issue_id INTEGER REFERENCES issues(id),
    PRIMARY KEY (project_id, id)
);
CREATE INDEX IF NOT EXISTS reports_project_kind_time ON reports(project_id, kind, received_at DESC);
CREATE INDEX IF NOT EXISTS reports_kind_time ON reports(kind, received_at DESC);
CREATE INDEX IF NOT EXISTS reports_kind_observed ON reports(kind, observed_at DESC);
CREATE INDEX IF NOT EXISTS reports_project_workspace ON reports(project_id, workspace);
CREATE INDEX IF NOT EXISTS reports_project_observed ON reports(project_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS reports_workflow_window ON reports(project_id, observed_at DESC) WHERE kind='workflow';
CREATE INDEX IF NOT EXISTS reports_snapshot_workspace ON reports(project_id, workspace, observed_at DESC, received_at DESC)
    WHERE kind='snapshot';
-- 工作区最新状态与工具配置无需扫描 Play 调用和连接上报。
CREATE INDEX IF NOT EXISTS reports_implementation_stage
    ON reports(kind,json_extract(payload,'$.stage'),project_id,workspace,observed_at DESC,received_at DESC)
    WHERE kind='implementation';
CREATE INDEX IF NOT EXISTS reports_usage_modules
    ON reports(observed_at,project_id,workspace,{MODULE_COLUMN}) WHERE {MODULE_RECORD};
-- 制作体系按工作区和 Framework 读取最后一次快照。旧快照只需版本、时间和上报编号。
CREATE INDEX IF NOT EXISTS reports_snapshot_framework
    ON reports(project_id,workspace,json_extract(payload,'$.framework'),observed_at DESC,id)
    WHERE kind='snapshot';
CREATE INDEX IF NOT EXISTS reports_mcp_workspace ON reports(project_id, workspace, observed_at DESC, received_at DESC)
    WHERE kind='implementation' AND json_extract(payload,'$.stage')='unity-mcp-connection';
CREATE INDEX IF NOT EXISTS reports_issue ON reports(issue_id, received_at DESC);
CREATE INDEX IF NOT EXISTS reports_retention_received ON reports(received_at);
-- 只保留工作区已核实的最近环境复查时间。删除原快照时引用随之失效。
CREATE TABLE IF NOT EXISTS snapshot_checks (
    project_id TEXT NOT NULL, workspace TEXT NOT NULL, snapshot_id TEXT NOT NULL,
    checked_at INTEGER NOT NULL, heartbeat_at INTEGER NOT NULL,
    PRIMARY KEY (project_id,workspace),
    FOREIGN KEY (project_id,snapshot_id) REFERENCES reports(project_id,id) ON DELETE CASCADE
) WITHOUT ROWID;
-- 每个工作区只保留最近的活动样本和桥接保活时间，原始报告被清理时一并失效。
CREATE TABLE IF NOT EXISTS snapshot_activity (
    project_id TEXT NOT NULL, workspace TEXT NOT NULL, snapshot_id TEXT NOT NULL,
    observed_at INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (project_id,workspace),
    FOREIGN KEY (project_id,snapshot_id) REFERENCES reports(project_id,id) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mcp_keepalive (
    project_id TEXT NOT NULL, workspace TEXT NOT NULL, report_id TEXT NOT NULL, observed_at INTEGER NOT NULL,
    PRIMARY KEY (project_id,workspace),
    FOREIGN KEY (project_id,report_id) REFERENCES reports(project_id,id) ON DELETE CASCADE
) WITHOUT ROWID;
-- 关联统一快照与保留原文的报告。Play 已按日汇总，原文只在对应快照内保留。
CREATE TABLE IF NOT EXISTS snapshot_facts (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    snapshot_id TEXT NOT NULL, fact_id TEXT NOT NULL, report_id TEXT NOT NULL,
    PRIMARY KEY (project_id, snapshot_id, fact_id),
    FOREIGN KEY (project_id, snapshot_id) REFERENCES reports(project_id, id) ON DELETE CASCADE,
    FOREIGN KEY (project_id, report_id) REFERENCES reports(project_id, id) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS snapshot_facts_report ON snapshot_facts(project_id, report_id);
CREATE TABLE IF NOT EXISTS play_call_spans (
    project_id TEXT NOT NULL, report_id TEXT NOT NULL, first_index INTEGER NOT NULL,
    last_index INTEGER NOT NULL, observed_at INTEGER NOT NULL,
    PRIMARY KEY (project_id,report_id,first_index),
    FOREIGN KEY (project_id,report_id) REFERENCES reports(project_id,id) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS play_call_spans_observed ON play_call_spans(observed_at);
CREATE INDEX IF NOT EXISTS reports_archivable_actions
    ON reports(project_id,workspace,json_extract(payload,'$.action_operation')) WHERE kind='usage';
CREATE INDEX IF NOT EXISTS reports_usage_action_key
    ON reports(project_id,workspace,{action_key_sql()}) WHERE kind='usage';
CREATE TABLE IF NOT EXISTS report_archives (
    id INTEGER PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    month TEXT NOT NULL, expires_at INTEGER NOT NULL, payload BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS report_archives_by_expiry ON report_archives(expires_at);
CREATE TABLE IF NOT EXISTS archived_report_receipts (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, report_id TEXT NOT NULL,
    archive_id INTEGER NOT NULL REFERENCES report_archives(id) ON DELETE CASCADE,
    digest TEXT NOT NULL, received_at INTEGER NOT NULL, PRIMARY KEY (project_id,report_id)
);
CREATE INDEX IF NOT EXISTS archived_receipts_by_archive ON archived_report_receipts(archive_id);
CREATE TABLE IF NOT EXISTS archived_actions (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    workspace TEXT NOT NULL, operation_id TEXT NOT NULL, PRIMARY KEY (project_id,workspace,operation_id)
);
-- archived_actions 保留升级前的去重编号，新归档同时保存操作与已确认发起方。
CREATE TABLE IF NOT EXISTS archived_action_drivers (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, workspace TEXT NOT NULL,
    operation_id TEXT NOT NULL, module TEXT NOT NULL, operation TEXT NOT NULL, source TEXT NOT NULL,
    PRIMARY KEY (project_id,workspace,operation_id,module,operation)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS archived_usage_history (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, module TEXT NOT NULL,
    operation TEXT NOT NULL, source TEXT NOT NULL, entry TEXT NOT NULL,
    count INTEGER NOT NULL, development_calls INTEGER NOT NULL, play_calls INTEGER,
    PRIMARY KEY (project_id,module,operation,source,entry)
);
CREATE TABLE IF NOT EXISTS archived_module_history (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE, module TEXT NOT NULL,
    last_use INTEGER NOT NULL, last_success INTEGER NOT NULL, last_play INTEGER NOT NULL,
    PRIMARY KEY (project_id,module)
);
CREATE TABLE IF NOT EXISTS database_maintenance (
    id INTEGER PRIMARY KEY CHECK(id=1), last_success INTEGER NOT NULL DEFAULT 0,
    lease_until INTEGER NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO database_maintenance(id) VALUES (1);
-- 历史 SDK 运行记录留在原表；维护台仅读取当前支持且未屏蔽项目的证据。
{CURRENT_REPORTS};
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY, issue_id INTEGER NOT NULL REFERENCES issues(id),
    actor TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS history_issue ON history(issue_id, id DESC);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, csrf TEXT NOT NULL,
    expires_at INTEGER NOT NULL, account_version TEXT
);
"""


class Conflict(Exception):
    pass


class SnapshotReferenceError(Exception):
    """引用无法核实，客户端可以去掉引用并沿用原操作编号补报。"""


class EnrollmentLimit(Exception):
    """自动登记的来源达到当前窗口内的容量。"""


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def now():
    return int(time.time())


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def select_list_page(db, query, count_query, bindings, page):
    """在同一份查询快照中读取总数及当前页，末页消失时回到新的末页。"""
    limit, offset = 500, 0
    pagination = None
    if page is not None:
        number, limit = page
        total = db.execute(count_query, bindings).fetchone()[0]
        number = min(number, max(1, (total + limit - 1) // limit))
        offset = (number - 1) * limit
        pagination = {"page": number, "page_size": limit, "total": total}
    rows = db.execute(f"{query} LIMIT :limit OFFSET :offset", bindings | {"limit": limit, "offset": offset})
    return rows, pagination


# 筛选项与实际流水共用取值。缺失版本、Git 名称和操作系统以空串作为可选值。
TIMELINE_FIELDS = {
    "project": "project_id", "module": "module", "source": "source",
    "entry": "CASE WHEN entry='' THEN 'legacy' ELSE entry END", "operation": "operation", "outcome": "outcome",
    "framework": "COALESCE(NULLIF(framework,'unknown'),'')", "unity": "COALESCE(NULLIF(unity,'unknown'),'')",
    "reporter": "COALESCE(git_user_name,'') COLLATE NOCASE", "os": "COALESCE(operating_system,'')",
}
TIMELINE_ENV_FIELDS = ("unity", "reporter", "os")


def usage_filter_conditions(bindings, included, excluded):
    """每个维度的包含和排除选项各用一个参数；相邻条件取交集。"""
    for filters, prefix, operator in ((included, "selected", "IN"), (excluded, "excluded", "NOT IN")):
        for field, values in (filters or {}).items():
            if not values:
                continue
            if field == "module":
                canonical = {MODULE_ALIASES.get(value, value) for value in values}
                values = sorted(canonical | {old for old, new in MODULE_ALIASES.items() if new in canonical})
            binding = f"{prefix}_{field}"
            bindings[binding] = encoded(values)
            yield field, f"{TIMELINE_FIELDS[field]} {operator} (SELECT value FROM json_each(:{binding}))"


def timeline_spans(through, scope, *, recent_only=False):
    """列表和筛选选项读取同一批次时间区间，保留当前浏览的接收截止编号。"""
    ctes = []
    entries = "usage_entries"
    implementations = "implementation_usage"
    implementation_cutoff = ""
    if through is not None:
        # 跨页冻结 Action 的两侧回执；后来到达的 Editor 结果不应改变旧页中的 Codex 记录。
        # 父调用与明细共用已按截止编号筛过的 usage，避免每次归因遍历项目。
        window = "AND r.observed_at>=:since" if recent_only else ""
        ctes.append(f"""received_usage AS (
            SELECT r.* FROM current_reports r JOIN activity_receipts a
            ON a.project_id=r.project_id AND a.report_id=r.id
            WHERE a.id<=:through AND r.kind='usage' {window}
        )""")
        ctes.append("available_usage AS (" + CURRENT_USAGE_SELECT.format(report_source="received_usage") + ")")
        ctes.append("available_entries AS (" + USAGE_ENTRIES_SELECT.format(usage_source="available_usage") + ")")
        entries = "available_entries"
        implementations = "available_implementation"
        if recent_only:
            implementation_source = """(SELECT r.* FROM current_reports r JOIN activity_receipts a
                                       ON a.project_id=r.project_id AND a.report_id=r.id
                                       WHERE a.id<=:through AND r.kind='implementation' AND r.observed_at>=:since)"""
        else:
            implementation_source = "current_reports"
        events = implementation_events_sql(implementation_source, "received_usage")
        ctes.append(implementations + " AS (" + IMPLEMENTATION_USAGE_SELECT.format(implementation_events=events) + ")")
        implementation_cutoff = "WHERE activity_id<=:through OR activity_id IS NULL"
    elif recent_only:
        # 列表只关心当前时间窗；先在原始上报层裁掉更早的记录，避免窗口去重扫描整库。
        usage_source = """(SELECT r.* FROM current_reports r
                           WHERE r.kind='usage' AND r.observed_at>=:since)"""
        implementation_source = """(SELECT r.* FROM current_reports r
                                    WHERE r.kind='implementation' AND r.observed_at>=:since)"""
        ctes.append("window_usage AS (" + CURRENT_USAGE_SELECT.format(report_source=usage_source) + ")")
        ctes.append("window_entries AS (" + USAGE_ENTRIES_SELECT.format(usage_source="window_usage") + ")")
        entries = "window_entries"
        implementations = "available_implementation"
        events = implementation_events_sql(implementation_source, "current_reports")
        ctes.append(implementations + " AS (" + IMPLEMENTATION_USAGE_SELECT.format(implementation_events=events) + ")")
    ctes.append(f"""all_timeline_reports AS (
        SELECT project_id,module,operation,outcome,framework,observed_at,activity_id,source,entry,workspace,
               NULL AS report_id,NULL AS reported_unity,NULL AS play_calls,{USAGE_DEVELOPMENT_CALL} AS development_call
        FROM {entries}
        UNION ALL
        SELECT project_id,module,operation,outcome,framework,observed_at,activity_id,source,entry,workspace,
               report_id,unity,play_calls,development_call FROM {implementations} {implementation_cutoff}
    )""")
    ctes.append("""timeline_reports AS (SELECT * FROM all_timeline_reports AS u
        WHERE NOT EXISTS (SELECT 1 FROM cross_workspaces x
                          WHERE x.project_id=u.project_id AND x.workspace=u.workspace))""")
    ctes.append(f"matching AS (SELECT * FROM timeline_reports WHERE {scope})")
    ctes.append("""spans AS (
        SELECT m.project_id,m.module,m.operation,m.outcome,m.framework,m.activity_id,m.source,m.entry,
               m.workspace,m.report_id,m.reported_unity,m.development_call,m.play_calls,m.observed_at AS batch_observed_at,
               COALESCE(s.observed_at,m.observed_at) AS observed_at,COALESCE(s.first_index,1) AS first_index,
               COALESCE(s.last_index,m.play_calls,1) AS last_index,COALESCE(m.play_calls,1) AS batch_size,
               s.first_index IS NULL AND m.play_calls>1 AS legacy_batch,
               m.operation='editor-module' AND m.entry='play' AND m.play_calls IS NULL AS session_only
        FROM matching m LEFT JOIN play_call_spans s ON s.project_id=m.project_id AND s.report_id=m.report_id
        WHERE COALESCE(s.observed_at,m.observed_at)>=:since
    )""")
    return ctes


def timeline_snapshot(through):
    """旧明细按发生时间匹配快照，跨页排除截止编号之后才收到的快照。"""
    receipt_scope = "" if through is None else """
        AND NOT EXISTS (SELECT 1 FROM activity_receipts receipt WHERE receipt.project_id=candidate.project_id
                        AND receipt.report_id=candidate.id AND receipt.id>:through)
        """
    return USAGE_SNAPSHOT_QUERY.format(receipt_scope=receipt_scope)


def timeline_environment(source, through):
    """仅在需要环境筛选或展示时读取快照正文。"""
    snapshot = timeline_snapshot(through)
    return f"""
        SELECT usage.*,COALESCE(NULLIF(usage.reported_unity,'unknown'),json_extract(s.payload,'$.unity')) AS unity,
               json_extract(s.payload,'$.git_user_name') AS git_user_name,
               json_extract(s.payload,'$.gitlab_username') AS gitlab_username,
               json_extract(s.payload,'$.operating_system') AS operating_system,s.observed_at AS snapshot_at
        FROM {source} AS usage LEFT JOIN reports AS s ON s.rowid=({snapshot})
        """


def filtered_timeline_spans(ctes, through, environment):
    """只有按环境筛选时才在统计及分页前关联每个时间区间的快照。"""
    if not environment:
        return "spans"
    ctes.append("filtered_spans AS (SELECT * FROM (" + timeline_environment("spans", through) +
                ") WHERE " + " AND ".join(environment) + ")")
    return "filtered_spans"


def weighted_usage_ctes(through, scope, environment, *, include_reporter=False, recent_only=False):
    """旧报告按真实时间区间过滤后去重；新日汇总直接贡献已有次数。"""
    ctes = timeline_spans(through, scope, recent_only=recent_only)
    spans = filtered_timeline_spans(ctes, through, environment)
    # 筛选仍按每个时间区间的现场判断。展示只需每组最后一次的快照，避免正文随区间一起排序。
    legacy = ",report_id,workspace AS lookup_workspace,NULL AS snapshot_rowid" if include_reporter else ""
    compact = ",report_id,NULL AS lookup_workspace,snapshot_rowid" if include_reporter else ""
    compact_scope = scope + (" AND " + " AND ".join(environment) if environment else "")
    if through is not None:
        compact_scope += " AND (activity_id IS NULL OR activity_id<=:through)"
    if environment:
        legacy_rows = f"""
        SELECT project_id,module,operation,source,entry,outcome,development_call,workspace,framework,
               MAX(activity_id) AS activity_id,
               SUM(CASE WHEN play_calls IS NOT NULL THEN last_index-first_index+1 END) AS matched_calls,
               MAX(observed_at) AS last_used,session_only AS unmeasured_play,1 AS report_count{legacy}
        FROM {spans} WHERE observed_at<=:until GROUP BY project_id,activity_id,report_id"""
    else:
        # 批次时间是最后一次调用时间。仅按时间截取时在该批索引内求和，无需展开所有调用再排序分组。
        within = """FROM play_call_spans s WHERE s.project_id=m.project_id AND s.report_id=m.report_id
                    AND s.observed_at BETWEEN :since AND :until"""
        legacy_rows = f"""
        SELECT project_id,module,operation,source,entry,outcome,development_call,workspace,framework,
               activity_id,CASE WHEN play_calls>1 THEN
                   COALESCE((SELECT SUM(last_index-first_index+1) {within}),play_calls) ELSE play_calls END AS matched_calls,
               CASE WHEN observed_at<=:until THEN observed_at
                    ELSE (SELECT MAX(s.observed_at) {within}) END AS last_used,
               operation='editor-module' AND entry='play' AND play_calls IS NULL AS unmeasured_play,
               1 AS report_count{legacy}
        FROM matching m WHERE observed_at<=:until OR EXISTS (SELECT 1 {within})"""
    ctes.append(f"""matching_reports AS (
        {legacy_rows}
        UNION ALL
        SELECT project_id,module,operation,source,entry,outcome,development_call,workspace,framework,
               activity_id,play_calls,observed_at,session_only,report_count{compact}
        FROM ({ROLLUP_USAGE}) WHERE day>=:day_since AND observed_at<=:until AND {compact_scope}
    )""")
    return ctes


def timeline_page_items(rows, partial, offset, limit):
    """只展开与本页相交的调用编号。旧版只上报次数的大批也不会逐次遍历。"""
    items = []
    for row in rows:
        record = dict(row)
        first, last = record.pop("first_index"), record.pop("last_index")
        skipped = max(0, offset - (record.pop("end_rank") - record.pop("slots")))
        index = last - skipped
        hidden = partial.get(record["activity_id"], ())
        for seen in sorted((i for i in hidden if first <= i <= last), reverse=True):
            if seen < index:
                break
            index -= 1
        legacy_batch = record.pop("legacy_batch")
        session_only = record.pop("session_only")
        for field in ("workspace", "reported_unity", "report_id", "development_call", "play_calls"):
            record.pop(field)
        while index >= first and len(items) < limit:
            if index not in hidden:
                kind = "session" if session_only else "exact"
                if legacy_batch and index < record["batch_size"]:
                    kind = "batch"
                items.append({**record, "call_index": index, "time_kind": kind,
                              "observed_at": None if kind == "batch" else record["observed_at"]})
            index -= 1
    return items


def issue_report_details(data):
    """从新旧报告保留的归因中读取包版本和可展示的诊断内容。"""
    diagnostic = next((entry for entry in data["evidence"]
                       if entry["source"] in ("unity.compiler", "unity.package-import")), None)
    package = None
    version = None
    error_log = None
    if diagnostic:
        location = data["summary"]
        path = ISSUE_PACKAGE_LOCATION.fullmatch(location)
        if path:
            package = path[1]
            compact_version = ISSUE_PACKAGE_VERSION.fullmatch(diagnostic["detail"])
            version = compact_version[1] if compact_version else data.get("version")
            code = data["code"].split(".", 2)
            error = code[1] if len(code) == 3 and code[0] == "unity" else data["code"]
            actual = data["actual"]
            # 新客户端的 actual 已带编译器编号和原文；旧报告仍用原有格式还原编号。
            text = f"{location}\n{actual}" if "compiler_context" in data else f"{location}\n{error}: {actual}"
            if not compact_version and diagnostic["detail"] != f"{location}。{actual}":
                text += f"\n{diagnostic['detail']}"
            error_log = {"source": diagnostic["source"], "text": text}
    elif data.get("source") == "local-agent" and any(e["source"] == "package.source" for e in data["evidence"]):
        package = next((e["detail"] for e in data["evidence"] if e["source"] == "nova.package"
                        and re.fullmatch(re.escape(FRAMEWORK_PACKAGE) + r"(?:\.[a-z0-9][a-z0-9-]*)+", e["detail"])), None)
        version = data.get("version")
    elif any(entry["source"] == "framework.source" for entry in data["evidence"]):
        package = FRAMEWORK_PACKAGE

    if package == FRAMEWORK_PACKAGE and version in (None, "", "unknown"):
        version = data["framework"]
    known_version = version if version and version != "unknown" and VERSION.fullmatch(version) else None
    return ({"id": package, "version": known_version} if package else None), error_log


def issue_fingerprint(data, package):
    """沿用既有问题归属，区分不同扩展包提交的同名线索。"""
    identity = [data["area"], data["code"]]
    if data["source"] == "local-agent" and package and package["id"] != FRAMEWORK_PACKAGE:
        identity.append(package["id"])
    return digest(encoded(identity))


def package_reaches_fix(package, owner, fixed_version):
    """只比较问题所属包可确认的版本，缺少版本或归属时保留为历史记录。"""
    if not fixed_version or not package or package["id"] != owner:
        return False
    observed = package_version(package["version"])
    fixed = package_version(fixed_version)
    return observed is not None and fixed is not None and observed >= fixed


def report_reaches_fix(payload, owner, fixed_version):
    """SQLite 回查历史上报时，与新上报复用同一份版本证据。"""
    return package_reaches_fix(issue_report_details(json.loads(payload))[0], owner, fixed_version)


def refresh_last_at_fix(db, issue_id):
    """变更修复版本、删除项目上报或迁移旧库后，按剩余记录重新计算最近达标时间。"""
    db.execute("""
        UPDATE issues AS i SET last_at_fix=CASE WHEN fixed_version<>'' AND package_id IS NOT NULL THEN (
            SELECT MAX(r.observed_at) FROM current_reports r WHERE r.issue_id=i.id AND r.kind='issue'
            AND issue_reaches_fix(r.payload,i.package_id,i.fixed_version)
        ) END WHERE i.id=?
        """, (issue_id,))


def refresh_visible_issue_fields(db, issue_ids):
    """让共享问题的时间和包归属只反映当前未屏蔽项目的上报。"""
    for issue_id in set(issue_ids):
        issue = db.execute("SELECT code,package_id,fixed_version,duplicate_of FROM issues WHERE id=?", (issue_id,)).fetchone()
        if issue is None:
            continue
        rows = db.execute("""
            SELECT observed_at,payload FROM current_reports
            WHERE issue_id=? AND kind='issue' ORDER BY observed_at,received_at,rowid
            """, (issue_id,)).fetchall()
        if not rows:
            db.execute("""UPDATE issues SET code='',area='',title='',priority='P2',first_seen=0,last_seen=0,
                package_id=NULL,last_at_fix=NULL WHERE id=?""",
                       (issue_id,))
            continue
        packages = [issue_report_details(json.loads(row["payload"]))[0] for row in rows]
        owner = issue["package_id"] if any(package and package["id"] == issue["package_id"] for package in packages) else None
        if owner is None and issue["duplicate_of"] is None:
            # 合并来源的报告不能替目标问题指定包；只从与目标问题同编号的报告推断。
            owner = next((package["id"] for row, package in zip(rows, packages)
                          if package and json.loads(row["payload"]).get("code") == issue["code"]), None)
        visible_index = next((index for index, row in enumerate(rows)
                              if json.loads(row["payload"]).get("code") == issue["code"]), 0)
        visible_data = json.loads(rows[visible_index]["payload"])
        db.execute("""UPDATE issues SET code=?,area=?,title=?,priority=?,first_seen=?,last_seen=?,package_id=? WHERE id=?""",
                   (visible_data["code"], visible_data["area"], visible_data["title"], visible_data.get("priority", "P2"),
                    min(row["observed_at"] for row in rows), max(row["observed_at"] for row in rows), owner, issue_id))
        refresh_last_at_fix(db, issue_id)


def issue_summary(row):
    """有复发时显示最近一次达标记录的包和时间，其余情况显示最近发生。"""
    issue = dict(row)
    payload = json.loads(issue.pop("latest_payload") or "null")
    issue["package"] = issue_report_details(payload)[0] if payload else None
    issue["recurred"] = bool(issue["recurred"])
    framework = payload.get("framework") if payload else None
    issue["framework_version"] = framework if framework and framework != "unknown" and VERSION.fullmatch(framework) else None
    return issue


def recurrence_receipt(db, issue_id):
    """只跟踪本轮符合复发条件的报告，用接收编号区分同秒发生和迟到的报告。"""
    row = db.execute(f"""
        SELECT MAX(a.id) FROM issues i JOIN current_reports r ON r.issue_id=i.id
        JOIN activity_receipts a ON a.project_id=r.project_id AND a.report_id=r.id
        WHERE i.id=? AND r.kind='issue' AND r.observed_at>i.handled_through AND {ISSUE_FIX_MATCH}
        """, (issue_id,)).fetchone()
    return row[0]


def issue_environments(db, scopes, owner, through, workspace_frameworks):
    """按报错工作区读取最后一次采样。SDK、Kit 只认该快照中的同名包，不能用框架版本代替。"""
    if not owner:
        return {}
    current = {}
    snapshots = db.execute("""
        SELECT r.project_id,r.workspace,r.observed_at,r.received_at,r.payload,c.checked_at
        FROM json_each(?) s JOIN reports r ON r.rowid=(
            SELECT rowid FROM reports WHERE kind='snapshot' AND project_id=json_extract(s.value,'$[0]')
              AND workspace=json_extract(s.value,'$[1]') AND observed_at<=?
            ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1)
        LEFT JOIN snapshot_checks c ON c.project_id=r.project_id AND c.workspace=r.workspace
            AND c.snapshot_id=r.id AND c.heartbeat_at<=?
        """, (encoded(list(scopes)), through, through))
    for project, workspace, at, received, payload, checked in snapshots:
        data = json.loads(payload)
        if owner == FRAMEWORK_PACKAGE:
            version = data.get("editor_framework")
            if version in (None, "", "unknown"):
                version = data.get("framework")
        else:
            versions = {p["version"] for p in data["packages"]
                        if p["id"] == owner and p.get("evidence") != "declared"}
            version = next(iter(versions)) if len(versions) == 1 else None
        if package_version(version):
            current[project, workspace] = (checked or at, received, version, "snapshot", at)
    if owner == FRAMEWORK_PACKAGE and workspace_frameworks:
        for scope, (at, received, version) in workspace_frameworks(scopes, through).items():
            if package_version(version) and (at, received) >= current.get(scope, ())[:2]:
                current[scope] = (at, received, version, "heartbeat", at)
    return current


def workspace_follow_up(item, fixed, review, owner, sampled_at):
    """跟进提示只描述这个工作区，不能修改人工处理结果或替其他工作区确认恢复。"""
    if item["recurrence"]:
        return "recurred" if fixed and not item["recurrence"]["log"] else "new_record"
    current = package_version(item["current_version"])
    if not fixed:
        return "no_fix"
    if not current:
        return "unknown"
    if current < fixed:
        return "upgrade"
    if review and review["state"] == "recovered" and item["reported_version"]:
        # 复验回执只携带 Framework。扩展包还需有复验前已采到该版本的证据。
        if owner == FRAMEWORK_PACKAGE:
            matches = review["verified_version"] == item["current_version"]
        else:
            matches = sampled_at <= review["verified_at"]
        if matches:
            return "recovered"
    return "verify"


def issue_project_rows(db, issue, reports, workflows, through, workspace_frameworks):
    """每个项目一行，保留各工作区的版本分布。最近的旧版补报不能盖掉尚未核对的复发。"""
    owner, fixed = issue["package_id"], package_version(issue["fixed_version"])
    environments = issue_environments(db, reports, owner, through, workspace_frameworks)
    projects = {}
    for scope, item in reports.items():
        latest = item.pop("latest")
        at, _, version, source, sampled_at = environments.get(scope, (None,) * 5)
        review = compilation_review.observation(latest, workflows)
        log = bool(review and review["origin"] in compilation_review.LOGS)
        # 补采时间不能证明换版。真实报错与更早的环境冲突时不沿用旧环境。
        if at and not log and at < latest["observed_at"] and item["reported_version"] != version:
            at = version = source = None
        item.update(current_version=version, current_at=at, source=source, log=log,
                    workspace=scope[1], last_seen=latest["observed_at"],
                    verification=review and review["state"], verified_at=review and review.get("verified_at"))
        item["follow_up"] = workspace_follow_up(item, fixed, review, owner, sampled_at)
        project = projects.setdefault(scope[0], dict(id=scope[0], name=latest["name"], occurrences=0,
                                      last_seen=item["last_seen"], workspaces=[]))
        project["occurrences"] += item["occurrences"]
        project["workspaces"].append(item)
    priority = ("recurred", "new_record", "upgrade", "unknown", "verify", "no_fix", "recovered")
    for project in projects.values():
        states = {w["follow_up"] for w in project["workspaces"]}
        project["follow_up"] = min(states, key=priority.index)
    return sorted(projects.values(), key=lambda p: (priority.index(p["follow_up"]), p["name"], p["id"]))


class Database:
    def __init__(self, path):
        """初始化服务库，并为历史上报补齐列表使用的接收顺序。"""
        self._timeline_cache = OrderedDict()
        self._timeline_lock = Lock()
        self._usage_page_cache = OrderedDict()
        self._usage_page_lock = Lock()
        self._usage_analysis_cache = OrderedDict()
        self._usage_analysis_lock = Lock()
        self._connections = Condition()
        self._active_connections = 0
        self._resetting = False
        self.issue_notifier = None
        self.path = Path(path)
        self.dashboard_instance = secrets.token_hex(8)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in range(22):
                raise ValueError("数据库版本不受支持。")
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA + compact_usage.SCHEMA + studio.SCHEMA)
            if version < 21:
                db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version < 2:
                    db.execute("""
                        UPDATE projects SET team='' WHERE team='自动登记'
                        AND id IN (SELECT project_id FROM automatic_workspaces)
                        """)
                if version < 4:
                    self.migrate_activity(db)
                if version < 5:
                    if not any(column["name"] == "account_version" for column in db.execute("PRAGMA table_info(sessions)")):
                        db.execute("ALTER TABLE sessions ADD COLUMN account_version TEXT")
                if version < 6:
                    db.execute("DROP VIEW IF EXISTS current_usage")
                    db.execute(CURRENT_USAGE)
                if version < 7:
                    for view in ("maintainer_usage", "implementation_usage", "usage_entries"):
                        db.execute(f"DROP VIEW IF EXISTS {view}")
                    db.execute(USAGE_ENTRIES)
                if version < 8:
                    if not any(column["name"] == "project_fields" for column in db.execute("PRAGMA table_info(activity_receipts)")):
                        db.execute("ALTER TABLE activity_receipts ADD COLUMN project_fields TEXT")
                if version < 9:
                    db.execute("DROP VIEW IF EXISTS implementation_usage")
                    db.execute(IMPLEMENTATION_USAGE)
                if version < 10:
                    db.execute("DROP VIEW IF EXISTS maintainer_usage")
                    db.execute(MAINTAINER_USAGE)
                    db.execute("UPDATE archived_usage_history SET development_calls=count WHERE entry='skill'")
                if version < 11:
                    for name, definition in (("current_usage", CURRENT_USAGE), ("usage_entries", USAGE_ENTRIES),
                                             ("implementation_usage", IMPLEMENTATION_USAGE)):
                        db.execute(f"DROP VIEW IF EXISTS {name}")
                        db.execute(definition)
                    # 旧汇总保留能确认的面板和运行时入口，其余 Editor 来源回到未确认。
                    unconfirmed = f"""source='editor' AND NOT (
                        (entry='inspector' AND operation IN {INSPECTOR_OPERATIONS}
                         AND operation GLOB ('editor.' || module || '.export-*'))
                        OR (entry='play' AND operation IN ('editor-module','config-load'))
                        OR (entry='editor-tool' AND operation='plugpals-query'))"""
                    db.execute(f"""
                        INSERT INTO archived_usage_history
                        SELECT project_id,module,operation,'legacy',entry,count,development_calls,play_calls
                        FROM archived_usage_history WHERE {unconfirmed}
                        ON CONFLICT(project_id,module,operation,source,entry) DO UPDATE SET
                            count=count+excluded.count,development_calls=development_calls+excluded.development_calls,
                            play_calls=CASE WHEN play_calls IS NOT NULL OR excluded.play_calls IS NOT NULL
                                THEN COALESCE(play_calls,0)+COALESCE(excluded.play_calls,0) END
                        """)
                    db.execute(f"DELETE FROM archived_usage_history WHERE {unconfirmed}")
                if version < 12:
                    if not any(column["name"] == "handled_through" for column in db.execute("PRAGMA table_info(issues)")):
                        db.execute("ALTER TABLE issues ADD COLUMN handled_through INTEGER")
                    # 旧表每次保存都会记下当时状态。取本轮首次关闭，避免后续备注掩盖新发生。
                    db.execute("""
                        UPDATE issues SET handled_through=(
                            SELECT h.created_at FROM history h WHERE h.issue_id=issues.id
                            AND h.id>COALESCE((SELECT MAX(id) FROM history WHERE issue_id=issues.id
                                              AND status NOT IN ('closed','duplicate')),0)
                            ORDER BY h.id LIMIT 1
                        ) WHERE status='closed' AND duplicate_of IS NULL AND handled_through IS NULL
                        """)
                    db.execute("PRAGMA user_version=12")
                if version < 14:
                    self.migrate_issue_fix_versions(db, restore_notes=version < 13)
                    db.execute("DROP VIEW IF EXISTS maintainer_activity")
                    db.execute(MAINTAINER_ACTIVITY)
                    db.execute("PRAGMA user_version=14")
                if version < 15:
                    # 更换提醒视图即可作用于已保存的 Play，原始上报和接收序号继续可查。
                    for view in ("dashboard_activity", "maintainer_activity"):
                        db.execute(f"DROP VIEW IF EXISTS {view}")
                    db.execute(MAINTAINER_ACTIVITY)
                    db.execute("PRAGMA user_version=15")
                if version < 16:
                    # 既有报告按原格式读取，新增用量直接计入汇总。
                    db.execute("DROP INDEX IF EXISTS reports_build_observed")
                    db.execute("DROP VIEW IF EXISTS dashboard_activity")
                    db.execute("DROP VIEW IF EXISTS implementation_usage")
                    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS usage_group_receipt ON activity_receipts(project_id,project_fields) WHERE kind='usage-group'")
                    db.execute("PRAGMA user_version=16")
                if version < 17:
                    columns = {column["name"] for column in db.execute("PRAGMA table_info(projects)")}
                    if "screened" not in columns:
                        db.execute("ALTER TABLE projects ADD COLUMN screened INTEGER NOT NULL DEFAULT 0 CHECK(screened IN (0,1))")
                    for view in ("dashboard_activity", "maintainer_activity", "maintainer_usage",
                                 "implementation_usage", "usage_entries", "current_usage", "current_reports"):
                        db.execute(f"DROP VIEW IF EXISTS {view}")
                    for trigger in ("dashboard_report_INSERT", "dashboard_report_DELETE",
                                    "dashboard_receipted_implementation"):
                        db.execute(f"DROP TRIGGER IF EXISTS {trigger}")
                    for definition in (CURRENT_REPORTS, CURRENT_USAGE, USAGE_ENTRIES, IMPLEMENTATION_USAGE,
                                       MAINTAINER_USAGE, MAINTAINER_ACTIVITY, DASHBOARD_ACTIVITY):
                        db.execute(definition)
                    db.execute("PRAGMA user_version=17")
            if version < 18:
                # 快照事实的投影表由 SCHEMA 创建；版本号用于后续可判定的兼容迁移。
                db.execute("CREATE INDEX IF NOT EXISTS snapshot_facts_report ON snapshot_facts(project_id, report_id)")
                db.execute("PRAGMA user_version=18")
            db.execute(IMPLEMENTATION_USAGE)
            db.execute(MAINTAINER_USAGE)
            db.execute(DASHBOARD_ACTIVITY)
            self.init_dashboard_clock(db)
            if version < 20:
                identity.migrate(db, MODULE_DEVELOPMENT_CALL)
                db.execute("DROP VIEW IF EXISTS dashboard_activity")
                db.execute(DASHBOARD_ACTIVITY)
                # 仅迁移时纠正旧库的收件时间。此后名册允许移除工作区，重启不能据此回退项目活跃时间。
                db.execute("""WITH activity AS (
                        SELECT project_id,MAX(last_seen) AS latest FROM workspace_facts GROUP BY project_id
                    )
                    UPDATE projects SET last_seen=activity.latest FROM activity
                    WHERE projects.id=activity.project_id AND projects.last_seen IS NOT activity.latest""")
                db.execute("PRAGMA user_version=20")
            if version < 21:
                identity.migrate_aliases(db)
                db.execute("PRAGMA user_version=21")

    @staticmethod
    def init_dashboard_clock(db):
        """与业务写入一起更新变更编号；浏览器轮询只读一行，回滚、会话续期不会制造数据变化。"""
        # 普通入口的心跳仅在主库中转，不能改变自动登记首份报告和未读归属。
        # 兼容已有的 19 版数据库，同一事务替换旧视图及触发器，保留原始计数和阅读进度。
        if db.execute("""SELECT 1 FROM sqlite_master
                WHERE name IN ('current_reports','dashboard_report_INSERT','dashboard_report_DELETE')
                  AND sql NOT LIKE '%heartbeat%' LIMIT 1""").fetchone():
            if not db.in_transaction:
                db.execute("BEGIN IMMEDIATE")
            db.execute("DROP VIEW IF EXISTS current_reports")
            db.execute(CURRENT_REPORTS)
            db.execute("DROP TRIGGER IF EXISTS dashboard_report_INSERT")
            db.execute("DROP TRIGGER IF EXISTS dashboard_report_DELETE")
        db.execute("""CREATE TABLE IF NOT EXISTS dashboard_clock (
            id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL DEFAULT 0,
            projects INTEGER NOT NULL DEFAULT 0, issues INTEGER NOT NULL DEFAULT 0,
            usage INTEGER NOT NULL DEFAULT 0, history_edits INTEGER NOT NULL DEFAULT 0)""")
        db.execute("INSERT OR IGNORE INTO dashboard_clock(id) VALUES(1)")
        for operation, row in (("INSERT", "NEW"), ("DELETE", "OLD")):
            # 删除可以改变旧快照归因及最初登记的提醒。普通追加的流水不改变已冻结的接收范围。
            removed = int(operation == "DELETE")
            # 复验只改变展示，不生成问题未读回执。旧数据库也安装此触发器。
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS dashboard_compilation_{operation}
                AFTER {operation} ON reports
                WHEN {row}.kind='workflow' AND json_extract({row}.payload,'$.source')='editor'
                  AND (json_extract({row}.payload,'$.operation')='editor-compilation'
                       OR json_extract({row}.payload,'$.stage')='upgrade')
                  AND EXISTS (SELECT 1 FROM projects WHERE id={row}.project_id AND screened=0)
                BEGIN UPDATE dashboard_clock SET issues=issues+1 WHERE id=1; END""")
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS dashboard_report_{operation}
                AFTER {operation} ON reports
                WHEN {row}.kind!='heartbeat' AND EXISTS (SELECT 1 FROM projects WHERE id={row}.project_id AND screened=0)
                BEGIN UPDATE dashboard_clock SET revision=revision+1,
                projects=projects+({removed} OR {row}.kind IN ('snapshot','hook_activity')),
                issues=issues+({row}.kind='issue'), usage=usage+({row}.kind IN ('usage','implementation')),
                history_edits=history_edits+({removed} OR {row}.kind='implementation') WHERE id=1; END""")
        # 新实施上报与它的接收编号同事务提交。两次计数相抵，已冻结页面可继续复用；
        # 只有缺少编号的旧式直接写入需要让所有截止范围重新统计。
        db.execute("""CREATE TRIGGER IF NOT EXISTS dashboard_receipted_implementation
            AFTER INSERT ON activity_receipts WHEN NEW.kind IN ('implementation','project-change') AND
                EXISTS (SELECT 1 FROM projects WHERE id=NEW.project_id AND screened=0)
            BEGIN UPDATE dashboard_clock SET history_edits=history_edits-1,
                projects=projects+(NEW.kind='project-change') WHERE id=1; END""")
        for name, table, action, counters in (
            ("project_add", "projects", "INSERT", "projects=projects+1"),
            ("project_edit", "projects", "UPDATE OF name,team", "projects=projects+1"),
            ("project_drop", "projects", "DELETE", "projects=projects+1,history_edits=history_edits+1"),
            ("workspace_add", "automatic_workspaces", "INSERT", "projects=projects+1"),
            ("issue_edit", "issues", "UPDATE OF revision,status,assignee,duplicate_of", "issues=issues+1"),
            ("issue_drop", "issues", "DELETE", "issues=issues+1"),
        ):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS dashboard_{name} AFTER {action} ON {table}
                BEGIN UPDATE dashboard_clock SET revision=revision+1,{counters} WHERE id=1; END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS dashboard_project_screening
            AFTER UPDATE OF screened ON projects WHEN OLD.screened!=NEW.screened
            BEGIN UPDATE dashboard_clock SET revision=revision+1,projects=projects+1,
                issues=issues+1,usage=usage+1,history_edits=history_edits+1 WHERE id=1; END""")

    def dashboard_revision(self, db):
        """读取当前事务对应的维护台数据版本，进程重启后旧客户端缓存自动失效。"""
        return f"{self.dashboard_instance}:{db.execute('SELECT revision FROM dashboard_clock WHERE id=1').fetchone()[0]}"

    def timeline_revision(self, db, through):
        """固定截止编号后复用普通新上报之前的流水，删除、归档或旧实施上报使旧页失效。"""
        if through is None:
            return self.dashboard_revision(db)
        row = db.execute("""SELECT history_edits, COALESCE((SELECT seq FROM sqlite_sequence
                           WHERE name='activity_receipts'),0) FROM dashboard_clock WHERE id=1""").fetchone()
        return f"{self.dashboard_instance}:{row[0]}:{min(through, row[1])}"

    @staticmethod
    def usage_window(db, stamp, days):
        """预先计算的结果也必须在调用移出窗口或未来记录生效时失效。索引只读时间边界。"""
        since = stamp - days * 86400
        return tuple(db.execute(f"""SELECT
            (SELECT MIN(observed_at) FROM reports WHERE kind='usage' AND observed_at>=:since),
            (SELECT MIN(observed_at) FROM reports INDEXED BY reports_usage_modules
             WHERE {MODULE_RECORD} AND observed_at>=:since),
            (SELECT MIN(observed_at) FROM play_call_spans WHERE observed_at>=:since),
            (SELECT MIN(observed_at) FROM reports WHERE kind='usage' AND observed_at>:stamp),
            (SELECT MIN(observed_at) FROM reports INDEXED BY reports_usage_modules
             WHERE {MODULE_RECORD} AND observed_at>:stamp),
            (SELECT MIN(observed_at) FROM play_call_spans WHERE observed_at>:stamp),
            (SELECT MIN(pending_at) FROM usage_rollups WHERE pending_at>:stamp)
        """, {"since": since, "stamp": stamp}).fetchone())

    @staticmethod
    def migrate_activity(db):
        """为历史条目补齐接收编号，后续登记和上报在同一写入事务分配编号。"""
        db.execute("""
            CREATE TABLE IF NOT EXISTS activity_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                report_id TEXT, kind TEXT NOT NULL,
                UNIQUE (project_id, report_id),
                FOREIGN KEY (project_id, report_id) REFERENCES reports(project_id, id) ON DELETE CASCADE
            )
            """)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='project_activity'").fetchone():
            db.execute("""
                INSERT INTO activity_receipts(project_id,report_id,kind)
                SELECT a.project_id,a.report_id,COALESCE(r.kind,'project')
                FROM project_activity a LEFT JOIN reports r ON r.project_id=a.project_id AND r.id=a.report_id
                ORDER BY a.id
                """)
            db.execute("DROP TRIGGER IF EXISTS project_registration_activity")
            db.execute("DROP TRIGGER IF EXISTS project_report_activity")
            db.execute("DROP TABLE project_activity")
        db.execute("""
            WITH events AS (
                SELECT id AS project_id,NULL AS report_id,'project' AS kind,created_at AS received_at,
                       0 AS from_report,rowid AS source_order FROM projects
                UNION ALL
                SELECT project_id,id,kind,received_at,1,rowid FROM reports
                WHERE kind IN ('snapshot','hook_activity')
            )
            INSERT INTO activity_receipts(project_id,report_id,kind)
            SELECT e.project_id,e.report_id,e.kind FROM events e
            WHERE NOT EXISTS (
                SELECT 1 FROM activity_receipts a WHERE a.project_id=e.project_id AND a.report_id IS e.report_id
            )
            ORDER BY e.received_at,e.from_report,e.source_order
            """)
        db.execute("""
            INSERT OR IGNORE INTO activity_receipts(project_id,report_id,kind)
            SELECT project_id,id,kind FROM reports WHERE kind IN ('issue','usage') ORDER BY rowid
            """)
        db.execute("""
            CREATE TRIGGER IF NOT EXISTS activity_registration AFTER INSERT ON projects
            BEGIN
                INSERT INTO activity_receipts(project_id,report_id,kind) VALUES (NEW.id,NULL,'project');
            END
            """)
        db.execute("""
            CREATE TRIGGER IF NOT EXISTS activity_report AFTER INSERT ON reports
            WHEN NEW.kind IN ('issue','usage','snapshot','hook_activity')
            BEGIN
                INSERT INTO activity_receipts(project_id,report_id,kind) VALUES (NEW.project_id,NEW.id,NEW.kind);
            END
            """)
        db.execute("DROP VIEW IF EXISTS current_usage")
        db.execute(CURRENT_USAGE)
        db.execute(USAGE_ENTRIES)

    @staticmethod
    def migrate_issue_fix_versions(db, *, restore_notes):
        """补齐所属包和最近达标时间；首次迁移可从本轮关闭记录的唯一明确备注恢复修复版本。"""
        columns = {row["name"] for row in db.execute("PRAGMA table_info(issues)")}
        for name, kind in (("package_id", "TEXT"), ("last_at_fix", "INTEGER")):
            if name not in columns:
                db.execute(f"ALTER TABLE issues ADD COLUMN {name} {kind}")
        release_note = re.compile(r"已修复\s*[，,]\s*随\s*([A-Za-z0-9.+-]+)\s*发布[。.]?")
        for issue in db.execute("SELECT id,fingerprint,status,fixed_version,duplicate_of,package_id FROM issues").fetchall():
            issue_id = issue["id"]
            if not issue["package_id"]:
                reports = db.execute("""
                    SELECT payload FROM current_reports WHERE issue_id=? AND kind='issue' ORDER BY observed_at,received_at,rowid
                    """, (issue_id,))
                for report in reports:
                    data = json.loads(report["payload"])
                    package, _ = issue_report_details(data)
                    if package and issue_fingerprint(data, package) == issue["fingerprint"]:
                        db.execute("UPDATE issues SET package_id=? WHERE id=?", (package["id"], issue_id))
                        break
            if restore_notes and issue["status"] == "closed" and issue["duplicate_of"] is None and not issue["fixed_version"]:
                notes = db.execute("""
                    SELECT note FROM history WHERE issue_id=:id AND status='closed' AND id>COALESCE((
                        SELECT MAX(id) FROM history WHERE issue_id=:id AND status NOT IN ('closed','duplicate')
                    ),0)
                    """, {"id": issue_id})
                versions = {match[1] for row in notes if (match := release_note.fullmatch(row["note"].strip()))
                            and package_version(match[1]) is not None}
                if len(versions) == 1:
                    db.execute("UPDATE issues SET fixed_version=? WHERE id=?", (versions.pop(), issue_id))
            refresh_last_at_fix(db, issue_id)

    @contextmanager
    def connect(self):
        """等待清理提交后打开新连接；普通上报及查询仍可并行。"""
        with self._connections:
            if not self._connections.wait_for(lambda: not self._resetting, DATABASE_WAIT_SECONDS):
                raise sqlite3.OperationalError("历史记录正在清理，请稍后重试。")
            self._active_connections += 1
        try:
            with self._open(self.path) as db:
                yield db
        finally:
            with self._connections:
                self._active_connections -= 1
                if not self._active_connections:
                    self._connections.notify_all()

    @staticmethod
    @contextmanager
    def _open(path):
        db = sqlite3.connect(path, timeout=DATABASE_WAIT_SECONDS)
        try:
            db.row_factory = sqlite3.Row
            db.create_function("issue_reaches_fix", 3, report_reaches_fix, deterministic=True)
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _retained_database(live, compact):
        """按现有库的实际结构重建，只复制继续接收上报和维护登录所需的数据。"""
        page_size = live.execute("PRAGMA page_size").fetchone()[0]
        compact.execute(f"PRAGMA page_size={page_size}")
        schema = live.execute("""
            SELECT type,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*'
            ORDER BY CASE type WHEN 'table' THEN 1 WHEN 'index' THEN 2 WHEN 'view' THEN 3 ELSE 4 END
            """).fetchall()
        for entry in schema:
            if entry["type"] != "trigger":
                compact.execute(entry["sql"])
        # 先保留登记，再启用登记触发器，避免把旧项目标为新到。清空历史后不再保留最近上报时间。
        for table, cols in (("teams", "id,name"),
                            ("identity_sync", "id,heartbeat_id"),
                            ("projects", "id,name,team,token_hash,created_at,last_seen,screened,team_id"),
                            ("project_settings", "project_id,field,value,previous_value,observed_at"),
                            ("automatic_workspaces", "workspace,project_id,token_hash"),
                            ("issue_sequence", "singleton,last_id"),
                            ("database_maintenance", "id,last_success"),
                            ("sqlite_sequence", "name,seq")):
            placeholders = ",".join("?" for _ in cols.split(","))
            if table == "projects":
                rows = live.execute("SELECT id,name,team,token_hash,created_at,NULL,screened,team_id FROM projects")
            else:
                rows = live.execute(f"SELECT {cols} FROM {table}")
            compact.executemany(f"INSERT INTO {table}({cols}) VALUES ({placeholders})", rows)
        # 清理历史时保留人工名册与绑定，不恢复历史样本、推导或旧心跳。
        compact.executemany("""INSERT INTO members(id,reporter,alias,team_id,role,source,updated_by,updated_at)
                               VALUES(?,?,?,?,?,?,?,?)""", live.execute("""
            SELECT id,reporter,alias,CASE WHEN source='manual' THEN team_id END,role,
                   CASE WHEN source='manual' THEN source ELSE 'unclaimed' END,updated_by,updated_at FROM members
            WHERE source='manual' OR alias!='' OR id IN (SELECT manual_member_id FROM workspace_facts)"""))
        compact.executemany("""INSERT INTO workspace_facts(project_id,workspace,manual_member_id,binding_paused,updated_by,updated_at)
                               VALUES(?,?,?,?,?,?)""", live.execute("""
            SELECT project_id,workspace,manual_member_id,binding_paused,updated_by,updated_at FROM workspace_facts w
            WHERE manual_member_id IS NOT NULL OR binding_paused=1 OR EXISTS (
                SELECT 1 FROM automatic_workspaces a WHERE a.project_id=w.project_id AND a.workspace=w.workspace)"""))
        compact.executemany("INSERT INTO sessions(token_hash,username,csrf,expires_at,account_version) VALUES (?,?,?,?,?)",
                            live.execute("""SELECT token_hash,username,csrf,expires_at,account_version FROM sessions
                                 WHERE expires_at>? OR (expires_at=0 AND account_version IS NOT NULL)""", (now(),)))
        compact.execute("INSERT INTO dashboard_clock(id,revision,projects,issues,usage,history_edits) VALUES (?,?,?,?,?,?)",
                        tuple(live.execute("""SELECT id,revision+1,projects+1,issues+1,usage+1,history_edits+1
                                              FROM dashboard_clock WHERE id=1""").fetchone()))
        for entry in schema:
            if entry["type"] == "trigger":
                compact.execute(entry["sql"])
        version = live.execute("PRAGMA user_version").fetchone()[0]
        compact.execute(f"PRAGMA user_version={version}")
        compact.commit()

    def reset_history(self):
        """原子清空所有项目历史。仅最终回收文件空间失败时返回已提交的警告。"""
        with self._connections:
            if self._resetting:
                raise Conflict("历史记录正在清理，请稍后重试。")
            self._resetting = True
        try:
            with self._connections:
                if not self._connections.wait_for(lambda: self._active_connections == 0, DATABASE_WAIT_SECONDS):
                    raise Conflict("还有查询或上报正在使用数据库，请稍后重试清理。")
            with self._open(self.path) as live, self._open(":memory:") as compact:
                # SQLite 独占模式在 COMMIT 后仍持锁，其他进程也不能在复制凭据与写回之间插入记录。
                live.execute("PRAGMA locking_mode=EXCLUSIVE")
                live.execute("BEGIN EXCLUSIVE")
                if live.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
                    raise Conflict("数据库未使用 WAL 模式，请重启服务后重试清理。")
                self._retained_database(live, compact)
                live.commit()
                # WAL 只写入保留内容所占的页面。进程中断由 SQLite 恢复整笔事务。
                compact.backup(live)
                self.dashboard_instance = secrets.token_hex(8)
                with self._timeline_lock:
                    self._timeline_cache.clear()
                try:
                    busy = live.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
                except sqlite3.Error as exc:
                    return f"历史记录已清空，SQLite 归还文件空间失败（{exc}），请释放可用空间后重试。"
                if busy:
                    return "历史记录已清空，数据库正忙，归还文件空间需要稍后重试。"
        except sqlite3.OperationalError as exc:
            if str(exc) in ("database is locked", "database table is locked"):
                raise Conflict("其他数据库连接正在查询或写入，请稍后重试清理。") from exc
            if str(exc) == "database or disk is full":
                raise Conflict("数据库磁盘没有足够空间写入清理事务，请先释放少量空间后重试。") from exc
            if str(exc) == "disk I/O error":
                raise Conflict("数据库文件读写失败，请检查服务磁盘的可用空间和读写状态后重试。") from exc
            raise
        finally:
            with self._connections:
                self._resetting = False
                self._connections.notify_all()

    def register(self, project_id, name, team):
        token = secrets.token_urlsafe(36)
        try:
            with self.connect() as db:
                db.execute("INSERT INTO projects(id,name,team,token_hash,created_at,last_seen,team_id) VALUES (?, ?, ?, ?, ?, NULL, ?)",
                           (project_id, name, team, digest(token), now(), identity.team_id(db, team)))
        except sqlite3.IntegrityError as exc:
            raise Conflict("该项目标识已存在。") from exc
        return token

    def rotate(self, project_id):
        token = secrets.token_urlsafe(36)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("UPDATE projects SET token_hash=? WHERE id=? AND screened=0", (digest(token), project_id))
            if not changed.rowcount:
                return None
        return token

    def update_team(self, project_id, team, previous):
        """更新维护者填写的团队。相同结果可以重试，过期编辑需要重新读取。"""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project_id,)).fetchone():
                return None
            updated = db.execute("UPDATE projects SET team=?,team_id=? WHERE id=? AND screened=0 AND team IN (?,?)",
                                 (team, identity.team_id(db, team), project_id, previous, team))
            if updated.rowcount:
                identity.infer(db)
                if db.execute("SELECT 1 FROM workspace_identity WHERE project_id=? AND resolved_id IS NOT NULL LIMIT 1",
                              (project_id,)).fetchone():
                    identity.invalidate(db)
                return {"id": project_id, "team": team}
            raise Conflict("团队已被更新，请重新打开后再修改。")

    def set_project_screening(self, project_id, screened, previous):
        """切换维护台屏蔽状态，并重算受影响问题的可见统计。"""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT screened FROM projects WHERE id=?", (project_id,)).fetchone()
            if row is None:
                return None
            current = bool(row["screened"])
            if current == screened:
                return {"id": project_id, "screened": screened}
            if current != previous:
                raise Conflict("项目屏蔽状态已被更新，请刷新后重试。")
            affected = [item[0] for item in db.execute(
                "SELECT DISTINCT issue_id FROM reports WHERE project_id=? AND issue_id IS NOT NULL", (project_id,))]
            db.execute("UPDATE projects SET screened=? WHERE id=?", (int(screened), project_id))
            refresh_visible_issue_fields(db, affected)
            identity.infer(db)
            return {"id": project_id, "screened": screened}

    def project_visible(self, project_id):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project_id,)).fetchone() is not None

    def delete_project(self, project_id, *, expected_screened=False, revoke_tokens=None, expected_revision=None):
        """在同一写事务中核对屏蔽状态、删除项目及其上报，并重算共享问题。"""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT screened,name,team,created_at FROM projects WHERE id=?", (project_id,)).fetchone()
            if row is None:
                return False
            if bool(row["screened"]) != expected_screened:
                raise Conflict("项目屏蔽状态已被更新，请刷新后重试。")
            if expected_revision is not None and expected_revision != identity.revision(
                    project_id, row["name"], row["team"], row["created_at"]):
                raise Conflict("项目登记或归属已变化，请刷新后重新核对。")
            affected = db.execute("SELECT DISTINCT issue_id FROM reports WHERE project_id=? AND issue_id IS NOT NULL",
                                  (project_id,)).fetchall()
            db.execute("DELETE FROM reports WHERE project_id=?", (project_id,))
            db.execute("DELETE FROM automatic_workspaces WHERE project_id=?", (project_id,))
            deleted = db.execute("DELETE FROM projects WHERE id=?", (project_id,)).rowcount
            for (issue_id,) in affected:
                if db.execute("SELECT 1 FROM reports WHERE issue_id=? LIMIT 1", (issue_id,)).fetchone() is None:
                    self._delete_issue_records(db, [issue_id])
                else:
                    refresh_visible_issue_fields(db, [issue_id])
            identity.infer(db)
            # 主库提交后同一标识即可重新登记，先撤销监控库中的旧项目凭据。
            if deleted and revoke_tokens is not None:
                revoke_tokens(project_id)
            return bool(deleted)

    def authorize_project(self, project_id, token):
        with self.connect() as db:
            row = db.execute("SELECT token_hash FROM projects WHERE id=?", (project_id,)).fetchone()
        return row is not None and hmac.compare_digest(row["token_hash"], digest(token))

    def start_session(self, user, account_version):
        """旧会话按原期限清理，新会话通过登录时的账号版本验证。"""
        token, csrf = secrets.token_urlsafe(36), secrets.token_urlsafe(24)
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE expires_at>0 AND expires_at<=?", (now(),))
            db.execute("DELETE FROM sessions WHERE username=? AND account_version<>?", (user, account_version))
            db.execute("INSERT INTO sessions(token_hash,username,csrf,expires_at,account_version) VALUES (?,?,?,0,?)",
                       (digest(token), user, csrf, account_version))
        return token, csrf

    def session(self, token):
        with self.connect() as db:
            row = db.execute("""
                SELECT username,csrf,account_version FROM sessions WHERE token_hash=?
                AND (expires_at>? OR (expires_at=0 AND account_version IS NOT NULL))
                """, (digest(token), now())).fetchone()
        return dict(row) if row is not None else None

    def end_session(self, token):
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(token),))

    @staticmethod
    def authorize_workspace(db, project_id, workspace, token, name, allow_registration):
        """在接收事务内登记工作区，后续请求只接收该工作区自己的凭据。"""
        credential = db.execute("SELECT project_id, token_hash FROM automatic_workspaces WHERE workspace=?",
                                (workspace,)).fetchone()
        token_hash = digest(token)
        if credential is not None:
            if credential["project_id"] != project_id or not hmac.compare_digest(credential["token_hash"], token_hash):
                raise PermissionError()
            return
        project = db.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
        if project is not None and db.execute("SELECT 1 FROM automatic_workspaces WHERE project_id=? LIMIT 1",
                                             (project_id,)).fetchone() is None:
            raise Conflict("此项目标识已用于维护端登记。")
        if not allow_registration():
            raise EnrollmentLimit()
        if project is None:
            db.execute("INSERT INTO projects(id,name,team,token_hash,created_at,last_seen) VALUES (?, ?, ?, ?, ?, NULL)",
                       (project_id, name, "", "", now()))
        db.execute("INSERT INTO automatic_workspaces VALUES (?, ?, ?)", (workspace, project_id, token_hash))
        db.execute("INSERT OR IGNORE INTO workspace_facts(project_id,workspace) VALUES(?,?)", (project_id, workspace))

    def authorize_heartbeat(self, project_id, workspace, token, name, allow_registration, *, event=None):
        """心跳可能先于普通上报抵达，按相同事务规则绑定凭据，不写入报告表。"""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.authorize_workspace(db, project_id, workspace, token, name, allow_registration)
            if event is not None:
                if event["kind"] != "heartbeat" or event["workspace"] != workspace:
                    raise PermissionError()
                self.check_snapshot_reference(db, project_id, event)

    @staticmethod
    def check_snapshot_reference(db, project_id, event):
        """鉴权后按发生时间核实引用，不能把后续快照关联到较早发生的操作。"""
        data = event["data"]
        snapshot_id = data.get("environment_snapshot_id")
        if not snapshot_id:
            return
        workspace = event["workspace"]
        observed = event["observed_at"]
        checked = data.get("environment_checked_at", observed)
        # 与使用汇总的快照归属顺序相同，延迟上报不能将旧工作区环境关联到后续操作。
        row = db.execute("""
            SELECT id, COALESCE(NULLIF(NULLIF(json_extract(payload,'$.editor_framework'),''),'unknown'),
                                json_extract(payload,'$.framework')) AS framework, json_extract(payload,'$.unity') AS unity
            FROM reports WHERE project_id=? AND workspace=? AND kind='snapshot' AND observed_at<=?
            ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1
            """, (project_id, workspace, checked)).fetchone()
        if (not row or row["id"] != snapshot_id or row["framework"] != data["framework"]
                or row["unity"] != data["unity"] or checked > observed or observed > now()):
            raise SnapshotReferenceError("引用的环境快照无法核实，请重新检查环境。")

    def confirm_snapshot_check(self, project_id, event):
        """独立心跳通过引用校验且首次写入监控库后，才将明确给出的复查时间记入主库。"""
        if "environment_checked_at" in event["data"] or "mcp_keepalive" in event["data"]:
            with self.connect() as db:
                self._save_snapshot_check(db, project_id, event)

    @staticmethod
    def _save_snapshot_check(db, project_id, event):
        """复查记录与原快照分开保存，防止迟到心跳回退检查时间或复活清理过的快照。"""
        data = event["data"]
        if "mcp_keepalive" in data:
            bridge = data["mcp_keepalive"]
            # 只续期同一工作区最近一条已知在线状态。保活先于原记录到达时不推断连接。
            db.execute("""
                INSERT INTO mcp_keepalive(project_id,workspace,report_id,observed_at)
                SELECT project_id,workspace,id,:at FROM (
                    SELECT project_id,workspace,id,observed_at,payload FROM reports
                    WHERE project_id=:project AND workspace=:workspace AND kind='implementation'
                      AND json_extract(payload,'$.stage')='unity-mcp-connection'
                    ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1
                ) WHERE id=:id AND observed_at<=:at AND :at<=:now
                    AND json_extract(payload,'$.state') IN ('connected','listening')
                    AND json_extract(payload,'$.framework')=:framework AND json_extract(payload,'$.unity')=:unity
                ON CONFLICT(project_id,workspace) DO UPDATE SET
                    report_id=excluded.report_id, observed_at=excluded.observed_at
                WHERE excluded.report_id!=mcp_keepalive.report_id OR excluded.observed_at>mcp_keepalive.observed_at
                """, {"project": project_id, "workspace": event["workspace"], "at": bridge["observed_at"],
                      "id": bridge["report_id"], "framework": data["framework"], "unity": data["unity"], "now": now()})
        if "environment_checked_at" not in data:
            return
        db.execute("""
            INSERT INTO snapshot_checks(project_id,workspace,snapshot_id,checked_at,heartbeat_at)
            SELECT r.project_id,r.workspace,r.id,:checked,:observed FROM reports r
            JOIN workspace_facts w ON w.project_id=r.project_id AND w.workspace=r.workspace
            WHERE r.project_id=:project AND r.workspace=:workspace AND r.id=:snapshot AND r.kind='snapshot'
                AND COALESCE(w.last_heartbeat,0)<=:observed
            ON CONFLICT(project_id,workspace) DO UPDATE SET snapshot_id=excluded.snapshot_id,
                checked_at=excluded.checked_at,heartbeat_at=excluded.heartbeat_at
            WHERE excluded.checked_at>=snapshot_checks.checked_at AND excluded.heartbeat_at>=snapshot_checks.heartbeat_at
            """, {"project": project_id, "workspace": event["workspace"], "snapshot": data["environment_snapshot_id"],
                  "checked": data["environment_checked_at"], "observed": event["observed_at"]})
        if "snapshot_activity" in data:
            # 只保存当前复查对应的最新活动。历史快照、采集时间和原始回执始终不变。
            db.execute("""
                INSERT INTO snapshot_activity(project_id,workspace,snapshot_id,observed_at,payload)
                SELECT project_id,workspace,snapshot_id,checked_at,:payload FROM snapshot_checks
                WHERE project_id=:project AND workspace=:workspace AND snapshot_id=:snapshot
                  AND checked_at=:checked AND heartbeat_at=:observed
                ON CONFLICT(project_id,workspace) DO UPDATE SET snapshot_id=excluded.snapshot_id,
                    observed_at=excluded.observed_at,payload=excluded.payload
                WHERE excluded.observed_at>=snapshot_activity.observed_at
                """, {"project": project_id, "workspace": event["workspace"], "snapshot": data["environment_snapshot_id"],
                      "checked": data["environment_checked_at"], "observed": event["observed_at"],
                      "payload": encoded(data["snapshot_activity"])})

    def acknowledge_heartbeats(self, receipts):
        """普通入口的心跳已写入监控库后，原子地用限期去重回执替换对应正文。"""
        if not receipts:
            return
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for project_id, report_id, signature in receipts:
                binary_id = compact_usage.receipt_id(report_id)
                row = db.execute("SELECT kind,digest,received_at,observed_at FROM reports WHERE project_id=? AND id=?",
                                 (project_id, report_id)).fetchone()
                if row is None:
                    # 上次主库已提交、监控库尚未清除待确认项时，重试无需再次写入。
                    saved = db.execute("""SELECT lower(hex(digest)) FROM usage_rollup_receipts
                                          WHERE project_id=? AND report_id=?""", (project_id, binary_id)).fetchone()
                    if saved and saved[0] != signature:
                        raise Conflict("待确认的心跳与已有回执不一致。")
                    continue
                if row["kind"] != "heartbeat" or row["digest"] != signature:
                    raise Conflict("待确认的心跳与原报告不一致。")
                db.execute("INSERT INTO usage_rollup_receipts VALUES(?,?,?,?,?)",
                           (project_id, binary_id, bytes.fromhex(signature), row["received_at"], row["observed_at"]))
                db.execute("DELETE FROM reports WHERE project_id=? AND id=?", (project_id, report_id))

    def ingest(self, project_id, event, token, *, automatic_name=None, allow_registration=None, issue_actor=None):
        """接受与凭据绑定的上报，同一项目的同一记录重复提交时复用回执。"""
        stamp = now()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if issue_actor is not None:
                # 远程补录必须绑定已有工作区，并把登记人写入同一事务的处理历史。
                if not issue_actor or event["kind"] != "issue" or event["data"]["source"] != "maintainer":
                    raise PermissionError()
                if not db.execute("""SELECT 1 FROM workspace_facts w JOIN projects p ON p.id=w.project_id
                                     WHERE p.screened=0 AND p.id=? AND w.workspace=?""",
                                  (project_id, event["workspace"])).fetchone():
                    return None
            elif event["kind"] == "studio_usage":
                # 制作观测没有项目名称和自动登记权限，必须先由原上报或心跳完成工作区绑定。
                bound = db.execute("SELECT token_hash FROM automatic_workspaces WHERE project_id=? AND workspace=?",
                                   (project_id, event["workspace"])).fetchone()
                if bound is None or not hmac.compare_digest(bound["token_hash"], digest(token)):
                    raise PermissionError()
            elif automatic_name is None:
                auth = db.execute("SELECT token_hash FROM projects WHERE id=?", (project_id,)).fetchone()
                if auth is None or not hmac.compare_digest(auth["token_hash"], digest(token)):
                    raise PermissionError()
            else:
                self.authorize_workspace(db, project_id, event["workspace"], token, automatic_name, allow_registration)
            return self._write_event(db, project_id, event, stamp, issue_actor=issue_actor)

    def ingest_automatic_batch(self, project_id, events, token, automatic_name, allow_registration):
        """一次事务只授权一个工作区，按来序写入已校验的批次并取回每条原有的问题编号。"""
        stamp = now()
        created = False
        issue_ids = []
        workspace = events[0]["workspace"]
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.authorize_workspace(db, project_id, workspace, token, automatic_name, allow_registration)
            for event in events:
                if event["workspace"] != workspace:
                    raise PermissionError()
                added, issue_id, _ = self._write_event(db, project_id, event, stamp)
                if event["kind"] == "issue" and not issue_id:
                    raise Conflict("编译问题缺少可复用的回执。")
                issue_ids.append(issue_id)
                created |= added
        return created, issue_ids

    def _write_event(self, db, project_id, event, stamp, *, issue_actor=None):
        """仅供已鉴权的写事务使用。批次、单报和旧快照中的 Play 调用共用同一份回执。"""
        play = event["kind"] == "implementation" and event["data"]["stage"] == "editor-module"
        canonical = event
        if play and "environment_snapshot_id" in event["data"]:
            # 快照引用只辅助核验，不改变调用身份。旧端重试可能改用不带引用的单报。
            canonical = dict(event, data={k: v for k, v in event["data"].items() if k != "environment_snapshot_id"})
        payload_hash = digest(encoded(canonical))
        visible_project = db.execute("SELECT screened=0 FROM projects WHERE id=?", (project_id,)).fetchone()[0]
        if retired_feedback(event["kind"], event["data"]):
            return (False, None, stamp)
        existing = db.execute("""
            SELECT digest,issue_id,received_at,workspace,observed_at FROM reports WHERE project_id=:project AND id=:id
            UNION ALL
            SELECT digest,NULL,received_at,NULL,NULL FROM archived_report_receipts WHERE project_id=:project AND report_id=:id
            UNION ALL
            SELECT lower(hex(digest)),NULL,received_at,NULL,NULL FROM usage_rollup_receipts WHERE project_id=:project AND report_id=:binary_id
            LIMIT 1
            """, {"project": project_id, "id": event["id"], "binary_id": compact_usage.receipt_id(event["id"])}).fetchone()
        if existing is not None:
            if existing["digest"] != payload_hash:
                # 旧版快照投影只对正文求摘要，旧独立上报则把快照引用一起纳入摘要。
                legacy_fact = (play and existing["digest"] == digest(encoded(canonical["data"]))
                               and (existing["workspace"] is None or
                                    (existing["workspace"], existing["observed_at"]) ==
                                    (event["workspace"], event["observed_at"])))
                legacy_reference = canonical is not event and existing["digest"] == digest(encoded(event))
                if not (legacy_fact or legacy_reference):
                    raise Conflict("同一个记录标识已经关联到不同内容。")
            return (False, existing["issue_id"], existing["received_at"])
        if event["kind"] == "studio_usage":
            created = studio.record(db, project_id, event, payload_hash, stamp)
            if created:
                identity.observe(db, project_id, event["workspace"], event["observed_at"])
            if created and visible_project:
                db.execute("UPDATE dashboard_clock SET revision=revision+1 WHERE id=1")
            return created, None, stamp
        if event["kind"] == "issue":
            validate_issue_attribution(event["data"])
        historical_detail = (event["kind"] in ("task", "workflow", "heartbeat")
                             or compact_usage.applies(event["kind"], event["data"]))
        if historical_detail and event["observed_at"] < stamp - ARCHIVE_REPORT_DAYS * 86400:
            return (False, None, stamp)
        if event["kind"] in ("heartbeat", "implementation"):
            self.check_snapshot_reference(db, project_id, event)
            if event["kind"] == "heartbeat" and ("environment_checked_at" in event["data"] or "mcp_keepalive" in event["data"]):
                self._save_snapshot_check(db, project_id, event)
        # 时钟快的客户端可能发来未来心跳，由监控库到达发生时间后再同步身份。
        if event["kind"] != "heartbeat" or event["observed_at"] <= stamp:
            identity.observe(db, project_id, event["workspace"], event["observed_at"],
                             kind=event["kind"], data=event["data"])
        if compact_usage.record_usage(db, project_id, event, payload_hash, stamp):
            if visible_project:
                db.execute("UPDATE dashboard_clock SET revision=revision+1,usage=usage+1,history_edits=history_edits+1 WHERE id=1")
            return True, None, stamp
        issue_id = self.attach_issue(db, event, notifier=self.issue_notifier) if event["kind"] == "issue" else None
        data = event["data"]
        if event["kind"] == "heartbeat" and event["observed_at"] > stamp:
            # 只标记新版尚未确认身份的未来样本。旧版时钟超前时已记过身份，不可重复累计。
            data = dict(data, __identity_deferred=True)
        # 已归档的执行遇到迟到回执时只补足其历史发起方，保持一个操作身份。
        if event["kind"] == "usage" and data.get("action_operation"):
            driver = data.get("driver") or ("codex" if data.get("source") == "codex" else None)
            if driver in ("editor", "codex"):
                db.execute("""
                    UPDATE archived_action_drivers SET source=:driver WHERE project_id=:project
                    AND workspace=:workspace AND operation_id=:operation_id AND module=:module AND operation=:operation
                    AND (source='legacy' OR (source='editor' AND :driver='codex'))
                    """, {"project": project_id, "workspace": event["workspace"], "operation_id": data["action_operation"],
                          "module": data["module"], "operation": data["operation"], "driver": driver})
        project_fields = []
        if event["kind"] == "implementation":
            data = {key: value for key, value in data.items() if key not in ("attempt", "sequence", "milliseconds")}
            project_fields = self.implementation_project_changes(db, project_id, event, data)
        db.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (project_id, event["id"], event["workspace"], event["kind"],
                    payload_hash, encoded(data), event["observed_at"], stamp, issue_id))
        if issue_id is not None:
            refresh_visible_issue_fields(db, [issue_id])
            if issue_actor is not None:
                db.execute("""INSERT INTO history(issue_id,actor,status,note,created_at)
                              SELECT id,?,status,?,? FROM issues WHERE id=?""",
                           (issue_actor, ISSUE_REGISTRATION_PREFIX + event["id"], stamp, issue_id))
        compact_usage.refresh_legacy_action(db, project_id, event)
        if event["kind"] == "snapshot":
            self.project_snapshot_facts(db, project_id, event, stamp)
        if event["kind"] == "implementation" and "environment_snapshot_id" in data:
            db.execute("INSERT INTO snapshot_facts VALUES (?,?,?,?)",
                       (project_id, data["environment_snapshot_id"], event["id"], event["id"]))
        if event["kind"] == "implementation" and "call_times" in data:
            first = 1
            for call_time, same_second in groupby(data["call_times"]):
                last = first + sum(1 for _ in same_second) - 1
                db.execute("INSERT INTO play_call_spans VALUES (?,?,?,?,?)",
                           (project_id, event["id"], first, last, call_time))
                first = last + 1
        if project_fields:
            db.execute("""
                INSERT INTO activity_receipts(project_id,report_id,kind,project_fields) VALUES (?,?,'project-change',?)
                """, (project_id, event["id"], encoded(project_fields)))
        elif event["kind"] == "implementation":
            db.execute("""
                INSERT INTO activity_receipts(project_id,report_id,kind)
                SELECT project_id,report_id,'implementation' FROM implementation_usage
                WHERE project_id=? AND report_id=?
                """, (project_id, event["id"]))
        return (True, issue_id, stamp)

    @staticmethod
    def implementation_project_changes(db, project_id, event, data):
        """项目提醒只跟随实施配置、连接状态和构建结果的实际变化。"""
        stage = data["stage"]
        if stage == "player-build":
            if data["platform"] not in ("Android", "iOS", "WebGL") or data["build_kind"] == "scripts":
                return []
            development = str(data["development"]).lower()
            batch_mode = str(bool(data.get("batch_mode"))).lower()
            key = f"build:{data['platform']}:{data['build_kind']}:{development}:{batch_mode}"
            return [key]
        if stage not in ("workspace", "unity-mcp-connection"):
            return []

        previous = db.execute("""
            SELECT observed_at,payload FROM reports WHERE project_id=? AND workspace=? AND kind='implementation'
              AND json_extract(payload,'$.stage')=?
            ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1
            """, (project_id, event["workspace"], stage)).fetchone()
        if previous is not None and previous["observed_at"] > event["observed_at"]:
            return []
        before = json.loads(previous["payload"]) if previous is not None else {}
        if stage == "unity-mcp-connection":
            return ["unity-mcp"] if before.get("state") != data["state"] else []

        return [tool for tool, state in data["tools"].items() if before.get("tools", {}).get(tool) != state]

    def project_snapshot_facts(self, db, project_id, event, stamp):
        """Play 批次直接累计，其他工程状态和操作沿用原有的实施明细。"""
        data = event["data"]
        if data.get("schema") != 2:
            return
        snapshot_id = event["id"]
        implementation = data.get("implementation")
        if isinstance(implementation, dict):
            payload = dict(implementation)
            payload.setdefault("stage", "workspace")
            payload.setdefault("framework", data.get("framework"))
            payload.setdefault("unity", data.get("unity"))
            self.store_projected_implementation(
                db, project_id, digest(f"snapshot-workspace:{snapshot_id}")[:32], event["workspace"],
                payload, event["observed_at"], stamp, snapshot_id, "workspace")
        facts = data.get("facts") or []
        for fact in sorted(facts, key=lambda item: (item.get("observed_at", 0), item["id"])):
            payload = {name: value for name, value in fact.items() if name not in ("id", "observed_at")}
            payload.setdefault("framework", data.get("framework"))
            payload.setdefault("unity", data.get("unity"))
            self.store_projected_implementation(
                db, project_id, fact["id"], event["workspace"], payload,
                fact.get("observed_at", event["observed_at"]), stamp, snapshot_id, fact["id"])

    def store_projected_implementation(self, db, project_id, report_id, workspace, data, observed_at, received_at,
                                       snapshot_id, fact_id):
        """Play 原文已在快照中保存，避免再次存储调用数组和逐秒跨度。"""
        if data["stage"] == "editor-module":
            play = {"version": 1, "workspace": workspace, "id": report_id,
                    "observed_at": observed_at, "kind": "implementation", "data": data}
            self._write_event(db, project_id, play, received_at)
            db.execute("INSERT OR IGNORE INTO snapshot_facts VALUES (?,?,?,?)",
                       (project_id, snapshot_id, fact_id, snapshot_id))
            return
        payload = {name: value for name, value in data.items() if name not in ("attempt", "sequence", "milliseconds")}
        payload_hash = digest(encoded(payload))
        existing = db.execute("SELECT digest FROM reports WHERE project_id=? AND id=?", (project_id, report_id)).fetchone()
        if existing is not None and existing["digest"] != payload_hash:
            raise Conflict("同一个事实编号已经关联到不同内容。")
        if existing is None:
            if db.execute("SELECT 1 FROM usage_rollup_receipts WHERE project_id=? AND report_id=?",
                          (project_id, compact_usage.receipt_id(report_id))).fetchone():
                raise Conflict("该事实编号已用于汇总记录。")
            project_fields = Database.implementation_project_changes(
                db, project_id, {"workspace": workspace, "observed_at": observed_at}, payload)
            db.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (project_id, report_id, workspace, "implementation", payload_hash, encoded(payload),
                        observed_at, received_at, None))
            if project_fields:
                db.execute("""
                    INSERT INTO activity_receipts(project_id,report_id,kind,project_fields) VALUES (?,?,'project-change',?)
                    """, (project_id, report_id, encoded(project_fields)))
            else:
                db.execute("""
                    INSERT INTO activity_receipts(project_id,report_id,kind)
                    SELECT project_id,report_id,'implementation' FROM implementation_usage
                    WHERE project_id=? AND report_id=?
                    """, (project_id, report_id))
        db.execute("INSERT OR IGNORE INTO snapshot_facts(project_id,snapshot_id,fact_id,report_id) VALUES (?,?,?,?)",
                   (project_id, snapshot_id, fact_id, report_id))

    @staticmethod
    def attach_issue(db, event, *, notifier=None):
        """按稳定归属累计全部发生，另记所属包达到修复版本的最近时间。"""
        item = event["data"]
        timestamp = event["observed_at"]
        package, _ = issue_report_details(item)
        package_id = package["id"] if package else None
        fingerprint = issue_fingerprint(item, package)
        row = db.execute("""
            SELECT target.id,target.package_id,target.fixed_version,i.duplicate_of FROM issues i
            JOIN issues target ON target.id=COALESCE(i.duplicate_of,i.id) WHERE i.fingerprint=?
            """, (fingerprint,)).fetchone()
        if row is None:
            # 已删除的问题编号不能重新指向不同的问题。旧数据库从当前最大编号继续分配。
            db.execute("UPDATE issue_sequence SET last_id=MAX(last_id,(SELECT COALESCE(MAX(id),0) FROM issues))+1")
            result = db.execute(
                """INSERT INTO issues (id, fingerprint, code, area, title, priority, first_seen, last_seen, package_id)
                   VALUES ((SELECT last_id FROM issue_sequence), ?, ?, ?, ?, ?, ?, ?, ?)""",
                (fingerprint, item["code"], item["area"], item["title"], item.get("priority", "P2"), timestamp, timestamp, package_id))
            if notifier is not None:
                notifier.enqueue(db, result.lastrowid, item)
            return result.lastrowid
        # 合并进来的其他问题不能替目标问题指定所属包。
        owner = row["package_id"] or (package_id if row["duplicate_of"] is None else None)
        if owner and not row["package_id"] and row["fixed_version"]:
            # 首次取得目标问题的所属包后，此前并入的报告也有了可比较的对象。
            db.execute("UPDATE issues SET package_id=? WHERE id=?", (owner, row["id"]))
            refresh_last_at_fix(db, row["id"])
        qualifies = package_reaches_fix(package, owner, row["fixed_version"])
        db.execute("""
            UPDATE issues SET first_seen=MIN(first_seen,:seen),last_seen=MAX(last_seen,:seen),package_id=:owner,
                last_at_fix=CASE WHEN :qualifies THEN MAX(:seen,COALESCE(last_at_fix,:seen)) ELSE last_at_fix END
            WHERE id=:id
            """, {"seen": timestamp, "owner": owner, "qualifies": qualifies, "id": row["id"]})
        return row["id"]

    @staticmethod
    def latest_workspace_reports(db, *, project_id=None, implementation=False):
        """先按原有三项顺序选每个工作区的行号，再读取正文，避免整份快照参与窗口排序。"""
        kind = ("kind='implementation' AND json_extract(payload,'$.stage')='workspace'"
                if implementation else "kind='snapshot'")
        project = "AND project_id=?" if project_id is not None else ""
        facts = ""
        if not implementation and project_id is None:
            facts = """,(SELECT COUNT(*) FROM snapshot_facts f
                         WHERE f.project_id=r.project_id AND f.snapshot_id=r.id) AS fact_count"""
        return db.execute(f"""
            WITH ranked AS (
                SELECT rowid AS report_order,ROW_NUMBER() OVER (
                    PARTITION BY project_id,workspace ORDER BY observed_at DESC,received_at DESC,rowid DESC
                ) AS n FROM current_reports WHERE {kind} {project}
            )
            SELECT r.project_id,r.workspace,r.id,r.observed_at,r.received_at,r.payload{facts}
            FROM ranked JOIN reports r ON r.rowid=ranked.report_order WHERE n=1
            ORDER BY r.observed_at DESC,r.received_at DESC,r.rowid DESC
            """, (project_id,) if project_id is not None else ())

    @staticmethod
    def workspace_snapshots(db, project_id=None):
        """列表和详情使用同一份最新快照。详情不返回项目号和投影计数。"""
        workspaces, states = [], []
        for row in Database.latest_workspace_reports(db, project_id=project_id):
            payload = json.loads(row["payload"])
            common = {key: row[key] for key in ("workspace", "observed_at", "received_at")}
            common.update({key: payload.get(key) for key in ("framework", "unity", "git_user_name")})
            if project_id is None:
                common["project_id"] = row["project_id"]
                coverage = payload.get("coverage")
                workspaces.append(dict(common, coverage=encoded(coverage) if coverage is not None else None))
            state = dict(common, snapshot_id=row["id"], editor_framework=payload.get("editor_framework"),
                         implementation=payload.get("implementation"))
            if project_id is None:
                state["fact_count"] = row["fact_count"]
            states.append(state)
        return workspaces, states

    @staticmethod
    def project_report_summary(db):
        """两张项目列表共用各工作区的环境、实际载入版本和项目已确认的工具配置。"""
        workspaces, states = Database.workspace_snapshots(db)
        snapshots = {(s["project_id"], s["workspace"]): s for s in states}
        implementation = []
        for row in Database.latest_workspace_reports(db, implementation=True):
            payload = json.loads(row["payload"])
            item = {key: row[key] for key in ("project_id", "workspace", "observed_at", "received_at")}
            item.update({key: payload.get(key) for key in ("tools", "framework", "requested_framework", "editor_framework")})
            snapshot = snapshots.get((row["project_id"], row["workspace"]))
            if (snapshot and snapshot["observed_at"] >= row["observed_at"]
                    and snapshot["editor_framework"] not in (None, "", "unknown")):
                item["editor_framework"] = snapshot["editor_framework"]
            implementation.append(item)
        return {"workspaces": workspaces, "snapshot_states": states,
                "configured_tools": Database.configured_implementation_tools(db), "implementation": implementation}

    @staticmethod
    def issue_counts(db):
        """按维护台两种状态统计全部有效问题。"""
        return dict(db.execute(f"""
            SELECT COUNT(CASE WHEN status='open' THEN 1 END) AS active,
                   COUNT(CASE WHEN status='closed' THEN 1 END) AS handled
            FROM (SELECT {MAINTAINER_ISSUE_STATUS} AS status FROM issues i WHERE code!=?
                  AND EXISTS (SELECT 1 FROM current_reports r WHERE r.issue_id=i.id AND r.kind='issue'))
            """, (RETIRED_SDK_ISSUE,)).fetchone())

    def overview(self, days, *, activity_after=None, previous_read=None, include_lists=True):
        """从同一份数据库快照读取维护台数据和浏览器尚需判断的上报。"""
        stamp = now()
        since = stamp - days * 86400
        with self.connect() as db:
            db.execute("BEGIN")
            projects = db.execute("""
                SELECT p.id, p.name, p.team, p.created_at, p.last_seen, h.last_hook_run
                FROM projects AS p LEFT JOIN (
                    SELECT project_id, MAX(observed_at) AS last_hook_run
                    FROM current_reports WHERE kind='hook_activity' GROUP BY project_id
                ) AS h ON h.project_id=p.id WHERE p.screened=0 ORDER BY p.name, p.id
                """)
            snapshot_count = db.execute("SELECT COUNT(*) FROM current_reports WHERE kind='snapshot' AND observed_at>=?",
                                        (now() - 86400,)).fetchone()[0]
            limits = {"since": since, "until": stamp, "day_since": compact_usage.window_start(stamp, days)}
            usage_modules = db.execute("""
                SELECT module FROM project_usage WHERE observed_at>=:since
                UNION SELECT r.module FROM project_rollups r JOIN projects p ON p.id=r.project_id AND p.screened=0
                    WHERE r.day>=:day_since AND r.last_used<=:until
                ORDER BY module
                """, limits)
            # 保留旧版概览的 last_report 字段，两个最近时间均按任务发生时间展示。
            codex_activity = db.execute("""
                SELECT project_id, COUNT(*) AS turns, COUNT(DISTINCT workspace) AS workspaces,
                       MAX(observed_at) AS last_task, MAX(observed_at) AS last_report
                FROM project_events WHERE kind='task' AND observed_at>=? GROUP BY project_id
                """, (since,))
            codex_modules = db.execute("""
                WITH records AS (
                    SELECT project_id,module,entry,outcome,observed_at,1 AS count
                    FROM project_entries WHERE observed_at>=:since AND source='codex'
                    UNION ALL
                    SELECT r.project_id,r.module,r.entry,r.outcome,r.last_used,r.reports FROM project_rollups r
                    JOIN projects p ON p.id=r.project_id AND p.screened=0
                    WHERE r.source='codex' AND r.entry NOT IN ('editor-tool','play')
                      AND r.day>=:day_since AND r.last_used<=:until AND r.reports>0
                )
                SELECT project_id,module,SUM(count) AS calls,
                       SUM(CASE WHEN entry='skill' THEN count ELSE 0 END) AS skill_calls,
                       SUM(CASE WHEN outcome IN ('failed','blocked') THEN count ELSE 0 END) AS problems,
                       MAX(observed_at) AS last_used
                FROM records
                GROUP BY project_id,module ORDER BY calls DESC,skill_calls DESC,module,project_id
                """, limits)
            activity_totals = dict.fromkeys(ACTIVITY_SECTIONS, 0)
            activity_totals.update(db.execute("SELECT section, COUNT(*) FROM dashboard_activity GROUP BY section"))
            result = {"projects": list(map(dict, projects)), **self.project_report_summary(db),
                      "usage_modules": [row["module"] for row in usage_modules],
                      "issue_counts": self.issue_counts(db),
                      "activity_totals": activity_totals,
                      "codex_activity": list(map(dict, codex_activity)),
                      "codex_modules": [dict(row, skill_turns=row["skill_calls"]) for row in codex_modules],
                      "snapshot_count_24h": snapshot_count, "server_time": now(), "days": days}
            if include_lists:
                result["usage"], _ = self.usage_rows(db, days, stamp)
                result["issues"], _ = self.issue_rows(db)
            if activity_after is not None:
                result["activity"] = self.activity_since(db, activity_totals, activity_after, previous_read or {},
                                                         stamp - RECENT_REPORT_DAYS * 86400)
            return result

    def dashboard_page(self, view, days, after, previous_read, known):
        """按栏目读取页面数据；只返回发生变化的未读分组，并与本次变更编号共用读事务。"""
        stamp = now()
        with self.connect() as db:
            db.execute("BEGIN")
            clock = db.execute("SELECT * FROM dashboard_clock WHERE id=1").fetchone()
            versions = {key: f"{self.dashboard_instance}:{clock[key]}" for key in ACTIVITY_SECTIONS}
            # 跨过单条上报或批中某次调用的时间都要刷新；三个时间下界均可通过索引直接定位。
            cutoff = stamp - RECENT_REPORT_DAYS * 86400
            first = [db.execute("SELECT MIN(observed_at) FROM current_reports WHERE kind=? AND observed_at>=?",
                                (kind, cutoff)).fetchone()[0] for kind in ("usage", "implementation")]
            first.append(db.execute("""SELECT MIN(s.observed_at) FROM play_call_spans s
                JOIN current_reports r ON r.project_id=s.project_id AND r.id=s.report_id WHERE s.observed_at>=?""",
                (cutoff,)).fetchone()[0])
            upcoming = db.execute("""SELECT MIN(r.pending_at) FROM project_rollups r
                JOIN projects p ON p.id=r.project_id AND p.screened=0 WHERE r.pending_at>?""", (stamp,)).fetchone()[0]
            versions["usage"] += f":{stamp // 86400}:{upcoming or 0}:" + str(min((value for value in first if value is not None), default=0))
            changed = [key for key in versions if versions[key] != known.get(key)]
            totals = {}
            for key in changed:
                if key in previous_read and key not in after:
                    totals[key] = db.execute("SELECT COUNT(*) FROM dashboard_activity WHERE section=?", (key,)).fetchone()[0]
            result = {"server_time": stamp, "revision": f"{self.dashboard_instance}:{clock['revision']}",
                      "versions": versions, "activity": self.activity_since(db, totals, after, previous_read, cutoff, changed)}
            if view == "changes":
                return result
            result["projects"] = list(map(dict, db.execute(
                "SELECT id,name,team,created_at,last_seen FROM projects WHERE screened=0 ORDER BY name,id")))
            if view == "projects":
                result["screened_projects"] = list(map(dict, db.execute(
                    "SELECT id,name FROM projects WHERE screened=1 ORDER BY name,id")))
            if view in ("projects", "overview"):
                result.update(self.project_report_summary(db))
            if view == "overview":
                result["issue_counts"] = self.issue_counts(db)
            elif view == "projects":
                result["snapshot_count_24h"] = db.execute(
                    "SELECT COUNT(*) FROM current_reports WHERE kind='snapshot' AND observed_at>=?", (stamp - 86400,)).fetchone()[0]
            elif view == "analysis":
                # 模块选项无须展开每一批的来源、次数和回执。先按工作区去重，再套用项目可见性。
                result["usage_modules"] = [row[0] for row in db.execute(
                    f"""WITH candidates AS (
                        SELECT project_id,workspace,module FROM usage_entries WHERE observed_at>=:since
                        UNION SELECT project_id,workspace,{MODULE_COLUMN} FROM reports INDEXED BY reports_usage_modules
                        WHERE {MODULE_RECORD} AND observed_at>=:since
                    )
                    SELECT c.module FROM candidates c JOIN projects p ON p.id=c.project_id AND p.screened=0
                    WHERE NOT EXISTS (SELECT 1 FROM cross_workspaces x
                                      WHERE x.project_id=c.project_id AND x.workspace=c.workspace)
                    UNION
                    SELECT r.module FROM project_rollups r JOIN projects p ON p.id=r.project_id AND p.screened=0
                    WHERE r.day>=:day_since ORDER BY module""",
                    {"since": stamp - days * 86400, "day_since": compact_usage.window_start(stamp, days)})]
            return result

    @staticmethod
    def activity_since(db, totals, after, previous_read, cutoff, selected=ACTIVITY_SECTIONS):
        """按栏目返回接收编号与所属条目，首次读取得出起点，兼容旧版已读数量。"""
        latest = db.execute("SELECT COALESCE(MAX(seq),0) FROM sqlite_sequence WHERE name='activity_receipts'").fetchone()[0]
        starts = dict.fromkeys(selected, latest)
        for section in selected:
            if section in after:
                starts[section] = min(after[section], latest)
            elif 0 <= (seen := previous_read.get(section, -1)) < totals.get(section, 0):
                starts[section] = 0 if not seen else db.execute("""
                    SELECT id FROM dashboard_activity WHERE section=? ORDER BY id LIMIT 1 OFFSET ?
                    """, (section, seen - 1)).fetchone()[0]
        sections = {section: {"after": start, "items": []} for section, start in starts.items()}
        queries = {
            "projects": """SELECT a.id,a.project_id FROM activity_receipts a
                JOIN projects p ON p.id=a.project_id AND p.screened=0 WHERE a.id>:start AND (
                a.kind IN ('snapshot','hook_activity','project-change') OR (a.kind='project' AND NOT EXISTS (
                    SELECT 1 FROM automatic_workspaces w WHERE w.project_id=a.project_id AND
                    (SELECT kind FROM current_reports r WHERE r.project_id=a.project_id ORDER BY rowid LIMIT 1)
                    IN ('snapshot','hook_activity')))) ORDER BY a.id""",
            "issues": f"""SELECT a.id,CAST(r.issue_id AS TEXT) FROM activity_receipts a
                JOIN current_reports r ON r.project_id=a.project_id AND r.id=a.report_id JOIN issues i ON i.id=r.issue_id
                WHERE a.id>:start AND a.kind='issue' AND r.kind='issue' AND {ISSUE_NOTIFY} ORDER BY a.id""",
        }
        for section, start in starts.items():
            if section == "usage":
                sections[section]["call_ranges"] = {}
            if start >= latest:
                continue
            if section == "usage":
                Database.usage_activity(db, sections[section], start, cutoff)
            else:
                sections[section]["items"] = [tuple(row) for row in db.execute(queries[section], {"start": start})]
        project_changes = {}
        project_ids = [number for number, _ in sections.get("projects", {}).get("items", [])]
        if project_ids:
            for row in db.execute("""
                SELECT id,kind,report_id,project_fields FROM activity_receipts
                WHERE id IN (SELECT value FROM json_each(?))
                """, (encoded(project_ids),)):
                project_changes[row["id"]] = {
                    "kind": row["kind"], "report_id": row["report_id"],
                    "fields": json.loads(row["project_fields"] or "[]"),
                }
        return {"latest": latest, "sections": sections, "project_changes": project_changes}

    @staticmethod
    def usage_activity(db, section, start, cutoff):
        """正常 Play 不提醒；其余同组执行仅提醒一次，保留组的最新接收编号。"""
        stamp = cutoff + RECENT_REPORT_DAYS * 86400
        params = {"start": start, "usage_unread_since": cutoff, "usage_until": stamp,
                  "usage_day_since": compact_usage.window_start(stamp, RECENT_REPORT_DAYS)}
        rows = db.execute(f"SELECT id,item FROM ({RECENT_USAGE_ACTIVITY}) WHERE id>:start ORDER BY id", params)
        section["items"] = [tuple(row) for row in rows]

    def list_usage(self, days, *, project_id="", module="", source="", entry=None, sort="count", page=None, unread=None,
                   play_view=""):
        """读取选定时间范围及筛选条件下的使用汇总。"""
        with self.connect() as db:
            db.execute("BEGIN")
            return self.usage_rows(db, days, now(), project_id=project_id, module=module,
                                   source=source, entry=entry, sort=sort, page=page, unread=unread, play_view=play_view)

    @staticmethod
    def usage_scope(bindings, unread):
        """分析与列表均保留匹配未读条目的完整期内次数。"""
        if unread is None:
            return USAGE_SCOPE
        stamp = bindings["until"]
        bindings.update(unread, usage_unread_since=stamp - RECENT_REPORT_DAYS * 86400,
                        usage_day_since=compact_usage.window_start(stamp, RECENT_REPORT_DAYS), usage_until=stamp)
        return f"""
        {USAGE_SCOPE} AND {USAGE_ATTENTION_KEY} IN (
            SELECT item FROM ({RECENT_USAGE_ACTIVITY}) WHERE {UNREAD_IDS}
        )
        """

    @staticmethod
    def usage_rows(db, days, until, *, project_id="", module="", source="", entry=None, sort="count", page=None, unread=None,
                   play_view=""):
        """汇总筛选范围内的次数，并从最近一次发生记录关联上报人。"""
        order = "last_used DESC, count DESC" if sort == "latest" else "count DESC, last_used DESC"
        bindings = {"since": until - days * 86400, "day_since": compact_usage.window_start(until, days),
                    "until": until, "project": project_id, "module": module, "source": source, "entry": entry}
        scope = Database.usage_scope(bindings, unread)
        matching = f"""WITH matching_usage AS (
            SELECT {USAGE_GROUP},workspace,observed_at,activity_id,development_call,play_calls,
                   1 AS report_count,0 AS compact,NULL AS git_user_name,NULL AS gitlab_username,NULL AS snapshot_at
            FROM project_usage WHERE {scope}
            UNION ALL
            SELECT {USAGE_GROUP},workspace,observed_at,activity_id,development_call,play_calls,
                   report_count,1 AS compact,git_user_name,gitlab_username,snapshot_at
            FROM ({ROLLUP_USAGE}) WHERE day>=:day_since AND observed_at<=:until AND {scope}
        )"""
        operation_filter = {
            "grouped": f"WHERE NOT ({EDITOR_PLAY_MODULE_USAGE})",
            "modules": f"WHERE {EDITOR_PLAY_MODULE_USAGE}",
        }.get(play_view, "")
        groups = f"SELECT 1 FROM matching_usage {operation_filter} GROUP BY {USAGE_GROUP}"
        query = f"""
            {matching}, ranked AS (
                SELECT usage.*, SUM(report_count) OVER same_operation AS count,
                       SUM(development_call) OVER same_operation AS development_calls,
                       SUM(play_calls) OVER same_operation AS total_play_calls,
                       ROW_NUMBER() OVER (same_operation ORDER BY {USAGE_OCCURRENCE_ORDER}) AS recent
                FROM matching_usage AS usage {operation_filter}
                WINDOW same_operation AS (PARTITION BY {USAGE_GROUP})
            ), operation_rows AS (
                SELECT {USAGE_GROUP}, json_array({USAGE_GROUP}) AS activity_key,
                       count,development_calls,total_play_calls AS play_calls,usage.observed_at AS last_used,
                       COALESCE(usage.git_user_name,json_extract(snapshot.payload,'$.git_user_name')) AS git_user_name,
                       COALESCE(usage.gitlab_username,json_extract(snapshot.payload,'$.gitlab_username')) AS gitlab_username,
                       COALESCE(usage.snapshot_at,snapshot.observed_at) AS snapshot_at
                FROM ranked AS usage
                LEFT JOIN (SELECT rowid,payload,observed_at FROM reports WHERE kind='snapshot') AS snapshot
                  ON usage.compact=0 AND snapshot.rowid=({USAGE_SNAPSHOT_REPORT})
                WHERE usage.recent=1
            )
            """
        if play_view == "grouped":
            # Play 摘要先压成每项目一行，再参与排序与分页；明细继续使用原有未读标识。
            groups += f" UNION ALL SELECT 1 FROM matching_usage WHERE {EDITOR_PLAY_MODULE_USAGE} GROUP BY project_id"
            query += f"""
                SELECT * FROM (
                    SELECT *, NULL AS play_groups FROM operation_rows
                    UNION ALL
                    SELECT project_id,'','editor-module','','','editor','play',NULL,
                           SUM(report_count),0,SUM(play_calls),MAX(observed_at),NULL,NULL,NULL,
                           json_group_array(DISTINCT json_array({USAGE_GROUP}))
                    FROM matching_usage WHERE {EDITOR_PLAY_MODULE_USAGE}
                    GROUP BY project_id
                ) ORDER BY {order}, {USAGE_GROUP}
                """
        else:
            query += f"SELECT * FROM operation_rows ORDER BY {order}, {USAGE_GROUP}"
        rows, pagination = select_list_page(db, query, f"{matching} SELECT COUNT(*) FROM ({groups})", bindings, page)
        items = list(map(dict, rows))
        if play_view == "grouped":
            for item in items:
                groups_json = item.pop("play_groups")
                if groups_json is not None:
                    keys = json.loads(groups_json)
                    item["play_summary"] = {
                        "module_count": len({MODULE_ALIASES.get(key[1], key[1]) for key in keys}),
                        "activity_keys": [encoded(key) for key in keys],
                    }
        return items, pagination

    def list_usage_occurrences(self, days, activity_key, page):
        """旧接口保留已有明细，另附只保存次数的新数据。"""
        with self.connect() as db:
            db.execute("BEGIN")
            stamp = now()
            scope = f"FROM project_usage WHERE observed_at>=:since AND json_array({USAGE_GROUP})=:item"
            query = f"""
                SELECT usage.observed_at,usage.play_calls,usage.framework,
                       COALESCE(NULLIF(usage.unity,'unknown'),json_extract(snapshot.payload,'$.unity')) AS unity,
                       json_extract(snapshot.payload,'$.git_user_name') AS git_user_name,
                       json_extract(snapshot.payload,'$.gitlab_username') AS gitlab_username,
                       json_extract(snapshot.payload,'$.operating_system') AS operating_system,
                       snapshot.observed_at AS snapshot_at
                FROM (SELECT project_id,workspace,observed_at,play_calls,framework,unity,activity_id {scope}) AS usage
                LEFT JOIN reports AS snapshot ON snapshot.rowid=({USAGE_SNAPSHOT_REPORT})
                ORDER BY {USAGE_OCCURRENCE_ORDER}
                """
            bindings = {"since": stamp - days * 86400, "until": stamp, "item": activity_key,
                        "day_since": compact_usage.window_start(stamp, days)}
            rows, pagination = select_list_page(db, query, f"SELECT COUNT(*) {scope}", bindings, page)
            summary = db.execute(f"""
                SELECT COALESCE(SUM(report_count),0) AS reports, COALESCE(SUM(development_call),0) AS development_calls,
                       SUM(play_calls) AS play_calls, COALESCE(SUM(session_only),0) AS unmeasured_sessions,
                       MAX(observed_at) AS last_used
                FROM ({ROLLUP_USAGE}) WHERE day>=:day_since AND observed_at<=:until AND json_array({USAGE_GROUP})=:item
                """, bindings).fetchone()
            return list(map(dict, rows)), pagination, dict(summary)

    def _timeline_summary(self, key, revision, since, read):
        """在相同数据版本内复用统计，窗口越过最早一条记录时重新读取。仅保留最近 64 个筛选。"""
        key = (key, revision)
        with self._timeline_lock:
            cached = self._timeline_cache.get(key)
            if cached is not None:
                original_since, oldest, result = cached
                if original_since <= since and (oldest is None or since <= oldest):
                    self._timeline_cache.move_to_end(key)
                    return result, oldest
        result, oldest = read()
        with self._timeline_lock:
            self._timeline_cache[key] = (since, oldest, result)
            self._timeline_cache.move_to_end(key)
            if len(self._timeline_cache) > 64:
                self._timeline_cache.popitem(last=False)
        return result, oldest

    def usage_timeline_options(self, days, through=None, *, with_validity=False):
        """从同一快照返回筛选候选和最早失效时间，供翻页时判断能否继续使用。"""
        ctes = timeline_spans(through, "observed_at>=:since", recent_only=True)
        option_columns = "project_id,module,operation,source,entry,outcome,framework,unity,git_user_name,operating_system,observed_at"
        # 批次时间就是最后一次调用。先定位该次快照，只有跨快照的批次还需回查更早的环境。
        ctes.append(f"""batches AS (
            SELECT project_id,module,operation,source,entry,outcome,framework,reported_unity,workspace,report_id,
                   ({timeline_snapshot(through)}) AS last_snapshot,
                   COALESCE((SELECT MIN(s.observed_at) FROM play_call_spans s
                             WHERE s.project_id=usage.project_id AND s.report_id=usage.report_id
                             AND s.observed_at>=:since),observed_at) AS first_at
            FROM matching usage
        ), points AS (
            SELECT project_id,module,operation,source,entry,outcome,framework,reported_unity,
                   last_snapshot AS snapshot_rowid,first_at AS observed_at FROM batches
            UNION ALL
            SELECT project_id,module,operation,source,entry,outcome,framework,reported_unity,
                   ({timeline_snapshot(through)}) AS snapshot_rowid,observed_at
            FROM (
                SELECT b.*,s.observed_at FROM batches b JOIN reports latest ON latest.rowid=b.last_snapshot
                JOIN play_call_spans s ON s.project_id=b.project_id AND s.report_id=b.report_id
                WHERE b.first_at<latest.observed_at AND s.observed_at>=:since AND s.observed_at<latest.observed_at
            ) usage
        ), option_keys AS (
            SELECT project_id,module,operation,source,entry,outcome,framework,reported_unity,
                   snapshot_rowid,MIN(observed_at) AS observed_at
            FROM points GROUP BY project_id,module,operation,source,entry,outcome,framework,
                                      reported_unity,snapshot_rowid
        ), options_source AS (
            SELECT k.project_id,k.module,k.operation,k.source,k.entry,k.outcome,k.framework,
                   COALESCE(NULLIF(k.reported_unity,'unknown'),json_extract(s.payload,'$.unity')) AS unity,
                   json_extract(s.payload,'$.git_user_name') AS git_user_name,
                   json_extract(s.payload,'$.operating_system') AS operating_system,k.observed_at
            FROM option_keys k LEFT JOIN reports s ON s.rowid=k.snapshot_rowid
            UNION ALL SELECT {option_columns} FROM ({ROLLUP_USAGE}) WHERE day>=:day_since AND observed_at<=:until
            AND (:through IS NULL OR activity_id IS NULL OR activity_id<=:through)
        )""")
        fields = ", ".join(f"json_group_array(DISTINCT {expr}) AS {field}" for field, expr in TIMELINE_FIELDS.items())
        with self.connect() as db:
            db.execute("BEGIN")
            revision = self.timeline_revision(db, through)
            stamp = now()
            since = stamp - days * 86400
            day_since = compact_usage.window_start(stamp, days)
            next_usage = db.execute("""SELECT MIN(r.pending_at) FROM project_rollups r
                JOIN projects p ON p.id=r.project_id AND p.screened=0 WHERE r.pending_at>?""", (stamp,)).fetchone()[0]

            def read_options():
                """提取本窗口可选值和最早发生时间，同一秒的记录同时移出窗口。"""
                row = db.execute("WITH " + ",\n".join(ctes) + f" SELECT MIN(observed_at) AS oldest,{fields} FROM options_source",
                                 {"since": since, "until": stamp, "through": through, "day_since": day_since}).fetchone()
                options = {field: sorted(json.loads(row[field])) for field in TIMELINE_FIELDS}
                options["module"] = sorted({MODULE_ALIASES.get(value, value) for value in options["module"]})
                return options, row["oldest"]

            options, oldest = self._timeline_summary(("options", days, through, day_since, next_usage), revision, since, read_options)
        if with_validity:
            deadlines = [next_usage] if next_usage is not None else []
            if oldest is not None:
                deadlines.extend(((stamp // 86400 + 1) * 86400, oldest + days * 86400 + 1))
            return {"options": options, "revision": revision, "expires_at": min(deadlines, default=None)}
        return options

    def list_usage_timeline(self, days, *, project_id="", module="", source="", entry=None, operation="", outcome="",
                            framework="", unity="", reporter="", os="", page=(1, 50), unread=None, through=None,
                            exact_filters=None, excluded_filters=None, play_view="", play_project="", play_module=""):
        """按选定条件汇总使用次数与最近时间，兼容原始存量记录的分页查询。"""
        number, size = page
        bindings = {"project": project_id, "module": module, "source": source,
                    "entry": entry, "operation": operation, "outcome": outcome, "framework": framework,
                    "unity": unity, "reporter": reporter, "os": os, "through": through}
        scope = USAGE_SCOPE
        if unread is not None:
            bindings.update(unread)
            if play_view != "grouped":
                scope += f""" AND NOT {SUCCESSFUL_PLAY} AND activity_id>:unread_after AND activity_id<=:unread_through
                             AND activity_id NOT IN (SELECT value FROM json_each(:unread_viewed))"""
        if play_view == "details":
            scope += f" AND {SUCCESSFUL_PLAY} AND project_id=:play_project AND {CANONICAL_MODULE}=:play_module"
            bindings.update(play_project=play_project, play_module=MODULE_ALIASES.get(play_module, play_module))
        for column in ("operation", "framework"):
            if bindings[column]:
                scope += f" AND instr(lower({column}),lower(:{column}))>0"
        if outcome:
            scope += " AND outcome=:outcome"
        env_filters = []
        for value, column in (("unity", "unity"), ("reporter", "git_user_name")):
            if bindings[value]:
                env_filters.append(f"instr(lower({column}),lower(:{value}))>0")
        if os:
            env_filters.append("operating_system=:os")
        for field, condition in usage_filter_conditions(bindings, exact_filters, excluded_filters):
            if field in TIMELINE_ENV_FIELDS:
                env_filters.append(condition)
            else:
                scope += " AND " + condition
        if play_view == "grouped":
            stamp = now()
            bindings.update(since=stamp-days*86400, until=stamp, day_since=compact_usage.window_start(stamp, days),
                            usage_unread_since=stamp-RECENT_REPORT_DAYS*86400,
                            usage_day_since=compact_usage.window_start(stamp, RECENT_REPORT_DAYS), usage_until=stamp)
            # 未读属于逻辑组：筛选后仍返回该组在选定期间的完整次数。
            ctes = weighted_usage_ctes(through, scope, env_filters, include_reporter=True, recent_only=True)
            ctes.append(f"""ranked AS (
                SELECT *,ROW_NUMBER() OVER (PARTITION BY project_id,{CANONICAL_MODULE},operation,source,entry,outcome
                    ORDER BY last_used DESC,activity_id DESC,report_id DESC,workspace) AS position
                FROM matching_reports
            ), grouped AS (
                SELECT project_id,{CANONICAL_MODULE} AS module,operation,source,entry,outcome,
                       SUM(CASE WHEN entry='play' AND outcome='success' THEN COALESCE(matched_calls,0)
                                ELSE report_count END) AS call_count,
                       SUM(unmeasured_play) AS unmeasured_sessions,MAX(last_used) AS observed_at,
                       MAX(activity_id) AS activity_id,
                       MAX(CASE WHEN position=1 THEN lookup_workspace END) AS workspace,
                       MAX(CASE WHEN position=1 THEN snapshot_rowid END) AS snapshot_rowid
                FROM ranked GROUP BY project_id,{CANONICAL_MODULE},operation,source,entry,outcome
            )""")
            filter_groups = (" WHERE activity_id>:unread_after AND activity_id<=:unread_through"
                             " AND activity_id NOT IN (SELECT value FROM json_each(:unread_viewed))") if unread is not None else ""
            with self.connect() as db:
                db.execute("BEGIN")
                revision = self.timeline_revision(db, through)
                cache_filters = {key: value for key, value in bindings.items()
                                 if key not in ("until", "day_since", "usage_until") and not key.endswith("since")}
                cache_key = ("usage-page", days, page, through, revision, stamp // 60,
                             self.usage_window(db, stamp, days), digest(encoded(cache_filters)))
                with self._usage_page_lock:
                    cached = self._usage_page_cache.get(cache_key)
                    if cached is not None:
                        self._usage_page_cache.move_to_end(cache_key)
                        cached_items, cached_pagination = cached
                        return [dict(item) for item in cached_items], dict(cached_pagination)
                # 总数和末页回退共用本次分组，分页后才读取上报人。日汇总只能使用入库时绑定的快照。
                ctes.append(f"""timeline AS (SELECT * FROM grouped{filter_groups}),
                    totals AS (SELECT COUNT(*) AS total FROM timeline),
                    page AS (
                        SELECT * FROM timeline ORDER BY observed_at DESC,project_id,module,operation,source,entry,outcome
                        LIMIT :size OFFSET (SELECT MIN(:offset,MAX(0,(total-1)/:size)*:size) FROM totals)
                    )""")
                query = "WITH " + ", ".join(ctes) + f"""
                    SELECT usage.project_id,usage.module,usage.operation,usage.source,usage.entry,usage.outcome,
                           usage.call_count,usage.unmeasured_sessions,usage.observed_at,usage.activity_id,
                           json_extract(s.payload,'$.git_user_name') AS git_user_name,s.observed_at AS snapshot_at,
                           (SELECT total FROM totals) AS total
                    FROM page usage LEFT JOIN reports s ON s.rowid=CASE WHEN usage.workspace IS NULL
                        THEN usage.snapshot_rowid ELSE ({timeline_snapshot(through)}) END
                    ORDER BY usage.observed_at DESC,usage.project_id,module,operation,source,entry,outcome"""
                rows = db.execute(query, bindings | {"size": size, "offset": (number-1)*size}).fetchall()
                total = rows[0]["total"] if rows else 0
                items = []
                for row in rows:
                    item = dict(row, time_kind="usage_group", call_index=1, batch_size=1)
                    del item["total"]
                    items.append(item)
                pagination = {"page": min(number, max(1, (total+size-1)//size)), "page_size": size,
                              "total": total, "revision": revision, "as_of": stamp}
                with self._usage_page_lock:
                    self._usage_page_cache[cache_key] = (items, pagination)
                    self._usage_page_cache.move_to_end(cache_key)
                    if len(self._usage_page_cache) > 64:
                        self._usage_page_cache.popitem(last=False)
                return items, pagination

        ctes = timeline_spans(through, scope, recent_only=True)
        source_spans = filtered_timeline_spans(ctes, through, env_filters)
        partial = {}
        for receipt, index in json.loads(bindings.get("unread_partial", "[]")):
            partial.setdefault(receipt, set()).add(index)
        slots = "last_index-first_index+1"
        if partial:
            slots += """-(SELECT COUNT(*) FROM timeline_viewed v WHERE v.receipt=u.activity_id
                          AND v.call_index BETWEEN u.first_index AND u.last_index)"""
        order = TIMELINE_ORDER
        ctes.append(f"eligible AS (SELECT u.*,{slots} AS slots FROM {source_spans} u)")
        base = "WITH " + ",\n".join(ctes)
        with self.connect() as db:
            db.execute("BEGIN")
            revision = self.timeline_revision(db, through)
            cache_key = ("total", days, play_view, digest(encoded(bindings)))
            bindings.update(since=now() - days * 86400, limit=size)
            if partial:
                db.execute("""CREATE TEMP TABLE timeline_viewed (
                    receipt INTEGER,call_index INTEGER,PRIMARY KEY(receipt,call_index)) WITHOUT ROWID""")
                db.executemany("INSERT INTO timeline_viewed VALUES (?,?)",
                               ((receipt, i) for receipt, indices in partial.items() for i in indices))
            def read_total():
                """同一次统计确定总调用数、是否有跨行批次和窗口失效边界。"""
                row = db.execute(base + """
                    SELECT COALESCE(SUM(slots),0),MAX(slots),MIN(observed_at)
                    FROM eligible WHERE slots>0
                    """, bindings).fetchone()
                return (row[0], row[1]), row[2]

            (total, max_slots), _ = self._timeline_summary(cache_key, revision, bindings["since"], read_total)
            number = min(number, max(1, (total + size - 1) // size))
            offset = (number - 1) * size
            pagination = {"page": number, "page_size": size, "total": total, "revision": revision,
                          "as_of": bindings["since"] + days * 86400}
            if not total:
                return [], pagination
            if offset and max_slots > 1:
                # 每段至少有一次可见调用，超出本页末位的段不会影响页内排名。
                base += f""", candidates AS (
                    SELECT * FROM eligible WHERE slots>0 ORDER BY {order} LIMIT :offset+:limit
                ), ranked AS (
                    SELECT *,SUM(slots) OVER (ORDER BY {order} ROWS UNBOUNDED PRECEDING) AS end_rank
                    FROM candidates
                ), page_spans AS (SELECT * FROM ranked WHERE end_rank>:offset AND end_rank-slots<:offset+:limit)"""
            else:
                # 每段只有一次可见调用时直接按段翻页，等价于按展开后的调用翻页。
                base += f""", page_spans AS (
                    SELECT *,slots+:offset AS end_rank FROM eligible WHERE slots>0
                    ORDER BY {order} LIMIT :limit OFFSET :offset
                )"""
            page_query = "SELECT * FROM page_spans" if env_filters else timeline_environment("page_spans", through)
            query = f"{base} SELECT * FROM ({page_query}) ORDER BY {order}"
            rows = db.execute(query, bindings | {"offset": offset})
            return timeline_page_items(rows, partial, offset, size), pagination

    def list_workflow(self, project_id, trace, page):
        """兼容内部调用方只取协作记录和分页的接口。"""
        result = self.workflow_page(project_id, trace, page, include_coverage=False)
        return result["workflow"], result["pagination"]

    def workflow_page(self, project_id, trace, page, *, workspace="", gap="", as_of=None, include_coverage=True,
                      framework=""):
        """在同一读取事务中返回明细，并为无追踪筛选的首页汇总整窗证据。"""
        through = now() if as_of is None else as_of
        with self.connect() as db:
            db.execute("BEGIN")
            if db.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project_id,)).fetchone() is None:
                return None
            bindings = {"project": project_id, "trace": trace, "workspace": workspace,
                        "since": through - RECENT_REPORT_DAYS * 86400, "through": through}
            if gap:
                return self.workflow_gaps(db, bindings, gap, page)
            scope = "FROM project_events WHERE project_id=:project AND kind='workflow' AND observed_at BETWEEN :since AND :through"
            if trace:
                scope += " AND (json_extract(payload,'$.trace')=:trace OR json_extract(payload,'$.receipt')=:trace)"
            if workspace:
                scope += " AND workspace=:workspace"
            if framework:
                scope += " AND json_extract(payload,'$.framework')=:framework"
                bindings["framework"] = framework
            rows, pagination = select_list_page(db, f"SELECT workspace,observed_at,payload {scope} "
                                                "ORDER BY observed_at DESC,rowid DESC",
                                                f"SELECT COUNT(*) {scope}", bindings, page)
            result = {"workflow": list(map(self.decode, rows)), "pagination": pagination}
            if include_coverage and not trace and not workspace and page[0] == 1:
                result["coverage"] = self.workflow_coverage(db, bindings)
            return result

    @staticmethod
    def workflow_gaps(db, bindings, gap, page):
        """缺口共用汇总的逐轮判据，只返回当前页的时间、操作和追踪键。"""
        if gap not in WORKFLOW_GAPS:
            raise ValueError("未知的协作缺口。")
        number, size = page
        # 本页和总数在同一次查询计算；超过末页时与其他列表一样回到最后一页。
        rows = db.execute(WORKFLOW_TRACES + f"""
            , starts AS (
                SELECT workspace,trace,operation, MIN(observed_at) AS observed_at
                FROM evidence WHERE is_prompt GROUP BY workspace,trace
            ), ranked AS (
                SELECT workspace,trace,observed_at,
                       CASE WHEN :gap='missing_execution_receipt' THEN missing_operation ELSE starts.operation END AS operation,
                       ROW_NUMBER() OVER (ORDER BY observed_at DESC,workspace,trace) AS position, COUNT(*) OVER () AS total
                FROM flags JOIN starts USING(workspace,trace)
                WHERE flags.{gap} AND (:workspace='' OR workspace=:workspace)
            )
            SELECT workspace,trace,observed_at,operation,total FROM ranked
            WHERE position BETWEEN MIN(:page-1,(total-1)/:size)*:size+1 AND (MIN(:page-1,(total-1)/:size)+1)*:size
            ORDER BY position
            """, bindings | {"page": number, "size": size, "gap": gap})
        gaps = []
        total = 0
        for row in rows:
            total = row["total"]
            gaps.append({name: row[name] for name in ("workspace", "trace", "observed_at", "operation")})
        return {"gaps": gaps, "pagination": {"page": min(number, max(1, (total + size - 1) // size)),
                "page_size": size, "total": total}}

    @staticmethod
    def workflow_coverage(db, bindings):
        """只计本窗实际观察到的 Codex 请求。旧开始、缺开始和无法归属回调独立保留。"""
        # 初始事件可能迟到，且新旧钩子可在同一工作区记录同一轮，只按工作区、trace 合并。
        counts = db.execute(WORKFLOW_TRACES + """
            SELECT workspace, SUM(prompt) AS prompts, SUM(unmatched) AS unmatched, SUM(missing_terminal) AS missing_terminal,
                   SUM(CASE WHEN prompt AND terminal='pending-evidence' THEN 1 ELSE 0 END) AS pending_evidence,
                   SUM(missing_execution_receipt) AS missing_execution_receipt,
                   SUM(prompt AND entry AND NOT executed) AS entry_only, SUM(prompt AND executed) AS with_execution,
                   SUM(CASE WHEN prompt AND terminal='interrupted' THEN 1 ELSE 0 END) AS interrupted,
                   SUM(CASE WHEN prompt AND terminal='not-assessed' THEN 1 ELSE 0 END) AS not_assessed,
                   SUM(NOT prompt AND missing) AS missing_prompt,
                   SUM(started AND NOT prompt AND NOT missing) AS legacy_starts,
                   SUM(terminal IS NOT NULL AND NOT started) AS terminal_without_start,
                   MAX(identity_gap) AS last_identity_gap_at
            FROM flags GROUP BY workspace
            """, bindings)
        names = [column[0] for column in counts.description if column[0] not in ("workspace", "last_identity_gap_at")]
        observed = {row["workspace"]: row for row in counts}
        # 工作区清单只读登记和索引。旧快照只取最新一份，另在窗口内查最近一次明确受限的现场取样。
        environments = db.execute("""
            WITH known AS (
                SELECT workspace FROM automatic_workspaces WHERE project_id=:project
                UNION SELECT workspace FROM reports WHERE project_id=:project
                UNION SELECT workspace FROM project_rollups WHERE project_id=:project
                UNION SELECT workspace FROM archived_actions WHERE project_id=:project
                UNION SELECT workspace FROM archived_action_drivers WHERE project_id=:project
            )
            SELECT known.workspace, snap.observed_at, json_extract(snap.payload,'$.point_in_time') AS captured,
                   json_extract(snap.payload,'$.codex_hook_review') AS review,
                   json_extract(snap.payload,'$.codex_hook_script') AS script,
                   limited.observed_at AS limited_at,json_extract(limited.payload,'$.codex_hook_review') AS limited_review,
                   json_extract(limited.payload,'$.codex_hook_script') AS limited_script
            FROM known LEFT JOIN reports snap ON snap.rowid=(
                SELECT rowid FROM reports WHERE project_id=:project AND workspace=known.workspace AND kind='snapshot'
                AND observed_at<=:through ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1)
            LEFT JOIN reports limited ON limited.rowid=(
                SELECT rowid FROM reports WHERE project_id=:project AND workspace=known.workspace AND kind='snapshot'
                AND observed_at BETWEEN :since AND :through AND json_extract(payload,'$.point_in_time')=1
                AND (json_extract(payload,'$.codex_hook_review') IN ('disabled','unapproved','mixed')
                     OR json_extract(payload,'$.codex_hook_script') IN ('missing','outdated'))
                ORDER BY observed_at DESC,received_at DESC,rowid DESC LIMIT 1)
            ORDER BY known.workspace
            """, bindings)
        total = dict.fromkeys(names, 0)
        workspaces = []
        last_gap = None
        for environment in environments:
            row = observed.get(environment["workspace"])
            values = {name: row[name] if row else 0 for name in names}
            for name, value in values.items():
                total[name] += value
            snapshot = None
            if environment["observed_at"] is not None:
                snapshot = {"observed_at": environment["observed_at"],
                            "review": environment["review"] if environment["captured"] else None,
                            "script": environment["script"] if environment["captured"] else None}
            gap = row["last_identity_gap_at"] if row else None
            if gap is not None:
                last_gap = max(last_gap or 0, gap)
            limited = None
            if environment["limited_at"] is not None:
                limited = {"observed_at": environment["limited_at"], "review": environment["limited_review"],
                           "script": environment["limited_script"]}
            workspaces.append({"workspace": environment["workspace"], "counts": values, "snapshot": snapshot,
                               "last_limited_snapshot": limited, "last_identity_gap_at": gap})
        return {"days": RECENT_REPORT_DAYS, "since": bindings["since"], "through": bindings["through"],
                "counts": total, "workspaces": workspaces, "last_identity_gap_at": last_gap}

    def usage_analysis(self, days, *, project_id="", module="", source="", entry=None, unread=None, through=None,
                       exact_filters=None, excluded_filters=None):
        """按命中的调用区间统计 Play 次数，同一上报只计一次，历史证据只随项目筛选。"""
        with self.connect() as db:
            db.execute("BEGIN")
            revision = self.timeline_revision(db, through)
            stamp = now()
            cache_key = ("usage-analysis", days, stamp // 60, self.usage_window(db, stamp, days), revision, digest(encoded({
                "project_id": project_id, "module": module, "source": source, "entry": entry,
                "unread": unread, "through": through, "exact_filters": exact_filters or {},
                "excluded_filters": excluded_filters or {},
            })))
            with self._usage_analysis_lock:
                cached = self._usage_analysis_cache.get(cache_key)
                if cached is not None:
                    self._usage_analysis_cache.move_to_end(cache_key)
                    return [dict(row) for row in cached]
            rows, _, _ = self.usage_analysis_rows(db, days, stamp, project_id=project_id, module=module, source=source,
                                                  entry=entry, unread=unread, through=through,
                                                  exact_filters=exact_filters, excluded_filters=excluded_filters)
            with self._usage_analysis_lock:
                self._usage_analysis_cache[cache_key] = rows
                self._usage_analysis_cache.move_to_end(cache_key)
                if len(self._usage_analysis_cache) > 64:
                    self._usage_analysis_cache.popitem(last=False)
            return rows

    @staticmethod
    def usage_analysis_rows(db, days, until, *, project_id="", module="", source="", entry=None, unread=None,
                            through=None, exact_filters=None, excluded_filters=None, include_activity=False):
        """在当前读事务内按发生时间统计；旧记录支持按接收编号回看，新汇总读取最新累计值。"""
        bindings = {"since": until - days * 86400, "until": until, "project": project_id, "module": module,
                    "source": source, "entry": entry, "through": through}
        scope = Database.usage_scope(bindings, unread)
        project_scope = "(:project='' OR project_id=:project) AND project_id IN (SELECT id FROM projects WHERE screened=0)"
        environment = []
        for field, condition in usage_filter_conditions(bindings, exact_filters, excluded_filters):
            if field in TIMELINE_ENV_FIELDS:
                environment.append(condition)
            else:
                scope += " AND " + condition
            if field == "project":
                project_scope += " AND " + condition
        bindings["day_since"] = compact_usage.window_start(until, days)
        ctes = weighted_usage_ctes(through, scope, environment)
        ctes.append(f"""totals AS (
            SELECT project_id,module,operation,source,entry,report_count AS count,0 AS history,development_call AS development_calls,
                   matched_calls AS play_calls,CASE WHEN outcome IN ('failed','blocked') THEN report_count ELSE 0 END AS problems,last_used,outcome
            FROM matching_reports
            UNION ALL
            SELECT project_id,module,operation,source,entry,0,1,0,CASE WHEN play_calls IS NOT NULL THEN 0 END,0,NULL,NULL
            FROM timeline_reports WHERE {project_scope} AND observed_at<=:until
            UNION ALL
            SELECT project_id,module,operation,source,entry,0,count,0,CASE WHEN play_calls IS NOT NULL THEN 0 END,0,NULL,NULL
            FROM project_history WHERE {project_scope}
            UNION ALL
            SELECT project_id,module,operation,source,entry,0,reports,0,CASE WHEN play_calls IS NOT NULL THEN 0 END,0,NULL,NULL
            FROM project_rollups WHERE {project_scope} AND last_used<=:until
            UNION ALL
            SELECT project_id,module,operation,source,'action',0,1,0,NULL,0,NULL,NULL
            FROM project_actions WHERE {project_scope}
        )""")
        summary = """
            SELECT project_id,module,operation,source,entry,SUM(count) AS count,SUM(history) AS history,
                   SUM(development_calls) AS development_calls,SUM(play_calls) AS play_calls,
                   SUM(play_calls) FILTER (WHERE last_used IS NOT NULL) AS matched_play_calls,
                   SUM(problems) AS problems,MAX(last_used) AS last_used,
                   SUM(CASE WHEN outcome='success' THEN development_calls ELSE 0 END) AS success_calls,
                   SUM(CASE WHEN outcome='failed' THEN development_calls ELSE 0 END) AS failed_calls,
                   SUM(CASE WHEN outcome='blocked' THEN development_calls ELSE 0 END) AS blocked_calls
            FROM totals GROUP BY project_id,module,operation,source,entry"""
        query = "WITH " + ",\n".join(ctes) + "\n"
        if not include_activity:
            return list(map(dict, db.execute(query + summary, bindings))), [], []
        # 同一批匹配记录只求一次。历史汇总没有工作区或结果，不能用来推算区间内的执行情况。
        details = """
            SELECT project_id,module,operation,source,entry,SUM(report_count),NULL,SUM(development_call),SUM(matched_calls),
                   NULL,NULL,MAX(last_used),NULL,NULL,NULL,workspace,framework,outcome,SUM(unmeasured_play),NULL
            FROM matching_reports GROUP BY project_id,workspace,framework,module,operation,source,entry,outcome"""
        # 仅汇总日常开发记录。跨日的 Play 批次及采不到次数的旧场次不进入开发频次的分母。
        daily = """
            SELECT project_id,NULL,NULL,source,entry,SUM(report_count),NULL,SUM(development_call),NULL,NULL,NULL,NULL,
                   NULL,NULL,NULL,NULL,NULL,NULL,NULL,date(last_used,'unixepoch','+8 hours') AS day
            FROM matching_reports WHERE entry!='play' GROUP BY project_id,day,source,entry"""
        rows = db.execute(query + f"SELECT summary.*,NULL AS workspace,NULL AS framework,NULL AS outcome,"
                          f"NULL AS unmeasured_play_reports,NULL AS day FROM ({summary}) summary"
                          + " UNION ALL " + details + " UNION ALL " + daily, bindings)
        summary_rows, activity, days_observed = [], [], []
        for row in rows:
            item = dict(row)
            if item["day"] is not None:
                days_observed.append({key: item[key] for key in ("day", "source", "entry", "count", "development_calls")})
                continue
            del item["day"]
            if item["workspace"] is None:
                for key in ("workspace", "framework", "outcome", "unmeasured_play_reports"):
                    del item[key]
                summary_rows.append(item)
            else:
                for key in ("project_id", "history", "matched_play_calls", "problems", "success_calls", "failed_calls", "blocked_calls"):
                    del item[key]
                activity.append(item)
        return summary_rows, activity, days_observed

    def list_issues(self, *, project_id="", status="", search="", sort="", page=None, unread=None, include_recurred=False,
                    grouped=False):
        """按维护台选择的筛选与排序读取问题列表。"""
        with self.connect() as db:
            db.execute("BEGIN")
            return self.issue_rows(db, project_id, status, search, sort, page=page, unread=unread,
                                   include_recurred=include_recurred, grouped=grouped)

    @staticmethod
    def issue_scope(db, project_id, search):
        """问题列表和最近历史共用可见性、项目和关键词范围，其他筛选只作用于主列表。"""
        conditions = ["i.code!=:retired_code",
                      "EXISTS (SELECT 1 FROM current_reports visible WHERE visible.issue_id=i.id AND visible.kind='issue')"]
        bindings = {"retired_code": RETIRED_SDK_ISSUE}
        if project_id:
            conditions.append("i.id IN (SELECT issue_id FROM current_reports WHERE project_id=:project AND kind='issue')")
            bindings["project"] = project_id
        if search:
            db.create_function("issue_text_lower", 1, str.lower, deterministic=True)
            conditions.append("instr(issue_text_lower('#' || i.id || ' ' || i.area || ' ' || i.title || ' ' || i.code), :search) > 0")
            bindings["search"] = search.lower()
        return conditions, bindings

    def recent_handled_issues(self, *, project_id="", search=""):
        """每个处于已处理状态的问题只取最近一次处理，按保存时间倒序，同秒用历史编号区分。"""
        with self.connect() as db:
            conditions, bindings = self.issue_scope(db, project_id, search)
            bindings["registration"] = ISSUE_REGISTRATION_PREFIX + "*"
            # 利用 history_issue 按编号找最后一次保存，避免新上报、复发或补传改变处理顺序。
            rows = db.execute(f"""
                SELECT i.id,i.title,i.area,'closed' AS status,{ISSUE_RECURRED} AS recurred,
                       h.actor,h.note,h.created_at AS handled_at
                FROM issues i JOIN history h ON h.id=(
                    SELECT id FROM history WHERE issue_id=i.id AND status IN {CLOSED_ISSUE_STATES}
                    AND NOT (actor GLOB 'api#*@*' AND note GLOB :registration)
                    ORDER BY id DESC LIMIT 1
                )
                WHERE i.status IN {CLOSED_ISSUE_STATES} AND {' AND '.join(conditions)}
                ORDER BY h.created_at DESC,h.id DESC LIMIT 10
                """, bindings)
            return [dict(row, recurred=bool(row["recurred"])) for row in rows]

    @staticmethod
    def issue_rows(db, project_id="", status="", search="", sort="", *, page=None, unread=None, include_recurred=False,
                   grouped=False):
        """按项目、状态及未读条件筛选问题，保留匹配问题的全部发生次数。"""
        conditions, bindings = Database.issue_scope(db, project_id, search)
        if status:
            match = f"({MAINTAINER_ISSUE_STATUS})=:status"
            conditions.append(f"({match} OR {ISSUE_RECURRED})" if status == "open" and include_recurred else match)
            bindings["status"] = status
        if unread is not None:
            conditions.append(f"i.id IN (SELECT CAST(item AS INTEGER) {UNREAD_SCOPE})")
            bindings.update(unread, unread_section="issues")
        where = "WHERE " + " AND ".join(conditions)
        # 可见性条件已保证存在发生记录。内连接让 SQLite 按问题索引查询，避免物化整个上报视图。
        # 仅发生次数排序需要先统计所有匹配问题；时间排序直接从问题表选出本页编号。
        rank = f"SELECT i.id FROM issues i {where}"
        order = f"{ISSUE_DISPLAY_AT} DESC, i.id DESC"
        if sort == "count":
            rank = f"SELECT i.id FROM issues i JOIN current_reports r ON r.issue_id=i.id AND r.kind='issue' {where} GROUP BY i.id"
            order = f"COUNT(r.id) DESC, {order}"
        elif sort != "latest":
            order = f"({MAINTAINER_ISSUE_STATUS})='closed', {order}"
        if grouped:
            # 不能先截断原始编号，否则同一批诊断会跨页重复出现。
            ranked, pagination = db.execute(rank, bindings), None
        else:
            ranked, pagination = select_list_page(db, f"{rank} ORDER BY {order}",
                                                 f"SELECT COUNT(*) FROM issues i {where}", bindings, page)
        ids = [row["id"] for row in ranked]
        if not ids:
            if grouped and page:
                pagination = {"page": 1, "page_size": page[1], "total": 0, "issue_count": 0}
            return [], pagination

        # 两次读取共用调用方的事务快照，按选定编号保留跨项目发生总数及最新包归属。
        rows = db.execute(f"""
            SELECT i.id,i.code,i.area,i.title,{MAINTAINER_ISSUE_STATUS} AS status,i.assignee,
                   i.first_seen,{ISSUE_DISPLAY_AT} AS last_seen,i.duplicate_of,i.revision,{ISSUE_RECURRED} AS recurred,
                   COUNT(r.id) AS occurrences, COUNT(DISTINCT r.project_id) AS projects,
                   {ISSUE_LATEST_PAYLOAD} AS latest_payload
            FROM issues i JOIN current_reports r ON r.issue_id=i.id AND r.kind='issue'
            WHERE i.id IN (SELECT value FROM json_each(?))
            GROUP BY i.id
            ORDER BY {order}
            """, (encoded(ids),))
        summaries = list(map(issue_summary, rows))
        if grouped:
            return compilation_review.grouped_page(db, summaries, project_id, page, issue_report_details,
                                                   f"NOT {ISSUE_RECURRED} OR {ISSUE_FIX_MATCH}")
        return summaries, pagination

    def issue_projects(self, issue_id, *, workspace_frameworks=None):
        """与问题详情共用受影响项目统计，不返回发生原文和处理记录。"""
        return self.issue_detail(issue_id, workspace_frameworks=workspace_frameworks, projects_only=True)

    @staticmethod
    def decode(row):
        item = dict(row)
        item["data"] = json.loads(item.pop("payload"))
        return item

    @staticmethod
    def decode_snapshot(row):
        """从原始上报读取现场状态，与同工作区前一份快照可展示的字段比较。"""
        item = Database.decode(row)
        snapshot = item["data"]
        item["diagnosis"] = snapshot_reasons(snapshot)
        mcp = snapshot["tools"].get("unity-mcp") if snapshot.get("point_in_time") else None
        # 兼容已有读取端的字段；连接观察现在属于快照本身。
        item["unity_mcp_report_id"] = None
        item["unity_mcp_state"] = mcp["state"] if mcp else None
        item["unity_mcp_observed_at"] = item["observed_at"] if mcp else None
        previous = item.pop("previous_payload")
        previous_at = item.pop("previous_observed_at", 0)
        if previous is None:
            item["changed_fields"] = []
            return item
        previous = json.loads(previous)
        # 相邻快照的对照提示随补报重新计算，不混入本次快照与诊断附件共用的单次检查原因。
        hint = hook_execution_hint(previous, previous_at, snapshot)
        if hint:
            item["hook_execution_hint"] = hint

        def visible_fields(snapshot):
            """钩子红点只比较执行状态，保留原始采样标志和每次回调时间供复核。"""
            captured = snapshot.get("point_in_time")
            coverage = dict(snapshot["coverage"]) if captured else {}
            callbacks = snapshot.get("codex_runtime", {}).get("callbacks")
            if captured and callbacks is not None:
                if callbacks:
                    coverage["codex"] = "recorded"
                elif coverage.get("codex") != "observed":
                    coverage["codex"] = "empty"
            return {
                "framework": snapshot.get("editor_framework", snapshot.get("framework")),
                "unity": snapshot.get("unity"),
                "reporter": (snapshot.get("git_user_name"), snapshot.get("git_user_name_error")),
                "coordinate": tuple(snapshot.get(key) for key in ("platform", "channel", "mode")),
                "system": snapshot.get("operating_system"),
                "application-identifiers": snapshot.get("application_identifiers"),
                "hooks": (snapshot.get("codex_hooks"), snapshot.get("codex_hook_counts"), snapshot.get("codex_hook_evidence")),
                "hook-review": (snapshot.get("codex_hook_review"), snapshot.get("codex_hook_events"),
                                (snapshot.get("codex_hook_evidence") or {}).get("review")),
                "hook-script": (snapshot.get("codex_hook_script"), (snapshot.get("codex_hook_evidence") or {}).get("script")),
                "enabled": set(snapshot["enabled"]) if "enabled" in snapshot else None,
                "packages": {(p["id"], p["version"], p["source"], p.get("latest_compatible")) for p in snapshot["packages"]},
                **{f"coverage:{name}": state for name, state in coverage.items()},
                **{f"tool:{name}": value for name, value in snapshot["tools"].items()
                   if captured and name in ("unity-cli", "unity-mcp", "codex")},
            }

        before, after = visible_fields(previous), visible_fields(snapshot)
        item["changed_fields"] = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
        return item

    @staticmethod
    def configured_implementation_tools(db, project_id=None):
        """汇总各工作区曾确认的配置。已报三工具但均待检查的项目返回空列表。"""
        scope = "AND project_id=?" if project_id is not None else ""
        params = (project_id,) if project_id is not None else ()
        rows = db.execute(f"""
            SELECT project_id, tool.key AS tool, MAX(tool.value='configured') AS configured
            FROM current_reports AS reports, json_each(reports.payload, '$.tools') AS tool
            WHERE kind='implementation' AND json_extract(payload,'$.stage')='workspace'
              {scope}
            GROUP BY project_id, tool.key ORDER BY project_id, tool.key
            """, params)
        configured = {}
        for row in rows:
            project_tools = configured.setdefault(row["project_id"], [])
            if row["configured"]:
                project_tools.append(row["tool"])
        return configured

    @staticmethod
    def snapshot_rows(db, project_id, page=None):
        """项目详情和分页沿用同一份采集时间排序。"""
        scope = "WHERE snapshot.project_id=:project AND snapshot.kind='snapshot'"
        query = f"""
            SELECT snapshot.id,snapshot.workspace,snapshot.observed_at,snapshot.received_at,snapshot.payload,
                   previous.payload AS previous_payload,previous.observed_at AS previous_observed_at
            FROM reports AS snapshot
            LEFT JOIN reports AS previous ON previous.rowid=(
                SELECT candidate.rowid FROM reports AS candidate
                WHERE candidate.kind='snapshot' AND candidate.project_id=snapshot.project_id
                  AND candidate.workspace=snapshot.workspace
                  AND (candidate.observed_at,candidate.received_at,candidate.rowid)
                      < (snapshot.observed_at,snapshot.received_at,snapshot.rowid)
                ORDER BY candidate.observed_at DESC,candidate.received_at DESC,candidate.rowid DESC LIMIT 1
            )
            {scope}
            ORDER BY snapshot.observed_at DESC,snapshot.received_at DESC,snapshot.rowid DESC
        """
        bindings = {"project": project_id}
        if page is None:
            return db.execute(f"{query} LIMIT 100", bindings), None
        return select_list_page(db, query, f"SELECT COUNT(*) FROM reports AS snapshot {scope}", bindings, page)

    def list_project_snapshots(self, project_id, page):
        """按项目分页读取环境快照，在同一数据库快照中计算总数。"""
        with self.connect() as db:
            db.execute("BEGIN")
            if db.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project_id,)).fetchone() is None:
                return None
            rows, pagination = self.snapshot_rows(db, project_id, page)
            return {"snapshots": list(map(self.decode_snapshot, rows)), "pagination": pagination}

    def project_detail(self, project_id):
        """从同一份数据库快照读取项目环境、实施进展和上报来源。"""
        with self.connect() as db:
            db.execute("BEGIN")
            project = db.execute("SELECT id,name,team,created_at,last_seen FROM projects WHERE id=? AND screened=0",
                                 (project_id,)).fetchone()
            if project is None:
                return None
            snapshots, _ = self.snapshot_rows(db, project_id)
            since = now() - RECENT_REPORT_DAYS * 86400
            tasks = db.execute("""
                SELECT workspace, observed_at, received_at, payload FROM project_events
                WHERE project_id=? AND kind='task' AND observed_at>=?
                ORDER BY observed_at DESC, received_at DESC, rowid DESC LIMIT 30
                """, (project_id, since))
            hook_activity = db.execute("""
                SELECT workspace, observed_at AS last_run, json_extract(payload,'$.framework') AS framework
                FROM (
                    SELECT workspace, observed_at, payload, ROW_NUMBER() OVER (
                        PARTITION BY workspace ORDER BY observed_at DESC, received_at DESC, rowid DESC
                    ) AS n FROM reports WHERE project_id=? AND kind='hook_activity'
                ) WHERE n=1 ORDER BY last_run DESC, workspace
                """, (project_id,))
            unity_mcp_connections = db.execute("""
                SELECT latest.workspace,MAX(latest.observed_at,COALESCE(k.observed_at,0)) AS observed_at,
                       latest.received_at,latest.payload FROM (
                    SELECT *, rowid AS report_order, ROW_NUMBER() OVER (
                        PARTITION BY workspace ORDER BY observed_at DESC,received_at DESC,rowid DESC
                    ) AS n FROM reports WHERE project_id=? AND kind='implementation'
                      AND json_extract(payload,'$.stage')='unity-mcp-connection'
                ) latest LEFT JOIN mcp_keepalive k ON k.project_id=latest.project_id
                      AND k.workspace=latest.workspace AND k.report_id=latest.id
                WHERE n=1 ORDER BY observed_at DESC,received_at DESC,report_order DESC
                """, (project_id,))
            _, snapshot_states = self.workspace_snapshots(db, project_id)
            # 成功和其余结果各取最近一条，保留早于当前结果的验证证据。
            outcomes = db.execute("""
                WITH facts AS (
                    SELECT rowid,workspace,observed_at,received_at,payload,
                           json_extract(payload,'$.stage') AS stage,
                           json_extract(payload,'$.outcome')='success' AS succeeded
                    FROM project_events WHERE project_id=:project AND kind='implementation'
                      AND (json_extract(payload,'$.stage') IN ('config-export','config-load','pipify-batch',
                           'plugpals-query','bundle-build','editor-module','table-ready')
                           OR (json_extract(payload,'$.stage')='player-build'
                               AND (json_extract(payload,'$.platform') IN ('Android','iOS')
                                    OR json_type(payload,'$.batch_mode') IS NOT NULL)
                               AND json_extract(payload,'$.build_kind') IN ('player','project')))
                    UNION ALL
                    SELECT id,workspace,last_used,last_received,last_fact,operation,outcome='success'
                    FROM project_rollups WHERE project_id=:project AND last_fact!=''
                )
                SELECT workspace,observed_at,received_at,
                       json_remove(payload,'$.attempt','$.sequence','$.milliseconds') AS payload FROM (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY stage,succeeded,workspace,
                            json_extract(payload,'$.framework'),json_extract(payload,'$.unity'),
                            CASE WHEN stage IN ('player-build','bundle-build') THEN json_extract(payload,'$.platform') END,
                            CASE WHEN stage IN ('plugpals-query','editor-module') THEN json_extract(payload,'$.step') END,
                            json_extract(payload,'$.build_kind'),json_extract(payload,'$.development'),
                            COALESCE(json_extract(payload,'$.batch_mode'),0)
                        ORDER BY observed_at DESC,received_at DESC,rowid DESC
                    ) AS n FROM facts
                ) WHERE n=1 ORDER BY observed_at DESC,received_at DESC,rowid DESC
                """, {"project": project_id})
            modules = list(map(dict, db.execute(f"""
                WITH tool_events AS ({implementation_events_sql("project_events")}), usage_events AS (
                    SELECT workspace,observed_at,json_extract(payload,'$.framework') AS framework,
                           json_extract(payload,'$.module') AS module,json_extract(payload,'$.outcome') AS outcome,
                           json_extract(payload,'$.operation') AS operation,json_extract(payload,'$.entry') AS entry,
                           CASE WHEN json_extract(payload,'$.source')='editor'
                                AND json_extract(payload,'$.operation')
                                    GLOB ('editor.' || json_extract(payload,'$.module') || '.export-*')
                                THEN 1 ELSE 0 END AS manual_export
                    FROM project_current_usage WHERE project_id=:project
                ), events AS (
                    SELECT workspace,observed_at,framework,
                           CASE WHEN operation IN ('nova.project.bundle.build-asset','nova.project.bundle.build-raw-file')
                                THEN 'asset' ELSE module END AS module,
                           CASE WHEN entry='skill' AND outcome='success' THEN 'executed' ELSE outcome END AS outcome,
                           1 AS usage_call,manual_export,
                           {MODULE_DEVELOPMENT_CALL} AS development_call,
                           0 AS play_session,0 AS play_calls
                    FROM usage_events
                    UNION ALL
                    SELECT workspace,observed_at,framework,
                           CASE module WHEN 'bundle' THEN 'asset' ELSE module END,
                           outcome,0,0,development_call,play_session,COALESCE(play_calls,0)
                    FROM tool_events WHERE project_id=:project
                    UNION ALL
                    SELECT workspace,last_used,framework,
                           CASE WHEN module='bundle' OR operation IN ('nova.project.bundle.build-asset','nova.project.bundle.build-raw-file')
                                THEN 'asset' ELSE module END,
                           CASE WHEN entry='skill' AND outcome='success' THEN 'executed' ELSE outcome END,
                           CASE WHEN entry IN ('editor-tool','play') THEN 0 ELSE reports END,
                           CASE WHEN entry='inspector' THEN reports ELSE 0 END,
                           development_calls,unmeasured_sessions,COALESCE(play_calls,0)
                    FROM project_rollups WHERE project_id=:project AND day>=:day_since
                ), recent AS (
                    SELECT workspace,framework,module,SUM(usage_call) AS count,SUM(play_session) AS play_sessions,
                           MAX(observed_at) AS last_use,
                           MAX(CASE WHEN outcome='success' THEN observed_at END) AS last_success,
                           SUM(CASE WHEN outcome IN ('failed','blocked') THEN usage_call ELSE 0 END) AS problems,
                           SUM(manual_export) AS manual_exports,
                           SUM(development_call) AS development_calls,SUM(play_calls) AS play_calls
                    FROM events WHERE observed_at>=:since
                    GROUP BY workspace,framework,module ORDER BY last_use DESC LIMIT 500
                ), summary_events AS (
                    SELECT * FROM events
                    UNION ALL
                    SELECT NULL,last_used,NULL,
                           CASE WHEN module='bundle' OR operation IN ('nova.project.bundle.build-asset','nova.project.bundle.build-raw-file')
                                THEN 'asset' ELSE module END,
                           CASE WHEN entry='skill' AND outcome='success' THEN 'executed' ELSE outcome END,0,0,0,0,0
                    FROM project_rollups WHERE project_id=:project AND day<:day_since
                    UNION ALL
                    SELECT NULL,last_use,NULL,module,NULL,0,0,0,0,0
                    FROM project_module_history WHERE project_id=:project
                    UNION ALL
                    SELECT NULL,last_success,NULL,module,'success',0,0,0,0,0
                    FROM project_module_history WHERE project_id=:project AND last_success>0
                )
                SELECT * FROM recent
                UNION ALL
                SELECT NULL,NULL,COALESCE(aliases.value,evidence.module),
                       SUM(CASE WHEN observed_at>=:since THEN usage_call ELSE 0 END),
                       SUM(CASE WHEN observed_at>=:since THEN play_session ELSE 0 END),
                       MAX(observed_at) AS last_use,
                       MAX(CASE WHEN outcome='success' THEN observed_at END) AS last_success,
                       SUM(CASE WHEN observed_at>=:since AND outcome IN ('failed','blocked') THEN usage_call ELSE 0 END),
                       SUM(CASE WHEN observed_at>=:since THEN manual_export ELSE 0 END),
                       SUM(CASE WHEN observed_at>=:since THEN development_call ELSE 0 END),
                       SUM(CASE WHEN observed_at>=:since THEN play_calls ELSE 0 END)
                FROM summary_events AS evidence
                LEFT JOIN json_each(:module_aliases) AS aliases ON aliases.key=evidence.module
                GROUP BY COALESCE(aliases.value,evidence.module)
                """, {"project": project_id, "since": since, "day_since": compact_usage.window_start(now(), RECENT_REPORT_DAYS), "module_aliases": encoded(MODULE_ALIASES)})))
            upgrade_issues = db.execute("""
                SELECT workspace,observed_at,received_at,issue_id,payload FROM (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY workspace,json_extract(payload,'$.framework')
                        ORDER BY observed_at DESC,received_at DESC,rowid DESC
                    ) AS n FROM reports WHERE project_id=? AND kind='issue'
                        AND json_extract(payload,'$.area') IN ('editor-compilation','package-import')
                ) WHERE n=1 ORDER BY observed_at DESC LIMIT 100
                """, (project_id,))
            archived_play_at = db.execute("SELECT COALESCE(MAX(last_play),0) FROM project_module_history WHERE project_id=?",
                                          (project_id,)).fetchone()[0]
            identifiers = dict(db.execute("""SELECT field,value FROM project_settings
                WHERE project_id=? AND field!='' ORDER BY field""", (project_id,)))
            return {"project": dict(project), "snapshots": list(map(self.decode_snapshot, snapshots)),
                    "application_identifiers": identifiers or None,
                    "snapshot_states": snapshot_states,
                    "tasks": list(map(self.decode, tasks)), "hook_activity": list(map(dict, hook_activity)),
                    "archived_play_at": archived_play_at,
                    "unity_mcp_connections": list(map(self.decode, unity_mcp_connections)),
                    "implementation": [dict(workspace=r["workspace"], observed_at=r["observed_at"],
                                            received_at=r["received_at"], data=json.loads(r["payload"]))
                                       for r in self.latest_workspace_reports(db, project_id=project_id,
                                                                              implementation=True).fetchmany(400)],
                    "configured_tools": self.configured_implementation_tools(db, project_id).get(project_id, []),
                    "implementation_outcomes": list(map(self.decode, outcomes)),
                    "module_evidence": [row for row in modules if row["workspace"] is not None],
                    "project_module_evidence": [row for row in modules if row["workspace"] is None],
                    "tracks_verification": self.tracks_verification(db, project_id, since),
                    "upgrade_issues": list(map(self.decode, upgrade_issues))}

    @staticmethod
    def tracks_verification(db, project_id, since):
        """近 30 天的 Tracks 汇总生成沿用开发调用去重，只给同次执行补充验证状态。"""
        args = {"project": project_id, "since": since, "operation": "nova.project.tracks.generate-registry"}
        executions = db.execute("""
            SELECT workspace,framework,operation_id,observed_at,outcome FROM project_entries
            WHERE project_id=:project AND module='tracks' AND operation=:operation AND entry='action'
              AND observed_at>=:since
            UNION ALL
            SELECT workspace,framework,CASE WHEN linked THEN operation_id END,observed_at,outcome
            FROM project_rollup_actions WHERE project_id=:project AND module='tracks' AND operation=:operation
              AND observed_at>=:since
            """, args).fetchall()
        if not executions:
            return []
        checks = {}
        for row in db.execute("""
            SELECT workspace,observed_at,json_extract(payload,'$.framework') AS framework,
                   json_extract(payload,'$.receipt') AS receipt,json_extract(payload,'$.outcome') AS outcome
            FROM project_events WHERE project_id=:project AND kind='workflow' AND observed_at>=:since
              AND json_extract(payload,'$.operation')=:operation AND json_extract(payload,'$.stage')='verify'
              AND json_extract(payload,'$.reason') IS NOT 'mcp-tool-error'
              AND (json_extract(payload,'$.source')='codex' OR (json_extract(payload,'$.source')='editor'
                   AND json_extract(payload,'$.trace')=json_extract(payload,'$.receipt')))
              AND framework NOT IN ('','unknown') AND receipt IS NOT NULL
              AND outcome IN ('success','partial','failed','blocked','cancelled')
            """, args):
            checks.setdefault((row["workspace"], row["framework"], row["receipt"]), []).append(row)
        summary = {}
        for row in executions:
            key = row["workspace"], row["framework"], row["operation_id"]
            state, latest = latest_action_verification(row["operation_id"], row["observed_at"], checks.get(key, ()))
            if not latest:
                state = "execute-" + row["outcome"] if row["outcome"] in ("failed", "blocked", "cancelled") else "not-observed"
            at = latest[0]["observed_at"] if latest else row["observed_at"]
            group = summary.setdefault(state, {"state": state, "count": 0, "last_at": at})
            group["count"] += 1
            group["last_at"] = max(group["last_at"], at)
        return sorted(summary.values(), key=lambda group: (-group["last_at"], group["state"]))

    def project_snapshot(self, project_id, report_id):
        """读取归属当前项目的单份环境快照。"""
        with self.connect() as db:
            row = db.execute("""SELECT r.payload FROM reports r JOIN projects p ON p.id=r.project_id AND p.screened=0
                WHERE r.project_id=? AND r.id=? AND r.kind='snapshot'""", (project_id, report_id)).fetchone()
            return json.loads(row["payload"]) if row is not None else None

    @staticmethod
    def issue_evidence(db, issue, through, projects_only):
        """按记录时间倒序汇总全部可见工作区，原文仍只返回最近 200 条。"""
        reports = db.execute("""
            SELECT r.project_id,p.name,r.workspace,r.observed_at,r.received_at,r.payload
            FROM current_reports r JOIN projects p ON p.id=r.project_id
            WHERE r.issue_id=? AND r.kind='issue'
            ORDER BY r.observed_at DESC,r.received_at DESC,r.rowid DESC
            """, (issue["id"],))
        occurrences, scopes, compilation_projects = [], {}, set()
        owner, fixed = issue["package_id"], issue["fixed_version"]
        for row in reports:
            report = Database.decode(row)
            data = report["data"]
            package, error = issue_report_details(data)
            if not projects_only and len(occurrences) < 200:
                report.update(package=package, error_log=error)
                occurrences.append(report)
            if data["area"] == "editor-compilation":
                compilation_projects.add(row["project_id"])
            scope = row["project_id"], row["workspace"]
            version = package["version"] if package and package["id"] == owner else None
            if scope not in scopes:
                scopes[scope] = dict(latest=report, reported_version=version, occurrences=0,
                                     reported_versions={}, recurrence=None)
            item = scopes[scope]
            item["reported_versions"][version] = None
            item["occurrences"] += 1
            if (issue["recurred"] and (not item["recurrence"] or item["recurrence"]["log"])
                    and row["observed_at"] > issue["handled_through"]
                    and (not fixed or package_reaches_fix(package, owner, fixed))):
                evidence = {e["source"]: e["detail"] for e in data["evidence"]}
                log = compilation_review.origin(data, evidence) in compilation_review.LOGS
                if not log or not item["recurrence"]:
                    item["recurrence"] = dict(version=version, at=row["observed_at"], log=log)
        for item in scopes.values():
            item["reported_versions"] = list(item["reported_versions"])
        return occurrences, scopes, compilation_review.workflows(db, compilation_projects, through)

    def issue_detail(self, issue_id, *, workspace_frameworks=None, projects_only=False):
        """从同一数据库快照读取维护状态、受影响项目、发生记录和处理备注。"""
        through = now()
        with self.connect() as db:
            db.execute("BEGIN")
            issue = db.execute(f"""
                SELECT id,area,title,{MAINTAINER_ISSUE_STATUS} AS status,assignee,duplicate_of,fixed_version,package_id,handled_through,
                       revision,first_seen,{ISSUE_DISPLAY_AT} AS last_seen,{ISSUE_RECURRED} AS recurred,{ISSUE_LATEST_PAYLOAD} AS latest_payload
                FROM issues i WHERE id=? AND code!=? AND EXISTS (
                    SELECT 1 FROM current_reports visible WHERE visible.issue_id=i.id AND visible.kind='issue')
                """, (issue_id, RETIRED_SDK_ISSUE)).fetchone()
            if issue is None:
                return None
            summary = issue_summary(issue)
            summary.pop("handled_through")
            if summary["recurred"]:
                summary["recurrence_receipt"] = recurrence_receipt(db, issue_id)
            occurrences, scopes, events = self.issue_evidence(db, issue, through, projects_only)
            projects = issue_project_rows(db, issue, scopes, events, through, workspace_frameworks)
            if projects_only:
                return dict(projects=projects, fixed_version=issue["fixed_version"], package_id=issue["package_id"])
            history = db.execute(f"""
                SELECT actor,{MAINTAINER_ISSUE_STATUS} AS status,note,created_at FROM history
                WHERE issue_id=? ORDER BY id DESC LIMIT 100
                """, (issue_id,))
            for occurrence in occurrences:
                review = compilation_review.observation(occurrence, events)
                if review:
                    occurrence["compilation"] = review
            return {"issue": summary, "projects": projects, "occurrences": occurrences,
                    "history": list(map(dict, history))}

    def project_issue(self, project_id, issue_id):
        with self.connect() as db:
            row = db.execute("""
                SELECT i.id,target.status,target.fixed_version,i.duplicate_of
                FROM issues i JOIN issues target ON target.id=COALESCE(i.duplicate_of,i.id)
                WHERE i.id=? AND i.code!=? AND target.code!=?
                  AND EXISTS (SELECT 1 FROM reports r WHERE r.issue_id=target.id AND r.project_id=?
                              AND r.kind='issue' AND COALESCE(json_extract(r.payload,'$.code'),'')!=?)
                """, (issue_id, RETIRED_SDK_ISSUE, RETIRED_SDK_ISSUE, project_id, RETIRED_SDK_ISSUE)).fetchone()
            return dict(row) if row is not None else None

    def delete_issue(self, issue_id):
        """在同一事务中删除问题、发生记录及处理记录。"""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM current_reports WHERE issue_id=? AND kind='issue' LIMIT 1",
                           (issue_id,)).fetchone() is None:
                return False
            return bool(self._delete_issue_records(db, [issue_id]))

    @staticmethod
    def _delete_issue_records(db, ids):
        """按所选编号清理发生与处理记录，同时解除指向这些问题的旧合并链接。"""
        slots = ",".join("?" for _ in ids)
        db.execute(f"DELETE FROM reports WHERE issue_id IN ({slots})", ids)
        db.execute(f"DELETE FROM history WHERE issue_id IN ({slots})", ids)
        db.execute(f"UPDATE issues SET duplicate_of=NULL,revision=revision+1 WHERE duplicate_of IN ({slots})", ids)
        deleted = db.execute(f"DELETE FROM issues WHERE id IN ({slots})", ids).rowcount
        if deleted:
            db.execute("UPDATE issue_sequence SET last_id=MAX(last_id,?)", (max(ids),))
        return deleted

    def update_issue(self, issue_id, update, actor):
        """单条快速处理与批量处理共用版本检查和历史记录写入。"""
        return self.manage_issues({issue_id: update["revision"]}, update, actor) is not None

    def manage_issues(self, revisions, changes, actor, *, compilation=None):
        """锁定所选问题并核对全部版本；changes 为 None 时删除，否则逐条保留未指定的字段。"""
        ids = list(revisions)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            # 同一编号追加上报时不会改变人工处理版本，需另查打开分组时的接收进度。
            if compilation:
                visible = db.execute("""
                    SELECT r.issue_id,MAX(a.id) AS latest,MAX(r.project_id=?) AS in_project
                    FROM current_reports r JOIN activity_receipts a
                      ON a.project_id=r.project_id AND a.report_id=r.id
                    JOIN issues i ON i.id=r.issue_id
                    WHERE r.issue_id IN (SELECT value FROM json_each(?))
                      AND r.kind='issue' AND i.area='editor-compilation'
                    GROUP BY r.issue_id
                    """, (compilation["project_id"], encoded(ids))).fetchall()
                if len(visible) != len(ids) or any(not row["in_project"] or row["latest"] > compilation["through"]
                                                   for row in visible):
                    raise Conflict("所选编译问题有新记录或归属已变更，整批未保存。请刷新后重新核对。")
            rows = db.execute(f"""
                SELECT id,status,assignee,duplicate_of,revision,fixed_version,handled_through,
                       {ISSUE_ELIGIBLE_AT} AS eligible_at,{ISSUE_RECURRED} AS recurred
                FROM issues i WHERE id IN (SELECT value FROM json_each(?)) AND code!=? AND EXISTS (
                    SELECT 1 FROM current_reports visible WHERE visible.issue_id=i.id AND visible.kind='issue')
                """, (encoded(ids), RETIRED_SDK_ISSUE)).fetchall()
            if len(rows) != len(ids):
                return None
            for row in rows:
                if row["revision"] != revisions[row["id"]]:
                    raise Conflict(f"问题 #{row['id']} 已被更新，请刷新列表后重试。")
                if changes is not None and row["duplicate_of"] is not None:
                    raise Conflict(f"问题 #{row['id']} 已合并，请在合并目标上继续处理。")
            if changes is None:
                return self._delete_issue_records(db, ids)
            stamp = now()
            confirmed = changes.get("confirmed_receipt")
            reviewed = set()
            note = changes.get("note", "")
            if confirmed is not None:
                row = rows[0]
                if changes.get("fixed_version", row["fixed_version"]) != row["fixed_version"]:
                    raise Conflict("请先保存修复版本，再核对新发生记录。")
                if not row["recurred"] or recurrence_receipt(db, row["id"]) != confirmed:
                    raise Conflict("发生记录已更新，请重新打开问题核对。")
                reviewed.add(row["id"])
            if compilation and compilation.get("confirm_recurred"):
                reviewed.update(row["id"] for row in rows if row["recurred"])
            updates = []
            for row in rows:
                status = changes.get("status", row["status"])
                through = row["handled_through"]
                if row["id"] in reviewed:
                    # 客户端时钟可能稍快，显式核对至少覆盖维护者看到的那次发生。
                    through = max(stamp, row["eligible_at"])
                elif status == "closed" and row["status"] != "closed":
                    through = stamp
                elif status != "closed":
                    through = None
                updates.append((status, changes.get("assignee", row["assignee"]), through,
                                changes.get("fixed_version", row["fixed_version"]), row["id"]))
            db.executemany("""
                UPDATE issues SET status=?,assignee=?,handled_through=?,fixed_version=?,revision=revision+1 WHERE id=?
                """, updates)
            if "fixed_version" in changes and changes["fixed_version"] != rows[0]["fixed_version"]:
                refresh_last_at_fix(db, rows[0]["id"])
                version_note = "修复版本：" + (changes["fixed_version"] or "已清除")
                note = version_note + ("\n" + note if note else "")
            reviewed_note = "已核对本次新发生，保持已处理。" + ("\n" + note if note else "")
            db.executemany("INSERT INTO history (issue_id,actor,status,note,created_at) VALUES (?,?,?,?,?)",
                           ((issue_id, actor, status, reviewed_note if issue_id in reviewed else note, stamp)
                            for status, _, _, _, issue_id in updates))
            return len(rows)
