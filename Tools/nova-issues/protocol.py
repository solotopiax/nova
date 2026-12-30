"""Validation for the ingestion and maintenance APIs."""

import json
from pathlib import Path
import re
import time

import studio_catalog
from snapshot_reasons import GIT_NAME_ERRORS, REVIEW_CAUSES, SCRIPT_CAUSES


class InvalidInput(ValueError):
    pass


INSPECTOR_EXPORTS = {
    "table": ("code", "data", "all"), "localization": ("text", "font"), "ui": ("code", "data", "all"),
    "sound": ("code", "data", "all"),
    "vibrate": ("emphasis-code", "emphasis-data", "emphasis-all", "custom-code", "custom-data", "custom-all"),
    "network": ("hostkey-code", "hostkey-data", "hostkey-all", "netcmd-code", "netcmd-data", "netcmd-all",
                "proto-file", "proto-all"),
}
INSPECTOR_OPERATIONS = tuple(f"editor.{domain}.export-{scope}" for domain, scopes in INSPECTOR_EXPORTS.items()
                             for scope in scopes)
MAINTAINER_ISSUE_STATES = ("open", "closed")
PRIORITIES = ("P0", "P1", "P2", "P3")
KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}\Z")
UUID = re.compile(r"[a-f0-9]{32}\Z")
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9.+-]{0,79}\Z")
SNAPSHOT_SCHEMA = 2
SNAPSHOT_FACT_LIMIT = 200
PLAY_BATCH_LIMIT = 20
PLAY_CALL_LIMIT = 500
PREPARATION_BATCH_LIMIT = 20
COMPILER_BATCH_LIMIT = 8
COMPILER_CONTEXT_FIELDS = ("origin", "error", "error_truncated", "lock", "assembly")
COMPILER_CONTEXT_OPTIONAL = ("error_redacted", "first_in_round")
COMPILER_CONTEXT_LIMIT = 48 * 1024
SNAPSHOT_CAPTURE_REASONS = ("startup", "periodic", "manual", "upgrade", "facts")
GITLAB_USERNAME = re.compile(r"[A-Za-z0-9_.-]{1,255}\Z")
APPLICATION_IDENTIFIER = re.compile(r"[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)+\Z")
PRIVATE_TEXT = re.compile(
    r"(?i)(\b(?:https?|ssh|file)://|\b[A-Z]:[\\/]|/(?:Users|home|private|tmp)/|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bbearer\s+\S+|"
    r"\b(?:api[_-]?key|access[_-]?token|password|secret)\s*[:=]\s*\S+)"
)


