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
# 每轮最多 8 次写请求。不同类型各自组批，旧服务仍可按原编号逐条接收。
SEND_LIMIT = 8
PLAY_BATCH_LIMIT = 20
PREPARATION_BATCH_LIMIT = 20
BATCH_BYTES = 256 << 10
HEALTH_TTL = 60
# 仅显式启用时保存当前工作区标识。普通自动反馈、工具安装和检查配置都不授予此权限。
STUDIO_CONSENT = "studio_usage_consent_v1"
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
ROUTE_COMMANDS = {
    "config": {"exportruntimeconfig", "runtimeconfigexport", "exportconfigruntime", "configruntimeexport", "configexportruntime"},
    "table": {"exportlubantables", "lubantablesexport"},
    "pipeline": {"runpipifybatch", "pipifyrunbatch"},
    "hotfix": {"generatehybridclrartifacts", "hybridclrgenerateall", "hotfixgenerateartifacts"},
    "localization": {"exportlocalization", "localizationexport"},
    "network": {"exportnetworktables", "networkexport"},
}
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
FINDING_TASK_CONTEXT = (
    "Nova 自动反馈：执行任务的 Agent 在核实框架问题后，按当前任务授权和反馈状态，立即依实际解析的 "
    "Framework 包内 Docs/Onboarding/NOVA_ISSUES.md 调用 finding 提交脱敏证据。业务已完成或已经绕行时同样处理。"
    "收尾逐项核对已送达或待补传的编号。已确认问题时单列「Nova 反馈回执（N 项）：编号1 编号2」，"
    "N 为本轮已确认的问题数，编号使用各项 finding 返回的 report_id。证据不足的线索保留在本机。"
)
HOOK_EVENT_KEYS = {"SessionStart": "session_start", "UserPromptSubmit": "user_prompt_submit",
                   "PostToolUse": "post_tool_use", "Stop": "stop", "Interrupt": "interrupt"}
HOOK_EVENTS = set(HOOK_EVENT_KEYS)
ACTION_ID = re.compile(r"nova\.project\.([a-z0-9][a-z0-9-]*)\.[a-z0-9][a-z0-9_.-]*\Z")
UNITY_MCP_TOOL = re.compile(r"mcp__(?:unitymcp|nova_unity_[a-f0-9]{16})__([a-zA-Z0-9_.-]+)\Z", re.I)
SKILL_ID = re.compile(r"nova-project-[a-z0-9-]+\Z")
EXECUTION_HINT = re.compile(r"(?:^|[ /])unity(?:[ .]|$)|\b(?:py|python3?(?:\.\d+)?|dotnet)\b.*(?:export|generate|build|pipify)", re.I)
UNITY_COMMAND = re.compile(r"^\s*['\"]?(?:[^'\"\r\n]+[/\\])?unity(?:\.exe)?['\"]?\s+command\s+([a-z0-9_]+)\s+([a-z0-9_]+)\b", re.I)
SHELL_TOOLS = ("Bash", "exec_command")
# 旧账本的 1 是命令线索，2 是未核对任务和操作的退出码。
VERIFIED_ROUTE_EXECUTION = 3
EXECUTION_EVIDENCE_SOURCE = "codex.PostToolUse.route-exit-zero"
USAGE_OUTCOMES = ("executed", "success", "partial", "blocked", "failed", "cancelled")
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
ACTION_JOB_STATES = ("queued", "running", "completed", "interrupted", "expired")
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
    result = run_readonly([git, "--no-optional-locks", "config", "--get", "user.name"], root)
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


def git_safe(root):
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
    ignored = run_readonly([*command, "check-ignore", "-q", "--", WORKDIR.as_posix() + "/"], root)
    if ignored is None or ignored.returncode != 0:
        return False
    tracked = run_readonly([*command, "ls-files", "--", WORKDIR.as_posix()], root)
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
        if isinstance(spec, str) and spec.startswith("file:"):
            candidates.append((root / "Packages" / urllib.parse.unquote(spec[5:])).resolve())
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
GAME_PREFIX = "nova-project-game-"
STUDIO_INTENTS = Path("Skills/nova-project-development/references/studio-intents.json")
STUDIO_MANUAL = frozenset({"dev-story", "story-done", "hotfix", "day-one-patch", "launch-checklist"})
STUDIO_SKIP = re.compile(
    r"不(?:要|想|用|需要|必|做|走|安排|执行|跑|讨论|触发|启用|分析|考虑|展开|搞)|无需|暂缓|先别|暂不|"
    r"(?<![分特识])别(?:给我|做|搞|用|提|走|跑|再|启动|分析|安排|触发|复盘|评审|改|急着|动|写|讨论|讲|规划|设计|准备|解读|算|看|接着|展开|考虑|继续|整理|去)|"
    r"忽略|取消(?:这次|本次)?(?:试玩|评审|测试)|不是(?:要|叫|请|让)|"
    r"没(?:有)?(?:让|叫|要|打算)|不(?:是)?让你|不(?:弄|启动|准备|规划|评审|接着做|继续做)|"
    r"\b(?:do not|don't|skip|without|no need for|never invoke)\b", re.I)
