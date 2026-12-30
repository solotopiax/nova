#!/usr/bin/env python3
"""按实际工程核对开发仓本地辅助或消费端自动反馈的 Codex 任务授权。"""

from __future__ import annotations

import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
from threading import Timer
from time import monotonic
from typing import NamedTuple

from nova_issues_agent import (FRAMEWORK, NO_WINDOW_OPTIONS, WORKDIR, compact, nova_project,
                              resolved_nova_package)

try:
    from nova_hook_bundle import hook_scripts
except (ImportError, SyntaxError):
    # 安装未完成时仍可报告已采集的定义和宿主状态，不能回落为整脚本通过。
    hook_scripts = None


HOOK_CONFIG = Path(".codex/hooks.json")
EVENTS = {
    "SessionStart": "sessionStart",
    "UserPromptSubmit": "userPromptSubmit",
    "PostToolUse": "postToolUse",
    "Stop": "stop",
    "Interrupt": "interrupt",
}
EVENT_KEYS = {native: re.sub(r"(?<!^)(?=[A-Z])", "_", event).lower() for event, native in EVENTS.items()}
EVENT_LABELS = {EVENT_KEYS[native]: event for event, native in EVENTS.items()}
AGENT_NAME = re.compile(r"nova_issues_agent-[a-f0-9]{64}\.py\Z")
TIMEOUT_SECONDS = 30
# 两次查询共用 60 秒。Windows 冷启动、大会话历史下宿主初始化实测约 29 秒，旧的 24 秒仍会误判超时；
# 慢启动不再被中途打断后从头开始，后台快照仍有独立时限（Editor 进程预算已同步放宽）。
TASK_PROBE_SECONDS = 60
DISCOVERY_RPC_SECONDS = 3
POST_TOOL_MATCHER = r"^(?:Bash|exec_command|apply_patch|Read|Write|Edit|nova_project_action|mcp__.+__(?:nova_project_action|execute_custom_tool))$"


class HookProbeError(ValueError):
    """仅携带可公开的固定失败原因，不记录宿主原文。"""


class NativeHooks(NamedTuple):
    """保存本工程的宿主条目，以及宿主对缺失条目的直接解释。"""

    rows: list
    missing: str = "host_missing"
    reason: str | None = None


class FeedbackHook(NamedTuple):
    """保存单个项目钩子的宿主标识、可匹配命令，以及本机绑定的脚本路径。"""

    event: str
    key: str
    commands: set
    matcher: str | None
    message: str | None
    timeout: int | None
    known_handler: bool
    script: Path | None = None


def feedback_commands(handler, folder):
    """识别绑定工程反馈目录的命令，返回可与 Codex 回执匹配的命令写法。"""
    if not isinstance(handler, dict) or handler.get("type") != "command":
        return set()
    command = handler.get("command")
    if not isinstance(command, str) or not command.startswith("python3 -B "):
        return set()
    try:
        words = shlex.split(command)
    except ValueError:
        return set()
    if len(words) != 4 or words[:2] != ["python3", "-B"] or words[3] != "hook":
        return set()
    script = Path(words[2])
    if (not script.is_absolute() or not AGENT_NAME.fullmatch(script.name)
            or script.parent != folder or script.parent.resolve() != folder):
        return set()
    # 只接受 Editor 原样生成的整条命令。shlex 分词相同并不能证明宿主不会展开路径中的特殊字符。
    literal = "'" + words[2].replace("'", "'\"'\"'") + "'"
    if command != f"python3 -B {literal} hook":
        return set()

    commands = {command}
    # Windows 使用 Editor 生成的 PowerShell 命令，路径中的单引号用两个单引号表示。
    quoted = "'" + words[2].replace("'", "''") + "'"
    windows = handler.get("commandWindows")
    for launcher, interpreter in (("py", "python"), ("pyw", "pythonw")):
        expected = (f"if (Get-Command {launcher} -ErrorAction SilentlyContinue) {{ {launcher} -3 -B {quoted} hook }} "
                    f"else {{ {interpreter} -B {quoted} hook }}")
        if windows == expected:
            commands.add(windows)
            break
    return commands


def feedback_entries(root):
    """读取项目配置中的反馈条目，保留宿主位置和脚本路径供授权与版本分别核对。"""
    path = root / HOOK_CONFIG
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("unsafe Codex hook path")
    if not path.exists():
        return []
    if not path.is_file():
        raise ValueError("invalid Codex hook path")
    with path.open("rb") as source:
        raw = source.read((64 << 10) + 1)
    if len(raw) > (64 << 10):
        raise ValueError("Codex hook file is too large")
    config = json.loads(raw)
    if not isinstance(config, dict) or not isinstance(config.get("hooks", {}), dict):
        raise ValueError("invalid Codex hook file")
    entries = []
    for event, native_event in EVENTS.items():
        groups = config.get("hooks", {}).get(event, [])
        if not isinstance(groups, list):
            continue
        for group_index, group in enumerate(groups):
            handlers = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(handlers, list):
                continue
            for handler_index, handler in enumerate(handlers):
                commands = feedback_commands(handler, root / WORKDIR)
                if commands:
                    # Codex 用配置来源、事件、分组下标和处理器下标定位项目钩子。
                    event_key = EVENT_KEYS[native_event]
                    key = f"{path}:{event_key}:{group_index}:{handler_index}"
                    # 宿主省略命令时，仅能根据 Nova 已识别的处理器字段核对身份。
                    known_fields = {"type", "command", "commandWindows", "statusMessage", "timeout"}
                    # 第二条命令只可能是精确匹配的 Windows 模板，重复填入 python3 命令不能作为凭据。
                    known_windows = "commandWindows" not in handler or len(commands) == 2
                    # 和 Editor 的分组识别保持一致。未知的分组约束可能使已信任命令不再触发。
                    group_fields = {"hooks", "matcher"} if event == "PostToolUse" else {"hooks"}
                    known_handler = handler.keys() <= known_fields and known_windows and group.keys() <= group_fields
                    if os.name == "nt" and not known_windows:
                        commands = set()
                    script = Path(shlex.split(handler["command"])[2])
                    entries.append(FeedbackHook(native_event, key, commands, group.get("matcher"),
                                                handler.get("statusMessage"), handler.get("timeout"), known_handler, script))
    return entries


def definition_issue(entries):
    """检查五个反馈事件是否各有一个条目，返回重复或缺项的原因；完整时返回 None。"""
    events = [entry.event for entry in entries]
    if len(set(events)) != len(events):
        return "definitions_ambiguous"
    if set(events) != set(EVENTS.values()):
        return "definitions_incomplete"
    return None


