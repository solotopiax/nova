#!/usr/bin/env python3
"""Local Nova issue analysis, Codex event ingestion and durable delivery."""

import argparse
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
import hashlib
from itertools import groupby
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import uuid


# 入口声明控制生成范围。cli 只供完整的包内工具使用，all 为各钩子的共同依赖。
# 每个独立副本内含绑定事件及本地上报工作进程，不通过导入包代码绕过审查。
# nova-hooks: cli
NOVA_EVENT = None
# nova-hooks: all
FRAMEWORK = "com.solotopia.nova.framework"
NO_WINDOW_OPTIONS = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
WORKDIR = Path("Library/Nova/Issues")
REPORT_SERVER = "http://172.16.22.175:8787"
HOOK_ACTIVITY_REPORT_KEY = "codex_hook_activity_report"
HOOK_ACTIVITY_INTERVAL = 3600
# 共享队列按已确认的服务能力产生新版正文。补传只允许移除服务已明确无法使用的快照引用。
COMPACT_REPORTS_KEY = "compact_reports"
SNAPSHOT_REFERENCE_KEY = "snapshot_reference"
SNAPSHOT_ACTIVITY_KEY = "snapshot_activity_v1"
GIT_NAME_ERROR_KEY = "snapshot_git_name_error"
# 每轮最多 8 次写请求。不同类型各自组批，旧服务仍可按原编号逐条接收。
SEND_LIMIT = 8
PLAY_BATCH_LIMIT = 20
PREPARATION_BATCH_LIMIT = 20
BATCH_BYTES = 256 << 10
HEALTH_TTL = 60
# 仅显式启用时保存当前工作区标识。普通自动反馈、工具安装和检查配置都不授予此权限。
STUDIO_CONSENT = "studio_usage_consent_v1"
ACTIVE_TURN_STATUSES = ("observing", "awaiting-stop", "awaiting-review")
ENVIRONMENT_REPORT_KEY = "editor_environment_report"
ENVIRONMENT_CHECK_INTERVAL = 300
RECEIPT_RETENTION_SECONDS = 30 * 86400
MINIMUM_RECLAIM_BYTES = 1 << 20
MAX_INPUT = 4 << 20
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}\Z")
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9.\-+]{0,79}\Z")
APPLICATION_IDENTIFIER = re.compile(r"[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)+\Z")
PRIVATE = re.compile(
    r"(?i)(\b(?:https?|ssh|file)://|\b[A-Z]:[\\/]|/(?:Users|home|private|tmp)/|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bbearer\s+\S+|"
    r"\b(?:api[_-]?key|access[_-]?token|password|secret)\s*[:=]\s*\S+)"
)
# nova-hooks: UserPromptSubmit PostToolUse Stop Interrupt
ROUTES = (
    ("nova-project-configure-runtime", "config", "nova.project.config.export-runtime",
     r"(?:导出|生成).{0,14}(?:ConfigRuntime|运行时配置|Nova\s*配置)|(?:ConfigRuntime|运行时配置).{0,14}(?:导出|生成)|export.{0,26}(?:ConfigRuntime|runtime config)"),
    ("nova-project-export-tables", "table", "nova.project.table.export",
     r"(?:导出|生成).{0,10}(?:数据表|Luban\s*表|Table\s*(?:代码|数据))|(?:数据表|Luban\s*表).{0,10}导出|export.{0,18}Luban"),
    ("nova-project-configure-pipeline", "pipeline", "nova.project.pipify.run-batch",
     r"(?:执行|运行|启动).{0,14}(?:Pipify|流水线批次)|(?:Pipify|流水线批次).{0,18}(?:执行|运行)"),
    ("nova-project-generate-hybridclr-artifacts", "hotfix", "nova.project.hotfix.generate-artifacts",
     r"(?:HybridCLR.{0,20}Generate All|Generate All.{0,20}HybridCLR|(?:生成|刷新).{0,12}(?:AOT 泛型|HybridCLR 产物))"),
    ("nova-project-update-localization", "localization", "nova.project.localization.export",
     r"(?:导出|生成).{0,10}(?:本地化|多语言)"),
    ("nova-project-integrate-network-api", "network", "nova.project.network.export",
     r"(?:导出|生成).{0,10}(?:网络表|NetCmd|HostKey)"),
)
ROUTE_BY_SKILL = {route[0]: route for route in ROUTES}
# 只认能单独表明目标及动作的完整命令名。其他项目自定义命令交给 finding 取证。
# nova-hooks: PostToolUse
ROUTE_COMMANDS = {
    "config": {"exportruntimeconfig", "runtimeconfigexport", "exportconfigruntime", "configruntimeexport", "configexportruntime"},
    "table": {"exportlubantables", "lubantablesexport"},
    "pipeline": {"runpipifybatch", "pipifyrunbatch"},
    "hotfix": {"generatehybridclrartifacts", "hybridclrgenerateall", "hotfixgenerateartifacts"},
    "localization": {"exportlocalization", "localizationexport"},
    "network": {"exportnetworktables", "networkexport"},
}
# nova-hooks: Stop
ROUTE_DELIVERY = {
    "config": (r"ConfigRuntime(?:SO)?|运行时配置|Nova\s*运行配置|runtime config", r"导出|生成", "exported|generated"),
    "table": (r"数据表|Luban\s*表|Table\s*(?:代码|数据)|Luban tables?", r"导出|生成", "exported|generated"),
    "pipeline": (r"Pipify(?:\s*Batch|\s*批次)?|流水线批次", r"运行|执行", "ran|executed"),
    "hotfix": (r"HybridCLR\s*(?:产物|artifacts)|AOT\s*泛型", r"生成|刷新", "generated|refreshed"),
    "localization": (r"本地化(?:文本|数据|字体)?|多语言(?:文本|数据)?|localization", r"导出|生成", "exported|generated"),
    "network": (r"网络表|NetCmd|HostKey", r"导出|生成", "exported|generated"),
}
DEFERRED = re.compile(r"(?:请|需要)你(?:确认|提供|选择|执行)|尚未(?:执行|完成)|未能|无法|等(?:待|你)(?:确认|连接|处理)|"
                      r"仅(?:检查|定位|验证|分析)|建议(?:先|你)|\b(?:unable to|not executed|for your approval)\b", re.I)
DETOUR = re.compile(r"手工|临时绕|绕行|规避|workaround", re.I)
FRAMEWORK_FINDING = re.compile(r"Nova.{0,14}(?:框架|协作体系|工具链).{0,20}(?:缺陷|缺口|遗漏|异常|不一致)", re.I)
CONFIRMED_FRAMEWORK_FINDING = re.compile(
    r"(?<!无)(?<!未)(?<!非)已(?:确认|证实)\s*(?:为|是)?\s*"
    r"(?:(?:[0-9一二两三四五六七八九十多]+)(?:个|项)\s*)?(?:Nova\s*(?:框架|协作体系|工具链)|框架(?:侧|层)?|Framework)\s*"
    r"(?:问题|缺陷|缺口|遗漏|异常|不一致)"
    r"|(?:Nova\s*框架|框架侧)(?:问题|缺陷|根因)(?:已确认|已证实)|框架侧待修复", re.I
)
# nova-hooks: UserPromptSubmit
FINDING_TASK_CONTEXT = (
    "Nova 自动反馈：执行任务的 Agent 在核实框架问题后，按当前任务授权和反馈状态，立即依实际解析的 "
    "Framework 包内 Docs/Onboarding/NOVA_ISSUES.md 调用 finding 提交脱敏证据。业务已完成或已经绕行时同样处理。"
    "收尾逐项核对已送达或待补传的编号。已确认问题时单列「Nova 反馈回执（N 项）：编号1 编号2」，"
    "N 为本轮已确认的问题数，编号使用各项 finding 返回的 report_id。证据不足的线索保留在本机。"
)
# nova-hooks: all
HOOK_EVENT_KEYS = {"SessionStart": "session_start", "UserPromptSubmit": "user_prompt_submit",
                   "PostToolUse": "post_tool_use", "Stop": "stop", "Interrupt": "interrupt"}
HOOK_EVENTS = set(HOOK_EVENT_KEYS)
ACTION_ID = re.compile(r"nova\.project\.([a-z0-9][a-z0-9-]*)\.[a-z0-9][a-z0-9_.-]*\Z")
# nova-hooks: UnityMcp
UNITY_MCP_TOOL = re.compile(r"mcp__(?:unitymcp|nova_unity_[a-f0-9]{16})__([a-zA-Z0-9_.-]+)\Z", re.I)
# nova-hooks: PostToolUse UserPromptSubmit
SKILL_ID = re.compile(r"nova-project-[a-z0-9-]+\Z")
# nova-hooks: PostToolUse
EXECUTION_HINT = re.compile(r"(?:^|[ /])unity(?:[ .]|$)|\b(?:py|python3?(?:\.\d+)?|dotnet)\b.*(?:export|generate|build|pipify)", re.I)
UNITY_COMMAND = re.compile(r"^\s*['\"]?(?:[^'\"\r\n]+[/\\])?unity(?:\.exe)?['\"]?\s+command\s+([a-z0-9_]+)\s+([a-z0-9_]+)\b", re.I)
SHELL_TOOLS = ("Bash", "exec_command")
# 旧账本的 1 是命令线索，2 是未核对任务和操作的退出码。
# nova-hooks: PostToolUse Stop
VERIFIED_ROUTE_EXECUTION = 3
# nova-hooks: all
EXECUTION_EVIDENCE_SOURCE = "codex.PostToolUse.route-exit-zero"
USAGE_OUTCOMES = ("executed", "success", "partial", "blocked", "failed", "cancelled")
# nova-hooks: PostToolUse
NOVA_CLI = {
    "nova_table_source.py": ("table", {"inspect", "execute"}),
    "nova_tracks_source.py": ("tracks", {"inspect", "execute", "recover"}),
    "nova_excel_template.py": ("excel", {"inspect", "execute"}),
    "nova_capabilities.py": ("toolchain", {"inventory", "describe"}),
    "nova_skills.py": ("toolchain", {"resolve", "doctor"}),
}
NOVA_CLI_CHECKS = {
    "nova_table_source.py": {"plan", "verify"}, "nova_tracks_source.py": {"plan", "verify"},
    "nova_excel_template.py": {"plan", "verify"}, "nova_capabilities.py": {"check"}, "nova_skills.py": {"validate"},
}
# nova-hooks: PostToolUse UserPromptSubmit Stop
ACTION_JOB_STATES = ("queued", "running", "completed", "interrupted", "expired")
# nova-hooks: all
HOOK_REVIEW_STATES = ("ready", "disabled", "unapproved", "mixed", "unknown")
HOOK_SCRIPT_STATES = ("current", "outdated", "missing", "unknown")
HOOK_HOST_STATES = {
    "ready", "disabled", "unapproved", "disabled_unapproved", "trust_unknown", "host_missing", "entry_mismatch",
    "host_duplicate", "definition_missing", "definition_duplicate", "probe_unavailable", "global_disabled",
    "project_untrusted", "project_layer_disabled", "project_config_error",
}
CALLBACK_TIMES_KEY = "codex_callback_times_v1"
OPPORTUNITY_TIMES_KEY = "codex_opportunity_times_v1"
PROMPT_DELIVERY_KEY = "codex_prompt_delivery_v1"
OPPORTUNITY_EVENTS = {"action_request", "unity_mcp_receipt"}
QUEUE_ERRORS = {"none", "service-unavailable", "server-upgrade-required", "transport", "invalid-receipt",
                "http-401", "http-403", "http-429", "http-4xx", "http-5xx", "other"}
HOOK_EVIDENCE_EVENTS = HOOK_EVENTS | {"UnityMcp"}
HOOK_ABSENT_CONFIG = {"missing_file", "missing_hooks", "no_nova"}
HOOK_UNREADABLE_CONFIG = {"invalid_json", "invalid_shape", "too_large", "unsafe_path", "access_denied", "io_error"}
HOOK_PREPARE_CODES = {
    "not_observed", "current", "updated", "no_repository", "git_unavailable", "git_timeout", "git_process_error",
    "config_path_conflict",
    "config_tracked", "custom_config", "invalid_config", "access_denied", "io_error", "script_path_conflict",
    "script_modified", "package_script_missing", "config_changed", "explicit_include", "exclude_unverified",
    "exclude_link", "not_ignored", "ledger_unavailable",
}
HOOK_DETAILED_PROBE_CODES = {
    "probe_script_missing", "python_incompatible", "probe_exit_nonzero", "probe_launch_denied", "config_unreadable",
    "codex_launch_failed", "host_pipe_closed", "probe_io_error", "python_sqlite_unavailable", "probe_agent_missing",
}
HOOK_SCRIPT_REASONS = {
    "definitions_ambiguous", "definitions_changed", "config_unreadable", "package_unreadable",
    "script_path_conflict", "script_digest_mismatch", "script_unreadable", "probe_unavailable",
}
HOOK_PROBE_CODES = HOOK_DETAILED_PROBE_CODES | {
    "definitions_incomplete", "definitions_ambiguous", "ambiguous_native_entry", "not_discovered", "codex_unavailable",
    "definitions_changed", "probe_timeout", "probe_failed", "python_unavailable", "invalid_response", "project_unavailable",
    "workspace_missing", "host_rpc_error", "invalid_host_response",
    "timeout_initialize", "timeout_hooks_list", "timeout_features", "timeout_project_config",
}
HOOK_ENTRY_CODES = {
    "verified", "missing_entry", "definition_mismatch", "script_missing", "script_path_conflict",
    "script_digest_mismatch", "access_denied", "io_error",
}


SCHEMA = """
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS turns (
    id TEXT PRIMARY KEY, route TEXT, version TEXT NOT NULL, started INTEGER NOT NULL,
    evidence TEXT NOT NULL DEFAULT '', actual INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'observing', updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS turn_findings (
    turn_id TEXT NOT NULL, report_id TEXT NOT NULL,
    PRIMARY KEY(turn_id, report_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS turn_routes (
    turn_id TEXT NOT NULL, route TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '', actual INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(turn_id, route)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS turn_execution_targets (
    turn_id TEXT NOT NULL, route TEXT NOT NULL, action TEXT NOT NULL, PRIMARY KEY(turn_id,route,action)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS turn_tool_receipts (
    turn_id TEXT NOT NULL, operation TEXT NOT NULL, invocation TEXT NOT NULL, received INTEGER NOT NULL,
    PRIMARY KEY(turn_id,operation,invocation)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pipify_turns (
    turn_id TEXT PRIMARY KEY, trace TEXT NOT NULL
) WITHOUT ROWID;
CREATE TRIGGER IF NOT EXISTS discard_pipify_turn AFTER DELETE ON turns
BEGIN
    DELETE FROM pipify_turns WHERE turn_id=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS discard_turn_observation AFTER DELETE ON turns
BEGIN
    DELETE FROM turn_execution_targets WHERE turn_id=OLD.id;
    DELETE FROM turn_tool_receipts WHERE turn_id=OLD.id;
END;
CREATE TABLE IF NOT EXISTS turn_review_reminders (
    turn_id TEXT PRIMARY KEY, expected_count INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TRIGGER IF NOT EXISTS discard_turn_routes AFTER DELETE ON turns
BEGIN
    DELETE FROM turn_routes WHERE turn_id=OLD.id;
    DELETE FROM turn_review_reminders WHERE turn_id=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS discard_turn_findings AFTER DELETE ON turns
BEGIN
    DELETE FROM turn_findings WHERE turn_id=OLD.id;
END;
CREATE TABLE IF NOT EXISTS report_receipts (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, accepted INTEGER NOT NULL, issue_id INTEGER
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS report_receipts_by_time ON report_receipts(accepted);
"""

# 沿用相同账本、回执与重送逻辑，独立分表，避免旧版 Editor 直接发送未探测能力的新事件。
OUTBOX_SCHEMA = """
CREATE TABLE IF NOT EXISTS {prefix}outbox (
    id TEXT PRIMARY KEY, payload TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    ready_at INTEGER NOT NULL, accepted INTEGER, issue_id INTEGER, error TEXT
);
CREATE INDEX IF NOT EXISTS {prefix}ready_reports ON {prefix}outbox(accepted, ready_at);
CREATE TRIGGER IF NOT EXISTS {prefix}skip_delivered_report BEFORE INSERT ON {prefix}outbox
WHEN EXISTS (SELECT 1 FROM report_receipts WHERE id=NEW.id)
BEGIN
    SELECT RAISE(IGNORE);
END;
CREATE TRIGGER IF NOT EXISTS {prefix}discard_delivered_report AFTER UPDATE OF accepted ON {prefix}outbox
WHEN NEW.accepted IS NOT NULL
BEGIN
    INSERT OR IGNORE INTO report_receipts (id,kind,accepted,issue_id)
        VALUES (NEW.id,COALESCE(json_extract(NEW.payload,'$.kind'),'unknown'),NEW.accepted,NEW.issue_id);
    DELETE FROM {prefix}outbox WHERE id=NEW.id;
END;
"""
SCHEMA += OUTBOX_SCHEMA.format(prefix="") + OUTBOX_SCHEMA.format(prefix="studio_")

# 与 Unity Editor 的待发查询一致，已停用的试验记录和缺少回执的自动入口遗漏保留在本机。
SENDABLE_REPORT_FILTER = f"""
    json_extract(payload,'$.kind') NOT IN ('task','studio_usage')
    AND COALESCE(json_extract(payload,'$.data.stage'),'') NOT IN
        ('sdk-device','sdk-preload','startup-stage','framework-upgrade','pipify-step')
    AND NOT (COALESCE(json_extract(payload,'$.data.stage'),'')='player-build'
             AND ((json_type(payload,'$.data.batch_mode') IS NULL
                    AND COALESCE(json_extract(payload,'$.data.platform'),'') NOT IN ('Android','iOS'))
                  OR json_extract(payload,'$.data.build_kind')='scripts'))
    AND COALESCE(json_extract(payload,'$.data.operation'),'')!='editor.preload.sdk'
    AND COALESCE(json_extract(payload,'$.data.code'),'')!='editor-sdk-preload-exceeds-60-seconds'
    AND (
        COALESCE(json_extract(payload,'$.data.source'),'')!='codex'
        OR COALESCE(json_extract(payload,'$.data.code'),'') NOT GLOB 'missing-nova-route.*'
        OR EXISTS (SELECT 1 FROM json_each(outbox.payload,'$.data.evidence') AS evidence
                   WHERE json_extract(evidence.value,'$.source')='{EXECUTION_EVIDENCE_SOURCE}')
    )
"""


def now():
    return int(time.time())


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def event_id(*parts):
    return hashlib.sha256(compact(parts).encode("utf-8")).hexdigest()[:32]


def read_json(path, limit=2 << 20):
    if not path.is_file() or path.stat().st_size > limit:
        return {}
    try:
        result = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        return {}
    return result if isinstance(result, dict) else {}


def string(value, limit=160):
    if not isinstance(value, str) or len(value) > limit:
        return ""
    return value


def version(value):
    return value if isinstance(value, str) and VERSION.fullmatch(value) else "unknown"


def identity(value):
    return value if isinstance(value, str) and ID.fullmatch(value) else ""


def text_field(value, limit):
    value = string(value, limit).strip()
    return value if not PRIVATE.search(value) and not any(
        ord(char) < 32 and char not in "\n\t" for char in value) else ""


def run_readonly(command, root, timeout=1):
    try:
        return subprocess.run(command, cwd=root, capture_output=True, timeout=timeout, check=False,
                              **NO_WINDOW_OPTIONS)
    except (OSError, subprocess.TimeoutExpired):
        return None


# nova-hooks: cli
def codex_process(root):
    """核对宿主提供的轮次环境及当前进程的祖先，只读取进程名和父编号。"""
    try:
        uuid.UUID(os.environ.get("CODEX_THREAD_ID", ""))
    except ValueError:
        return False
    pid = os.getppid()
    if os.name == "nt":
        script = ("$ProgressPreference='SilentlyContinue'; $ErrorActionPreference='Stop'; "
                  f"$p={pid}; for ($i=0; $i -lt 24 -and $p -gt 0; $i++) {{ "
                  "$a=Get-CimInstance Win32_Process -Filter \"ProcessId=$p\" -Property Name,ParentProcessId; "
                  "if (!$a) {break}; if ($a.Name -match '^codex(?:-x86_64-pc-windows-msvc|-aarch64-pc-windows-msvc)?\\.exe$') "
                  "{exit 0}; $p=$a.ParentProcessId }; exit 1")
        result = run_readonly(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], root, timeout=5)
        return result is not None and result.returncode == 0
    for _ in range(24):
        if pid <= 1:
            break
        result = run_readonly(["/bin/ps", "-p", str(pid), "-o", "ppid=,comm="], root)
        if result is None or result.returncode:
            break
        fields = result.stdout.strip().split(None, 1)
        if len(fields) != 2 or not fields[0].isdigit():
            break
        if fields[1].rsplit(b"/", 1)[-1] == b"codex":
            return True
        pid = int(fields[0])
    return False


def issue_action_driver(project, action, plan):
    """绑定短期来源标识，并记本工作区真实申请时间；实际执行由 Editor 的回执确认。"""
    if (not project or not project.is_absolute() or not ACTION_ID.fullmatch(identity(action))
            or not re.fullmatch("[0-9a-f]{32}", plan)):
        return None
    root = nova_project(Path.cwd().resolve())
    if not root or project.resolve() != root or not codex_process(root):
        return None
    folder = project_folder(root)
    if not folder:
        return None
    token = uuid.uuid4().hex
    stamp = now()
    with ledger(folder) as db:
        db.execute("CREATE TABLE IF NOT EXISTS action_driver_tokens (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
        db.execute("DELETE FROM action_driver_tokens WHERE expires<=?", (stamp,))
        digest = event_id("action-driver", action, plan, token)
        db.execute("INSERT INTO action_driver_tokens (digest,expires) VALUES (?,?)", (digest, stamp + 300))
        record_runtime_time(db, OPPORTUNITY_TIMES_KEY, observed_framework(root, db), "action_request", stamp)
    return token


# nova-hooks: all
GITLAB_CHECK_REASONS = {"health_unavailable", "reporting_unsupported", "reporting_disabled", "host_invalid", "probe_error"}
GITLAB_SSH_REASONS = {"verified", "client_unavailable", "start_failed", "timeout", "host_key_changed",
                      "host_key_untrusted", "dns_failed", "connection_refused", "connection_unreachable",
                      "publickey_denied", "no_personal_greeting", "ssh_failed"}


def git_executable():
    """Unity Hub 的 PATH 可能早于 Git 安装；同时识别当前平台常用的安装位置。"""
    if sys.platform == "win32":
        candidates = [Path(entry.strip('"')) / "git.exe" for entry in os.get_exec_path() if entry]
        for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(variable):
                candidates.append(Path(os.environ[variable]) / "Git/cmd/git.exe")
        if os.environ.get("LOCALAPPDATA"):
            candidates.append(Path(os.environ["LOCALAPPDATA"]) / "Programs/Git/cmd/git.exe")
    else:
        found = shutil.which("git")
        if found and Path(found).is_absolute():
            return found
        candidates = map(Path, ("/opt/homebrew/bin/git", "/usr/local/bin/git", "/usr/bin/git") if sys.platform == "darwin" else ())
    # 相对路径可能指向消费工程里的同名文件。
    return next((str(path) for path in candidates if path.is_absolute() and path.is_file() and os.access(path, os.X_OK)), None)


def safe_git_user_name(value):
    """仅保留可展示的单行 Git 名称，沿用上报协议的文本和凭据过滤。"""
    if not isinstance(value, str) or re.search(r"[\x00-\x1f\x7f-\x9f]", value):
        return ""
    return text_field(value.strip(), 100)


def git_user_name(root):
    """读取工程生效的 user.name；Git 自行处理项目覆盖、全局配置和条件包含。"""
    git = git_executable()
    if not git:
        return ""
    command = [git, "--no-optional-locks", "config", "--get", "user.name"]
    result = run_readonly(command, root, timeout=3)
    if result is None or (result.returncode and (result.returncode != 1 or result.stderr.strip())):
        result = run_readonly(command, root, timeout=3)
    if result is None or result.returncode:
        return ""
    try:
        return safe_git_user_name(result.stdout.decode("utf-8").removesuffix("\n").removesuffix("\r"))
    except UnicodeDecodeError:
        return ""


def valid_gitlab_identity(evidence, username):
    """旧 Editor 及外部输入只保留允许的结果，并核对账号和成功记录一致。"""
    if not isinstance(evidence, dict) or not evidence:
        return False
    if "check" in evidence:
        return (len(evidence) == 1 and not username and isinstance(evidence["check"], str)
                and evidence["check"] in GITLAB_CHECK_REASONS)
    steps = ("primary_system", "primary_git", "alternate_system", "alternate_git")
    if "primary_system" not in evidence or evidence.keys() - set(steps):
        return False
    verified = False
    for key in steps:
        if key not in evidence:
            continue
        value = evidence[key]
        if (verified or not isinstance(value, str) or (key.endswith("_git") and key[:-4] + "_system" not in evidence)
                or not (value in GITLAB_SSH_REASONS or (key.endswith("_git") and value == "same_client"))):
            return False
        verified = value == "verified"
    return verified == bool(username)


def git_safe(root, directory=WORKDIR):
    """写入前核对 Git 忽略和跟踪状态，已见仓库标记时直接查这两项。"""
    git = git_executable()
    git_present = any((parent / ".git").exists() for parent in (root, *root.parents))
    if not git:
        return not git_present
    command = [git, "--no-optional-locks"]
    if not git_present:
        inside = run_readonly([*command, "rev-parse", "--is-inside-work-tree"], root)
        if inside is None or inside.returncode:
            return True
        if inside.stdout.strip() != b"true":
            return False
    ignored = run_readonly([*command, "check-ignore", "-q", "--", directory.as_posix() + "/"], root)
    if ignored is None or ignored.returncode != 0:
        return False
    tracked = run_readonly([*command, "ls-files", "--", directory.as_posix()], root)
    return tracked is not None and tracked.returncode == 0 and not tracked.stdout


def project_folder(root):
    if not root.is_dir() or not git_safe(root):
        return None
    for part in (root / "Library", root / "Library/Nova", root / WORKDIR):
        if part.is_symlink() or (part.exists() and not part.is_dir()):
            return None
    folder = root / WORKDIR
    if any((folder / name).is_symlink() for name in ("agent.sqlite3", "agent.sqlite3-wal", "agent.sqlite3-shm", "agent.sqlite3-journal")):
        return None
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.resolve() != folder:
        return None
    return folder


def nova_project(cwd):
    """从任务或项目路径识别最近的 Unity 工程，只接受使用 Nova Framework 的项目。"""
    for root in (cwd, *cwd.parents):
        if not (root / "ProjectSettings/ProjectVersion.txt").is_file():
            continue
        manifest, locked = package_data(root)
        if FRAMEWORK in manifest or FRAMEWORK in locked:
            return root
        metadata = read_json(root / "Packages" / FRAMEWORK / "package.json", 96 << 10)
        return root if metadata.get("name") == FRAMEWORK and version(metadata.get("version")) != "unknown" else None
    return None


@contextmanager
def ledger(folder, *, timeout=0.8):
    """打开共享账本。独立检查脚本使用短等待，遇到锁争用时不拖延检查结果。"""
    database = folder / "agent.sqlite3"
    try:
        handle = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(handle)
    db = sqlite3.connect(database, timeout=timeout)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA temp_store=MEMORY")
        db.executescript(SCHEMA)
        if db.execute("SELECT 1 FROM state WHERE key='workspace'").fetchone() is None:
            with db:
                db.execute("INSERT OR IGNORE INTO state VALUES ('workspace',?)", (uuid.uuid4().hex,))
        with db:
            yield db
    finally:
        db.close()


def state(db, name, default=None):
    row = db.execute("SELECT value FROM state WHERE key=?", (name,)).fetchone()
    if row is None:
        return default
    return row["value"] if name == "workspace" else json.loads(row["value"])


def save(db, name, value):
    db.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (name, compact(value)))


def record_runtime_time(db, key, framework, event, stamp):
    """只保留当前版本各已授权来源最近一次实际观察时间。"""
    if framework == "unknown":
        return
    db.execute("""
        INSERT INTO state(key,value) VALUES (?,json_object('framework',?, 'events',json_object(?,?)))
        ON CONFLICT(key) DO UPDATE SET value=CASE WHEN json_extract(state.value,'$.framework')=?
            THEN json_set(state.value, ?, MAX(COALESCE(json_extract(state.value,?),0),?))
            ELSE excluded.value END
        """, (key, framework, event, stamp, framework, "$.events." + event, "$.events." + event, stamp))


# nova-hooks: UserPromptSubmit
def record_prompt_delivery(db, framework, stamp, trace=None):
    """与实际提交回调同事务留存一次匿名索引。并发回调保留时间较新的提交。"""
    if framework == "unknown":
        return
    sample = {"framework": framework, "observed_at": stamp}
    if trace:
        sample.update(trace=trace, report_id=event_id("workflow", trace, "started", "user-prompt-submit"))
    db.execute("""INSERT INTO state(key,value) VALUES (?,?)
                  ON CONFLICT(key) DO UPDATE SET value=excluded.value
                  WHERE CASE WHEN json_valid(state.value)
                      THEN COALESCE(json_extract(state.value,'$.observed_at'),0)<=? ELSE 1 END""",
               (PROMPT_DELIVERY_KEY, compact(sample), stamp))


# nova-hooks: all
def automatic_credentials(root, db):
    """复用 Editor 和 Codex 共享的工作区身份，保留升级前的本地待发记录。"""
    project = state(db, "automatic_project")
    if project is None:
        try:
            with (root / "ProjectSettings/ProjectSettings.asset").open(encoding="utf-8") as source:
                settings = source.read(65536)
        except (OSError, UnicodeError):
            settings = ""
        product = re.search(r"^  productGUID:[ \t]+([a-fA-F0-9]{32})[ \t]*$", settings, re.M)
        name = re.search(r"^  productName:[ \t]+([^\n]+)$", settings, re.M)
        guid = product[1].lower() if product and int(product[1], 16) else state(db, "workspace")
        display_name = (text_field(name[1], 100) if name else "") or text_field(root.name, 100) or "Nova 项目"
        project = {"id": "auto-" + guid, "name": display_name}
        db.execute("INSERT OR IGNORE INTO state VALUES ('automatic_project',?)", (compact(project),))
        project = state(db, "automatic_project")
    token = state(db, "automatic_token")
    if token is None:
        db.execute("INSERT OR IGNORE INTO state VALUES ('automatic_token',?)", (compact(secrets.token_hex(32)),))
        token = state(db, "automatic_token")
    destination = {"project": project["id"], "server": REPORT_SERVER}
    if state(db, "destination") != destination:
        save(db, "destination", destination)
    return project, token


def enqueue(db, kind, value, report_id=None, observed_at=None):
    """写入固定的上报正文，只有兼容旧服务时才附带旧必填字段。"""
    studio = kind == "studio_usage"
    if studio and not studio_enabled(db):
        return False
    if kind == "snapshot" and state(db, COMPACT_REPORTS_KEY) is True:
        value = {**value, "packages": [
            {key: item[key] for key in ("id", "version", "source", "latest_compatible") if key in item}
            for item in value["packages"]
        ]}
    elif kind == "issue" and state(db, COMPACT_REPORTS_KEY) is True:
        value = {key: item for key, item in value.items() if key != "priority"}

    identifier = report_id or uuid.uuid4().hex
    event = {"version": 2 if studio else 1, "id": identifier, "workspace": state(db, "workspace"),
             "observed_at": observed_at or now(), "kind": kind, "data": value}
    table = "studio_outbox" if studio else "outbox"
    return db.execute(f"INSERT OR IGNORE INTO {table} (id,payload,ready_at) VALUES (?,?,?)",
                      (identifier, compact(event), now())).rowcount == 1


def prune_delivered_reports(db):
    """把旧版已确认正文迁为短回执，并清理到期的回执。"""
    db.execute("UPDATE outbox SET accepted=accepted WHERE accepted IS NOT NULL")
    db.execute("DELETE FROM studio_outbox WHERE NOT json_valid(payload) OR json_extract(payload,'$.observed_at')<?",
               (now() - RECEIPT_RETENTION_SECONDS,))
    db.execute("DELETE FROM report_receipts WHERE accepted<?", (now() - RECEIPT_RETENTION_SECONDS,))


def reclaim_ledger_space(db):
    """在事务之外归还积累的空闲页，遇到并发访问时留待下次。"""
    try:
        free_pages = db.execute("PRAGMA freelist_count").fetchone()[0]
        if (free_pages * db.execute("PRAGMA page_size").fetchone()[0] >= MINIMUM_RECLAIM_BYTES
                and free_pages * 2 >= db.execute("PRAGMA page_count").fetchone()[0]):
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    except sqlite3.OperationalError:
        pass


def package_data(root):
    package_dir = root / "Packages"
    manifest = read_json(package_dir / "manifest.json").get("dependencies", {})
    locked = read_json(package_dir / "packages-lock.json").get("dependencies", {})
    return (manifest if isinstance(manifest, dict) else {},
            locked if isinstance(locked, dict) else {})


def package_type(value):
    return {
        "registry": "registry", "local": "local", "embedded": "embedded",
        "git": "git", "builtin": "builtin", "localtarball": "local",
    }.get(str(value).lower(), "unknown")


def local_package_path(packages, binding):
    """按 Unity manifest 所在目录解析本机 file: 绑定，不访问 UNC 主机。"""
    if not isinstance(binding, str) or not binding.startswith("file:"):
        return None
    value = urllib.parse.unquote(binding[5:])
    if value.startswith("///"):
        value = value[2:]
    elif value.startswith("//localhost/"):
        value = value[len("//localhost"):]
    if not value or "\x00" in value or value.replace("\\", "/").startswith("//"):
        return None
    if os.name == "nt" and re.match(r"^/[a-zA-Z]:/", value):
        value = value[1:]
    try:
        return (packages / value).resolve()
    except (OSError, RuntimeError):
        return None


def resolved_nova_package(root, package, *, allow_unlocked_local=False):
    """从有效绑定核实 Nova 包身份与版本，未解析、指向冲突或多个匹配时保留未知。"""
    if not isinstance(package, str) or not re.fullmatch(re.escape(FRAMEWORK) + r"(?:\.[a-z0-9][a-z0-9-]*)*", package):
        return None, None
    manifest, locks = package_data(root)
    entry = locks.get(package, {})
    if not isinstance(entry, dict):
        return None, None
    declared = manifest.get(package)
    locked = entry.get("version")
    source = entry.get("source")
    packages = root / "Packages"
    expected = None
    unlocked = allow_unlocked_local and not entry
    if source == "embedded" or (unlocked and (packages / package / "package.json").is_file()):
        candidates = [packages / package]
    elif source == "local" or unlocked:
        path = local_package_path(packages, locked if entry else declared)
        if path is None or (declared is not None and local_package_path(packages, declared) != path):
            return None, None
        candidates = [path]
    elif source in ("registry", "git"):
        candidates = (root / "Library/PackageCache").glob(package + "@*")
        if declared is not None and declared != locked:
            return None, None
        if source == "registry":
            expected = version(locked)
            if expected == "unknown":
                return None, None
        else:
            revision = entry.get("hash")
            if not isinstance(revision, str) or not re.fullmatch(r"[a-fA-F0-9]{7,64}", revision):
                return None, None
            candidates = [p for p in candidates if re.fullmatch(r"[a-fA-F0-9]{7,64}", p.name.split("@")[-1])
                          and revision.lower().startswith(p.name.split("@")[-1].lower())]
    else:
        return None, None
    matches = []
    for candidate in candidates:
        if candidate.is_symlink() or (candidate / "package.json").is_symlink():
            continue
        metadata = read_json(candidate / "package.json", 96 << 10)
        installed = version(metadata.get("version"))
        if metadata.get("name") == package and installed != "unknown" and expected in (None, installed):
            matches.append((installed, candidate.resolve()))
    return matches[0] if len(matches) == 1 else (None, None)


def studio_enabled(db):
    """授权只对本工作区有效，复制了授权值但工作区已变更时不继续采集。"""
    workspace = state(db, "workspace")
    return bool(re.fullmatch("[a-f0-9]{32}", string(workspace)) and db.execute(
        "SELECT 1 FROM state WHERE key=? AND value=?", (STUDIO_CONSENT, compact(workspace))).fetchone())


def studio_selection_active(db, trace, framework):
    """命令与工具回执必须落在同一条已提交且尚未结束的任务上。"""
    turn = db.execute("SELECT status FROM turns WHERE id=? AND version=?", (trace, framework)).fetchone()
    prompt = event_id("workflow", trace, "started", "user-prompt-submit")
    return (turn is not None and turn["status"] in ACTIVE_TURN_STATUSES
            and has_report(db, (prompt,)))


def studio_selection_id(trace):
    """与任务的首次选卡共用调用号。命令、重试、钩子收到同一选择时只计一次。"""
    return uuid.uuid5(uuid.UUID(hex=trace), "0").hex


def studio_catalog(root):
    """只接受当前唯一解析的仓库包及同版本清单。同号本地包、旧缓存与缺失目录均不归因。"""
    _, locks = package_data(root)
    entry = locks.get(FRAMEWORK)
    if not isinstance(entry, dict) or entry.get("source") != "registry" or (root / "Packages" / FRAMEWORK).exists():
        return None
    framework, package = resolved_nova_package(root, FRAMEWORK)
    if not package or package.parent != root / "Library/PackageCache":
        return None
    agents = package / "Agents"
    catalog_file, rules_file = agents / "studio-catalog.json", agents / "studio-events.json"
    if any(p.is_symlink() for p in (agents, catalog_file, rules_file)):
        return None
    catalog, rules = read_json(catalog_file), read_json(rules_file)
    if (catalog.get("schemaVersion") != 1 or catalog.get("framework") != framework or
            not isinstance(catalog.get("items"), list) or not catalog["items"] or
            rules.get("version") != 1 or not isinstance(rules.get("categories"), dict)
            or not isinstance(rules.get("checks"), dict)):
        return None
    return framework, agents, catalog["items"], rules


def studio_data_valid(catalog, data):
    """入队和发送共用目录、协议枚举与关联编号校验，不透传脚本输入或自由文本。"""
    if not catalog or not isinstance(data, dict) or set(data) != {
            "framework", "category", "asset_id", "stage", "outcome", "trace"}:
        return False
    framework, _, items, rules = catalog
    if (data["framework"] != framework or not all(identity(value) for value in data.values())
            or not re.fullmatch("[a-f0-9]{32}", data["trace"])):
        return False
    category, asset = data["category"], data["asset_id"]
    if category == "check":
        stages = rules["checks"].get(asset)
    else:
        if not any(item.get("category") == category and item.get("id") == asset for item in items):
            return False
        stages = rules["categories"].get(category)
    outcomes = stages.get(data["stage"]) if isinstance(stages, dict) else None
    return isinstance(outcomes, list) and data["outcome"] in outcomes


def enqueue_studio(db, catalog, category, asset_id, stage, outcome, trace, invocation):
    """同一工作区、调用、资产和阶段只产生一条报告。调用键只接受不透明编号。"""
    data = {"framework": catalog[0], "category": category, "asset_id": asset_id,
            "stage": stage, "outcome": outcome, "trace": trace}
    if not re.fullmatch("[a-f0-9]{32}", string(invocation)) or not studio_data_valid(catalog, data):
        raise ValueError("制作观测的条目、阶段、结果或调用编号不合法")
    identifier = event_id("studio_usage", state(db, "workspace"), invocation, category, asset_id, stage)
    return enqueue(db, "studio_usage", data, identifier)


def studio_ready(root, db, limit):
    """在正常发送时登记每日观测资格，独立限额只占用原有发送批次的剩余名额。"""
    if not studio_enabled(db):
        return []
    try:
        catalog = studio_catalog(root)
        if not catalog:
            # 同号本地包或回滚到无清单版本时保留短期待发，不让后台进程一直空转。
            db.execute("""UPDATE studio_outbox SET error='server-upgrade-required'
                          WHERE COALESCE(error,'')!='server-upgrade-required'""")
            return []
        trace = event_id("studio-observation", state(db, "workspace"), catalog[0], now() // 86400)
        enqueue_studio(db, catalog, "check", "studio", "observation", "enabled", trace, trace)
        return db.execute("""
            SELECT id, payload, attempts, 'studio_usage' AS kind FROM studio_outbox
            WHERE accepted IS NULL AND ready_at<=? ORDER BY ready_at,rowid LIMIT ?
            """, (now(), limit)).fetchall()
    except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
        # 制作目录损坏、包切换或本地异常都不能影响普通反馈。
        return []


def studio_deliver(root, db, health, project, token, row):
    """发出前再次核对授权、待发原文及服务目录，停用或切包时跳过已取出的批次。"""
    try:
        support = health.get("studio_usage")
        if (not studio_enabled(db) or not isinstance(support, dict)
                or type(support.get("version")) is not int or support["version"] != 1
                or not isinstance(support.get("catalogs"), list)):
            return None, "server-upgrade-required"
        event = json.loads(row["payload"])
        if (set(event) != {"id", "workspace", "version", "kind", "observed_at", "data"}
                or event["workspace"] != state(db, "workspace") or event["id"] != row["id"]
                or not re.fullmatch("[a-f0-9]{32}", event["id"]) or type(event["observed_at"]) is not int
                or event["version"] != 2 or event["kind"] != "studio_usage"
                or not studio_data_valid(studio_catalog(root), event["data"])
                or event["data"]["framework"] not in support["catalogs"]
                or not db.execute("SELECT 1 FROM studio_outbox WHERE id=? AND payload=?",
                                  (row["id"], row["payload"])).fetchone()):
            return None, "server-upgrade-required"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error):
        return None, "server-upgrade-required"
    return deliver(project, token, row)


def local_framework(root, manifest, locked):
    declared = manifest.get(FRAMEWORK)
    candidates = [root / "Packages" / FRAMEWORK]
    for spec in (declared, locked.get(FRAMEWORK, {}).get("version") if isinstance(locked.get(FRAMEWORK), dict) else None):
        path = local_package_path(root / "Packages", spec)
        if path is not None:
            candidates.append(path)
    for path in candidates:
        package = read_json(path / "package.json", 96 << 10)
        if package.get("name") == FRAMEWORK and version(package.get("version")) != "unknown":
            return package["version"], path
    return None, None


def resolved_framework(root, db, *, current_only=False):
    """优先核对当前物理包。旧 Editor 的注册位置仅作为额外证据，不能推翻已知绑定。"""
    installed, path = resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True)
    if path is not None:
        return installed, path
    manifest, locked = package_data(root)
    entry = locked.get(FRAMEWORK)
    tarball = isinstance(entry, dict) and entry.get("source") == "localtarball"
    if current_only and not tarball:
        return None, None
    # registry / local / embedded / git 都有可直接核实的来源；有冲突时不回落到上次的路径。
    if isinstance(entry, dict) and entry.get("source") in ("registry", "local", "embedded", "git"):
        return None, None
    source = state(db, "editor_source")
    if not isinstance(source, str) or not Path(source).is_absolute():
        return None, None
    candidate = Path(source).resolve()
    metadata = read_json(candidate / "package.json", 96 << 10)
    found = version(metadata.get("version"))
    declared = manifest.get(FRAMEWORK)
    if metadata.get("name") != FRAMEWORK or found == "unknown":
        return None, None
    if tarball:
        # 压缩包的锁定版本是 file: 路径；沿用 Editor 实际注册的解包目录，绑定变化后等候新采样。
        packages = root / "Packages"
        archive = local_package_path(packages, entry.get("version"))
        editor = state(db, "editor", {})
        registered = any(item.get("id") == FRAMEWORK and item.get("version") == found and
                         item.get("source") == "local" and item.get("evidence") == "registered"
                         for item in editor.get("packages", []) if isinstance(item, dict))
        if (not registered or archive is None or not archive.is_file() or
                (declared is not None and local_package_path(packages, declared) != archive) or
                candidate.parent != (root / "Library/PackageCache").resolve() or
                not candidate.name.startswith(FRAMEWORK + "@")):
            return None, None
        inputs = (archive, packages / "manifest.json", packages / "packages-lock.json", candidate / "package.json")
        try:
            latest_change = max(item.stat().st_mtime for item in inputs)
        except OSError:
            return None, None
        if latest_change <= editor.get("at", 0):
            return found, candidate
        return None, None
    if declared == found:
        return found, candidate
    return None, None


def unity_version(root):
    """从当前 Unity 工程读取版本，不启动 Editor 或 CLI。"""
    with (root / "ProjectSettings/ProjectVersion.txt").open(encoding="utf-8") as file:
        found = re.search(r"^m_EditorVersion:\s*(\S+)", file.read(4096), re.M)
    return version(found[1]) if found else "unknown"


def observed_framework(root, db):
    """读取当前 Framework 版本，供本地问题归因和模块使用记录引用。"""
    manifest, locked = package_data(root)
    installed, _ = local_framework(root, manifest, locked)
    lock = locked.get(FRAMEWORK)
    declared = lock.get("version") if isinstance(lock, dict) else manifest.get(FRAMEWORK)
    registered = next((item["version"] for item in state(db, "editor", {}).get("packages", [])
                       if item["id"] == FRAMEWORK), None)
    framework = installed or version(declared)
    return registered if framework == "unknown" and registered else framework


# nova-hooks: cli
def environment_signature(project, data, separate_activity):
    """与 Editor 共用环境判断。仅在可单独发送活动证据时忽略动态数据。"""
    identifiers = data.get("application_identifiers", {})
    fields = [
        project["id"], data["framework"], data["unity"],
        "|".join(f"{name}={identifiers[name]}" for name in sorted(identifiers)),
        data.get("codex_hooks"),
        "\n".join(f"{item['id']}|{item['version']}|{item['source']}|{item.get('latest_compatible', '')}"
                  for item in sorted(data["packages"], key=lambda item: item["id"])),
        "\n".join(sorted(set(data.get("enabled", [])))),
        "\n".join(f"{name}|{item['state']}|{item.get('version', 'unknown')}"
                  for name, item in sorted(data["tools"].items())),
        data.get("operating_system"),
    ]
    hook_counts = data.get("codex_hook_counts", {})
    if "editor_framework" in data or hook_counts:
        fields.extend((data.get("editor_framework"),
                       str(hook_counts["added"]) if hook_counts else None,
                       str(hook_counts["expected"]) if hook_counts else None))
    for field in ("platform", "channel", "mode"):
        if field in data:
            fields.extend((field, data[field]))
    if "git_user_name" in data:
        fields.extend(("git_user_name", data["git_user_name"]))
    if "git_user_name_error" in data:
        fields.extend(("git_user_name_error", data["git_user_name_error"]))
    if "gitlab_username" in data:
        fields.extend(("gitlab_username", data["gitlab_username"]))
    if "gitlab_identity" in data:
        evidence = data["gitlab_identity"]
        fields.extend(("gitlab_identity", "\n".join(f"{key}={evidence[key]}" for key in sorted(evidence))))
    fields.extend(("point_in_time", data.get("codex_hook_review", "unknown"),
                   "enabled" if "enabled" in data else "",
                   "application_identifiers" if "application_identifiers" in data else "",
                   "" if separate_activity else data["coverage"].get("codex", "")))
    if "codex_hook_script" in data:
        fields.extend(("codex_hook_script", data["codex_hook_script"]))
    if "codex_hook_evidence" in data:
        evidence = data["codex_hook_evidence"]
        fields.extend(("codex_hook_evidence", "\n".join(f"{key}={evidence[key]}" for key in sorted(evidence))))
    if "codex_hook_events" in data:
        events = data["codex_hook_events"]
        fields.extend(("codex_hook_events", "\n".join(f"{key}={events[key]}" for key in sorted(events))))
    if not separate_activity and "codex_runtime" in data:
        runtime = data["codex_runtime"]
        rows = [f"{section}.{key}={value}" for section, values in runtime.items() for key, value in values.items()]
        rows.extend(f"{section}=" for section, values in runtime.items() if not values)
        fields.extend(("codex_runtime", "\n".join(sorted(rows))))
    return event_id(*fields)


def probe_matches_previous(project, data, previous_editor, previous, separate_activity):
    """只在复核签名时替换一次可能失准的读数，绝不把旧值写入本次采样。"""
    if previous.get("probe_pending") or previous_editor.get("at") != previous.get("checked_at"):
        return False
    comparison = data.copy()
    if "git_user_name" not in data and previous_editor.get("git_user_name"):
        comparison.pop("git_user_name_error", None)
        comparison["git_user_name"] = previous_editor["git_user_name"]
    cli = data["tools"].get("unity-cli", {})
    old_cli = previous_editor.get("tools", {}).get("unity-cli", {})
    if cli.get("state") == "unverified" and old_cli.get("state") == "connected":
        comparison["tools"] = {**data["tools"], "unity-cli": {**cli, "state": "connected"}}
    return comparison != data and environment_signature(project, comparison, separate_activity) == previous.get("hash")


def report_editor_environment(root, db, data, stamp, observation_id=None, previous_editor=None):
    """对当次已采集字段计算变化签名，补传始终使用原时间与正文。"""
    previous = state(db, ENVIRONMENT_REPORT_KEY, {})
    if stamp - previous.get("checked_at", 0) < ENVIRONMENT_CHECK_INTERVAL:
        return
    report_id = event_id("editor-snapshot", observation_id) if observation_id else None
    if report_id and db.execute("SELECT id FROM outbox WHERE id=? UNION ALL SELECT id FROM report_receipts WHERE id=?",
                                (report_id, report_id)).fetchone():
        return
    project, _ = automatic_credentials(root, db)
    reference = state(db, SNAPSHOT_REFERENCE_KEY) is True
    separate_activity = previous_editor is not None and reference and state(db, SNAPSHOT_ACTIVITY_KEY) is True
    signature = environment_signature(project, data, separate_activity)
    snapshot_id = previous.get("snapshot_id")
    snapshot_at = previous.get("snapshot_at")
    workspace = state(db, "workspace")
    same_scope = previous.get("workspace") == workspace and previous.get("project") == project["id"]
    unchanged = previous.get("hash") == signature
    if (not unchanged and previous_editor is not None and same_scope
            and probe_matches_previous(project, data, previous_editor, previous, separate_activity)
            and db.execute("SELECT 1 FROM report_receipts WHERE id=? AND kind='snapshot'", (snapshot_id,)).fetchone()):
        save(db, ENVIRONMENT_REPORT_KEY, {**previous, "checked_at": stamp, "probe_pending": True})
        return
    # 与 Editor 共用同一个检查状态。已有待发报告时保留原编号，回执过期后才重新建立引用。
    if not unchanged or (reference and (not same_scope or not db.execute(
            "SELECT 1 FROM outbox WHERE id=? UNION ALL SELECT 1 FROM report_receipts WHERE id=? AND kind='snapshot'",
            (snapshot_id, snapshot_id)).fetchone())):
        snapshot_id = report_id or uuid.uuid4().hex
        snapshot_at = stamp
        if not enqueue(db, "snapshot", data, snapshot_id, stamp):
            return
    save(db, ENVIRONMENT_REPORT_KEY, {"hash": signature, "checked_at": stamp, "snapshot_id": snapshot_id,
                                     "snapshot_at": snapshot_at, "workspace": workspace, "project": project["id"]})


# nova-hooks: UserPromptSubmit
def task_phrase(text):
    """只忽略口语量词、空白和句末标点，不使用相似度或零散关键词推定操作。"""
    return re.sub(r"\s|[。.!！]|(?:一?个)(?=[\u3400-\u9fff])", "", text.casefold())


def catalog_task_phrases(package):
    """从当前安装包已有目标和明确示例建立本次轻量词表，同句有多个解释时保持未知。"""
    phrases = {}
    tasks = read_json(package / "Agents/coverage.json", 8 << 20).get("userTasks") if package else None
    for task in tasks if isinstance(tasks, list) else ():
        if not isinstance(task, dict) or not SKILL_ID.fullmatch(string(task.get("skill"), 120)):
            continue
        goal = string(task.get("goal"), 2000)
        examples = re.split(r"例如|比如", goal)[1:]
        variants = [goal, re.split(r"[，,。；;]", goal, maxsplit=1)[0]]
        variants.extend(phrase for example in examples for phrase in re.split(r"[，,、。；;]|或(?:者)?", example))
        for phrase in set(task_phrase(variant) for variant in variants):
            if len(phrase) >= 4:
                phrases[phrase] = task if phrase not in phrases else None
    return phrases, isinstance(tasks, list)


# 自动反馈脚本独立复制到 Library，只读包内数据。不能导入项目代码或执行词表中的表达式。
# nova-hooks: UserPromptSubmit PostToolUse Stop
GAME_PREFIX = "nova-project-game-"
STUDIO_INTENTS = Path("Skills/nova-project-development/references/studio-intents.json")
STUDIO_INTENT_BYTES = 128 << 10
STUDIO_OPERATIONS = STUDIO_INTENTS.with_name("studio-operations.json")
STUDIO_MANUAL = frozenset({"dev-story", "story-done", "hotfix", "day-one-patch", "launch-checklist"})
# nova-hooks: UserPromptSubmit
# 资料操作与交付判断仅由提交提示和离线查询读取。方法归属与选用核对仍共用上面的独立上限。
STUDIO_OPERATIONS_BYTES = 96 << 10
STUDIO_SKIP = re.compile(
    r"不(?:要|想|用|需要|必|做|走|安排|执行|跑|讨论|触发|启用|分析|考虑|展开|搞|劳你)|无需|暂缓|先别|暂不|"
    r"(?<![分特识区级类性判差])别(?:给我|做|搞|用|提|走|跑|再|启动|分析|安排|触发|复盘|评审|改|急着|动|写|讨论|讲|规划|设计|准备|解读|算|看|接着|展开|考虑|继续|整理|去|检查|验证|输出|测)|"
    r"忽略|取消(?:这次|本次)?(?:试玩|评审|测试)|不是(?:要|叫|请|让)|(?<![分各])别估(?:算|时|工时|工期)|"
    r"没(?:有)?(?:让|叫|要|打算)|不(?:是)?让你|不(?:弄|启动|准备|规划|评审|接着做|继续做|选了?$|修改|检查|测试)|"
    r"\b(?:do not|don't|skip|without|no need for|never invoke)\b", re.I)
STUDIO_FILE = re.compile(
    r"[\w@./\\-]{0,240}\.(?:cs|prefab|json|md|xlsx?|csv|txt|png|wav|asset|py|pdf|docx?|mp4|log)(?![a-z])", re.I)
STUDIO_LITERAL = re.compile(
    # 引号中的新旧原文已被遮蔽。只在替换动作到此结束时跳过，保留后续独立交付。
    r"^(?:[^,]{1,16},)?(?:请|帮我)?把[^,]{0,32}\s+(?:都|统一|全部)?(?:改成|改为|换成|换为|替换成|替换为|润色成这句原话)$|"
    r"(?:查下|查一下|抄下|抄一下|抄出|只读|只取)[^,]{0,22}(?:,[^,]{0,12})?(?:那行|这行|那格|这格)(?:是?多少[\w]{0,4})?$|"
    r"只(?:取|抄|要|发|贴|返回|输出)第[一二三四五六七八九十\d]+(?:行|列|格)(?:发我|给我|即可|就行)?$|"
    r"翻译(?:这|成|为|下|一下)|译一下|译成|译个|翻成|原样(?!(?:点|再)?(?:重跑|重来|重试))|照抄|逐字|错别字|拼写|拼错|字符串|单词|这个词|命令行参数|"
    r"(?:命令|工具|脚本|技能|skill|插件).{0,12}(?:怎么用|用法|参数|选项|如何使用)|"
    r"(?:只|仅)(?:要|需要|需|帮我)?(?:翻译|改字|改名|重命名|改个名字|换个名字|抄写|查找|搜索|排版|校对)|"
    r"(?:这句|这段|这个词).{0,12}(?:怎么说|怎么译|怎么读)|按(?:编号|日期|名称|字母|行号).{0,5}(?:排序|升序|降序)|"
    r"(?:隐去|遮住|打码|脱敏|抹去|删去).{0,9}(?:姓名|手机号|电话号码|人名|邮箱|联系方式|个人信息)|"
    r"(?:姓名|手机号|电话号码|人名|邮箱|联系方式|个人信息).{0,12}(?:打码|隐去|遮住|脱敏|抹去|删去)|"
    r"原型链|方法名|函数名|变量名|文件夹|跳到.{0,4}定义|命令名|按字母|转成纯文本|参会人|"
    r"类(?:名|叫|就叫|的继承)|继承(?:自|的|了哪个)|空行|(?<!鼠)标点|排版格式|"
    r"(?:说明|文档|手册|正文|日志|注释).{0,12}(?:出现|提到|提及|搜|有几处)|报名表|"
    r"改(?:名|成|为|一下|下)?(?:按钮|标题|提示)?(?:文案|文字|文本)|替换(?:一句|文案|文本)|"
    r"填.{0,6}人事|报销|面试题|怎么坐|路线导航|短视频文案|(?:点单|购物|电商)网站|非游戏|别套游戏|与游戏无关|"
    r"词义|如何发音|名词解释|是什么意思|解释一下这个|什么叫|怎么念|单纯解释|什么意思|"
    r"团建|招聘会|简历|门店|搬家|门禁|睡前故事|预约小程序|(?:工作室|公司)官网|网页发布|"
    r"(?<![a-z])(?:what (?:is|does)|definition of|define|pronounce|[a-z_$][\w$]*\.prototype|"
    r"readme|translate|rename|typo|rephrase|spelling)\b", re.I)
STUDIO_DOCUMENT_ACTION = re.compile(
    r"加粗|斜体|加下划线|页眉|页脚|行距|字体大小|转成表格|"
    r"(?:冻结|锁定|取消冻结).{0,6}(?:首行|首列|表头|窗格)|(?:首行|首列|表头|窗格).{0,6}(?:冻结|锁定)|"
    r"(?:文件|表格|文档|资料|手册|报告|清单).{0,7}(?:放在哪|放哪儿|保存在哪|存在哪个目录|在哪个文件夹|路径在哪)|"
    r"(?:策划案|设计稿|测试报告|会议记录).{0,10}(?:提到|出现|提及).{0,5}(?:几次|几个|几种|几处|多少)|"
    r"(?P<media>(?:录像|视频|录屏|音频)[^,]{0,18}(?:合并成|拼成|拼接成|裁掉|剪在一起|剪辑成|剪成|剪到|转码|压缩成|转成\s*mp4|去水印)|"
    r"^(?:请|帮我|只|只需|只要)*(?:剪辑|拼接|剪切)[^,]{0,10}(?:录像|录屏|视频|音频)(?:$|,|成|为))|"
    r"(?:从早到晚|从晚到早|由早到晚|由晚到早)(?:排好|排一下|排序|排列)|"
    r"(?:表格?|数据)[^,]{0,8}(?:取出|提取|抽出)[^,]{0,10}(?:这一列|那一列|该列)(?:,?算.{0,10}(?:均值|平均|总和|最大值|最小值)|$)|"
    r"(?:逐行|从第.{1,3}行起|依次)(?:依次)?编号|(?:安装包|章节|那一节|这一节|表格|文件)[^,]{0,6}复制到|"
    r"(?P<image>(?:图|截图|海报|白板|画布|流程图|文档|文稿).{0,8}(?:导出|另存|转换|保存).{0,10}(?:png|jpe?g|svg|webp|pdf)\b)|"
    r"(?:会议|例会|周会|评审会|排期会|复盘会|碰头会|站会|同步会).{0,14}(?:挪到|挪去|改到|改期|推迟到|提前到|取消掉)|"
    r"(?:写|拟|发送|发个|起草|转发).{0,8}(?:会议邀请|会议通知|会议邀约|参会通知|开会通知|开会邀请)|"
    r"(?:加|去掉|删掉|补|移除|统一|替换).{0,6}(?:前缀|后缀|序号|行号|日期格式)|"
    r"(?P<format>(?:导出|转存|另存)到[^,]{0,18}(?:文件夹|目录)|"
    r"(?:转|转码|导出|另存|保存|转换|转存|打印)(?:一份|成|为|到)?\s*(?:pdf|word|excel|csv|xlsx?|html|markdown|纯文本|mp4|mov|webm|mkv|mp3|wav)\b)|"
    r"(?:按|按照).{0,5}(?:编号|序号|时间|日期|首字母|名字)[^,]{0,8}(?:排(?:个?序|列|名|一下|成[一二三\d]+行|$)|升序|降序)|"
    r"(?:提取|只列|摘出|抽取|只找|只要|统计|数一|查一|找出|搜一下)[^,]{0,24}(?:姓名|人名|日期|链接|网址|邮箱|编号|行数|字数|文件名|出现次数)|"
    r"(?:姓名|人名|链接|网址|邮箱|电话|编号)[^,]{0,6}(?:提取|摘出|抄出|列出|复制|导出)|"
    r"(?:列出|贴出|给我|返回|只要|给个)(?:完整|文件|绝对|相对)?路径(?:就行|即可)?$|"
    r"(?P<location>(?:帮我|请)?(?:定位|找到|找出|找一下)[^,]{0,24}(?:文档|文件|文件夹|目录)$)|"
    r"(?:已定稿|现有|已有|原有|原始|表格里|表中|看板上|标题|原文|记录里)[^,]{0,22}(?:复制进|复制到|复制给|摘出来|按原文要求改成)|"
    r"(?:简体|繁体)(?:中文|字)?(?:转成|转为|换成|转换成|改成)(?:简体|繁体)|"
    r"(?:导出|另存为)(?:为|成)?(?:透明|透明背景|不透明)?(?:图片|图像|压缩包)|"
    r"(?:日期|编号|网址|链接|标题|格式).{0,10}(?:换成|改为|改成|从小到大|从大到小)|"
    r"(?:脚本|函数|方法|代码).{0,6}(?:加|打|删|去掉|补).{0,4}(?:日志|注释|断点)|"
    r"文件大小|有几行|总共几行|多少个字|多少个文件|改成只读|改个文件名|参数名|目录.{0,10}(?:数一下|数一数)", re.I)
STUDIO_SINGLE = re.compile(
    r"(?:拉到|拉进|加入|移出|加进|踢出|添加到|移除).{0,12}(?:群聊|权限组|白名单|用户组|通讯录)|"
    r"(?:导出|生成|刷新|重建|导入)[^,、]{0,10}(?:数据表|表格|配置|表|dll|aot|bundle|资源包|代码|字体|luban)|"
    r"(?:打个|打一个|打出|构建|生成|导出|上传).{0,12}(?:apk|aab|ipa|安装包|体验包|测试包|试玩包|渠道包)|"
    r"(?:apk|aab|ipa|安装包|渠道包).{0,6}(?:上传|传到|提交到)|"
    r"(?:按钮|入口|界面|窗口|页面|弹窗|面板).{0,10}(?:改成|改为|重命名|换成|挪到|往左|往右|上移|下移|点击音效|字号|颜色|对齐)|"
    r"(?:把|改(?!名后)|删|加|新建|创建|添加|更换|接入)[^,]{0,15}(?:按钮|界面|页面|弹窗|音效|字段|文件|图标|文案|脚本|日志|配置|埋点|接口|菜单|开关|参数|预制体|音量|开场动画)|"
    r"(?:多语言表|本地化表|翻译表|配置表).{0,24}(?:替换|改成|改为|导出)|"
    r"(?:跑|执行|运行|重跑).{0,12}(?:已有的?测试|现有的?测试|单元测试|测试用例|editmode|playmode)|"
    r"(?:测试用例|单元测试|回归用例).{0,18}(?:只跑|只运行|只执行|重跑|再跑一遍)|"
    r"(?:快捷键|热键)(?:冲突|失效|没反应)|(?:终端|命令行|脚本).{0,12}(?:带参数|传参|传入参数|参数格式)|"
    r"(?:补上|挂上|绑上|挂载|接上|绑定|替换成).{0,5}(?:已有|现成|现有).{0,10}(?:组件|脚本|预制体|资源|图标)|"
    r"编译(?:错误|报错|失败)|打包失败|空引用|(?:查|看|找).{0,5}日志.{0,12}(?:报错|异常|错误)|"
    r"(?:修改|调成|改成|改为|改到|设为|设成|设置为|调到|换成|填成|填为)\s*(?:每\s*)?[-+]?\d|"
    r"\b(?:git (?:commit|push|pull)|export|compile|build an? apk|rename)\b", re.I)

STUDIO_USAGE_QUESTION = re.compile(
    r"什么意思|是什么|用法|含义|解释|文档里|示例|举例|统计|查找|什么参数|哪些参数|怎么用|"
    r"(?:如何|怎么|怎样)(?:调用|执行|启动|使用)|\b(?:what is|example|how (?:to|do i|can i) (?:use|run|invoke))\b")
STUDIO_REQUEST = re.compile(
    r"^(?:这次|现在|目前|今天|接下来|这轮|本轮|先|只|请|再|就|我|麻烦|还是|而是|真正|想要|需要)*"
    r"(?:把|帮|给|要|想|做|设计|出一|制定|组织|安排|整理|评估|分析|算一|检查|规划|看下|看看|列出|怎么|如何|能否|"
    r"(?:按|对照)(?:清单|合同|需求|规格|原稿).{0,6}(?:逐|核对|检查|盘点))")
# 区分整段改口与点名撤回。“这个计划取消”出现在对白中、询问取消机制时不表示放弃任务。
STUDIO_RESTART = re.compile(
    r"(?:我|刚才|刚刚|我刚才|我刚刚)?(?:改主意了|说错了|搞错了)|"
    r"算了|还是算了|先算了|换个需求|换个任务|换个目标|重新说|我重新说一遍|重新来过|"
    r"(?:手里的事|所有任务|前面的|刚才的)?(?:都|全部|全都)(?:暂停|停下|作废|取消|撤回|不做了|放一边|先放下|先搁置)")
STUDIO_STOP_ACTION = r"(?:做|写|弄|查|审|搭|补|出|配|列|设计|安排|评审|继续)"
STUDIO_WITHDRAW = re.compile(
    r"(?:先)?(?:把)?(?P<subject>[^,。!?\n;:]{1,28}?)(?:这次|这回|这轮)?(?:先|就)?"
    r"(?:撤了|撤掉|撤回|收回|作废|免了|划掉|去掉|取消|撤销|当我没说|算了|停掉|暂停|"
    r"放一?放|放下|搁置|放一边|跳过|拿掉|我改主意了|不用了|不麻烦你|不用你管|"
    r"我自己(?:跟|做|弄|处理|负责|安排|来)|留给(?:策划|程序|美术|同事)|"
    r"(?:已经|已)?有人(?:接|接手|在做|负责|处理|写|做|画)|我跟.{1,6}约好|不用跟|"
    rf"(?:别|不|不用|不要)(?:再)?{STUDIO_STOP_ACTION})了?(?:吧)?|"
    r"(?:这次|这回|这轮|现在|本次)?(?:我|请|先|只|仅|请只|就)?(?:撤回|取消|收回|撤销|作废|忽略)(?P<object>[^,。!?\n;:]{1,26})|"
    r"(?:不用|不要|先别)(?:再)?(?:做|写|查|审|设计|安排|评审)(?P<refused>[^,。!?\n;:]{1,24})了")
STUDIO_PREVIOUS = re.compile(
    r"(?:这|那)(?:条|单|项|份|件事|个(?:需求|任务|请求|方案)?)|"
    r"(?:我)?(?:刚才|刚刚|之前|先前|前面|上面|上句|上一句|上一条|上条|上一个|前一条|前一个|刚说|刚提)(?:的|说的|提的)?"
    r"(?:那|这)?(?:一)?(?:条|个|件|项|段)?(?:需求|要求|任务|请求|指令|内容|安排|想法|提议|说法|话|消息)?")
STUDIO_IMPLICIT_WITHDRAW = re.compile(
    rf"(?:你这边|你)?(?:先|就)?(?:(?:别|不用|不要)(?:再)?{STUDIO_STOP_ACTION}了?|不{STUDIO_STOP_ACTION}了)|"
    r"当我没说|先(?:放下|放一?放|搁置|放一边|跳过|拿掉)")
STUDIO_EXPLANATION = re.compile(
    r"^(?:哦|哎|等等?|等一下|等下|想了想|临时有变|更正一下|就用他[们]?的|刚开完会)$|"
    r"(?:发错窗口|已经写好|有现成的|被砍|都延后|发来|找到.{0,14})了$")
STUDIO_CANCELLATION_CONTEXT = re.compile(
    # 已有运行结果和表头中的“跳过”均不是撤回任务。
    r"(?:^|[、\s])(?:\d+|[零一二两三四五六七八九十百]+)\s*(?:次|条|项|例)\s*跳过$|"
    r"(?:^|[、\s]|跑|测|执行|用例|测试|的)(?:\d+|[一二两三四五六七八九十]+)\s*次\s*(?:全|都|全部)跳过$|"
    r"(?:表头|列名|列顺序|字段).{0,20}、跳过$|"
    r"如果|假如|一旦|能否|是否|能不能|怎么|如何|为什么|何时|哪些|要不要|的是|之后|以后|按钮|没有|没让|"
    r"别取消|不取消|取消后|取消时|撤销后|被取消|自动取消|点击取消|玩家(?:主动|选择|点击|按下|手动|可以)|"
    r"打断|包括|包含|覆盖|触发|帮我|(?<!不)麻烦|给我|^(?:请)?(?:设计|写|做)(?:一个|一份|一套|一组)|"
    r"(?:编辑器|界面|工具栏|操作).{0,8}(?:加|支持|实现|允许)(?:一键|多步)?撤销$|"
    r"^(?:请)?(?:复现|验证|分析|检查).{1,18}(?:取消|撤销|暂停)$")
STUDIO_PAST = re.compile(
    r"(?:已(?:经)?|早就|刚刚|刚才)[^,]{0,9}(?:有了|好了|做完|写完|出完|结束|通过|过了|搞定|定了|跑完|完成)|"
    r"(?:做好|做完|写完|跑完|估完|结束|完成|搞定|通过|有现成的|定好|敲定|搞完|弄完|处理好|画好)了?$|"
    r"(?:不归我(?:管|负责)|有人(?:在)?(?:盯|负责|跟进|处理)|交给别人了|由别人负责|"
    r"我(?:会|来)?自己(?:做|弄|搞定|处理|负责|来|安排|解决)(?:了|就行|就好)?)$")
STUDIO_DURATION = re.compile(
    r"(?<![这那近前后好])(?:几|多少)个?\s*(?:工作日|人[天日]|小时|天|周|晚|月)|多久|多长时间|多少(?:时间|工时)|"
    r"什么时候|哪天|来不来得及|赶不赶得上|来得及|赶得上|够不够|够用吗|够吗|做得完吗|能(?:不能|否)(?:按时|赶上|交付|做完|完成)|"
    r"(?:能|可以|够)[^,]{0,15}(?:做完|做出来|完成|交付|交差|搞定|上线|收尾|赶完|跑完|写完|画完)(?:吗|么|不|没)$")
STUDIO_REPORTED = re.compile(
    r"^(?:我)?(?:之前|上次|上回|上周|昨天|当时|原来|刚才|刚刚|以前|有人|同事|老板|群里|没).{0,12}(?:说|问|提过|想知道)")


def _studio_finished(text):
    """分清已完成的陈述和对能否完成、哪些完成或通过依据的追问。"""
    if not STUDIO_PAST.search(text):
        return False
    for part in text.split(","):
        if STUDIO_REPORTED.search(part):
            continue
        if re.search(r"(?:记录|工单|表|报告|单)(?:里|中|上).{0,20}(?:填了|写了|标了|勾了)", part):
            continue
        if (STUDIO_DURATION.search(part) or re.search(
                r"能否|能不能|可不可以|是否|哪[些几项条个]|多少|凭什么|凭啥|"
                r"算不算|够不够|还缺|还差|还剩|(?:该|应当|应该|何时|什么时候)(?:完成|结束|通过)|[吗呢么]$", part)):
            return False
    return True


def _studio_positive(clause):
    """被拒绝的是整个动作，包括前置宾语。取舍问题和同一句中明确改口的目标除外。"""
    clause = clause.strip()
    refusal = STUDIO_SKIP.search(clause)
    if not refusal or re.search(r"哪些|哪个|哪块|哪项|什么|是否|能否|要不要|需不需要|可不可以", clause[:refusal.end()]):
        return clause
    correction = re.split(r"而是|改为|换成|只需要|只想|只要|只帮我|改做", clause[refusal.end():], maxsplit=1)
    if len(correction) == 2:
        return correction[1].strip()
    # “给出试玩方案但不要改工程”保留真正的前半个动作，“试玩先不做”不能只留下“试玩”。
    before = clause[:refusal.start()]
    if refusal[0] == "without":
        return before.strip()
    contrast = re.search(r"(?:但是|但|而|不过|并且|并|且|就行|即可|就好|就够了|就够|只要方案)\s*$", before)
    return before[:contrast.start()].strip() if contrast else ""


def _studio_material(match):
    """屏蔽资料名里的方法或命令。源码保留类型，连写的中文审查动作仍属于请求。"""
    filename = match[0]
    if not filename.endswith((".cs", ".py")):
        return " "
    # “请审查Inventory.cs”在文件名前没有空格。只保留操作，不能把命名中的玩法、测试等当目标。
    action = re.match(r"(?:请|帮我|麻烦|帮忙|先|再|把|对)*(审查|评审|走查|审一下|审一遍|审下|审一审)", filename)
    return (action[1] if action else "") + " 代码 "


def studio_document_operations(agents):
    """读取同版包的资料操作和交付条件。只接受字面短语，旧包无需补字段。"""
    if not agents:
        return {}
    try:
        source = agents.resolve() / STUDIO_OPERATIONS
        if source.resolve() != source:
            return {}
        rules = read_json(source, STUDIO_OPERATIONS_BYTES)
    except (OSError, RuntimeError):
        return {}
    if set(rules) - {"taskAliases", "existingResult", "outcomes", "decisions"} != {"documentOnly", "alsoProduce"}:
        return {}
    for kind, rows in rules.items():
        if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
            return {}
        for row in rows:
            if kind in ("outcomes", "decisions"):
                lengths = (4,) if kind == "decisions" else (3, 4)
                if (not isinstance(row, list) or len(row) not in lengths
                        or not isinstance(row[0], str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,60}", row[0])
                        or row[0] in STUDIO_MANUAL):
                    return {}
                row = row[1:]
            if not isinstance(row, list) or not 1 <= len(row) <= (1 if kind == "taskAliases" else 3):
                return {}
            for group in row:
                if (not isinstance(group, str) or len(group) > 512
                        or not all(term.strip() and len(term) <= 40 for term in group.split("|"))):
                    return {}
    return rules


def _studio_produces(text, operations):
    """“把你帮我写的发过来”只交付旧稿，“帮我写一份再发”仍有创作目标。"""
    if not operations:
        return False
    request = re.sub(r"(?:请你|帮我|给我)?(?:写|拟|做|起草|设计|制定|整理|分析|评审|审查|规划)(?:过|好|完)?的", "", text)
    return bool(_studio_score(request, operations["alsoProduce"]))


def _studio_withdraw_index(kept, topic, aliases):
    """在之前的目标中先找原名，再看同义词或重叠的具体对象。证据相同时选最近的一项。"""
    if not kept:
        return None
    if STUDIO_PREVIOUS.fullmatch(topic):
        return len(kept) - 1
    if len(kept) == 2:
        if topic in {"前者", "前一项", "第一项", "前面那件事"}:
            return 0
        if topic in {"后者", "后一项", "第二项", "后面那件事"}:
            return 1
    topic = re.sub(r"^(?:我|刚才|刚刚|之前|前面|刚说|刚提|这次|本次|那个|这个|这套|那套|的|写|做)+|"
                   r"(?:的需求|的要求|的事|这单|这活儿|[这那](?:条|份|块|项|件事|部分))$", "", topic)
    if len(topic) < 2:
        return None
    # 只有命名的对象参与匹配，不能只凭“一份”“需求”取消其他交付。
    if topic in {"要求", "需求", "一份", "一个", "的那", "那个"}:
        return None
    # 只共享泛称时不猜，例如取消推广计划不应连带撤回测试计划。
    pairs = {topic[i:i + 2] for i in range(len(topic) - 1)} - {
        "要求", "需求", "一份", "一个", "的那", "那个", "计划", "方案", "文档", "工作", "设计", "安排",
        "清单", "版本", "任务", "系统", "模块", "问题", "操作", "内容", "说明", "角色", "玩家", "这次"}
    synonyms = [row for row in aliases if _studio_score(topic, [row])]
    empty = (False, False, 0)
    best, index = empty, None
    for i, goal in enumerate(kept):
        score = (topic in goal, bool(_studio_score(goal, synonyms)), sum(t in goal for t in pairs))
        if score != empty and score >= best:
            best, index = score, i
    return index


def _studio_revised_parts(parts, aliases):
    """只在本条消息内核对已撤回的目标。更早的对话由会话自身判断，不读写历史请求。"""
    kept = []
    for part in parts[:12]:
        # 长枚举、表格或日志仍由原来的过滤处理，不能按每个逗号向前重复查找。
        if part.count(",") > 32 or not re.search(r"撤|收回|取消|作废|忽略|暂停|停掉|划掉|去掉|没说|换个|重新|了|别|不|放|搁置|跳过|拿掉|自己|留给|有人|约好", part):
            if part.strip():
                kept.append(part)
            continue
        rest = []
        withdrew = False
        pieces = re.split(r"[,：:]|(?<=撤回)(?=改做|改成|改为|换成)|(?<=作废)(?=改做|改成|改为|换成)", part)
        for pos, piece in enumerate(pieces):
            phrase = piece.strip()
            if STUDIO_RESTART.fullmatch(phrase):
                # “算了，排期先放一放”只撤回随后点名的工作。
                if phrase == "算了" and pos + 1 < len(pieces) and STUDIO_WITHDRAW.fullmatch(pieces[pos + 1].strip()):
                    continue
                kept.clear()
                rest.clear()
                continue
            implicit = STUDIO_IMPLICIT_WITHDRAW.fullmatch(phrase)
            withdrawal = STUDIO_WITHDRAW.fullmatch(phrase)
            if not implicit and (not withdrawal or STUDIO_CANCELLATION_CONTEXT.search(phrase)):
                rest.append(piece)
                continue
            # “撤回这项，不用做了”说的是同一次撤回，不接着删除更早的工作。
            if implicit and withdrew and not rest:
                continue
            withdrew = True
            topic = "上一条" if implicit else next(x for x in withdrawal.groups() if x)
            # “音效我找到了，不用再配了”撤回音效。解释和插话本身不占一个交付位置。
            if implicit and rest and (found := re.fullmatch(r"(.{2,12}?)我.{0,18}找到了", rest[-1].strip())):
                topic = found[1]
            previous = ",".join(p for p in rest if p.strip() and (
                STUDIO_REQUEST.match(p) or not STUDIO_EXPLANATION.search(p.strip())))
            rest.clear()
            if previous:
                kept.append(previous)
            # “等一下，同事已经交接过了。这份不用做了”指向上一个请求，跳过中间的说明。
            if STUDIO_PREVIOUS.fullmatch(topic):
                while kept and all(STUDIO_EXPLANATION.search(p.strip()) or _studio_finished(p.strip())
                                   for p in kept[-1].split(",") if p.strip()):
                    kept.pop()
            index = _studio_withdraw_index(kept, topic, aliases)
            if index is not None:
                kept.pop(index)
        if rest:
            kept.append(",".join(rest))
    return kept


STUDIO_SETTLED = re.compile(r"(?:已经|上次|之前|刚才|早就|当时).{0,12}(?:拍板|定稿|排好|分好|敲定|定下|定好|确定)了?(?:,|$)")
STUDIO_ATTACHED = re.compile(r"(?:附了|旁边有|后面有|已经标了).{0,20}(?:单|页|表|记录|附件|清单|编号)(?:,|$)")
STUDIO_READ_VALUE = re.compile(r"(?:直接|只要?|就)(?:报|读|念)[^,]{0,15}(?:那个数|这个数|原值|原数|数字|数值)$")
STUDIO_RECORD_SOURCE = re.compile(
    r"(?:表|稿|单|报告|记录|清单|用例|文档|名单|纪要|对比|日志|说明|方案|看板|工单|卡片|单子|公告|短文|安排|截图|回执|周报|日报|页)"
    r"(?:里|中|上|内)|已填好|已排好|上次定的|原回答|原话|原句|原文|原段落|原编号|原路径|"
    r"(?:已经|之前|上次|已)(?:写好|填好|标了|写了|填了|列了)")


def _studio_record_request(text, operations):
    """把材料与本次要求一起看。只有明确查旧值或照做编辑时，才连同背景一起跳过。"""
    # 先确认任务落在具体记录或附件上。缺少材料时，“几轮够”“谁来做”等仍可要求推算或安排。
    record = STUDIO_SETTLED.search(text) or STUDIO_ATTACHED.search(text) or STUDIO_RECORD_SOURCE.search(text)
    # “填了几分钟”在问现值。“填几分钟才够”要求决定参数，不能取前半句当作答案。
    if (not re.search(r"[$/][a-z]|建议|怎么|如何|评估|调整|复核|验证|判[定断]|设计|取舍|算一|估一|另外|顺便|再帮|还要|应该|是否|能否|合适|合理|够不够", text)
            and re.search(r"当前|现在|现有|默认|线上|配置|表[里上中]|查[下看]|翻下|看下|已[经填有]", text)
            and re.search(r"(?:(?:配|填|标|写|定|设置|设|登记)(?:的|了|成|为)[^,]{0,12}(?:多少|几)"
                          r"(?:秒钟?|毫秒|分钟|小时|个?人[天日]|天|点|枚|个|次|张|级|金币|预算)?(?:来着)?|"
                          r"(?:原值|原数|现值|时间|实际值|当前值|配的值)(?:查给我|告诉我|报给我|给我)(?:就行|即可)?)$", text)
            and not re.search(r"才|能否|[要能]够|想|调|需要|至少|最多|最少|达标|更好|合适|可以", text.rsplit(",", 1)[-1])):
        return True
    # 在已有材料之间搬运内容时，要求同时有具体对象、搬运动作和目的地。
    transfer = re.search(
        r"(?:链接|地址|附件|截图|录屏|录像|序号|行号|编号|时间码|批注|原话|原文|原句|表头|原路径|列名|栏位|这几列|这几行|结果)"
        r"[^,]{0,15}(?:补到|附到|贴到|加到|放到|放在|粘到|拷到|抄到|誊到|导成|分到|移到|挪到)"
        r"[^,]{0,18}(?:表|单|卡|文档|记录|报告|清单|任务|页|行|列|组|图下|最前|最上|最后|周报|日报)", text)
    if not record and not transfer:
        return False
    # “表里写的最多几次”查询原有上限。限定为紧跟在记录动词后的字段，防止抹掉后续推算。
    if (record and re.search(r"(?:写的|填的|标的|登记的|写着)(?:是)?(?:最多|最少|至少)(?:能|可以)?"
                            r"(?:进|打|玩|跑|用|买|参加|挑战)?(?:几|多少)(?:次|轮|局|天|关|个)$", text)
            and not re.search(r"估算|推算|反推|验证|核对|判断|算一下|建议|怎么|是否", text)):
        return True
    # 一句话也可能先查记录，再据此作判断。不能因前半句是读取操作丢失后面的专业目标。
    # “测算表”是材料名，“按表测算”仍然是新的工作。
    if (_studio_produces(re.sub(r"(?:估算|测算|试算|推算)(?=表|页|单|记录|报告)", "", text), operations)
            or re.search(r"是否|能否|能不能|会不会|够不够|合适|合理|为什么|怎么|如何|该不该|应该|是不是|"
                         r"才[能够算该应会]|能进|能过|能上|就能|要几.{0,6}才|建议|达标|拦版|准入|谁来做|"
                         r"需要|推算|反推|至少|至多|最多能|分析|评估|验证|复盘|诊断|排查|优化|"
                         r"值得|划算|先修|先改|优先处理|优先修|该选|该留|该删|该砍|该调|该做|优先级怎么|"
                         r"(?:排|定|分)(?:个|一下|好|出)?(?:优先级|先后|顺序|轻重)|"
                         r"[,并](?:且|请|再|还|要|需|帮我|给我)*(?:对比|比较|核对|审|分|算|查明|选|挑|试|测|设计|写|补一|安排|排一|出一|总结|整理)", text)):
        return False
    # 明确问记录里已经填入的值或选项人数，保留“填多少才够”等需要判断的问法。
    if record and (STUDIO_READ_VALUE.search(text) or re.search(
            r"查一下|查下|查查|看一下|看下|看看|读一下|读出|读给我|找出|找给我|翻出|告诉我|贴给我|贴出|摘给我|发给我|报一下|抄一下|已经标了|"
            r"(?:填了|填的是|实填|登记了|记录的是|勾选了|选了)[^,]{0,20}(?:多少|几)(?:个?人[日天]?|次|天|小时|项|个|条|分|份|人次)?$", text)):
        # 查某条记录是否存在，不代表要求证明它够用。附带判断或新的交付时保留原请求。
        if (record.group()[:-1] in {"清单", "用例", "工单", "表", "看板", "名单"}
                and re.fullmatch(r"有没有[^,]{1,32}", text[record.end():])
                and not re.search(r"证明|证据|风险|问题|遗漏|漏掉|缺口|充分|完整|冲突|矛盾|还要|另外|顺便", text)):
            return True
        if re.search(r"(?:多少|几[次分人天轮条个秒页场关步]|哪[位个天条项一页几]|谁|几点|啥时候|什么时间|什么值|"
                     r"原回答|原话|原句|原文|原段落|当时定|最后定|最终选|当时选|记录的值|填的数|写的.{0,12}日期?|"
                     r"(?:天数|总数|人数|工时|次数|得分|均值)(?:读给我|抄给我|贴给我|发给我))", text):
            return True
    # 固定改动须同时给出操作和落点。要求重新设计、挑选内容或决定新值时不能据此跳过。
    if transfer and (record or re.search(r"把|将|帮我|请|麻烦", text)):
        return True
    if not record:
        return False
    return bool(re.search(
        r"(?:空行|多余的空格|多余的标点).{0,4}(?:删掉|删除|去掉|去除)|(?:删掉|删除|去掉|移除).{0,12}(?:空行|多余的空格)|"
        r"(?:标个星|标星|加星|加个星|打个勾|加个勾|标个记号)|"
        r"(?:改成|改为|移到|挪到|换到|换成|放到|调到)(?:第[\d一二三四五六七八九十]+[行列页段]|(?:下|本|这)?(?:周|星期)[一二三四五六日天])", text))


def _studio_literal_output(text):
    """抄录指定字段或按指定键排序，无需从材料中判断取舍。"""
    # 单元格里的列名可能是个问句。只有搬运现成字段时才把问句视为原文。
    if re.fullmatch(r"(?:请|帮我)?把[^,]{0,10}(?:填好|写好|列好)的[^,]{1,48}(?:这|那)[一二两三四五六七八九十\d]+"
                    r"[格行列](?:挪|移|搬|复制)到[^,]{1,8}(?:,[^,]{1,18}(?:照旧|不动|留在原处))?", text):
        return True
    if (len(text) > 220 or re.search(
            r"[$/][a-z]|是否|能否|能不能|怎么|如何|应该|该不该|哪些|哪几|还缺|原因(?!那一列|这一列|列)|复盘|判断|"
            r"分析|规划|风险|找出|制定|设计|优先|验收条件|核对|排查|验证|复核|评估|评审|检查|方案|建议", text)):
        return False
    return bool(re.search(
        r"(?:日志|录屏|截图|素材|附件|录像|报告|记录)(?:文件)?(?:一起|全部|单独|都)?(?:打包|压缩|归档)(?:好|一下|发我|给我)?$|"
        r"(?:字段|内容|原值|原文|数据).{0,10}(?:照搬|原样保留).{0,5}$|"
        r"(?:备注|名单|时间表|记录|原话|原文|[那这一]一?列).{0,18}(?:抄到|贴进|拷出|复制过来|照搬)|"
        r"(?:清单|名单|表格|看板).{0,10}按(?:负责人|姓名|时间|日期|组名|编号)(?:排序|排一?下|分组)|"
        r"(?:次序|顺序|安排|名单|分工)(?:就)?(?:这么|这样)?定了.{0,20}(?:改成|排成|转成).{0,12}(?:行|列|表格|列表)|"
        r"按(?:文件名|编号|关卡号|序号|时间码|日期|行号|(?:提交|创建|修改|运行)时间)(?:的?顺序)?"
        r"(?:从小到大|从大到小|升序|降序|排序|排好(?=,|$))|"
        r"(?:照抄|原样|原封不动|一字不改|照原文|原话|原句|逐字|原顺序).{0,24}(?:摘|抄|贴|发我|发给|列出|复制|放到)|"
        r"(?:放进|放到|列到|填入|写到|移到|放在)[^,]{0,18}(?:周报|日报|文档|记录|表格|清单|纪要|报告)[^,]{0,14},"
        r"(?:只需|只要)?(?:保留原话|保留原文|一字不改|原样保留)(?:即可|就行)?$|"
        r"(?:按句分行|各写一行|按行抄|抄成|制表符分隔|加上?双引号|放进.{0,5}反引号|"
        r"(?:用|加个)(?:逗号|顿号|斜杠|换行符|分号)(?:串|分|隔|$)|填成一行\s*csv)|"
        r"(?:截图|附件|日期|时间|约的|定的|改的).{0,20}(?:分别是什么|是哪个包|是周几|是几点|是哪天)|"
        r"(?:缩略图|插图|图片).{0,10}(?:调成|改成|缩到|统一为)(?:一样|相同|同样)[高宽大]|"
        r"按(?:表里|文里|记录里|原文)的?(?:数字|原话|原句).{0,6}(?:发我|回我|给我)|"
        r"(?:抄下|抄出|抄给|抄一|复制|粘贴|摘出|摘给|照搬|照录|誊到|摘录).{0,32}(?:编号|原文|原话|字段|日期|名字|链接|文件名|列|行|格)|"
        r"(?:这|那|第)[一二两三四五六七八九十\d]*[列行格].{0,8}(?:挪到|放到|贴到|复制到|移到|导成|导出为)|"
        r"(?:链接|附件|序号|原路径|原文).{0,10}(?:按这个顺序|照原顺序)?(?:放到|移到|贴到|挪到).{0,12}(?:页|表|单|卡|最前面)", text))


def _studio_existing_operation(text, operations):
    """只处理一个目标。已有成果可作为背景，不能盖过本次仅要求的资料操作。"""
    if not operations.get("existingResult") or len(text) > 300:
        return False
    if re.fullmatch(r"[^,]{1,48}(?:确认|签字|定稿|核准|批准)了?,(?:直接|只要)?照(?:着|抄)[^,]{1,18}"
                    r"(?:填进|填入|抄进|抄到)[^,]{0,12}(?:表|单|页|格)(?:就好|就行|即可)?"
                    r"(?:,[\w\s、.]{1,64})?", text) and not re.search(r"[$/][a-z]|帮我|同时|顺便|再做|另[外请]|能否|怎么|哪些", text):
        return True
    # “把这份原型说明转成 PDF”和“核对说明能否证明原型达标，输出 PDF”不同。
    if re.search(r"[$/][a-z]|(?:选用|调用|使用|启用|执行)\s*[a-z]|"
                 r"(?:并|还|再|先|请|能否|麻烦|希望|帮我|给我|你来|需要|想让你|想请你)(?:我|你|我们)?"
                 r"(?:分析|评估|复盘|评审|复核|验证|复现|复测|检查|审|设计|规划|画|拆|测|写|拟|建|安排|定|起草|制定|列一|排个|准备|策划)|"
                 r"能证明|证明什么|还缺什么|站不站得住|是否成立|哪.{0,4}成立|怎么调整|走一遍|跑一遍.{0,15}(?:流程|功能|实机)|"
                 r"是否一致|哪里一致|互相冲突|哪些冲突|哪里冲突|互相矛盾|逐项检查|逐条核对|附原话|附上原话|"
                 r"要交的|交付物|要补的|怎么改|怎么做|怎么验|合不合理|值不值得|该不该|需要哪些|哪些需要|"
                 r"判断|找问题|查原因|查出原因|分析原因|找出原因|提出(?!来)|撰写|建议|制定|要不要|可行性|怎么处理|"
                 r"改完.{0,6}(?:看|试|验|跑)|复测一|重新设计|重新整理|写成一|给个方案|排个计划", text):
        return False
    # 现成用例里直接替换一个给定值，不要求构造测试工具。比较或推算新值仍按制作需求判断。
    if re.search(r"(?:已有|现成|原有).{0,16}(?:方法|用例|脚本|场景).{0,24}(?:初始|起始|默认).{0,10}"
                 r"(?:改成|设为|换成|改为)\s*[零一二两三四五六七八九十百\d]+(?:格|个|点|次|秒|层|枚|级|%)?$", text):
        return True
    if re.fullmatch(r"[^,]{1,28}(?:就定|定为|改成|改到|调到|设为)\s*[零一二两三四五六七八九十百\d.]+\s*"
                    r"(?:秒|毫秒|分钟|点|次|枚|级|%),(?:直接|就)(?:改掉|改了|改吧|改好|照做|按这个改)(?:吧|就行)?", text):
        return True
    # 任务记录有确定的新工时。还要估算、评审或重新分配时保留判断。
    if (re.search(r"(?:任务卡|工单|看板|卡片|工时表|排期表).{0,16}(?:工时|耗时|工期)(?:改成|改为|设为|填成)"
                  r"\s*\d+(?:\.\d+)?\s*(?:人日|人天|小时|工作日|天)$", text)
            and not re.search(r"是否|能否|吗|怎么|如何|谁来|重新|根据|推算|估算|检查|影响|排一|再排|够不够", text)):
        return True
    # 指定替换值并明确保持原安排，只改字段。
    if (STUDIO_RECORD_SOURCE.search(text)
            and re.search(r"(?:负责人|经办人|执行人|接手人|日期|标题)(?:统一|全部|都)?(?:换|改|替换)(?:成|为)"
                          r"[^,?哪谁]{1,20},(?:排期|分工|工时|优先级|其他|其余).{0,10}(?:不变|照旧|不动)$", text)
            and not re.search(r"是否|能否|吗|合适|合理|怎么|如何|谁来|重新|根据|选出", text)):
        return True
    # 清单中只替换给定的路径片段。要求核对引用、影响或迁移方案时仍按原请求判断。
    if (re.search(r"(?:清单|表格|表[里中上]|文档|列表).{0,16}路径的?(?:开头|前缀|后缀|末尾)"
                  r"[^,]{0,18}(?:替换|改|换)(?:为|成)[^,]{1,32}"
                  r"(?:,(?:其余|其它|其他|文件|原文件|素材|资源|保留).{0,10}(?:不动|不变|别动|不碰|照旧))?$", text)
            and not re.search(r"影响|分析|检查|验证|复核|核对|评审|评估|迁移|引用|加载|风险|方案|预算|清理|"
                              r"确认|排查|哪些|能否|是否|怎么|如何|需要|吗|[?？]", text)):
        return True
    # “重跑已有用例”是一次操作。“挑出哪些值得重跑”需要决定覆盖范围。
    if (re.search(r"用例|场景|测试|检查项|回归", text)
            and re.search(r"挑出|选出|筛出|筛选|挑哪些|选哪些|补全|补齐|补上|哪些要|哪些该|哪些值得|该跑哪些|要跑哪些", text)):
        return False
    # 给出两项实测数，只求占比或涨跌幅。要求解释原因、评估是否达标时保留专业判断。
    if (re.search(r"(?:通过率|失败率|成功率|合格率|完成率|占比|百分比|降幅|增幅|增长率|下降率|折扣率)(?:是|有|为|等于)?(?:多少|几成|百分之几)|"
                  r"(?:涨|跌|降|下降|减少|提升|增长|增加|占)(?:了|约|多少)?(?:百分之几|多少[%％]|几成)", text)
            and len(re.findall(r"\d+(?:\.\d+)?|[零一二三四五六七八九十百千万两]+(?=次|局|人|个|条|帧|场|关|项|秒)", text)) >= 2
            and not re.search(r"目标|希望|想让|要让|保证|至少|最多|是否|能否|合理|评估|分析|达标|预期|原因|排查|优化|怎么|如何|测试计划|复现|验收|复核|诊断|定位|验证|设计|需要|应该|还要", text)):
        return True
    # 引号里的原文已经遮蔽。只有明确替换指定文本才属于纯编辑。
    if re.search(r"(?:\s+|,(?=请|帮我|麻烦))(?:从\s+)?(?:请|帮我|麻烦)?(?:统一|全部|都|直接)?(?:换|改|替换)(?:成|为|回)\s*(?:吧|下|就行|即可|一下)?(?:$|,)", text):
        return True
    return bool(_studio_score(text, operations["existingResult"]) or _studio_record_request(text, operations))


def _studio_arithmetic_only(text):
    """给了具体数值且只问合计、实付或余额时跳过制作。保留调参、进度推算和并行任务。"""
    if re.fullmatch(r"(?:请|帮我|只想|只要|只需|单纯|只)*(?:算|算下|算一下|计算|合计|汇总|统计)"
                    r"(?:这|前|最近)?[零一二三四五六七八九十百两几\d]+(?:局|场|天|次|轮)的?"
                    r"(?:金币|奖励|积分|得分|钻石|代币)(?:总数|总量|合计|总和|一共多少)[。!?]*", text):
        return True
    if len(text) > 240:
        return False
    # 工时、积分或货币只是单位。用户只要对列出的实数求和时，不预测下一轮。
    if (re.search(r"(?:合计|总计|总和|结算分|总分|相加|加起来|加一起)", text)
            and re.search(r"算[一出下]|计算|求和|合计|多少|是几[?。]?$", text)
            and len(re.findall(r"\d+(?:\.\d+)?\s*(?:人天|工时|小时|分|个|人|枚|张|点)", text)) >= 2
            and not re.search(r"[$/][a-z]|顺便|另[外请给]|同时|再[帮做写算]|并[且查给]|估|预测|分析|复盘|查|验证|检查|"
                              r"设计|制作|规划|排期|分工|怎么|怎样|如何|是否|合理|合适|达标|[能够要最第才]|[吗呢]|"
                              r"测[试算]|用例|原型|交付|评审|安排|(?:写|做|给|画|列|出)[份个一张套]|[另附]加", text)
            and all(re.search(r"\d|合计|总计|总和|结算分|总分|相加|加起来|加一起", p)
                    for p in re.split(r"[。!?\n;]+", text) if p.strip())):
        return True
    units = "个枚块点颗张次份人本瓶件发层只分步格片把间星"
    # 只补充明确的时长换算，不把“几关”或“几天”泛化成算术问题。
    duration = r"(?:个?小时|分钟|秒钟?)"
    # “还有好几次”只描述背景。另一项交付中的版本号也不能当成算式的一部分。
    question = rf"(?:多少|(?<!好)几(?:[{units}]|{duration}|$))"
    if not re.search(
            r"(?:一共|总共|合计|总计|[加合]起来|算下来|共|剩下?|实付|实际付|到手|净[得赚涨增减少]|"
            r"总(?:收益|收入|支出|伤害|消耗)|账上|余额|各[扣减得用]|涨了|"
            r"(?:打|跑|刷|玩|领|过)(?:完|满|了)\s*[一二两三四五六七八九十\d]+\s*[局轮次关天]|"
            r"扣掉|等于|总和|总分|还有|还空|现在有|现在进度|最后有|跑了|走了|拿了|花了|获得了|总计获得)"
            r"[^,。!?\n;]{0,8}" + question, text):
        return False
    # 仅整条消息都在描述算式时短路。前后另有一句交付要求就分别解析。
    time_units = rf"|{duration}|关" if re.search(rf"(?:每关|每个|每次|每局).{{0,8}}{duration}", text) else ""
    quantity = rf"(?:\d+(?:\.\d+)?|[零一二三四五六七八九十百千万两]+(?=[折{units}]{time_units}))"
    if any(not re.search(quantity + "|" + question, clause) or re.search(
            r"(?:整理|归纳|撰写|起草|准备|拟定|梳理|编写|生成|补写|改写)(?:一份|一段|一版|一个|一张|一套|一篇)", clause)
           for clause in re.split(r"[。!?\n;]+", text) if clause.strip()):
        return False
    if re.search(r"目标|希望|想让|需要让|打算让|保证|至少|至多|最[低高多少快慢早晚]|上限|下限|"
                 r"合理|合适|划算|平衡|取舍|概率|几率|期望|平均|分布|保底|能否|能不能|够不够|会不会|"
                 r"才[能够]|要多久|几天|第几|怎么|如何|为什么|调[整到高低]|该[给调改]|改[成到]|"
                 r"够.{0,5}(?:几|多少)|[能可].{0,5}(?:几|多少).{0,6}(?:局|次|轮|关|层)|达标|凑够|集齐|"
                 r"验证|检查|评审|设计|规划|方案|测试|用例|复现|试玩|人天|排期|原型|交接|访谈|策划|上线|"
                 r"做[个一份]|画[一两几]|写[一份]|另[外给]|顺便|同时|再[请帮给做写画]|[$/][a-z]", text):
        return False
    return len(re.findall(quantity, text)) >= 2


def _studio_update_only(goals, operations):
    """整条消息仅同步已发生的结果时跳过。只要有独立问题，就保留前文作为判断依据。"""
    if not goals or len(goals) > 4 or any(len(g) > 120 for g in goals):
        return False
    text = " ".join(goals)
    if not re.search(r"就好|就行|通知|同步|留言|记录|已经|都|刚刚|用了|说一声", text):
        return False
    if (any(_studio_questions(goals)) or _studio_produces(text, operations)
            or re.search(r"[$/][a-z]|请用|选用|调用|启动|执行|设计|制作|整理|分析|评审|需要|还要|"
                         r"(?:做|写|列|排|画|出|补)[份个一张套组]|确认|核对|评估|准备|再帮|另外|顺便", text)):
        return False
    if re.search(r"跟你说一声(?:就好|而已)?$|只[是做当].{0,8}(?:通知|同步|留言|备忘|记录)(?:,不用处理)?$|"
                 r"(?:你这边)?知道就[好行]$|^同步一下,.{1,80}(?:说好|交代好|安排好)[了啦]$", text):
        return True
    return all(re.search(r"(?:已经(?:修完|签过字|定了.{1,12})|只?用了[一二两三四五六七八九十\d]+[天周]|"
                         r"(?:我都|都已|都已经|已经|刚刚|全都|都)(?:过了|修好|接好|签字|交了|发了|跑完|做完|打通|上线|收工))了?$", g)
               for g in goals)


def _studio_parameter_choice(text):
    """有游戏目标和多个具体备选值时，按约束比较参数。版本、采购和普通出行选择不凭数字推断。"""
    if (len(text) > 240 or not re.search(r"游戏|玩法|开局|玩家|新手|过关|通关|关卡|体力|技能|每局|每波|满级|完赛|连击", text)
            or re.search(r"现实中|现实里|现实生活|实际出行|线下接送|版本|帧率|分辨率|刷新率|内存|机型|预算|带宽|线程|打包|安装|屏幕|fps|sdk|unity", text)
            or not re.search(r"想让|想把|想在|希望|目标|要让|至少|刚好|恰好|不得超过|不能超过|控制在|限制在", text)):
        return False
    # 反推每份的整数上下界。普通车次、排班算术等缺少游戏背景时不单独推荐。
    if (re.search(r"每[\w]{1,5}(?:最少|最多|至少|至多|最低|最高)[\w]{0,4}(?:多少|几)", text)
            and len(re.findall(r"\d+(?:\.\d+)?", text)) >= 2):
        return True
    # 目标、候选和选择动作缺一不可。单独的“要不要改成 15 秒”不属于多个数字间的比较。
    return bool(re.search(r"(?:选|用|设为|设成|取|改成|改到)\s*\d+(?:\.\d+)?[^,。!?]{0,18}"
                          r"(?:还是|或者|或|和|、)\s*\d", text))


def _studio_clauses(prompt, agents=None, *, operations=None):
    """按目标划分短句。保留问法和目标上下文，引用、指令示例与拒绝不能充当执行信号。"""
    text = unicodedata.normalize("NFKC", prompt[:16000]).casefold()
    text = re.sub(r"\x60\x60\x60[\s\S]*?(?:\x60\x60\x60|\Z)|(?m:^[ \t]*>.*$)|\x60[^\x60\n]+\x60", " ", text)
    text = re.sub(r'“[^”\n]*”|「[^」\n]*」|《[^》\n]*》|"[^"\n]*"', " ", text)
    # 拆句会去掉问号。只在完成态的反问中保留语气，区分“周五能做完？”和“周五能做完。”
    text = re.sub(r"((?:能|够|可以|算|敢|就|真|判)[^,。!?\n;]{0,18}(?:做完|完成|搞定|写完|跑完|通过|结束|交付|收尾))(?=\?)",
                  r"\1吗", text)
    # 编号属于排版。不要把“1. ”当作额外目标，挤占短句预算或隔断前后两句。
    text = re.sub(r"(?m)^[ \t]*(?:[-*+]|\d{1,2}[.)、])[ \t]+(?=\S)", "", text)
    if re.search(r"(?:不用|不要|不想走|别|跳过|不走|禁用|不使用).{0,8}(?:制作体系|制作流程|game studios|studio技能|任何技能|任何工作流)", text):
        return
    if _studio_arithmetic_only(text):
        return
    # “帮忙看下录像？只要剪掉片头”中，看片是加工的前提。其余句子保留独立判断。
    text = re.sub(r"(?:[?。!]|,)(?=(?:只要|只需|只用|就)(?:剪掉|裁掉|去掉)(?:开头|片头|片尾))", "", text)
    # “花几天”可以是在问表中旧值。后句明确只让照读时，不另推一次估算。
    if (len(text) <= 140 and re.fullmatch(
            r"[^。!?\n;]{1,90}(?:多久|几天|多少|几次|多少天|多长|多少秒|几分钟|几级|几条)[^。!?\n;]{0,12}[?,。!]"
            r"(?:只要|只需|只用|只|直接)?(?:从|按|照|看)?(?:配置表|表单|工单|表|配置|规则|文档|记录)(?:里|上|中)?"
            r"(?:(?:查|读|抄|看|取)(?:一下|出|出来)?(?:原值|现值|原数|原文|原始值|填好的数字)|填的|(?:读|抄)出来)(?:就行|即可)?[。!]*", text)
            and not re.search(r"[$/][a-z]|另外|同时|顺便|还要|并且|帮我(?:分析|评估|计算)", text)):
        return
    # 明确转题不沿用上一件事。没有上下文的省略句交给当前会话按语义补全，不跨会话猜测。
    text = re.split(r"换个话题|不聊这个|另一个问题|另起一件|换[个件]事|先不管|先不谈", text)[-1]
    text = re.sub(r"(?:还是)?按原计划(?:来|做|继续)?", "照旧", text)
    # “刚接手”是背景，后面明确只需处理工程故障时不展开入组流程。
    if (re.search(r"刚(?:刚)?(?:接手|入组|入职|进组|进项目)", text) and
            re.search(r"黑屏|闪退|报错|崩溃|异常|编译失败|打包失败", text) and
            not re.search(r"交接|培训|上手|新人|清单|文档|计划|方案|复盘", text)):
        text = re.sub(r"刚(?:刚)?(?:接手|入组|入职|进组|进项目)[^,。!?\n;]*", " ", text)
    # 限制每轮匹配成本，长日志或代码仍由会话本身判读。
    # “整理试玩并交给同事”含两个交付。否定范围内的并列动作不能被拆成新的肯定请求。
    # 上句的“复制到”“贴到”可能是玩法的一部分，不能吞掉逗号后的独立请求。
    parts = re.split(r"[。!?\n;]+|(?<=[a-z])\.\s+|,(?=(?:请你|帮我|麻烦你)(?:排一|排下|估一|估算|评估|验证|判断|设计|分析|评审))|"
                     r",(?:但(?:是)?|然后|接着|同时|另外|此外|顺手|顺便|另给|还要(?=列出|整理|分析|准备|写)|也(?=帮)|"
                     r"[一二三]是|挑一个|再(?=重新|单独|准备|整理|列一|设计|制定|评审|[帮把请做给安排用挑写加补]|按[^,。!?\n;]{1,18}排))", text)
    goals = []
    if operations is None:
        operations = studio_document_operations(agents)
    for part in _studio_revised_parts(parts, operations.get("taskAliases", [])):
        if STUDIO_SKIP.search(part):
            goals.append(part)
        else:
            goals.extend(re.split(r",?并(?:且)?(?=交给|给|安排|列出|整理|准备|提供|做一|出一|写一|检查|复核|评审|设计|规划|估算)", part, maxsplit=2))
    # 按单个交付判断，资料加工不吞掉另一条需求。紧邻的旧材料介绍不再单独用作新目标。
    goals = goals[:12]
    existing = {i for i, part in enumerate(goals) if _studio_existing_operation(part, operations)}
    # 办公室打印券等非游戏场景里，后面常单独问一句“还能用几次”。
    # 保留同一请求里的独立游戏或工程目标。
    if (len(goals) == 2 and re.search(r"办公室|通勤|团建|现实中|现实里|非游戏", goals[0])
            and not re.search(r"玩家|游戏里|游戏中|玩法|关卡|金币|道具|项目|unity|nova|[$/][a-z]", text)
            and re.fullmatch(r"(?:最多|最少|至少|至多|再|还)?(?:能|够|可以|要)?[一-鿿]{1,4}(?:几|多少)[份个张杯次趟件本]"
                             r"(?:就够了|才够|够了|能用|就行)?", goals[1])):
        return
    if _studio_update_only([part for i, part in enumerate(goals) if i not in existing], operations):
        return
    # 给了一段材料，再要求抄录。仅越过紧邻的陈述，遇到先前的独立目标或命令立即停止。
    if operations.get("existingResult"):
        for i, part in enumerate(goals):
            if not _studio_literal_output(part):
                continue
            existing.add(i)
            if re.match(r"另|顺便|还要|同时|其次|再帮", part):
                continue
            for j in range(i - 1, max(-1, i - 8), -1):
                prior = goals[j]
                if (len(prior) > 140 or STUDIO_REQUEST.match(prior) or re.fullmatch(r"[$/]?[a-z][a-z0-9-]+", prior)
                        or not (STUDIO_RECORD_SOURCE.search(prior) or STUDIO_ATTACHED.search(prior)
                                or re.search(r"文件名|记录|清单|交接包|目录|附件|填的|已经|里|有|在|约定|上次|上回|以前|之前|原来|"
                                             r"周[一二三四五六日末]|下周|这周|上周|当天|上午|下午|晚上|[上下]批|"
                                             r"用了|过了|换了|改了|放了|附了|留了|昨[天晚]|这[次回]|上[轮批]|"
                                             r"[零一两三四五六七八九十\d]+\s*(?:次|小时|人天|天|项|张|段|关|份|个|包|轮|遍|版|款|条|周)", prior))
                        or re.search(r"[$/][a-z]|请|帮|想让|麻烦|怎么|如何|是否|能否|要不要|能不能|多少|"
                                     r"哪|谁|为什么|给我|查一下|制定|设计|写一|做一|制作一|归纳|分析|判断|评审|评估|核对|"
                                     r"安排一下|排一|盘点|验证|验收一下|查出|找出|拟一|规划|给个|列一|估一", prior)):
                    break
                existing.add(j)
    # “上次定好了。查给谁了”只查旧安排。前句有独立要求时，两边仍各自解析。
    for i in range(1, len(goals)):
        previous = goals[i - 1]
        if (len(previous) <= 120 and len(goals[i]) <= 120
                and (STUDIO_SETTLED.search(previous.rsplit(",", 1)[-1]) or STUDIO_ATTACHED.search(previous)
                     or STUDIO_RECORD_SOURCE.search(previous) and STUDIO_READ_VALUE.fullmatch(goals[i])
                     or i in existing and re.search(r"(?:不是有.{1,30}吗|(?:时长|尺寸|大小|长度)各?是多少|"
                                                    r"(?:看板|表|单)上.{0,12}还是空的|已经签过字了|已经定了[^,]{1,10})$", previous))
                and not STUDIO_REQUEST.match(previous)
                and not re.search(r"[$/][a-z]|帮我|请你|麻烦|能否|怎么|如何|为什么|是否|要不要|判断|评审|分析|复核|检查", previous)
                and (i in existing or _studio_existing_operation(previous + "," + goals[i], operations))):
            existing.update((i - 1, i))
    for i, part in enumerate(goals):
        if i in existing:
            continue
        if (i + 1 in existing and not STUDIO_REQUEST.match(part)
                and not re.search(r"[$/][a-z]|(?:帮我|请你|麻烦|顺便|需要|还要|另外|能否|怎么|如何|为什么)", part)
                and re.search(r"(?:(?:都|已|已经|写|填|列|放|记|贴)在.{0,15}(?:表里|表中|清单里|文档里|记录里|图里|白板上)了?|"
                              r"(?:手上|手里|只有|目前有|已经有).{0,22}(?:记录|录音|图片|录屏|视频|截图|表格|文档)|"
                              r"(?:存个档|存档备查|归档|留底|做个备份))$", part)):
            continue
        if re.match(r"^(?:举例来说|仅举例|示例(?:请求|输入|指令)?|举个例子|仅供举例|假设用户说)\s*[:,]", part):
            continue
        if re.search(r"^(?:(?:上次|刚才|之前|当时|上回|以前)(?:是)?谁|谁(?:之前|刚才|上次)?)(?:在.{0,10})?(?:提过|说过|问过|说的|问的)[^,]*$", part):
            continue
        # 提取既有记录不推算工期。另有预测或新要求时保留它自己的上下文。
        if (not re.search(r",|[$/][a-z]|现在|本次|这次|这回|下一|下次|预计|估算|帮我|再做|如果|还要|还需", part)
                and re.search(r"^(?:上次|上一次|上回|之前|昨天|上周|当时).{0,66}(?:花了|用了|耗了|做了)(?:几|多少)(?:天|周|小时|个工作日|人日)$", part)):
            continue
        if (re.search(r"^(?:(?:这次|这个|这件事|这个需求|这个问题|这条)?(?:跟游戏无关|与游戏无关|不涉及游戏|不是游戏(?:项目|开发|需求)?)(?:,|$)|"
                      r"(?:我家|家用|自用|自己买的|个人用的)(?:这台|的|里|那台)?(?:电脑|手机|平板|笔记本))", part)
                and not re.search(r"unity|nova|项目里|游戏里|游戏中|开发机|测试机", part)):
            continue
        if (re.search(r"(?:亲子活动|班级活动|团建活动|趣味运动会|联欢会|破冰活动|线下聚会)", part)
                and not re.search(r"玩家|手游|电子游戏|关卡|小程序|联机|unity|nova", part)):
            continue
        # 日常日程与游戏排期用词相近。明确在设计游戏里的日程或系统时仍交给制作候选。
        if (re.search(r"行程(?!序|度)|出差|旅游|旅行计划|招聘|面试安排|安排.{0,6}面试|秋招|春招|"
                      r"办公室|聚餐|餐费|生活费|房租|交通费|伙食费|水电费|体检|签收单|请假条|通讯录|"
                      r"欢迎会|欢送会|会议室|月票|通勤|骑车回家|车费|票价|每月房贷|租金|元每|元一|露营|食材|外卖|"
                      r"我家的|家用电器|家里的|物业费|小区物业|家电维修", part)
                and not re.search(r"游戏|玩法|关卡|剧情|模拟经营|虚拟角色|玩家|道具|金币|写程序|写代码|npc|unity|nova|"
                                  r"试玩|玩了?[一二两三四五六七八九十\d]+[局把关]", part)):
            continue
        # “不要改代码，帮我规划试玩”和“只给方案，不要执行”只排除被否定的子句。
        pieces = [piece for c in part.split(",") if (piece := _studio_positive(c))]
        # “复制原验收表，另外设计一组用例”只排除复制。词表仅参与制作建议，不影响工程操作。
        if operations and (len(pieces) == 1 or _studio_score(part, operations["documentOnly"])):
            # 粘贴一长列数据时，同一段只判断一次。缓存不跨本轮，不存请求原文。
            skipped = {p for p in set(pieces) if _studio_score(p, operations["documentOnly"])
                       and not _studio_produces(p, operations)}
            if skipped:
                # 只取值/固定编辑后的限制语不应单独唤起菜单。保留限制前的新目标和追问。
                pieces = [p for p in pieces if p not in skipped and not re.fullmatch(
                    r"(?:保留|保持)(?:原有|原来|原始|现有|游戏)?(?:原声|声音|音轨|字幕|插图|章节号|编号|格式|顺序)"
                    r"(?:[和与、及](?:插图|字幕|音轨|格式|顺序|编号))*|"
                    r"(?:文件名|标题|日期|编号|格式|顺序)(?:[和与、及](?:标题|日期|编号|格式|顺序))*"
                    r"(?:都|保持)?(?:不变|照旧)|编号(?:采用|用)[一二两三四五六七八九十\d]+位数字|"
                    r"[^,。]{0,15}(?:表里|配置表|表格里)(?:这|那)(?:行|格|列)|"
                    r"(?:请|帮我)?把\s*(?:改成|改为|替换成|换成)[^,。]{0,12}\d+(?:秒|米|点|次|枚|个|%)?|"
                    r"(?:只要|只回|只返回|只输出)(?:那个|这个|对应的)?(?:数|数字|值|数值|编号)(?:就行|即可)?|"
                    r"(?:其余|剩下的|其它|其他|[\w、 ]{0,12}(?:编号|名称|字号|文案|颜色|大小|数量|位置|顺序|样式|格式|音量|条件|逻辑))"
                    r"(?:都|先|就)?(?:别动|不动|不改|别碰|不要动|不用动|(?:保持)?不变)(?:就好|就行|即可)?", p)]
        # 拒绝范围先于文件名遮蔽，避免“不要对某文件做…”被误解成只剩后面的动作。
        if "." in part:
            pieces = [clean for c in pieces if (clean := STUDIO_FILE.sub(_studio_material, c).strip())]
        # 已完成的内容单独作为上下文，既不盖过新目标，又能为“规则写完了，帮我找漏洞”提供对象。
        if len(pieces) > 1:
            background = pieces[0]
            pieces = [c for c in pieces if not _studio_finished(c) or STUDIO_REQUEST.match(c)
                      or _studio_produces(c, operations)]
            if (background not in pieces and pieces and not STUDIO_LITERAL.search(background)
                    and not STUDIO_SINGLE.search(background)):
                yield background
        clause = ",".join(pieces).strip(" 。.，,")
        if not clause or STUDIO_LITERAL.search(clause):
            continue
        # 交付形式不能盖过起草或审计目标，如检查缺失引用并定位到文件。
        action = STUDIO_DOCUMENT_ACTION.search(clause)
        if action and not (action.lastgroup in {"image", "format", "media", "location"}
                           and _studio_produces(clause, operations)):
            continue
        # 转交已有资料不启动制作。起草或复核本身仍是交付目标。
        if (re.search(r"转发|发送给|贴到|发到群|贴进|发给同事|抄送给|帮我发给", clause)
                and not re.search(r"怎么写|拟一|写一|起草|重写|归纳|整理|复核|总结|设计|拆分|制定|分析|评审", clause)
                and not _studio_produces(clause, operations)):
            continue
        # 具体的工程操作可以只是估算或验证对象。“把接口和配置分开算”不能覆盖工期问题。
        if (STUDIO_SINGLE.search(clause)
                and not _studio_produces(clause, operations)
                and not STUDIO_DURATION.search(clause)
                and not re.search(
                r"多少人[天日月]|几个?人[天日月]|估工|估时|估算工期|工作量|时间预算|要做多久|预计多久|要排几天|"
                r"(?:模型|贴图|纹理|音频|资源).{0,20}超(?:出|过|线|标|预算).{0,16}(?:面数|体积|尺寸|占用|大小)|"
                r"(?:怎么|如何|制定|安排|规划).{0,8}(?:补偿|补发)|补偿安排|补发方案|分批放量|运营方案|职责怎么分|如何解耦|模块怎么分|"
                r"评审|验证|风险|规划|分工|分析|复测|测试计划|玩家反馈|设计一套|(?:设计|制定|出个|出一份|给个|给一份|列出).{0,8}方案|试玩提纲|怎么测|影响|牵连|波及|旧标准|跟着|同步改|对齐查|可制作|回归集|回归测试|回归用例|活动奖励|盘点|齐了|缺哪些|缺的", clause)):
            continue
        yield re.sub(r"\s+", " ", clause)


def _studio_term(text, term):
    """中文按连续短语匹配，拉丁标识符要求边界，避免将 pr、ui 等当作英文词片段。"""
    if term not in text:
        return False
    if term == "个人":
        return re.search(r"(?<![0-9一二两三四五六七八九十几多])个人", text) is not None
    if term == "工时":
        return re.search(r"(?<![收开完竣施])工时", text) is not None
    if term == "接下来":
        # “接下来两周”给的是时间范围。“项目接下来做什么”才是在问下一步。
        return re.search(r"接下来(?!的?\s*[0-9一二两三四五六七八九十几多]+个?(?:工作日|小时|天|周|月))", text) is not None
    if term == "试玩":
        # 要做一个可试玩的样品不等于要组织真人试玩，句中另有试玩动作仍能命中。
        return re.search(r"试玩(?!小样|样机|原型|包|版)", text) is not None
    if term == "体验":
        return re.search(r"体验(?!包|版|服)", text) is not None
    if not term.isascii():
        return True
    return re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", text) is not None


def _studio_score(text, alternatives):
    """同一组的概念都要出现。多条规则命中同一组词时只计一次，避免同义改写数量决定排序。"""
    scores = {}
    for groups in alternatives:
        if not isinstance(groups, list) or not 1 <= len(groups) <= 3:
            continue
        hits = []
        evidence = set()
        for group in groups:
            if not isinstance(group, str):
                break
            terms = [term for term in group.split("|") if term and _studio_term(text, term)]
            best = max(terms, key=len, default="")
            if not best or best in hits:
                break
            hits.append(best)
            evidence.update(terms)
        if len(hits) == len(groups):
            # 三个独立概念同时出现，通常比含义宽泛的单个对象名更能确定交付目标。
            score = {1: 12, 2: 8, 3: 10}[len(groups)] + sum(min(9, len(t)) for t in hits)
            # 录屏既可用来复现问题，也可用来分析体验。同句还明确要求复现条件和步骤时，优先前者。
            score += min(2, sum(not any(t in used for used in hits) for t in evidence))
            key = frozenset(hits)
            scores[key] = max(scores.get(key, 0), score)
    if not scores:
        return 0
    strongest = max(scores, key=scores.get)
    extra = {term for hits in scores for term in hits if not any(term in used for used in strongest)}
    return scores[strongest] + min(5, 2 * len(extra))


def _studio_context_rank(clauses, entries, results, secondary, order):
    """只为已经命中的近分方法消歧。不用零散词单独触发，不改变明确点名或强匹配。"""
    if len(order) < 2 or len(clauses) > 3:
        return
    text = " ".join(clauses)
    if not 12 <= len(text) <= 260:
        return
    lead = order[0]
    scores = {name: max(results.get(name, 0), secondary.get(name, 0)) for name in order[:3]}
    if scores[lead] >= 19 or lead in ("skill-test", "skill-improve"):
        return
    close = [name for name in scores if scores[name] >= scores[lead] - 4]
    if len(close) < 2:
        return

    # 同一词在多个方法中出现时降低权重。“玩家”“测试”这样的共有词不应压过本项的专用线索。
    counts, evidence = {}, {}
    for name, (_, cues) in entries.items():
        terms = set()
        for row in cues:
            if isinstance(row, list) and 1 <= len(row) <= 3:
                for group in row:
                    if isinstance(group, str):
                        terms.update(t for t in group.split("|") if len(t) >= 2 and _studio_term(text, t))
        for term in terms:
            counts[term] = counts.get(term, 0) + 1
        if name in close:
            evidence[name] = terms

    # 同一短语只用最长的表达。单一补充词不能改变首选，长段描述也不无限增加权重。
    for name, terms in evidence.items():
        evidence[name] = {t for t in terms if not any(t != u and t in u for u in terms)}

    def support(name):
        if name != lead and len(evidence[name] - evidence[lead]) < 2:
            return 0
        weight = sum(min(len(t), 6) / counts[t]**0.5 for t in sorted(evidence[name]))
        return scores[name] + min(weight, 12)

    best = max(close, key=support)
    if best != lead and support(best) >= support(lead) + 1.5:
        order.remove(best)
        order.insert(0, best)


def _studio_outcome(clauses, entries, operations, *, preferred=(), minimum=0, decision=False):
    """在短请求里核对对象和交付条件。多种结果同时成立时保留原排序。"""
    if not 1 <= len(clauses) <= (8 if decision else 4):
        return None
    text = " ".join(clauses)
    if (not 8 <= len(text) <= (420 if decision else 280) or STUDIO_USAGE_QUESTION.search(text)
            or not decision and _studio_finished(clauses[-1]) and not STUDIO_REQUEST.match(clauses[-1])):
        return None
    # 专项判断的最后一组必须出现在实际请求中。屏蔽背景时保留位置，防止
    # 把同一处文字既当作判断依据，又当作要求。其余条件允许来自前后材料。
    request = text
    if decision:
        questions = set(_studio_questions(clauses))
        if not questions:
            return None
        request = " ".join(",".join(p if p.strip() in questions else " " * len(p)
                                    for p in c.split(",")) for c in clauses)
        # “排一下这几天的活”给的是已知范围。不能把“这几天”当成“需要几天”。
        request = re.sub(r"(?<=[这那近前后])几[天周月年]", "  ", request)
    scores = {}
    for name, *groups in operations.get("decisions" if decision else "outcomes", []):
        if name not in entries or not entries[name][1] or name in STUDIO_MANUAL:
            continue
        # 每项条件都要有独立的证据。不能把同一处“能不能开工”再当成“能不能”。
        spans = []
        for i, group in enumerate(reversed(groups) if decision else groups):
            source = request if i == 0 else text
            best = ""
            for term in group.split("|"):
                if len(term) <= len(best) or not _studio_term(source, term):
                    continue
                pos = source.index(term)
                if not any(pos < end and start < pos + len(term) for start, end in spans):
                    best = term
            if not best:
                break
            start = source.index(best)
            spans.append((start, start + len(best)))
        if len(spans) == len(groups):
            # 单项最多 4 分。新方法需要 9 分时，单个长词或只有两项的条件均不够。
            scores[name] = max(scores.get(name, 0), sum(min(4, end - start) for start, end in spans))
    # 既要求设计交互，又要求从稿件做到游戏里走通时，交互设计是整页交付的一步。
    # 只有明确要求实现并给出可操作的完成条件时才合并，其他冲突继续交给会话判断。
    if (decision and scores.keys() == {"ux-design", "team-ui"}
            and re.search(r"做出来|做进|实装|落地|搭出来|接进|接通|做好|做到", request)
            and re.search(r"点进去|能打开|能用|能点|走通|可操作|能操作|点得动|跑起来|进游戏", text)):
        del scores["ux-design"]
    if len(scores) != 1:
        return None
    hit, confidence = next(iter(scores.items()))
    return hit if hit in preferred or confidence >= minimum else None


def _studio_questions(clauses):
    """用户可以先问再贴材料。只取仍有效的请求，不让转述、填过的答案或计数充当新的提问。"""
    for clause in clauses:
        for part in map(str.strip, clause.split(",")):
            if not part or (_studio_finished(part) and not STUDIO_REQUEST.match(part)):
                continue
            if STUDIO_REPORTED.search(part) or re.search(
                    r"(?:都|已|已经|全|分别)(?:填|写|标|列|算|估|排|定)(?:好|完|清楚|出来)?了?$|"
                    r"^(?:同事|群里|老板|策划|测试|制作人)(?:说|觉得|认为)", part):
                continue
            if (STUDIO_REQUEST.match(part) or STUDIO_DURATION.search(part) or re.search(
                    r"看一?下|帮忙|归拢|盘一?下|汇总|理顺|过一遍|赶不上|定这轮|达标没|过没过|"
                    r"你觉得|想一套|请把|试一遍|各走一|给个分|串起来|协调一下|做到|走通|接进游戏|做进游戏|"
                    r"请你|帮我|麻烦|替我|写清|列明|做成|搭好|接到|接上|实现|谁|哪|几(?!乎)|多少|多久|怎|如何|为什么|会不会|能不能|有没有|是否|能否|"
                    r"查|找|算不算|够不够|来得及|赶得上|给个|排一|凭|依据|还缺|什么|能证明|"
                    r"按人|按天|先后|顺序|有多|清理|交得|敢不敢|对照|区分|写成|靠不靠谱|够说明|是不是|"
                    r"咋|啥|多长|多大|悬不悬|定下来|列给|列下|给我|挑出来|挨个|能按|该看|"
                    r"该不该|站不站得住|能删|能清|[了行成对]没$|[吗呢]$", part)):
                yield part


def _studio_sample_result(clauses):
    """同样问后续工期，先要求做成品并测投入，和用现成样板报价，交付范围不同。"""
    text = " ".join(clauses)
    if (not 12 <= len(text) <= 420
            or STUDIO_USAGE_QUESTION.search(re.sub(r"统计(?=(?:实际|各组|各岗位)?(?:投入|工时|人天|用时|成本))", "", text))
            or not re.search(r"成品|最终(?:效果|质量|品质|规格|的样子)|正式(?:版|上线|发售|发布|质量|水准|品质|标准)|"
                             r"(?:上线|发售|上架|量产|发布)的?(?:质量|品质|标准|水平|水准)|能直接(?:卖|发售|上线|上架)|样板", text)
            or not re.search(r"成本|投入|用时|耗时|工时|人天|人日|人力|工期|产能|工作量|多久|几天|能[做出铺交]几", text)
            or not re.search(r"量产|批量|铺开|同规格|同样的|照这个|后续|后面|剩下|余下|其余|再做|再出|"
                             r"(?:每|一)(?:天|周|月)(?:能|可以|大概|做|出)|值不值得|做下去", text)):
        return None
    # 只在提出制作要求的分句取证。“先估做完需要多少天”里的“做完”是估算对象。
    for piece in re.split(r"[, ]", text):
        if (_studio_finished(piece) and not STUDIO_REQUEST.match(piece)
                or re.search(r"上次|当时|原先|已经|之前|做好的|做出来的|做过|现成|现有|"
                             r"几天|多少人|多久|估算|估下|算一下|来得及|够不够", piece)):
            continue
        if re.search(r"(?:先|只|试|帮我|给我|打算|挑|选|请|把|将)[^, ]{0,28}(?:做|打磨|搭|实现|完成)|"
                     r"(?:做到|打磨到|做成|做出).{0,18}(?:正式|最终|成品|样板|上线|上架|发售|量产)", piece):
            return "vertical-slice"
    if re.search(r"估一下|估下|估算|帮我.{0,12}估|多久|要几天|多少人天|多少工时|来得及|够不够", text):
        return "estimate"
    return None


def _studio_duration_result(clauses):
    """只在能区分所问时长的主体时给出判断。玩家体验的时长和把同一功能做出来的工时分开处理。"""
    # 只组合相邻的条件和提问。做样板并顺便估时等并列目标仍由各自的候选排序。
    if not 1 <= len(clauses) <= 2:
        return None
    text = " ".join(clauses)
    if len(text) > 100 or re.search(r"上次|上回|当时|刚才|之前|原值|用时记录|实际花了|花了几|顺便|另外|还要做|同时|也算", text):
        return None
    questions = [p for p in _studio_questions(clauses) if STUDIO_DURATION.search(p)]
    if len(questions) != 1 or re.search(r"按.{0,10}(?:抄|填|读|念)|谁说|谁问|原话|工单|填了|写了|定的|记录里", questions[0]):
        return None
    playing = re.search(r"玩家|不氪|零氪|平民|白嫖|免费用户|新号|每天(?:领|拿|打|刷|做)|每局|每关|日常|周常|每日|每周重置", text)
    economy = re.search(r"攒|凑|集齐|刷满|升到|升满|解锁|换到|兑换|掉落|产出|体力|金币|碎片|经验|日常|周常|通关|满级|拿到|抽到|保底", text)
    staff = re.search(r"程序|原画|美术|客户端|后端|前端|策划|开发|外包|联调|工期|人日|人天|工作日|验包|回归|自测|交测试", text)
    building = re.search(r"开发|制作|实现|接入|联调|重做|返工|改版|重构|补个|增加|新增|加个|做个|做一[套个]|"
                         r"做完|搞定|画完|交付|上线|修完|修好|写完|收尾|完成|改成|从零|出包|交测试", text)
    if playing and economy and not staff:
        return "balance-check"
    if not building:
        return None
    feature = re.search(r"关卡|页面|界面|弹窗|面板|大厅|功能|模块|系统|联机|玩法|存档|副本|角色|动画|立绘|特效|场景|模型|引导|背包|榜单|周榜|排行榜", text)
    if (staff and not (playing and economy)) or (feature and not playing and not economy):
        return "estimate"
    return None


def _studio_game_limit(text, question):
    """目标和约束可以分句。反推可行范围、比较收益或难度要有游戏规则依据。"""
    if re.search(r"工时|排期|人天|交期|工作日|程序员|外包|开发|真机|内存|预算|带宽|帧率|像素|现实|线下|通勤|采购|团建|出行", text):
        return False
    game = re.search(r"玩家|新号|新手|开局|解锁|公会|首领|关卡|每关|每局|一波|赛季|周赛|体力|背包|副本|跑商|"
                     r"锻造|道具|开服|掉落|宝箱|抽卡|升[级阶]|级升|战斗|血量|伤害|护甲|技能|金币|十连|装备", text)
    # 在相同时长下比较产出，或用关卡参数定位容错突变。只整理玩家原话仍走试玩入口。
    if game and not re.search(r"试玩者|试玩记录|访谈|原话|复述|开放题|问卷|怎么问|怎样问", question):
        if (re.search(r"收益|赚|收入|产出|利润|回报", text)
                and re.search(r"单位时间|同样时间|分钟|小时|耗时|用时", text)
                and re.search(r"哪[种条个套].{0,15}(?:最多|更高|甩开|领先|高出|划算|收益)|差距|差多少|相差多少", question)):
            return True
        if (re.search(r"间距|攻速|速度|移速|扣时|限时|血量|伤害|出怪量|波次|时限|反应时间", text)
                and re.search(r"哪[关段条个层波一]|从哪|什么时候", question)
                and re.search(r"(?:难度|容错|强度|压力).{0,10}(?:跳|陡|猛|掉|骤|突然|变|拐点|突[增降])", question)):
            return True
    # 买入、合成和拆解可能组成获利循环。先确认是游戏内转换，再看问题是否要求核算循环收益。
    if (re.search(r"分解|拆解|拆出|拆回|回收", text) and re.search(r"合成|兑换|升级|强化|锻造", text)
            and re.search(r"商店|货币|道具|材料|金币|银币|枚币|返还", text)
            and re.search(r"套利|白赚|越.{1,4}越[多赚]|无限.{0,6}[刷赚]|倒赚|赚差价", question)):
        return True
    rate = re.search(r"每(?:个|次|一|局|关|波|晚|天|秒|分钟|轮|趟|间|层|把|块|\s*\d+)|日常|一[轮茬次趟晚]|"
                     r"(?:下|进)一[层次关].{0,6}(?:烧|扣|消耗|用掉)", text)
    # 已知周期和产出，求达标时刻。经营和种植玩法未必出现“玩家”二字。
    time_goal = re.search(r"什么时候|多久|最[早晚快]|第几|周几|赶在|等到|来得及|还要几", question)
    goal = re.search(r"凑够|攒[到够齐]|[拼集拿凑收]齐|升[上到满]|解锁|兑换|够换|领完|建成|达标|达到|才够|"
                     r"(?:需?要|还缺)(?:的)?\s*\d", text)
    if not game and not (rate and time_goal and goal and re.search(r"一茬|一轮|收成|成熟|产量|产出", text)):
        return False
    if game and re.search(r"血量|护甲|伤害|攻击|防御|生命值", text) and re.search(
            r"控制在|希望|应该|目标|公式|设计上", text) and re.search(r"合适吗|合理吗|达标|够不够|符合", question):
        return True
    has_amounts = len(re.findall(r"\d+(?:\.\d+)?|[一二两三四五六七八九十百]+(?=点|张|块|层|次|个|秒|天|枚|轮|关|级)", text)) >= 2
    if game and has_amounts and re.search(r"送|赚|奖励|返还|消耗|花费|扣|收入|余额|初始|成本|攒", text) and re.search(
            r"买得起|付得起|换得起|够不够买|够不够换|能买到|能凑够|够买[吗么]|够换[吗么]", question):
        return True
    if not rate:
        return False
    if goal and (time_goal or re.search(r"能.{0,8}(?:集齐|拿齐|攒够|换到|升到|凑齐|解锁)", question)):
        return True
    if not has_amounts:
        return False
    # 求能完成的整次操作，或为满足目标反推单次投入。排除“连续打了几次”等历史记录。
    return bool(re.search(r"(?:最多|至少|至多|最少|最低|最高|还得多|还差)[^,\n]{0,9}(?:多少|几)|"
                          r"(?:能|够|可以)(?:再|连|连续|多|一共)?(?:下|打|造|做|跑|进|开|合成|锻造|买|换|刷|抽|走|玩|收|出海|出发|挑战|出战|重试)"
                          r"(?:多少|几)(?:次|把|层|关|局|场|个|张|件|轮|步|格|间|趟)", question))


def _studio_requested_result(clauses):
    """材料在前或在后都可作为依据。判断交付目标时保留分句边界，不把分散的字拼成请求。"""
    if not 1 <= len(clauses) <= 8:
        return None
    text = " ".join(clauses)
    if not 8 <= len(text) <= 420:
        return None
    question = "\n".join(_studio_questions(clauses))
    if not question or STUDIO_USAGE_QUESTION.search(question):
        return None
    duration = _studio_duration_result(clauses) if STUDIO_DURATION.search(question) else None
    if len(text) < 12:
        return duration
    hits = {duration} if duration else set()
    if _studio_game_limit(text, question):
        hits.add("balance-check")
    # 直接要求给出工期区间时，可能连一个日期也没有。报价单上的既有数字仍走取值逻辑。
    if (re.search(r"(?:工期|工时|人天|人日).{0,5}(?:范围|上下限|区间|怎么报)|"
                  r"(?:报|估|给)(?:算|出|个|一|下|大概|靠谱|的|保守|合理|开发){1,5}工期", question)
            and not re.search(r"已经|原值|上次报|填的|照抄|记录里|抄给", question)):
        hits.add("estimate")
    # 人力或已有工时加上时间范围。要分配任务，还是判断能否如期交付？
    periods = re.findall(r"[一二两三四五六七八九十半几\d]+个?\s*(?:人天|工作日|小时|天|周|上午|下午|晚上)"
                         r"|[上下本这][周轮]|周[一二三四五六日末]|明天|月底|开工|交期|排期|迭代", text)
    work = re.search(r"程序|美术|策划|人手|开发|迭代|看板|排期|制作人|联调|交期|交付|人天|写代码|客户端|外包|"
                     r"工期|工作量|独立做|画师|下班后|加班|值班|(?:老板|组里).{0,18}(?:报|答应|交|估)", text)
    staff = re.search(r"[一二两三四五六\d俩]个?人|每人|独立做|负责|同事|就我|自己做", text)
    project = re.search(r"试玩|小游戏|制作|演示|需求|工作|调试|上机|录制|配音", text)
    # 分工可以没有指定日期，已有人员和任务依赖就可以排交接顺序。
    if ((work or re.search(r"团队|小组|录音师|负责|同事|测试人员|新人|谁接谁", text)) and
            re.search(r"分工|分(?:一?分|一下|配|好)(?:活|任务|工作)|排下各自|各自.{0,8}(?:活|任务)|谁.{0,8}接谁|谁几[点时]|"
                      r"先后.{0,6}(?:待办|任务|各干|各做)|(?:待办|任务|交接|碰头).{0,6}(?:先后|顺序)", question)):
        hits.add("sprint-plan")
    if periods and (work or _studio_term(text, "工时") or "工作日" in text or project and (staff or len(periods) >= 3)):
        if re.search(r"(?:怎么|如何)(?:安排|排|分工|分给)|谁(?:先|做|来|负责|接|干|哪天|交)|"
                     r"(?:排(?!查|队|列|名|除|行|版)|分配|分派).{0,12}(?:活(?!动|跃|着)|工作|日程|任务|人手|人力|各自|每天)|"
                     r"排(?:一?[排下]|一[版周遍])|先[做干动]哪|分给谁|排到每天|(?:开工|开发|工作)顺序|"
                     r"(?:给|让).{0,8}(?:人|组|同事).{0,6}分一分|分一下.{0,10}(?:任务|活|工作)|按(?:啥|什么)顺序|"
                     r"(?:按人|按天|每天|各自|哪天).{0,12}(?:干|做|接|安排|分)|"
                     r"(?:人|程序|同事|团队|组).{0,6}(?:的活|的任务).{0,6}(?:串|排|分)|"
                     r"(?:空档|空当|时间段).{0,8}(?:利用|分配|排)|分工|先后顺序|"
                     r"(?:定|挑|选).{0,6}这轮做哪几|先让.{0,6}处理哪个|排不下的", question):
            hits.add("sprint-plan")
        if re.search(r"来得及|赶得上|能赶上|敢(?:不敢)?(?:答应|承诺)|[要留得做]多久|多少(?:人天|时间|工时)|"
                     r"(?:交|完成|演示|做完|周[一二三四五六日]).{0,15}靠不靠谱|"
                     r"(?:能不能|能否)(?:按时|做完|交|答应)|[做交赶]得(?:了|完)|"
                     r"(?:会不会|是不是|是否)(?:有点|太|过于)?(?:紧|赶|乐观|冒险)|"
                     r"(?:能不能|能否|敢不敢).{0,10}(?:保证|承诺|说一定|打包票)|"
                     r"(?:报|估|要|得|排|留|需要|大概|约).{0,10}几(?:个)?(?:天|周|工作日|小时|晚上|下午)|"
                     r"(?:最快|最早|最晚|大概).{0,6}哪天|用时范围|工期区间|(?:算|估).{0,6}工期|"
                     r"(?:得|要|需要|至少).{0,5}几个人.{0,12}(?:才能|按时|交付)|"
                     r"(?:时间|天数|工时|人天|工期|工作日|小时).{0,12}够不够|够不够(?:用|做|交|赶)", question):
            hits.add("estimate")
    # 已有迭代的进展需要按完成情况和阻塞核对。时间分配、查一个字段仍用原入口。
    if (re.search(r"迭代|这轮|本轮|这一轮|这周|本周|这期|本期|冲刺|看板|任务板|任务单|站会", text)
            and re.search(r"任务|看板|迭代|进展|进度|工作量|交付|进度表|排期表|各组|站会|谁.{0,6}等|客户端|程序|美术|策划|几张卡", text)
            and re.search(r"进度|进展|[做干走]到了?哪|到哪(?:一步|儿了)|卡[在哪住着谁]|被谁挡|有阻塞|没[有做]*完|已[经做]*完|"
                          r"还差什么|受阻|没收尾|收掉的|拖住|赶不上|往前走|没动|做得怎么样|谁.{0,6}等|还在等|没挪|该催", question)
            and re.search(r"哪些|哪几|多少|汇总|梳理|归拢|报一下|告诉我|帮我|卡哪|还差|怎么[样了]|到了?哪", question)
            and not re.search(r"原值|表头|直接报|抄|照着|填了|写了|列名|那一列|按原|哪个字段", text)):
        hits.add("sprint-status")
    # 同一条件下的重复运行和结果差异。查诱因与签收证据不能互相替代。
    if re.search(r"测试|用例|断言|自动化|回归|流水线|\bci\b|脚本|重跑|录屏|实测|回放|手机测|测了|自动检查|自动跑|单跑", text):
        repeated = re.search(r"单(?:独)?跑|重跑|再跑|同一|同样|一套步骤|顺序|偶[尔发]|一会|时而|有时|"
                             r"[一二两三四五六七八九十几\d]+\s*[次遍轮回]", text)
        varies = (re.search(r"偶[尔发]|有时|一会|时而|又过了|两种结果|忽.{1,3}忽|时好时坏|(?:再|重)跑又(?:能|好|对|过)", text)
                  or re.search(r"[次轮遍回][^,]{0,12},(?:其中|里面)?有[一二两三四五六七八九十几\d]+[次轮遍回](?!都|全部)", text)
                  or re.search(r"都过|全过|通过了|能过|有过的|绿|[次轮遍]\s*通过", text)
                  and re.search(r"失败|没过|不通过|挂了|报错|超时|红", text))
        if repeated and varies and not duration and re.search(
                r"排查|原因|为什么|定位|复现|怎么(?:试|查|会|验证|重跑|对照|证实)|关系|有关|导致|影响|规律|诱因|条件|共同点|差别|差异|"
                r"(?:哪些|什么).{0,8}容易(?:错|报错|失败|挂)|失败.{0,10}(?:一起跑|顺序|前后)|"
                r"(?:调换|交换|打乱|换个).{0,10}顺序|怎么(?:比|测|跑|排除|确认)|"
                r"(?:为啥|咋回事|怎么回事|怎么一回事)|是不是.{0,15}(?:引起|造成|有关|影响|惹的)", question):
            hits.add("test-flakiness")
    # “凭这段录像能否确认通过”可以没有测试字样。要求设计验法本身不构成复核。
    if (re.search(r"测试|用例|脚本|验收|已验|回归|实测|测了|手机测|要验|改完后|改了|跑了|打了?勾|标绿|试玩|"
                  r"判定|通过|签收|签字|过没过|勾掉|够看出|对一下|核一下", text)
            and re.search(r"录屏|报告|日志|附件|录像|截图|视频|证据|实测|测试记录|结果|原图|设备记录|回放|测试单|这批图|口径定的", text)
            and re.search(r"证明|算不算过|算通过|能否通过|达标|(?:能否|能不能|够不够)验收|放行|签字|漏验|证据够|"
                          r"凭.{0,18}(?:签|勾|认|判)|签.{0,8}依据|作数|足以|(?:能不能|能否|够不够|够)说明|"
                          r"过没过|(?:算|认定|判|当|算不算|够不够|能不能|能否|可以).{0,8}(?:通过|过关|合格|签收)|"
                          r"站不站得住|[能够]看出|能勾掉|能不能算|哪些.{0,10}没拍到|(?:哪些|哪条|哪项|是否).{0,8}成立|还缺.{0,10}(?:画面|记录|材料|证据)|"
                          r"(?:勾|结论|通过).{0,8}(?:该不该|能不能|能否)(?:留|保留|认|算)", question)):
        hits.add("test-evidence-review")
    # 有约定清单，又有游戏内入口，要回答覆盖、缺口或完成阶段。仅查文件占用则看资源引用。
    if (re.search(r"承诺|原定|说好|约好|答应|约定|计划|清单|交了|交付|写完|做完|接入|实装|导出|定稿|单子|预告|发布会|号称|"
                  r"(?:签过字|确认|约好|原来|最初|定好).{0,8}(?:目录|列表|表格|名单)|"
                  r"[一二两三四五六七八九十\d]+\s*(?:款|条|段|项|关|张|首|种|套|个(?:关卡|地图|角色|玩法|副本))|接了几个|只有.{0,4}入口", text)
            and re.search(r"玩家|游戏里|游戏内|包里|实机|关卡|支线|剧情|任务线|章节|过场|试玩[包版]|主线|菜单|实测|选关|这版|关内|可玩|地图|大厅|玩法|图鉴|副本|坐骑|结局|武器|竞技场|台词", text)
            and re.search(r"(?:玩|看|听|碰|遇|进|拿|用|读|接)(?:得)?到|能玩|能进|可达|可玩|打通|通关|"
                          r"玩家.{0,10}(?:解锁|进入|触发|体验|遇见|选择|选出|用上|能做出|能选)|实际能|(?:能|可以).{0,9}(?:到几|进几|哪几|哪一|解锁|进场|接到|触发|走通|打完|听见)|"
                          r"(?:到底|实际|算是|真[能正]?).{0,4}交付?了?几|"
                          r"只(?:有|剩).{0,8}(?:图标|入口|文案|占位)|进得去|打得开|进得了|走得通|玩得了|见得到|能用上|"
                          r"做到哪|兑现|交付到|玩过|实际触发|能打|能走到|进了几|还[欠差]哪|还没.{0,8}可参加|"
                          r"(?:还|实际).{0,8}(?:骑|进|玩|拿|用|打|选|解锁)不了|[抓钓换拿]得[上到]|还差几把|凑齐.{0,6}了吗", question)
            and re.search(r"哪[些几一条张个批套关种段章节项]|(?<![这那前后好])(?:几|多少)(?!个?(?:小时|星期|工作日|天|周|月|年|分钟|秒|时间))|"
                          r"还差|还缺|缺口|什么程度|逐个|逐项|做齐|挑出来|凑齐.{0,6}了吗", question)):
        hits.add("content-audit")
    if (re.search(r"贴图|图集|资源|模型|音效|素材|音频|材质|预制体|纹理|图片|动画|头像|高精图|地形|音乐", text)
            and re.search(r"引用|加载|打包|包里|清单|占用|预算|内存|体积|包体|空间|\d\s*[kmg]i?b|导入|导进|包大|上限|面数|三角面", text)
            and re.search(r"清理|清掉|(?:能|可以|该|可)(?:直接|安全|放心|先)?(?:删|清掉)|还在用|闲置|闲着|没用到|"
                          r"超(?:标|预算|了|线|限)|占空间|占地方|重复占|瘦身|占得|没人用|"
                          r"(?:丢|掉|断|缺|找不到).{0,5}引用|引用.{0,5}(?:丢|断|缺|失效)", question)):
        hits.add("asset-audit")
    return next(iter(hits)) if len(hits) == 1 else None


def _studio_purpose_key(text):
    """仅对照完整用途。省略请求前缀和标点，不让短语、用途里举的例子或旁白单独决定方法。"""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r'“[^”\n]*”|「[^」\n]*」|《[^》\n]*》|"[^"\n]*"', " ", text)
    text = re.sub(r"^(?:另外|同时|然后|还有|请|帮我|麻烦|再)[, ]*", "", text)
    return re.sub(r"[\s,、。!?]+", "", text)


def _studio_parallel_goals(prompt):
    """分句前查并列请求，避免把“两人同时按下”这样的玩法条件当成另一项任务。"""
    return bool(re.search(r"[。；，,;!?！？\n]\s*(?:另外(?![一二两三四五六七八九十几\d]+(?:个|名|位|人|天|周|小时))|另[给做请]|"
                          r"顺便|还要(?!能)|并且|同时|其次|第二[件项]|再帮)",
                          prompt[:16000]))


def studio_candidates(agents, prompt, *, lookup=False):
    """给提交提示和两种查询返回同源的只读候选，不推定采用或创建操作目标。"""
    if not agents or not prompt:
        return []
    # 仅完整命中明确的工程短句时收窄，混合请求仍逐句判断，不能吞掉另一个独立制作目标。
    guidance = guidance_entries(agents.parent)
    engineering = guidance_matches(guidance, prompt.strip().rstrip("。！？!?"))
    if any(skill in ("nova-project-preflight-build", "nova-project-data-driven-ui",
                     "nova-project-check-readiness") for skill in engineering):
        return []
    reference = agents / STUDIO_INTENTS
    if not reference.is_file() or reference.is_symlink() or not reference.resolve().is_relative_to(agents.resolve()):
        return []
    rules = read_json(reference, STUDIO_INTENT_BYTES)
    if not rules:
        return []
    # 仅在查询时按原名查说明。提交时含热更等含义的单词不能隐式选用限点名工作流。
    entries = {name: (GAME_PREFIX + group, cues) for group, rows in rules.items()
               if re.fullmatch("[a-z][a-z0-9-]{0,52}", group) and isinstance(rows, dict)
               for name, cues in rows.items() if re.fullmatch("[a-z][a-z0-9-]{0,60}", name)
               and isinstance(cues, list)}
    results = {}
    secondary = {}
    operations = studio_document_operations(agents)
    clauses = list(_studio_clauses(prompt, agents, operations=operations))
    # 旧项目也会查制作候选。移除已识别的诊断问题，避免“检查＋重点”又被解读为测试计划。
    # 只读限制不与相邻句拼成任务，后续真正追加的制作请求仍独立匹配。
    if clauses and guidance_matches(guidance, clauses[0], check_only=True):
        question = clauses.pop(0)
        if clauses and clauses[0].startswith("重点回答") and guidance_matches(
                guidance, question + "," + clauses[0], check_only=True):
            clauses.pop(0)
        limits = {c for c in clauses if re.fullmatch(
            r"(?:只|仅)做(?:一次)?只读(?:构建|打包|出包)前(?:置)?检查(?:[,、]不(?:修复|构建|打包|出包|切换?平台))*", c)}
        adjacent = [(a, b) for a, b in zip(clauses, clauses[1:]) if a not in limits and b not in limits
                    and not a.startswith(("只读", "仅限")) and not b.startswith(("只读", "仅限"))]
        clauses = [c for c in clauses if c not in limits]
    else:
        adjacent = zip(clauses, clauses[1:])
    # 跨句只组合相邻、未被排除的短句。限点名方法只认原句，不从前后文拼接命令。
    primary = {}
    standalone = {}
    purposes = None
    confirmed = {}
    combined = [(a, b) for a, b in adjacent if len(a) + len(b) <= 180 and not _studio_finished(b)]
    # 不用包名里的 framework 和相邻的证据要求拼出搭建工程或测试任务。
    readiness = "nova-project-check-readiness"
    if "只查包依赖" in guidance.get(readiness, {}).get("phrases", ()):
        package_context = {c for c in clauses if ("依赖" in c or "哪些包" in c)
                           and readiness in guidance_matches(guidance, c)}
        if package_context:
            package_context.update(c for c in clauses if package_evidence_clause(c))
            clauses = [c for c in clauses if c not in package_context]
            combined = [(a, b) for a, b in combined if a not in package_context and b not in package_context]
    for first, second in [(c, "") for c in clauses] + combined:
        cross = bool(second)
        # 两项完整用途已各自匹配，不再用它们拼出并不存在的第三个任务。
        if cross and first in confirmed and second in confirmed:
            continue
        # 两边各自明确请求不同交付时，不能再拼成第三个目标，如“设计技能”和“整理用例”。
        if cross and first in primary and second in primary and primary[first] != primary[second]:
            continue
        # 分别命中后，追加的比较或独立任务不再与上一句拼词，例如从“玩家”和“两种方案的利弊”虚构玩法设计。
        if (cross and first in standalone and second in standalone and standalone[first] != standalone[second]
                and (re.match(r"另[外给做请]|顺便|还要|并且|同时|其次|第二[件项]|再帮", second)
                     or {standalone[first], standalone[second]} == {"balance-check", "architecture-decision"})):
            continue
        clause = first + " " + second if cross else first
        if not cross and _studio_finished(clause) and not STUDIO_REQUEST.match(clause):
            continue
        explicit = re.findall(
            r"(?:^|请|选用|调用|使用|执行|启动|跑|用|走|\binvoke|\buse|\brun)\s*[$/]([a-z][a-z0-9-]*)(?![a-z0-9_./-])", clause)
        explicit.extend(re.findall(
            r"(?:选用|调用|使用|执行|启用|请用|走|use |invoke |run )\s*([a-z][a-z0-9-]*)(?![a-z0-9_./-])", clause))
        # “原名是什么”“解释 /hotfix”等仅用于查找，不构成明确要求启动。
        named = clause.strip().lstrip("$/")
        if named in entries and (lookup or named not in STUDIO_MANUAL):
            explicit.append(named)
        if cross or STUDIO_USAGE_QUESTION.search(clause):
            explicit = []
        # “使用 Nova”等普通宾语不能被当作已经点名了某个方法。
        explicit = entries.keys() & set(explicit)
        matches = {}
        for name, (skill, cues) in entries.items():
            if name in explicit:
                matches[name] = 100
            elif name not in STUDIO_MANUAL:
                # 跨句组合须由两侧各贡献新条件，避免仅凭已完成的背景命中整组。
                groups = [c for c in cues if isinstance(c, list) and len(c) > 1
                          and not _studio_score(first, [c]) and not _studio_score(second, [c])] if cross else cues
                score = _studio_score(clause, groups)
                if (name == "balance-check" and skill == GAME_PREFIX + "design-balance" and cues
                        and (not cross or re.fullmatch(
                            r"(?:(?:我(?:们)?(?:正在|在|想|要)?(?:做|开发|设计)|这是|这款|这个)"
                            r"[^,\d]{0,24})?(?:游戏|玩法|关卡)(?:里|中)?", first))
                        and _studio_parameter_choice(clause)):
                    # 同句中的“连击、技能”只是参数所属对象，不能压过明确要求的取值比较。
                    score = max(score, 20)
                if score:
                    matches[name] = score
        if not matches:
            continue
        # 复用当前包速查表的用途进行消歧。先过拒绝、引用和自然触发规则，只收窄已有候选。
        if not cross and not explicit and (len(matches) > 1 or combined) and len(clause) <= 100:
            if purposes is None:
                guide = studio_guide_rows(reference.with_name("studio-workflows.md"), entries)
                purposes = {}
                for name, (_, cells) in guide.items():
                    key = _studio_purpose_key(cells[1])
                    if len(key) >= 6:
                        purposes[key] = name if key not in purposes else None
            exact = purposes.get(_studio_purpose_key(clause))
            if exact in matches and exact not in STUDIO_MANUAL:
                matches = {exact: matches[exact]}
                confirmed[first] = exact
        # 背景如“用例得先过剧情。把前置步骤抽出来”不能仅凭“剧情”压过实际交付。
        priority = 2 if not cross and STUDIO_REQUEST.match(clause) else 0
        # 句中请求只提升这个目标的首选，不把同一句的弱关联词也提升到其他目标前面。
        embedded = not cross and len(clauses) > 1 and re.search(
            r",(?:请你|帮我|麻烦你|麻烦帮我|请帮我|给我|希望你|需要你)", clause)
        top = max(matches.values())
        if not cross:
            standalone[first] = max(matches, key=matches.get)
            if priority or embedded:
                primary[first] = entries[standalone[first]][0]
        # 每个目标先占一个位置，避免第一句话的三个近义候选挤掉后续交付。
        for i, method in enumerate(sorted(matches, key=matches.get, reverse=True)):
            if matches[method] < top - 4:
                break
            dest = secondary if i else results
            dest[method] = max(matches[method] + (2 if not i and embedded else priority), dest.get(method, 0))
    # 各目标仍优先占位，强证据排在背景前。同分时保留用户的先后顺序。
    order = list(dict.fromkeys([*results, *secondary]))
    order.sort(key=lambda m: (results.get(m, 0) < 100, m not in ("skill-test", "skill-improve"),
                              m not in results, -max(results.get(m, 0), secondary.get(m, 0))))
    if confirmed and len(confirmed) == len(clauses):
        order = list(dict.fromkeys(confirmed.values()))
    elif not confirmed and len(primary) <= 1:
        _studio_context_rank(clauses, entries, results, secondary, order)
    # 点名、手册原用途和并列目标优先。强匹配只允许在已有候选间消歧。
    strongest = max(results.values(), default=0)
    if (not confirmed and strongest < 100 and len(set(primary.values())) <= 1
            and not (len(clauses) > 1 and _studio_parallel_goals(prompt))):
        delivery = _studio_requested_result(clauses) if operations.get("outcomes") else None
        decision = (_studio_outcome(clauses, entries, operations, decision=True)
                    if operations.get("decisions") else None)
        # 样板和报价必须同时考虑。其他专项判断仍需独立提问或同一入口的补充证据。
        sample = _studio_sample_result(clauses) if operations.get("outcomes") else None
        if (sample in entries and entries[sample][1] and decision in (None, "estimate", "vertical-slice")
                and delivery in (None, "estimate") and (strongest < 21 or order[0] in ("estimate", "vertical-slice"))):
            delivery = sample
        elif decision and (not delivery or decision == delivery) and (strongest < 21 or decision in order):
            delivery = decision
        elif strongest >= 21:
            if delivery not in order or entries[order[0]][0] != entries[delivery][0]:
                delivery = None
            # 只命中一个高分标题时，实际提问和完整交付条件须独立指向同一方法，
            # 才能在同一入口内纠正偏差。例如用成品样板算量产成本，不能停在玩法试做。
            if (not delivery and decision and len(order) == 1 and decision != order[0]
                    and entries[decision][0] == entries[order[0]][0]
                    and _studio_outcome(clauses, entries, operations) == decision):
                delivery = decision
            # 现有页面的操作风险可以通过录屏来检查。只有明确在问误操作，
            # 且没有要求汇总真人记录时，才允许从试玩报告改选同组的交互评审。
            if (decision == "ux-review" and order == ["playtest-report"]
                    and entries[decision][0] == entries[order[0]][0]
                    and re.search(r"误[用触点删选按]|按错|滑错|点错|容易[让把将]", " ".join(clauses))
                    and not re.search(r"试玩报告|访谈|整理|汇总|原话|归纳|几个人|几位", " ".join(clauses))):
                delivery = decision
        elif (delivery not in entries or not entries[delivery][1] or delivery in STUDIO_MANUAL
                or strongest > 15 and primary and delivery not in order and entries[delivery][0] not in primary.values()
                and any(STUDIO_REQUEST.match(c) and re.search(r"请|帮|麻烦|给我|我要做", c) for c in primary)
                or strongest >= 18 and delivery not in order and entries[order[0]][0] != entries[delivery][0]
                and not (delivery == "estimate" and not primary and _studio_duration_result(clauses) == delivery)):
            delivery = _studio_outcome(clauses, entries, operations, preferred=order,
                                       minimum=9 if strongest >= 18 else 0)
        if delivery:
            order = [delivery] + [name for name in order if name != delivery]
    # 已经有取值目标时，“比较两种方案”常指相邻档位。技术对象、点名和完整手册用途仍各自保留。
    if ("balance-check" in order and "architecture-decision" in order
            and results.get("architecture-decision", 0) < 100 and "architecture-decision" not in confirmed.values()):
        text = " ".join(clauses)
        if (re.search(r"方案|取值|相邻|档位", text) and re.search(r"对比|比较|优缺点|利弊", text)
                and not re.search(r"架构|技术|实现|决策|选型|代码|模块|接口|存档|回放|数据|存储|同步|"
                                  r"网络|客户端|服务端|服务器|引擎|性能|内存|缓存|算法|协议|线程|依赖|组件", text)):
            order.remove("architecture-decision")
    return [(entries[m][0], m) for m in order
            if (agents / "Skills" / entries[m][0] / "SKILL.md").is_file()][:3]


def guidance_entries(package):
    """接受随包的字面短语和展示名。数据不能提供可执行命令、正则、写入目标或任意路径。"""
    if not package:
        return {}
    agents = package / "Agents"
    path = agents / "hook-guidance.json"
    try:
        if path.is_symlink() or path.resolve().parent != package.resolve() / "Agents":
            return {}
        doc = read_json(path, 32768)
        entries = doc.get("entries")
        if doc.get("schema") != 1 or not isinstance(entries, dict) or len(entries) > 100:
            return {}
        result = {}
        for skill, row in entries.items():
            if (not SKILL_ID.fullmatch(skill) or len(skill) > 96 or not isinstance(row, dict)
                    or set(row) != {"label", "checks", "phrases"}):
                continue
            checks, phrases = row["checks"], row["phrases"]
            if (not isinstance(checks, list) or not 1 <= len(checks) <= 3
                    or not isinstance(phrases, list) or len(phrases) > 48
                    or not all(isinstance(t, str) and re.fullmatch(r"[一-鿿A-Za-z0-9]{2,32}", t)
                               for t in [row["label"], *checks, *phrases])):
                continue
            guide = agents / "Skills" / skill / "SKILL.md"
            if guide.is_file() and guide.resolve() == guide:
                result[skill] = row
        return result
    except (OSError, RuntimeError):
        return {}


def build_readiness_question(text):
    """只认询问能否构建或检查条件。句尾可以排除实际打包，不能排除检查本身。"""
    text = re.sub(r"[，,？?](?:先|暂时)?(?:不要|不用|别|不必|不)(?:实际|直接)?(?:打包|出包|构建)$", "", text)
    # 关注点也须完整匹配诊断问句。不能按第一个逗号截断，吞掉否定或另一个任务。
    # 制作候选的分句会把冒号归一为逗号。
    parts = re.split(r"[，,]重点回答[：:，,]", text, maxsplit=1)
    if len(parts) == 2:
        text, focus = parts
        build = r"(?:打包|出包|构建)"
        target = r"(?:Mac(?:OS)?|Windows|Android|iOS|WebGL|安卓)"
        if not re.fullmatch(
                rf"(?:当前|现在)?是否(?:具备|满足){build}(?:前置)?条件"
                rf"|(?:要{build}到{target}[，,])?(?:目标|目标平台|{build}目标)(?:和|与)编辑器(?:当前)?(?:实际)?目标是否一致"
                r"|(?:本次)?(?:可以打进包的|参与构建的)?(?:已启用的?)?场景(?:有几个|有多少个|有哪些)"
                rf"|(?:要能{build}[，,])?哪些(?:阻断规则|错误|阻断项)(?:需要先处理|会阻断{build})"
                rf"|哪些规则是(?:警告|不适用项|警告或不适用项)(?:[，,]对(?:本次)?能否{build}有什么影响)?",
                focus, re.I):
            return False
    inspect = r"(?:只|仅)?(?:看看|查看|检查|确认)(?:一下|下)?"
    return bool(re.fullmatch(
        rf"(?:{inspect})?(?:当前|这个|本)?(?:工程|项目)?(?:现在)?"
        r"(?:(?:能不能|能否|是否可以|可不可以)(?:打包|出包)|(?:能|可以)(?:打包|出包)[吗么])"
        rf"|{inspect}(?:Android|iOS|WebGL|安卓)?(?:构建|打包|出包)(?:前置)?条件(?:是否满足|是否具备|满足了吗)?",
        text, re.I))


def data_ui_request(text):
    """要求表源、显示目标及数据关系都存在。单独建界面或导表仍由原入口处理。"""
    table = r"(?:配置|数据|物品|道具|角色|装备|商品|任务|关卡)?表"
    # 不允许任意前缀充当页面名，以免将翻译、假设或否定句当作接线请求。
    view = (r"(?:(?:现有|已有|原有|新)的?)?(?:背包|物品|道具|角色|装备|商城|商品|任务|关卡)?"
            r"(?:详情|列表)?(?:UI|界面|页面|面板|弹窗)")
    return bool(re.fullmatch(
        rf"(?:把|将){table}(?:里|中)?的?(?:内容|数据)(?:显示[在到]|展示[在到]|绑定到|接入){view}"
        rf"|{view}(?:改成|改为)?从{table}读取(?:数据|内容)", text, re.I))


def package_evidence_clause(text):
    """包查询中的本地取证范围、排除项和字段说明不单列为制作需求。"""
    if re.search(r"(?:^|[ ,])[$/][a-z]|请|帮我|另[给做请]|同时|顺便|并且|再帮|安排|制定|设计|评审|测试计划", text):
        return False
    return bool(re.match(r"范围(?:是|为).*(?:packagecache|包清单|包文档)"
                         r"|(?:只是|只做|仅做)静态(?:核对|检查),不查"
                         r"|(?:结果|答案)?只(?:交付|输出|返回)(?:一个)?\s*json\s*(?:对象|数组)?$"
                         r"|[a-z][a-z0-9_]*\s*(?:为|是|要列出).*(?:包全名|目标包|锁文件|依赖包)", text))


def package_dependency_question(text):
    """只识别问法，不解析项目或推断已安装的包。简称需有明确的包语境。"""
    if not 1 <= len(text) <= 280:
        return False
    question = re.fullmatch(r"哪些包(?:依赖|还在用|还在使用)(.+)|(.+?)(?:依赖哪些包|被哪些包依赖)", text)
    if question:
        name = question[1] or question[2]
        explicit_package = True
    else:
        check = re.fullmatch(
            r"(清理[ \t]*(?:(?i:upm)[ \t]*)?包前[，,][ \t]*(?:单独)?)?"
            r"(?:核对|查看|确认|检查|查|列出)(?:一下|下)?(.+?)的(?:直接|反向)?依赖(?:影响|关系)?", text)
        if not check:
            return False
        name, explicit_package = check[2], bool(check[1])
    name = name.strip(" \t")
    if name.startswith("`") and name.endswith("`"):
        name = name[1:-1]
    if len(name) > 214:
        return False
    return bool(re.fullmatch(r"com\.solotopia\.nova(?:\.[a-z0-9][a-z0-9-]*)+", name)
                or (explicit_package and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*(?:[ \t]+[A-Za-z][A-Za-z0-9_-]*)?", name)))


def guidance_matches(entries, clause, *, check_only=False):
    """只用当前包提供的提示。被执行规则排除的句子只放行已审查的构建条件询问。"""
    text = re.sub(r"^(?:请|麻烦)?(?:帮我|给我)?(?:再)?", "", clause.strip()).strip()
    readiness = "nova-project-check-readiness"
    if (not check_only and "只查包依赖" in entries.get(readiness, {}).get("phrases", ())
            and package_dependency_question(text)):
        return [readiness]
    if entries and len(text) <= 64:
        compact = re.sub(r"[ \t]", "", text)
        check = "nova-project-preflight-build"
        ui = "nova-project-data-driven-ui"
        if ("检查构建前置条件" in entries.get(check, {}).get("phrases", ())
                and build_readiness_question(compact)):
            return [check]
        if (not check_only and "把配置表里的内容显示到新界面" in entries.get(ui, {}).get("phrases", ())
                and data_ui_request(compact)):
            return [ui]
    if check_only:
        return []
    return [skill for skill, row in entries.items() if text in row["phrases"]]


def simple_business_prompt(prompt):
    """普通局部代码编辑、简单求和等无需展开制作菜单。多目标请求保留其它上下文。"""
    if re.fullmatch(r"(?:请|麻烦)?(?:帮我|给我)?(?:把|将)?(?:这|那|以下|上面|下面)?"
                    r"(?:[一二两三四五六七八九十\d]{1,3}个)?(?:数字|数值|数)(?:相加|加起来|求和)[。！]?", prompt.strip()):
        return True
    return bool(re.fullmatch(
        r"(?:请|麻烦)?(?:帮我|给我)?(?:把|将)?(?:修改|修复|更改|重命名|改一下|调整|改个)"
        r"[^，。；！!?、\n]{0,48}(?:函数|变量|字段|注释|方法|参数|错别字|命名|拼写)(?:名|名称)?[。！]?",
        prompt.strip()))


def studio_project_entries(root, package):
    """只在当前受管项目推荐核实过的制作入口。旧独立手册没有登记协议，保留离线查阅。"""
    if not package:
        return frozenset()
    agents = package / "Agents"
    managed = root / ".agents"
    state = managed / "nova-skills.lock.json"
    pending = managed / "nova-skills.transaction.json"
    staging = managed / ".nova-skills-staging"
    catalog = agents / "catalog.json"
    manual = "nova-project-development"
    try:
        if package == root / "Assets/Framework" and (root / ".nova/WORKFLOW.md").is_file():
            return None
        choice = root / "ProjectSettings/Nova/Collaboration.json"
        if choice.resolve() != choice or choice.is_symlink() or choice.exists():
            return frozenset()
        if (managed.resolve() != managed or state.resolve() != state or catalog.resolve() != catalog
                or any(path.exists() or path.is_symlink() for path in (pending, staging))):
            return frozenset()
        if not any(path.exists() or path.is_symlink() for path in (catalog, state, agents / "Tools/nova_skills.py")):
            return None
        lock = read_json(state)
        version_now, current = resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True)
        if (current != package or set(lock) != {"schemaVersion", "package", "packageVersion", "catalogHash", "managed"}
                or lock.get("schemaVersion") != 1 or lock.get("package") != FRAMEWORK
                or lock.get("packageVersion") != version_now or not catalog.is_file()
                or catalog.stat().st_size > 2 << 20):
            return frozenset()
        for name, entry in lock["managed"].items():
            if (not re.fullmatch(r"nova-project-[a-z0-9]+(?:-[a-z0-9]+)*", name) or not isinstance(entry, dict)
                    or any(not re.fullmatch(r"[a-f0-9]{64}", entry.get(key, "")) for key in ("sourceHash", "targetHash"))):
                return frozenset()
        raw = catalog.read_bytes()
        if hashlib.sha256(raw).hexdigest() != lock.get("catalogHash"):
            return frozenset()
        data = json.loads(raw)
        if data.get("package") != FRAMEWORK or data.get("schemaVersion") != 1:
            return frozenset()
        group = data["capabilityGroups"]["game-studios"]
        published = {row["id"] for row in data["skills"] if row["path"] == "Skills/" + row["id"]}
        if (not isinstance(group, list) or len(set(group)) != len(group)
                or not set(group) <= published or manual not in published):
            return frozenset()

        def present(skill):
            source = agents / "Skills" / skill
            projection = managed / "skills" / skill
            return ((source / "SKILL.md").is_file() and (projection / "SKILL.md").is_file()
                    and managed_skill_copy(root, version_now, source, projection))

        if not present(manual):
            return frozenset()
        visible = {GAME_PREFIX + key for key in STUDIO_DIRECTIONS if GAME_PREFIX + key in group
                   and present(GAME_PREFIX + key)}
        if (any(path.exists() or path.is_symlink() for path in (choice, pending, staging))
                or state.resolve() != state or read_json(state) != lock
                or catalog.resolve() != catalog or catalog.read_bytes() != raw
                or resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True) != (version_now, package)):
            return frozenset()
        return frozenset(visible | {manual}) if visible else frozenset()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError):
        return frozenset()


def prompt_framework_scope(root, package, *, candidate=None):
    """选择模式只允许已登记的工程候选。制作内容由本轮包查询核验，钩子不解析或导入独立包。"""
    choice = root / "ProjectSettings/Nova/Collaboration.json"
    folder = root / ".agents"
    state = folder / "nova-skills.lock.json"
    pending = folder / "nova-skills.transaction.json"
    staging = folder / ".nova-skills-staging"

    def strict(path):
        """同一组字节同时用于解析和比对，拒绝链接、重复字段和超限文件。"""
        if (path.resolve() != path or path.is_symlink() or not path.is_file()
                or path.stat().st_size > 2 << 20 or path.stat().st_nlink != 1):
            raise ValueError("选择文件不可用")
        data = path.read_bytes()

        def unique(items):
            value = dict(items)
            if len(value) != len(items):
                raise ValueError("选择文件字段重复")
            return value

        return json.loads(data.decode("utf-8"), object_pairs_hook=unique), hashlib.sha256(data).hexdigest()

    try:
        if package == root / "Assets/Framework" and (root / ".nova/WORKFLOW.md").is_file():
            return None
        if (choice.resolve() != choice or folder.resolve() != folder or state.is_symlink()
                or any(item.exists() or item.is_symlink() for item in (pending, staging))):
            return frozenset()
        if not choice.exists() and not state.exists():
            return None
        lock, lock_hash = strict(state)
        if not choice.exists() and lock.get("schemaVersion") == 1 and "selectionHash" not in lock:
            return None
        rules, rule_hash = strict(choice)
        current, resolved = resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True)
        fields = {"schemaVersion", "package", "packageVersion", "catalogHash", "managed",
                  "selectionHash", "revision", "studioVersion", "studioDigest"}
        if "studioSourceHash" in lock:
            fields.add("studioSourceHash")
        if (not package or package != resolved or type(lock.get("schemaVersion")) is not int
                or lock["schemaVersion"] != 2 or lock.get("package") != FRAMEWORK
                or set(lock) != fields
                or type(lock["revision"]) is not int or lock["revision"] < 1 or not isinstance(lock["managed"], dict)
                or lock.get("packageVersion") != current or lock.get("selectionHash") != rule_hash
                or set(rules) != {"schemaVersion", "profile", "enabledModules", "disabledModules", "projection", "frameworkSkills"}
                or type(rules["schemaVersion"]) is not int or rules["schemaVersion"] != 1 or rules["profile"] != "custom"
                or set(rules["projection"]) != {"mode", "newModules", "respectManualDeletion"}
                or rules["projection"].get("mode") not in ("selected", "all")
                or rules["projection"].get("newModules") != "disabled"
                or rules["projection"].get("respectManualDeletion") is not True):
            return frozenset()
        for items in (rules["enabledModules"], rules["disabledModules"]):
            if (not isinstance(items, list) or len(items) != len(set(items))
                    or not all(isinstance(item, str) and re.fullmatch(r"nova\.studio\.[a-z0-9.-]+", item) for item in items)):
                return frozenset()
        production = rules["enabledModules"]
        if ((production and (not isinstance(lock.get("studioSourceHash"), str)
                             or not re.fullmatch(r"[0-9a-f]{64}", lock["studioSourceHash"])))
                or (not production and "studioSourceHash" in lock)):
            return frozenset()
        if (set(production).intersection(rules["disabledModules"])
                or len(production) != sum(key.startswith(GAME_PREFIX) for key in lock["managed"])):
            return frozenset()
        if lock["studioVersion"] is None and lock["studioDigest"] is None:
            if production or rules["projection"]["mode"] != "selected":
                return frozenset()
        elif (not isinstance(lock["studioVersion"], str) or not lock["studioVersion"].strip()
              or not isinstance(lock["studioDigest"], str) or not re.fullmatch(r"[0-9a-f]{64}", lock["studioDigest"])):
            return frozenset()
        selected = rules["frameworkSkills"]
        if not isinstance(selected, list) or not selected or len(set(selected)) != len(selected):
            return frozenset()
        catalog, digest = strict(package / "Agents/catalog.json")
        kinds = {row["id"]: row.get("kind") for row in catalog["skills"]}
        if len(kinds) != len(catalog["skills"]):
            return frozenset()
        official = {row["id"] for row in catalog["skills"] if row["path"] == "Skills/" + row["id"]
                    and row.get("kind") in ("router", "operation", "workflow")
                    and re.fullmatch(r"nova-project-[a-z0-9]+(?:-[a-z0-9]+)*", row["id"])}
        owned = {name for name in lock["managed"] if not name.startswith(GAME_PREFIX)}
        if (digest != lock.get("catalogHash") or catalog.get("package") != FRAMEWORK
                or set(selected) != owned or not owned <= official):
            return frozenset()
        # 与 PlugPals 的工程选择保持一致。仅在推荐该工作流时复核其依赖的实际受管副本。
        skills = package / "Agents/Skills"
        for workflow in owned:
            if kinds[workflow] != "workflow":
                continue
            contract, _ = strict(skills / workflow / "references/contract.json")
            required = contract.get("requires")
            if (contract.get("id") != workflow or contract.get("kind") != "workflow"
                    or not isinstance(required, list) or len(set(required)) != len(required)
                    or any(dep not in owned or kinds[dep] != "operation" for dep in required)):
                return frozenset()
            if candidate == workflow:
                for dep in required:
                    source, target = skills / dep, folder / "skills" / dep
                    if (not (source / "SKILL.md").is_file() or not (target / "SKILL.md").is_file()
                            or not managed_skill_copy(root, current, source, target)):
                        return frozenset()
        if (strict(state)[1] != lock_hash or strict(choice)[1] != rule_hash or pending.exists() or staging.exists()):
            return frozenset()
        return frozenset(owned)
    except (OSError, ValueError, RuntimeError, AttributeError, TypeError, KeyError, RecursionError):
        return frozenset()


def prompt_entry_valid(root, package, scope, skill):
    """工程候选按需复核当前包与受管副本。项目启用不代表个人批准。"""
    if scope is None:
        return True
    try:
        if skill not in scope or skill.startswith(GAME_PREFIX):
            return False
        version_now, current = resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True)
        source = package / "Agents/Skills" / skill
        projected = root / ".agents/skills" / skill
        return (current == package and (source / "SKILL.md").is_file() and (projected / "SKILL.md").is_file()
                and managed_skill_copy(root, version_now, source, projected)
                and prompt_framework_scope(root, package, candidate=skill) == scope)
    except (OSError, ValueError, RuntimeError, TypeError):
        return False

def unavailable_legacy_entries(root, package, candidates):
    """仅复核旧全量工程的候选项。旧登记会保留已移除项，不能据此恢复推荐或自动补装。"""
    engineering = {name for name in candidates if name.startswith("nova-project-")
                   and not name.startswith(GAME_PREFIX) and name != "nova-project-development"}
    if not engineering or (package == root / "Assets/Framework" and (root / ".nova/WORKFLOW.md").is_file()):
        return set()
    state = root / ".agents/nova-skills.lock.json"
    try:
        # 尚无受管登记的旧工程沿用原有导航。选择模式与制作入口由各自的校验处理。
        if not state.exists() and not state.is_symlink():
            return set()
        if not package or state.resolve() != state:
            return engineering
        version, current = resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True)
        lock = read_json(state)
        if (not version or current != package or lock.get("schemaVersion") != 1
                or not isinstance(lock.get("managed"), dict)):
            return engineering
        valid = set()
        for name in engineering.intersection(lock["managed"]):
            if not re.fullmatch(r"nova-project-[a-z0-9]+(?:-[a-z0-9]+)*", name):
                continue
            source = package / "Agents/Skills" / name
            projected = root / ".agents/skills" / name
            if ((source / "SKILL.md").is_file() and (projected / "SKILL.md").is_file()
                    and managed_skill_copy(root, version, source, projected)):
                valid.add(name)
        if read_json(state) != lock or prompt_framework_scope(root, package) is not None:
            return engineering
        return engineering - valid
    except (OSError, ValueError, RuntimeError, TypeError):
        return engineering


def expected_routes(prompt, root, db, *, include_unmatched_reason=False, methods=None, suggestions=None,
                    studio_context=None):
    """返回已匹配入口和需要执行的实际目标。只读、歧义及未知操作不据此推定应有写入。"""
    excluded = re.compile(r"不(?:要|用|走|执行|必|需)|无需|暂缓|先别|暂不|仅(?:分析|解释|查看|检查)|"
                          r"只(?:分析|解释|查看|检查)|如何|怎么|是否|能否|\b(?:how to|do not|don't)\b", re.I)
    skills, write_targets, hints = [], set(), []
    _, package = resolved_framework(root, db)
    scope = prompt_framework_scope(root, package)
    phrases, catalog_available = catalog_task_phrases(package)
    guidance = guidance_entries(package)
    # 只读建议允许问句，原有执行目标仍受下方否定和问句过滤。显式点名也不能提升权限。
    recommended = []
    if package and scope is None:
        recommended = studio_candidates(package / "Agents", prompt)
        for clause in _studio_clauses(prompt, package / "Agents"):
            skills.extend(re.findall(r"\$(nova-project-(?:game-[a-z0-9-]+|development))(?![a-z0-9_-])", clause))
        skills.extend(skill for skill, _ in recommended)
    had_clause = had_eligible_clause = explicit_entry = ambiguous = False
    for clause in re.split(r"[。！？!?；;\n]|，(?:但|同时|然后)", prompt):
        if not clause.strip():
            continue
        had_clause = True
        if excluded.search(clause) or re.match(r"^\s*(?:请)?(?:帮我)?(?:翻译|解释|举例|假设|如果|已经|已完成|不要|别)", clause):
            hints.extend(guidance_matches(guidance, clause, check_only=True))
            continue
        had_eligible_clause = True
        explicit = re.findall(r"\$(nova-project-[a-z0-9-]+)", clause)
        if scope is not None:
            skills.extend(explicit)
        explicit_entry |= bool(explicit)
        candidates = [route[0] for route in ROUTES if re.search(route[3], clause, re.I)]
        # 仅已审查的明确执行表达能产生操作目标。新增规则始终只产生提示。
        if re.fullmatch(r"(?:请|麻烦)?(?:帮我|给我)?(?:再|重新|执行)?导(?:一下)?表", clause.strip()):
            candidates.append("nova-project-export-tables")
        write_targets.update((skill, ROUTE_BY_SKILL[skill][2]) for skill in candidates)
        hints.extend(guidance_matches(guidance, clause))
        candidates.extend(s for s in explicit if not s.startswith(GAME_PREFIX) and s != "nova-project-development")
        phrase = task_phrase(re.sub(r"^\s*(?:请(?:帮我)?|帮我)", "", clause))
        task = phrases.get(phrase)
        ambiguous |= phrase in phrases and task is None
        # 制作任务由共享候选处理，不能以任务标题片段绕过拒绝或扩大成写入。
        if task and (task["skill"].startswith(GAME_PREFIX) or
                     (task["skill"] == "nova-project-development" and
                      (STUDIO_SKIP.search(clause) or any(s.startswith(GAME_PREFIX) for s in skills)))):
            task = None
        if task:
            skill = task["skill"]
            candidates.append(skill)
            execution = task.get("execution")
            if isinstance(execution, dict) and execution.get("mode") in ("business-integration", "controlled", "external-host"):
                # 普通业务接线没有单一 Action。只有受控任务明确唯一直接 Action 时，才由该回执证明执行。
                actions = [item.get("entry") for item in execution.get("adapters", []) if isinstance(item, dict)
                           and item.get("kind") == "agent-action" and item.get("relation") == "direct"
                           and ACTION_ID.fullmatch(string(item.get("entry"), 120))]
                write_targets.add((skill, actions[0] if execution["mode"] == "controlled" and len(actions) == 1 else ""))
        for pattern, skill in ((r"(?:创建|新建|制作|新增)(?:一个|一套)?[\w]{0,10}(?:界面|页面|弹窗)",
                                "nova-project-ui-create-view"),
                               (r"(?:保存|存储|持久化).{0,8}(?:玩家|游戏|关卡)进度|(?:玩家|游戏|关卡)进度.{0,5}(?:存档|持久化|保存)",
                                "nova-project-integrate-persistence")):
            if re.search(pattern, clause):
                candidates.append(skill)
                write_targets.add((skill, ""))
        skills.extend(candidates)
    # 针对未能解析包的旧六类保留本地线索。生成问题前另行复核包与版本。
    installed = [skill for skill in dict.fromkeys(skills) if skill in ROUTE_BY_SKILL or
                 (package and (package / "Agents" / "Skills" / skill / "SKILL.md").is_file())]
    # 仅由短语表推荐的候选不进入收尾检查。显式点名或由受审查规则独立识别的入口优先。
    for skill in dict.fromkeys(hints):
        if skill not in installed:
            installed.append(skill)
            if suggestions is not None:
                suggestions.add(skill)
    # 统一过滤自然语言、显式点名和提示词，不把过滤后的空集合当成无方向的全量请求。
    needs_studio = any(s.startswith(GAME_PREFIX) or s == "nova-project-development" for s in installed)
    # 独立工程请求不会附加制作菜单，避免每次都读取整套制作手册。
    unavailable = set()
    if scope is None:
        unavailable = unavailable_legacy_entries(root, package, [*installed, DAILY_SKILL])
        visible = studio_project_entries(root, package) if needs_studio or not installed else frozenset()
        blocked = {s for s in installed if visible is not None and s not in visible
                   and (s.startswith(GAME_PREFIX) or s == "nova-project-development")}
        blocked.update(unavailable.intersection(installed))
    else:
        visible = frozenset()
        blocked = {s for s in installed if not prompt_entry_valid(root, package, scope, s)}
    installed = [s for s in installed if s not in blocked]
    targets = [(skill, action) for skill, action in write_targets if skill in installed]
    if methods is not None:
        methods.extend((s, method) for s, method in recommended if s in installed)
    if suggestions is not None:
        suggestions.difference_update(blocked)
    if studio_context is not None:
        studio_context.update(package=package, visible=visible, blocked=bool(blocked), selection=scope is not None,
                              engineering_blocked=bool(blocked & unavailable),
                              pipeline=DAILY_SKILL not in unavailable and prompt_entry_valid(root, package, scope, DAILY_SKILL))
    if not include_unmatched_reason:
        return installed, targets
    reason = None
    if not installed:
        if not had_clause:
            reason = "prompt-text-unavailable"
        elif not had_eligible_clause:
            reason = "prompt-clauses-excluded"
        elif explicit_entry and package:
            reason = "prompt-explicit-entry-unverified"
        elif ambiguous:
            reason = "prompt-catalog-ambiguous"
        elif not catalog_available:
            reason = "prompt-catalog-unavailable"
        else:
            reason = "prompt-no-rule-match"
    return installed, targets, reason


# 钩子按脚本摘要独立部署，不能在运行时导入项目脚本。只归纳已经过审的 Nova 导出语义。
# nova-hooks: UserPromptSubmit PostToolUse Stop
DAILY_DIR = Path("Library/Nova/Pipify")
DAILY_RUN = "nova.project.pipify.run-batch"
DAILY_SKILL = "nova-project-configure-pipeline"
DAILY_MODULES = {
    "table": ("table", "数据表", "业务表", "luban表"),
    "ui": ("ui", "界面"),
    "sound": ("sound", "音效", "声音"),
    "localization.text": ("本地化文本", "多语言文本", "翻译文本"),
    "localization.font": ("本地化字体", "多语言字体"),
    "network.hostkey": ("hostkey", "域名"),
    "network.netcmd": ("netcmd", "网络指令"),
    "vibrate.emphasis": ("预设震动", "emphasis"),
    "vibrate.custom": ("自定义震动", "自定义振动"),
}
DAILY_EXCEL = "export.excel.all"
DAILY_DATA = "export.excel.data"
DAILY_CODE = "export.excel.code"
DAILY_CONFIG = "export.config"
DAILY_LANGUAGES = "export.localization.supportedlangs"
DAILY_IDS = {DAILY_EXCEL, DAILY_DATA, DAILY_CODE, DAILY_CONFIG, DAILY_LANGUAGES} | {
    f"export.{module}.{part}" for module in DAILY_MODULES for part in ("data", "code")}
DAILY_BUILTINS = {(DAILY_EXCEL,): "excel-all", (DAILY_CONFIG, DAILY_EXCEL): "config-excel-all",
                  (DAILY_DATA,): "excel-data", (DAILY_CODE,): "excel-code"}


def daily_binding(root, framework):
    """仅按本项目已保存的两个 GUID 和实际包版本分组，Editor 还会复核资产、草稿和注册表。"""
    path = root / "ProjectSettings/Nova/Globals.json"
    if not framework or framework == "unknown" or path.resolve() != path:
        return None
    config = read_json(path, 128 << 10)
    pair = [string(config.get(key), 32).lower() for key in ("pipifySettingsGuid", "configMasterGuid")]
    return [*pair, framework] if all(re.fullmatch("[0-9a-f]{32}", item) for item in pair) else None


def daily_parts(module, scope):
    """沿用 Pipify 全量 Excel 的数据、类型顺序。局部范围绝不向上扩展。"""
    if module not in DAILY_MODULES or scope not in ("all", "data", "code"):
        return ()
    parts = ("data", "code") if scope == "all" else (scope,)
    return tuple(f"export.{module}.{part}" for part in parts)


def daily_valid(steps):
    """拒绝重复步骤、聚合与原子混排及任意自定义步骤，不裁去危险操作后拼成新流程。"""
    return (isinstance(steps, (list, tuple)) and 0 < len(steps) <= 20 and
            all(isinstance(step, str) and step in DAILY_IDS for step in steps) and
            len(steps) == len(set(steps)) and
            (not {DAILY_CONFIG, DAILY_EXCEL, DAILY_DATA, DAILY_CODE}.intersection(steps) or tuple(steps) in DAILY_BUILTINS))


# nova-hooks: UserPromptSubmit
def daily_intent(prompt):
    """匹配完整祈使句。只处理能确定模块、顺序和数据/代码范围的请求，复杂需求交给 Agent。"""
    if not prompt or len(prompt) > 180:
        return ()
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", prompt).lower()).rstrip("。!.")
    text = re.sub(r"^(?:请|麻烦)?(?:帮我|给我)?(?:把|将)?(?:再|重新|一键|只|仅)?", "", text)
    if text in ("全量导表", "全部导表", "所有表格都导一遍"):
        return (DAILY_EXCEL,)
    verb = r"(?:导出|刷新|重新导出|再导出)(?:一下|一遍|一次)?"
    match = re.fullmatch(verb + r"(.+?)", text) or re.fullmatch(r"(.+?)" + verb, text)
    if not match:
        return ()
    # “UI 和音效的数据”共享最后的范围。只接受全部都是已知模块的并列短语，
    # 不跨执行动词、条件或显式范围补全，更不把省略的后缀猜成整表。
    selection = match[1]
    excel = re.fullmatch(r"(?:全部|所有|全量)的?(?:excel表格?|excel|表格?)的?(数据|代码|类型)", selection)
    if excel:
        return (DAILY_DATA,) if excel[1] == "数据" else (DAILY_CODE,)
    suffix = re.search(r"的?(数据|代码|类型)$", selection)
    # 共享后缀和单独指定范围使用同一组名称。“UI 表和声音表的数据”不能给 UI 多加代码。
    modules = {alias + ending: key for key, aliases in DAILY_MODULES.items()
               for alias in aliases for ending in ("", "表", "表格")}
    if suffix:
        names = re.split(r"和|及|、|\+|与|,", selection[:suffix.start()])
        if all(re.sub(r"^(?:全部|所有|全量)", "", name) in modules for name in names):
            selection = "、".join(name + suffix[1] for name in names)
    steps = []
    for item in re.split(r"(?:然后|接着|并且|并|再|和|及|、|\+|与|,)+", selection):
        item = re.sub("^" + verb, "", item)
        if re.fullmatch(r"(?:全部|所有|全量)(?:的)?(?:excel|excel表|excel表格|表格|表)|excel全表", item):
            steps.append(DAILY_EXCEL)
        elif item in ("当前配置", "当前config", "运行时配置", "config", "本地配置"):
            steps.append(DAILY_CONFIG)
        elif item in ("支持语言列表", "支持语言", "语言列表"):
            steps.append(DAILY_LANGUAGES)
        else:
            if not item.endswith(("数据", "代码", "类型", "表", "表格")):
                return ()
            scope = "data" if item.endswith("数据") else "code" if item.endswith(("代码", "类型")) else "all"
            target = re.sub(r"的?(?:数据|代码|类型)$", "", re.sub(r"^(?:全部|所有|全量)", "", item))
            module = modules.get(target)
            if not module:
                return ()
            steps.extend(daily_parts(module, scope))
            if module == "localization.text" and scope == "all":
                steps.append(DAILY_LANGUAGES)
    return tuple(steps) if daily_valid(steps) else ()


# nova-hooks: PostToolUse
def daily_export_steps(action, request, data):
    """只从完整 Plan 选区归纳。描述、单文件、指定源集合、Proto 和自定义路径不能转为全量导出。"""
    if not isinstance(request, dict) or not isinstance(data, dict):
        return ()
    scope = request.get("scope")
    if scope not in ("all", "data", "code") or data.get("scope") != scope:
        return ()
    if action in ("nova.project.table.export", "nova.project.ui.export", "nova.project.sound.export"):
        if data.get("sourcePath") or data.get("sourcePaths") or data.get("descriptionId") or data.get("projectId"):
            return ()
        return daily_parts(action.split(".")[2], scope) if set(request) == {"scope"} else ()
    if action == "nova.project.vibration.export" and set(request) == {"area", "scope"}:
        if data.get("area") != request["area"] or data.get("sourcePaths"):
            return ()
        return daily_parts("vibrate." + string(request["area"]), scope)
    if action == "nova.project.localization.export" and set(request) == {"target", "scope"}:
        target = request["target"]
        if data.get("target") != target:
            return ()
        if target == "languages":
            return (DAILY_LANGUAGES,) if scope == "data" else ()
        if target == "text" and scope == "all":
            # 缺语言列表路径时，原操作的输出比组合少，不能替它增加这一步。
            if not data.get("supportedLanguagesPath"):
                return ()
            return (*daily_parts("localization.text", scope), DAILY_LANGUAGES)
        return daily_parts("localization." + string(target), scope)
    if action == "nova.project.network.export" and set(request) == {"targets", "scope"}:
        targets = data.get("targets")
        if (isinstance(targets, list) and targets == request["targets"] and
                all(target in ("hostkey", "netcmd") for target in targets)):
            return tuple(step for target in targets for step in daily_parts("network." + target, scope))
    return ()


# nova-hooks: UserPromptSubmit PostToolUse Stop
def daily_name(binding, steps):
    """名称由作用域和完整有序步骤决定，与 C# 读取端共同校验，避免用旧名称运行新内容。"""
    if tuple(steps) in DAILY_BUILTINS:
        return DAILY_BUILTINS[tuple(steps)]
    digest = hashlib.sha256("\n".join(["daily-v1", *binding, *steps]).encode()).hexdigest()
    return "daily-" + digest[:24]


def daily_catalog_path(root):
    """只接受项目本机目录和普通文件，拒绝软链跳转。"""
    path = root / DAILY_DIR / "DailyBatches.json"
    if path.resolve() != path or path.is_symlink():
        raise ValueError("日常批次目录必须位于当前项目内")
    return path


def daily_catalog(root):
    """读取受限的本机批次列表，损坏时保留现场，已有手工 Batch 不受影响。"""
    path = daily_catalog_path(root)
    if not path.exists():
        return []
    data = read_json(path, 128 << 10)
    rows = data.get("batches")
    if data.get("schema") != 1 or not isinstance(rows, list) or len(rows) > 64:
        raise ValueError("日常批次索引不可读")
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"name", "binding", "steps", "count"} or
                not daily_valid(row.get("steps")) or
                not isinstance(row.get("binding"), list) or len(row["binding"]) != 3 or
                not all(re.fullmatch("[0-9a-f]{32}", string(item)) for item in row["binding"][:2]) or
                version(row["binding"][2]) == "unknown" or
                row.get("name") != daily_name(row["binding"], row["steps"]) or
                type(row.get("count")) is not int or not 0 < row["count"] <= 1000000):
            raise ValueError("日常批次内容与编号不符")
    if len({(tuple(row["binding"]), row["name"]) for row in rows}) != len(rows):
        raise ValueError("日常批次重复")
    return rows


# nova-hooks: UserPromptSubmit
def daily_match(root, framework, prompt):
    """命中后只给当前 Codex 回合提供固定请求，钩子本身没有执行 Unity 的权限。"""
    steps = daily_intent(prompt)
    if not steps:
        return ""
    try:
        binding = daily_binding(root, framework)
        if not binding:
            return ""
        name = daily_name(binding, steps)
        if steps not in DAILY_BUILTINS and not any(
                row["binding"] == binding and row["steps"] == list(steps) for row in daily_catalog(root)):
            return ""
    except (OSError, RuntimeError, ValueError):
        return ""
    request = {"pipifySettingsGuid": binding[0], "batchName": name, "source": "daily"}
    return (f" Pipify 日常批次命中 {' → '.join(steps)}。按 {DAILY_SKILL} 核对当前目标、工作区与写集；"
            f"范围一致且已有授权时直接对 {DAILY_RUN} 用 {compact(request)} 做 describe、plan、单次 execute、"
            "verify 并验产物。局部需求、条件变化或冲突时回原操作，执行状态未知只查原回执。")


# 有参数的构建步骤只索引已保存且跑通的整批。绝不根据历史参数重新创建或执行。
# nova-hooks: PostToolUse UserPromptSubmit Stop
SAVED_GOALS = {
    "build.package": r"(?:打包|构建|打)(android|安卓|ios|webgl)(?:客户端|安装包|包|工程)?",
    "bundlebuilder.build_raw_file": r"(?:构建|打)(?:rawfile|原生文件)(?:资源)?包?",
    "bundlebuilder.build": r"(?:构建|打)(?:资源包|assetbundles?|ab包)",
    "hybridclr.generate_all": r"(?:生成|刷新)hybridclr(?:产物|全部产物)|hybridclrgenerateall",
    "hybridclr.copy_game_dll": r"(?:刷新|编译并拷贝|更新)(?:业务|热更)dll(?:s)?",
    "edm4u.android_resolve": r"(?:解析|解决)(?:android|安卓)依赖",
}
SAVED_UNITS = {f"export.{area}.{part}" for area in
               ("table.description", "ui.unit", "sound.unit", "vibrate.emphasis.unit", "vibrate.custom.unit")
               for part in ("data", "code")}
SAVED_CHECKS = {"check.platform", "check.scene", "check.package", "artifact.asset", "check.file_size",
                "check.json", "artifact.sha256", "check.sha256"}
SAVED_LOCAL_STEPS = DAILY_IDS | set(SAVED_GOALS) | SAVED_UNITS | SAVED_CHECKS | {
    "artifact.player",
    "hybridclr.validate_linkxml", "hybridclr.compile_dll_active_build_target", "hybridclr.copy_aot_dll",
    "export.network.proto", "shell.open_folder",
}


def daily_selection_digest(pairs):
    """按准确文件名或两个稳定 ID、数据/代码与先后顺序摘要。原值不落入复用账本。"""
    if not pairs or any(not isinstance(value, str) or not value.strip() for _, value in pairs):
        return None
    return event_id("pipify-selection-v1", pairs)


# nova-hooks: PostToolUse
def daily_plan_selection(items):
    """只接纳单元导出与只读检查。混入整表、其它写入或不明参数即放弃整条匹配。"""
    pairs = []
    try:
        for item in items:
            step = item["stepId"]
            if step in SAVED_CHECKS:
                continue
            if step not in SAVED_UNITS:
                return None
            params = json.loads(item["paramsJson"])
            if ".description." in step:
                value = params["ProjectId"] + "/" + params["DescriptionId"]
            else:
                value = params["SourcePath"]
            pairs.append((step, value))
    except (KeyError, ValueError, TypeError, RecursionError):
        return None
    return daily_selection_digest(pairs)


def daily_saved_reference(data, binding, steps):
    """只保留定位整批所需的文件摘要、位置、平台及已知步骤，不留名称、参数、路径和发布目标。"""
    index = data.get("savedBatchIndex")
    digest = string(data.get("pipifySettingsHash"), 64)
    target = string(data.get("activeBuildTarget"), 48)
    if (data.get("source") or data.get("masterGuid") != binding[1] or type(index) is not int or index < 0
            or not re.fullmatch("[0-9a-f]{64}", digest) or not re.fullmatch("[A-Za-z0-9_]+", target)
            or not 0 < len(steps) <= 48 or not all(isinstance(s, str) and s in SAVED_LOCAL_STEPS for s in steps)):
        return None
    goal = next((key for key in SAVED_GOALS if key in steps), None)
    if goal:
        return {"goal": goal, "index": index, "sha": digest, "target": target, "steps": list(steps), "binding": binding}
    if selection := daily_plan_selection(data.get("steps", [])):
        return {"goal": "指定表导出", "index": index, "sha": digest, "target": target, "steps": list(steps),
                "binding": binding, "selection": selection}


# nova-hooks: UserPromptSubmit
def daily_prompt_selection(prompt):
    """仅明确指定单元名且每一项都带范围时匹配。不把文件名大小写、标点或内部空格抹掉。"""
    if not prompt or len(prompt) > 512:
        return None
    match = re.fullmatch(r"(?:请)?(?:帮我)?(?:再|重新)?(?:导出|刷新)(?:一下)?\s*(.+?)[。！!]?", prompt.strip())
    if not match:
        return None
    pairs = []
    for phrase in re.split(r"\s*(?:和|、|与|，|,|\+)\s*", match[1]):
        item = re.fullmatch(r"(UI|界面|声音|音效|预设震动|自定义震动|数据表)\s*(?:表)?\s*"
                            r"([\w./-]+?)\s*的?(数据|类型|代码)", phrase, re.I)
        if not item:
            return None
        name, value, kind = item.groups()
        module = next((key for key, aliases in DAILY_MODULES.items() if name.lower() in aliases), None)
        if module == "table":
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", value):
                return None
            area = "table.description"
        elif module and value.lower().endswith(".xlsx"):
            area = module + ".unit"
        else:
            return None
        pairs.append((f"export.{area}." + ("data" if kind == "数据" else "code"), value))
    return daily_selection_digest(pairs)


def daily_saved_hint(root, db, framework, prompt):
    """有唯一的同文件候选才缩短查找。实际构建仍逐步审查和预检，不把历史成功当作本轮许可。"""
    text = re.sub(r"^(?:请)?(?:帮我|给我)?(?:再|重新)?", "", task_phrase(prompt))
    selection = daily_prompt_selection(prompt)
    for goal, pattern in ([("指定表导出", None)] if selection else SAVED_GOALS.items()):
        match = re.fullmatch(pattern, text) if pattern else None
        if not match and not selection:
            continue
        try:
            binding = daily_binding(root, framework)
            rows = state(db, "pipify_saved_v1", [])
            if not binding or not rows:
                return ""
            path = read_json(root / "ProjectSettings/Nova/Globals.json", 128 << 10).get("pipifySettingsPathHint")
            if not isinstance(path, str) or not path.startswith("Assets/") or not path.endswith(".asset"):
                return ""
            asset = root / path
            if asset.resolve() != asset or not asset.is_file() or asset.stat().st_size > 8 << 20:
                return ""
            digest = hashlib.sha256(asset.read_bytes()).hexdigest()
            platform = match[1].replace("安卓", "android") if goal == "build.package" else None
            hits = [row for row in rows if row["binding"] == binding and row["sha"] == digest and
                    row["goal"] == goal and row.get("selection") == selection and
                    (not platform or row["target"].lower() == platform)]
            if len(hits) != 1 or type(hits[0]["index"]) is not int:
                return ""
            return (f" 已有成功的本地 Pipify 批次可供本次 {goal} 核对。先用 nova.project.pipify.inspect-settings "
                    f"检查 settingsGuid={binding[0]} 下 savedBatchIndex={hits[0]['index']} 的完整步骤，"
                    "沿用本次领域预检、平台、参数、授权和产物要求；一致时按实际名称走 run-batch，不能按索引直接执行。")
        except (OSError, ValueError, RuntimeError, TypeError, AttributeError, KeyError):
            return ""
    return ""


# nova-hooks: PostToolUse
def daily_job_scope(action, operation, args):
    """异步 status 不再带选区。登记时只暂存白名单范围或回执摘要，不存批次名和用户参数。"""
    if operation == "verify":
        token = string(args.get("receipt"), 100)
        if re.fullmatch(r"nova-action-operation-v1:[0-9a-fA-F]{32}", token):
            return {"receipt": event_id(action, token)}
        return None
    request = args.get("request")
    if not isinstance(request, dict):
        return None
    if action == DAILY_RUN:
        return {"request": {"source": "daily"} if request.get("source") == "daily" else {},
                "batch": event_id(request.get("batchName"))}
    # 这里只校验参数形状。完成时仍以真实 Plan 的选区、输出和工作区复核。
    scope = daily_export_steps(action, request, dict(request, supportedLanguagesPath=True))
    if daily_valid(scope):
        return {"request": request}


def daily_batch_digest(batch):
    """同一 Job 还须对应同一份批次快照。指定单表只提取已知选区，不留路径或其他参数。"""
    if not isinstance(batch, dict) or not isinstance(batch.get("steps"), list):
        return None
    steps = [item.get("stepId") for item in batch["steps"] if isinstance(item, dict)]
    if (not steps or len(steps) != len(batch["steps"]) or not all(isinstance(step, str) and step for step in steps)
            or not all(isinstance(batch.get(key), str) and batch[key]
                       for key in ("pipifySettingsGuid", "masterGuid", "activeBuildTarget", "batchName"))
            or not re.fullmatch("[0-9a-fA-F]{64}", string(batch.get("pipifySettingsHash"), 64))):
        return None
    has_workbooks = any(step in (DAILY_EXCEL, DAILY_DATA, DAILY_CODE) or
                        step.startswith(("export.ui.", "export.sound.")) for step in steps)
    if has_workbooks and not re.fullmatch("[0-9a-fA-F]{64}", string(batch.get("workbookInputsHash"), 64)):
        return None
    units = [item for item in batch["steps"] if item["stepId"] in SAVED_UNITS]
    selection = daily_plan_selection(units) if units else None
    if units and not selection:
        return None
    return event_id(steps, selection, [batch.get(key) for key in (
        "pipifySettingsGuid", "pipifySettingsHash", "masterGuid", "masterHash", "activeBuildTarget",
        "batchName", "source", "savedBatchIndex", "scenePath", "sceneHandle", "workbookInputsHash")])


def daily_artifact_digest(action, outputs):
    """核对导出回执与 Verify 的同一组产物。保留 UI 删除证据，只有删除或空数组不能证明导出。"""
    if not isinstance(outputs, list) or not outputs:
        return None
    identities = []
    produced = False
    for output in outputs:
        if not isinstance(output, dict):
            return None
        if action == "nova.project.ui.export":
            artifact = output
            if type(output.get("exists")) is not bool:
                return None
            exists = output["exists"]
        else:
            artifact = output if action == "nova.project.localization.export" else output.get("artifact")
            if (not isinstance(artifact, dict) or artifact.get("kind") not in ("file", "directory")
                    or type(artifact.get("fileCount")) is not int or artifact["fileCount"] < 1
                    or (artifact["kind"] == "file" and artifact["fileCount"] != 1)):
                return None
            exists = True
        path, digest = artifact.get("path"), artifact.get("sha256")
        if not isinstance(path, str) or not path.strip():
            return None
        if exists:
            if not isinstance(digest, str) or not re.fullmatch("[0-9a-fA-F]{64}", digest):
                return None
            produced = True
        elif digest:
            return None
        identities.append((path, exists, digest, artifact.get("kind"), artifact.get("fileCount"),
                           output.get("kind"), output.get("target"), output.get("sourcePath")))
    return event_id(identities) if produced else None


def daily_export_digest(data):
    """只保留本次选区和组件身份的摘要，防止同回执串用不同来源或范围。"""
    return event_id([data.get(field) for field in (
        "scope", "area", "target", "targets", "componentId", "scenePath", "settingsHash", "sourcePath")])


def daily_trace_action(root, db, turn, event, action, operation):
    """同一轮串联 Plan、Execute、Verify。只保留摘要、步骤和执行次序，不复制请求或回执正文。"""
    if turn["status"] not in ACTIVE_TURN_STATUSES or operation == "describe":
        return
    key = turn["id"]
    row = db.execute("SELECT trace FROM pipify_turns WHERE turn_id=?", (key,)).fetchone()
    trace = json.loads(row[0]) if row else None
    if not trace and operation != "plan":
        return
    is_export = action in {f"nova.project.{m}.export" for m in
                           ("table", "ui", "localization", "network", "sound", "vibration")}
    if not is_export and action != DAILY_RUN:
        # 检查操作不改变工作区。其他写操作切断连续步骤，不能把前后两端拼成同一个批次。
        if trace and operation == "execute" and ".inspect-" not in action:
            trace["order"].append(None)
        else:
            return
    else:
        reply = event.get("tool_response")
        args = event.get("tool_input") or {}
        if args.get("tool_name") == "nova_project_action":
            args = args.get("parameters") or {}
        result = response_dict(reply)
        request = args.get("request")
        requested_batch = event_id(request.get("batchName")) if action == DAILY_RUN and isinstance(request, dict) else None
        expected = event_id(action, args.get("receipt")) if operation == "verify" else None
        if operation in ("plan", "verify") and result.get("status") in ACTION_JOB_STATES:
            job = action_response_payload(result)
            identifier = string(job.get("request_id"), 32)
            if (not re.fullmatch("[0-9a-fA-F]{32}", identifier) or identifier != args.get("request_id") or
                    result.get("action_id") != action or result.get("operation") != operation or
                    not string(event.get("tool_use_id")) or event.get("permission_mode") == "plan" or
                    isinstance(reply, dict) and (reply.get("success") is False or reply.get("isError") or reply.get("is_error"))):
                return
            job_key = event_id(action, operation, identifier)
            if args.get(operation + "_mode") == "start" and result.get("status") in ("queued", "running"):
                selection = daily_job_scope(action, operation, args)
                binding = daily_binding(root, turn["version"])
                if not selection or not binding:
                    return
                if trace is None:
                    trace = {"binding": binding, "plans": {}, "order": []}
                jobs = trace.setdefault("jobs", {})
                if len(jobs) < 96 and binding == trace["binding"]:
                    jobs.setdefault(job_key, selection)
                    db.execute("INSERT OR REPLACE INTO pipify_turns VALUES (?,?)", (key, compact(trace)))
                return
            if result.get("status") != "completed" or not trace:
                return
            selection = trace.get("jobs", {}).get(job_key)
            if not selection:
                return
            request, expected = selection.get("request"), selection.get("receipt")
            requested_batch = selection.get("batch")
            nested = job.get("response")
            if isinstance(nested, dict) and (nested.get("success") is False or nested.get("isError") or nested.get("is_error")):
                return
            result = response_dict(nested)
        payload = action_response_payload(result)
        data = payload.get("data")
        token = string(payload.get("recovery_token"), 100)
        if (not string(event.get("tool_use_id")) or event.get("permission_mode") == "plan" or
                isinstance(reply, dict) and (reply.get("success") is False or reply.get("isError") or reply.get("is_error")) or
                result.get("action_id") != action or result.get("operation") != operation or
                not re.fullmatch(r"nova-action-operation-v1:[0-9a-fA-F]{32}", token)):
            if trace and operation == "execute" and trace["order"] and trace["order"][-1]:
                # 无法归属的执行是边界，禁止把它前后的步骤误拼为一个组合。
                trace["order"].append(None)
                db.execute("UPDATE pipify_turns SET trace=? WHERE turn_id=?", (compact(trace), key))
            return
        status = result.get("status")
        receipt = event_id(action, token)
        if operation == "plan" and status == "ready":
            if not isinstance(data, dict) or not isinstance(request, dict) or not payload.get("plan_id"):
                return
            binding = daily_binding(root, turn["version"])
            if not binding or not has_report(db, (event_id("workflow", key, "started", "user-prompt-submit"),)):
                return
            namespace = data.get("namespaceSource")
            master = data.get("masterGuid") or (namespace.get("masterGuid") if isinstance(namespace, dict) else None)
            if master and master != binding[1]:
                return
            saved = None
            if is_export:
                steps = daily_export_steps(action, request, data)
            else:
                # 只认 Framework 原生无参导出。Config 仅允许已由当前坐标生成的内置日常组合。
                items = data.get("steps")
                if (not isinstance(items, list) or not all(isinstance(item, dict) for item in items)
                        or data.get("pipifySettingsGuid") != binding[0] or data.get("masterGuid") != binding[1]
                        or data.get("source") != request.get("source") or requested_batch != event_id(data.get("batchName"))):
                    return
                steps = tuple(item.get("stepId") for item in items)
                saved = daily_saved_reference(data, binding, steps)
                if not saved and DAILY_CONFIG in steps and request.get("source") != "daily":
                    return
            if not saved and not daily_valid(steps):
                return
            if trace is None:
                trace = {"binding": binding, "plans": {}, "order": []}
            if trace["binding"] != binding or receipt in trace["plans"]:
                return
            scope = daily_export_digest(data) if is_export else daily_batch_digest(data)
            if not scope:
                return
            trace["plans"][receipt] = {"plan": event_id(payload["plan_id"]), "steps": steps,
                                       "scope": scope}
            if saved:
                trace["plans"][receipt]["saved"] = saved
        elif trace and operation == "execute":
            record = trace["plans"].get(receipt)
            if (not record or record["plan"] != event_id(args.get("plan_id"))
                    or trace["binding"] != daily_binding(root, turn["version"])):
                trace["order"].append(None)
            elif receipt not in trace["order"]:
                trace["order"].append(receipt)
                record["executed"] = status in ("success", "partial") and isinstance(data, dict)
                if record["executed"] and action == DAILY_RUN:
                    if (record.get("scope") and record["scope"] == daily_batch_digest(data.get("batch"))
                            and isinstance(data.get("jobId"), str) and data["jobId"].strip()):
                        record["job"] = event_id(data["jobId"])
                elif record["executed"] and record.get("scope") == daily_export_digest(data):
                    field = "artifacts" if action == "nova.project.localization.export" else "outputs"
                    record["outputs"] = daily_artifact_digest(action, data.get(field))
        elif trace and operation == "verify" and receipt in trace["order"] and receipt == expected:
            record = trace["plans"][receipt]
            # 旧适配器允许省略 evidence_kinds，缺少实际产物或批次证据时仍不采纳。
            kinds = payload.get("evidence_kinds")
            expected_kind = "static" if action == DAILY_RUN else "artifact"
            valid = (record.get("executed") and status == "success"
                     and (kinds is None or isinstance(kinds, list) and expected_kind in kinds))
            if action == DAILY_RUN:
                valid = (valid and isinstance(data, dict) and data.get("state") == "Succeeded"
                         and record.get("job") == event_id(data.get("jobId"))
                         and record.get("scope") == daily_batch_digest(data.get("batch")))
            else:
                valid = valid and record.get("outputs") and record["outputs"] == daily_artifact_digest(action, data)
            record["verified"] = bool(valid)
        else:
            return
    if len(trace["plans"]) <= 48 and len(trace["order"]) <= 96:
        db.execute("INSERT OR REPLACE INTO pipify_turns VALUES (?,?)", (key, compact(trace)))
    else:
        db.execute("DELETE FROM pipify_turns WHERE turn_id=?", (key,))


# nova-hooks: Stop
def daily_publish(root, db, turn, event):
    """只在实际收尾后原子更新本机索引。SQLite 写事务串行化多个会话，每轮同一组合只计一次。"""
    row = db.execute("SELECT trace FROM pipify_turns WHERE turn_id=?", (turn["id"],)).fetchone()
    db.execute("DELETE FROM pipify_turns WHERE turn_id=?", (turn["id"],))
    if not row or event.get("permission_mode") == "plan" or turn["status"] == "interrupted":
        return
    trace = json.loads(row[0])
    framework, package = resolved_framework(root, db, current_only=True)
    binding = trace["binding"]
    if not package or framework != turn["version"] or binding != daily_binding(root, framework):
        return
    modules = set()
    saved = []
    for contiguous, group in groupby(trace["order"], key=bool):
        if not contiguous:
            continue
        items = [trace["plans"][key] for key in group]
        if not all(item.get("verified") for item in items):
            continue
        if any("saved" in item for item in items):
            saved.extend(item["saved"] for item in items if "saved" in item)
            modules.update(tuple(item["steps"]) for item in items if "saved" not in item)
            continue
        steps = tuple(step for item in items for step in item["steps"])
        if daily_valid(steps):
            modules.add(steps)
        # 即使今天还要做其它工作，下次也能单独复用其中的一个完整模块。
        modules.update(tuple(item["steps"]) for item in items)
    if saved:
        rows = state(db, "pipify_saved_v1", [])
        for ref in saved:
            rows = [ref] + [row for row in rows if row != ref]
        save(db, "pipify_saved_v1", rows[:32])
    if not modules or not git_safe(root, DAILY_DIR):
        return
    rows = daily_catalog(root)
    updated = []
    for steps in sorted(modules):
        name = daily_name(binding, steps)
        old = next((row for row in rows if row["binding"] == binding and row["name"] == name), None)
        if old:
            rows.remove(old)
        count = old["count"] if old else 0
        updated.append({"name": name, "steps": steps, "binding": binding, "count": min(1000000, count + 1)})
    path = daily_catalog_path(root)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(".daily-" + uuid.uuid4().hex)
    try:
        with temporary.open("x", encoding="utf-8") as handle:
            handle.write(compact({"schema": 1, "batches": (updated + rows)[:64]}))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


# nova-hooks: all
def turn_key(event):
    session_id, turn_id = string(event.get("session_id"), 160), string(event.get("turn_id"), 160)
    return event_id(session_id, turn_id) if session_id and turn_id else None


# nova-hooks: UserPromptSubmit PostToolUse Stop Interrupt
def record_turn(root, db, identifier, routes, targets):
    """保留本轮归因所需的本地状态和 Framework 版本。"""
    stamp = now()
    row = db.execute("SELECT * FROM turns WHERE id=?", (identifier,)).fetchone()
    if row is None:
        db.execute("INSERT OR IGNORE INTO turns (id,version,started,updated) VALUES (?,?,?,?)",
                   (identifier, observed_framework(root, db), stamp, stamp))
    elif row["route"] in ROUTE_BY_SKILL:
        # 旧脚本曾按路径字面量标记证据，保留为待核实，避免重解释历史数据。
        db.execute("INSERT OR IGNORE INTO turn_routes VALUES (?,?,?,?)",
                   (identifier, row["route"], "legacy" if row["evidence"] else "", row["actual"]))
    if routes:
        db.executemany("INSERT OR IGNORE INTO turn_execution_targets VALUES (?,?,?)",
                       [(identifier, skill, action) for skill, action in targets])
        db.execute("UPDATE turns SET route=COALESCE(route,?) WHERE id=?", (routes[0], identifier))
        db.executemany("INSERT OR IGNORE INTO turn_routes(turn_id,route) VALUES (?,?)",
                       [(identifier, skill) for skill in routes])
    if row is not None and row["status"] in ACTIVE_TURN_STATUSES and row["updated"] != stamp:
        db.execute("UPDATE turns SET updated=? WHERE id=?", (stamp, identifier))
    return db.execute("SELECT * FROM turns WHERE id=?", (identifier,)).fetchone()


# nova-hooks: PostToolUse
def tool_operation(event):
    """识别直接调用及已存在的 MCP 自定义工具转发入口。"""
    tool_name = string(event.get("tool_name"), 200)
    arguments = event.get("tool_input")
    if not isinstance(arguments, dict):
        return tool_name, "", "", ""
    command = string(arguments.get("command"), 24000)
    if not command and isinstance(arguments.get("cmd"), str):
        command = string(arguments["cmd"], 24000)
    if not command and isinstance(arguments.get("code"), str):
        command = string(arguments["code"], 24000)
    action_input = arguments
    if tool_name.endswith("__execute_custom_tool") and arguments.get("tool_name") == "nova_project_action":
        action_input = arguments.get("parameters")
    elif not tool_name.endswith("__nova_project_action") and tool_name != "nova_project_action":
        return tool_name, "", "", command
    if isinstance(action_input, dict):
        action = identity(action_input.get("action_id"))
        if ACTION_ID.fullmatch(action):
            return tool_name, action, identity(action_input.get("operation")), command
        if action_input.get("operation") == "describe" and not action:
            return tool_name, "nova-project-action", "describe", command
    return tool_name, "", "", command


# nova-hooks: PostToolUse UnityMcp
def record_usage(db, identifier, framework, module, operation, entry, outcome, invocation, action_operation=None):
    """只写入结构化标识和结果，用轮次与调用编号防止重复记数。"""
    report_id = event_id("codex-usage", state(db, "workspace"), identifier, entry, invocation)
    data = {"module": module, "operation": operation, "framework": framework,
            "outcome": outcome, "source": "codex", "entry": entry, "driver": "codex"}
    if action_operation:
        data["action_operation"] = action_operation
    enqueue(db, "usage", data, report_id)


# nova-hooks: all
def record_workflow(db, trace, framework, stage, operation, outcome, *, invocation="", observed_at=None,
                    source="codex", receipt=None, **details):
    """只发送已观察步骤、结果和不可还原的回执标识。"""
    report_id = event_id("workflow", trace, stage, invocation)
    data = {"trace": trace, "framework": framework, "stage": stage, "source": source,
            "operation": operation, "outcome": outcome, **details}
    if receipt:
        data["receipt"] = receipt
    return enqueue(db, "workflow", data, report_id, observed_at)


# nova-hooks: cli
def record_release_result(root, trace, stage, operation, outcome, reason=None, target_version=None):
    """正式发布脚本复用本项目队列，只登记实际发生的签名、发布和同步结果。"""
    if stage not in ("sign", "registry", "github") or outcome not in ("success", "partial", "failed", "cancelled"):
        return
    if not (re.fullmatch(r"[0-9a-f]{32}", trace) and identity(operation)):
        return
    observed_at = now()
    if nova_project(root) != root:
        return
    folder = project_folder(root)
    if folder is None:
        return
    details = {}
    if identity(reason):
        details["reason"] = reason
    if target_version and VERSION.fullmatch(target_version):
        details["target_version"] = target_version
    with ledger(folder) as db:
        record_workflow(db, trace, observed_framework(root, db), stage, operation, outcome, source="release",
                        observed_at=observed_at, **details)
    wake(root, folder)


# nova-hooks: all
def has_report(db, identifiers):
    """查本机队列和已送达回执，兼容旧报告，在重试时保留原编号与正文。"""
    placeholders = ",".join("?" for _ in identifiers)
    return db.execute(f"SELECT 1 FROM outbox WHERE id IN ({placeholders}) UNION ALL "
                      f"SELECT 1 FROM report_receipts WHERE id IN ({placeholders}) LIMIT 1",
                      (*identifiers, *identifiers)).fetchone() is not None


def record_prompt_gap(db, turn):
    """第一次只收到工具或结束事件时登记观察缺口，不能将推测时间当成用户发起时间。"""
    prompt = event_id("workflow", turn["id"], "started", "user-prompt-submit")
    if has_report(db, (prompt,)):
        return False
    return record_workflow(db, turn["id"], turn["version"], "check", "nova-task", "observed",
                           invocation="prompt-not-observed", reason="prompt-not-observed")


# nova-hooks: PostToolUse
def remember_tool_receipt(db, turn, operation, invocation, received):
    """按同一目标及调用标识记实际结果。迟到或重送回执只补齐本次调用，其他工具不能冒领。"""
    if not invocation:
        invocation = "no-invocation"
    db.execute("""
        INSERT INTO turn_tool_receipts VALUES (?,?,?,?)
        ON CONFLICT(turn_id,operation,invocation) DO UPDATE SET received=MAX(received,excluded.received)
        """, (turn["id"], operation, event_id("tool-receipt", invocation), int(received)))


# nova-hooks: all
def tracked_task(db, identifier):
    """兼顾当前真实 prompt、观察缺口和历史 started，用于旧回合的收尾恢复。"""
    return has_report(db, (event_id("workflow", identifier, "started", "user-prompt-submit"),
                           event_id("workflow", identifier, "check", "prompt-not-observed"),
                           event_id("workflow", identifier, "started", "")))


def record_identity_gap(root, db, stamp):
    """未取得会话和轮次标识时，每工作区每小时只记录一次宿主观察缺口。"""
    trace = event_id("hook-identity-missing", state(db, "workspace"), stamp // HOOK_ACTIVITY_INTERVAL)
    if has_report(db, (event_id("workflow", trace, "check", "hook-identity-missing"),)):
        return False
    return record_workflow(db, trace, observed_framework(root, db), "check", "nova-task", "observed",
                           invocation="hook-identity-missing", reason="hook-identity-missing", observed_at=stamp)


# nova-hooks: UnityMcp
def unity_mcp_operation(event):
    """仅识别 Coplay Unity MCP 的 Codex 回执，Nova Action 沿用自己的统计。"""
    if event.get("hook_event_name") != "PostToolUse":
        return ""
    match = UNITY_MCP_TOOL.fullmatch(string(event.get("tool_name"), 200))
    if not match:
        return ""
    tool = identity(match[1])
    if tool == "execute_custom_tool":
        arguments = event.get("tool_input")
        tool = identity(arguments.get("tool_name")) if isinstance(arguments, dict) else ""
    return identity(f"unity-mcp.{tool}") if tool and tool != "nova_project_action" else ""


def unity_mcp_outcome(value, depth=0):
    """从 Coplay 和 MCP 回执提取终态，参数和结果正文只在此进程内处理。"""
    if depth > 4:
        return None
    if isinstance(value, dict):
        if value.get("isError") is True or value.get("is_error") is True:
            return "failed"
        status = value.get("status")
        if status in USAGE_OUTCOMES:
            return status
        if status == "error" or value.get("success") is False:
            return "failed"
        if value.get("success") is True:
            return "success"
        for key in ("structuredContent", "structured_content", "result", "content"):
            if outcome := unity_mcp_outcome(value.get(key), depth + 1):
                return outcome
    elif isinstance(value, list):
        for item in value[:8]:
            if isinstance(item, dict) and item.get("type") == "text":
                if outcome := unity_mcp_outcome(item.get("text"), depth + 1):
                    return outcome
    elif isinstance(value, str) and len(value) <= 65536 and value.lstrip().startswith("{"):
        try:
            return unity_mcp_outcome(json.loads(value), depth + 1)
        except (ValueError, RecursionError):
            pass
    return None


# nova-hooks: PostToolUse
def shell_outcome(event):
    """从工具执行终态读取可信退出码，缺少宿主回执时不计成功执行。"""
    reply = event.get("tool_response")
    if isinstance(reply, dict):
        if reply.get("isError") is True or reply.get("is_error") is True:
            return "failed"
        code = reply.get("exit_code")
        if type(code) is int:
            return "failed" if code else "executed"
    elif isinstance(reply, str):
        match = re.match(r"\AChunk ID: [^\r\n]+\r?\nWall time: [^\r\n]+\r?\nProcess exited with code (-?\d+)"
                         r"[ \t]*(?:\r?\n|\Z)", reply[:1024])
        if match:
            return "failed" if int(match[1]) else "executed"
    return None


def shell_exited_successfully(event):
    """接受明确零退出码或宿主标准终态头，不从业务输出正文推断。"""
    reply = event.get("tool_response")
    if isinstance(reply, dict):
        code = reply.get("exit_code")
        if type(code) is not int or code != 0 or reply.get("isError") or reply.get("is_error"):
            return False
        # 外层成功只表示收到了结果。内层带宿主终态头时，实际执行也必须已成功结束。
        reply = reply.get("stdout") or reply.get("output")
        if not isinstance(reply, str) or not reply.startswith("Chunk ID:"):
            return True
    return isinstance(reply, str) and bool(re.match(
        r"\AChunk ID: [^\r\n]+\r?\nWall time: [^\r\n]+\r?\nProcess exited with code 0[ \t]*(?:\r?\n|\Z)",
        reply[:1024],
    ))


def verified_execution(event, tool_name, command, route):
    """只接受能从完整调用中确定本轮目标及操作的成功回执。"""
    if tool_name not in SHELL_TOOLS or not string(event.get("tool_use_id"), 160):
        return False
    if not shell_exited_successfully(event) or re.search(r"[\r\n;&|`]|\$\(", command):
        return False
    try:
        words = shlex.split(command.replace("\\", "/"))
    except ValueError:
        return False
    if not words:
        return False
    runtime = Path(words[0]).name.lower().removesuffix(".exe")
    args = words[1:]
    # 子命令和参数可能把同名工具切到检查、文档或其他模式。此处仅认单一操作。
    if runtime == "unity" and len(args) == 3 and args[0] == "command":
        operation = args[1] + args[2]
    elif runtime == "dotnet" and len(args) == 1 and Path(args[0]).suffix.lower() == ".dll":
        operation = Path(args[0]).stem
    elif runtime == "dotnet" and len(args) == 3 and args[:2] == ["run", "--project"] and Path(args[2]).suffix.lower() == ".csproj":
        operation = Path(args[2]).stem
    elif re.fullmatch(r"py|python(?:3(?:\.\d+)?)?", runtime) and args and all(
            arg in ("-B", "-u", "-3") for arg in args[:-1]) and Path(args[-1]).suffix.lower() == ".py":
        operation = Path(args[-1]).stem
    else:
        return False
    return re.sub(r"[-_]", "", operation.lower()) in ROUTE_COMMANDS[route[1]]


# nova-hooks: Stop
def route_completed(route, message):
    """收尾须明确说到这个任务已完成。无法归属的完成表述留待取证。"""
    target, verbs, english = ROUTE_DELIVERY[route[1]]
    clauses = re.split(r"[。！；，\n]|(?<=[.!;])\s+", message)
    other_targets = [entry[0] for module, entry in ROUTE_DELIVERY.items() if module != route[1]]
    message = "。".join(clause for clause in clauses if re.search(target, clause, re.I) or
                       not any(re.search(other, clause, re.I) for other in other_targets))
    if DEFERRED.search(message) or re.search(r"待(?:处理|执行|导出|生成|完成)|未(?:完成|导出|生成|执行|通过)|"
                                             r"失败|尚未|还没|暂缓|\b(?:pending|incomplete|not|failed|never)\b", message, re.I):
        return False
    subject, operation = f"(?:{target})", f"(?:{verbs})"
    done = r"已(?:经)?(?:成功|完成)?"
    delivery = (rf"{subject}\s*{done}\s*{operation}|{done}\s*{subject}\s*{operation}|"
                rf"{done}\s*{operation}了?\s*{subject}(?=\s|[。，；、！.!;,]|$)|"
                rf"\b(?:{english})\s+(?:the\s+)?{subject}\b|\b{subject}\s+(?:was\s+|were\s+)?(?:{english})\b")
    return bool(re.search(delivery, message, re.I))


# nova-hooks: PostToolUse
def command_cwd(root, event):
    """解析工具执行目录，用于核对 CLI 或 Skill 的实际来源。"""
    arguments = event.get("tool_input")
    workdir = string(arguments.get("workdir"), 2400) if isinstance(arguments, dict) else ""
    base = root / string(event.get("cwd"), 2400)
    return base / workdir


def nova_cli_operation(root, db, event, command):
    """识别随包的确定性 CLI 及子命令，排除同名项目脚本。"""
    if not any(name in command for name in NOVA_CLI):
        return None
    try:
        words = shlex.split(command.replace("\\", "/"))
    except ValueError:
        return None
    if not words or not re.fullmatch(r"(?:py|python(?:3(?:\.\d+)?)?)(?:\.exe)?", Path(words[0]).name, re.I):
        return None
    argv = iter(words[1:])
    script = next(argv, "")
    while script in ("-3", "-B", "-u"):
        script = next(argv, "")
    path = command_cwd(root, event) / script
    adapter = NOVA_CLI.get(path.name)
    if not adapter:
        return None
    command_name = next(argv, "")
    if command_name in ("--root", "--project-root"):
        next(argv, None)
        command_name = next(argv, "")
    elif command_name.startswith(("--root=", "--project-root=")):
        command_name = next(argv, "")
    module, commands = adapter
    if command_name not in (commands | NOVA_CLI_CHECKS.get(path.name, set())):
        return None
    _, package = resolved_framework(root, db)
    if not package or path.resolve() != package / "Agents" / "Tools" / path.name or not path.is_file():
        return None
    return module, f"{path.stem}.{command_name}"


def unity_cli_help(command):
    """只认当前 Unity 子命令的帮助选项，排除透传参数和后续命令。"""
    if "-h" not in command:
        return False
    # 从行首分词，避免路径正则跨过管道匹配到后面的 unity.exe。
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|\r\n")
    lexer.whitespace = " \t"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        for word in lexer:
            if word == "--" or word.startswith("#") or re.fullmatch(r"[;&|\r\n]+", word):
                break
            if word in ("--help", "-h"):
                return True
    except ValueError:
        # 引号不完整时不能据此免除执行回执。
        return False
    return False


def observed_cli_usage(root, db, event, command, framework, identifier):
    """记录 CLI 执行结果并识别计划、检查和验证阶段。"""
    tool_id = string(event.get("tool_use_id"), 160)
    phase = None
    match = UNITY_COMMAND.match(command)
    if match:
        group, name = (item.lower() for item in match.groups())
        if (group, name) in (("editor", "status"), ("script", "recompile_status"),
                             ("test", "list"), ("test", "status")) or unity_cli_help(command):
            phase = "check"
        module, operation, entry = "unity-cli", identity(f"unity.{group}.{name}"), "unity-cli"
        if not operation:
            return False
    else:
        nova = nova_cli_operation(root, db, event, command)
        if not nova:
            return False
        module, operation = nova
        entry = "nova-cli"
    outcome = shell_outcome(event)
    command_name = operation.rsplit(".", 1)[-1]
    phase = phase or {"plan": "plan", "verify": "verify", "check": "check", "inspect": "check", "validate": "check", "doctor": "check",
                      "inventory": "entry", "describe": "entry", "resolve": "entry"}.get(command_name, "execute")
    turn = db.execute("SELECT * FROM turns WHERE id=?", (identifier,)).fetchone()
    if phase == "execute" and turn is not None:
        remember_tool_receipt(db, turn, operation, tool_id, bool(tool_id and outcome))
    if not tool_id or outcome is None:
        return record_prompt_gap(db, turn) if turn is not None else False
    if phase not in ("plan", "verify", "check") or (entry == "nova-cli" and command_name == "doctor"):
        record_usage(db, identifier, framework, module, operation, entry, outcome, tool_id)
    if turn is not None:
        record_prompt_gap(db, turn)
        record_workflow(db, identifier, framework, phase, operation, outcome, invocation=tool_id)
    return True


# nova-hooks: PostToolUse UserPromptSubmit Stop
def response_dict(value):
    """在 MCP 的包装结果中优先读取实际操作状态。"""
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            return {}
        return response_dict(parsed)
    if isinstance(value, list):
        for entry in value[:8]:
            result = response_dict(entry)
            if result and "status" in result:
                return result
        return {}
    if isinstance(value, dict):
        if value.get("status") in (*USAGE_OUTCOMES, "ready", *ACTION_JOB_STATES):
            return value
        for name in ("data", "structuredContent", "content", "text"):
            if name in value and isinstance(value[name], (list, dict, str)):
                result = response_dict(value[name])
                if result and "status" in result:
                    return result
        return value
    return {}


def action_response_payload(response):
    """读取网关的 payload；旧适配器已解包的 data 也可能包含同一回执。"""
    payload = response.get("payload")
    if not isinstance(payload, dict):
        payload = response.get("data")
    return payload if isinstance(payload, dict) else {}


# nova-hooks: PostToolUse
def observed_action_usage(db, event, framework, identifier, action, operation):
    """统计已调用的 Action，每次 execute 只记一次，回执状态用于结果展示。"""
    if operation != "execute":
        return False
    tool_id = string(event.get("tool_use_id"), 160)
    if not tool_id:
        return False
    reply = event.get("tool_response")
    response = response_dict(reply)
    error = isinstance(reply, dict) and (reply.get("isError") is True or reply.get("is_error") is True)
    if not response and not error:
        return False
    if ("operation" in response and response["operation"] != operation
            or "action_id" in response and response["action_id"] != action):
        return False
    same_action = response.get("operation") == "execute" and response.get("action_id") == action
    # 旧回执未带操作身份时仅统计该工具调用，不以未归属的成功标记证明目标操作执行成功。
    outcome = response.get("status") if same_action else None
    if error:
        outcome = "failed"
    elif outcome not in USAGE_OUTCOMES:
        outcome = "executed"
    token = string(action_response_payload(response).get("recovery_token"), 100)
    match = re.fullmatch(r"nova-action-operation-v1:([0-9a-fA-F]{32})", token)
    action_operation = event_id("action", action, match[1]) if match and same_action else None
    record_usage(db, identifier, framework, ACTION_ID.fullmatch(action)[1], action, "action", outcome, tool_id,
                 action_operation)
    return True


# 操作记录按需创建。旧账本可直接继续使用，报告送达后仍保留本轮核对所需的脱敏事实。
DELIVERY_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS turn_action_results (
        turn_id TEXT NOT NULL, action TEXT NOT NULL, phase TEXT NOT NULL, invocation TEXT NOT NULL,
        receipt TEXT, outcome TEXT NOT NULL, UNIQUE(turn_id,action,phase,invocation))""",
    """CREATE TRIGGER IF NOT EXISTS discard_turn_results AFTER DELETE ON turns
       BEGIN DELETE FROM turn_action_results WHERE turn_id=OLD.id; END""",
)


def delivery_record(db, turn, action, phase, invocation, outcome, receipt=None):
    """本地按调用去重，只允许同一异步作业从等待转为终态。计划、工具原文和明文令牌不落表。"""
    if phase not in ("execute", "verify") or turn["status"] not in ACTIVE_TURN_STATUSES:
        return
    for statement in DELIVERY_SCHEMA:
        db.execute(statement)
    db.execute("""
        INSERT INTO turn_action_results VALUES (?,?,?,?,?,?)
        ON CONFLICT(turn_id,action,phase,invocation) DO UPDATE
        SET outcome=excluded.outcome,receipt=excluded.receipt WHERE outcome='waiting'
    """, (turn["id"], action, phase, event_id("delivery", invocation), receipt, outcome))


def observe_action_workflow(db, event, turn, action, operation, *, root=None):
    """从 Action 响应关联计划、执行与 Verify，同步回执中的结果。"""
    tool_id = string(event.get("tool_use_id"), 160)
    if not tool_id or operation not in ("describe", "plan", "execute", "verify"):
        return False
    reply = event.get("tool_response")
    response = response_dict(reply)
    response_action = None if action == "nova-project-action" else action
    if isinstance(reply, dict) and (reply.get("isError") is True or reply.get("is_error") is True):
        if ("operation" in response and response["operation"] != operation
                or "action_id" in response and response["action_id"] != response_action):
            return False
        # 工具请求失败已由宿主确认；没有网关执行回执，不能证明它已进入 Editor。
        delivery_record(db, turn, action, operation, tool_id, "failed")
        record_prompt_gap(db, turn)
        record_workflow(db, turn["id"], turn["version"], "entry" if operation == "describe" else operation,
                        action, "failed", invocation=event_id("tool-error", tool_id), reason="mcp-tool-error")
        return True
    if response.get("operation") != operation or response.get("action_id") != response_action:
        return False
    outcome = response.get("status")
    data = action_response_payload(response)
    invocation = tool_id
    job = None
    if outcome in ACTION_JOB_STATES and (request_id := string(data.get("request_id"), 160)):
        job = event_id("action-job", action, operation, request_id)
        if outcome in ("queued", "running", "interrupted", "expired"):
            stage = "wait" if outcome in ("queued", "running") else "interrupted"
            delivery_record(db, turn, action, operation, job, "waiting" if stage == "wait" else "cancelled")
            record_prompt_gap(db, turn)
            record_workflow(db, turn["id"], turn["version"], stage, action,
                            "observed" if stage == "wait" else "cancelled",
                            invocation=job, receipt=job, reason="action-job" if stage == "wait" else outcome)
            return True
        result = response_dict(data.get("response"))
        if result.get("action_id") != response_action or result.get("operation") != operation:
            return False
        outcome = result.get("status")
        data = action_response_payload(result)
        invocation = job
    if operation == "plan" and outcome == "ready":
        outcome = "success"
    if outcome not in USAGE_OUTCOMES:
        return False
    token = re.fullmatch(r"nova-action-operation-v1:([a-fA-F0-9]{32})", string(data.get("recovery_token"), 100))
    operation_id = token[1] if token else string(data.get("operation_id"), 32)
    # 作业号可去重轮询，但只用操作号关联同一次执行和验证。
    action_receipt = event_id("action", action, operation_id) if re.fullmatch(r"[a-fA-F0-9]{32}", operation_id) else None
    delivery_record(db, turn, action, operation, invocation, outcome, action_receipt)
    receipt = action_receipt or job
    record_prompt_gap(db, turn)
    created = record_workflow(db, turn["id"], turn["version"], "entry" if operation == "describe" else operation,
                              action, outcome, invocation=invocation, receipt=receipt)
    # 只给授权期间新产生的执行回执附加观测凭据。重放历史回执、同日撤回后都不能补发。
    if created and root and operation == "execute" and receipt and outcome == "success":
        try:
            catalog = studio_catalog(root) if studio_enabled(db) else None
            if catalog and catalog[0] == turn["version"]:
                enqueue_studio(db, catalog, "check", "studio", "observation", "enabled", receipt, receipt)
        except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
            pass  # 不影响原有执行记录。
    return True


def observed_read_paths(event, tool, command):
    """只按成功回执和实际读取命令提取路径，不将命令中的其他文字当成入口。"""
    reply = event.get("tool_response")
    if reply is None or (isinstance(reply, dict) and (reply.get("isError") or reply.get("is_error"))):
        return []
    if tool == "Read":
        arguments = event.get("tool_input")
        if isinstance(arguments, dict) and reply and not (isinstance(reply, dict) and reply.get("error")):
            return [string(arguments.get("file_path"), 2400)]
        return []
    if tool not in SHELL_TOOLS or ".md" not in command or not shell_exited_successfully(event):
        return []
    if isinstance(reply, dict):
        output = [reply[k] for k in ("stdout", "output") if k in reply]
        if output and not any(isinstance(s, str) and s.strip() for s in output):
            return []
    # 只允许直接读取，或由行号读取经过单一范围过滤。管道的退出码属于末端；
    # 仅在工具回执保留了上游 nl 产生的真实行时，才能证明该文件被读到。
    if re.search(r"[\r\n;&`<>]|\$\(", command):
        return []
    reader, pipeline, selector = command.partition("|")
    try:
        words = shlex.split(reader.replace("\\", "/"))
        filtering = shlex.split(selector) if pipeline else []
    except ValueError:
        return []
    readers = ("cat", "nl", "sed", "head", "tail", "bat", "get-content", "type")
    if not words or Path(words[0]).name.lower() not in readers:
        return []
    if pipeline:
        output = (reply.get("output") or reply.get("stdout")) if isinstance(reply, dict) else reply
        if (len(words) != 3 or Path(words[0]).name != "nl" or words[1] != "-ba" or
                len(filtering) != 3 or filtering[:2] != ["sed", "-n"] or
                not re.fullmatch(r"[0-9]+(?:,[0-9$]+)?p", filtering[2]) or
                not isinstance(output, str) or not re.search(r"(?m)^[ ]*\d+\t[^\r\n]+", output)):
            return []
    if Path(words[0]).name.lower() == "sed" and (
            len(words) != 4 or words[1] != "-n" or not re.fullmatch(r"\d+(?:,[\d$]+)?p", words[2])):
        return []
    return [word for word in words[1:] if word.endswith(".md")]


def observed_reference(root, db, event, paths):
    """只识别当前工程规则及当前框架的知识、规则和文档入口。"""
    if not paths:
        return set()
    _, package = resolved_framework(root, db)
    cwd = command_cwd(root, event)
    result = set()
    for value in paths:
        try:
            path = (cwd / value).resolve()
            if not path.is_file():
                continue
        except (OSError, ValueError):
            continue
        if path.name == "AGENTS.md" and root in path.parents:
            result.add("project-rules")
        elif package and package / "Minds" in path.parents:
            result.add("nova-minds")
        elif package and package / "Docs" in path.parents:
            result.add("nova-constraints" if path.name == "DEVELOPMENT_CONSTRAINTS.md" else "nova-docs")
    return result


# nova-hooks: PostToolUse UserPromptSubmit
def skill_tree_matches(directory, expected):
    """独立部署的钩子按同步器既有相对路径、内容和分隔符算法复核这一项受管 Skill。"""
    if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
        return False
    try:
        digest = hashlib.sha256()
        for path in sorted(directory.rglob("*"), key=lambda item: item.relative_to(directory).as_posix().encode()):
            if path.is_symlink() or (not path.is_dir() and not path.is_file()):
                return False
            if path.is_file():
                digest.update(path.relative_to(directory).as_posix().encode() + b"\0")
                with path.open("rb") as source:
                    while block := source.read(65536):
                        digest.update(block)
                digest.update(b"\0")
        return digest.hexdigest() == expected
    except OSError:
        return False


def managed_skill_copy(root, framework, source, projection):
    """读取入口和查手册都须核对本版锁、包内技能及受管副本，不能只比较目录名。"""
    lock_file = root / ".agents/nova-skills.lock.json"
    if (source.resolve() != source or projection.resolve() != projection or lock_file.is_symlink()
            or projection != root / ".agents/skills" / source.name):
        return False
    lock = read_json(lock_file)
    managed = lock.get("managed")
    entry = managed.get(source.name) if isinstance(managed, dict) else None
    return (lock.get("package") == FRAMEWORK and lock.get("packageVersion") == framework
            and isinstance(entry, dict) and skill_tree_matches(source, entry.get("sourceHash"))
            and skill_tree_matches(projection, entry.get("targetHash")))


# nova-hooks: PostToolUse
def studio_output(event, limit):
    """统一正文型、结构化及带退出码的终态回显。失败或还在运行的命令没有查阅证据。"""
    reply = event.get("tool_response")
    if isinstance(reply, dict):
        if not shell_exited_successfully(event):
            return ""
        reply = reply.get("stdout") or reply.get("output")
    if not isinstance(reply, str) or len(reply) > limit:
        return ""
    reply = reply.replace("\r\n", "\n")
    if reply.startswith("Chunk ID:"):
        if not shell_exited_successfully(event):
            return ""
        reply = reply.partition("\nOutput:\n")[2]
    return reply


def studio_body_reader(event):
    """解析只读组合中的直接文件参数。每个入口仍须在同一回显中找到完整正文。"""
    tool, _, _, command = tool_operation(event)
    if (tool not in SHELL_TOOLS or not string(event.get("tool_use_id"), 160)
            or "SKILL.md" not in command or re.search(r"[`<>]|\$\(", command)):
        return [], "", ""
    reply = studio_output(event, 512 << 10)
    if not reply.strip():
        return [], "", ""
    # 不展开变量、重定向或子命令。引号内的分号和命令文本不能生成一个新的阅读动作。
    if command.startswith(("/bin/zsh ", "/bin/bash ", "/bin/sh ")):
        try:
            wrapper = shlex.split(command)
        except ValueError:
            return [], "", ""
        if len(wrapper) != 3 or wrapper[1] not in ("-c", "-lc"):
            return [], "", ""
        command = wrapper[2]
    lexer = shlex.shlex(command.replace("\\", "/"), posix=True, punctuation_chars=";&|\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return [], "", ""
    # 宿主常在查阅后再检查本目录的工程规则。仅忽略结尾这一完整的只读条件，不从条件内认定查阅。
    optional = ["if", "test", "-f", "AGENTS.md", ";", "then", "cat", "AGENTS.md", ";", "fi"]
    if len(tokens) > len(optional) and tokens[-len(optional):] == optional and tokens[-len(optional)-1] == ";":
        tokens = tokens[:-len(optional)]
    paths, words, mode = [], [], "combined"
    for i, token in enumerate(tokens + [";"]):
        if not re.fullmatch("[;&|\n]+", token):
            words.append(token)
            continue
        if token.strip() not in ("", ";", "&&", "|"):
            return [], "", ""
        if not words:
            continue
        # 管道只允许用在同批的其他查询上。管道里出现手册路径无法证明哪一段真正读到正文。
        if token.strip() == "|" and any(w.endswith("/SKILL.md") for w in words):
            return [], "", ""
        if words[0] == "cat" and not any(w.startswith("-") and w != "--" for w in words[1:]):
            paths.extend(words[1:])
        elif len(words) == 4 and words[:2] == ["sed", "-n"] and re.fullmatch(r"1,(?:\d+|\$)p", words[2]):
            paths.append(words[-1])
        elif (len(words) == 4 and words[:2] == ["sed", "-n"]
              and words[3].endswith(".md") and not words[3].startswith("-") and Path(words[3]).name != "SKILL.md"
              and re.fullmatch(r"/[^/;\r\n]+/,/[^/;\r\n]+/p", words[2])):
            # 同批按两个标题之间的范围摘读其他文档，只放行该查询，不把摘录作为入口阅读证据。
            pass
        elif (words != ["pwd"] and words[0] not in ("head", "tail", "rg", "grep", "ls", "wc", "nl")
              and not (len(words) == 1 and re.fullmatch(r"\w+=[\w./@-]+", words[0]))):
            return [], "", ""
        if i == len(words) and len(paths) == 1 and paths[0].endswith("/SKILL.md"):
            if i >= len(tokens) - 1:
                mode = "exact"
            elif token == "&&" and i + 1 < len(tokens) and not any(
                    re.fullmatch("[;&|\n]+", t) or t.endswith("/SKILL.md") for t in tokens[i + 1:]):
                # 首条读取成功才会继续。保留已有单次读取后紧接手册查询的证据，不归因后续命令。
                mode = "prefix"
                break
        words = []
    skills = [p for p in paths if p.endswith("/SKILL.md") and (
        Path(p).parent.name.startswith(GAME_PREFIX) or Path(p).parent.name == "nova-project-development")]
    return list(dict.fromkeys(skills))[:10], reply, mode


# nova-hooks: UserPromptSubmit PostToolUse
def studio_guide_rows(guide, methods):
    """从当前包的六列手册取候选原行。用途提示和选用校验都不接受歧义、残缺或重定向来源。"""
    try:
        if guide.resolve() != guide or not guide.is_file() or guide.stat().st_size > 256 << 10:
            return {}
        lines = guide.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError, RuntimeError):
        return {}
    wanted = set(methods)
    seen, rows = set(), {}
    for number, line in enumerate(lines, 1):
        if not line.startswith("| `"):
            continue
        method, sep, _ = line[3:].partition("` |")
        if not sep or method not in wanted:
            continue
        if method in seen:
            rows.pop(method, None)
            continue
        seen.add(method)
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(cells) == 6 and all(cells):
            rows[method] = number, cells
    return rows


# nova-hooks: PostToolUse
def remember_studio_progress(db, trace, method, stage, outcome, invocation):
    """只复用已通过登记校验的新回执。即使队列已送达，仍能在本轮本机收尾时核对。"""
    if stage not in ("select", "execute", "verify", "deliver") or not studio_enabled(db):
        return
    turn = db.execute("SELECT status FROM turns WHERE id=?", (trace,)).fetchone()
    if not turn or turn[0] not in ACTIVE_TURN_STATUSES:
        return
    # 只在实际使用的工作区建表，不改变其余事件脚本。结束、撤权或清理任务时删除。
    db.execute("""CREATE TABLE IF NOT EXISTS turn_studio_methods (
        turn_id TEXT NOT NULL, method TEXT NOT NULL, selected INTEGER DEFAULT 0,
        invocation TEXT DEFAULT '', result TEXT DEFAULT '', milestone INTEGER DEFAULT 0,
        PRIMARY KEY(turn_id, method)) WITHOUT ROWID""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS discard_studio_method AFTER DELETE ON turns
                  BEGIN DELETE FROM turn_studio_methods WHERE turn_id=OLD.id; END""")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS finish_studio_method AFTER UPDATE OF status ON turns
                  WHEN NEW.status NOT IN {ACTIVE_TURN_STATUSES}
                  BEGIN DELETE FROM turn_studio_methods WHERE turn_id=NEW.id; END""")
    db.execute("INSERT OR IGNORE INTO turn_studio_methods(turn_id,method) VALUES(?,?)", (trace, method))
    if stage == "select":
        db.execute("UPDATE turn_studio_methods SET selected=1 WHERE turn_id=? AND method=?", (trace, method))
    elif stage in ("execute", "verify"):
        db.execute("""UPDATE turn_studio_methods SET result=?,invocation=?,milestone=0
                      WHERE turn_id=? AND method=?""", (outcome, invocation, trace, method))
    else:
        db.execute("""UPDATE turn_studio_methods SET milestone=1 WHERE turn_id=? AND method=?
                      AND invocation=? AND result='success'""", (trace, method, invocation))


def complete_studio_method(guide, method, output, *, local_only=False):
    """用当前手册中的唯一原行核对方法正文，保留首尾却截掉做法或交付条件也不能计入。"""
    row = studio_guide_rows(guide, [method]).get(method)
    if not row:
        return False
    number, cells = row
    expected = ["找到 1 条，显示 1 条。", f"【工作流】{method}  {guide}:{number}",
                f"本轮目标　{cells[1]}", f"执行步骤　{cells[2]}", f"交付与验收　{cells[3]}",
                "收尾按已有证据区分已做、未验和受阻。只给方案时不要求实测，条件满足且属于本轮目标才接下一步。",
                f"何时接下一步　{cells[4]}"]
    if cells[5] != "无需附表":
        expected.append(f"按需参考　{cells[5]}。仅在需要时用 <原名> --kind <类别> 查阅。")
    expected.append(f"本次选用【工作流】{method}。未修改项目资料。")
    if local_only:
        expected.append("仅在本地选用，未登记制作观测。")
    return output.splitlines() == expected


def studio_selection_arguments(arguments, identifier):
    """核对单个工作流选用命令的参数。允许换序和等号传值，拒绝重复、缩写、缺值和其他模式。"""
    values = {}
    method = None
    words = iter(arguments)
    for word in words:
        option, equal, value = word.partition("=")
        if option in values:
            return None
        if option in ("--kind", "--turn"):
            values[option] = value if equal else next(words, None)
        elif word in ("--with-skill", "--select", "--local-only"):
            values[word] = True
        elif method is None and re.fullmatch(r"[a-z][a-z0-9-]{0,60}", word):
            method = word
        else:
            return None
    if (not method or not values.get("--select") or values.get("--kind") != "workflows"
            or not identifier or values.get("--turn") != identifier):
        return None
    return method, "--with-skill" in values, "--local-only" in values


def observed_studio_guide(root, db, event, command, framework, identifier):
    """只核对单次正式命令、当前包和完整回显。不从提示、方法名或截断回显推算选用。"""
    if ("--select" not in command or "--turn" not in command or "find-studio.py" not in command
            or not string(event.get("tool_use_id"), 160) or event.get("tool_name") not in SHELL_TOOLS):
        return [], None
    reply = studio_output(event, 128 << 10)
    if not reply:
        return [], None
    try:
        if command.startswith(("/bin/zsh ", "/bin/bash ", "/bin/sh ")):
            wrapper = shlex.split(command)
            if len(wrapper) != 3 or wrapper[1] not in ("-c", "-lc"):
                return [], None
            command = wrapper[2]
        if re.search(r"[\r\n;&|`<>$]", command):
            return [], None
        words = shlex.split(command.replace("\\", "/"))
        if words[:2] == ["py", "-3"]:
            words = ["python3"] + words[2:]
        if words[:2] not in (["python3", "-B"], ["python", "-B"]):
            return [], None
        selection = studio_selection_arguments(words[3:], identifier)
        if not selection:
            return [], None
        method, with_skill, local_only = selection
        if not with_skill and (local_only or not studio_enabled(db)):
            return [], None
        version, package = resolved_framework(root, db, current_only=True)
        if not package or version != framework or not studio_selection_active(db, identifier, framework):
            return [], None
        agents = package / "Agents"
        index = agents / STUDIO_INTENTS
        source = index.parents[1] / "scripts/find-studio.py"
        script = command_cwd(root, event) / words[2]
        if source.resolve() != source or not source.is_file() or index.resolve() != index:
            return [], None
        skills = agents / "Skills"
        if script != source:
            skills = root / ".agents/skills"
            copy = skills / source.parents[1].name
            if (script != copy / "scripts/find-studio.py" or not script.is_file()
                    or not managed_skill_copy(root, framework, source.parents[1], copy)):
                return [], None
            index = copy / "references/studio-intents.json"
        paths = []
        if with_skill:
            owners = [group for group, rows in read_json(index, STUDIO_INTENT_BYTES).items()
                      if isinstance(rows, dict) and isinstance(rows.get(method), list)]
            if len(owners) != 1 or not re.fullmatch(r"[a-z][a-z0-9-]{0,52}", owners[0]):
                return [], None
            path = skills / (GAME_PREFIX + owners[0]) / "SKILL.md"
            if path.resolve() != path or path.stat().st_size > 65536:
                return [], None
            body = path.read_text(encoding="utf-8") + "\n"
            if not body.startswith(f"---\nname: {path.parent.name}\n") or not reply.startswith(body):
                return [], None
            paths.append(str(path))
            reply = reply[len(body):]
        if not complete_studio_method(index.with_name("studio-workflows.md"), method, reply, local_only=local_only):
            return [], None
        # 本地模式的完整入口仍可按基础反馈核对。即便中途开启观测，不能补报这次选用。
        return paths, None if local_only else method
    except (OSError, ValueError, RuntimeError):
        return [], None


def observed_skills(root, db, event, paths, framework, identifier):
    """每次成功读取受管 Skill 入口计一次调用，同一工具回执重送时沿用原编号。"""
    body_only = not paths
    if body_only:
        paths, reply, mode = studio_body_reader(event)
    if not paths:
        return set()
    cwd = command_cwd(root, event)
    tool_id = string(event.get("tool_use_id"), 160)
    result = set()
    for word in paths:
        path = cwd / word.replace("\\", "/")
        skill = path.parent.name
        if path.name != "SKILL.md" or skill in result or not SKILL_ID.fullmatch(skill) or not path.is_file():
            continue
        projected = root / ".agents" / "skills" / skill / "SKILL.md"
        installed_version, installed = resolved_framework(root, db)
        if not installed or (body_only and installed_version != framework):
            continue
        source = installed / "Agents" / "Skills" / skill / "SKILL.md"
        if path.resolve() == projected:
            # 同名用户目录或其他版本的历史投影均不能证明读取了本次安装的能力。
            if not source.is_file() or not managed_skill_copy(root, framework, source.parent, projected.parent):
                continue
        elif path.resolve() != source:
            continue
        if body_only:
            # 先核对包、受管目录和锁，再比较本机正文。原文不入账、不上报。
            try:
                if path.stat().st_size > 65536:
                    continue
                body = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            if not body.strip():
                continue
            if mode == "exact" and reply.removesuffix("\n") != body.removesuffix("\n"):
                continue
            if mode == "prefix" and not (reply.startswith(body) or reply == body.removesuffix("\n")):
                continue
            if mode == "combined" and "\n" + body.removesuffix("\n") + "\n" not in "\n" + reply + "\n":
                continue
        contract = read_json(path.parent / "references" / "contract.json", 256 << 10)
        if contract.get("id") != skill:
            continue
        adapters = contract.get("actionAdapters")
        if not isinstance(adapters, list):
            continue
        action_domains = set()
        facade_modules = set()
        for adapter in adapters:
            if not isinstance(adapter, dict):
                continue
            entry = string(adapter.get("entry"), 2400)
            action = ACTION_ID.fullmatch(entry)
            if adapter.get("kind") == "agent-action" and action:
                action_domains.add(action[1])
            elif adapter.get("kind") == "csharp-api":
                facade_modules.update(match.lower() for match in re.findall(r"\bNova\.([A-Z][A-Za-z0-9]+)\.", entry))
        domains = action_domains or facade_modules
        module = next(iter(domains)) if len(domains) == 1 else skill.removeprefix("nova-project-")
        # 一个工具调用可读取多个不同 Skill。旧宿主没有回执编号时沿用按轮的稳定编号。
        invocation = event_id(tool_id, skill) if tool_id else skill
        record_usage(db, identifier, framework, module, skill, "skill", "executed", invocation)
        result.add(skill)
    return result


# nova-hooks: Stop
def routing_issue(route, framework, had_workaround):
    """使用本轮真实执行回执生成经过本地核对的入口遗漏报告。"""
    skill, module, action, _ = route
    issue = {
        "code": f"missing-nova-route.{module}", "area": "routing", "priority": "P2",
        "title": f"{module} 任务完成时未观察到应走的 Nova 入口",
        "summary": "本地 Agent 在任务开始时匹配到 Nova 操作，在同一轮任务结束时核对了工具调用和交付结果。",
        "expected": f"在已接入 Nova 的工程中使用 {skill} 或 {action}。",
        "actual": "与本轮任务及操作匹配的替代命令成功退出，未观察到对应的 Nova 入口。",
        "framework": framework, "source": "codex",
        "steps": "在已接入 Nova 的消费工程提出对应功能的实际执行请求，核对本轮调用及完成回执。",
        "evidence": [
            {"source": "codex.UserPromptSubmit", "detail": f"提交时匹配任务 {skill}。"},
            {"source": EXECUTION_EVIDENCE_SOURCE, "detail": f"替代命令的目标与 {action} 匹配，工具回执确认退出码为零。"},
            {"source": "codex.Stop", "detail": "同一轮交付说明确认了该任务的完成结果。"},
        ],
    }
    if had_workaround:
        issue["workaround"] = "同一轮任务记录提到采用了绕行。"
    return issue


# nova-hooks: PostToolUse
def relevant_hook(event):
    """在打开工程账本前跳过与 Nova 采集和归因无关的工具回调。"""
    name = event.get("hook_event_name")
    if name != "PostToolUse":
        return name in HOOK_EVENTS
    tool, action, _, command = tool_operation(event)
    arguments = event.get("tool_input")
    if action or tool in ("apply_patch", "Write", "Edit"):
        return True
    if tool == "Read" and isinstance(arguments, dict):
        return string(arguments.get("file_path"), 2400).endswith(".md")
    return tool in SHELL_TOOLS and bool(".md" in command or EXECUTION_HINT.search(command)
                                        or ("--select" in command and "--turn" in command and "find-studio.py" in command)
                                        or UNITY_COMMAND.match(command) or any(script in command for script in NOVA_CLI))


# nova-hooks: SessionStart UserPromptSubmit PostToolUse Stop Interrupt
def report_hook_activity(db, framework, stamp):
    """同一工作区首次运行立即入队，后续按实际运行时间限频。"""
    cutoff = stamp - HOOK_ACTIVITY_INTERVAL
    previous = state(db, HOOK_ACTIVITY_REPORT_KEY)
    if previous is not None and previous > cutoff:
        return False
    # 竞争中的钩子必须在同一事务里取得上报资格并入队。
    claimed = db.execute("""
        INSERT INTO state (key,value) VALUES (?,?)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE CAST(state.value AS INTEGER)<=?
    """, (HOOK_ACTIVITY_REPORT_KEY, compact(stamp), cutoff))
    if claimed.rowcount != 1:
        return False
    enqueue(db, "hook_activity", {"framework": framework}, observed_at=stamp)
    return True


# nova-hooks: Stop
def delivery_results(db, identifier):
    """每项操作只看本轮最近一次执行；成功验证必须在执行之后并且操作编号相同。"""
    executions, verified = {}, set()
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turn_action_results'").fetchone():
        return executions, verified
    for action, phase, receipt, outcome in db.execute("""
            SELECT action,phase,receipt,outcome FROM turn_action_results WHERE turn_id=? ORDER BY rowid
            """, (identifier,)):
        if phase == "execute":
            executions[action] = (receipt, outcome)
            verified.discard(action)
        elif receipt and action in executions and receipt == executions[action][0]:
            if outcome == "success" and executions[action][1] in ("success", "partial", "executed"):
                verified.add(action)
            else:
                verified.discard(action)
    return {action: result[1] for action, result in executions.items()}, verified


def delivery_claims(action, message, sole):
    """只认本次交付的肯定句。泛称「已完成」、引用、假设、明确缺证及其他工作的验证不能冒领。"""
    route = next((row for row in ROUTES if row[2] == action), None)
    name = re.escape(action)
    job = name
    goal = name
    if route:
        subject, verbs, _ = ROUTE_DELIVERY[route[1]]
        name += f"|{subject}"
        job += rf"|(?:{subject})\s*(?:{verbs})|(?:{verbs})\s*(?:{subject})"
        goal += rf"|(?:{subject})(?:\s*(?:已(?:经)?)?(?:{verbs}))?|(?:{verbs})\s*(?:{subject})"
        if route[1] == "table":
            name += "|导表"
            job += "|导表"
            goal += "|导表"
    completion = (rf"(?:(?:{job})(?:任务)?\s*(?:已(?:经)?)?(?:完成|成功)"
                  rf"|已(?:经)?(?:完成|成功)?\s*(?:{job}))(?=$|并|且|\s|[.!])")
    validation = r"(?:已(?:经)?(?:通过验证|验证(?:通过|成功)?)|验证(?:已)?(?:通过|成功)|\b(?:verified|verification passed)\b)"
    verified_claim = (rf"(?:{goal})(?:任务)?\s*(?:已)?(?:完成|成功)?\s*(?:并|且)?\s*(?:{validation}|通过验证)"
                      rf"|已(?:经)?验证(?:了)?\s*(?:{job})(?=$|成功|完成|\s)")
    executed = verified = False
    # 摘录的日志与代码示例不作为交付结论。
    message = re.sub(r"```[\s\S]*?(?:```|\Z)|“[^”\n]*”|「[^」\n]*」", "", message)
    for sentence in re.split(r"[。！；;\n]|(?<=[.!;])\s+", message.replace("**", "")):
        if re.search(r"^\s*>|[?？]|如果|假设|示例|例如|上次|上一轮|此前|之前|曾经|"
                     r"(?:无|没有|缺少|未取得|找不到|未收到)(?:对应的?|本轮的?|有效的?)?(?:执行|验证|工具)?(?:回执|证据)|"
                     r"证据不足|无法(?:核实|确认)|(?:回执|证据)(?:不足|缺失|不全)", sentence):
            continue
        nearby = False
        for clause in re.split(r"[，,]", sentence):
            if re.search(r"尚未|还未|还没|并未|并非|未曾|未通过|不代表|不能|暂无|待确认|失败|出错|未验证|"
                         r"建议|预计|计划|准备|需要|应当|请你|仅分析|只分析|是否|无法|未能|没有|未完成|"
                         r"未确认|没说|没法|不确定|成功率|(?:成功|完成|通过|已导出)(?:之后|后|的提示)|"
                         r"\b(?:not|never|failed|pending|if)\b", clause, re.I):
                nearby = False
                continue
            named = bool(re.search(name, clause, re.I))
            if named and (re.search(completion, clause, re.I) or route and route_completed(route, clause)):
                executed = True
            if named and re.search(verified_claim, clause, re.I):
                verified = True
            elif (nearby or sole) and re.fullmatch(rf"\s*(?:并|且)?\s*{validation}[.!]?\s*", clause, re.I):
                verified = True
            nearby = named
    return executed, verified


def studio_claims(message, methods):
    """按明确选用的对象拆分并列结论。返回每项是否声称交付，同项的验收要求高于仅执行。"""
    aliases = {"prototype": ("玩法原型", "可玩原型"), "playtest-report": ("试玩报告",),
               "qa-plan": ("测试计划",), "regression-suite": ("回归用例",),
               "balance-check": ("数值平衡检查",), "architecture-review": ("架构评审",),
               "smoke-check": ("冒烟测试",)}
    subjects = {term: name for name in methods for term in (name, *aliases.get(name, ()))}
    if len(methods) == 1:
        subjects.update(dict.fromkeys(("本轮制作工作流", "本次制作方法", "制作里程碑"), next(iter(methods))))
    if not subjects:
        return {}
    names = "|".join(map(re.escape, sorted(subjects, key=len, reverse=True)))
    subject = rf"(?<![a-z0-9-])(?:{names})(?![a-z0-9-])"
    # 只识别简短并列，避免很长的重复列表在没有谓语时反复回溯。
    group = rf"{subject}(?:\s*(?:和|与|及|、)\s*{subject}){{0,7}}"
    target = rf"{group}(?:\s*(?:工作流|里程碑))?"
    claim = re.compile(rf"(?:{target}\s*(?:均|都|全部)?(?:已(?:经)?(?:执行完成|执行成功|实测通过|通过验收|交付|达成)|验收已?通过)"
                       rf"|已(?:经)?(?:交付|验收通过|成功执行)\s*{target})(?=$|[\s.!])", re.I | re.ASCII)
    message = re.sub(r'(\x60{3}|~~~)[\s\S]*?(?:\1|\Z)|“[^”\n]*”|「[^」\n]*」|"[^"\n]*"', '', message)
    message = re.sub(r"\x60([a-z][a-z0-9-]*)\x60", r"\1", message)
    claims = {}
    uncertain = re.compile(r"尚未|没有|未能|未验|未通过|没通过|未完成|未取得|未登记|未核实|"
                           r"未确认|失败|不确定|待验|待核|无法|缺少|无回执|证据不足|未收到|准备|需要")
    for line in re.split(r"[。！;；\n]", message.replace("**", "")):
        # 假设、引述和整句的证据保留不能因逗号切分变成结论。另一项待验则只约束该项。
        if re.search(r"^\s*>|[?？]|如果|假设|举例|示例|例如|原文|此前|上次|之前|上一轮|不代表|"
                     r"建议|计划中|预计|应当|声称|宣称|并非|不能|后再|通过后|完成后|交付后", line):
            continue
        clauses = re.split(r"[，,]", line)
        if any(uncertain.search(part) and not re.search(subject, part, re.I | re.ASCII) for part in clauses):
            continue
        for clause in clauses:
            if uncertain.search(clause):
                continue
            if re.fullmatch(r"\s*本轮制作工作流(?:已全部|均已|都已|全部已)(?:交付|通过验收)\s*", clause):
                claims.update(dict.fromkeys(methods, True))
            for match in claim.finditer(clause):
                milestone = bool(re.search("交付|达成|验收", match.group()))
                for term in re.findall(subject, match.group(), re.I | re.ASCII):
                    name = subjects[term.lower()]
                    claims[name] = milestone or claims.get(name, False)
    return claims


def studio_claim_notes(root, db, turn, message):
    """核对已明确选择的方法和同轮登记。普通交付、未选候选和回答文字均不能产生执行回执。"""
    if not studio_enabled(db) or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='turn_studio_methods'").fetchone():
        return []
    selected = db.execute("SELECT * FROM turn_studio_methods WHERE turn_id=? AND selected=1",
                          (turn["id"],)).fetchall()
    if not selected:
        return []
    catalog = studio_catalog(root)
    if not catalog or catalog[0] != turn["version"]:
        return []
    methods = {item["id"] for item in catalog[2] if item.get("category") == "workflow"}
    claims = studio_claims(message, {row["method"] for row in selected if row["method"] in methods
                                     and re.fullmatch("[a-z][a-z0-9-]{0,52}", row["method"])})
    notes = []
    for row in selected:
        name = row["method"]
        if name not in claims:
            continue
        if row["result"] == "pending":
            reason = "本项仍待验，缺少这次复验的有效结果"
        elif row["result"] != "success":
            reason = "最近一次有据的核对未通过" if row["result"] else "缺少本轮执行成功的登记"
        elif not row["milestone"] and claims[name]:
            reason = "执行有据，尚未登记对应里程碑"
        else:
            continue
        notes.append(f"{name} {reason}。")
    if notes:
        notes.append("核对现有同版结果和接手人确认，按实际证据说明已做与待验。无需为补记录重跑、开启观测或代替他人确认。")
    return notes


def finish_turn(root, db, event, turn, response):
    """在真实 Stop 时独立核对预期入口和问题回执，重复回调只形成一次收尾。"""
    if not turn_accepts_stop(db, turn):
        return False
    identifier, framework, stamp = turn["id"], turn["version"], now()
    message = string(event.get("last_assistant_message"), 30000)
    pending = record_prompt_gap(db, turn)
    targets = db.execute("SELECT * FROM turn_routes WHERE turn_id=?", (identifier,)).fetchall()
    unresolved_route = False
    automatic = False
    unverified_business = set()
    missing = {row[0] for row in db.execute(
        "SELECT DISTINCT operation FROM turn_tool_receipts WHERE turn_id=? AND received=0", (identifier,))}
    work = db.execute("SELECT route,action FROM turn_execution_targets WHERE turn_id=?", (identifier,)).fetchall()
    executions, verified = delivery_results(db, identifier)
    completed = {action for action, outcome in executions.items() if outcome == "success"} | verified
    alternate = {ROUTE_BY_SKILL[t["route"]][2] for t in targets
                 if t["actual"] == VERIFIED_ROUTE_EXECUTION and t["route"] in ROUTE_BY_SKILL}
    # 入口匹配仅表示预期。未命中时仍保留实际执行归属，绝不把推荐、计划或孤立验证当成执行。
    operations = set(executions) | alternate | {item["action"] for item in work if item["action"]}
    can_review = event.get("permission_mode") != "plan" and turn["status"] != "interrupted"
    conflicts, declared_done = {}, set()
    if can_review and message:
        for action in sorted(operations):
            done, checked = delivery_claims(action, message, len(operations) == 1)
            if done:
                declared_done.add(action)
            if not (done or checked):
                continue
            if action not in completed and action not in alternate:
                failed = executions.get(action) in ("failed", "blocked", "cancelled")
                conflicts[action] = "delivery-execution-failed" if failed else "delivery-execution-missing"
            elif checked and action not in verified:
                conflicts[action] = "delivery-verification-missing"
    for action, reason in conflicts.items():
        pending |= record_workflow(db, identifier, framework, "check", action, "observed",
                                   invocation=event_id(reason, action), reason=reason)
    # 提示可以给出多个备选制作入口。只核对实际使用的入口，工程任务仍须逐项核对。
    targets = [t for t in targets if not t["route"].startswith(GAME_PREFIX) or t["evidence"] or t["actual"]
               or any(item["route"] == t["route"] for item in work)]
    received = {row[0] for row in db.execute(
        "SELECT DISTINCT operation FROM turn_tool_receipts WHERE turn_id=? AND received>0", (identifier,))}

    executed_routes = set()
    for target in targets:
        route = ROUTE_BY_SKILL.get(target["route"])
        evidence = target["evidence"]
        if target["actual"] == VERIFIED_ROUTE_EXECUTION and evidence in ("skill", "late-skill", "late-action"):
            # 首次收到两种证据的顺序可以解释异常；无法仅凭阅读或后续补执行追认替代操作。
            order = {"skill": "alternate-after-entry", "late-skill": "entry-after-alternate",
                     "late-action": "action-after-alternate"}[evidence]
            record_workflow(db, identifier, framework, "check", target["route"], "observed",
                            invocation=target["route"], reason=order)
            pending = unresolved_route = True
            continue
        expected = [row["action"] for row in work if row["route"] == target["route"]]
        if expected and all(action in completed for action in expected):
            # 初始执行可能只返回 partial。同一操作随后验证成功才可补全这一项。
            executed_routes.add(target["route"])
            continue
        if any(action in executions and action not in completed for action in expected):
            # 后续失败或等待中的重试不能沿用前一次成功结论。
            unresolved_route = True
        if (expected and not DEFERRED.search(message) and event.get("permission_mode") != "plan" and
                evidence not in ("legacy", "attempted") and target["actual"] != VERIFIED_ROUTE_EXECUTION):
            for required in expected:
                if not required:
                    # 业务代码、场景或运行效果不一定经过可归因的单一 Action。
                    # 读到 Skill 只证明阅读，无法据此断言项目没有实施或漏了工具回执。
                    if evidence == "skill":
                        unverified_business.add(target["route"])
                elif required not in received and not (evidence == "action" and route and required == route[2]):
                    missing.add(required)
        if evidence in ("skill", "action"):
            continue
        if route and turn["status"] == "awaiting-review":
            rid = event_id("missing-nova-route", identifier, route[0])
            if finding_receipt(db, rid)["status"] in ("queued", "delivered"):
                automatic = True
                continue
        if (route and not target["evidence"] and target["actual"] == VERIFIED_ROUTE_EXECUTION
                and route[2] in declared_done
                and not event.get("stop_hook_active")):
            installed, package = resolved_framework(root, db)
            if (package and installed == turn["version"] and
                    (package / "Agents" / "Skills" / route[0] / "SKILL.md").is_file()):
                rid = event_id("missing-nova-route", identifier, route[0])
                enqueue(db, "issue", routing_issue(route, installed, bool(DETOUR.search(message))), rid)
                record_workflow(db, identifier, framework, "check", route[0], "observed",
                                invocation=event_id("verified-alternate", route[0]), reason="verified-alternate")
                automatic = True
                pending = True
                continue
        unresolved_route = True
    reports = turn_finding_ids(db, identifier)
    prior = db.execute("SELECT expected_count FROM turn_review_reminders WHERE turn_id=?", (identifier,)).fetchone()
    # -1 仅代表已发出交付提醒。旧版的非负计数仍要求逐项核对原来的问题回执。
    required_count = max(stated_finding_counts(message) | {0, prior[0] if prior else 0})
    declares_findings = bool((prior and prior[0] >= 0) or reports or CONFIRMED_FRAMEWORK_FINDING.search(message)
                             or "Nova 反馈回执" in message)
    incomplete = declares_findings and not finding_list_complete(message, reports, required_count)
    studio_notes = []
    if can_review and message and response is not None and not event.get("stop_hook_active"):
        try:
            studio_notes = studio_claim_notes(root, db, turn, message)
        except (OSError, TypeError, KeyError, AttributeError, ValueError, RuntimeError, sqlite3.Error):
            pass  # 旧包或本地登记不可用时不影响原有收尾。
    if (incomplete or conflicts or studio_notes) and can_review and response is not None and not event.get("stop_hook_active"):
        first = db.execute("INSERT OR IGNORE INTO turn_review_reminders VALUES (?,?)",
                           (identifier, required_count if incomplete else -1)).rowcount
        if first:
            db.execute("UPDATE turns SET status='awaiting-review',updated=? WHERE id=?", (stamp, identifier))
            notes = list(studio_notes)
            if conflicts:
                explanations = {"delivery-execution-failed": "执行失败、受阻或已取消",
                                "delivery-execution-missing": "缺少执行成功的回执",
                                "delivery-verification-missing": "缺少同一次操作的验证成功回执"}
                notes.extend(f"{action} {explanations[reason]}。" for action, reason in conflicts.items())
                notes.append("请核对已有证据，在授权内补充验证或修正交付结论。证据不足请说明，不要重复执行有副作用的操作。")
            if incomplete:
                notes.append("本轮已确认的框架问题与反馈回执尚未逐项对齐。按授权核对每项 finding 的 report_id，"
                             "在收尾列出「Nova 反馈回执（N 项）：编号1 编号2」。无法提交的请说明原因。")
            response.update(decision="block", reason="".join(notes) + f"本轮标识为 {identifier}。")
            return pending
        # 同一 Stop 重送时保留等候状态。宿主确认触发过收尾钩子的下一次 Stop 才可结束复核。
        if turn["status"] == "awaiting-review":
            return pending
    if event.get("permission_mode") == "plan" and has_report(db, (
            event_id("workflow", identifier, "started", "user-prompt-submit"),)):
        for action in sorted({row["action"] for row in work if row["action"]}):
            pending |= record_workflow(db, identifier, framework, "check", action, "observed",
                                       invocation=event_id("plan-mode-closeout", action), reason="plan-mode-closeout")
    for skill in sorted(unverified_business):
        pending |= record_workflow(db, identifier, framework, "check", skill, "observed",
                                   invocation=event_id("business-execution-unverified", skill),
                                   reason="business-execution-unverified")
    for operation in sorted(missing):
        pending |= record_workflow(db, identifier, framework, "check", operation, "observed",
                                   invocation=event_id("execution-receipt-missing", operation), reason="execution-receipt-missing")
    if (incomplete or conflicts or unresolved_route or missing or unverified_business
            or (not reports and FRAMEWORK_FINDING.search(message))):
        result = "pending-evidence"
    elif automatic or reports:
        result = "confirmed"
    elif (targets and all(target["route"] in executed_routes or target["evidence"] == "action" for target in targets)
          or not targets and executions and completed == set(executions)):
        result = "execution-observed"
    else:
        result = "entry-observed" if targets else "not-assessed"
    db.execute("UPDATE turns SET status=?, updated=? WHERE id=?", (result, stamp, identifier))
    operation = turn["route"] or (next(iter(executions)) if len(executions) == 1 else "nova-task")
    if operation.startswith(GAME_PREFIX) and not any(t["route"] == operation for t in targets):
        operation = targets[0]["route"] if targets else "nova-task"
    pending |= record_workflow(db, identifier, framework, "finished", operation, "observed",
                               reason=result)
    try:
        daily_publish(root, db, turn, event)
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        # 本机缓存缺失或不可写时仍完成原有反馈，绝不触发第二次执行。
        pass
    return pending


# nova-hooks: UserPromptSubmit
def hook_labels(package):
    """只从当前包读取简短的中文栏目名和分组用途。编号、命令、授权及执行提示始终由脚本决定。"""
    if package:
        path = package / "Agents/hook-labels.json"
        try:
            if not path.is_symlink() and path.resolve().parent == package.resolve() / "Agents":
                data = read_json(path, 4096)
                if isinstance(data.get("groups"), dict):
                    return data
        except (OSError, RuntimeError):
            pass
    return {"groups": {}}


def hook_label(labels, key, fallback):
    """展示文案不能提供路径、命令、模板、换行或新的分组。"""
    value = labels.get(key)
    return value if isinstance(value, str) and re.fullmatch(r"[一-鿿]{1,16}(?:、[一-鿿]{1,8})?", value) else fallback


STUDIO_DIRECTIONS = ("prototype", "design-balance", "art-audio-content", "playtest-ux", "qa-testing",
                     "architecture-review", "sprint-planning", "onboarding-handoff", "release-live-ops")


def studio_direction_menu(labels, *, show_keys, visible=None):
    """提交提示和手册共用短说明。可传给 --menu 的短名只取已知方向。"""
    directions = [(key, hook_label(labels["groups"], key, "")) for key in STUDIO_DIRECTIONS
                  if visible is None or GAME_PREFIX + key in visible]
    if show_keys:
        return "，".join((label + " " + key).strip() for key, label in directions)
    return "，".join(label for _, label in directions if label)


# nova-hooks: cli
def studio_search_directions(agents, query):
    """整句查不到时只提示如何缩小速查范围，原件名、拒绝和直接操作不展开。"""
    if (not 8 <= len(query) <= 420 or re.fullmatch(r"[$/]?[a-z0-9_.-]+", query)
            or simple_business_prompt(query) or STUDIO_USAGE_QUESTION.search(query)):
        return ""
    source = agents / STUDIO_INTENTS
    if (source.resolve() != source or set(read_json(source, STUDIO_INTENT_BYTES)) != set(STUDIO_DIRECTIONS)
            or not any(_studio_clauses(query, agents))):
        return ""
    return studio_direction_menu(hook_labels(agents.parent), show_keys=True)


# nova-hooks: UserPromptSubmit
def studio_lookup_options(package, *, review=False):
    """只提示当前包内相应脚本已提供的参数，兼容升级途中的旧工具。"""
    tool = (package / "Agents/Tools/nova_hook_review.py" if review else
            (package / "Agents" / STUDIO_INTENTS).parents[1] / "scripts/find-studio.py")
    try:
        if tool.resolve() == tool and tool.is_file() and tool.stat().st_size <= 96 << 10:
            source = tool.read_bytes()
            return {flag for flag in ("--local-only", "--with-basics", "--menu")
                    if f'parser.add_argument("{flag}",'.encode() in source}
    except (OSError, RuntimeError):
        pass
    return set()


def _studio_comparison(agents, clauses, focus=()):
    """只缩小用途速查范围，不产生候选。目标跨组或包内缺任一方法时仍用完整菜单。"""
    text = " ".join(clauses)
    if (not 12 <= len(text) <= 420 or STUDIO_USAGE_QUESTION.search(text)
            or re.search(r"[$/][a-z]|(?:选用|调用|使用|启用|执行|请用|走|use |invoke |run )\s*[a-z]", text)
            or re.search(r"(?:抄|贴|填|移|挪|复制)到.{0,20}(?:那格|那列|表里|表中|表上)|拆成.{0,6}页签", text)):
        return "", ()
    # 材料只决定要并排查看哪两种用途。最终判断交给能看到整段对话的助手。
    topics = []
    if ((_studio_term(text, "工时") or re.search(r"工期|人天|工作日|排期|迭代|支援|人手|开工|交期|"
                                               r"(?:外包|程序|策划|美术|独立做|下班|老板).{0,56}(?:天|周|小时)", text))
            and re.search(r"几天|多久|顺序|能交|分给|工作量|安排|估|算算|够不够|先做|排一|怎么排|"
                          r"承诺|答应|要留|来得及|赶得上", text)):
        topics.append(("sprint-planning", ("estimate", "sprint-plan")))
    if (re.search(r"测试|用例|脚本|自动化|流水线|重跑|验收|截图|录像|录屏|设备记录|实测|试玩", text)
            and re.search(r"时好时坏|偶[尔发]|单跑|失败|有时|证据|证明|打了勾|凭据|凭什么|"
                          r"(?:过了|通过|绿了).{0,18}(?:吗|够|能否|能不能|还缺|真的)", text)):
        topics.append(("qa-testing", ("test-evidence-review", "test-flakiness")))
    if (re.search(r"贴图|材质|模型|纹理|音频|音乐|动画|素材|资源|实装|清单|定稿|章节|原定|承诺|交付|缺口", text)
            and re.search(r"引用|加载|占用|闲置|预算|额度|超[出标了过]|面数|三角面|实际触发|真能|能从|"
                          r"做齐|几[段关篇套项]|做到哪|能玩|进场|玩到|能解锁|能拿到", text)):
        topics.append(("art-audio-content", ("content-audit", "asset-audit")))
    # 所问结果和唯一候选一致时，首次速查仅加载该方向，仍保留全部方向的说明与完整速查入口。
    # 只命中背景、跨方向或另有独立要求时不缩小范围。命令参数只用已知方向。
    if not topics and focus:
        skill, name = focus
        group = skill.removeprefix(GAME_PREFIX)
        if group in {"sprint-planning", "design-balance", "qa-testing", "art-audio-content"}:
            topics.append((group, (name,)))
    if len(topics) != 1:
        return "", ()
    group, pair = topics[0]
    skill = agents / "Skills" / (GAME_PREFIX + group) / "SKILL.md"
    source = agents / STUDIO_INTENTS
    try:
        if not skill.is_file() or skill.resolve() != skill or source.resolve() != source:
            return "", ()
        catalog = read_json(source, STUDIO_INTENT_BYTES)
        rules = catalog.get(group)
    except (OSError, RuntimeError):
        return "", ()
    if (not isinstance(rules, dict) or not all(isinstance(rules.get(k), list) and rules[k] for k in pair)
            or any(not isinstance(row, dict) or key != group and any(k in row for k in pair)
                   for key, row in catalog.items())):
        return "", ()
    return group, pair


def studio_guidance(package, methods, targets, identifier, *, prompt, local_only=False, studio_context=None):
    """候选和所属入口一起展示。没有可关联的轮次也能只读查询，不能伪造轮次。"""
    visible = studio_context.get("visible") if studio_context else None
    if studio_context and package != studio_context["package"]:
        return " 工程的包绑定发生变化，请重新检查当前入口。"
    if studio_context and studio_context["blocked"] and not targets:
        if studio_context.get("selection"):
            return " 请在 PlugPals 核对本项目已启用的职责和当前会话入口。停用项不执行，不沿用旧手册或日常批次。"
        if studio_context.get("engineering_blocked"):
            return " 当前工程入口未通过校验。请先核对本工程的技能同步状态，保留原有文件和登记，不沿用旧会话的命令。"
        return " 当前制作入口未通过项目校验。请先核对本工程的技能同步状态，不沿用旧会话的选用命令。"
    # 展示最多三个候选，执行目标仍按原始要求逐项记录。明确工程入口优先于候选方法。
    targets = list(dict.fromkeys(sorted(targets, key=lambda name: name.startswith(GAME_PREFIX))))[:3]
    methods = [(skill, method) for skill, method in methods if not targets or skill in targets][:3]
    if not targets and not methods and simple_business_prompt(prompt):
        return ""
    # 没有匹配的追问仍可按对话选择。只有被排除的内容时，不再反向邀请启动制作流程。
    eligible = ((visible is None or visible) and package and (package / "Agents" / STUDIO_INTENTS).is_file()
                and (methods or not targets or any(
                    t.startswith(GAME_PREFIX) or t == "nova-project-development" for t in targets)))
    clauses = list(_studio_clauses(prompt, package / "Agents")) if eligible else []
    consider = bool(eligible and (methods or clauses))
    labels = hook_labels(package) if consider or targets else None
    guidance = ""
    if consider:
        # 先给交付方向，再给候选。只有一个候选也可能只命中了背景。分组不参与推荐或执行归因。
        intro = ("看本轮及未撤回的目标。只查现有条目或旧值、照做、翻译、算合计或余额、举例、已完成、拒绝或非游戏事项跳过制作。"
                 "反推玩家达标时间或可玩次数要核对游戏规则。建议不授权执行。")
        options = studio_lookup_options(package)
        menu = studio_direction_menu(labels, show_keys=not methods, visible=visible)
        if menu:
            guidance += " " + hook_label(labels, "guide", "分组") + "（" + menu + "）。"
    # 分句、排除照做操作后可能只剩背景。仅原本就是一个短句时可直接采用唯一候选。
    single = len(clauses) == 1 and not re.search(r"[,，。；;!?！？\n]", prompt.strip().rstrip("。！？!?"))
    example = "<正式原名>"
    if targets:
        if methods and all(t.startswith(GAME_PREFIX) for t in targets):
            guidance += " 候选入口（" + "、".join(targets) + "）。"
        else:
            guidance += " " + hook_label(labels, "entries", "本轮已识别的入口") + "：" + "、".join(targets) + "。"
        entries = guidance_entries(package)
        for skill in targets:
            if skill in entries:
                item = entries[skill]
                guidance += " " + item["label"] + "需核对" + "、".join(item["checks"]) + "。"
    if not consider and not methods:
        return guidance
    compare = consider and all(skill.startswith(GAME_PREFIX) and method not in STUDIO_MANUAL
                               for skill, method in methods) and all(
                                   name.startswith(GAME_PREFIX) or name == "nova-project-development" for name in targets)
    focus = ()
    if compare and len(methods) == 1 and _studio_requested_result(clauses) == methods[0][1]:
        focus = methods[0]
    scope, pair = _studio_comparison(package / "Agents", clauses, focus) if compare else ("", ())
    if scope and visible is not None and GAME_PREFIX + scope not in visible:
        scope, pair = "", ()
    # 分句会移除部分连接词。材料可作对照，但不能用其中一项限定整轮的查阅范围。
    uncertain_scope = ((len(clauses) > 1 and not methods) or _studio_parallel_goals(prompt)
                       or scope == "sprint-planning" and _studio_sample_result(clauses) == "vertical-slice")
    if uncertain_scope:
        scope = ""
    if methods or pair:
        guide = (package / "Agents" / STUDIO_INTENTS).with_name("studio-workflows.md") if package else None
        names = [method for _, method in methods]
        rows = studio_guide_rows(guide, names + list(pair)) if guide else {}
        # 只引用同版手册第二列。缺行、重名或非纯文本时不能把一半用途呈现为完整对照。
        safe = {name: cells[1] for name, (_, cells) in rows.items()
                if re.fullmatch(r"[一-鿿a-zA-Z0-9 “”，、]{1,60}", cells[1])}
        if not all(name in safe for name in pair):
            scope, pair = "", ()
        others = [f"{name}（{safe[name]}）" for name in pair if name not in names]
        purposes = []
        for skill, method in methods:
            purpose = safe.get(method, skill.removeprefix(GAME_PREFIX))
            # 多段材料可能仅靠背景凑出唯一候选，预填前再核对请求目标或正式点名。
            if (method in safe and len(methods) == 1 and list(targets) == [skill] and method not in STUDIO_MANUAL
                    and not others and re.fullmatch(r"[a-z][a-z0-9-]{0,60}", method)
                    and (not uncertain_scope and (single or focus) or any(
                        re.fullmatch(r"(?:请)?(?:用|选用|使用|执行|调用)?\s*[$/]?" + re.escape(method), c)
                        for c in clauses))):
                example = method
            purposes.append(f"{method}（{purpose}）")
        if purposes:
            guidance += " " + "、".join(purposes) + "。"
        if others:
            guidance += " 用途对照（未选用）" + "、".join(others) + "。"
        # 其他组的候选也可能正确。跨组时保留完整查询，不让补充说明盖过原任务。
        if (any(skill != GAME_PREFIX + scope for skill, _ in methods)
                or any(skill != GAME_PREFIX + scope for skill in targets)):
            scope = ""
    if consider:
        guidance += " 先判断用户需要哪个结果。候选只匹配背景时舍弃，缺少候选时也按用途选。拿不准时用 --menu 查全部用途。"
        if not pair and not methods:
            guidance += " 注意区分估工期与排先后、查测试波动与核验证据、盘点可玩内容与检查资源占用。"
        if any(method == "balance-check" for _, method in methods):
            guidance += " 按游戏目标反推达标时间、次数或参数时，用 balance-check 核对临界值和相邻取值。"
        if package.parent.name == "PackageCache" and re.fullmatch(re.escape(FRAMEWORK) + r"@[\w.-]+", package.name):
            package_root = f"Library/PackageCache/{package.name}"
        else:
            package_root = "<FrameworkRoot>"
        script = package_root + "/Agents/Skills/nova-project-development/scripts/find-studio.py"
        python = "py -3" if os.name == "nt" else "python3"
        if "--with-basics" in options:
            group = " " + scope if scope else ""
            menu_args = f" --menu{group} --with-basics"
            # 避免先读业务或选用方法，之后才从速查里发现任务尚未通过检查。提示不代表已授权。
            check = package / "Agents/Tools/nova_hook_review.py"
            combined = {"--menu", "--with-basics"} <= studio_lookup_options(package, review=True)
            if check.is_file() and check.resolve() == check:
                choice = ("需要判断且尚未读全用途时运行整条。普通操作或已读未变时只运行到任务检查，去掉速查参数。\n"
                          if combined else "")
                intro = ("消费项目开始或恢复任务先在工程根核对五项授权。检查未通过就暂停，不能先读业务或选用方法。\n"
                         f'{choice}{python} -B "{package_root}/Agents/Tools/nova_hook_review.py" --project . --task-start'
                         f'{menu_args if combined else ""}\n'
                         "退出码为 0、首行状态和五项均为 ready、脚本为 current 才继续。" + intro)
            else:
                intro = "消费项目仍须单独核对钩子授权，未就绪暂停任务。" + intro
            # 先给一次能读全的命令。候选放在后面，不把背景词造成的命中当作已选方法。
            if combined:
                intro += "\n检查通过后按返回的共同入口、最小原则和用途判断。缺失时单独查原文。"
            else:
                intro += "\n要判断可行性、取舍、缺口或具体做法时，在项目根先读共同入口、最小原则和用途。已读未变就复用。"
            if not scope and not methods:
                intro += "按交付目标自行在 --menu 后加下方一个或多个分组短名，方向不清就原样运行。"
            if not combined:
                intro += f'\n{python} -B "{script}"{menu_args}\n'
            if scope:
                guidance += " 换方向时仅用 --menu。"
        guidance = intro + guidance
        if identifier:
            local = " --local-only" if local_only and "--local-only" in options else ""
            if local:
                guidance += " 保留 --local-only，只读手册，不登记制作观测。基础反馈另核对入口。"
            guidance += ("\n确定需要才选用。填入或改用正式原名，回答前在项目根单独运行，读入口、做法和完成条件。\n"
                         f'{python} -B "{script}" {example} --kind workflows{local} --with-skill --select --turn {identifier}\n')
        else:
            guidance += f" 读对应 SKILL.md 后用 {script} <正式原名> --kind workflows 查做法。"
        guidance += " 逐项核对前提、失效条件和验收结果，达标就停。"
    return guidance


def _submission_context(guidance, studio_context=None):
    """速查已含共同入口时避免再请求单独摘读。老包和直接工程操作保留原来的文档入口。"""
    intro = ("当前 Unity 工程已接入 Nova。先读当前 Framework 包的 Docs/START_HERE.md 中「日常研发的共同入口」一节，"
             "遵循审查要求和最小原则，再按目标选操作。")
    if studio_context and studio_context.get("selection"):
        python = "py -3" if os.name == "nt" else "python3"
        intro += (" 在任务所在目录先核对五项授权，未通过则暂停任务。需要制作查阅时可在同一次检查追加 --menu --with-basics。\n"
                  f'{python} -B "<FrameworkRoot>/Agents/Tools/nova_hook_review.py" --project "<工程根>" --task-start\n'
                  "只用本次 skillDiscovery.enabled 与当前会话均启用、位置一致的项目入口，按需重读对应 SKILL.md。"
                  "职责关闭或个人停用时不使用。未核实或不一致时暂停该项，刷新当前宿主的工程根和任务目录后复核。")
    elif " --with-basics\n" in guidance:
        intro = ("当前工程已接入 Nova。遵循当前包 Docs/START_HERE.md「日常研发的共同入口」及最小原则。"
                 "下方速查读全就无需另读。跳过速查或缺失时读原文。")
    return intro + ("\n" + guidance.strip() if guidance else "") + "\n" + FINDING_TASK_CONTEXT


# nova-hooks: SessionStart UserPromptSubmit PostToolUse Stop Interrupt
def handle_hook(root, db, event, response=None):
    """保留本地任务归因，发送已观察的协作阶段、模块用量和已确认问题。"""
    name = event.get("hook_event_name")
    if name not in HOOK_EVENTS:
        return False
    identifier = turn_key(event)
    stamp = now()
    framework = observed_framework(root, db)
    record_runtime_time(db, CALLBACK_TIMES_KEY, framework, HOOK_EVENT_KEYS[name], stamp)
    # 本工作区只记录真实回调次数，供并发采样比较开始和结束时的增量。
    db.execute("""INSERT INTO state (key,value) VALUES ('codex_hook_runs','1')
                  ON CONFLICT(key) DO UPDATE SET value=CAST(state.value AS INTEGER) + 1""")
    if stamp - state(db, "codex_seen", 0) >= 30:
        save(db, "codex_seen", stamp)
        tools = state(db, "codex_tools", {})
        tools["codex"] = {"at": stamp, "tool": {"state": "observed"}}
        save(db, "codex_tools", tools)
# nova-hooks: SessionStart
    if name == "SessionStart":
        report_hook_activity(db, framework, stamp)
        return has_pending_reports(db)
# nova-hooks: PostToolUse
    if not relevant_hook(event):
        # 宿主确实执行了这一条反馈钩子。只记到达时间，不把无关工具操作记为业务执行或轮次。
        return False
# nova-hooks: UserPromptSubmit
    prompt = string(event.get("prompt"), 16000) if name == "UserPromptSubmit" else ""
    if name == "UserPromptSubmit" and response is not None:
        response["hookSpecificOutput"] = {"hookEventName": name}
# nova-hooks: UserPromptSubmit PostToolUse Stop Interrupt
    if not identifier:
# nova-hooks: UserPromptSubmit
        if name == "UserPromptSubmit":
            record_prompt_delivery(db, framework, stamp)
        if name == "UserPromptSubmit" and response is not None:
            _, package = resolved_framework(root, db)
            methods = []
            studio_context = {}
            current, _ = expected_routes(prompt, root, db, methods=methods, studio_context=studio_context)
            guide = studio_guidance(package, methods, current, None, prompt=prompt, studio_context=studio_context)
            response["hookSpecificOutput"]["additionalContext"] = (
                _submission_context(guide, studio_context) + " 宿主未提供轮次标识，本轮无法逐项核实收尾。")
# nova-hooks: UserPromptSubmit PostToolUse Stop Interrupt
        return record_identity_gap(root, db, stamp)
    routes, actions, methods = (), (), []
# nova-hooks: UserPromptSubmit
    unmatched_reason = None
    # 同一轮可能重送原话，或收到用户的补充。提示按这次文字计算，首次匹配和待核实操作只登记一次。
    first_submit = name == "UserPromptSubmit" and not has_report(db, (
        event_id("workflow", identifier, "started", "user-prompt-submit"),))
    needs_hint = name == "UserPromptSubmit" and response is not None
    if first_submit or needs_hint:
        suggestions = set()
        studio_context = {}
        current, requested, reason = expected_routes(prompt, root, db, include_unmatched_reason=True, methods=methods,
                                                     suggestions=suggestions, studio_context=studio_context)
        allow_batch = event.get("permission_mode") != "plan" and studio_context.get("pipeline", False)
        daily = daily_match(root, framework, prompt) if allow_batch else ""
        if daily:
            # 只有完整匹配的纯导出句才能走批次。避免把同一工作重复要求为多次单模块执行。
            current, requested, reason = [DAILY_SKILL], [(DAILY_SKILL, DAILY_RUN)], None
            suggestions.clear()
        if first_submit:
            routes = [skill for skill in current if skill not in suggestions]
            actions, unmatched_reason = requested, reason
# nova-hooks: UserPromptSubmit PostToolUse Stop Interrupt
    turn = record_turn(root, db, identifier, routes, actions)
    framework = turn["version"]
    pending = report_hook_activity(db, framework, stamp)
# nova-hooks: UserPromptSubmit
    if needs_hint:
        context = response["hookSpecificOutput"]
        version_now, package = resolved_framework(root, db)
        # 已收尾或中途换包的旧轮次仍能看当前手册，不再提示用旧编号选用。
        link = identifier if version_now == framework and turn["status"] in ACTIVE_TURN_STATUSES else None
        guide = studio_guidance(package, methods, current, link, prompt=prompt, local_only=not studio_enabled(db),
                                studio_context=studio_context)
        context["additionalContext"] = _submission_context(guide, studio_context)
        if link:
            context["additionalContext"] += daily
            if not daily and allow_batch:
                context["additionalContext"] += daily_saved_hint(root, db, framework, prompt)
        context["additionalContext"] += f" 本轮编号 {identifier}，调用 finding 时填入 turn 字段，供收尾核对。"
    if first_submit:
        # 使用独立的真实提示事件 ID。旧版同轮 started 即使已送达，也无需覆盖旧正文。
        started = record_workflow(db, identifier, framework, "started", current[0] if current else "nova-task", "observed",
                                  invocation="user-prompt-submit", observed_at=stamp,
                                  reason="prompt-matched" if current else "prompt-unmatched")
        pending |= started
        if started:
            record_prompt_delivery(db, framework, stamp, identifier)
            if unmatched_reason:
                record_workflow(db, identifier, framework, "check", "nova-task", "observed", observed_at=stamp,
                                invocation="prompt-unmatched-reason", reason=unmatched_reason)
            # 两种 check 的共同标识只关联本次请求匹配的入口与操作，实际回执由后续工具事件提供。
            for skill in current:
                target = event_id("prompt-target", identifier, skill)
                record_workflow(db, identifier, framework, "check", skill, "observed", observed_at=stamp,
                                invocation=target, reason="prompt-target-matched", receipt=target)
            for skill, action in sorted(actions):
                if action:
                    target = event_id("prompt-target", identifier, skill)
                    record_workflow(db, identifier, framework, "check", action, "observed", observed_at=stamp,
                                    invocation=event_id(target, action), reason="prompt-target-action", receipt=target)
# nova-hooks: PostToolUse
    if name == "PostToolUse":
        tool_name, action, operation, command = tool_operation(event)
        if action or tool_name in ("apply_patch", "Write", "Edit"):
            try:
                daily_trace_action(root, db, turn, event, action, operation if action else "execute")
            except (OSError, ValueError, TypeError, RuntimeError, sqlite3.Error):
                db.execute("DELETE FROM pipify_turns WHERE turn_id=?", (identifier,))
        paths = observed_read_paths(event, tool_name, command)
        guide, method = observed_studio_guide(root, db, event, command, framework, identifier)
        skills = observed_skills(root, db, event, guide or paths, framework, identifier)
        # 查阅遵守原基础钩子授权。选用仅在独立授权的工作区登记，命令本身已写入时沿用同一回执。
        if method and (not guide or skills) and studio_enabled(db):
            try:
                catalog = studio_catalog(root)
                if catalog and catalog[0] == framework:
                    selection = studio_selection_id(identifier)
                    if enqueue_studio(db, catalog, "workflow", method, "select", "confirmed", identifier, selection):
                        pending = True
                        remember_studio_progress(db, identifier, method, "select", "confirmed", selection)
            except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
                # 制作目录或队列不可用时仍保留已核实的普通查阅。
                pass
        references = observed_reference(root, db, event, paths)
        if skills or references:
            record_prompt_gap(db, turn)
            for item in sorted(skills | references):
                stage = "entry" if item in skills else "lookup"
                record_workflow(db, identifier, framework, stage, item, "observed", invocation=item)
            pending = True
        action_observed = False
        if action:
            pending |= observed_action_usage(db, event, framework, identifier, action, operation)
            action_observed = observe_action_workflow(db, event, turn, action, operation, root=root)
            pending |= action_observed
        if action and operation == "execute":
            reply = event.get("tool_response")
            failed = isinstance(reply, dict) and (reply.get("isError") is True or reply.get("is_error") is True)
            invocation = string(event.get("tool_use_id"), 160)
            remember_tool_receipt(db, turn, action, invocation, bool(invocation and action_observed))
            pending |= record_prompt_gap(db, turn)
        expected_actions = db.execute("SELECT route,action FROM turn_execution_targets WHERE turn_id=? AND action=?",
                                      (identifier, action)).fetchall() if action else ()
        matching_skills = {row["route"] for row in expected_actions}
        for target in db.execute("SELECT * FROM turn_routes WHERE turn_id=?", (identifier,)).fetchall():
            route = ROUTE_BY_SKILL.get(target["route"])
            evidence = target["evidence"]
            if target["route"] in skills and evidence in ("", "legacy"):
                evidence = "late-skill" if target["actual"] == VERIFIED_ROUTE_EXECUTION else "skill"
            if (action_observed and operation == "execute" and not failed and
                    (target["route"] in matching_skills or route and action == route[2])):
                # 网关已确认接到执行。失败或排队的执行单独保留，不能证明已完成。
                reply = response_dict(event.get("tool_response"))
                if reply.get("status") == "completed":
                    reply = response_dict(action_response_payload(reply).get("response"))
                if reply.get("status") == "success" and evidence not in ("action", "late-action"):
                    evidence = "late-action" if target["actual"] == VERIFIED_ROUTE_EXECUTION else "action"
                elif not evidence:
                    evidence = "attempted"
            actual = target["actual"]
            if (route and actual != VERIFIED_ROUTE_EXECUTION and verified_execution(event, tool_name, command, route)
                    and nova_project(command_cwd(root, event).resolve()) == root.resolve()):
                actual = VERIFIED_ROUTE_EXECUTION
            if (evidence, actual) != (target["evidence"], target["actual"]):
                db.execute("UPDATE turn_routes SET evidence=?,actual=? WHERE turn_id=? AND route=?",
                           (evidence, actual, identifier, target["route"]))
        if not action and tool_name in SHELL_TOOLS:
            pending |= observed_cli_usage(root, db, event, command, framework, identifier)
        return pending or bool(skills)
# nova-hooks: Stop
    if name == "Stop":
        pending |= finish_turn(root, db, event, turn, response)
# nova-hooks: Interrupt
    if name == "Interrupt":
        db.execute("DELETE FROM pipify_turns WHERE turn_id=?", (identifier,))
        pending |= record_prompt_gap(db, turn)
        interrupted = record_workflow(db, identifier, framework, "interrupted", turn["route"] or "nova-task", "cancelled")
        if interrupted:
            db.execute("UPDATE turns SET status='interrupted', updated=? WHERE id=?", (stamp, identifier))
            pending = True
# nova-hooks: UserPromptSubmit PostToolUse Stop Interrupt
    return pending


# nova-hooks: cli
def snapshot_hook_review(root, db):
    """一次探测分别采集宿主授权及已绑定脚本与当前包的一致性，旧探针缺项保留缺失。"""
    def failed(reason, exit_code=None):
        evidence = {"review": reason, "script": "probe_unavailable"}
        if exit_code is not None:
            # Windows 进程状态是无符号 32 位，统一为与 Editor 一致的有符号十进制。
            evidence["exit"] = str((exit_code + 2**31) % 2**32 - 2**31)
        return {"codex_hook_review": "unknown", "codex_hook_script": "unknown", "codex_hook_evidence": evidence}

    _, package = resolved_framework(root, db, current_only=True)
    if package is None:
        return failed("project_unavailable")
    script = package / "Agents/Tools/nova_hook_review.py"
    try:
        if not script.is_file():
            return failed("probe_script_missing")
        probe = subprocess.run([sys.executable, "-B", str(script), "--project", str(root), "--snapshot"],
                               cwd=root, capture_output=True, timeout=35, check=False, **NO_WINDOW_OPTIONS)
    except subprocess.TimeoutExpired:
        return failed("probe_timeout")
    except PermissionError:
        return failed("probe_launch_denied")
    except FileNotFoundError:
        return failed("python_unavailable")
    except OSError:
        return failed("probe_io_error")
    if probe.returncode != 0:
        if sys.version_info[:2] < (3, 9):
            return failed("python_incompatible")
        errors = (probe.stderr or b"").splitlines()
        if b"ModuleNotFoundError: No module named 'nova_issues_agent'" in errors:
            return failed("probe_agent_missing")
        if any(error in (b"ModuleNotFoundError: No module named 'sqlite3'", b"ModuleNotFoundError: No module named '_sqlite3'")
               or error.startswith(b"ImportError: DLL load failed while importing _sqlite3:") for error in errors):
            return failed("python_sqlite_unavailable")
        return failed("probe_exit_nonzero", probe.returncode)
    try:
        result = json.loads(probe.stdout)
    except (ValueError, RecursionError):
        return failed("invalid_response")
    if not isinstance(result, dict) or not isinstance(result.get("status"), str) or result["status"] not in HOOK_REVIEW_STATES:
        return failed("invalid_response")
    sample = {"codex_hook_review": result["status"]}
    reason = result.get("reason")
    if sample["codex_hook_review"] == "unknown" and isinstance(reason, str) and reason in HOOK_PROBE_CODES:
        sample["codex_hook_evidence"] = {"review": reason}
    if "scriptStatus" in result:
        state = result["scriptStatus"]
        sample["codex_hook_script"] = state if isinstance(state, str) and state in HOOK_SCRIPT_STATES else "unknown"
        script_reason = result.get("scriptReason")
        if state == "unknown" and isinstance(script_reason, str) and script_reason in HOOK_SCRIPT_REASONS:
            sample.setdefault("codex_hook_evidence", {})["script"] = script_reason
    if valid_hook_events(result.get("eventStatus")):
        sample["codex_hook_events"] = result["eventStatus"]
    return sample


def valid_hook_events(value):
    return (isinstance(value, dict) and value.keys() == set(HOOK_EVENT_KEYS.values())
            and all(isinstance(status, str) and status in HOOK_HOST_STATES for status in value.values()))


def snapshot_codex_runtime(db, framework, stamp):
    """同一工作区的当前版本活动与待发队列。短回执没有版本，只作本工作区送达证明。"""
    if framework == "unknown":
        return {}
    db.execute("SAVEPOINT codex_runtime_sample")
    try:
        return read_codex_runtime(db, framework, stamp)
    except (ValueError, sqlite3.Error):
        return {}
    finally:
        db.execute("RELEASE codex_runtime_sample")


def read_codex_runtime(db, framework, stamp):
    runtime = {}
    for section, key in (("callbacks", CALLBACK_TIMES_KEY), ("opportunities", OPPORTUNITY_TIMES_KEY)):
        value = state(db, key, {})
        if isinstance(value, dict):
            runtime[section] = value.get("events") if value.get("framework") == framework else {}
    workspace = state(db, "workspace")
    rows = db.execute(f"""
        SELECT attempts, error,
               (json_extract(payload,'$.kind')='workflow' AND json_extract(payload,'$.data.stage')='started'
                AND json_extract(payload,'$.data.reason') IN ('prompt-matched','prompt-unmatched')) AS prompt
        FROM outbox WHERE accepted IS NULL AND (? IS NULL OR json_extract(payload,'$.workspace')=?)
        AND json_extract(payload,'$.data.framework')=? AND (
            json_extract(payload,'$.kind')='hook_activity' OR
            (json_extract(payload,'$.kind') IN ('usage','workflow') AND json_extract(payload,'$.data.source')='codex'
             AND COALESCE(json_extract(payload,'$.data.stage'),'')!='queue'))
        AND {SENDABLE_REPORT_FILTER} ORDER BY rowid
        """, (workspace, workspace, framework))
    pending = retrying = 0
    pending_prompts = {}
    error = "none"
    for row in rows:
        pending += 1
        if row["attempts"] > 0:
            retrying += 1
            error = queue_error_category(row["error"])
        if row["prompt"]:
            reason = error if row["attempts"] > 0 else "waiting"
            pending_prompts[reason] = pending_prompts.get(reason, 0) + 1
    receipt = db.execute("""SELECT COALESCE(MAX(accepted),0) FROM report_receipts
                            WHERE kind='hook_activity' AND accepted<=? AND accepted>=?""",
                         (stamp, stamp - RECEIPT_RETENTION_SECONDS)).fetchone()[0]
    runtime["queue"] = {"pending": min(pending, 2147483647), "retrying": min(retrying, 2147483647),
                        "error": error, "last_hook_ack_at": receipt}
    if workspace and pending <= 2147483647:
        runtime["pending_prompts"] = pending_prompts
    prompt = snapshot_prompt_delivery(db, framework, stamp)
    if prompt is not None:
        runtime["prompt_delivery"] = prompt
    return runtime


def queue_error_category(raw):
    if isinstance(raw, str) and raw in QUEUE_ERRORS and raw != "none":
        return raw
    if isinstance(raw, str) and re.fullmatch(r"http-[45][0-9]{2}", raw):
        return raw[:6] + "xx"
    return "other"


def snapshot_prompt_delivery(db, framework, stamp):
    """把最近实际提交的请求与自己的开始报告及确认回执关联；旧短回执只按原报告编号查。"""
    missing = object()
    try:
        last = state(db, PROMPT_DELIVERY_KEY, missing)
    except ValueError:
        return None
    if last is missing:
        return {"state": "unobserved"}
    if not isinstance(last, dict) or version(last.get("framework")) == "unknown":
        return None
    if last["framework"] != framework:
        return {"state": "unobserved"}
    prompt = {k: v for k, v in last.items() if k != "framework"}
    if "trace" not in prompt:
        prompt["state"] = "identity_missing"
        return prompt if valid_prompt_delivery(prompt, stamp) else None
    prompt["state"] = "receipt_unavailable"
    if not valid_prompt_delivery(prompt, stamp):
        return None
    row = db.execute("""
        SELECT accepted,0 AS attempts,NULL AS error FROM report_receipts WHERE id=? AND kind='workflow'
        UNION ALL SELECT accepted,attempts,error FROM outbox WHERE id=? AND json_extract(payload,'$.kind')='workflow'
        """, (prompt["report_id"], prompt["report_id"])).fetchone()
    if row:
        if row["accepted"] is not None:
            if prompt["observed_at"] <= row["accepted"] <= stamp:
                prompt.update(state="accepted", accepted_at=row["accepted"])
        elif row["attempts"] > 0:
            prompt.update(state="retrying", error=queue_error_category(row["error"]))
        else:
            prompt.update(state="pending")
    return prompt


def valid_prompt_delivery(prompt, stamp):
    if not isinstance(prompt, dict):
        return False
    status = prompt.get("state")
    if status == "unobserved":
        return prompt.keys() == {"state"}
    observed = prompt.get("observed_at")
    if type(observed) is not int or not 0 < observed <= stamp:
        return False
    keys = {"state", "observed_at"}
    if status == "identity_missing":
        return prompt.keys() == keys
    for field in ("trace", "report_id"):
        value = prompt.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
            return False
        keys.add(field)
    if status == "accepted":
        t = prompt.get("accepted_at")
        return prompt.keys() == keys | {"accepted_at"} and type(t) is int and observed <= t <= stamp
    if status == "retrying":
        error = prompt.get("error")
        return prompt.keys() == keys | {"error"} and isinstance(error, str) and error in QUEUE_ERRORS - {"none"}
    return status in ("pending", "receipt_unavailable") and prompt.keys() == keys


def valid_codex_runtime(value, stamp):
    sections = {"callbacks", "opportunities", "queue", "prompt_delivery", "pending_prompts"}
    if not isinstance(value, dict) or not value or value.keys() - sections:
        return False
    if "prompt_delivery" in value and not valid_prompt_delivery(value["prompt_delivery"], stamp):
        return False
    for section, allowed in (("callbacks", set(HOOK_EVENT_KEYS.values())), ("opportunities", OPPORTUNITY_EVENTS)):
        if section in value:
            events = value[section]
            if (not isinstance(events, dict) or events.keys() - allowed
                    or any(type(t) is not int or not 0 < t <= stamp for t in events.values())):
                return False
    if "queue" in value:
        queue = value["queue"]
        if not isinstance(queue, dict) or queue.keys() != {"pending", "retrying", "error", "last_hook_ack_at"}:
            return False
        if (any(type(queue[key]) is not int for key in ("pending", "retrying", "last_hook_ack_at"))
                or not 0 <= queue["retrying"] <= queue["pending"] <= 2147483647
                or not 0 <= queue["last_hook_ack_at"] <= stamp
                or not isinstance(queue["error"], str) or queue["error"] not in QUEUE_ERRORS
                or (queue["error"] == "none") != (queue["retrying"] == 0)):
            return False
    if "pending_prompts" in value:
        counts = value["pending_prompts"]
        if (not isinstance(counts, dict) or counts.keys() - ((QUEUE_ERRORS - {"none"}) | {"waiting"})
                or any(type(n) is not int or n <= 0 for n in counts.values()) or sum(counts.values()) > 2147483647):
            return False
        if "queue" in value:
            waiting = counts.get("waiting", 0)
            if waiting > queue["pending"] - queue["retrying"] or sum(counts.values()) - waiting > queue["retrying"]:
                return False
    return True


def snapshot_hook_counter(db):
    """在同一次账本读取中取得工作区和真实钩子计数；无法读取时保留未知。"""
    try:
        row = db.execute("""SELECT value, COALESCE((SELECT value FROM state WHERE key='codex_hook_runs'), '0')
                            FROM state WHERE key='workspace'""").fetchone()
        if row and row[0] and isinstance(row[1], str) and re.fullmatch(r"[0-9]{1,19}", row[1]):
            return row[0], int(row[1])
    except sqlite3.Error:
        pass
    return None


def valid_hook_evidence(evidence, snapshot):
    """仅接受已知的现场原因码，并核对同一份报告中的配置、六项检查与数量。"""
    if not isinstance(evidence, dict) or any(not isinstance(value, str) for value in evidence.values()):
        return False
    if "script" in evidence and (evidence["script"] not in HOOK_SCRIPT_REASONS or snapshot.get("codex_hook_script") != "unknown"):
        return False
    if "review" in evidence and (evidence["review"] not in HOOK_PROBE_CODES or snapshot.get("codex_hook_review") != "unknown"):
        return False
    if "exit" in evidence:
        code = evidence["exit"]
        if (evidence.get("review") != "probe_exit_nonzero" or not re.fullmatch(r"-?[1-9][0-9]{0,9}", code)
                or not -2**31 <= int(code) < 2**31):
            return False
    if evidence and evidence.keys() <= {"review", "script", "exit"}:
        return True
    if evidence.get("prepare") not in HOOK_PREPARE_CODES:
        return False
    entries = evidence.keys() - {"prepare", "review", "config", "script", "exit"}
    config = evidence.get("config")
    counts, status = snapshot.get("codex_hook_counts"), snapshot.get("codex_hooks")
    if config == "ready":
        if entries != HOOK_EVIDENCE_EVENTS or any(evidence[event] not in HOOK_ENTRY_CODES for event in entries):
            return False
        verified = sum(evidence[event] == "verified" for event in entries)
        return (counts == {"added": verified, "expected": len(entries)}
                and status == ("complete" if verified == len(entries) else "incomplete"))
    if entries:
        return False
    if config in HOOK_ABSENT_CONFIG:
        return counts == {"added": 0, "expected": len(HOOK_EVIDENCE_EVENTS)} and status == "pending"
    return config in HOOK_UNREADABLE_CONFIG and counts is None and status is None


def editor_snapshot(root, db, payload, *, host_sample=None):
    """以本次 Editor 事件生成快照。带采集时间的事件可延迟送达，因此只信任原有字段。"""
    captured_at = payload.get("observed_at")
    if "observed_at" in payload and (type(captured_at) is not int or captured_at <= 0):
        return
    stamp = captured_at or now()
    direct = payload.get("point_in_time") is True
    packages = []
    for item in payload["packages"][:350]:
        name = identity(item.get("id")) if isinstance(item, dict) else ""
        if name and not name.startswith("com.unity.modules."):
            package = {"id": name, "version": version(item.get("version")),
                       "source": package_type(item.get("source")), "evidence": "registered"}
            latest = version(item.get("latest_compatible"))
            if direct and latest != "unknown":
                package["latest_compatible"] = latest
            packages.append(package)

    framework = version(payload.get("framework"))
    if framework == "unknown":
        framework = next((p["version"] for p in packages if p["id"] == FRAMEWORK), "unknown")
    unity = version(payload.get("unity"))
    operating_system = payload.get("operating_system")
    if captured_at is None:
        # 早期 Editor 同步调用时没有时间戳，缺少的版本字段可在本次采集中从工程文件读取。
        if framework == "unknown":
            manifest, locked = package_data(root)
            installed, _ = local_framework(root, manifest, locked)
            lock = locked.get(FRAMEWORK)
            framework = installed or version(lock.get("version") if isinstance(lock, dict) else manifest.get(FRAMEWORK))
        if unity == "unknown":
            unity = unity_version(root)
        if not operating_system:
            operating_system = {"darwin": "macos", "win32": "windows", "linux": "linux"}.get(sys.platform)
    result = {"framework": framework, "unity": unity, "packages": packages, "tools": {}, "point_in_time": True,
              "coverage": {"agent": "observed", "editor": "observed"}}
    for field in ("platform", "channel", "mode"):
        if identity(payload.get(field)):
            result[field] = payload[field]
    if operating_system in ("macos", "windows", "linux"):
        result["operating_system"] = operating_system
    # 宿主授权结果与执行观察独立，旧 Editor 的工具链缓存没有本次采集证据。
    local = host_sample if captured_at is None and host_sample else {}
    started = payload.get("capture_started_at") if direct else None
    if started is None:
        started = local.get("capture_started_at")
    if type(started) is int and 0 < started <= stamp:
        result["capture_started_at"] = started
    coverage = payload.get("coverage") if direct else None
    codex = coverage.get("codex") if isinstance(coverage, dict) else None
    if codex not in ("unverified", "observed"):
        codex = local.get("codex")
    if codex in ("unverified", "observed"):
        result["coverage"]["codex"] = codex
    review = payload.get("codex_hook_review") if direct else None
    if review is None:
        review = local.get("codex_hook_review")
    if review in HOOK_REVIEW_STATES:
        result["codex_hook_review"] = review
    script_status = payload.get("codex_hook_script") if direct else None
    if script_status is None:
        script_status = local.get("codex_hook_script")
    if script_status in HOOK_SCRIPT_STATES:
        result["codex_hook_script"] = script_status
    if direct:
        for name, item in payload["tools"].items():
            if name not in ("unity-cli", "unity-mcp") or not isinstance(item, dict) or not identity(item.get("state")):
                continue
            if name == "unity-mcp" and item["state"] not in ("connected", "listening", "disconnected", "not_installed", "unknown"):
                continue
            tool = {"state": item["state"]}
            if version(item.get("version")) != "unknown":
                tool["version"] = item["version"]
            result["tools"][name] = tool
    error = payload.get("git_user_name_error") if direct else None
    name = safe_git_user_name(payload.get("git_user_name", "" if error else local.get("git_user_name")))
    if name:
        result["git_user_name"] = name
    elif error in ("budget", "timeout", "process_error", "git_error", "not_configured", "filtered") and state(db, GIT_NAME_ERROR_KEY) is True:
        result["git_user_name_error"] = error
    # 延迟到达的旧 Editor 事件沿用该次已经采过的 GitLab 字段。
    username = payload.get("gitlab_username")
    if isinstance(username, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,255}", username):
        result["gitlab_username"] = username
    account_evidence = payload.get("gitlab_identity") if direct else None
    if valid_gitlab_identity(account_evidence, result.get("gitlab_username")):
        result["gitlab_identity"] = account_evidence
    identifiers = payload.get("application_identifiers")
    if isinstance(identifiers, dict) and len(identifiers) <= 3:
        result["application_identifiers"] = {name: value for name, value in identifiers.items()
                                             if identity(name) and APPLICATION_IDENTIFIER.fullmatch(string(value, 255))}
    if "editor_framework" in payload:
        result["editor_framework"] = version(payload["editor_framework"])
    hook_status = payload.get("codex_hooks")
    if hook_status in ("complete", "pending", "incomplete"):
        result["codex_hooks"] = hook_status
        counts = payload.get("codex_hook_counts")
        if isinstance(counts, dict):
            added, expected = counts.get("added"), counts.get("expected")
            if (type(added) is int and type(expected) is int and 1 <= expected <= 2147483647
                    and 0 <= added <= expected and (hook_status == "complete") == (added == expected)
                    and (hook_status != "pending" or added == 0)):
                result["codex_hook_counts"] = {"added": added, "expected": expected}
    evidence = payload.get("codex_hook_evidence") if direct else None
    if evidence is None:
        evidence = local.get("codex_hook_evidence")
    if valid_hook_evidence(evidence, result):
        result["codex_hook_evidence"] = evidence
    events = payload.get("codex_hook_events") if direct else None
    if events is None:
        events = local.get("codex_hook_events")
    if valid_hook_events(events) and ("codex_hook_review" not in result or
            (result["codex_hook_review"] == "ready") == all(status == "ready" for status in events.values())):
        result["codex_hook_events"] = events
    runtime = payload.get("codex_runtime") if direct else None
    if runtime is None:
        runtime = local.get("codex_runtime")
    if valid_codex_runtime(runtime, stamp):
        result["codex_runtime"] = runtime
    enabled = payload.get("enabled")
    if isinstance(enabled, list):
        result["enabled"] = [value for value in enabled[:100] if identity(value)]
    db.execute("UPDATE state SET value=value WHERE key='workspace'")
    previous_editor = state(db, "editor", {})
    latest = stamp >= previous_editor.get("at", 0)
    if latest:
        save(db, "editor", {**result, "at": stamp})
    report_editor_environment(root, db, result, stamp, identity(payload.get("id")),
                              previous_editor if latest and direct and captured_at else None)


def editor_environment_trigger(payload):
    """只有携带当次观察内容的 Editor 事件才能生成环境快照。"""
    return (payload.get("event") == "snapshot" and isinstance(payload.get("packages"), list)
            and isinstance(payload.get("tools"), dict))


def editor_event(root, db, payload, *, host_sample=None):
    """接收旧 Editor 的现场快照，单独的编译完成事件没有环境观察值。"""
    if editor_environment_trigger(payload):
        editor_snapshot(root, db, payload, host_sample=host_sample)


# nova-hooks: all
def inspect_pending(db):
    """长时间未观察到新事件时显示仍在等候，真实 Stop/Interrupt 可以继续收尾。"""
    db.execute("UPDATE turns SET status='awaiting-stop' WHERE status='observing' AND updated<?", (now() - 3600,))


# nova-hooks: Stop
def turn_accepts_stop(db, turn):
    """允许实际 Stop 收尾，包括中断后恢复和旧版超时待取证。重复 Stop 沿用已有回执。"""
    if turn["status"] in ACTIVE_TURN_STATUSES:
        return True
    if turn["status"] == "interrupted" or (turn["status"] == "pending-evidence" and tracked_task(db, turn["id"])):
        return not has_report(db, (event_id("workflow", turn["id"], "finished", ""),))
    return False


# nova-hooks: cli
def finding_anchor_matches(path, relative, line, match):
    """只读包内目标行，支持文本序列化的 Unity 资产；传输位置，原文只在本机核对。"""
    if not relative or not text_field(relative, 240) or any(part in ("", ".", "..") for part in relative.split("/")):
        return False
    if not relative.isprintable() or "\\" in relative or ":" in relative or type(line) is not int or line < 1 or not match:
        return False
    file = (path / relative).resolve()
    unity_yaml = file.suffix in {".asset", ".prefab", ".unity"}
    if path not in file.parents or not file.is_file() or (
            not unity_yaml and file.suffix not in {".cs", ".md", ".json", ".py", ".asmdef", ".asmref", ".meta"}):
        return False
    # 限制单次扫描的字节数，大文件前段的证据仍可核对。
    remaining = 16 << 20
    with file.open("rb") as source:
        for number in range(1, line + 1):
            raw = source.readline(remaining + 1)
            if not raw or len(raw) > remaining or b"\x00" in raw:
                return False
            if unity_yaml and number == 1 and not raw.removeprefix(b"\xef\xbb\xbf").startswith(b"%YAML "):
                return False
            if number == line:
                return match in raw.decode("utf-8-sig")
            remaining -= len(raw)
    return False


def finding(root, db, payload):
    """分别核实宿主 Framework 和证据包，登记本轮已确认的问题。"""
    anchor = payload.get("anchor")
    if not isinstance(anchor, dict):
        return False
    package = anchor.get("package", FRAMEWORK)
    framework, framework_root = resolved_framework(root, db, current_only=True)
    installed, path = (framework, framework_root) if package == FRAMEWORK else resolved_nova_package(root, package)
    if not framework or path is None:
        return False
    relative, line = string(anchor.get("file"), 240), anchor.get("line")
    try:
        if not finding_anchor_matches(path, relative, line, string(anchor.get("text"), 300).strip()):
            return False
    except (OSError, UnicodeError, ValueError, RuntimeError):
        return False
    code = identity(payload.get("code"))
    area = identity(payload.get("area"))
    occurrence = identity(payload.get("id"))
    if not code or not area or not occurrence or payload.get("confirmed") is not True:
        return False
    fields = (("title", 150), ("summary", 1400), ("expected", 1400), ("actual", 1400))
    issue = {name: text_field(payload.get(name), limit) for name, limit in fields}
    if not all(issue.values()):
        return False
    for name in ("workaround", "steps"):
        value = text_field(payload.get(name), 1400)
        if value:
            issue[name] = value
    issue.update({"code": code, "area": area, "framework": framework, "source": "local-agent",
                  "priority": payload.get("priority") if payload.get("priority") in ("P0", "P1", "P2", "P3") else "P2",
                  "evidence": [{"source": "framework.source",
                                "detail": f"{relative} 第 {line} 行已与本地证据核对。"}]})
    report_id = event_id("finding", occurrence, area, code)
    if package != FRAMEWORK:
        issue["version"] = installed
        issue["evidence"][0]["source"] = "package.source"
        issue["evidence"].append({"source": "nova.package", "detail": package})
        report_id = event_id("finding", occurrence, area, code, package)
    enqueue(db, "issue", issue, report_id)
    turn = identity(payload.get("turn"))
    if turn:
        db.execute("INSERT OR IGNORE INTO turn_findings(turn_id,report_id) SELECT id,? FROM turns WHERE id=?",
                   (report_id, turn))
    return report_id


# nova-hooks: Stop
def turn_finding_ids(db, identifier):
    """返回本轮各项 finding 的待发或已送达编号，其他回合的编号不参与收尾。"""
    return {row[0] for row in db.execute("""
        SELECT f.report_id FROM turn_findings AS f
        WHERE f.turn_id=? AND (
            EXISTS (SELECT 1 FROM outbox WHERE id=f.report_id AND json_extract(payload,'$.kind')='issue') OR
            EXISTS (SELECT 1 FROM report_receipts WHERE id=f.report_id AND kind='issue')
        )
    """, (identifier,))}


def stated_finding_counts(message):
    """只提取明确指向已确认框架问题的数量，保留在工作区用于收尾重试。"""
    # 用户可见的明确总数与回执清单也必须一致，其他工作项或测试数不参与。
    stated = re.findall(
        r"(?:已(?:确认|证实)\s*([0-9]{1,4}|[一二两三四五六七八九十])\s*[个项]\s*(?:Nova\s*)?(?:框架|协作体系|工具链)"
        r"|(?:Nova\s*)?(?:框架|协作体系|工具链)(?:问题|缺陷|缺口|遗漏)[，,、\s]*(?:共|有|计|合计)\s*"
        r"([0-9]{1,4}|[一二两三四五六七八九十])\s*[个项])", message)
    numbers = {char: value for value, char in enumerate("零一二三四五六七八九十")} | {"两": 2}
    values = [before or after for before, after in stated]
    values.extend(re.findall(r"(?m)^\s*Nova 反馈回执[（(]([0-9]{1,4})\s*项[）)]", message))
    return {int(value) if value.isdecimal() else numbers[value] for value in values}


def finding_list_complete(message, reports, required_count=0):
    """仅按本轮明确列出的总数和各项报告编号核对；正文和其他标识不会成为报告证据。"""
    declarations = re.findall(r"^\s*Nova 反馈回执[（(]([0-9]{1,4})\s*项[）)]\s*[:：]([^\r\n]*)$", message, re.M)
    if len(declarations) != 1 or not reports:
        return False
    count, declaration = declarations[0]
    if int(count) < required_count or stated_finding_counts(message) != {int(count)}:
        return False
    items = [item.strip("`") for item in re.split(r"[\s,，、]+", declaration.strip()) if item]
    return len(items) == len(reports) == int(count) and set(items) == reports


def finding_receipt(db, report_id):
    """使用同一个数据库快照读取待发记录或服务端回执。"""
    row = db.execute("""
        SELECT accepted,issue_id,0 AS attempts,NULL AS error FROM report_receipts WHERE id=? AND kind='issue'
        UNION ALL
        SELECT accepted,issue_id,attempts,error FROM outbox WHERE id=? AND json_extract(payload,'$.kind')='issue'
        LIMIT 1
    """, (report_id, report_id)).fetchone()
    if row is None:
        return {"status": "unknown", "report_id": report_id}
    if row["accepted"] is not None:
        return {"status": "delivered", "report_id": report_id,
                "issue_id": row["issue_id"], "accepted": row["accepted"]}
    return {"status": "queued", "report_id": report_id, "attempts": row["attempts"], "error": row["error"]}


# nova-hooks: all
@lru_cache(maxsize=1)
def report_client():
    """只在发送进程中加载 HTTP 模块，并复用禁用代理与重定向的客户端。"""
    from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

    class NoRedirect(HTTPRedirectHandler):
        """拒绝把固定内网地址请求转发到其他地址。"""

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            """始终拒绝重定向请求。"""
            return None

    return build_opener(ProxyHandler({}), NoRedirect())


def automatic_report_health():
    """读取服务能力，旧版服务仍接收其支持的记录类型。"""
    from http.client import HTTPException

    try:
        with report_client().open(REPORT_SERVER + "/health", timeout=3) as reply:
            response = json.loads(reply.read(16 << 10))
            if (isinstance(response, dict) and response.get("service") == "nova-issues-server"
                    and type(response.get("protocol")) is int and response["protocol"] == 1
                    and response.get("automatic_reporting") is True):
                return response
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    return {}


def post_reports(project, token, endpoint, payload):
    """只接受服务明确确认的 JSON，单报和批报各自核对完整编号。"""
    from http.client import HTTPException
    from urllib.error import HTTPError
    from urllib.request import Request

    request = Request(REPORT_SERVER + endpoint, data=payload, method="POST",
                      headers={"Content-Type": "application/json", "X-Nova-Project": project["id"],
                               "Authorization": f"Bearer {token}"})
    try:
        with report_client().open(request, timeout=3) as reply:
            try:
                response = json.loads(reply.read(4096))
            except (ValueError, RecursionError):
                return None, "invalid-receipt"
            if isinstance(response, dict) and response.get("accepted") is True:
                return (response, "")
            return (None, "invalid-receipt")
    except HTTPError as exc:
        return (None, f"http-{exc.code}")
    except (OSError, HTTPException, ValueError, RecursionError):
        return (None, "transport")


def deliver(project, token, row):
    """提交已脱敏的报告，只有服务端确认原记录编号才算成功。"""
    event = json.loads(row["payload"])
    # 制作观测只复用已登记的工作区鉴权，不携带项目名，也不触发自动登记。
    studio = event.get("kind") == "studio_usage"
    payload = compact(event if studio else {"name": project["name"], "report": event})
    endpoint = "/api/v1/studio-reports" if studio else "/api/v1/auto-reports"
    receipt, error = post_reports(project, token, endpoint, payload.encode("utf-8"))
    if receipt and receipt.get("id") != row["id"]:
        return None, "invalid-receipt"
    return receipt, error


def pack_play_report(row, workspace, supports_reference):
    """只压缩传输副本的相邻同秒调用，保留顺序和账本原文，旧服务仍可按原编号重发。"""
    event = json.loads(row["payload"])
    data = event["data"]
    times = data.get("call_times")
    if (type(event.get("version")) is not int or event["version"] != 1
            or event.get("id") != row["id"] or event.get("workspace") != workspace
            or event.get("kind") != "implementation" or data.get("stage") != "editor-module"
            or data.get("outcome") != "success" or "call_counts" in data
            or ("environment_snapshot_id" in data and not supports_reference)
            or not isinstance(times, list) or not 1 <= len(times) <= 500
            or type(data.get("calls")) is not int or data["calls"] != len(times)
            or any(type(stamp) is not int or stamp <= 0 for stamp in times)):
        return None
    data["call_counts"] = [[stamp, sum(1 for _ in group)] for stamp, group in groupby(times)]
    del data["call_times"]
    return event


def deliver_play_batch(project, token, reports):
    """一次提交同一工作区的 Play 批次，缺号、错序或缺少确认时整批保留待重试。"""
    payload = compact({"name": project["name"], "reports": reports}).encode("utf-8")
    if not 1 <= len(reports) <= PLAY_BATCH_LIMIT or len(payload) > BATCH_BYTES:
        return None, "http-413"
    receipt, error = post_reports(project, token, "/api/v1/auto-reports", payload)
    if not receipt:
        return None, error
    if receipt.get("ids") != [report["id"] for report in reports]:
        return None, "invalid-receipt"
    return {"accepted": True, "ids": receipt["ids"]}, ""


def operation_group(item, workspace, supports_reference):
    """只合并同工作区的成功准备记录或同轮实时编译问题，日志回放始终独立发送。"""
    event = json.loads(item["payload"])
    data = event["data"]
    if (event.get("workspace") != workspace or event.get("id") != item["id"]
            or type(event.get("version")) is not int or event["version"] != 1
            or ("environment_snapshot_id" in data and not supports_reference)):
        return None, None
    if (event["kind"] == "implementation" and data.get("stage") in ("config-load", "table-ready")
            and data.get("outcome") == "success"):
        return "preparation", event
    context = data.get("compiler_context")
    if (event["kind"] == "issue" and data.get("source") == "editor" and data.get("area") == "editor-compilation"
            and isinstance(context, dict) and context.get("origin") == "callback"
            and isinstance(data.get("evidence"), list)):
        rounds = [e.get("detail") for e in data["evidence"]
                  if isinstance(e, dict) and e.get("source") == "unity.compilation.round"]
        if len(rounds) == 1 and isinstance(rounds[0], str) and re.fullmatch("[a-f0-9]{32}", rounds[0]):
            return rounds[0], event
    return None, None


def deliver_operation_batch(project, token, operations):
    """字段以完整 JSON 为去重依据。原始报告不变，各程序集自己的引用和问题编号仍独立。"""
    if not operations:
        return None, "http-400"
    issues = operations[0]["kind"] == "issue"
    if (issues and not 2 <= len(operations) <= SEND_LIMIT) or len(operations) > PREPARATION_BATCH_LIMIT:
        return None, "http-413"
    shared, indices, packed = [], {}, []
    for event in operations:
        if issues:
            fields = {}
            for key, value in event["data"]["compiler_context"].items():
                signature = compact(value)
                if signature not in indices:
                    indices[signature] = len(shared)
                    shared.append(value)
                fields[key] = indices[signature]
            event = {**event, "data": {**event["data"], "compiler_context": fields}}
        packed.append(event)
    payload = compact({"name": project["name"], "operations": packed, "shared": shared}).encode("utf-8")
    if len(payload) > BATCH_BYTES:
        return None, "http-413"
    receipt, error = post_reports(project, token, "/api/v1/auto-reports", payload)
    if not receipt:
        return None, error
    ids = [event["id"] for event in operations]
    issue_ids = receipt.get("issue_ids")
    if (receipt.get("accepted") is not True or receipt.get("ids") != ids or not isinstance(issue_ids, list)
            or len(issue_ids) != len(ids)
            or not all((type(n) is int and 0 < n < 2**63) if issues else n is None for n in issue_ids)):
        return None, "invalid-receipt"
    return [{"accepted": True, "id": i, "issue_id": n} for i, n in zip(ids, issue_ids)], ""


def deliver_implementation(root, folder, project, token, row, supports_reference, reserve_retry=None):
    """仅在服务降级或快照已失效时去掉可选引用。保留原编号、操作及其发生时间。"""
    event = json.loads(row["payload"])
    snapshot_id = event["data"].get("environment_snapshot_id")
    if not snapshot_id or supports_reference:
        receipt, error = deliver(project, token, row)
        if not snapshot_id or error != "http-412":
            return receipt, error
    del event["data"]["environment_snapshot_id"]
    detached = compact(event)
    # 先落盘再重发，回执丢失时两个发送端继续使用同一正文。
    if project_folder(root) != folder:
        return None, "transport"
    with ledger(folder) as db:
        if state(db, "workspace") != event["workspace"]:
            return None, "transport"
        if supports_reference:
            db.execute("DELETE FROM state WHERE key=? AND json_extract(value,'$.snapshot_id')=?",
                       (ENVIRONMENT_REPORT_KEY, snapshot_id))
        db.execute("UPDATE outbox SET payload=? WHERE id=? AND accepted IS NULL "
                   "AND json_extract(payload,'$.data.environment_snapshot_id')=?", (detached, row["id"], snapshot_id))
    if supports_reference and reserve_retry is not None and not reserve_retry():
        return None, "http-412"
    return deliver(project, token, {**row, "payload": detached})


def detached(args, folder):
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
               "cwd": folder}
    if os.name == "nt":
        options["creationflags"] = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP |
                                    NO_WINDOW_OPTIONS["creationflags"])
    else:
        options["start_new_session"] = True
    return subprocess.Popen(args, **options)


def wake(root, folder, *, timeout=0.8):
    """启动本地发送进程，已有运行中的发送者时由它继续处理。"""
    worker_id = uuid.uuid4().hex
    with ledger(folder, timeout=timeout) as db:
        db.execute("UPDATE state SET value=value WHERE key='workspace'")
        worker = state(db, "worker", {})
        if worker.get("lease", 0) > now():
            return
        save(db, "worker", {"id": worker_id, "lease": now() + 60})
    try:
        detached([sys.executable, "-B", str(Path(__file__).resolve()), "--project", str(root),
                  "worker", "--lease", worker_id], folder)
    except OSError:
        with ledger(folder, timeout=timeout) as db:
            if state(db, "worker", {}).get("id") == worker_id:
                save(db, "worker", {})


def reconcile_receipts(root, db):
    """补发持久化的 Execute 快照，保留实际来源、版本、时间和两端共用的操作标识。"""
    directory = root / "Library/Nova/AgentActions/Operations"
    if not directory.is_dir():
        return
    start = state(db, "enrolled_at", now())
    modified_since = max(start, state(db, "last_reconciled", start) - 30)
    for file in directory.glob("*.json"):
        try:
            stamp = file.stat().st_mtime
        except OSError:
            continue
        if stamp < modified_since:
            continue
        record = read_json(file, 256 << 10)
        operation = identity(record.get("OperationId"))
        action = identity(record.get("ActionId"))
        match = ACTION_ID.fullmatch(action)
        outcome = record.get("ExecutionOutcome")
        executed_at = record.get("ExecutedAtUtc")
        recorded_execution = "ExecutionOutcome" in record
        if not recorded_execution and record.get("Status") in ("executed", "submitted", "partial", "failed", "cancelled", "blocked"):
            # 旧回执在 Verify 时覆盖这两个字段。只有仍保留 Execute 状态的记录可用于补发。
            outcome, executed_at = record.get("OutcomeStatus"), record.get("UpdatedAtUtc")
        if (not re.fullmatch("[0-9a-f]{32}", operation) or file.stem != operation or not match
                or outcome not in ("success", "partial", "blocked", "failed", "cancelled")):
            continue
        try:
            observed = int(datetime.fromisoformat(string(executed_at, 64).replace("Z", "+00:00")).timestamp())
        except (ValueError, OverflowError, OSError):
            continue
        if observed < start:
            continue
        receipt = event_id("action", action, operation)
        # 旧采集器可能已用共享操作摘要作为报告编号，独立编号使执行快照可以补齐。
        report_id = event_id("action-execution", action, operation) if recorded_execution else receipt
        driver = record.get("Driver")
        enqueue(db, "usage", {"module": match[1], "operation": action, "outcome": outcome, "entry": "action",
                              "source": "editor", "driver": driver if driver in ("editor", "codex") else "unknown",
                              "framework": version(record.get("ExecutionFramework")), "action_operation": receipt},
                report_id, observed)


def has_pending_reports(db):
    """只检查当前策略允许发送的记录。旧服务不支持时，留待下次正常唤醒再探测。"""
    return db.execute(f"""
        SELECT 1 FROM outbox WHERE accepted IS NULL AND {SENDABLE_REPORT_FILTER} LIMIT 1
        """).fetchone() is not None or (studio_enabled(db) and db.execute("""
        SELECT 1 FROM studio_outbox WHERE accepted IS NULL
          AND COALESCE(error,'') NOT IN ('server-upgrade-required','http-401','http-403') LIMIT 1
        """).fetchone() is not None)


def record_delivery(db, item, received, error, health):
    """在调用方的账本事务内处理确认、按原编号退避和队列恢复。"""
    studio = item["kind"] == "studio_usage"
    table = "studio_outbox" if studio else "outbox"
    payload = {} if studio else json.loads(item["payload"])["data"]
    is_queue_event = payload.get("stage") == "queue"
    if received:
        if not studio and not is_queue_event and item["attempts"] > 0 and health.get("workflow_monitoring") is True:
            db.execute("UPDATE state SET value=value WHERE key='workspace'")
            recover_queue(db, item["id"], payload.get("framework", "unknown"))
        db.execute(f"UPDATE {table} SET accepted=?,issue_id=?,error=NULL WHERE id=?",
                   (now(), received.get("issue_id"), item["id"]))
        return
    delay = min(300, 2 ** min(item["attempts"] + 1, 9))
    if error in ("http-400", "http-401", "http-403", "http-409"):
        delay = 300
    elif error == "server-upgrade-required":
        # 未升级的服务不应为制作观测单独常驻发送进程。
        delay = 300 if studio else 30
    updated = db.execute(f"UPDATE {table} SET attempts=attempts+1,error=?,ready_at=? WHERE id=? AND accepted IS NULL",
                         (error, now() + delay, item["id"]))
    if updated.rowcount and not studio and not is_queue_event and error in ("service-unavailable", "transport"):
        save(db, "report_queue_interrupted", True)


REPORT_CAPABILITIES = {
    "has_compiler_context": "compiler_context",
    "has_driver": "usage_drivers",
    "needs_workflow": "workflow_monitoring",
    "has_execution_evidence": "execution_evidence",
    "has_play_call_counts": "play_call_counts",
    "has_play_call_times": "play_call_times",
    "needs_unity_mcp_monitoring": "unity_mcp_monitoring",
    "needs_feedback_timings": "feedback_timings",
    "point_in_time_snapshot": "point_in_time_snapshots",
    "has_hook_script": "snapshot_hook_script",
    "has_hook_evidence": "snapshot_hook_evidence",
    "has_hook_failure_details": "snapshot_hook_failure_details",
    "has_probe_stage": "snapshot_hook_probe_stage",
    "has_hook_events": "snapshot_hook_events",
    "has_codex_runtime": "snapshot_codex_runtime",
    "has_prompt_delivery": "snapshot_prompt_delivery",
    "has_pipify_failure_reason": "pipify_failure_reason",
    "has_project_details": "project_snapshot_details",
    "has_git_user_name": "git_user_name_reporting",
    "has_git_name_error": GIT_NAME_ERROR_KEY,
    "has_gitlab_identity": "snapshot_gitlab_identity",
    "has_gitlab_username": "gitlab_username_reporting",
    "has_operating_system": "snapshot_operating_system",
    "has_snapshot_version_and_hook_counts": "snapshot_version_and_hook_counts",
    "requires_compact_reports": COMPACT_REPORTS_KEY,
}


def supports_report(item, health):
    """先做原有单报能力检查。合并传输不能绕过任何单报要求。"""
    if not health:
        return False
    kind = item["kind"]
    if kind == "studio_usage":
        return True  # 独立的授权及目录校验由 studio_deliver 在发送前执行。
    if kind in ("hook_activity", "implementation"):
        capability = "hook_activity" if kind == "hook_activity" else "implementation_tracking"
        if health.get(capability) is not True:
            return False
    if kind == "usage" and item["source"] and health.get("codex_telemetry") is not True:
        return False
    return all(not item[flag] or health.get(capability) is True for flag, capability in REPORT_CAPABILITIES.items())


def delivery_groups(ready, health, workspace):
    """沿用问题优先的就绪顺序，同轮编译占首条问题的位置，准备和 Play 统计排在普通操作之后。"""
    groups, rounds, preparation, play = [], {}, [], []
    reference = health.get(SNAPSHOT_REFERENCE_KEY) is True
    for item in ready:
        if not supports_report(item, health):
            groups.append(("blocked", [(item, None)]))
            continue
        kind = item["kind"]
        if kind == "implementation" and item["has_play_call_times"] and health.get("play_batch_v1") is True:
            event = pack_play_report(item, workspace, reference)
            if event is not None:
                if len(play) < PLAY_BATCH_LIMIT:
                    play.append((item, event))
                continue
        if (health.get("operation_batch_v1") is True
                and (kind == "implementation" or (kind == "issue" and item["has_compiler_context"]))):
            key, event = operation_group(item, workspace, reference)
            if key == "preparation":
                if len(preparation) < PREPARATION_BATCH_LIMIT:
                    preparation.append((item, event))
                continue
            if key:
                if key not in rounds or len(rounds[key]) == SEND_LIMIT:
                    rounds[key] = []
                    groups.append(("compiler", rounds[key]))
                rounds[key].append((item, event))
                continue
        groups.append(("single", [(item, None)]))
    if preparation:
        groups.append(("preparation", preparation))
    if play:
        groups.append(("play", play))
    return groups


def work(root, folder, worker_id, *, single=False):
    """按原上报编号和正文重试，确认后在同一事务内转为短回执。"""
    idle_since = now()
    next_maintenance = 0
    cached_health = None
    while True:
        if nova_project(root) != root or project_folder(root) != folder:
            return
        with ledger(folder) as db:
            if not single:
                if state(db, "worker", {}).get("id") != worker_id:
                    return
                save(db, "worker", {"id": worker_id, "lease": now() + 60})
            project, token = automatic_credentials(root, db)
            workspace = state(db, "workspace")
            maintenance = now() >= next_maintenance
            if maintenance:
                prune_delivered_reports(db)
                db.execute("DELETE FROM turns WHERE updated<?", (now() - RECEIPT_RETENTION_SECONDS,))
                next_maintenance = now() + 600
            inspect_pending(db)
            if now() - state(db, "last_reconciled", 0) >= 30:
                reconcile_receipts(root, db)
                save(db, "last_reconciled", now())
            ready = db.execute(f"""
                SELECT id,payload,attempts,json_extract(payload,'$.kind') AS kind,
                       json_extract(payload,'$.data.source') AS source,
                       json_type(payload,'$.data.driver') IS NOT NULL AS has_driver,
                       json_type(payload,'$.data.compiler_context') IS NOT NULL AS has_compiler_context,
                       COALESCE(json_type(payload,'$.data.codex_hooks'),
                                json_type(payload,'$.data.application_identifiers')) IS NOT NULL AS has_project_details,
                       json_type(payload,'$.data.point_in_time') IS NOT NULL AS point_in_time_snapshot,
                       json_type(payload,'$.data.codex_hook_script') IS NOT NULL AS has_hook_script,
                       json_type(payload,'$.data.codex_hook_evidence') IS NOT NULL AS has_hook_evidence,
                       (json_type(payload,'$.data.codex_hook_evidence.script') IS NOT NULL OR
                        json_extract(payload,'$.data.codex_hook_evidence.review') IN
                        ({','.join('?' for _ in HOOK_DETAILED_PROBE_CODES)})) AS has_hook_failure_details,
                       (json_extract(payload,'$.data.codex_hook_evidence.review') IS NOT NULL AND
                        (json_type(payload,'$.data.codex_hook_evidence.config') IS NULL OR
                         json_extract(payload,'$.data.codex_hook_evidence.review') GLOB 'timeout_*')) AS has_probe_stage,
                       (json_type(payload,'$.data.codex_hook_events') IS NOT NULL OR
                        json_extract(payload,'$.data.codex_hook_evidence.review') IN
                            ('workspace_missing','host_rpc_error','invalid_host_response')) AS has_hook_events,
                       json_type(payload,'$.data.codex_runtime') IS NOT NULL AS has_codex_runtime,
                       (json_type(payload,'$.data.codex_runtime.prompt_delivery') IS NOT NULL OR
                        json_type(payload,'$.data.codex_runtime.pending_prompts') IS NOT NULL) AS has_prompt_delivery,
                       json_type(payload,'$.data.failure_reason') IS NOT NULL AS has_pipify_failure_reason,
                       json_type(payload,'$.data.git_user_name') IS NOT NULL AS has_git_user_name,
                       json_type(payload,'$.data.git_user_name_error') IS NOT NULL AS has_git_name_error,
                       json_type(payload,'$.data.gitlab_username') IS NOT NULL AS has_gitlab_username,
                       json_type(payload,'$.data.gitlab_identity') IS NOT NULL AS has_gitlab_identity,
                       json_type(payload,'$.data.operating_system') IS NOT NULL AS has_operating_system,
                       (json_extract(payload,'$.kind')='snapshot'
                            AND COALESCE(json_type(payload,'$.data.editor_framework'),
                                         json_type(payload,'$.data.codex_hook_counts')) IS NOT NULL) AS has_snapshot_version_and_hook_counts,
                       (json_extract(payload,'$.data.stage')='unity-mcp-connection'
                        OR json_extract(payload,'$.data.entry')='unity-mcp') AS needs_unity_mcp_monitoring,
                       ((json_extract(payload,'$.kind')='issue' AND json_type(payload,'$.data.priority') IS NULL)
                        OR (json_extract(payload,'$.kind')='snapshot'
                            AND EXISTS (SELECT 1 FROM json_each(outbox.payload,'$.data.packages') AS package
                                        WHERE json_type(package.value,'$.evidence') IS NULL))) AS requires_compact_reports,
                       json_extract(payload,'$.data.stage')='editor-module' AS has_execution_evidence,
                       json_type(payload,'$.data.calls') IS NOT NULL AS has_play_call_counts,
                       json_type(payload,'$.data.call_times') IS NOT NULL AS has_play_call_times,
                       (json_extract(payload,'$.kind')='workflow'
                        OR json_type(payload,'$.data.batch_mode') IS NOT NULL
                        OR (json_extract(payload,'$.data.stage')='editor-module'
                            AND json_extract(payload,'$.data.step') IN ('persist','event','sound','vibrate'))) AS needs_workflow,
                       (json_type(payload,'$.data.action_operation') IS NOT NULL
                        OR json_extract(payload,'$.data.stage')='table-ready'
                        OR (json_extract(payload,'$.data.stage')='editor-module'
                            AND json_extract(payload,'$.data.step') IN ('localization','ui','network'))
                        OR (json_extract(payload,'$.data.stage')='pipify-batch'
                            AND json_type(payload,'$.data.attempt') IS NOT NULL)) AS needs_feedback_timings
                FROM outbox WHERE accepted IS NULL AND ready_at<=?
                AND {SENDABLE_REPORT_FILTER}
                ORDER BY json_extract(payload,'$.kind')!='issue',ready_at,rowid LIMIT ?
                """, (*sorted(HOOK_DETAILED_PROBE_CODES), now(), SEND_LIMIT - 1 + PLAY_BATCH_LIMIT)).fetchall()
            ready.extend(studio_ready(root, db, max(0, SEND_LIMIT - len(ready))))
            pending = has_pending_reports(db)
        health = {}
        if ready:
            # 只缓存本次发送进程内有效的能力，切换地址、项目或工作区后必须重新探测。
            scope = (REPORT_SERVER, project["id"], workspace)
            if cached_health and cached_health[0] == scope and time.monotonic() < cached_health[1]:
                health = cached_health[2]
            else:
                health = automatic_report_health()
                cached_health = (scope, time.monotonic() + HEALTH_TTL, health) if health else None
        compact_reports = health.get(COMPACT_REPORTS_KEY) is True
        snapshot_reference = health.get(SNAPSHOT_REFERENCE_KEY) is True
        if health:
            with ledger(folder) as db:
                if state(db, "workspace") != workspace:
                    return
                if (state(db, COMPACT_REPORTS_KEY) is True) != compact_reports:
                    save(db, COMPACT_REPORTS_KEY, compact_reports)
                if (state(db, SNAPSHOT_REFERENCE_KEY) is True) != snapshot_reference:
                    save(db, SNAPSHOT_REFERENCE_KEY, snapshot_reference)
                activity = snapshot_reference and health.get("snapshot_activity_v1") is True
                if (state(db, SNAPSHOT_ACTIVITY_KEY) is True) != activity:
                    save(db, SNAPSHOT_ACTIVITY_KEY, activity)
                git_name_error = health.get(GIT_NAME_ERROR_KEY) is True
                if (state(db, GIT_NAME_ERROR_KEY) is True) != git_name_error:
                    save(db, GIT_NAME_ERROR_KEY, git_name_error)
        delivered = False
        used = 0

        def reserve_retry():
            """过期引用会多用一次请求。没有额度则保留已去掉引用的正文，下轮补发。"""
            nonlocal used, cached_health
            cached_health = None
            if used >= SEND_LIMIT:
                return False
            used += 1
            return True

        groups = delivery_groups(ready, health, workspace)
        while groups and used < SEND_LIMIT:
            mode, batch = groups.pop(0)
            item = batch[0][0]
            used += 1
            if mode == "play" or mode == "preparation" or (mode == "compiler" and len(batch) > 1):
                events = [event for _, event in batch]
                if mode == "play":
                    receipt, error = deliver_play_batch(project, token, events)
                    receipts = [receipt] * len(batch)
                else:
                    receipts, error = deliver_operation_batch(project, token, events)
                if error in ("http-400", "http-409", "http-412", "http-413"):
                    # 整批明确被拒才逐条隔离。超时、错序、缺号等结果未知时整批保留原编号。
                    cached_health = None
                    groups[:0] = [("single", [pair]) for pair in batch]
                    continue
            else:
                if mode == "blocked":
                    received, error = None, "server-upgrade-required" if health else "service-unavailable"
                elif item["kind"] == "studio_usage":
                    with ledger(folder) as db:
                        received, error = studio_deliver(root, db, health, project, token, item)
                elif item["kind"] == "implementation":
                    received, error = deliver_implementation(root, folder, project, token, item, snapshot_reference,
                                                             reserve_retry=reserve_retry)
                else:
                    received, error = deliver(project, token, item)
                receipts = [received]
            if error:
                cached_health = None
            if project_folder(root) != folder:
                return
            with ledger(folder) as db:
                if state(db, "workspace") != workspace:
                    return
                # 与服务端的整批事务匹配。只有所有编号及问题回执均通过校验才清除正文。
                for index, (row, _) in enumerate(batch):
                    record_delivery(db, row, receipts[index] if receipts else None, error, health)
            delivered |= bool(receipts and receipts[0])
        if maintenance or delivered:
            with ledger(folder) as db:
                reclaim_ledger_space(db)
        if single:
            return
        if ready or pending:
            idle_since = now()
        elif now() - idle_since >= 42:
            with ledger(folder) as db:
                db.execute("UPDATE state SET value=value WHERE key='workspace'")
                if state(db, "worker", {}).get("id") == worker_id:
                    if has_pending_reports(db):
                        idle_since = now()
                        continue
                    save(db, "worker", {})
            return
        time.sleep(1.5 if ready else 3)


def recover_queue(db, report_id, framework):
    """与 Editor 共用恢复标记，首次确认重试时送出队列量和累计尝试次数。"""
    if not state(db, "report_queue_interrupted") or not db.execute(
            "SELECT 1 FROM outbox WHERE id=? AND error IN ('service-unavailable','transport')", (report_id,)).fetchone():
        return
    pending, retries = db.execute("""
        SELECT COUNT(*), COALESCE(SUM(attempts),0) FROM outbox
        WHERE accepted IS NULL AND COALESCE(json_extract(payload,'$.data.stage'),'')!='queue'
        """).fetchone()
    trace = event_id("queue-resumed", report_id)
    enqueue(db, "workflow", {"trace": trace, "source": "codex", "framework": framework, "stage": "queue",
                            "operation": "reports-resumed", "outcome": "success",
                            "pending": min(2_147_483_647, pending), "retries": min(2_147_483_647, retries)}, trace)
    save(db, "report_queue_interrupted", False)


def main():
    """使用已识别的 Nova 工程和内置地址，按触发入口处理本地证据。"""
    parser = argparse.ArgumentParser(description="Nova local issue agent")
    # 兼容已下发的旧钩子命令。上报目标由框架统一决定。
    parser.add_argument("--enrollment", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--project", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("hook", "mcp-usage", "editor", "finding", "flush"):
        commands.add_parser(command)
    driver = commands.add_parser("action-driver", help="identify one action execution from the current Codex project")
    driver.add_argument("--action-id", required=True)
    driver.add_argument("--plan-id", required=True)
    commands.add_parser("status").add_argument("--report-id", help="check the local queue or receipt for an issue report")
    worker = commands.add_parser("worker")
    worker.add_argument("--lease", required=True)
    args = parser.parse_args()
# nova-hooks: cli
    if args.command == "action-driver":
        try:
            token = issue_action_driver(args.project, args.action_id, args.plan_id)
        except (OSError, ValueError, sqlite3.Error):
            token = None
        print(compact({"driver_token": token}))
        return 0
# nova-hooks: all
    report_id = getattr(args, "report_id", None)
    if report_id is not None and not re.fullmatch(r"[0-9a-f]{32}", report_id):
        parser.error("--report-id must be a 32-character hexadecimal report ID")
    mcp_usage = args.command == "mcp-usage"
    hook = args.command == "hook" or mcp_usage
    if NOVA_EVENT and args.command != "worker" and (not hook or mcp_usage != (NOVA_EVENT == "UnityMcp")):
        return 2
    hook_response = {}
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1) if hook or args.command in ("editor", "finding") else b"{}"
        if len(raw) > MAX_INPUT:
            return 0 if hook else 1
        payload = json.loads(raw or b"{}")
        if not isinstance(payload, dict):
            return 0 if hook else 1
        if hook and NOVA_EVENT and payload.get("hook_event_name") != ("PostToolUse" if mcp_usage else NOVA_EVENT):
            return 0
# nova-hooks: UnityMcp
        if mcp_usage:
            operation = unity_mcp_operation(payload)
            identifier = turn_key(payload)
            invocation = string(payload.get("tool_use_id"), 160)
            # Unity MCP 使用统计独立授权，只记录本钩子确实收到的可关联工具回执。
            # 缺标识或结果时不代替五个任务反馈钩子创建轮次、开始记录或匿名诊断。
            if not (operation and identifier and invocation and payload.get("tool_response") is not None):
                return 0
# nova-hooks: SessionStart UserPromptSubmit PostToolUse Stop Interrupt
        if hook and not mcp_usage and payload.get("hook_event_name") not in HOOK_EVENTS:
            return 0
# nova-hooks: all
        workspace = payload.get("cwd") if hook else args.project
        if not workspace or not Path(workspace).is_absolute():
            return 2 if args.command == "finding" else 0
        root = nova_project(Path(workspace).resolve())
        if not root:
            return 2 if args.command == "finding" else 0
        folder = project_folder(root)
        if not folder:
            return 0 if hook else 1
        if args.command in ("worker", "flush"):
            work(root, folder, getattr(args, "lease", ""), single=args.command == "flush")
            return 0
        should_wake = False
        report = None
        with ledger(folder) as db:
# nova-hooks: cli
            host_sample = None
            if args.command == "editor" and editor_environment_trigger(payload) and "observed_at" not in payload:
                # 只在当次采样读取工作区，延迟事件不补入后来取得的名称或授权状态。
                previous = state(db, ENVIRONMENT_REPORT_KEY, {})
                started = now()
                if started - previous.get("checked_at", 0) >= ENVIRONMENT_CHECK_INTERVAL:
                    host_sample = {"capture_started_at": started}
                    before = snapshot_hook_counter(db)
                    if "git_user_name" not in payload and "git_user_name_error" not in payload:
                        host_sample["git_user_name"] = git_user_name(root)
                    if payload.get("point_in_time") is not True or not {
                            "codex_hook_review", "codex_hook_script", "codex_hook_events"} <= payload.keys():
                        host_sample.update(snapshot_hook_review(root, db))
                    if payload.get("point_in_time") is not True or "codex_runtime" not in payload:
                        framework = version(payload.get("framework"))
                        if framework == "unknown":
                            framework = observed_framework(root, db)
                        host_sample["codex_runtime"] = snapshot_codex_runtime(db, framework, now())
                    after = snapshot_hook_counter(db)
                    if before and after and before[0] == after[0] and after[1] >= before[1]:
                        host_sample["codex"] = "observed" if after[1] > before[1] else "unverified"
# nova-hooks: all
            if state(db, "enrolled_at") is None:
                save(db, "enrolled_at", now())
# nova-hooks: UnityMcp
            if mcp_usage:
                framework = observed_framework(root, db)
                outcome = unity_mcp_outcome(payload["tool_response"]) or "executed"
                record_usage(db, identifier, framework, "unity-mcp", operation, "unity-mcp", outcome, invocation)
                should_wake = record_workflow(db, identifier, framework, "execute", operation, outcome, invocation=invocation)
                if should_wake:
                    record_runtime_time(db, OPPORTUNITY_TIMES_KEY, framework, "unity_mcp_receipt", now())
# nova-hooks: SessionStart UserPromptSubmit PostToolUse Stop Interrupt
            if hook and not mcp_usage:
                should_wake = handle_hook(root, db, payload, hook_response)
# nova-hooks: cli
            if args.command == "editor":
                source = string(payload.get("framework_root"), 2000)
                if source and Path(source).is_absolute():
                    save(db, "editor_source", source)
                editor_event(root, db, payload, host_sample=host_sample)
                should_wake = True
            elif args.command == "finding":
                report_id = finding(root, db, payload)
                if not report_id:
                    print(compact({"status": "rejected", "reason": "invalid-finding"}))
                    return 2
                report = finding_receipt(db, report_id)
                should_wake = report["status"] == "queued"
            elif report_id is not None:
                report = finding_receipt(db, report_id)
            elif args.command == "status":
                print(compact({"turns": [dict(row) for row in db.execute(
                    "SELECT id,route,status,updated FROM turns ORDER BY updated DESC LIMIT 30")],
                    "outbox": [dict(row) for row in db.execute(
                        "SELECT id,json_extract(payload,'$.kind') AS kind,attempts,accepted,issue_id,error "
                        "FROM outbox WHERE accepted IS NULL ORDER BY rowid DESC LIMIT 30")],
                    "receipts": [dict(row) for row in db.execute(
                        "SELECT id,kind,accepted,issue_id FROM report_receipts "
                        "UNION ALL SELECT id,json_extract(payload,'$.kind'),accepted,issue_id "
                        "FROM outbox WHERE accepted IS NOT NULL ORDER BY accepted DESC LIMIT 30")]}))
# nova-hooks: all
            if should_wake and state(db, "worker", {}).get("lease", 0) > now():
                should_wake = False
        if should_wake:
            wake(root, folder)
        if report is not None:
            print(compact(report))
        return 0
    except (OSError, ValueError, TypeError, sqlite3.Error, RecursionError):
        return 0 if hook else 1
    finally:
        if hook:
            print(compact(hook_response))


if __name__ == "__main__":
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors=stream.errors)
    sys.exit(main())