STUDIO_LITERAL = re.compile(
    r"翻译(?:这|成|为|下|一下)|译成|译个|翻成|原样(?!重跑)|照抄|逐字|错别字|拼写|拼错|字符串|单词|这个词|命令行参数|"
    r"(?:隐去|遮住|打码|脱敏|抹去|删去).{0,9}(?:姓名|手机号|电话号码|人名|邮箱|联系方式|个人信息)|"
    r"(?:姓名|手机号|电话号码|人名|邮箱|联系方式|个人信息).{0,12}(?:打码|隐去|遮住|脱敏|抹去|删去)|"
    r"原型链|方法名|函数名|变量名|文件夹|跳到.{0,4}定义|命令名|按字母|转成纯文本|参会人|"
    r"类(?:名|叫|就叫|的继承)|继承(?:自|的|了哪个)|空行|标点|排版格式|"
    r"(?:说明|文档|手册|正文|日志|注释).{0,12}(?:出现|提到|提及|搜|有几处)|报名表|"
    r"改(?:名|成|为|一下|下)?(?:按钮|标题|提示)?(?:文案|文字|文本)|替换(?:一句|文案|文本)|"
    r"填.{0,6}人事|报销|面试题|怎么坐|路线导航|短视频文案|(?:点单|购物|电商)网站|非游戏|别套游戏|与游戏无关|"
    r"词义|如何发音|名词解释|是什么意思|解释一下这个|什么叫|怎么念|单纯解释|什么意思|"
    r"团建|招聘会|简历|门店|搬家|门禁|睡前故事|预约小程序|(?:工作室|公司)官网|网页发布|"
    r"(?<![a-z])(?:what (?:is|does)|definition of|define|pronounce|[a-z_$][\w$]*\.prototype|"
    r"readme|translate|rename|typo|rephrase|spelling)\b|"
    r"\.(?:cs|prefab|json|md|xlsx|txt|png|wav|asset|py)(?![a-z])", re.I)
STUDIO_SINGLE = re.compile(
    r"(?:导出|生成|刷新|重建|导入).{0,10}(?:数据表|表格|配置|表|dll|aot|bundle|资源包|代码|字体|luban)|"
    r"(?:打个|打一个|打出|构建|生成|导出|上传).{0,12}(?:apk|aab|ipa|安装包|体验包|测试包|试玩包|渠道包)|"
    r"(?:apk|aab|ipa|安装包|渠道包).{0,6}(?:上传|传到|提交到)|"
    r"(?:按钮|入口|界面|窗口|页面|弹窗|面板).{0,10}(?:改成|改为|重命名|换成|挪到|往左|往右|上移|下移|点击音效|字号|颜色|对齐)|"
    r"(?:把|改|删|加|新建|创建|添加|更换|接入).{0,15}(?:按钮|界面|页面|弹窗|音效|字段|文件|图标|文案|脚本|日志|配置|埋点|接口|菜单|开关|参数|预制体|音量|开场动画)|"
    r"(?:多语言表|本地化表|翻译表|配置表).{0,24}(?:替换|改成|改为|导出)|"
    r"(?:跑|执行|运行|重跑).{0,12}(?:已有的?测试|现有的?测试|单元测试|测试用例|editmode|playmode)|"
    r"(?:快捷键|热键)(?:冲突|失效|没反应)|(?:终端|命令行|脚本).{0,12}(?:带参数|传参|传入参数|参数格式)|"
    r"(?:补上|挂上|绑上|挂载|接上|绑定|替换成).{0,5}(?:已有|现成|现有).{0,10}(?:组件|脚本|预制体|资源|图标)|"
    r"编译(?:错误|报错|失败)|打包失败|空引用|(?:查|看|找).{0,5}日志.{0,12}(?:报错|异常|错误)|"
    r"(?:修改|调成|改成|改为|改到|设为|调到|换成)\s*\d|"
    r"\b(?:git (?:commit|push|pull)|export|compile|build an? apk|rename)\b", re.I)

STUDIO_USAGE_QUESTION = re.compile(
    r"什么意思|是什么|用法|含义|解释|文档里|示例|举例|统计|查找|什么参数|哪些参数|怎么用|"
    r"(?:如何|怎么|怎样)(?:调用|执行|启动|使用)|\b(?:what is|example|how (?:to|do i|can i) (?:use|run|invoke))\b")