def event_digests(source):
    """从当前包的源码独立计算五项预期值，不能用文件名或其他事件的授权代替。"""
    if hook_scripts is None:
        raise ImportError("missing hook bundle")
    scripts = hook_scripts(source)
    return {native: hashlib.sha256(scripts[event]).hexdigest() for event, native in EVENTS.items()}


def script_status(entries, *, expected=event_digests, details=None):
    """逐项核对文件名、绑定脚本与包内实现。旧版整脚本在拆分后须重新准备。"""
    issue = definition_issue(entries)
    if issue:
        return ("missing", None) if issue == "definitions_incomplete" else ("unknown", issue)

    def inspect_file(script):
        """同一文件只读一次，错误只保留分类。"""
        try:
            if script is None or script.is_symlink() or script.parent.resolve() != script.parent:
                return None, None, "script_path_conflict"
            if script.stat().st_size > 2 << 20 or not script.is_file():
                return None, None, "script_path_conflict"
            body = script.read_bytes()
        except FileNotFoundError:
            return None, None, "missing"
        except (OSError, RuntimeError):
            return None, None, "script_unreadable"
        digest = hashlib.sha256(body).hexdigest()
        if script.name != f"nova_issues_agent-{digest}.py":
            return None, None, "script_digest_mismatch"
        header = body.split(b"\n", 2)[1] if body.startswith(b"# Nova Codex hook\n") else None
        return digest, header, None

    actual = {script: inspect_file(script) for script in {entry.script for entry in entries}}
    try:
        current = expected(Path(__file__).with_name("nova_issues_agent.py").read_bytes())
    except (OSError, ImportError, ValueError, KeyError, TypeError, RuntimeError, SyntaxError):
        current = None

    issues = {}
    for entry in entries:
        key = EVENT_KEYS[entry.event]
        digest, header, problem = actual[entry.script]
        if problem:
            issues[key] = problem
        elif header is not None and header != f"NOVA_EVENT = '{EVENT_LABELS[key]}'".encode():
            issues[key] = "binding_mismatch"
        elif current is not None and digest != current[entry.event]:
            issues[key] = "outdated"
    if details is not None:
        details.update(issues)
    # 整体状态仍按原有协议返回，不能因为其中一项异常而丢掉其余事件的直接证据。
    for problem in ("script_path_conflict", "script_digest_mismatch", "script_unreadable"):
        if problem in issues.values():
            return "unknown", problem
    if "missing" in issues.values():
        return "missing", None
    if current is None:
        return "unknown", "package_unreadable"
    return ("outdated" if issues else "current"), None


def semver_path_key(path):
    """从发布目录提取可按数值比较的版本，避免字典序把 0.10.0 排在 0.9.0 前。"""
    # releases/<版本及平台>/bin/codex.exe。用户目录也可能含有版本号。
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", path.parent.parent.name)
    return tuple(int(part) for part in match.groups()) if match else (0, 0, 0)


def windows_codex_candidates(local_appdata, user_home):
    """优先使用桌面/app-server 已安装宿主，避免 PATH 中的旧 npm shim 漏掉新事件能力。"""
    candidates = []
    release_root = user_home / ".codex/packages/app-server-daemon/releases"
    if release_root.is_dir():
        releases = []
        for folder in release_root.glob("*"):
            executable = folder / "bin/codex.exe"
            if executable.is_file():
                releases.append(executable)
        candidates.extend(sorted(releases, key=semver_path_key, reverse=True))

    desktop_root = local_appdata / "OpenAI/Codex/bin"
    if desktop_root.is_dir():
        desktop_builds = []
        for folder in desktop_root.glob("*"):
            executable = folder / "codex.exe"
            if executable.is_file():
                desktop_builds.append(executable)
        candidates.extend(sorted(desktop_builds, key=lambda path: path.stat().st_mtime_ns, reverse=True))

    legacy = local_appdata / "Programs/OpenAI/Codex/bin/codex.exe"
    if legacy.is_file():
        candidates.append(legacy)
    return candidates


def codex_binary(root):
    name = "codex.exe" if os.name == "nt" else "codex"
    installed = os.environ.get("CODEX_INSTALL_DIR")
    explicit = Path(installed) / name if installed else None
    path_candidates = [shutil.which(name), Path.home() / ".local/bin" / name]
    if sys.platform == "darwin":
        candidates = [*path_candidates, explicit]
        candidates.extend((
            Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"),
            Path("/Applications/Codex.app/Contents/Resources/codex"),
        ))
    elif os.name == "nt":
        managed = []
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            managed = windows_codex_candidates(Path(local_appdata), Path.home())
        # 显式安装目录仍是高优先级；其后选择本机桌面/app-server 宿主，最后回落到 PATH shim。
        candidates = [explicit, *managed, *path_candidates]
    else:
        candidates = [*path_candidates, explicit]
    for candidate in candidates:
        if candidate and Path(candidate).is_absolute():
            path = Path(candidate).resolve()
            if root not in path.parents and path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


class HookRpc:
    """每次只连接当前工作区的短生命周期宿主。允许独立诊断并发返回，只接收本次已发出的请求。"""

    def __init__(self, process):
        self.process = process
        self.pending = {}

    def queue(self, method, params=None, request_id=None):
        """先写入一组请求，读取首条响应时统一发送。"""
        message = {"method": method}
        if request_id is not None:
            message.update(id=request_id, params=params)
            self.pending[request_id] = None
        self.process.stdin.write((compact(message) + "\n").encode("utf-8"))

    def receive(self, request_id):
        """按请求编号提取响应。宿主的通知、无关编号及原始报错均不参与授权。"""
        self.process.stdin.flush()
        limit = 2 << 20
        while self.pending[request_id] is None:
            line = self.process.stdout.readline(limit + 1)
            if not line:
                raise HookProbeError("host_pipe_closed")
            if len(line) > limit:
                raise HookProbeError("invalid_host_response")
            try:
                response = json.loads(line.decode("utf-8"))
            except ValueError as error:
                raise HookProbeError("invalid_host_response") from error
            if not isinstance(response, dict) or "method" in response:
                continue
            key = response.get("id")
            if type(key) is int and key in self.pending:
                if self.pending[key] is not None:
                    raise HookProbeError("invalid_host_response")
                self.pending[key] = response
        reply = self.pending.pop(request_id)
        if "error" in reply:
            raise HookProbeError("host_rpc_error")
        if not isinstance(reply.get("result"), dict):
            raise HookProbeError("invalid_host_response")
        return reply["result"]