def obj(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(required) | set(optional):
        raise InvalidInput("请求字段不符合接口约定。")
    return value


def label(value, limit, *, empty=False):
    if not isinstance(value, str) or len(value) > limit or (not empty and not value.strip()):
        raise InvalidInput("文本缺失或超出长度限制。")
    if PRIVATE_TEXT.search(value) or any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise InvalidInput("请移除本机路径、地址或凭据。")
    return value.strip()


def key(value, pattern=KEY):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise InvalidInput("标识格式无效。")
    return value


def int_range(value, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise InvalidInput("数字不在允许的范围内。")
    return value


def enum(value, choices):
    if value not in choices:
        raise InvalidInput("字段值不受支持。")
    return value


def records(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise InvalidInput("列表格式或长度无效。")
    return value


HOOK_EVENTS = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "Interrupt", "UnityMcp")
HOOK_CONFIG_ABSENT = ("missing_file", "missing_hooks", "no_nova")
HOOK_CONFIG_UNREADABLE = ("invalid_json", "invalid_shape", "too_large", "unsafe_path", "access_denied", "io_error")
HOOK_PREPARATION = (
    "not_observed", "current", "updated", "no_repository", "git_unavailable", "git_timeout", "git_process_error",
    "config_path_conflict",
    "config_tracked", "custom_config", "invalid_config", "access_denied", "io_error", "script_path_conflict",
    "script_modified", "package_script_missing", "config_changed", "explicit_include", "exclude_unverified",
    "exclude_link", "not_ignored", "ledger_unavailable",
)
HOOK_REVIEW_REASONS = tuple(REVIEW_CAUSES)
HOST_EVENTS = ("session_start", "user_prompt_submit", "post_tool_use", "stop", "interrupt")
CODEX_OPPORTUNITIES = ("action_request", "unity_mcp_receipt")
RETRY_ERRORS = ("service-unavailable", "server-upgrade-required", "transport", "invalid-receipt",
                "http-401", "http-403", "http-429", "http-4xx", "http-5xx", "other")
HOST_STATES = ("ready", "disabled", "unapproved", "disabled_unapproved", "trust_unknown", "host_missing",
               "entry_mismatch", "host_duplicate", "definition_missing", "definition_duplicate",
               "probe_unavailable", "global_disabled", "project_untrusted", "project_layer_disabled", "project_config_error")
FEISHU_FAILURES = ("webhook-url-invalid", "message-empty", "transport-dns", "transport-connect", "transport-tls",
                   "transport-timeout", "transport-failed", "http-error", "response-invalid", "provider-rejected")
GENERATED_ACTIONS = {
    "nova.project.ui.export": "UI 导出", "nova.project.localization.export": "本地化导出",
    "nova.project.table.export": "Table 导出", "nova.project.sound.export": "声音导出",
    "nova.project.vibration.export": "振动导出", "nova.project.tracks.generate-registry": "Tracks 注册表生成",
    "nova.project.hotfix.refresh-game-dlls": "业务热更 DLL 刷新",
}
GENERATED_ACTION_REASONS = {
    "execute": ("exporter-failed", "source-changed", "output-mismatch", "config-mismatch", "verify-pending",
                "execute-exception", "artifact-capture-failed", "backup-mismatch", "backup-cleanup-failed", "postwrite-cancelled"),
    "verify": ("receipt-incomplete", "compile-evidence-mismatch", "compile-pending", "compile-failed", "reload-pending",
               "source-changed", "config-mismatch", "output-mismatch", "ownership-mismatch", "verify-exception",
               "type-mismatch", "backup-mismatch", "asset-import-pending"),
}
HOOK_EVENT_RESULTS = (
    "verified", "missing_entry", "definition_mismatch", "script_missing", "script_path_conflict",
    "script_digest_mismatch", "access_denied", "io_error",
)


def validate_hook_evidence(data):
    """只接收本次采样的固定原因码，校验原始配置观察、逐项结果和展示数量一致。"""
    if data.get("point_in_time") is not True:
        raise InvalidInput("钩子核对依据需要现场采集标记。")
    evidence = data["codex_hook_evidence"]
    obj(evidence, (), ("config", "prepare", "review", "script", "exit", *HOOK_EVENTS))
    if "review" in evidence:
        enum(evidence["review"], HOOK_REVIEW_REASONS)
        if data.get("codex_hook_review") != "unknown":
            raise InvalidInput("授权查询失败时应上报未能核实。")
    if "script" in evidence:
        enum(evidence["script"], tuple(SCRIPT_CAUSES))
        if data.get("codex_hook_script") != "unknown":
            raise InvalidInput("脚本检查失败原因与脚本状态不符。")
    if "exit" in evidence:
        code = evidence["exit"]
        if (evidence.get("review") != "probe_exit_nonzero" or not isinstance(code, str)
                or not re.fullmatch(r"-?[1-9][0-9]{0,9}", code) or not -(2**31) <= int(code) < 2**31):
            raise InvalidInput("授权检查进程退出码无效。")
    if evidence and evidence.keys() <= {"review", "script", "exit"}:
        return
    obj(evidence, ("config", "prepare"), ("review", "script", "exit", *HOOK_EVENTS))
    config = enum(evidence["config"], ("ready", *HOOK_CONFIG_ABSENT, *HOOK_CONFIG_UNREADABLE))
    enum(evidence["prepare"], HOOK_PREPARATION)
    status, counts = data.get("codex_hooks"), data.get("codex_hook_counts")
    if config == "ready":
        if not all(event in evidence for event in HOOK_EVENTS):
            raise InvalidInput("钩子逐项核对记录不完整。")
        added = sum(enum(evidence[event], HOOK_EVENT_RESULTS) == "verified" for event in HOOK_EVENTS)
        expected_status = "complete" if added == len(HOOK_EVENTS) else "incomplete"
    else:
        if any(event in evidence for event in HOOK_EVENTS):
            raise InvalidInput("该配置观察结果没有逐项核对依据。")
        if config in HOOK_CONFIG_UNREADABLE:
            if status is not None or counts is not None:
                raise InvalidInput("无法读取钩子配置时应省略追加状态和数量。")
            return
        added, expected_status = 0, "pending"
    if status != expected_status or counts != {"added": added, "expected": len(HOOK_EVENTS)}:
        raise InvalidInput("钩子状态或数量与本次核对依据不符。")


# 兼容队列中此前已经采集的 SSH 诊断。当前上报人只读取 git_user_name。
IDENTITY_STEPS = ("primary_system", "primary_git", "alternate_system", "alternate_git")
IDENTITY_CHECKS = ("health_unavailable", "reporting_unsupported", "reporting_disabled", "host_invalid", "probe_error")
IDENTITY_ATTEMPTS = ("verified", "client_unavailable", "same_client", "start_failed", "timeout", "host_key_changed",
                     "host_key_untrusted", "dns_failed", "connection_refused", "connection_unreachable",
                     "publickey_denied", "no_personal_greeting", "ssh_failed")


def validate_gitlab_identity(data):
    identity = data["gitlab_identity"]
    if data.get("point_in_time") is not True:
        raise InvalidInput("公司账号查询经过需要现场采样标记。")
    if isinstance(identity, dict) and identity.keys() == {"check"}:
        enum(identity["check"], IDENTITY_CHECKS)
        if "gitlab_username" in data:
            raise InvalidInput("查询未完成却附带了账号。")
        return
    obj(identity, ("primary_system",), IDENTITY_STEPS[1:])
    verified = False
    for step in IDENTITY_STEPS:
        if step not in identity:
            continue
        code = enum(identity[step], IDENTITY_ATTEMPTS)
        if verified or (step.endswith("_system") and code == "same_client"):
            raise InvalidInput("账号查询经过与 SSH 检查顺序不符。")
        if step.endswith("_git") and step.replace("_git", "_system") not in identity:
            raise InvalidInput("缺少对应站点的首选 SSH 检查。")
        verified = code == "verified"
    if verified != ("gitlab_username" in data):
        raise InvalidInput("账号查询结果与上报人不符。")


def validate_application_identifiers(identifiers):
    """快照和心跳共用平台与包名限制，不接收工程路径或任意文本。"""
    if not isinstance(identifiers, dict) or len(identifiers) > 3:
        raise InvalidInput("应用包名列表无效。")
    for platform, identifier in identifiers.items():
        key(platform)
        if not isinstance(identifier, str) or len(identifier) > 255 or not APPLICATION_IDENTIFIER.fullmatch(identifier):
            raise InvalidInput("应用包名格式无效。")


def validate_snapshot(data):
    """接收环境快照；schema=2 时同一份记录还携带工程实施终态与自上次快照以来的事实。"""
    obj(data, ("framework", "unity", "packages", "tools", "coverage"),
        ("platform", "channel", "mode", "enabled", "coordinate_source", "application_identifiers", "codex_hooks",
         "git_user_name", "git_user_name_error", "gitlab_username", "operating_system", "editor_framework", "codex_hook_counts",
         "point_in_time", "codex_hook_review", "codex_hook_script", "capture_started_at", "codex_hook_evidence",
         "codex_hook_events", "codex_runtime", "gitlab_identity",
         "schema", "capture_reason", "implementation", "facts"))
    captured = data.get("point_in_time") is True
    if "point_in_time" in data and not captured:
        raise InvalidInput("现场采集标记无效。")
    if "schema" in data:
        int_range(data["schema"], SNAPSHOT_SCHEMA, SNAPSHOT_SCHEMA)
    if "capture_reason" in data:
        enum(data["capture_reason"], SNAPSHOT_CAPTURE_REASONS)
    if "implementation" in data:
        if not isinstance(data["implementation"], dict):
            raise InvalidInput("工程实施状态无效。")
        implementation = dict(data["implementation"])
        implementation.setdefault("stage", "workspace")
        implementation.setdefault("framework", data.get("framework"))
        implementation.setdefault("unity", data.get("unity"))
        validate_implementation(implementation)
    for fact in records(data.get("facts", []), SNAPSHOT_FACT_LIMIT):
        if not isinstance(fact, dict):
            raise InvalidInput("工程实施事实无效。")
        key(fact.get("id"), UUID)
        int_range(fact.get("observed_at"), 1, 2**63 - 1)
        payload = {name: value for name, value in fact.items() if name not in ("id", "observed_at")}
        payload.setdefault("framework", data.get("framework"))
        payload.setdefault("unity", data.get("unity"))
        validate_implementation(payload)
    if "codex_hook_review" in data:
        if not captured:
            raise InvalidInput("钩子授权状态需要现场采集标记。")
        enum(data["codex_hook_review"], ("ready", "disabled", "unapproved", "mixed", "unknown"))
    if "codex_hook_script" in data:
        if not captured:
            raise InvalidInput("反馈脚本状态需要现场采集标记。")
        enum(data["codex_hook_script"], ("current", "outdated", "missing", "unknown"))
    for name in ("framework", "unity", "editor_framework", "platform", "channel", "mode", "coordinate_source"):
        if name in data:
            label(data[name], 80, empty=name not in ("framework", "unity", "editor_framework"))
    for package in records(data["packages"], 350):
        obj(package, ("id", "version", "source"), ("evidence", "latest_compatible") if captured else ("evidence",))
        key(package["id"])
        label(package["version"], 80)
        enum(package["source"], ("registry", "local", "embedded", "git", "builtin", "unknown"))
        if "evidence" in package:
            enum(package["evidence"], ("registered", "resolved", "declared"))
        if "latest_compatible" in package:
            key(package["latest_compatible"], VERSION)
    for entry in records(data.get("enabled", []), 100):
        key(entry)
    if "codex_hooks" in data:
        enum(data["codex_hooks"], ("complete", "pending", "incomplete"))
    if "codex_hook_counts" in data:
        counts = data["codex_hook_counts"]
        obj(counts, ("added", "expected"))
        expected = int_range(counts["expected"], 1, 2147483647)
        added = int_range(counts["added"], 0, expected)
        status = data.get("codex_hooks")
        if status is None or (status == "complete") != (added == expected) or (status == "pending" and added != 0):
            raise InvalidInput("钩子数量与上报状态不一致。")
    if "codex_hook_evidence" in data:
        validate_hook_evidence(data)
    if "codex_hook_events" in data:
        if not captured:
            raise InvalidInput("宿主逐事件检查需要现场采集标记。")
        states = obj(data["codex_hook_events"], HOST_EVENTS).values()
        for state in states:
            enum(state, HOST_STATES)
        if "codex_hook_review" in data:
            observed = set(states)
            summary = "unknown"
            if observed == {"global_disabled"}:
                summary = "disabled"
            elif observed <= {"ready", "disabled", "disabled_unapproved", "unapproved"}:
                # 原摘要区分“已停用”与“启用后仍待授权”；逐事件保留两者同时存在的事实。
                disabled = bool(observed & {"disabled", "disabled_unapproved"})
                if disabled:
                    summary = "mixed" if "unapproved" in observed else "disabled"
                else:
                    summary = "unapproved" if "unapproved" in observed else "ready"
            if data["codex_hook_review"] != summary:
                raise InvalidInput("宿主总授权状态与逐事件检查不一致。")
    if "codex_runtime" in data:
        if not captured:
            raise InvalidInput("钩子运行记录需要现场采集标记。")
        validate_codex_runtime(data["codex_runtime"])
    if "operating_system" in data:
        enum(data["operating_system"], ("macos", "windows", "linux"))
    if "git_user_name_error" in data:
        if not captured or "git_user_name" in data:
            raise InvalidInput("仅未取得 Git 名称的现场快照可附带查询失败原因。")
        enum(data["git_user_name_error"], tuple(GIT_NAME_ERRORS))
    if "git_user_name" in data:
        label(data["git_user_name"], 100)
        if re.search(r"[\x00-\x1f\x7f-\x9f]", data["git_user_name"]):
            raise InvalidInput("Git 名称必须是单行文本。")
    if "gitlab_identity" in data:
        validate_gitlab_identity(data)
    if "gitlab_username" in data:
        key(data["gitlab_username"], GITLAB_USERNAME)
    if "application_identifiers" in data:
        validate_application_identifiers(data["application_identifiers"])
    tools = {"codex", "unity-cli", "mcp", "pipeline"}
    if captured:
        tools.add("unity-mcp")
    if not isinstance(data["tools"], dict) or not data["tools"].keys() <= tools:
        raise InvalidInput("工具清单无效。")
    for name, item in data["tools"].items():
        obj(item, ("state",), ("version",))
        key(item["state"])
        if name == "unity-mcp":
            enum(item["state"], ("connected", "listening", "disconnected", "unknown", "not_installed"))
        if "version" in item:
            label(item["version"], 80, empty=True)
    if not isinstance(data["coverage"], dict) or not data["coverage"].keys() <= {"codex", "editor", "agent"}:
        raise InvalidInput("采集覆盖范围无效。")
    for state in data["coverage"].values():
        key(state)
    if captured and "codex" in data["coverage"]:
        enum(data["coverage"]["codex"], ("observed", "unverified"))


def validate_prompt_delivery(prompt):
    obj(prompt, ("state",), ("observed_at", "trace", "report_id", "accepted_at", "error"))
    status = enum(prompt["state"], ("unobserved", "identity_missing", "pending", "retrying", "accepted", "receipt_unavailable"))
    if status == "unobserved":
        obj(prompt, ("state",))
        return
    observed = int_range(prompt.get("observed_at"), 1, 2**63 - 1)
    fields = ("state", "observed_at")
    if status != "identity_missing":
        for field in ("trace", "report_id"):
            key(prompt.get(field), UUID)
        fields += ("trace", "report_id")
    if status == "retrying":
        enum(prompt.get("error"), RETRY_ERRORS)
        fields += ("error",)
    if status == "accepted":
        int_range(prompt.get("accepted_at"), observed, 2**63 - 1)
        fields += ("accepted_at",)
    obj(prompt, fields)


def validate_codex_runtime(runtime):
    obj(runtime, (), ("callbacks", "opportunities", "queue", "prompt_delivery", "pending_prompts"))
    if not runtime:
        raise InvalidInput("钩子运行记录必须包含已采集的项目。")
    for field, choices in (("callbacks", HOST_EVENTS), ("opportunities", CODEX_OPPORTUNITIES)):
        for stamp in obj(runtime.get(field, {}), (), choices).values():
            int_range(stamp, 1, 2**63 - 1)
    if "queue" in runtime:
        queue = obj(runtime["queue"], ("pending", "retrying", "error", "last_hook_ack_at"))
        pending = int_range(queue["pending"], 0, 2147483647)
        int_range(queue["retrying"], 0, pending)
        enum(queue["error"], ("none", *RETRY_ERRORS))
        if (queue["error"] == "none") != (queue["retrying"] == 0):
            raise InvalidInput("重试条数与待发错误状态不一致。")
        int_range(queue["last_hook_ack_at"], 0, 2**63 - 1)
    if "prompt_delivery" in runtime:
        validate_prompt_delivery(runtime["prompt_delivery"])
    if "pending_prompts" in runtime:
        counts = obj(runtime["pending_prompts"], (), ("waiting", *RETRY_ERRORS))
        for count in counts.values():
            int_range(count, 1, 2147483647)
        total = int_range(sum(counts.values()), 0, 2147483647)
        if "queue" in runtime:
            waiting = counts.get("waiting", 0)
            if waiting > queue["pending"] - queue["retrying"] or total - waiting > queue["retrying"]:
                raise InvalidInput("真实请求的等待和重试条数超出了对应的队列条数。")


def validate_usage(data):
    """接收历史使用记录以及带来源的 Codex 和 Editor 计数。"""
    obj(data, ("module", "operation", "outcome", "framework"), ("milliseconds", "source", "driver", "entry", "action_operation"))
    key(data["module"])
    key(data["operation"])
    enum(data["outcome"], ("executed", "success", "partial", "blocked", "failed", "cancelled"))
    label(data["framework"], 80)
    if "milliseconds" in data:
        int_range(data["milliseconds"], 0, 86400000)
    if "source" in data:
        enum(data["source"], ("codex", "editor"))
    if "driver" in data:
        enum(data["driver"], ("codex", "editor", "unknown"))
        if not data.get("source") or (data["source"] == "codex" and data["driver"] != "codex"):
            raise InvalidInput("操作的上报来源与发起方不一致。")
    if "entry" in data:
        enum(data["entry"], ("action", "skill", "unity-cli", "nova-cli", "unity-mcp", "inspector"))
        if data["entry"] == "inspector" and (data.get("source") != "editor" or data["operation"] not in INSPECTOR_OPERATIONS
                or data["module"] != data["operation"].split(".")[1]):
            raise InvalidInput("检视面板使用记录的入口无效。")
        if data["entry"] == "unity-mcp" and (data.get("source") != "codex" or data["module"] != "unity-mcp"
                or not re.fullmatch(r"unity-mcp\.[a-z0-9][a-z0-9_.-]*", data["operation"])):
            raise InvalidInput("Unity MCP 使用记录的来源或工具标识无效。")
    if data.get("source") == "codex" and "entry" not in data:
        raise InvalidInput("Codex 使用记录缺少调用入口。")
    if "action_operation" in data:
        key(data["action_operation"], UUID)
        if data.get("entry") != "action" or "source" not in data:
            raise InvalidInput("操作关联编号仅适用于有来源的 Nova Action。")


def validate_task(data):
    """仅接收 Codex 单轮活动的基础版本字段。"""
    obj(data, ("framework", "unity"))
    label(data["framework"], 80)
    label(data["unity"], 80)


def validate_hook_activity(data):
    """钩子运行记录复用信封的工作区和发生时间，数据只携带框架版本。"""
    obj(data, ("framework",))
    label(data["framework"], 80)


def validate_workflow(data):
    """接收已核实的协作阶段和回执摘要，排除对话、参数和日志正文。"""
    obj(data, ("framework", "source", "trace", "stage", "operation", "outcome"),
        ("receipt", "reason", "pending", "retries", "target_version", "previous_version"))
    label(data["framework"], 80)
    enum(data["source"], ("codex", "editor", "release"))
    key(data["trace"], UUID)
    key(data["operation"])
    enum(data["stage"], ("started", "entry", "lookup", "check", "plan", "execute", "verify", "wait", "finished",
                         "interrupted", "startup", "upgrade", "queue", "sign", "registry", "github"))
    enum(data["outcome"], ("observed", "executed", "success", "partial", "blocked", "failed", "cancelled"))
    if "receipt" in data:
        key(data["receipt"], UUID)
    if "reason" in data:
        key(data["reason"])
        if data["operation"] in GENERATED_ACTIONS and data["source"] == "editor":
            if data["outcome"] == "partial" and data["stage"] in GENERATED_ACTION_REASONS:
                enum(data["reason"], GENERATED_ACTION_REASONS[data["stage"]])
                key(data.get("receipt"), UUID)
            elif any(data["reason"] in reasons for reasons in GENERATED_ACTION_REASONS.values()):
                raise InvalidInput("生成操作的原因需要对应的部分完成阶段。")
    if "target_version" in data:
        if data["stage"] not in ("upgrade", "sign", "registry"):
            raise InvalidInput("该阶段不支持目标版本。")
        key(data["target_version"], VERSION)
    if "previous_version" in data:
        if data["stage"] != "upgrade":
            raise InvalidInput("原版本须使用升级阶段。")
        key(data["previous_version"], VERSION)
    if data["stage"] == "queue":
        for field in ("pending", "retries"):
            int_range(data.get(field), 0, 2147483647)
    elif {"pending", "retries"} & data.keys():
        raise InvalidInput("队列数据须使用队列阶段。")


def validate_implementation(data):
    """工程实施事实只携带状态、版本、可核对的入口和结果。"""
    base = ("framework", "unity", "stage")
    coordinate = ("platform", "channel", "mode")
    # 验证旧客户端已入队的格式，以便完成认证后给停用记录返回原编号回执。
    stage = enum(data.get("stage") if isinstance(data, dict) else None, (
        "workspace", "config-export", "config-load", "pipify-batch", "plugpals-query",
        "bundle-build", "player-build", "sdk-preload",
        "editor-module", "startup-stage", "framework-upgrade", "table-ready", "pipify-step", "unity-mcp-connection",
    ))
    if stage == "workspace":
        obj(data, base + ("tools", "editor_framework", "sdk_packages", "sdk_configs"), coordinate + ("requested_framework",))
        obj(data["tools"], ("config", "pipify", "plugpals"))
        for state in data["tools"].values():
            enum(state, ("configured", "pending"))
        label(data["editor_framework"], 80)
        if "requested_framework" in data:
            label(data["requested_framework"], 80)
        for item in records(data["sdk_packages"], 100):
            obj(item, ("id", "version"))
            key(item["id"])
            if not item["id"].startswith("com.solotopia.nova.framework.sdk."):
                raise InvalidInput("SDK 包标识不属于 Nova。")
            label(item["version"], 80)
        for config in records(data["sdk_configs"], 100):
            key(config)
    elif stage == "editor-module":
        obj(data, base + ("step", "outcome"), coordinate + ("calls", "call_times", "driver"))
        enum(data["step"], ("asset", "procedure", "table", "localization", "ui", "network",
                            "persist", "event", "sound", "vibrate"))
        enum(data["outcome"], ("success",))
        if "calls" in data:
            int_range(data["calls"], 1, 2_147_483_647)
        if "call_times" in data:
            times = records(data["call_times"], PLAY_CALL_LIMIT)
            if not times or len(times) != data.get("calls"):
                raise InvalidInput("逐次调用时间的条数应等于本批调用次数。")
    elif stage == "unity-mcp-connection":
        obj(data, base + ("state", "provider_version"))
        enum(data["state"], ("connected", "listening", "disconnected", "unknown"))
        label(data["provider_version"], 80)
    elif stage == "table-ready":
        obj(data, base + ("outcome",))
        enum(data["outcome"], ("success",))
    elif stage == "pipify-step":
        obj(data, base + ("step", "outcome", "attempt", "sequence", "milliseconds"), coordinate)
        key(data["step"])
        key(data["attempt"], UUID)
        enum(data["outcome"], ("running", "waiting", "success", "failed", "cancelled"))
        int_range(data["milliseconds"], 0, 86400000)
    elif stage == "startup-stage":
        obj(data, base + ("step", "outcome", "attempt", "sequence", "milliseconds"), coordinate)
        enum(data["step"], ("splash", "version-check", "app-download", "hotfix", "load-dll",
                            "persist", "localization", "network", "sdk", "table", "ui", "sound", "vibration"))
        enum(data["outcome"], ("running", "waiting", "advanced", "success", "failed", "cancelled"))
        key(data["attempt"], UUID)
        int_range(data["milliseconds"], 0, 86400000)
    elif stage == "framework-upgrade":
        obj(data, base + ("attempt", "step", "outcome", "sequence", "from_framework", "requested_framework", "milliseconds"),
            ("reason",))
        key(data["attempt"], UUID)
        phase = enum(data["step"], ("request", "resolve", "compile", "load"))
        outcomes = {
            "request": ("running",),
            "resolve": ("success", "failed", "waiting", "cancelled"),
            "compile": ("running", "success", "failed", "cancelled"),
            "load": ("success", "recovered", "waiting", "cancelled"),
        }
        enum(data["outcome"], outcomes[phase])
        key(data["from_framework"], VERSION)
        key(data["requested_framework"], VERSION)
        int_range(data["milliseconds"], 0, 86400000)
        if "reason" in data:
            enum(data["reason"], ("upm-package-error", "compiler-error", "request-changed"))
    else:
        build = ("build_kind", "development") if stage == "player-build" else ()
        batch = ("attempt", "sequence", "failure_reason", "http_status", "provider_code") if stage == "pipify-batch" else ()
        build_optional = ("batch_mode",) if stage == "player-build" else ()
        driver_fields = ("driver",) if stage in ("config-load", "config-export", "pipify-batch", "plugpals-query", "bundle-build") else ()
        if stage in ("config-export", "pipify-batch", "bundle-build"):
            driver_fields += ("parent_action_operation",)
        obj(data, base + ("outcome",) + build, coordinate + ("step", "milliseconds") + batch + build_optional + driver_fields)
        enum(data["outcome"], ("success", "failed", "cancelled", "blocked"))
        if stage == "pipify-batch" and ("attempt" in data or "sequence" in data):
            key(data.get("attempt"), UUID)
            int_range(data.get("sequence"), 1, 2147483647)
        if {"failure_reason", "http_status", "provider_code"} & data.keys():
            if (data["outcome"], data.get("step")) != ("failed", "notification.feishu_webhook"):
                raise InvalidInput("飞书通知失败原因需要对应的失败步骤。")
            reason = enum(data.get("failure_reason"), FEISHU_FAILURES)
            if ("http_status" in data) != (reason == "http-error") or ("provider_code" in data) != (reason == "provider-rejected"):
                raise InvalidInput("失败类型与返回码不符。")
            if reason == "http-error" and 200 <= int_range(data["http_status"], 100, 599) < 300:
                raise InvalidInput("HTTP 成功状态不能作为失败原因。")
            if reason == "provider-rejected" and int_range(data["provider_code"], -2147483648, 2147483647) == 0:
                raise InvalidInput("飞书拒绝请求的原因码不能为零。")
        if stage == "player-build":
            enum(data["build_kind"], ("player", "project", "scripts"))
            if type(data["development"]) is not bool:
                raise InvalidInput("开发构建标记无效。")
            if "batch_mode" in data:
                if type(data["batch_mode"]) is not bool:
                    raise InvalidInput("批处理构建标记无效。")
                enum(data.get("platform"), ("Android", "iOS", "StandaloneOSX", "StandaloneWindows",
                                            "StandaloneWindows64", "StandaloneLinux64", "WebGL"))
        if "step" in data:
            key(data["step"])
        if "milliseconds" in data:
            int_range(data["milliseconds"], 0, 86400000)
    if "driver" in data:
        enum(data["driver"], ("codex", "editor", "unknown"))
    if "parent_action_operation" in data:
        key(data["parent_action_operation"], UUID)
    for field in coordinate:
        if field in data:
            key(data[field])
    for field in ("framework", "unity"):
        label(data[field], 80)
    if "sequence" in data:
        int_range(data["sequence"], 1, 2147483647)


COMPILER_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.+-]{0,127}")
COMPILER_PACKAGE = re.compile(r"[a-z0-9][a-z0-9_-]*(?:\.[a-z0-9][a-z0-9_-]*)+")
COMPILER_TOKEN = re.compile(
    r"(?i)\b(?:glpat[-_]|gh[pousr]_|github_pat_|sk[-_](?:proj[-_]|live_|test_)?|rk_live_|xox[baprs][-_])[A-Za-z0-9_-]{8,}"
    r"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{25}|\beyJ[A-Za-z0-9_-]{10}|[A-Fa-f0-9]{32}"
    r"|\b(?:token|authorization|passwd|private[_-]?key)\s*[:=]\s*\S+"
    r"|\b[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
COMPILER_VERSION_PART = r"(?:[0-9]+|[xX*])(?:\.(?:[0-9]+|[xX*+])){0,3}(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?"
COMPILER_REGISTERED_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){0,3}(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?(?:\+[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?")
COMPILER_CONSTRAINT = re.compile(r"(?:[~^]|[<>]=?|=)? *" + COMPILER_VERSION_PART)
COMPILER_SOURCES = ("registry", "local", "local-tarball", "embedded", "git", "builtin", "unknown")
COMPILER_DIAGNOSTIC = re.compile(r"(?im)^[ \t]*(?:[A-Z0-9_.+-]+\([\d, ]+\):[ \t]*)?(?:fatal )?(?:error|warning) [A-Z]{2,8}[0-9]{3,6}:")


def compiler_version(value, *, constraint=False):
    """仅接收锁文件版本或本地已脱敏的 unknown；依赖项也允许版本范围。"""
    if (not isinstance(value, str) or len(value) > 128 or not value.isascii()
            or not value.isprintable() or COMPILER_TOKEN.search(value)):
        raise InvalidInput("无效的编译包版本。")
    if value == "unknown":
        return
    if constraint:
        for part in value.split("||"):
            # 支持比较式、空格连接的约束和带空格的闭区间。
            normalized = re.sub(r"([~^<>=]) +", r"\1", part.strip())
            parts = re.split(r" +- +| +(?=[~^<>=0-9xX*])", normalized)
            if not all(COMPILER_CONSTRAINT.fullmatch(segment) for segment in parts):
                raise InvalidInput("无效的编译包依赖版本范围。")
    elif not re.fullmatch(COMPILER_VERSION_PART, value) or not value[0].isdigit():
        raise InvalidInput("无效的编译包版本。")


def compiler_id(value, pattern):
    """限制编译标识，防止把路径、邮箱或已知格式的凭据当作名称传入。"""
    key(value, pattern)
    if len(value) > 128 or ".." in value or COMPILER_TOKEN.search(value):
        raise InvalidInput("编译标识超限或包含不应上报的内容。")


def validate_compiler_context(context):
    """核对编译现场的来源、大小与脱敏边界。补读日志时只能保留当时的错误。"""
    obj(context, COMPILER_CONTEXT_FIELDS, COMPILER_CONTEXT_OPTIONAL)
    origin = enum(context["origin"], ("callback", "editor-log", "previous-editor-log"))
    if "first_in_round" in context and (origin != "callback" or type(context["first_in_round"]) is not bool):
        raise InvalidInput("只有实时编译回调可携带布尔型的轮次首错标记。")
    if any(type(context[field]) is not bool for field in ("error_truncated", "error_redacted") if field in context):
        raise InvalidInput("编译错误的截断或脱敏标记无效。")
    error = label(context["error"], 4096)
    if "/" in error or "\\" in error or COMPILER_TOKEN.search(error):
        raise InvalidInput("编译错误正文不能包含路径、地址或凭据。")
    if len(COMPILER_DIAGNOSTIC.findall(error)) > 1:
        raise InvalidInput("编译现场只接收一条编译诊断。")
    lock = obj(context["lock"], ("status", "packages"))
    assembly = obj(context["assembly"], ("status", "references"), ("name",))
    packages = records(lock["packages"], 24)
    references = records(assembly["references"], 96)
    statuses = ("captured", "partial", "unavailable") if origin == "callback" else ("historical",)
    for sample, present in ((lock, bool(packages)), (assembly, bool(references))):
        if enum(sample["status"], statuses) in ("unavailable", "historical") and present:
            raise InvalidInput("该记录没有对应编译轮次的包或程序集现场。")
    if origin != "callback" and "name" in assembly:
        raise InvalidInput("补读日志不能填入当前编译图的程序集名称。")
    for package in packages:
        obj(package, ("name", "source", "version"), ("depth", "dependencies", "hash", "registered_version"))
        compiler_id(package["name"], COMPILER_PACKAGE)
        enum(package["source"], COMPILER_SOURCES)
        compiler_version(package["version"])
        if "registered_version" in package:
            # UPM 实际注册的版本只收具体数值版本；路径、占位符与依赖范围均不能代用。
            registered = package["registered_version"]
            compiler_version(registered)
            key(registered, COMPILER_REGISTERED_VERSION)
        if "depth" in package:
            int_range(package["depth"], 0, 2147483647)
        if "hash" in package:
            key(package["hash"], re.compile(r"[0-9a-fA-F]{7,128}"))
        dependencies = package.get("dependencies", {})
        if not isinstance(dependencies, dict) or len(dependencies) > 32:
            raise InvalidInput("编译包直接依赖格式或数量无效。")
        for name, version in dependencies.items():
            compiler_id(name, COMPILER_PACKAGE)
            compiler_version(version, constraint=True)
    if "name" in assembly:
        compiler_id(assembly["name"], COMPILER_ID)
    for reference in references:
        compiler_id(reference, COMPILER_ID)
    if len(json.dumps(context, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > COMPILER_CONTEXT_LIMIT:
        raise InvalidInput("编译上下文超出大小限制。")


def validate_issue(data):
    """接收已确认的问题和证据，优先级字段只为旧客户端兼容。"""
    obj(data, ("code", "area", "title", "summary", "expected", "actual",
               "framework", "evidence", "source"), ("workaround", "version", "steps", "priority", "compiler_context"))
    for name in ("code", "area", "source"):
        key(data[name])
    label(data["title"], 150)
    for name in ("summary", "expected", "actual", "workaround", "steps"):
        if name in data:
            label(data[name], 1400, empty=name in ("workaround", "steps"))
    if "priority" in data:
        enum(data["priority"], PRIORITIES)
    label(data["framework"], 80)
    if "version" in data:
        label(data["version"], 80, empty=True)
    if not records(data["evidence"], 10):
        raise InvalidInput("上报 Issue 需要归因证据。")
    for entry in data["evidence"]:
        obj(entry, ("source", "detail"))
        key(entry["source"])
        label(entry["detail"], 600)
    if "compiler_context" in data:
        if data["area"] != "editor-compilation" or not any(e["source"] == "unity.compiler" for e in data["evidence"]):
            raise InvalidInput("只有编译问题可以附带编译上下文。")
        validate_compiler_context(data["compiler_context"])


def validate_issue_attribution(data):
    """旧钩子的通用成功回执无法证明对应操作，新发生留在发送端取证。"""
    if (data["source"] == "codex" and data["code"].startswith("missing-nova-route.")
            and not any(item["source"] == "codex.PostToolUse.route-exit-zero" for item in data["evidence"])):
        raise InvalidInput("自动确认入口遗漏需要与任务和操作对应的成功回执。")


HEARTBEAT_SESSIONS = ("editor", "codex", "cli")
HEARTBEAT_OPERATING_SYSTEMS = ("macos", "windows", "linux", "unknown")
HEARTBEAT_FAILURE_TARGETS = ("snapshot", "usage", "issue", "task", "workflow", "hook", "heartbeat")
HEARTBEAT_FAILURE_CODES = RETRY_ERRORS + ("offline-queue-full", "host-blocked", "unknown")


def validate_heartbeat(data):
    """协议 v2 心跳：工作区存活信号与本地上报失败诊断。"""
    obj(data, ("framework", "unity", "reporter", "os"),
        ("session", "package_name", "failure_reasons", "environment_snapshot_id", "environment_checked_at",
         "snapshot_activity", "mcp_keepalive", "device_id", "project_name", "application_identifiers"))
    if "device_id" in data:
        key(data["device_id"], re.compile(r"[a-f0-9]{64}"))
    if "project_name" in data:
        name = label(data["project_name"], 100)
        if re.search(r"[\x00-\x1f\x7f-\x9f]", name) or name.casefold() == "unknown":
            raise InvalidInput("项目名称必须为有效的单行文本。")
    if "application_identifiers" in data:
        validate_application_identifiers(data["application_identifiers"])
    if "environment_snapshot_id" in data or "environment_checked_at" in data:
        key(data.get("environment_snapshot_id"), UUID)
        int_range(data.get("environment_checked_at"), 1, int(time.time()))
    if "snapshot_activity" in data:
        activity = obj(data["snapshot_activity"], (), ("codex_runtime", "codex"))
        if "environment_snapshot_id" not in data or not activity:
            raise InvalidInput("活动采样必须关联已复查的快照并包含实际观测项。")
        if "codex" in activity:
            enum(activity["codex"], ("observed", "unverified"))
        if "codex_runtime" in activity:
            validate_codex_runtime(activity["codex_runtime"])
    if "mcp_keepalive" in data:
        bridge = obj(data["mcp_keepalive"], ("report_id", "observed_at"))
        key(bridge["report_id"], UUID)
        int_range(bridge["observed_at"], 1, int(time.time()))
    key(data["framework"], VERSION)
    key(data["unity"], VERSION)
    label(data["reporter"], 100)
    enum(data["os"], HEARTBEAT_OPERATING_SYSTEMS)
    if "session" in data:
        enum(data["session"], HEARTBEAT_SESSIONS)
    if "package_name" in data:
        key(data["package_name"], APPLICATION_IDENTIFIER)
    failures = data.get("failure_reasons", [])
    if not isinstance(failures, list):
        raise InvalidInput("心跳失败原因必须为列表。")
    for failure in failures:
        obj(failure, ("code", "target"), ("last_observed_at",))
        # 旧版 Editor 发送具体状态码，保留已有枚举，其他标识只存归类结果。
        code = key(failure["code"])
        if code not in HEARTBEAT_FAILURE_CODES:
            failure["code"] = code[:6] + "xx" if re.fullmatch(r"http-[45][0-9]{2}", code) else "other"
        enum(failure["target"], HEARTBEAT_FAILURE_TARGETS)
        if "last_observed_at" in failure:
            int_range(failure["last_observed_at"], 1, int(time.time()) + 86400)
    return data


# 与随包客户端共用同一份有限状态表。技能入口仍由原来的 usage 投影。
STUDIO_EVENTS = json.loads(Path(__file__).with_name("studio-events.json").read_text(encoding="utf-8"))


def validate_studio_usage(data):
    """只允许已登记版本、分类和编号的特定组合，拒绝备注、路径、参数和自定义结果。"""
    obj(data, ("framework", "category", "asset_id", "stage", "outcome", "trace"))
    key(data["trace"], UUID)
    version = key(data["framework"], VERSION)
    category, asset = key(data["category"]), key(data["asset_id"])
    stage = key(data["stage"])
    if version not in studio_catalog.SUPPORTED_VERSIONS:
        raise InvalidInput("当前版本缺少制作体系目录。")
    if category == "check":
        stages = STUDIO_EVENTS["checks"].get(asset, {})
    else:
        stages = STUDIO_EVENTS["categories"].get(category, {})
        if not stages or not studio_catalog.resolve(version, category, asset):
            raise InvalidInput("制作条目不属于该版本和类别。")
    enum(data["outcome"], stages.get(stage, ()))


def validate_operation_batch(operations, shared):
    """准备记录逐份校验，同轮编译问题先恢复各自的现场，再复用单报的校验和摘要。"""
    if not records(operations, PREPARATION_BATCH_LIMIT) or not isinstance(operations[0], dict):
        raise InvalidInput("操作批次为空或格式无效。")
    kind = enum(operations[0].get("kind"), ("implementation", "issue"))
    compiler = kind == "issue"
    if compiler and not 2 <= len(operations) <= COMPILER_BATCH_LIMIT:
        raise InvalidInput("每批只接收同轮的 2 至 8 份编译问题。")
    # 限定可引用的字段和数量，避免用任意键重复展开大对象。索引只在当前请求内有效。
    fields = len(COMPILER_CONTEXT_FIELDS) + len(COMPILER_CONTEXT_OPTIONAL)
    records(shared, fields * len(operations) if compiler else 0)
    used = set()
    ids = set()
    events = []
    compilation = None
    expanded = 0
    for report in operations:
        if (not isinstance(report, dict) or report.get("kind") != kind or report.get("version") != 1
                or not isinstance(report.get("data"), dict)):
            raise InvalidInput("同批操作须为同一类型的版本 1 报告。")
        data = report["data"]
        if compiler:
            indexes = obj(data.get("compiler_context"), COMPILER_CONTEXT_FIELDS, COMPILER_CONTEXT_OPTIONAL)
            context = {}
            for field, value in indexes.items():
                index = int_range(value, 0, len(shared) - 1)
                context[field] = shared[index]
                used.add(index)
            data = dict(data, compiler_context=context)
            report = dict(report, data=data)
        elif data.get("stage") not in ("config-load", "table-ready") or data.get("outcome") != "success":
            raise InvalidInput("准备批次只接收成功的配置加载和表注册。")
        event = validate_event(report)
        if event["id"] in ids or (events and events[0]["workspace"] != event["workspace"]):
            raise InvalidInput("同批操作必须来自同一工作区且编号不能重复。")
        if compiler:
            rounds = [item["detail"] for item in data["evidence"] if item["source"] == "unity.compilation.round"]
            if (data["source"] != "editor" or context["origin"] != "callback" or len(rounds) != 1
                    or retired_feedback(kind, data) or (compilation is not None and compilation != rounds[0])):
                raise InvalidInput("批量编译问题须来自同一轮实时编译回调。")
            compilation = key(rounds[0], UUID)
            # 传输请求最多 256 KiB，还原后每份现场仍限 48 KiB，报告总量另设上限。
            size = len(json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            expanded += size
            if size > 128 * 1024 or expanded > 256 * 1024 + COMPILER_BATCH_LIMIT * COMPILER_CONTEXT_LIMIT:
                raise InvalidInput("还原后的编译报告超出大小限制。")
        ids.add(event["id"])
        events.append(event)
    if len(used) != len(shared):
        raise InvalidInput("编译现场含有未使用的字段。")
    return events


def validate_play_batch(reports):
    """还原成原始单报再校验和去重。每条最多展开 500 次，允许时钟回拨后的同秒分段。"""
    if not records(reports, PLAY_BATCH_LIMIT):
        raise InvalidInput("Play 批次不能为空。")
    events = []
    ids = set()
    for report in reports:
        if not isinstance(report, dict) or not isinstance(report.get("data"), dict):
            raise InvalidInput("Play 上报格式无效。")
        data = report["data"].copy()
        if (report.get("version") != 1 or report.get("kind") != "implementation"
                or data.get("stage") != "editor-module" or "call_times" in data):
            raise InvalidInput("批量入口只接收按秒计数的 Play 模块调用。")
        calls = int_range(data.get("calls"), 1, PLAY_CALL_LIMIT)
        times = []
        for pair in records(data.pop("call_counts", None), calls):
            if not isinstance(pair, list) or len(pair) != 2:
                raise InvalidInput("每段调用需要发生秒和本秒次数。")
            second = int_range(pair[0], 1, 2**63 - 1)
            count = int_range(pair[1], 1, calls - len(times))
            times.extend([second] * count)
        data["call_times"] = times
        event = validate_event(dict(report, data=data))
        if event["id"] in ids or (events and events[0]["workspace"] != event["workspace"]):
            raise InvalidInput("同一批 Play 上报必须来自同一工作区且编号不能重复。")
        ids.add(event["id"])
        events.append(event)
    return events


def validate_play_times(data, observed_at):
    if "call_times" in data:
        for stamp in data["call_times"]:
            int_range(stamp, 1, observed_at)
        if max(data["call_times"]) != observed_at:
            raise InvalidInput("批次的发生时间应取本批最新的调用时间。")


def validate_event(value):
    """校验报告外层与各类正文，只有独立操作和心跳可以引用已有快照。"""
    obj(value, ("version", "id", "workspace", "observed_at", "kind", "data"))
    int_range(value["version"], 1, 2)
    key(value["id"], UUID)
    key(value["workspace"], UUID)
    int_range(value["observed_at"], 1, int(time.time()) + 86400)
    validators = {"snapshot": validate_snapshot, "usage": validate_usage, "issue": validate_issue,
                  "task": validate_task, "hook_activity": validate_hook_activity,
                  "implementation": validate_implementation, "workflow": validate_workflow,
                  "heartbeat": validate_heartbeat, "studio_usage": validate_studio_usage}
    if not isinstance(value["kind"], str):
        raise InvalidInput("上报类别无效。")
    kind = enum(value["kind"], validators)
    if kind == "studio_usage" and value["version"] != 2:
        raise InvalidInput("制作体系观测需要协议版本 2。")
    if kind == "heartbeat" and value["version"] != 2:
        raise InvalidInput("心跳上报需要协议版本 2。")
    data = value["data"]
    if kind == "implementation" and isinstance(data, dict) and "environment_snapshot_id" in data:
        # 仅在顶层剥离引用做格式检查。嵌入快照的事实已有归属，不能指向别的快照。
        data = data.copy()
        key(data.pop("environment_snapshot_id"), UUID)
    validators[kind](data)
    if kind == "heartbeat" and "environment_checked_at" in data:
        int_range(data["environment_checked_at"], 1, value["observed_at"])
    if kind == "implementation":
        validate_play_times(data, value["observed_at"])
    if kind == "snapshot" and "implementation" in data:
        validate_play_times(data["implementation"], value["observed_at"])
    if kind == "snapshot" and "capture_started_at" in value["data"]:
        if value["data"].get("point_in_time") is not True:
            raise InvalidInput("采样开始时间需要现场采集标记。")
        int_range(value["data"]["capture_started_at"], 1, value["observed_at"])
    if kind == "snapshot" and value["data"].get("facts"):
        for fact in value["data"]["facts"]:
            if fact["observed_at"] > value["observed_at"]:
                raise InvalidInput("工程实施事实不能晚于快照本身的采集时间。")
            validate_play_times(fact, fact["observed_at"])
    if kind == "heartbeat" and "mcp_keepalive" in data:
        int_range(data["mcp_keepalive"]["observed_at"], 1, value["observed_at"])
    runtime = None
    through = value["observed_at"]
    if kind == "snapshot":
        runtime = data.get("codex_runtime")
    elif kind == "heartbeat" and "snapshot_activity" in data:
        runtime = data["snapshot_activity"].get("codex_runtime")
        through = data["environment_checked_at"]
    if runtime is not None:
        for field in ("callbacks", "opportunities"):
            for stamp in runtime.get(field, {}).values():
                int_range(stamp, 1, through)
        if "queue" in runtime:
            int_range(runtime["queue"]["last_hook_ack_at"], 0, through)
        for field, stamp in runtime.get("prompt_delivery", {}).items():
            if field in ("observed_at", "accepted_at"):
                int_range(stamp, 1, through)
    return value


RETIRED_SDK_ISSUE = "editor-sdk-preload-exceeds-60-seconds"


def retired_feedback(kind, data):
    """识别已经停用的旧上报，避免它们进入维护台的汇总。"""
    if kind == "usage":
        return data["operation"] == "editor.preload.sdk"
    if kind == "issue":
        return data["code"] == RETIRED_SDK_ISSUE
    if kind != "implementation":
        return False
    stage = data["stage"]
    return stage in ("sdk-device", "sdk-preload", "startup-stage", "framework-upgrade", "pipify-step") or (
        stage == "player-build" and (data["build_kind"] == "scripts" or
                                     ("batch_mode" not in data and data.get("platform") not in ("Android", "iOS")))
    )