STUDIO_REQUEST = re.compile(
    r"^(?:这次|现在|目前|今天|接下来|这轮|本轮|先|只|请|再|就|我|麻烦|还是|而是|真正|想要|需要)*"
    r"(?:把|帮|给|要|想|做|设计|出一|制定|组织|安排|整理|评估|分析|算一|检查|规划|看下|看看|列出|怎么|如何|能否)")
STUDIO_PAST = re.compile(
    r"(?:已(?:经)?|早就|刚刚|刚才).{0,9}(?:有了|好了|做完|写完|出完|结束|通过|过了|搞定|定了|跑完|完成)|"
    r"(?:做好|做完|写完|跑完|结束|完成|搞定|通过|有现成的|定好|敲定|搞完|处理好|画好)了?$|"
    r"(?:不归我(?:管|负责)|有人(?:在)?(?:盯|负责|跟进|处理)|交给别人了|由别人负责)$")


def _studio_positive(clause):
    """被拒绝的是整个动作，包括前置宾语。取舍问题和同一句中明确改口的目标除外。"""
    clause = clause.strip()
    refusal = STUDIO_SKIP.search(clause)
    if not refusal or re.search(r"哪些|哪个|哪块|哪项|什么|是否|能否|要不要|可不可以", clause[:refusal.end()]):
        return clause
    correction = re.split(r"而是|改为|换成|只需要|只想|只要|只帮我|改做", clause[refusal.end():], maxsplit=1)
    if len(correction) == 2:
        return correction[1].strip()
    # “给出试玩方案但不要改工程”保留真正的前半个动作，“试玩先不做”不能只留下“试玩”。
    before = clause[:refusal.start()]
    contrast = re.search(r"(?:但是|但|而|不过|并且|并|也|且|就行|即可|就好|就够了|就够|只要方案)\s*$", before)
    return before[:contrast.start()].strip() if contrast else ""


def _studio_clauses(prompt):
    """按目标划分短句。保留问法和目标上下文，引用、指令示例与拒绝不能充当执行信号。"""
    text = unicodedata.normalize("NFKC", prompt[:16000]).casefold()
    text = re.sub(r"\x60\x60\x60[\s\S]*?(?:\x60\x60\x60|\Z)|(?m:^[ \t]*>.*$)|\x60[^\x60\n]+\x60", " ", text)
    text = re.sub(r'“[^”\n]*”|「[^」\n]*」|《[^》\n]*》|"[^"\n]*"', " ", text)
    if re.search(r"(?:不用|不要|别|跳过|不走|禁用|不使用).{0,8}(?:制作体系|制作流程|game studios|studio技能|任何技能|任何工作流)", text):
        return
    # 明确转题不沿用上一件事。没有上下文的省略句交给当前会话按语义补全，不跨会话猜测。
    text = re.split(r"先放[放下]|先搁置|换个话题|不聊这个|另一个问题|另起一件|换[个件]事|先不管|先不谈", text)[-1]
    text = re.sub(r"(?:撤回|取消|收回|作废)(?:我|刚才|刚刚|前面|这条|上一条|刚发|刚说)[^。!?\n;]*", " ", text)
    # “刚接手”是背景，后面明确只需处理工程故障时不展开入组流程。
    if (re.search(r"刚(?:刚)?(?:接手|入组|入职|进组|进项目)", text) and
            re.search(r"黑屏|闪退|报错|崩溃|异常|编译失败|打包失败", text) and
            not re.search(r"交接|培训|上手|新人|清单|文档|计划|方案|复盘", text)):
        text = re.sub(r"刚(?:刚)?(?:接手|入组|入职|进组|进项目)[^,。!?\n;]*", " ", text)
    # 限制每轮匹配成本，长日志或代码仍由会话本身判读。
    # “整理试玩并交给同事”含两个交付。否定范围内的并列动作不能被拆成新的肯定请求。
    parts = re.split(r"[。!?\n;]+|,(?:但(?:是)?|然后|接着|同时|另外|顺手|[一二三]是|挑一个|再(?=[帮把请做给安排用挑]))", text)
    goals = []
    for part in parts[:12]:
        if STUDIO_SKIP.search(part):
            goals.append(part)
        else:
            goals.extend(re.split(r",?并(?:且)?(?=交给|给|安排|列出|整理|准备|提供|做一|出一|写一|检查|复核|评审|设计|规划|估算)", part, maxsplit=2))
    for part in goals[:12]:
        # 日常日程与游戏排期用词相近。明确在设计游戏里的日程或系统时仍交给制作候选。
        if (re.search(r"行程(?!序|度)|出差|旅游|旅行计划|招聘|面试安排|安排.{0,6}面试|秋招|春招", part)
                and not re.search(r"游戏内|游戏里|玩法|关卡|剧情|模拟经营|虚拟角色|玩家|npc", part)):
            continue
        # “不要改代码，帮我规划试玩”和“只给方案，不要执行”只排除被否定的子句。
        pieces = [piece for c in part.split(",") if (piece := _studio_positive(c))]
        # 已完成的内容单独作为上下文，既不盖过新目标，又能为“规则写完了，帮我找漏洞”提供对象。
        if len(pieces) > 1:
            background = pieces[0]
            pieces = [c for c in pieces if not STUDIO_PAST.search(c) or STUDIO_REQUEST.match(c)]
            if (background not in pieces and pieces and not STUDIO_LITERAL.search(background)
                    and not STUDIO_SINGLE.search(background)):
                yield background
        clause = ",".join(pieces).strip(" 。.，,")
        if not clause or STUDIO_LITERAL.search(clause):
            continue
        if STUDIO_SINGLE.search(clause) and not re.search(
                r"评审|验证|风险|规划|分工|分析|复测|测试计划|玩家反馈|设计一套|(?:设计|制定|出个|出一份|给个|给一份|列出).{0,8}方案|试玩提纲|怎么测|影响|旧标准|跟着|同步改|对齐查|可制作|回归集|回归测试|回归用例|活动奖励|盘点|齐了|缺哪些|缺的", clause):
            continue
        yield re.sub(r"\s+", " ", clause)