def project_layer_state(result, root):
    """仅解析本工程配置层的禁用原因。原始配置、路径和宿主说明均不保留。"""
    layers = result.get("layers")
    if not isinstance(layers, list):
        raise HookProbeError("invalid_host_response")
    for layer in layers:
        source = layer["name"]
        if source.get("type") != "project" or Path(source["dotCodexFolder"]).resolve() != root / ".codex":
            continue
        reason = layer.get("disabledReason")
        if isinstance(reason, str) and reason.strip():
            # Codex 明确要求信任本工程才使用此分类；其它版本的未识别原因保留为配置层停用。
            if " as a trusted project in " in reason and reason.startswith("To load project-local config"):
                return "project_untrusted"
            return "project_layer_disabled"
    return "host_missing"


def compare_discovery(root, directories, inventory, response):
    """每个工作目录均须唯一命中本项目受管入口。仅返回受管编号和分类，不回显其他技能、路径或宿主原文。"""
    workspaces = response["data"]
    if not isinstance(workspaces, list) or len(workspaces) != len(directories):
        raise HookProbeError("workspace_missing")
    by_dir = {}
    extra = set()
    for workspace in workspaces:
        cwd = Path(workspace["cwd"])
        if (cwd not in directories or cwd in by_dir or workspace.get("errors") != []
                or not isinstance(workspace["skills"], list)):
            raise HookProbeError("invalid_host_response")
        rows = by_dir[cwd] = {}
        for skill in workspace["skills"]:
            name = skill["name"]
            if not isinstance(name, str):
                raise HookProbeError("invalid_host_response")
            if name in inventory.managed:
                rows.setdefault(name, []).append(skill)
            elif name in inventory.official:
                extra.add(name)
    observations = {"enabled": [], "disabled": [], "missing": [], "conflict": []}
    for name in sorted(inventory.managed):
        expected = root / ".agents/skills" / name / "SKILL.md"
        matches = [rows.get(name, []) for rows in by_dir.values()]
        if any(len(group) > 1 for group in matches) or any(
                item.get("scope") != "repo" or item.get("pluginId") is not None
                or type(item.get("enabled")) is not bool or Path(item["path"]) != expected
                for group in matches for item in group):
            key = "conflict"
        elif not all(matches):
            key = "missing"
        elif len({group[0]["enabled"] for group in matches}) != 1:
            key = "conflict"
        else:
            key = "enabled" if matches[0][0]["enabled"] else "disabled"
        observations[key].append(name)
    # 仅作查阅提示。Editor 仍需独立检查注册来源、版本、摘要、职责与实际合同。
    if any(name.startswith("nova-project-game-") for name in observations["enabled"]):
        observations["studioGuide"] = {"0.0.0-preview.1": "legacy", "0.0.0-preview.2": "read-guide"}.get(
            inventory.studio_version, "unknown")
    return dict(observations, status="observed", mode=inventory.mode, revision=inventory.revision,
                checkedDirectories=len(directories), unexpectedCount=len(extra))


def probe_discovery(root, rpc, *, deadline=None):
    """在本次短期进程内重扫。不能刷新聊天，也不能证明当前会话、Editor 注册或本人授权。"""
    from nova_skills import ClosedEntryConflictError, FrameworkBindingError, StudioBindingError, selection_inventory

    def check_time():
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError("probe_timeout")

    agents = Path(__file__).resolve().parents[1]
    directories = [root]
    current = Path.cwd().resolve()
    if root in current.parents:
        if nova_project(current) != root:
            raise HookProbeError("workspace_missing")
        directories.append(current)
    def current_inventory():
        try:
            return selection_inventory(root, agents, check_time=check_time)
        except ClosedEntryConflictError as exc:
            raise HookProbeError("closed_entry_conflict") from exc
        except StudioBindingError as exc:
            raise HookProbeError("studio_source_unconfirmed") from exc
        except FrameworkBindingError as exc:
            raise HookProbeError("framework_source_unconfirmed") from exc

    before = current_inventory()
    check_time()
    rpc.queue("skills/list", {"cwds": [str(path) for path in directories], "forceReload": True}, 5)
    result = compare_discovery(root, directories, before, rpc.receive(5))
    check_time()
    if current_inventory() != before:
        raise HookProbeError("selection_changed")
    return result


def native_hooks(root, codex, folder, *, timeout=None, development=False, discovery=None, development_source=None):
    """读取 Codex 对当前工程的钩子记录；宿主关闭全局钩子时返回 None，超时则终止本次探测。"""
    # 每次指定空的 sqlite_home 会让 Codex 重复初始化状态库，长会话历史下可能连握手都超时。
    # 让宿主自行管理状态库。只隔离日志，仍向当前工程实时查询授权，不复用上次结论。
    command = [codex, "app-server", "--listen", "stdio://", "--disable", "plugins",
               "-c", "analytics.enabled=false",
               "-c", "log_dir=" + json.dumps(str(Path(folder) / "log"), ensure_ascii=False)]
    try:
        host = subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, **NO_WINDOW_OPTIONS)
    except OSError as error:
        raise HookProbeError("codex_launch_failed") from error
    with host as process:
        phase = "timeout_initialize"
        timeout_reason = None

        def expire():
            """先记录超时，再结束宿主进程，使调用方能区分超时和其他读取失败。"""
            nonlocal timeout_reason
            timeout_reason = phase
            process.kill()

        deadline = Timer(TIMEOUT_SECONDS if timeout is None else timeout, expire)
        deadline.start()
        try:
            rpc = HookRpc(process)
            rpc.queue("initialize", {"clientInfo": {"name": "nova-hook-review", "version": "1"},
                                     "capabilities": {"experimentalApi": True}}, 1)
            rpc.receive(1)
            phase = "timeout_hooks_list"
            rpc.queue("initialized")
            rpc.queue("hooks/list", {"cwds": [str(root)]}, 2)
            result = rpc.receive(2)
            if timeout_reason:
                raise HookProbeError(timeout_reason)
            if not isinstance(result.get("data"), list):
                raise HookProbeError("invalid_host_response")
            workspaces = [row for row in result["data"] if Path(row["cwd"]).resolve() == root]
            if len(workspaces) != 1:
                raise HookProbeError("workspace_missing" if not workspaces else "invalid_host_response")
            workspace = workspaces[0]
            hooks = workspace["hooks"]
            if not isinstance(hooks, list):
                raise HookProbeError("invalid_host_response")
            configs = {root / HOOK_CONFIG}
            # 仍只查询当前工作区。开发仓检查器可额外核实 Git 主工作树来源，消费端保持单一来源。
            if development and development_source is not None:
                configs.add(development_source)
            rows = [row for row in hooks if row.get("source") == "project" and Path(row["sourcePath"]).resolve() in configs]
            expected = set(EVENT_KEYS) - ({"sessionStart"} if development else set())
            complete = expected <= {row.get("eventName") for row in rows}
            if any(Path(error["path"]).resolve() in configs for error in workspace.get("errors", [])):
                # 同一响应可能带齐旧条目和当前项目的解析错误。完整旧列表不能证明当前授权。
                # 消费端不完整列表仍保留逐项诊断，缺失项阻断任务。
                return NativeHooks([] if development or complete else rows, "project_config_error")
            if complete:
                native = NativeHooks(rows)
                if discovery is not None and not development:
                    # 附加诊断与授权共用宿主和总时限，另限三秒。诊断失败不改变已取得的五项证据。
                    limit = Timer(DISCOVERY_RPC_SECONDS, process.kill)
                    limit.start()
                    try:
                        discovery(rpc, native)
                    finally:
                        limit.cancel()
                return native
            # 仅在结果不完整时补查。空列表的两个原因可一起查询，无需串行等待总开关和项目信任。
            phase = "timeout_features" if not hooks else "timeout_project_config"
            try:
                if not hooks:
                    rpc.queue("experimentalFeature/list", {"limit": 500}, 3)
                rpc.queue("config/read", {"cwd": str(root), "includeLayers": True}, 4)
            except OSError:
                return NativeHooks(rows, reason=timeout_reason or "host_pipe_closed")
            feature_error = None
            if not hooks:
                try:
                    features = rpc.receive(3)
                    if any(feature.get("name") == "hooks" and feature.get("enabled") is False
                           for feature in features["data"]):
                        return None  # 宿主已确认关闭全局钩子。
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                    if timeout_reason:
                        return NativeHooks(rows, reason=timeout_reason)
                    feature_error = str(error) if isinstance(error, HookProbeError) else "invalid_host_response"
            phase = "timeout_project_config"
            try:
                return NativeHooks(rows, project_layer_state(rpc.receive(4), root), feature_error)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                # hooks/list 已成功返回，附加查询失败不覆盖已取得的逐项证据。
                if timeout_reason:
                    return NativeHooks(rows, reason=timeout_reason)
                return NativeHooks(rows, reason=str(error) if isinstance(error, HookProbeError) else "invalid_host_response")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            if timeout_reason:
                raise HookProbeError(timeout_reason) from error
            if isinstance(error, (BrokenPipeError, ConnectionResetError)):
                raise HookProbeError("host_pipe_closed") from error
            if isinstance(error, (KeyError, TypeError, AttributeError)):
                raise HookProbeError("invalid_host_response") from error
            raise
        finally:
            deadline.cancel()
            try:
                process.stdin.close()
                process.wait(timeout=0.3)
            except subprocess.TimeoutExpired:
                process.kill()
            except OSError:
                process.kill()


def review_status(state, pending=0, **details):
    return {"status": state, "pending": pending, **details}


def task_message(result, reason):
    """只向当前操作人展示固定文案和事件名称。未知、停用、待授权三种处理方式分开说明。"""
    events = result.get("eventStatus", {})
    scripts = result.get("scriptEvents", {})

    def names(state, values=events):
        return "、".join(label for key, label in EVENT_LABELS.items() if values.get(key) == state)

    retry_unity = "请在当前工程打开 Unity，等待编译完成，核对 Console 中的反馈配置和脚本准备结果。"
    review = "请在 Codex 设置 → Hooks（钩子）或当前工程 CLI 的 /hooks 中处理。"
    if result.get("scriptStatus") != "current" or reason == "definition_mismatch":
        problem = {
            "config_unreadable": "无法读取本工程的 .codex/hooks.json。",
            "definition_mismatch": "钩子命令或触发条件与当前包不符。",
            "package_unreadable": "无法核对当前包中的反馈脚本。",
            "script_path_conflict": "本地反馈脚本路径异常。",
            "script_digest_mismatch": "本地反馈脚本内容与文件名不符。",
            "script_unreadable": "无法读取本地反馈脚本。",
            "definitions_changed": "检查期间钩子定义或脚本发生变化。",
        }.get(reason, "")
        if reason in scripts.values() and reason in {"script_path_conflict", "script_digest_mismatch", "script_unreadable"}:
            problem = ""
        for label, group in (("绑定了其他事件的脚本", names("binding_mismatch", scripts)),
                             ("脚本路径异常", names("script_path_conflict", scripts)),
                             ("脚本内容与文件名不符", names("script_digest_mismatch", scripts)),
                             ("脚本无法读取", names("script_unreadable", scripts)),
                             ("定义缺失", names("definition_missing")), ("定义重复", names("definition_duplicate")),
                             ("脚本缺失", names("missing", scripts)), ("脚本需更新", names("outdated", scripts))):
            if group:
                problem += f"{group} {label}。"
        return problem + retry_unity
    if "global_disabled" in events.values():
        return "请先打开 Codex 的钩子总开关，再核对本工程的五项授权和启用状态。"
    if "project_untrusted" in events.values():
        return "Codex 尚未信任当前工程。请在 Codex 中确认工程可信后重新检查。"
    if "project_layer_disabled" in events.values():
        return "Codex 已停用本工程的项目配置。请核对本机 Codex 的工程设置。"
    if "project_config_error" in events.values():
        return "Codex 未能解析本工程的 .codex/hooks.json。" + retry_unity
    if result.get("probeStage") == "temporary_directory":
        return ("无法创建临时目录，尚未查询 Codex 的钩子授权。请检查当前会话是否允许创建临时文件，"
                "并核对系统临时目录的可用空间和权限。恢复后重新检查。")
    if result.get("probeStage") == "codex_launch_permission":
        return ("系统拒绝启动本机 Codex 检查进程，尚未查询五项钩子的授权状态。"
                "请核对当前会话能否访问工程目录并运行本机 Codex。恢复后重新检查，无需因此重复授权。")
    if reason == "host_pipe_closed":
        return ("查询期间 Codex 连接已关闭，无法确认授权。请核对当前会话能否正常启动本机 Codex 并读取钩子列表，"
                "恢复后重新检查。")
    attention = "".join(f"{items} {label}。" for state, label in (
        ("unapproved", "待授权"), ("disabled", "已停用"), ("disabled_unapproved", "待授权且已停用"),
        ("entry_mismatch", "与本机定义不符"), ("host_missing", "未被 Codex 发现"),
        ("host_duplicate", "重复"), ("trust_unknown", "授权状态未知")
    ) if (items := names(state)))
    if result.get("status") == "blocked":
        return attention + review
    cause = {
        "timeout_initialize": "连接 Codex 超时",
        "timeout_hooks_list": "读取钩子列表超时",
        "timeout_features": "查询钩子总开关超时",
        "timeout_project_config": "查询项目信任状态超时",
        "probe_timeout": "查询 Codex 超时",
        "codex_unavailable": "找不到本机 Codex 可执行文件",
        "codex_launch_failed": "无法启动本机 Codex",
        "probe_io_error": "读取本地钩子状态时发生读写错误",
        "workspace_missing": "Codex 没有返回当前工程",
        "ambiguous_native_entry": "Codex 返回了重复的钩子",
        "invalid_host_response": "无法识别 Codex 返回的授权信息",
        "host_rpc_error": "Codex 未能完成授权查询",
    }.get(reason, "无法核实全部五项钩子的授权和启用状态")
    return attention + cause + "。请核对本机 Codex 和当前工程的钩子列表后重新检查。"