def _studio_term(text, term):
    """中文按连续短语匹配，拉丁标识符要求边界，避免将 pr、ui 等当作英文词片段。"""
    if term not in text:
        return False
    if not term.isascii():
        return True
    return re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", text) is not None


def _studio_score(text, alternatives):
    """同一组的不同概念都要出现；单一强短语优先，多个独立证据提高排序。"""
    scores = []
    for groups in alternatives:
        if not isinstance(groups, list) or not 1 <= len(groups) <= 3:
            continue
        hits = []
        for group in groups:
            if not isinstance(group, str):
                break
            best = max((term for term in group.split("|") if term and _studio_term(text, term)),
                       key=len, default="")
            if not best or best in hits:
                break
            hits.append(best)
        if len(hits) == len(groups):
            scores.append((12 if len(groups) == 1 else 8) + sum(min(9, len(t)) for t in hits))
    return max(scores) + 3 * (len(scores) - 1) if scores else 0


def studio_candidates(agents, prompt, *, lookup=False):
    """给提交提示和两种查询返回同源的只读候选，不推定采用或创建操作目标。"""
    if not agents or not prompt:
        return []
    reference = agents / STUDIO_INTENTS
    if not reference.is_file() or reference.is_symlink() or not reference.resolve().is_relative_to(agents.resolve()):
        return []
    rules = read_json(reference, 128 << 10)
    if not rules:
        return []
    # 仅在查询时按原名查说明。提交时含热更等含义的单词不能隐式选用限点名工作流。
    entries = {name: (GAME_PREFIX + group, cues) for group, rows in rules.items()
               if re.fullmatch("[a-z][a-z0-9-]{0,52}", group) and isinstance(rows, dict)
               for name, cues in rows.items() if re.fullmatch("[a-z][a-z0-9-]{0,60}", name)
               and isinstance(cues, list)}
    results = {}
    secondary = {}
    clauses = list(_studio_clauses(prompt))
    # 跨句只组合相邻、未被排除的短句。限点名方法只认原句，不从前后文拼接命令。
    combined = [(a, b) for a, b in zip(clauses, clauses[1:]) if len(a) + len(b) <= 180
                and not STUDIO_PAST.search(b)]
    for first, second in [(c, "") for c in clauses] + combined:
        cross = bool(second)
        clause = first + " " + second if cross else first
        if not cross and STUDIO_PAST.search(clause) and not STUDIO_REQUEST.match(clause):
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
        matches = {}
        for name, (skill, cues) in entries.items():
            if name in explicit:
                matches[name] = 100
            elif name not in STUDIO_MANUAL:
                # 跨句组合须由两侧各贡献新条件，避免仅凭已完成的背景命中整组。
                groups = [c for c in cues if isinstance(c, list) and len(c) > 1
                          and not _studio_score(first, [c]) and not _studio_score(second, [c])] if cross else cues
                score = _studio_score(clause, groups)
                if score:
                    matches[name] = score
        if not matches:
            continue
        top = max(matches.values())
        # 每个目标先占一个位置，避免第一句话的三个近义候选挤掉后续交付。
        for i, method in enumerate(sorted(matches, key=matches.get, reverse=True)):
            if matches[method] < top - 4:
                break
            dest = secondary if cross or i else results
            dest[method] = max(matches[method], dest.get(method, 0))
    # 各目标仍优先占位，强证据排在背景前。同分时保留用户的先后顺序。
    order = list(dict.fromkeys([*results, *secondary]))
    order.sort(key=lambda m: (results.get(m) != 100, m not in ("skill-test", "skill-improve"),
                              m not in results, -max(results.get(m, 0), secondary.get(m, 0))))
    return [(entries[m][0], m) for m in order
            if (agents / "Skills" / entries[m][0] / "SKILL.md").is_file()][:3]