def development_checkout(root):
    """只识别检查器自身所属的开发仓，禁止从任意传入的消费工程加载开发脚本。"""
    return Path(__file__).resolve().parents[1] == root / "Assets/Framework/Agents" and (
        (root / ".nova").is_dir() or (root / ".agents/skills/nova-workflow-health").is_dir())


def development_review(root):
    """开发仓独立检查四项本地辅助；缺失或无法加载时不降级到消费反馈。"""
    script = root / ".agents/skills/nova-workflow-health/scripts/dev_hooks.py"
    try:
        if script.resolve() == script and script.is_file():
            return runpy.run_path(str(script))["task_review"](sys.modules[__name__])
    except (OSError, ValueError, ImportError, SyntaxError, KeyError, TypeError, RuntimeError):
        pass
    return {"scope": "development", "status": "blocked", "reason": "dev_checker_unavailable",
            "message": "Nova 开发任务已暂停。请同步仓库中的开发辅助脚本，再重新检查。"}


def feedback_ready(result):
    """只接受消费项目本次检查的完整五项结果。开发仓的本地辅助检查单独处理。"""
    return (result.get("status") == "ready" and not result.get("reason") and result.get("scriptStatus") == "current"
            and result.get("authorization") == "ready" and result.get("pending") == 0
            and result.get("disabled") == result.get("unapproved") == 0
            and result.get("eventStatus") == dict.fromkeys(EVENT_KEYS.values(), "ready"))


def task_review(root, *, with_discovery=False):
    """每次从当前工程重新取证。只重试查询不确定的情况，绝不复用历史决定。"""
    if development_checkout(root):
        return development_review(root)
    deadline = monotonic() + TASK_PROBE_SECONDS
    result = observe(root, for_task=True, deadline=deadline, with_discovery=with_discovery)
    if (result["status"] == "unknown" and result.get("scriptStatus") == "current"
            and monotonic() < deadline and result.get("probeStage") not in ("temporary_directory", "codex_launch_permission")
            and result.get("reason") not in ("definition_mismatch", "ambiguous_native_entry", "codex_unavailable")
            and not {"project_untrusted", "project_layer_disabled", "project_config_error"}.intersection(
                result.get("eventStatus", {}).values())):
        result = observe(root, for_task=True, deadline=deadline, with_discovery=with_discovery)
    if feedback_ready(result):
        return result

    reason = result.get("reason") or result.get("scriptReason")
    if result.get("scriptStatus") != "current" or reason == "definition_mismatch":
        reason = reason or "feedback_script_" + result.get("scriptStatus", "unknown")
    elif result["status"] == "blocked":
        reason = "feedback_disabled" if result.get("disabled") else "feedback_unapproved"
    else:
        reason = reason or "feedback_unverified"
    return dict(result, status="blocked", reason=reason,
                message="任务已暂停。「Nova 自动反馈机制」尚未就绪。" + task_message(result, reason))


def _task_workspace_matches(directory, root):
    """与 find-studio 的工程边界一致。只查标记，不解析别的工程或向上越过残缺的工程。"""
    markers = ("ProjectSettings/ProjectVersion.txt", "Packages/manifest.json", ".agents/nova-skills.lock.json",
               ".agents/nova-skills.transaction.json", ".agents/.nova-skills-staging")
    for folder in (directory, *directory.parents):
        if folder == root:
            return True
        for marker in markers:
            try:
                (folder / marker).lstat()
            except (FileNotFoundError, NotADirectoryError):
                continue
            return folder.samefile(root)
    # 工程外的工具仍可显式指定项目。
    return True


def review(project, *, task_start=False):
    """区分任务放行和单次状态诊断，保留诊断的 unknown 及具体原因。"""
    project = project.resolve()
    root = nova_project(project)
    if root is None:
        return review_status("not_applicable")
    if task_start:
        if not _task_workspace_matches(Path.cwd().resolve(), root) or not _task_workspace_matches(project, root):
            return review_status("blocked", authorization="unknown", reason="workspace_mismatch",
                                 message="任务目录与 --project 的工程不一致，或工程标记不完整。"
                                         "请核对工程根，在目标工程的任务目录重新检查。无需更改个人授权。")
        return task_review(root, with_discovery=True)
    result = observe(root, with_script_identity=True)
    if result["status"] != "blocked" and result["scriptStatus"] != "current":
        reason = result.get("reason") or result.get("scriptReason") or "feedback_script_" + result["scriptStatus"]
        return dict(result, status="unknown", reason=reason)
    return result


def project_task_blocker(project):
    """开发仓和消费工程分别核对任务授权。独立输入和不含开发工具的公开源码副本保持原行为。"""
    root = nova_project(Path(project).resolve())
    if root is None:
        return None
    if (not development_checkout(root)
            and (root / "Assets/Framework/Agents").resolve() == Path(__file__).resolve().parents[1]):
        return None
    result = task_review(root)
    return None if result["status"] == "ready" else result["message"]


def hook_state(row):
    """只按宿主实际返回的启用与信任状态分类，保留停用且待授权的组合。"""
    trust = row.get("trustStatus")
    enabled = row.get("enabled")
    needs_trust = trust in ("untrusted", "modified") and row.get("isManaged") is False
    if enabled is False:
        return "disabled_unapproved" if needs_trust else "disabled"
    if enabled is True and trust in ("trusted", "managed"):
        return "ready"
    if enabled is True and needs_trust:
        return "unapproved"
    return "trust_unknown"


def event_status(entries, native=None, *, unobserved="probe_unavailable"):
    """固定输出五个事件。先确认本地定义，再匹配同来源的宿主条目，不携带命令或路径。"""
    states = {}
    for event, key in EVENT_KEYS.items():
        definitions = [entry for entry in entries if entry.event == event]
        if len(definitions) != 1:
            states[key] = "definition_duplicate" if definitions else "definition_missing"
            continue
        if native is None:
            states[key] = unobserved
            continue
        candidates = [row for row in native.rows if row.get("eventName") == event]
        matches = [row for row in candidates if matches_entry(row, definitions[0])]
        if len(matches) == 1:
            states[key] = hook_state(matches[0])
        elif matches:
            states[key] = "host_duplicate"
        else:
            states[key] = "entry_mismatch" if candidates else native.missing
    return states


def classify_hooks(hooks, entries):
    """用同一次逐项匹配生成快照明细和原有授权摘要，保留部分失败时其余事件的直接证据。"""
    native = NativeHooks(hooks) if isinstance(hooks, list) else hooks
    events = event_status(entries, native, unobserved="global_disabled")
    issue = definition_issue(entries)
    if issue:
        return review_status("unknown", authorization="unknown", reason=issue, eventStatus=events)
    if hooks is None:
        return review_status("blocked", authorization="disabled", disabled=len(entries), unapproved=None, eventStatus=events)
    states = list(events.values())
    if "host_duplicate" in states:
        return review_status("unknown", authorization="unknown", reason="ambiguous_native_entry", eventStatus=events)
    if not set(states) <= {"disabled", "ready", "unapproved", "disabled_unapproved"}:
        return review_status("unknown", authorization="unknown", reason=native.reason or "not_discovered", eventStatus=events)
    disabled = states.count("disabled") + states.count("disabled_unapproved")
    pending = states.count("unapproved")
    unapproved = pending + states.count("disabled_unapproved")
    if disabled:
        authorization = "mixed" if pending else "disabled"
    else:
        authorization = "unapproved" if pending else "ready"
    return review_status("blocked" if disabled or pending else "ready", pending, authorization=authorization,
                         disabled=disabled, unapproved=unapproved, eventStatus=events)


def matches_entry(row, entry):
    """匹配当前工程的宿主钩子和配置项；宿主未给出命令时，用条目位置及处理器元数据核对。"""
    # native_hooks 已按工程配置来源筛选宿主返回的记录。
    command = row.get("command")
    if command is not None:
        # 较早的宿主只回传命令。若同时给出位置或触发条件，不能用另一个同名命令冒充。
        key = row.get("key", entry.key)
        return (command in entry.commands and isinstance(key, str)
                and os.path.normcase(key) == os.path.normcase(entry.key)
                and row.get("matcher", entry.matcher) == entry.matcher)
    key = row.get("key")
    return (entry.known_handler and isinstance(key, str) and os.path.normcase(key) == os.path.normcase(entry.key)
            and row.get("handlerType") == "command"
            and row.get("matcher") == entry.matcher and row.get("statusMessage") == entry.message
            and row.get("timeoutSec") == entry.timeout
            and re.fullmatch(r"sha256:[a-f0-9]{64}", row.get("currentHash") or "") is not None)


def snapshot_status(hooks, entries):
    """从共用核对结果中取出快照所需的授权状态。"""
    return classify_hooks(hooks, entries)["authorization"]


def observe(root, *, for_task=False, deadline=None, with_discovery=False, with_script_identity=False):
    """分开核对工程脚本与宿主授权。仅本机诊断展示前后两次核实的工程脚本摘要。"""
    unobserved = dict.fromkeys(EVENT_KEYS.values(), "probe_unavailable")
    result = review_status("unknown", authorization="unknown", scriptStatus="unknown", eventStatus=unobserved)
    try:
        entries = feedback_entries(root)
    except (OSError, ValueError, RuntimeError):
        return dict(result, reason="config_unreadable", scriptReason="config_unreadable")
    try:
        # 只在本次探测内复用同一源码的拆分计算。查询前后均重读源码、配置和落盘脚本。
        expected = lru_cache(maxsize=1)(event_digests)
        script_events = {}
        state, script_reason = script_status(entries, expected=expected, details=script_events)
        result["scriptStatus"] = state
        if for_task and script_events:
            result["scriptEvents"] = script_events
        if script_reason:
            result["scriptReason"] = script_reason
        result["eventStatus"] = event_status(entries)
        issue = definition_issue(entries)
        if not entries or (for_task and issue):
            return dict(result, reason=issue)
        if for_task and "binding_mismatch" in script_events.values():
            return dict(result, reason="definition_mismatch", scriptStatus="unknown")
        # 授权可绑定到被手改过的命令或不再触发的匹配规则。任务检查只接受本包支持的定义。
        if for_task and not issue and any(
                not entry.known_handler or entry.matcher != (POST_TOOL_MATCHER if entry.event == "postToolUse" else None)
                for entry in entries):
            return dict(result, reason="definition_mismatch")
        codex = codex_binary(root)
        if not codex:
            return dict(result, reason=issue or "codex_unavailable")
        # 严格只读会话可能连系统临时目录都不可写。此时还未连接宿主，不能据此要求成员重新授权。
        try:
            temporary = tempfile.TemporaryDirectory(prefix="nova-hook-review-")
        except OSError:
            return dict(result, reason="probe_io_error", probeStage="temporary_directory")
        with temporary as scratch:
            timeout = TASK_PROBE_SECONDS if for_task else None
            if deadline is not None:
                timeout = deadline - monotonic()
                if timeout <= 0:
                    return dict(result, reason="probe_timeout")
            discovery = {}

            def on_hooks(rpc, native):
                """先判断任务检查，再读取当前项目的技能列表。所有结果仍以查询后的定义复核为准。"""
                if not feedback_ready(dict(classify_hooks(native, entries), scriptStatus=state)):
                    return
                started = monotonic()
                discovery.update(status="unknown", source="separate-cli", currentSession="unknown")
                try:
                    from nova_skills import has_selection_trace
                    if not has_selection_trace(root):
                        discovery.clear()
                        return
                    until = started + DISCOVERY_RPC_SECONDS
                    observation = probe_discovery(root, rpc, deadline=min(until, deadline) if deadline is not None else until)
                    if monotonic() < until and (deadline is None or monotonic() < deadline):
                        discovery.update(observation)
                    else:
                        discovery["reason"] = "probe_timeout"
                except HookProbeError as exc:
                    known = ("selection_changed", "studio_source_unconfirmed", "framework_source_unconfirmed",
                             "closed_entry_conflict")
                    discovery["reason"] = str(exc) if str(exc) in known else "host_unavailable"
                except (OSError, ValueError, RuntimeError, KeyError, AttributeError, TypeError, ImportError, SyntaxError):
                    # 不能由诊断失败推断停用、授权失效或已成功发现。禁止把宿主报错写入结果。
                    discovery["reason"] = "check_incomplete"
                if (discovery.get("status") == "unknown" and (monotonic() - started >= DISCOVERY_RPC_SECONDS
                        or (deadline is not None and monotonic() >= deadline))):
                    # 限时器结束进程时通常先收到管道中断。仍应告诉使用者是查询超时。
                    discovery["reason"] = "probe_timeout"

            options = {}
            if for_task and with_discovery and state == "current":
                choice = root / "ProjectSettings/Nova/Collaboration.json"
                if choice.exists() or choice.is_symlink() or (root / ".agents").exists():
                    options["discovery"] = on_hooks
            rows = native_hooks(root, codex, scratch, timeout=timeout, **options)
        try:
            after = {}
            stable = (feedback_entries(root) == entries
                      and script_status(entries, expected=expected, details=after) == (state, script_reason)
                      and after == script_events)
        except (OSError, ValueError, RuntimeError):
            stable = False
        if not stable:
            result.pop("scriptEvents", None)
            return dict(result, scriptStatus="unknown", scriptReason="definitions_changed",
                        reason="definitions_changed", eventStatus=unobserved)
        classified = classify_hooks(rows, entries)
        # 定义缺项或宿主重复已在逐项状态中呈现，附加查询的真实超时也要随快照保留。
        if isinstance(rows, NativeHooks) and rows.reason in ("timeout_features", "timeout_project_config"):
            classified["reason"] = rows.reason
        result.update(classified)
        if with_script_identity and state == "current":
            # script_status 已逐项核对文件名、文件字节和包内实现。独立查询看不到原聊天加载或执行的版本。
            result["scriptIdentity"] = {
                "source": "project_files", "currentSession": "unknown", "lastCallback": "unknown",
                "sha256": {EVENT_KEYS[e.event]: e.script.stem.removeprefix("nova_issues_agent-") for e in entries},
            }
        if discovery and feedback_ready(result):
            result["skillDiscovery"] = discovery
        return result
    except TimeoutError:
        return dict(result, reason="probe_timeout")
    except HookProbeError as error:
        # 启动前已被系统拒绝时没有授权证据。同一会话立即重试无益，独立快照仍用原原因码。
        if for_task and str(error) == "codex_launch_failed" and isinstance(error.__cause__, PermissionError):
            return dict(result, reason="codex_launch_failed", probeStage="codex_launch_permission")
        return dict(result, reason=str(error))
    except OSError:
        return dict(result, reason="probe_io_error")
    except (ValueError, KeyError, TypeError, RuntimeError, AttributeError):
        return dict(result, reason="invalid_host_response")