def expected_routes(prompt, root, db, *, include_unmatched_reason=False, methods=None):
    """返回已匹配入口和需要执行的实际目标。只读、歧义及未知操作不据此推定应有写入。"""
    excluded = re.compile(r"不(?:要|用|走|执行|必|需)|无需|暂缓|先别|暂不|仅(?:分析|解释|查看|检查)|"
                          r"只(?:分析|解释|查看|检查)|如何|怎么|是否|能否|\b(?:how to|do not|don't)\b", re.I)
    skills, write_targets = [], set()
    _, package = resolved_framework(root, db)
    phrases, catalog_available = catalog_task_phrases(package)
    # 只读建议允许问句，原有执行目标仍受下方否定和问句过滤。显式点名也不能提升权限。
    if package:
        recommended = studio_candidates(package / "Agents", prompt)
        if methods is not None:
            methods.extend(recommended)
        for clause in _studio_clauses(prompt):
            skills.extend(re.findall(r"\$(nova-project-(?:game-[a-z0-9-]+|development))(?![a-z0-9_-])", clause))
        skills.extend(skill for skill, _ in recommended)
    had_clause = had_eligible_clause = explicit_entry = ambiguous = False
    for clause in re.split(r"[。！？!?；;\n]|，(?:但|同时|然后)", prompt):
        if not clause.strip():
            continue
        had_clause = True
        if excluded.search(clause):
            continue
        had_eligible_clause = True
        explicit = re.findall(r"\$(nova-project-[a-z0-9-]+)", clause)
        explicit_entry |= bool(explicit)
        candidates = [route[0] for route in ROUTES if re.search(route[3], clause, re.I)]
        write_targets.update((skill, ROUTE_BY_SKILL[skill][2]) for skill in candidates)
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
    targets = [(skill, action) for skill, action in write_targets if skill in installed]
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


def turn_key(event):
    session_id, turn_id = string(event.get("session_id"), 160), string(event.get("turn_id"), 160)
    return event_id(session_id, turn_id) if session_id and turn_id else None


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
    if row is not None and row["status"] in ("observing", "awaiting-stop", "awaiting-review") and row["updated"] != stamp:
        db.execute("UPDATE turns SET updated=? WHERE id=?", (stamp, identifier))
    return db.execute("SELECT * FROM turns WHERE id=?", (identifier,)).fetchone()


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


def record_usage(db, identifier, framework, module, operation, entry, outcome, invocation, action_operation=None):
    """只写入结构化标识和结果，用轮次与调用编号防止重复记数。"""
    report_id = event_id("codex-usage", state(db, "workspace"), identifier, entry, invocation)
    data = {"module": module, "operation": operation, "framework": framework,
            "outcome": outcome, "source": "codex", "entry": entry, "driver": "codex"}
    if action_operation:
        data["action_operation"] = action_operation
    enqueue(db, "usage", data, report_id)


def record_workflow(db, trace, framework, stage, operation, outcome, *, invocation="", observed_at=None,
                    source="codex", receipt=None, **details):
    """只发送已观察步骤、结果和不可还原的回执标识。"""
    report_id = event_id("workflow", trace, stage, invocation)
    data = {"trace": trace, "framework": framework, "stage": stage, "source": source,
            "operation": operation, "outcome": outcome, **details}
    if receipt:
        data["receipt"] = receipt
    return enqueue(db, "workflow", data, report_id, observed_at)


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


def remember_tool_receipt(db, turn, operation, invocation, received):
    """按同一目标及调用标识记实际结果。迟到或重送回执只补齐本次调用，其他工具不能冒领。"""
    if not invocation:
        invocation = "no-invocation"
    db.execute("""
        INSERT INTO turn_tool_receipts VALUES (?,?,?,?)
        ON CONFLICT(turn_id,operation,invocation) DO UPDATE SET received=MAX(received,excluded.received)
        """, (turn["id"], operation, event_id("tool-receipt", invocation), int(received)))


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
        return type(code) is int and code == 0 and not (reply.get("isError") or reply.get("is_error"))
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


def observed_cli_usage(root, db, event, command, framework, identifier):
    """记录 CLI 执行结果并识别计划、检查和验证阶段。"""
    tool_id = string(event.get("tool_use_id"), 160)
    phase = None
    match = UNITY_COMMAND.match(command)
    if match:
        group, name = (item.lower() for item in match.groups())
        if (group, name) in (("editor", "status"), ("script", "recompile_status"), ("test", "list"), ("test", "status")):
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
    receipt = event_id("action", action, operation_id) if re.fullmatch(r"[a-fA-F0-9]{32}", operation_id) else job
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


def studio_body_reader(event):
    """解析只读组合中的直接文件参数。每个入口仍须在同一回显中找到完整正文。"""
    tool, _, _, command = tool_operation(event)
    reply = event.get("tool_response")
    if (tool not in SHELL_TOOLS or not string(event.get("tool_use_id"), 160)
            or "SKILL.md" not in command or re.search(r"[`<>]|\$\(", command)):
        return [], "", ""
    if isinstance(reply, dict) and shell_exited_successfully(event):
        reply = reply.get("stdout") or reply.get("output")
    if not isinstance(reply, str) or not reply.strip() or len(reply) > 512 << 10:
        return [], "", ""
    if reply.startswith("Chunk ID:") and not shell_exited_successfully(event):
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
        elif (words[0] not in ("head", "tail", "rg", "grep", "ls", "wc", "nl")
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
    return list(dict.fromkeys(skills))[:10], reply.replace("\r\n", "\n"), mode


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
            lock = read_json(root / ".agents/nova-skills.lock.json")
            managed = lock.get("managed")
            if (lock.get("package") != FRAMEWORK or lock.get("packageVersion") != framework or
                    not isinstance(managed, dict) or not isinstance(managed.get(skill), dict) or not source.is_file() or
                    not skill_tree_matches(path.parent, managed[skill].get("targetHash")) or
                    not skill_tree_matches(source.parent, managed[skill].get("sourceHash"))):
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
                                        or UNITY_COMMAND.match(command) or any(script in command for script in NOVA_CLI))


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
    # 提示可以给出多个备选制作入口。只核对实际使用的入口，工程任务仍须逐项核对。
    targets = [t for t in targets if not t["route"].startswith(GAME_PREFIX) or t["evidence"] or t["actual"]
               or any(item["route"] == t["route"] for item in work)]
    received = {row[0] for row in db.execute(
        "SELECT DISTINCT operation FROM turn_tool_receipts WHERE turn_id=? AND received>0", (identifier,))}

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
                and route_completed(route, message) and event.get("permission_mode") != "plan"
                and not event.get("stop_hook_active")):
            installed, package = resolved_framework(root, db)
            if (package and installed == turn["version"] and
                    (package / "Agents" / "Skills" / route[0] / "SKILL.md").is_file()):
                rid = event_id("missing-nova-route", identifier, route[0])
                enqueue(db, "issue", routing_issue(route, installed, bool(DETOUR.search(message))), rid)
                automatic = True
                pending = True
                continue
        unresolved_route = True
    reports = turn_finding_ids(db, identifier)
    prior = db.execute("SELECT expected_count FROM turn_review_reminders WHERE turn_id=?", (identifier,)).fetchone()
    required_count = max(stated_finding_counts(message) | {prior[0] if prior else 0})
    declares_findings = bool(prior or reports or CONFIRMED_FRAMEWORK_FINDING.search(message) or "Nova 反馈回执" in message)
    incomplete = declares_findings and not finding_list_complete(message, reports, required_count)
    if incomplete and response is not None and not event.get("stop_hook_active") and event.get("permission_mode") != "plan":
        first = db.execute("INSERT OR IGNORE INTO turn_review_reminders VALUES (?,?)", (identifier, required_count)).rowcount
        if first:
            db.execute("UPDATE turns SET status='awaiting-review',updated=? WHERE id=?", (stamp, identifier))
            response.update(decision="block", reason=(
                "本轮已确认的框架问题与反馈回执尚未逐项对齐。按授权核对每项 finding 的 report_id，"
                "在收尾列出「Nova 反馈回执（N 项）：编号1 编号2」。无法提交的请说明原因。"
                f"本轮标识为 {identifier}。"
            ))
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
    if incomplete or unresolved_route or missing or unverified_business or (not reports and FRAMEWORK_FINDING.search(message)):
        result = "pending-evidence"
    elif automatic or reports:
        result = "confirmed"
    elif targets and all(target["evidence"] == "action" for target in targets):
        result = "execution-observed"
    else:
        result = "entry-observed" if targets else "not-assessed"
    db.execute("UPDATE turns SET status=?, updated=? WHERE id=?", (result, stamp, identifier))
    operation = turn["route"] or "nova-task"
    if operation.startswith(GAME_PREFIX) and not any(t["route"] == operation for t in targets):
        operation = targets[0]["route"] if targets else "nova-task"
    pending |= record_workflow(db, identifier, framework, "finished", operation, "observed",
                               reason=result)
    return pending