def snapshot_review(project):
    """只读返回快照所需的宿主授权和脚本状态，供 Editor 采集，无需成员处理任务提醒。"""
    try:
        root = nova_project(Path(project).resolve())
        if root is not None:
            observed = observe(root)
            sample = {"status": observed["authorization"], "scriptStatus": observed["scriptStatus"],
                      "eventStatus": observed["eventStatus"]}
            for key in ("reason", "scriptReason"):
                if key in observed:
                    sample[key] = observed[key]
            return sample
        reason = "project_unavailable"
    except (OSError, ValueError, RuntimeError):
        reason = "probe_io_error"
    return {"status": "unknown", "scriptStatus": "unknown", "reason": reason,
            "scriptReason": "probe_unavailable",
            "eventStatus": dict.fromkeys(EVENT_KEYS.values(), "probe_unavailable")}


def task_menu(project, groups):
    """仅在检查通过后读取同一安装包的用途。参数只传分组名，不能转入选用或观测。"""
    try:
        root = nova_project(project.resolve())
        if root is None:
            return None
        _, package = resolved_nova_package(root, FRAMEWORK, allow_unlocked_local=True)
        if package != Path(__file__).resolve().parents[2]:
            return None
        script = package / "Agents/Skills/nova-project-development/scripts/find-studio.py"
        if script.resolve() != script or not script.is_file():
            return None
        menu = subprocess.run([sys.executable, "-I", "-S", "-B", str(script), "--menu", *groups, "--with-basics"],
                              cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=5, **NO_WINDOW_OPTIONS)
        if menu.returncode == 0:
            return menu.stdout.decode("utf-8").replace("\r\n", "\n")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        pass
    return None