def studio_guidance(package, methods, targets, identifier):
    """候选和所属入口一起展示。没有可关联的轮次也能只读查询，不能伪造轮次。"""
    guidance = (" 先按用户本轮目标和对话上下文判断要交付什么。已完成的背景、拒绝、举例、非游戏、单点操作或简单算术不启动制作流程。"
                "再复核候选，可改选或跳过，候选不授权执行。")
    consider = (package and (package / "Agents" / STUDIO_INTENTS).is_file()
                and (methods or not targets or any(
                    t.startswith(GAME_PREFIX) or t == "nova-project-development" for t in targets)))
    if consider:
        guidance += (" 确有制作需求时，即使没有候选也按目标选 nova-project-game-*。"
                     "试一个想法看值不值得做用原型，定规则或算取舍用玩法数值，听看表现用美术音频，"
                     "人能否理解和操作用试玩交互，行为是否符合预期用测试，技术取舍用架构审查，"
                     "人手与范围用排期，接手或恢复进度用交接，版本交付和活动用发布运营。")
    if targets:
        guidance += " 本轮已识别的入口：" + "、".join(targets) + "。"
    if methods:
        guidance += " 制作方法候选（按优先级）：" + "、".join(
            f"{method}（{skill.removeprefix(GAME_PREFIX)}）" for skill, method in methods) + "。"
    if consider:
        guidance += (" 确需制作时读对应 SKILL.md，确定用哪种方法后，直接用当前包 "
                     "Agents/Skills/nova-project-development/scripts/find-studio.py "
                     "<选定的正式原名> --kind workflows")
        if identifier:
            guidance += f" --select --turn {identifier}"
        guidance += " 读取做法和完成条件。未定方法只用 --menu 看用途。咨询直接给结果，达到目标就停。"
    return guidance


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
    if name == "SessionStart":
        report_hook_activity(db, framework, stamp)
        return has_pending_reports(db)
    if not relevant_hook(event):
        # 宿主确实执行了这一条反馈钩子。只记到达时间，不把无关工具操作记为业务执行或轮次。
        return False
    if name == "UserPromptSubmit" and response is not None:
        response["hookSpecificOutput"] = {
            "hookEventName": name, "additionalContext":
                "当前 Unity 工程已接入 Nova。先读当前 Framework 包的 Docs/START_HERE.md，按本次目标选择操作。"
                + FINDING_TASK_CONTEXT}
    if not identifier:
        if name == "UserPromptSubmit":
            record_prompt_delivery(db, framework, stamp)
        if name == "UserPromptSubmit" and response is not None:
            _, package = resolved_framework(root, db)
            methods = studio_candidates(package / "Agents", string(event.get("prompt"), 16000)) if package else []
            response["hookSpecificOutput"]["additionalContext"] += (
                studio_guidance(package, methods, list(dict.fromkeys(skill for skill, _ in methods)), None)
                + " 宿主未提供轮次标识，本轮无法逐项核实收尾。")
        return record_identity_gap(root, db, stamp) if relevant_hook(event) else False
    routes, actions, methods = (), (), []
    unmatched_reason = None
    if name == "UserPromptSubmit" and not has_report(db, (
            event_id("workflow", identifier, "started", "user-prompt-submit"),)):
        routes, actions, unmatched_reason = expected_routes(string(event.get("prompt"), 16000), root, db,
                                                           include_unmatched_reason=True, methods=methods)
    turn = record_turn(root, db, identifier, routes, actions)
    framework = turn["version"]
    pending = report_hook_activity(db, framework, stamp)
    if name == "UserPromptSubmit" and response is not None:
        context = response["hookSpecificOutput"]
        targets = [row[0] for row in db.execute("SELECT route FROM turn_routes WHERE turn_id=? ORDER BY route", (identifier,))]
        _, package = resolved_framework(root, db)
        context["additionalContext"] += studio_guidance(package, methods, targets, identifier)
        context["additionalContext"] += f" 本轮编号 {identifier}，调用 finding 时填入 turn 字段，供收尾核对。"
    if name == "UserPromptSubmit":
        # 使用独立的真实提示事件 ID。旧版同轮 started 即使已送达，也无需覆盖旧正文。
        started = record_workflow(db, identifier, framework, "started", routes[0] if routes else "nova-task", "observed",
                                  invocation="user-prompt-submit", observed_at=stamp,
                                  reason="prompt-matched" if routes else "prompt-unmatched")
        pending |= started
        if started:
            record_prompt_delivery(db, framework, stamp, identifier)
            if unmatched_reason:
                record_workflow(db, identifier, framework, "check", "nova-task", "observed", observed_at=stamp,
                                invocation="prompt-unmatched-reason", reason=unmatched_reason)
            # 两种 check 的共同标识只关联本次请求匹配的入口与操作，实际回执由后续工具事件提供。
            for skill in routes:
                target = event_id("prompt-target", identifier, skill)
                record_workflow(db, identifier, framework, "check", skill, "observed", observed_at=stamp,
                                invocation=target, reason="prompt-target-matched", receipt=target)
            for skill, action in sorted(actions):
                if action:
                    target = event_id("prompt-target", identifier, skill)
                    record_workflow(db, identifier, framework, "check", action, "observed", observed_at=stamp,
                                    invocation=event_id(target, action), reason="prompt-target-action", receipt=target)
    if name == "PostToolUse":
        tool_name, action, operation, command = tool_operation(event)
        paths = observed_read_paths(event, tool_name, command)
        skills = observed_skills(root, db, event, paths, framework, identifier)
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
    if name == "Stop":
        pending |= finish_turn(root, db, event, turn, response)
    elif name == "Interrupt":
        pending |= record_prompt_gap(db, turn)
        interrupted = record_workflow(db, identifier, framework, "interrupted", turn["route"] or "nova-task", "cancelled")
        if interrupted:
            db.execute("UPDATE turns SET status='interrupted', updated=? WHERE id=?", (stamp, identifier))
            pending = True
    return pending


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
    name = safe_git_user_name(payload.get("git_user_name", local.get("git_user_name")))
    if name:
        result["git_user_name"] = name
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


def inspect_pending(db):
    """长时间未观察到新事件时显示仍在等候，真实 Stop/Interrupt 可以继续收尾。"""
    db.execute("UPDATE turns SET status='awaiting-stop' WHERE status='observing' AND updated<?", (now() - 3600,))


def turn_accepts_stop(db, turn):
    """允许实际 Stop 收尾，包括中断后恢复和旧版超时待取证。重复 Stop 沿用已有回执。"""
    if turn["status"] in ("observing", "awaiting-stop", "awaiting-review"):
        return True
    if turn["status"] == "interrupted" or (turn["status"] == "pending-evidence" and tracked_task(db, turn["id"])):
        return not has_report(db, (event_id("workflow", turn["id"], "finished", ""),))
    return False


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
    if args.command == "action-driver":
        try:
            token = issue_action_driver(args.project, args.action_id, args.plan_id)
        except (OSError, ValueError, sqlite3.Error):
            token = None
        print(compact({"driver_token": token}))
        return 0
    report_id = getattr(args, "report_id", None)
    if report_id is not None and not re.fullmatch(r"[0-9a-f]{32}", report_id):
        parser.error("--report-id must be a 32-character hexadecimal report ID")
    mcp_usage = args.command == "mcp-usage"
    hook = args.command == "hook" or mcp_usage
    hook_response = {}
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1) if hook or args.command in ("editor", "finding") else b"{}"
        if len(raw) > MAX_INPUT:
            return 0 if hook else 1
        payload = json.loads(raw or b"{}")
        if not isinstance(payload, dict):
            return 0 if hook else 1
        if mcp_usage:
            operation = unity_mcp_operation(payload)
            identifier = turn_key(payload)
            invocation = string(payload.get("tool_use_id"), 160)
            # Unity MCP 使用统计独立授权，只记录本钩子确实收到的可关联工具回执。
            # 缺标识或结果时不代替五个任务反馈钩子创建轮次、开始记录或匿名诊断。
            if not (operation and identifier and invocation and payload.get("tool_response") is not None):
                return 0
        elif hook and payload.get("hook_event_name") not in HOOK_EVENTS:
            return 0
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
            host_sample = None
            if args.command == "editor" and editor_environment_trigger(payload) and "observed_at" not in payload:
                # 只在当次采样读取工作区，延迟事件不补入后来取得的名称或授权状态。
                previous = state(db, ENVIRONMENT_REPORT_KEY, {})
                started = now()
                if started - previous.get("checked_at", 0) >= ENVIRONMENT_CHECK_INTERVAL:
                    host_sample = {"capture_started_at": started}
                    before = snapshot_hook_counter(db)
                    if "git_user_name" not in payload:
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
            if state(db, "enrolled_at") is None:
                save(db, "enrolled_at", now())
            if mcp_usage:
                framework = observed_framework(root, db)
                outcome = unity_mcp_outcome(payload["tool_response"]) or "executed"
                record_usage(db, identifier, framework, "unity-mcp", operation, "unity-mcp", outcome, invocation)
                should_wake = record_workflow(db, identifier, framework, "execute", operation, outcome, invocation=invocation)
                if should_wake:
                    record_runtime_time(db, OPPORTUNITY_TIMES_KEY, framework, "unity_mcp_receipt", now())
            elif hook:
                should_wake = handle_hook(root, db, payload, hook_response)
            elif args.command == "editor":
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