def selection_menu(scan, groups):
    """只列本次点名且完整匹配的职责。未点名时列可核对的制作入口，不读取旧手册。"""
    def stop(reason):
        """本次专项查阅到此结束。恢复建议只供用户后续操作，不能触发自动查找或换用其他职责。"""
        return ("立即停止本次制作专项查阅。只向用户说明「" + reason +
                "」不补充旧任务的答案或通用示例。即使用户点名也不调用工具，不搜索或读取绑定、"
                "入口文件、包内正文、包缓存或同名副本，不沿用历史答案。其他职责不可替代。")

    if scan.get("status") != "observed":
        if scan.get("reason") == "closed_entry_conflict":
            return stop("项目已选择关闭官方入口，但工程根仍有同名入口或链接。请保留原文件，"
                        "在 PlugPals 的「本地项目职责」核对归属，不要按名称删除。")
        if scan.get("reason") == "framework_source_unconfirmed":
            return stop("工程技能与当前 Framework 不一致。请保留项目文件，在 PlugPals 中核对安装位置和项目职责，重新预览后再检查。无需重新授权。")
        if scan.get("reason") == "studio_source_unconfirmed":
            return stop("制作包来源或职责尚未核实。请在 PlugPals 的 Game Studios 详情核对安装位置、仓库和包内容，再预览项目职责与当前入口的差异。无需重新授权。")
        return stop("入口状态尚未核实。请在 PlugPals 检查项目职责和同步状态。")
    prefix = "nova-project-game-"
    disabled = {name for name in scan.get("disabled", ()) if name.startswith(prefix)}
    conflicts = {name for name in scan.get("conflict", ()) if name.startswith(prefix)}
    missing = {name for name in scan.get("missing", ()) if name.startswith(prefix)}
    available = {name for name in scan["enabled"] if name.startswith(prefix)} - disabled - conflicts - missing
    requested = {group if group.startswith(prefix) else prefix + group for group in groups} if groups else available
    notice = ""
    extra = scan.get("unexpectedCount", 0)
    if extra:
        notice = f"独立扫描发现 {extra} 个未登记的名称与官方技能相同。按名称选择可能带入其他内容。"
    if conflicts and (not groups or conflicts & requested):
        notice += "制作入口存在同名、来源或启用状态冲突。个人停用某个路径后，同名技能仍可能可用。请暂停冲突项。"
    # 拒绝查阅时只说明保留与核对方法，不引导助手继续查找或操作这些文件。
    stopped_notice = notice + "请保留原文件，分别核对工程根和任务目录的入口来源及启用状态。" if notice else ""
    if scan.get("mode") == "off":
        return stop("项目已关闭官方入口。请保留个人设置，不使用旧会话入口或旧手册。" + stopped_notice)
    if scan.get("mode") not in ("selected", "all"):
        return stop("项目职责范围尚未核实。请在 PlugPals 核对项目选择。")
    # missing 来自宿主的技能列表。受管文件已由 selection_inventory 另行核对，
    # 不能把名单缺项当成文件丢失，也不能用独立扫描代替当前会话。
    refresh = ("请在当前 Codex 刷新工程根和任务目录的技能列表后复核。"
               "没有刷新入口时，保存工作后重新打开 Codex 再核对。保留个人设置。")
    not_listed = "项目已选择该职责，但 Codex 未在所有受检目录列出对应入口。" + refresh
    # 先核对本次请求的全集。不能在混合请求中只执行已选的部分，也不能把未选择误报为个人停用。
    if groups and not requested <= available:
        reasons = []
        if requested & disabled:
            reasons.append("部分所需职责在本机已停用。请保留个人设置。")
        if requested & missing:
            reasons.append(not_listed)
        if requested - available - disabled - missing - conflicts:
            reasons.append("项目未启用所需的制作职责。请核对职责名称和 PlugPals 中的项目选择。")
        return stop("".join(reasons) + stopped_notice)
    # 拒绝时只交代用户能处理的原因，把给助手的核对步骤留在有候选的总览里。
    if not requested:
        notice = stopped_notice
        if disabled:
            notice += "本机已停用部分制作入口。请保留个人设置。"
        if missing:
            notice += not_listed
        return stop(notice or "项目未启用制作职责。请在 PlugPals 核对项目选择。")
    if scan.get("studioGuide") == "legacy":
        return stop(stopped_notice + "当前登记的制作包未提供公开查阅操作。请在 PlugPals 核对兼容版本，不沿用旧手册。")
    if scan.get("studioGuide") != "read-guide":
        return stop(stopped_notice + "当前制作包的查阅方式尚未核实。请在 PlugPals 检查包版本和入口同步状态。")
    if notice:
        notice += "请保留原文件，核对工程根和任务目录中的 .agents/skills。"
    if not groups:
        if disabled:
            notice += ("独立扫描显示本机已停用部分制作入口。先对照 skillDiscovery.disabled 与本次需求。"
                       "需求对应停用项时，直接答复「本机已停用」并停止查阅。即使点名也不搜索或读取其入口文件、"
                       "包内正文或包缓存，不沿用历史答案。其他职责不可替代停用项。保留个人设置。")
        # 项目撤下一项后，宿主和旧对话仍可能记得它。总览不能把剩余项当成本次查阅目标。
        absent = "所需职责不在其中时，按本轮检查说明原因并停止专项查阅。"
        if missing:
            absent += ("若在 skillDiscovery.missing 中，只向用户说明「" + not_listed +
                       "」只有确认项目未选择该职责时才说明未选择。")
        else:
            absent += "项目未选择时直接说明「项目未启用该职责」。"
        return (notice + "职责总览仅供匹配本次需求。先对照 skillDiscovery.enabled，不打开文件。" + absent +
                "即使点名也不搜索入口或包缓存，不沿用历史答案。其他职责不可替代，只有一个候选时也一样。"
                "仅当任务确属下列职责时，在原任务检查中用 --menu 加对应名称单独核对，再确认当前会话状态。"
                "可选职责为 " + "、".join(sorted(available)) + "。")
    return (notice + "独立扫描查到 " + "、".join(sorted(requested)) +
            "。请核对当前会话已启用同名入口，位置为工程根下 .agents/skills/<技能名>/SKILL.md。"
            "当前会话已停用时停止查阅，保留个人设置。缺项或位置不一致时也停止，不沿用旧答案，提示用户「" + refresh + "」"
            "仅在当前会话已启用且位置一致时，重读对应 SKILL.md，再通过 nova.project.studio.read-guide 查询，由编辑器复核当前包和职责。")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--project", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", action="store_true", help="read the current authorization of all five feedback hooks")
    mode.add_argument("--task-start", action="store_true", help="check for pending or disabled hooks before continuing the task")
    parser.add_argument("--menu", nargs="*", metavar="入口", help="通过任务检查后，默认模式附制作方法用途，职责选择模式提示查阅方式")
    parser.add_argument("--with-basics", action="store_true", help="与 --menu 同用，仅默认模式读取共同入口和最小原则")
    args = parser.parse_args()
    if args.menu is not None or args.with_basics:
        if not args.task_start or args.menu is None or not args.with_basics:
            parser.error("合并查阅请使用 --task-start --menu [入口 ...] --with-basics")
        if any(not re.fullmatch(r"[a-z][a-z0-9-]{0,60}", group) for group in args.menu):
            parser.error("--menu 仅接受制作入口名")
        if __name__ == "__main__" and hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
    if args.snapshot:
        print(compact(snapshot_review(args.project)))
        return 0
    try:
        result = review(args.project, task_start=args.task_start)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        result = review_status("blocked" if args.task_start else "unknown", reason="probe_failed")
    print(compact(result))
    if args.menu is not None and feedback_ready(result):
        if "skillDiscovery" in result:
            # 项目选择模式禁止回退到旧手册。这里只给恢复或查阅路径，不加载方法，不代选职责。
            print(selection_menu(result["skillDiscovery"], args.menu))
            return 0
        # 首行保持授权回执。速查失败不改变授权结论，也不把半份手册交给调用方。
        body = task_menu(args.project, args.menu)
        if body:
            print(body, end="")
        else:
            print("制作速查不可用。请核对当前工程的包绑定、技能登记和同步状态，暂不沿用旧入口。")
    return 2 if args.task_start and result["status"] != "ready" else 0


if __name__ == "__main__":
    sys.exit(main())
