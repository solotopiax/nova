#!/usr/bin/env python3
"""Start the standalone nova-issues-server and manage its local data."""

import argparse
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
import gzip
import hashlib
import hmac
from http import cookies
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import ip_address, ip_network
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, quote, unquote, urlsplit

import identity
import operations
import patrol_report
import patrol_versions
import version_health
import studio
from database import (
    ACTIVITY_SECTIONS, RECENT_REPORT_DAYS, TIMELINE_FIELDS, WORKFLOW_GAPS,
    Conflict, Database, EnrollmentLimit, SnapshotReferenceError,
)
from maintenance import DatabaseMaintenance, DiskCleanupBusy, backup, database_file_status, error_code, error_location, service_log
from issue_notifications import IssueNotifier, retry_unconfirmed
from report_time import beijing_day
from monitor import LATEST_FRAMEWORK_PACKAGE, REPORTING_DEFECTS, Monitor
from diagnostic_export import ExportError, write_diagnostics
from automation_diagnostics import read_automation_diagnostics
from protocol import (
    InvalidInput, MAINTAINER_ISSUE_STATES, UUID, VERSION, enum, int_range, key, label, obj, records, validate_event,
    validate_operation_batch, validate_play_batch,
)
from registries import REGISTRIES, RegistryVersions, package_version
from usage_analysis import (
    UNITY_USAGE_DESCRIPTIONS, USAGE_DESCRIPTIONS, USAGE_ENTRY_TYPES, USAGE_MODULES, USAGE_SOURCES,
    load_usage_descriptions, load_usage_modules, usage_breakdown, usage_description,
)


ROOT = Path(__file__).resolve().parent
ACCOUNTS = ("taoye", "yingzheng")
COOKIE = "nova_issues_session"
SESSION_COOKIE_MAX_AGE = 400 * 24 * 60 * 60
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")
GITLAB_SSH_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?\Z")
MAX_BODY = 256 * 1024
MAX_ACTIVITY_ID = 9007199254740991
AUTO_REPORT_NETWORKS = tuple(map(ip_network, ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/nova-mark.png": ("nova-mark.png", "image/png"),
}


def load_web_assets():
    """一次性读取当前服务提供的 Web 文件。"""
    return {route: ((ROOT / "web" / filename).read_bytes(), content_type)
            for route, (filename, content_type) in ASSETS.items()}


def source_gitlab_ssh_host():
    """使用内部 Nova 源码仓库的远端作为部署默认值。"""
    checkout = ROOT.parents[1]
    if not (checkout / ".git").exists() or not (checkout / ".nova" / "NOVA.md").is_file():
        return ""
    try:
        origin = subprocess.check_output(["git", "--no-optional-locks", "remote", "get-url", "origin"],
                                         cwd=checkout, stderr=subprocess.DEVNULL, timeout=2).decode("utf-8").strip()
        scp = re.fullmatch(r"git@([A-Za-z0-9.-]+):\S+", origin)
        if scp:
            host = scp[1]
        else:
            url = urlsplit(origin)
            host = url.hostname if url.scheme in ("https", "http", "ssh") else None
        return host if host and GITLAB_SSH_HOST.fullmatch(host) else ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def runtime_revision(assets=None, descriptions=None, modules=None, notes=None):
    """用服务端源码和实际加载的 Web 内容生成可核对的版本标识。"""
    digest = hashlib.sha256()
    for name in ("serve.py", "operations.py", "monitor.py", "patrol_rules.py", "patrol_report.py", "patrol_versions.py", "version_health.py", "report_time.py", "identity.py", "database.py", "maintenance.py", "capacity_monitor.py", "project_diagnostics.py", "diagnostic_export.py",
                 "work_calendar.py", "calendar_update.py", "heartbeat_store.py", "protocol.py", "snapshot_reasons.py", "compact_usage.py", "registries.py", "usage_analysis.py", "automation_diagnostics.py", "workflow_improvements.py",
                 "compilation_review.py", "issue_notifications.py", "studio.py", "studio_catalog.py", "studio_metrics.py", "studio-catalog.json", "studio-events.json"):
        digest.update(hashlib.sha256((ROOT / name).read_bytes()).digest())
    if assets is None:
        assets = load_web_assets()
    for content, _ in assets.values():
        digest.update(hashlib.sha256(content).digest())
    if descriptions is None:
        descriptions = load_usage_descriptions()
    if modules is None:
        modules = load_usage_modules()
    if notes is None:
        notes = version_health.release_notes(version_health.CHANGELOG)
    digest.update(hashlib.sha256(json.dumps([descriptions, modules, notes], sort_keys=True).encode("utf-8")).digest())
    return digest.hexdigest()


def activity_positions(query, suffix):
    """读取浏览器按栏目保存的接收编号或旧版已读数量。"""
    positions = {}
    for section in ACTIVITY_SECTIONS:
        values = query.get(f"{section}_{suffix}")
        if values is None:
            continue
        if len(values) != 1 or len(values[0]) > 16 or not values[0].isdecimal():
            raise InvalidInput("已读进度无效。")
        positions[section] = int_range(int(values[0]), 0, MAX_ACTIVITY_ID)
    return positions


def unread_filter(value, *, timeline=False):
    """校验本浏览器的已读进度和最近收到的上报位置，仅供本次列表查询。"""
    obj(value, ("after", "through", "viewed"), ("partial",) if timeline else ())
    if not isinstance(value["viewed"], list):
        raise InvalidInput("已读进度无效。")
    selection = {
        "unread_after": int_range(value["after"], 0, MAX_ACTIVITY_ID),
        "unread_through": int_range(value["through"], 0, MAX_ACTIVITY_ID),
        "unread_viewed": json.dumps([int_range(item, 1, MAX_ACTIVITY_ID) for item in value["viewed"]]),
    }
    if timeline:
        partial = value.get("partial", [])
        if not isinstance(partial, list):
            raise InvalidInput("逐次调用的已读进度无效。")
        for pair in partial:
            if not isinstance(pair, list) or len(pair) != 2:
                raise InvalidInput("逐次调用的已读进度无效。")
            int_range(pair[0], 1, MAX_ACTIVITY_ID)
            int_range(pair[1], 1, 2_147_483_647)
        selection["unread_partial"] = json.dumps(partial)
    return selection


def usage_query_scope(query):
    project = query.get("project", [""])[0]
    module = query.get("module", [""])[0]
    entry = enum(query.get("entry", [""])[0], ("", *USAGE_ENTRY_TYPES, "legacy"))
    return {"project_id": key(project) if project else "", "module": key(module) if module else "",
            "source": enum(query.get("source", [""])[0], ("", *USAGE_SOURCES)),
            "entry": "" if entry == "legacy" else entry or None}


def timeline_cutoff(query):
    through = query.get("through")
    if through is None:
        return None
    if len(through) != 1 or not re.fullmatch(r"[0-9]{1,16}", through[0]):
        raise InvalidInput("接收位置无效。")
    return int_range(int(through[0]), 0, MAX_ACTIVITY_ID)


def usage_exact_filters(query, prefix="", *, legacy_empty_scope=False):
    """区分未选择该维度与显式选中空值，每个维度一次传给 SQLite。"""
    filters = {}
    for field in TIMELINE_FIELDS:
        parameter = prefix + field
        if parameter not in query:
            continue
        values = list(dict.fromkeys(query[parameter]))
        if legacy_empty_scope and field in ("project", "module", "source", "entry"):
            values = [value for value in values if value]
            if not values:
                continue
        if field in ("project", "module"):
            values = [key(value) for value in values]
        elif field == "source":
            values = [enum(value, USAGE_SOURCES) for value in values]
        elif field == "entry":
            values = [enum(value, (*USAGE_ENTRY_TYPES, "legacy")) for value in values]
        else:
            values = [label(value, 255, empty=field in ("reporter", "os", "unity", "framework")) for value in values]
        filters[field] = values
    return filters


def requested_page(query, default_size=50, *, sizes=("10", "50", "100", "200")):
    """接受维护台使用的页大小，兼容没有分页参数的旧请求。"""
    if "page" not in query and "page_size" not in query:
        return None
    number = query.get("page", ["1"])
    size = query.get("page_size", [str(default_size)])
    if (len(number) != 1 or not re.fullmatch(r"[0-9]{1,10}", number[0])
            or len(size) != 1 or size[0] not in sizes):
        raise InvalidInput("页码或每页条数无效。")
    return int_range(int(number[0]), 1, 2147483647), int(size[0])


def password_hash(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=1, maxmem=64 << 20)


def account_version(salt, password_digest):
    """以当前账号的凭据标记验证长期会话。"""
    return hashlib.sha256(salt + password_digest).hexdigest()


def read_accounts(path):
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, dict) or set(values) != set(ACCOUNTS):
        raise ValueError("账号文件必须恰好包含服务的两个内置账号。")
    result = {}
    for name, value in values.items():
        obj(value, ("salt", "hash"))
        salt, hashed = bytes.fromhex(value["salt"]), bytes.fromhex(value["hash"])
        if len(salt) != 16 or len(hashed) != 64:
            raise ValueError("账号文件中的密码摘要格式无效。")
        result[name] = (salt, hashed)
    return result


def seed_accounts(path):
    if path.exists():
        raise ValueError("账号文件已存在。请为新部署选择独立路径。")
    result = {}
    for user in ACCOUNTS:
        password = getpass(f"{user} 的密码：")
        if len(password) < 12 or len(password) > 256:
            raise ValueError("密码长度须介于 12 到 256 字符。")
        salt = secrets.token_bytes(16)
        result[user] = {"salt": salt.hex(), "hash": password_hash(password, salt).hex()}
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")


class LoginLimits:
    def __init__(self):
        self.attempts = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, address):
        stamp = time.monotonic()
        with self.lock:
            if len(self.attempts) >= 1024:
                self.attempts = defaultdict(deque, {
                    ip: events for ip, events in self.attempts.items() if events and stamp - events[-1] < 90
                })
                if len(self.attempts) >= 1024 and address not in self.attempts:
                    return False
            entries = self.attempts[address]
            while entries and stamp - entries[0] >= 90:
                entries.popleft()
            if len(entries) >= 8:
                return False
            entries.append(stamp)
            return True

    def clear(self, address):
        with self.lock:
            self.attempts.pop(address, None)


class NovaIssuesServer(HTTPServer):
    request_queue_size = 64

    def __init__(self, address, database, accounts, tls=None, *, gitlab_ssh_host=""):
        if gitlab_ssh_host and not GITLAB_SSH_HOST.fullmatch(gitlab_ssh_host):
            raise ValueError("公司 GitLab SSH 主机名格式无效。")
        self.database = database
        self.accounts = accounts
        self.tls = tls
        self.gitlab_ssh_host = gitlab_ssh_host
        self.login_limits = LoginLimits()
        self.enrollment_limits = LoginLimits()
        self.registry_versions = RegistryVersions()
        self.slots = threading.BoundedSemaphore(32)
        self.pool = ThreadPoolExecutor(max_workers=32)
        self.assets = load_web_assets()
        self.usage_descriptions = load_usage_descriptions()
        self.usage_modules = load_usage_modules()
        self.framework_notes = version_health.release_notes(version_health.CHANGELOG)
        self.revision = runtime_revision(self.assets, self.usage_descriptions, self.usage_modules, self.framework_notes)
        self.maintenance = DatabaseMaintenance(database)
        self.issue_notifier = IssueNotifier(database)
        self.monitor = Monitor(database, self.maintenance.monitor_path,
                               latest_framework=self.latest_framework_version, framework_releases=self.framework_releases)
        self._latest_framework_cache = (None, 0.0, None)
        # 每个维护账号只保留最近一次确认，确认仅对发起预览的会话和范围有效。
        self.cleanup_previews = {}
        self.cleanup_lock = threading.Lock()
        self.db_error_times = {}
        self.db_error_lock = threading.Lock()
        self.usage_warm_lock = threading.Lock()
        self.usage_warm_job = None
        self.usage_warm_after = 0
        super().__init__(address, Handler)

    def prepare_usage_views(self, view, through):
        """只在维护台有人访问时准备两个默认视图。所有会话共用一个任务，不排队补算过时的页面。"""
        with self.usage_warm_lock:
            if time.monotonic() < self.usage_warm_after or (self.usage_warm_job and not self.usage_warm_job.done()):
                return
            self.usage_warm_after = time.monotonic() + 10
            self.usage_warm_job = self.pool.submit(self._warm_usage_views, view, through)

    def _warm_usage_views(self, view, through):
        """沿用页面查询自身的版本、时间窗和筛选校验。当前栏由前台请求加载，后台不触碰已读进度。"""
        try:
            if view != "usage":
                self.database.list_usage_timeline(30, play_view="grouped", through=through)
            if view != "analysis":
                self.database.usage_analysis(14, through=through)
            if view != "usage":
                self.database.usage_timeline_options(30, through=through)
        except Exception as error:
            service_log(f"后台准备使用统计失败，页面将按需查询，出错位置 {error_location(error)}。", sys.stderr)

    def latest_framework_version(self):
        """从包仓库目录取 Nova 框架最新版本，短时缓存供版本滞后诊断使用。"""
        stamp = time.monotonic()
        if self._latest_framework_cache[0] is not None and stamp - self._latest_framework_cache[1] < 120:
            return self._latest_framework_cache[0]
        versions = self.registry_versions.for_packages((LATEST_FRAMEWORK_PACKAGE,))
        source = versions.get(LATEST_FRAMEWORK_PACKAGE, {})
        latest = source.get("latest")
        self._latest_framework_cache = (latest, stamp, REGISTRIES.get(source.get("registry")))
        return latest

    def framework_releases(self):
        """沿用 latest 选中的仓库和包元数据缓存，不跨仓拼接发行序列。"""
        latest, _, registry = self._latest_framework_cache
        if not registry or not latest:
            return None
        key = (registry, LATEST_FRAMEWORK_PACKAGE)
        metadata, _ = self.registry_versions.package_metadata([key], time.monotonic() + 4)
        return metadata.get(key)

    def log_database_failure(self, operation, code, error=None):
        """同类请求持续遇到同一数据库错误时，每分钟最多记录一次。"""
        key = (operation, code)
        stamp = time.monotonic()
        with self.db_error_lock:
            previous = self.db_error_times.get(key)
            if previous is not None and stamp - previous < 60:
                return
            self.db_error_times[key] = stamp
        location = f"，出错位置 {error_location(error)}" if error is not None else ""
        service_log(f"{operation}返回 HTTP 503，数据库错误 {code}{location}。", sys.stderr)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.close_request(request)
            return
        self.pool.submit(self.serve_request, request, client_address)

    def serve_request(self, request, client_address):
        try:
            request.settimeout(8)
            if self.tls:
                request = self.tls.wrap_socket(request, server_side=True)
            self.finish_request(request, client_address)
        except (OSError, TimeoutError):
            pass
        finally:
            self.shutdown_request(request)
            self.slots.release()

    def server_close(self):
        with self.usage_warm_lock:
            self.usage_warm_after = float("inf")
        super().server_close()
        self.monitor.close()
        self.maintenance.close()
        self.pool.shutdown()
        self.issue_notifier.close()
        self.registry_versions.close()


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Handler(BaseHTTPRequestHandler):
    server_version = "nova-issues-server"
    sys_version = ""

    def log_message(self, _format, *args):
        pass

    def reply(self, status, payload, content_type="application/json; charset=utf-8", headers=()):
        content = payload if isinstance(payload, bytes) else json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        # 只压缩维护台的文本资源和大查询。登录、凭据、附件及上报回执沿用原传输方式。
        if status == 200 and len(content) >= 4096 and not headers:
            path = urlsplit(self.path).path
            asset = path in self.server.assets and content_type.startswith("text/")
            resource = path.removeprefix("/api/maintainer/")
            query = (resource != path and resource != "api-tokens" and content_type.startswith("application/json")
                     and (self.command == "GET" or resource in ("issues", "usage", "usage-timeline", "usage-analysis")))
            if asset or query:
                headers = (("Vary", "Accept-Encoding"),)
                if self.accepts_gzip():
                    content = gzip.compress(content, compresslevel=1)
                    headers += (("Content-Encoding", "gzip"),)
        self.reply_headers(status, content_type, len(content), headers)
        self.wfile.write(content)

    def accepts_gzip(self):
        """浏览器明确允许 gzip 时才启用；未声明、禁用或权重无效时返回原文。"""
        for value in self.headers.get("Accept-Encoding", "").lower().split(","):
            name, sep, weight = value.strip().partition(";")
            if name.strip() == "gzip":
                if not sep:
                    return True
                match = re.fullmatch(r"\s*q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?)\s*", weight)
                return bool(match and float(match[1]) > 0)
        return False

    def reply_headers(self, status, content_type, length, headers):
        if self.remote_action:
            service_log(f"{self.remote_action}，HTTP {status}。", sys.stdout)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()

    def download_diagnostics(self, project):
        # 构建完成后才发送附件头，旧归档损坏时给出正常错误响应；慢速下载不占住读事务。
        if not self.server.database.project_visible(project):
            raise HttpError(404, "没有找到对应项目。")
        try:
            attachment = tempfile.TemporaryFile()
        except OSError as error:
            raise HttpError(503, "无法建立诊断附件，请检查服务的临时存储。") from error
        with attachment:
            try:
                filename = write_diagnostics(self.server.database, project, attachment,
                                             descriptions=self.server.usage_descriptions, module_names=self.server.usage_modules)
                attachment.flush()
            except ExportError as error:
                raise HttpError(503, str(error)) from error
            except OSError as error:
                raise HttpError(503, "诊断文件写入失败，请检查服务的临时存储。") from error
            if filename is None:
                raise HttpError(404, "没有找到对应项目。")
            disposition = f"attachment; filename=\"nova-issues-{project}.md\"; filename*=UTF-8''{quote(filename, safe='')}"
            length = attachment.tell()
            attachment.seek(0)
            self.reply_headers(200, "text/markdown; charset=utf-8", length, [("Content-Disposition", disposition)])
            shutil.copyfileobj(attachment, self.wfile, 64 * 1024)

    def body(self):
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
            raise HttpError(415, "请使用 JSON 请求。")
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 7 or not 1 <= int(length) <= MAX_BODY:
            raise HttpError(413, "请求体缺失或超限。")
        try:
            return json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError) as exc:
            raise InvalidInput("JSON 格式无效。") from exc

    def project_credentials(self):
        project = self.headers.get("X-Nova-Project", "")
        scheme, sep, token = self.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not sep or not TOKEN.fullmatch(token):
            raise HttpError(401, "需要项目上报凭据。")
        return key(project), token

    def browser_session(self, *, mutation=False):
        try:
            cookie = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            token = cookie[COOKIE].value if COOKIE in cookie else ""
        except cookies.CookieError:
            token = ""
        session = self.server.database.session(token) if TOKEN.fullmatch(token) else None
        if not session:
            raise HttpError(401, "请先登录。")
        account = self.server.accounts.get(session["username"])
        version = session["account_version"]
        if account is None or (version is not None and not hmac.compare_digest(version, account_version(*account))):
            raise HttpError(401, "请先登录。")
        if mutation:
            self.require_origin()
            csrf = self.headers.get("X-Nova-CSRF", "")
            if not TOKEN.fullmatch(csrf) or not hmac.compare_digest(csrf, session["csrf"]):
                raise HttpError(403, "会话校验失败，请刷新页面。")
        return token, session

    def require_origin(self):
        host = self.headers.get("Host", "")
        scheme = "https" if self.server.tls else "http"
        if not host or self.headers.get("Origin", "") != f"{scheme}://{host}":
            raise HttpError(403, "请求必须来自本服务页面。")

    def session_cookie(self, token, max_age):
        secure = "; Secure" if self.server.tls else ""
        return ("Set-Cookie", f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}{secure}")

    def login(self):
        self.require_origin()
        data = obj(self.body(), ("username", "password"))
        username, password = data["username"], data["password"]
        if not isinstance(username, str) or len(username) > 80 or not isinstance(password, str) or len(password) > 256:
            raise InvalidInput("账号或密码格式无效。")
        address = self.client_address[0]
        if not self.server.login_limits.allow(address):
            raise HttpError(429, "登录尝试过多，请稍后再试。")
        salt, wanted = self.server.accounts.get(username, (bytes(16), bytes(64)))
        accepted = hmac.compare_digest(password_hash(password, salt), wanted)
        if not accepted or username not in self.server.accounts:
            raise HttpError(401, "账号或密码错误。")
        self.server.login_limits.clear(address)
        token, csrf = self.server.database.start_session(username, account_version(salt, wanted))
        self.reply(200, {"username": username, "csrf": csrf},
                   headers=(self.session_cookie(token, SESSION_COOKIE_MAX_AGE),))

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_DELETE(self):
        self.dispatch("DELETE")

    def dispatch(self, method):
        self.remote_action = None
        try:
            self.route(method, urlsplit(self.path))
        except HttpError as exc:
            self.reply(exc.status, {"error": str(exc)})
        except SnapshotReferenceError as exc:
            self.reply(412, {"error": str(exc)})
        except (InvalidInput, UnicodeError) as exc:
            self.reply(400, {"error": str(exc) if isinstance(exc, InvalidInput) else "请求编码无效。"})
        except Conflict as exc:
            self.reply(409, {"error": str(exc)})
        except EnrollmentLimit:
            self.reply(429, {"error": "自动登记请求过多，请稍后重试。"})
        except PermissionError:
            self.reply(401, {"error": "项目凭据无效。"})
        except sqlite3.Error as error:
            path = urlsplit(self.path).path
            default_operation = "维护台请求" if path.startswith("/api/maintainer/") else "数据库请求"
            operation = {"/api/v1/reports": "项目上报", "/api/v1/auto-reports": "项目自动上报",
                         "/api/session": "账号登录" if method == "POST" else "读取登录状态",
                         "/api/session/logout": "退出登录"}.get(path, default_operation)
            self.server.log_database_failure(operation, error_code(error), error)
            self.reply(503, {"error": "数据库暂时不可用。"})

    def route(self, method, url):
        path = url.path
        db = self.server.database
        if method == "GET" and path in self.server.assets:
            content, content_type = self.server.assets[path]
            self.reply(200, content, content_type)
        elif method == "GET" and path == "/health":
            automatic = self.allows_automatic_reporting()
            maintenance = self.server.maintenance.status()
            if "status_read_error" in maintenance:
                self.server.log_database_failure("健康检查", maintenance["status_read_error"])
                self.reply(503, {"error": "数据库暂时不可用。", "status": "degraded", "service": "nova-issues-server",
                                 "revision": self.server.revision, "database_maintenance": maintenance})
                return
            self.reply(200, {"status": "ok", "service": "nova-issues-server", "protocol": 1,
                             "heartbeat_support": True, "workspace_device_v1": True,
                             "snapshot_reference": True, "monitor_api": True, "studio_usage": studio.capabilities(),
                             "monitor_settings": self.server.monitor.settings,
                             "work_calendar": self.server.monitor.calendar.status(int(time.time())),
                             "last_patrol_at": self.server.monitor.last_patrol,
                             "last_full_patrol_at": self.server.monitor.metrics["full_at"],
                             "patrol_error": self.server.monitor.last_error,
                             "dawei_notifications": self.server.issue_notifier.status(),
                             "automatic_reporting": automatic, "codex_telemetry": True, "compiler_context": True,
                             "project_snapshot_details": True, "git_user_name_reporting": True, "snapshot_git_name_error": True,
                             "gitlab_username_reporting": True, "snapshot_gitlab_identity": True,
                             "gitlab_ssh_host": self.server.gitlab_ssh_host if automatic else "",
                             "snapshot_operating_system": True, "snapshot_version_and_hook_counts": True,
                             "point_in_time_snapshots": True, "snapshot_hook_script": True, "snapshot_hook_evidence": True,
                             "snapshot_hook_events": True, "snapshot_codex_runtime": True, "snapshot_prompt_delivery": True,
                             "snapshot_activity_v1": True, "operation_batch_v1": True,
                             "snapshot_hook_failure_details": True, "snapshot_hook_probe_stage": True, "pipify_failure_reason": True,
                             "hook_activity": True, "implementation_tracking": True,
                             "unified_snapshots": True, "snapshot_schema": 2,
                             "execution_evidence": True, "feedback_timings": True, "play_call_counts": True,
                             "play_call_times": True, "play_batch_v1": True, "usage_drivers": True,
                             "compact_reports": True, "unity_mcp_monitoring": True,
                             "workflow_monitoring": True, "database_maintenance": maintenance,
                             "revision": self.server.revision})
        elif method == "POST" and path == "/api/session":
            self.login()
        elif method == "GET" and path == "/api/session":
            token, session = self.browser_session()
            headers = (self.session_cookie(token, SESSION_COOKIE_MAX_AGE),) if session["account_version"] else ()
            self.reply(200, {"username": session["username"], "csrf": session["csrf"]}, headers=headers)
        elif method == "POST" and path == "/api/session/logout":
            token, _ = self.browser_session(mutation=True)
            db.end_session(token)
            self.reply(200, {"ok": True}, headers=(self.session_cookie("", 0),))
        elif method == "POST" and path == "/api/v1/reports":
            project, token = self.project_credentials()
            event = validate_event(self.body())
            if event["kind"] == "studio_usage":
                raise InvalidInput("制作观测请使用工作区观测接口。")
            self.report_receipt(event, db.ingest(project, event, token))
        elif method == "POST" and path == "/api/v1/studio-reports":
            if not self.allows_automatic_reporting():
                raise HttpError(403, "自动上报只对局域网开放。")
            project, token = self.project_credentials()
            event = validate_event(self.body())
            if event["kind"] != "studio_usage":
                raise InvalidInput("该接口仅接收制作观测。")
            self.report_receipt(event, db.ingest(project, event, token))
        elif method == "POST" and path == "/api/v1/auto-reports":
            self.automatic_report()
        elif method == "POST" and path == "/api/v1/heartbeats":
            self.automatic_heartbeat()
        elif method == "GET" and path.startswith("/api/read/"):
            self.read_api(path)
        elif path.startswith("/api/ops/"):
            self.operations_api(method, url)
        elif method == "GET" and (match := re.fullmatch(r"/api/v1/issues/([0-9]{1,15})", path)):
            project, token = self.project_credentials()
            if not db.authorize_project(project, token):
                raise HttpError(401, "项目凭据无效。")
            self.reply_found(db.project_issue(project, int(match[1])))
        elif path.startswith("/api/maintainer/"):
            _, session = self.browser_session(mutation=method != "GET")
            self.maintainer(method, url, session["username"])
        else:
            raise HttpError(404, "找不到请求的入口。")

    def allows_automatic_reporting(self):
        """根据实际 TCP 对端判断，代理请求头不参与上报来源校验。"""
        address = ip_address(self.client_address[0])
        return any(address in network for network in AUTO_REPORT_NETWORKS)

    def automatic_report(self):
        """接收内网工作区的首次及后续上报，权限只限于写入自身记录。"""
        if not self.allows_automatic_reporting():
            raise HttpError(403, "自动上报只对局域网开放。")
        project, token = self.project_credentials()
        if not project.startswith("auto-") or not UUID.fullmatch(project[5:]):
            raise InvalidInput("自动登记项目标识无效。")
        data = self.body()
        if isinstance(data, dict) and ("reports" in data or "operations" in data):
            if "operations" in data:
                obj(data, ("name", "operations", "shared"))
                events = validate_operation_batch(data["operations"], data["shared"])
            else:
                obj(data, ("name", "reports"))
                events = validate_play_batch(data["reports"])
            created, issue_ids = self.server.database.ingest_automatic_batch(
                project, events, token, label(data["name"], 100),
                allow_registration=lambda: self.server.enrollment_limits.allow(self.client_address[0]))
            receipt = {"accepted": True, "ids": [event["id"] for event in events]}
            if "operations" in data:
                receipt["issue_ids"] = issue_ids
            self.reply(201 if created else 200, receipt)
            return
        obj(data, ("name", "report"))
        name = label(data["name"], 100)
        event = validate_event(data["report"])
        if event["kind"] == "studio_usage":
            raise InvalidInput("制作观测请使用工作区观测接口。")
        self.report_receipt(event, self.server.database.ingest(
            project, event, token, automatic_name=name,
            allow_registration=lambda: self.server.enrollment_limits.allow(self.client_address[0]),
        ))

    def automatic_heartbeat(self):
        """按自动上报规则登记或验证工作区，心跳正文只写入监控库。"""
        if not self.allows_automatic_reporting():
            raise HttpError(403, "心跳上报只对局域网开放。")
        project, token = self.project_credentials()
        if not project.startswith("auto-") or not UUID.fullmatch(project[5:]):
            raise InvalidInput("自动登记项目标识无效。")
        data = obj(self.body(), ("name", "report"))
        name = label(data["name"], 100)
        event = validate_event(data["report"])
        if event["kind"] != "heartbeat":
            raise InvalidInput("该接口只接收心跳上报。")
        self.server.database.authorize_heartbeat(
            project, event["workspace"], token, name, event=event,
            allow_registration=lambda: self.server.enrollment_limits.allow(self.client_address[0]),
        )
        if self.server.monitor.record_heartbeat(project, event):
            self.server.database.confirm_snapshot_check(project, event)
        self.reply(201, {"accepted": True, "id": event["id"], "received_at": int(time.time())})

    def diagnosis(self, project, audience, extension, framework=None):
        """两个入口共享渲染器，受众由已认证的路由决定，忽略客户端自报身份。"""
        internal = audience == "internal"
        snapshot = self.server.monitor.snapshot(board=True, report_project=project,
                                                include_versions=internal and framework is not None)
        records = snapshot.get("version_records", {})
        if internal and framework and framework not in records:
            raise HttpError(404, "该项目没有对应版本的巡检记录。")
        result = patrol_versions.report(
            records, framework, snapshot["generated_at"], snapshot["settings"], self.server.usage_modules,
            self.server.framework_notes, REPORTING_DEFECTS.get(LATEST_FRAMEWORK_PACKAGE, {})) if records else None
        if result is not None:
            patrol_report.complete_version_report(result, snapshot)
        else:
            result = patrol_report.diagnosis(snapshot, project, external=not internal, modules=self.server.usage_modules)
        if not result:
            raise HttpError(404, "没有找到对应项目。")
        if not extension:
            self.reply(200, result)
            return
        headers = (("Content-Disposition", f'attachment; filename="{project}-{audience}.{extension}"'),)
        if extension == "md":
            self.reply(200, patrol_report.markdown(result).encode("utf-8"), "text/markdown; charset=utf-8", headers)
        else:
            self.reply(200, result, headers=headers)

    def read_api(self, path):
        """供 AI 同事与自动化工具使用的只读接口，凭 API Token 访问。"""
        scheme, sep, token = self.headers.get("Authorization", "").partition(" ")
        monitor = self.server.monitor
        scope = monitor.read_scope(token) if scheme.lower() == "bearer" and sep else None
        if scope is None:
            raise HttpError(401, "API 凭据无效。")
        report = re.fullmatch(r"/api/read/projects/([^/]+)/diagnosis(?:\.(json|md))?", path)
        studio_report = re.fullmatch(r"/api/read/projects/([^/]+)/studio", path)
        # 项目凭据只允许本项目的对外报告。先校验范围，再进入既有全局只读分发。
        destination = report or studio_report
        if scope["project_id"] is not None and (not destination or destination[1] != scope["project_id"]):
            raise HttpError(403, "该凭据无权读取此内容。")
        if studio_report:
            self.reply_found(studio.report(monitor, 30, project=key(studio_report[1]), external=True))
            return
        if report:
            self.diagnosis(key(report[1]), "external", report[2])
            return
        database = self.server.database
        if path in ("/api/read/teams", "/api/read/members", "/api/read/cross-group", "/api/read/unclaimed"):
            section = path.rsplit("/", 1)[1]
            with database.connect() as db:
                db.execute("BEGIN")
                if section == "cross-group":
                    result = {"cross_group": identity.cross_group(db)}
                else:
                    data = identity.directory(db)
                    result = {section: data[section]}
                    if section == "teams":
                        result["projects"] = data["projects"]
                    if section == "members":
                        result["workspaces"] = data["workspaces"]
        elif path == "/api/read/overview":
            result = database.overview(14, include_lists=False)
            result["monitor"] = monitor.alerts_summary()
        elif path == "/api/read/alerts":
            result = monitor.alerts()
        elif path == "/api/read/cold-modules":
            snapshot = monitor.snapshot()
            modules = [dict(m, project=p["id"], project_name=p["name"]) for p in snapshot["projects"]
                       for m in p.get("cold_modules") or ()]
            result = {"cold_modules": modules, "generated_at": snapshot["generated_at"],
                      "window_days": snapshot["settings"].get("cold_module_days")}
        elif (match := re.fullmatch(r"/api/read/alerts/([^/]+)/timeline", path)):
            self.reply_found(monitor.timeline(label(unquote(match[1]), 200)))
            return
        elif path == "/api/read/projects":
            result = monitor.alerts_summary()
        elif (match := re.fullmatch(r"/api/read/projects/([^/]+)", path)):
            project_id = key(match[1])
            detail = database.project_detail(project_id)
            if detail is None:
                raise HttpError(404, "没有找到对应项目。")
            snapshot = monitor.snapshot()
            health = next((item for item in snapshot["projects"] if item["id"] == project_id), None)
            result = {"detail": detail, "health": health, "generated_at": snapshot["generated_at"],
                      "alerts": [item for item in snapshot["alerts"] if item["project"] == project_id]}
        elif path == "/api/read/issues":
            result = {"issues": database.list_issues(page=(1, 50))[0]}
        else:
            raise HttpError(404, "找不到请求的入口。")
        self.reply(200, result)

    def operations_api(self, method, url):
        """专用 Bearer 入口，不能用登录会话或旧凭据替代。"""
        auth = self.headers.get_all("Authorization", [])
        scheme, _, token = (auth[0] if len(auth) == 1 else "").partition(" ")
        scope = self.server.monitor.operations_scope(token) if scheme.lower() == "bearer" and TOKEN.fullmatch(token) else None
        if not scope or scope["created_by"] not in self.server.accounts:
            raise HttpError(401, "请提供有效的远程分析或维护凭据。")
        path = url.path.removeprefix("/api/ops/")
        route = operations.route(method, path)
        if not route:
            raise HttpError(404, "没有开放此操作。")
        actor = f"api#{scope['id']}@{scope['created_by']}"
        if method != "GET":
            if scope["access"] != "manage":
                raise HttpError(403, "远程分析凭据仅允许查询和导出。")
            self.remote_action = f"远程维护 {actor} {method} {path}"
        db = self.server.database
        if route == "catalog":
            self.reply(200, operations.catalog(scope["access"]))
        elif method == "GET" and route == "projects":
            options = obj(parse_qs(url.query, keep_blank_values=True), (), ("screened",))
            screened = enum(options.get("screened", ["0"]), (["0"], ["1"])) == ["1"]
            if screened and scope["access"] != "manage":
                raise HttpError(403, "只有维护凭据可查看屏蔽名单。")
            self.reply(200, operations.projects(db, screened=screened))
        elif route == "projects/{project}/studio-history":
            page = requested_page(parse_qs(url.query, keep_blank_values=True)) or (1, 50)
            self.reply_found(operations.studio_history(db, path.split("/")[1], page))
        elif route in ("projects/{project}/records", "projects/{project}/records.jsonl"):
            project = path.split("/")[1]
            page = operations.record_page(db, self.server.monitor, project, url.query)
            if not page or not path.endswith(".jsonl"):
                self.reply_found(page)
                return
            headers = [("Content-Disposition", f'attachment; filename="{project}-records.jsonl"')]
            if page["next_cursor"]:
                headers.append(("X-Next-Cursor", page["next_cursor"]))
            content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in page["records"])
            self.reply(200, content.encode("utf-8"), "application/x-ndjson; charset=utf-8", headers)
        elif route == "projects/{project}/issues":
            data = obj(self.body(), ("id", "workspace", "observed_at", "data"))
            if not isinstance(data["data"], dict) or "source" in data["data"]:
                raise InvalidInput("请提供问题内容，登记来源由服务填写。")
            data["data"]["source"] = "maintainer"
            event = validate_event(dict(data, kind="issue", version=2))
            result = db.ingest(path.split("/")[1], event, None, issue_actor=actor)
            if result is None:
                raise HttpError(404, "未找到可见项目中的对应工作区。")
            self.report_receipt(event, result)
        elif method == "DELETE" and route == "projects/{project}":
            self.project_update(db.set_project_screening(path.split("/")[1], True, False))
        elif method == "DELETE" and route == "issues/{issue}":
            query = obj(parse_qs(url.query, keep_blank_values=True), ("revision",))
            if len(query["revision"]) != 1:
                raise InvalidInput("请提供单个问题版本号。")
            revision = int(key(query["revision"][0], re.compile("[0-9]{1,10}")))
            issue_id = int(path.split("/")[1])
            if not db.manage_issues({issue_id: int_range(revision, 1, 10**9)}, {"status": "closed"}, actor):
                raise HttpError(404, "没有找到对应问题。")
            self.reply(200, {"id": issue_id, "status": "closed"})
        elif route == "issues/batch":
            self.batch_issues(actor, update_only=True)
        else:
            # 和维护台一致，未选版本时跟随项目实测的最高版本。
            if "/diagnosis/internal" in route and "framework" not in parse_qs(url.query, keep_blank_values=True):
                url = url._replace(query="framework=")
            self.maintainer(method, url._replace(path="/api/maintainer/" + path), actor)

    def project_update(self, result, *, status=200):
        """项目及归属修改提交后，刷新依赖它们的巡检、告警和版本分组。"""
        if result is None:
            raise HttpError(404, "没有找到对应记录。")
        self.server.monitor.request_patrol()
        self.reply(status, result)

    def report_receipt(self, event, result):
        """返回约定回执，记录已存在时也带回原接收时间。"""
        created, issue_id, received = result
        if created and event["kind"] == "snapshot":
            self.server.monitor.request_patrol()
        self.reply(201 if created else 200, {
            "accepted": True, "id": event["id"], "issue_id": issue_id, "received_at": received,
        })

    def reply_found(self, result):
        if result is None:
            raise HttpError(404, "没有找到对应记录。")
        self.reply(200, result)

    def issue_changes(self, data):
        """单条和批量处理使用相同的状态、维护账号和备注校验。"""
        changes = {}
        if "status" in data:
            changes["status"] = enum(data["status"], MAINTAINER_ISSUE_STATES)
        if "assignee" in data:
            assignee = label(data["assignee"], 80, empty=True)
            if assignee and assignee not in self.server.accounts:
                raise InvalidInput("请从现有账号中选择负责人。")
            changes["assignee"] = assignee
        if "note" in data:
            changes["note"] = label(data["note"], 1000, empty=True)
        return changes

    def batch_issues(self, actor, *, update_only=False):
        """按明确的编号和版本一次提交，只有维护台的编译组更新允许跨页。"""
        data = obj(self.body(), ("action", "issues"), ("changes", "compilation"))
        action = enum(data["action"], ("update", "delete"))
        if update_only and action == "delete":
            raise HttpError(403, "远程操作保留原始记录，请批量关闭问题。")
        compilation = None
        if "compilation" in data:
            if update_only or action != "update":
                raise HttpError(403, "跨页处理仅用于维护台更新编译问题。")
            compilation = obj(data["compilation"], ("project_id", "through"), ("confirm_recurred",))
            key(compilation["project_id"])
            int_range(compilation["through"], 0, MAX_ACTIVITY_ID)
            if not isinstance(compilation.get("confirm_recurred", False), bool):
                raise InvalidInput("请确认是否已核对处理后的新记录。")
        revisions = {}
        for item in records(data["issues"], 5000 if compilation else 200):
            obj(item, ("id", "revision"))
            issue_id = int_range(item["id"], 1, 10**15 - 1)
            if issue_id in revisions:
                raise InvalidInput("所选问题重复。")
            revisions[issue_id] = int_range(item["revision"], 1, 1000000000)
        if not revisions:
            raise InvalidInput("请先选择问题。")
        changes = None
        if action == "update":
            changes = self.issue_changes(obj(data.get("changes"), (), ("status", "assignee", "note")))
            if compilation and compilation.get("confirm_recurred") and changes.get("status") != "closed":
                raise InvalidInput("核对新记录时请选择已处理。")
            if "status" not in changes and "assignee" not in changes and not changes.get("note"):
                raise InvalidInput("请选择要修改的字段或填写处理记录。")
        elif "changes" in data:
            raise InvalidInput("批量删除不能同时修改问题。")
        count = self.server.database.manage_issues(revisions, changes, actor, compilation=compilation)
        if count is None:
            raise HttpError(409, "所选问题已不存在，请刷新列表后重试。")
        self.reply(200, {"count": count})

    def disk_cleanup(self, method, path, actor):
        """查看占用，或由预览该范围的维护者一次性确认清理。"""
        preview = path == "disk-cleanup/preview"
        maintenance = self.server.maintenance
        try:
            if method == "GET" and not preview:
                return maintenance.disk_report()
            if method != "POST":
                raise HttpError(405, "此入口不支持该请求方式。")
            fields = ("scope",) if preview else ("scope", "token", "confirmation")
            data = obj(self.body(), fields)
            scope = enum(data["scope"], ("routine", "all"))
            session_key = self.headers["X-Nova-CSRF"]
            previews = self.server.cleanup_previews
            if preview:
                status = maintenance.disk_report()
                token = secrets.token_urlsafe(32)
                with self.server.cleanup_lock:
                    previews[actor] = (session_key, scope, token, time.monotonic() + 300)
                return {**status, "scope": scope, "token": token}
            if data["confirmation"] != ("清空全部历史数据" if scope == "all" else ""):
                raise InvalidInput("清理范围与确认文字不符。")
            token = data["token"]
            with self.server.cleanup_lock:
                pending = previews.get(actor)
                if (not isinstance(token, str) or not TOKEN.fullmatch(token) or not pending
                        or pending[:2] != (session_key, scope) or not hmac.compare_digest(pending[2], token)
                        or time.monotonic() >= pending[3]):
                    raise HttpError(409, "本次确认已失效，请重新查看清理范围。")
                previews.clear()
            result = maintenance.clean_disk(scope)
            mode = "日常清理" if scope == "routine" else "清空全部历史数据"
            status = "完成" if result["complete"] else "部分完成"
            released = result["reclaimed_bytes"]
            remaining = result["after"]["volume_free_bytes"]
            receipt = (f"磁盘清理回执：{mode}{status}，维护账号={actor}，服务文件释放字节数={released if released is not None else '未知'}，"
                       f"数据盘剩余字节数={remaining if remaining is not None else '未知'}。")
            if not result["complete"]:
                receipt += " ".join(result["notes"])
            service_log(receipt, sys.stdout)
            return result
        except DiskCleanupBusy as error:
            raise HttpError(409, str(error)) from error
        except OSError as error:
            raise HttpError(503, f"无法访问服务数据文件。系统提示：{error.strerror or error}") from error

    def maintainer(self, method, url, actor):
        """复用业务校验。远程请求必须先通过独立的权限和路径检查。"""
        db = self.server.database
        path = url.path.removeprefix("/api/maintainer/")
        if method == "GET" and path == "identity":
            with db.connect() as connection:
                connection.execute("BEGIN")
                result = identity.management(connection)
            self.reply(200, result)
            return
        if method == "POST" and path == "identity/team":
            name = label(obj(self.body(), ("name",))["name"], 100)
            with db.connect() as connection:
                result = identity.create_team(connection, name, Conflict)
            self.reply(201, result)
            return
        if method == "DELETE" and (match := re.fullmatch(r"identity/(team|member|workspace|cross-group)", path)):
            data = self.body()
            with db.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                result = identity.remove(connection, match[1], data, actor, Conflict)
            self.project_update(result)
            return
        if method == "POST" and path == "identity/member":
            # 维护台改别名要同时确认原署名和原别名。沿用远程维护目录原有的写入范围。
            optional = ("previous_reporter",) if self.remote_action else ("previous_reporter", "alias", "previous_alias")
            data = obj(self.body(), ("id", "team", "role", "previous_team", "previous_role"), optional)
            alias = previous_alias = None
            if "alias" in data or "previous_alias" in data:
                if not {"previous_reporter", "alias", "previous_alias"} <= data.keys():
                    raise InvalidInput("修改别名时请同时提供原署名和原别名。")
                alias = label(data["alias"], 100, empty=True)
                previous_alias = label(data["previous_alias"], 100, empty=True)
            with db.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                result = identity.assign_member(
                    connection, int_range(data["id"], 1, 2**63 - 1), label(data["team"], 100, empty=True),
                    enum(data["role"], ("", *identity.ROLES)), label(data["previous_team"], 100, empty=True),
                    enum(data["previous_role"], ("", *identity.ROLES)), actor, Conflict,
                    previous_reporter=data.get("previous_reporter"), alias=alias, previous_alias=previous_alias)
            self.project_update(result)
            return
        if method == "POST" and path == "identity/workspace":
            data = obj(self.body(), ("project_id", "workspace", "reporter", "previous_reporter"), ("previous_paused",))
            if type(data.get("previous_paused", False)) is not bool:
                raise InvalidInput("工作区的自动绑定状态无效。")
            with db.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                result = identity.assign_workspace(
                    connection, key(data["project_id"]), key(data["workspace"], UUID),
                    label(data["reporter"], 262, empty=True), label(data["previous_reporter"], 262, empty=True),
                    actor, Conflict, previous_paused=data.get("previous_paused", False))
            self.project_update(result)
            return
        if method == "GET" and (match := re.fullmatch(r"alerts/([^/]+)/timeline", path)):
            self.reply_found(self.server.monitor.timeline(label(unquote(match[1]), 200)))
            return
        if method == "GET" and path == "alert-center":
            self.reply(200, self.server.monitor.alert_center())
            return
        if method == "GET" and path == "workbench":
            grouped = enum(parse_qs(url.query).get("group", [""])[0], ("", "compilation")) == "compilation"
            self.reply(200, self.server.monitor.workbench(grouped=grouped))
            return
        if method == "GET" and path == "period-report":
            days = parse_qs(url.query, keep_blank_values=True).get("days", ["7"])
            if len(days) != 1 or days[0] not in ("7", "14", "30"):
                raise InvalidInput("报告周期可选 7、14 或 30 天。")
            self.reply(200, self.server.monitor.period_report(int(days[0])))
            return
        if method == "POST" and path == "alert-action":
            data = obj(self.body(), ("id", "action"), ("assignee", "note", "days"))
            action = enum(data["action"], tuple(Monitor.ALERT_ACTIONS))
            label(data["id"], 200)
            if action == "note":
                note = label(data.get("note"), 500)
                if not db.project_visible(data["id"].partition(":")[2]):
                    raise HttpError(404, "没有找到对应记录。")
                state = self.server.monitor.act(data["id"], action, actor, note=note)
                self.reply_found({"ok": True, "state": state} if state else None)
                return
            current = next((item for item in self.server.monitor.alerts()["alerts"]
                            if item["id"] == data["id"]), None)
            if current is None:
                raise HttpError(404, "告警已不存在或已自动核销。")
            days = data.get("days", 7)
            if isinstance(days, str) and re.fullmatch("[0-9]{1,2}", days):
                days = int(days)
            days = int_range(days, 1, 90)
            assignee = label(data["assignee"], 80, empty=True) if data.get("assignee") else None
            note = label(data["note"], 500, empty=True) if data.get("note") else None
            state = self.server.monitor.act(data["id"], action, actor, title=current["title"],
                                            project_name=current["project_name"],
                                            assignee=assignee, note=note, days=days)
            if state is None:
                raise HttpError(409, "巡检结果已更新，请刷新后重试。")
            self.reply(200, {"ok": True, "state": state})
            return
        if method == "GET" and path == "alerts":
            self.reply(200, self.server.monitor.alerts())
            return
        if method == "GET" and path == "alerts-summary":
            self.reply(200, self.server.monitor.alerts_summary())
            return
        if method == "GET" and path == "api-tokens":
            self.reply(200, {"tokens": self.server.monitor.list_tokens()})
            return
        if method == "POST" and path == "api-tokens":
            data = obj(self.body(), ("name",), ("project_id", "access"))
            access = enum(data.get("access", "read"), ("read", "analysis", "manage"))
            project = key(data["project_id"]) if "project_id" in data else None
            if project and access != "read":
                raise InvalidInput("远程分析和维护凭据用于全局，请勿指定单个项目。")
            if project and not db.project_visible(project):
                raise HttpError(404, "没有找到对应项目。")
            token = self.server.monitor.create_token(label(data["name"], 60), actor, project, access=access)
            self.reply(201, {"token": token})
            return
        if method == "DELETE" and (match := re.fullmatch(r"api-tokens/([0-9]{1,12})", path)):
            self.reply(200, {"deleted": self.server.monitor.revoke_token(int(match[1]))})
            return
        if path in ("disk-cleanup", "disk-cleanup/preview"):
            self.reply(200, self.disk_cleanup(method, path, actor))
            return
        if method == "GET" and (match := re.fullmatch(
                r"projects/([^/]+)/diagnosis/(internal|external)(?:\.(json|md))?", path)):
            query = parse_qs(url.query, keep_blank_values=True)
            version = query.get("framework", [None])
            if len(version) != 1:
                raise InvalidInput("一次只能查看一个框架版本。")
            self.diagnosis(key(match[1]), match[2], match[3], version[0])
            return
        project_path = re.fullmatch(r"projects/([^/]+)(?:/([^/]+))?", path)
        if project_path and project_path[2] != "screening" and not db.project_visible(key(project_path[1])):
            raise HttpError(404, "没有找到对应项目。")
        if method == "GET" and path == "work-calendar":
            query = parse_qs(url.query, keep_blank_values=True)
            year = query.get("year", [str(beijing_day(int(time.time())).year)])
            if len(year) != 1 or not re.fullmatch(r"[1-9][0-9]{3}", year[0]):
                raise InvalidInput("日历年份无效。")
            self.reply(200, self.server.monitor.calendar_report(int(year[0])))
            return
        if method == "GET" and path == "studio":
            query = parse_qs(url.query)
            # 多选沿用同名参数；旧页面的单值请求仍按同一路径统计。
            projects = [key(value) for value in query.get("project", [])]
            period = query.get("days", ["30"])[0]
            if len(period) > 3 or not period.isdecimal():
                raise InvalidInput("时间范围无效。")
            team = label(query["team"][0], 100) if "team" in query else ""
            self.reply_found(studio.report(self.server.monitor, int_range(int(period), 1, RECENT_REPORT_DAYS),
                                           projects=projects, team=team, frameworks=query.get("framework", [])))
            return
        if method == "GET" and path in ("changes", "page"):
            query = parse_qs(url.query)
            view = "changes" if path == "changes" else enum(query.get("view", [""])[0],
                ("overview", "workbench", "projects", "issues", "alerts", "reports", "studio", "settings", "analysis", "usage"))
            period = query.get("days", ["14"])[0]
            if not period.isdecimal() or len(period) > 3:
                raise InvalidInput("时间范围无效。")
            known = {key: query.get(key + "_version", [""])[0] for key in ACTIVITY_SECTIONS}
            result = db.dashboard_page(view, int_range(int(period), 1, RECENT_REPORT_DAYS),
                                       activity_positions(query, "after"), activity_positions(query, "seen"), known)
            maintenance = self.server.maintenance
            result["patrol_at"] = self.server.monitor.last_patrol
            # 只有项目页订阅版本变化。心跳巡检单独推进时不重读项目快照或清除未读。
            previous = query.get("project_patrol_at", [None])[0]
            if view == "projects" or (view == "changes" and previous is not None
                                      and previous != str(result["patrol_at"] or 0)):
                snapshot = self.server.monitor.snapshot(board=True, include_versions=True)
                result["patrol_at"] = snapshot["generated_at"]
                result["project_frameworks"] = snapshot["project_frameworks"]
            result["patrol"] = self.server.monitor.metrics
            result["full_patrol_at"] = result["patrol"]["full_at"]
            result["calendar_warning"] = self.server.monitor.calendar_warning
            result["capacity_alert_count"] = maintenance.capacity.active_alert_count() + int(bool(maintenance.capacity_read_error))
            if view in ("issues", "workbench"):
                result["assignees"] = sorted(self.server.accounts)
            self.reply(200, result)
            self.server.prepare_usage_views(view, result["activity"]["latest"])
            return
        timeline = path in ("usage-timeline", "usage-timeline-options")
        if ((method == "GET" and (timeline or path in ("overview", "usage", "usage-analysis", "usage-occurrences"))) or
                (method == "POST" and path in ("usage", "usage-analysis", "usage-timeline"))):
            query = parse_qs(url.query)
            day_values = query.get("days", ["14"])
            day_values = day_values if timeline or path == "usage-analysis" else day_values[:1]
            if any(not value.isdecimal() or len(value) > 3 for value in day_values):
                raise InvalidInput("时间范围无效。")
            days = max(int_range(int(value), 1, RECENT_REPORT_DAYS) for value in day_values)
            if timeline:
                through = timeline_cutoff(query)
                if path == "usage-timeline-options":
                    self.reply(200, db.usage_timeline_options(days, through, with_validity=True))
                    return
                match = query.get("match", [""])
                if len(match) != 1 or match[0] not in ("", "exact"):
                    raise InvalidInput("流水筛选方式无效。")
                if match == ["exact"]:
                    query = parse_qs(url.query, keep_blank_values=True)
                    fields = {"exact_filters": usage_exact_filters(query),
                              "excluded_filters": usage_exact_filters(query, prefix="exclude_")}
                else:
                    fields = usage_query_scope(query)
                    for name in ("operation", "framework", "unity", "reporter", "outcome", "os"):
                        fields[name] = label(query.get(name, [""])[0], 255, empty=True)
                play_view = enum(query.get("play", [""])[0], ("", "grouped", "details"))
                if play_view == "details":
                    fields.update(play_project=key(query.get("play_project", [""])[0]),
                                  play_module=key(query.get("play_module", [""])[0]))
                unread = unread_filter(self.body(), timeline=True) if method == "POST" else None
                page = requested_page(query, sizes=("10", "50", "100", "200", "500")) or (1, 50)
                rows, pagination = db.list_usage_timeline(days, page=page, unread=unread, through=through, play_view=play_view, **fields)
                for row in rows:
                    row["description"] = usage_description(row, self.server.usage_descriptions)
                self.reply(200, {"usage-timeline": rows, "pagination": pagination})
                return
            if path == "overview":
                include_lists = query.get("lists") != ["0"]
                if query.get("activity") == ["1"]:
                    result = db.overview(days, activity_after=activity_positions(query, "after"),
                                         previous_read=activity_positions(query, "seen"), include_lists=include_lists)
                else:
                    result = db.overview(days, include_lists=include_lists)
                result["assignees"] = sorted(self.server.accounts)
            elif path == "usage-occurrences":
                activity_key = query.get("key", [""])[0]
                if not activity_key or len(activity_key) > 1400:
                    raise InvalidInput("操作标识无效。")
                occurrences, pagination, summary = db.list_usage_occurrences(days, activity_key, requested_page(query) or (1, 50))
                self.reply(200, {"usage-occurrences": occurrences, "pagination": pagination, "summary": summary})
                return
            else:
                unread = unread_filter(self.body()) if method == "POST" else None
                if path == "usage-analysis":
                    query = parse_qs(url.query, keep_blank_values=True)
                    included = usage_exact_filters(query, legacy_empty_scope=True)
                    excluded = usage_exact_filters(query, "exclude_")
                    rows = db.usage_analysis(days, unread=unread, through=timeline_cutoff(query),
                                             exact_filters=included, excluded_filters=excluded)
                    breakdown = usage_breakdown(rows, self.server.usage_descriptions, self.server.usage_modules,
                                                included.get("module", []), excluded.get("module", []))
                    self.reply(200, breakdown)
                    return
                usage, pagination = db.list_usage(
                    days, sort=enum(query.get("sort", ["count"])[0], ("count", "latest")),
                    page=requested_page(query), unread=unread,
                    play_view=enum(query.get("play", [""])[0], ("", "grouped", "modules")),
                    **usage_query_scope(query),
                )
                result = {"usage": usage}
                if pagination is not None:
                    result["pagination"] = pagination
            for row in result.get("usage", []):
                row["description"] = usage_description(row, self.server.usage_descriptions)
            self.reply(200, result)
        elif method == "POST" and path == "issues/batch":
            self.batch_issues(actor)
        elif method == "GET" and path == "issues/recent":
            # 维护台单独读取处理历史，不受主列表的分页、未读进度和状态选择影响。
            query = parse_qs(url.query)
            project = query.get("project", [""])[0]
            self.reply(200, {"issues": db.recent_handled_issues(
                project_id=key(project) if project else "", search=query.get("q", [""])[0].strip())})
        elif method in ("GET", "POST") and path == "issues":
            query = parse_qs(url.query)
            project = query.get("project", [""])[0]
            status = query.get("status", [""])[0]
            issues, pagination = db.list_issues(
                project_id=key(project) if project else "",
                status=enum(status, MAINTAINER_ISSUE_STATES) if status else "",
                include_recurred=enum(query.get("include_recurred", ["0"])[0], ("0", "1")) == "1",
                grouped=enum(query.get("group", [""])[0], ("", "compilation")) == "compilation",
                search=query.get("q", [""])[0].strip(),
                sort=enum(query.get("sort", [""])[0], ("", "latest", "count")),
                page=requested_page(query),
                unread=unread_filter(self.body()) if method == "POST" else None,
            )
            result = {"issues": issues}
            if pagination is not None:
                result["pagination"] = pagination
            self.reply(200, result)
        elif method == "POST" and path == "projects":
            data = obj(self.body(), ("id", "name", "team"))
            project_id = key(data["id"])
            token = db.register(project_id, label(data["name"], 100), label(data["team"], 100, empty=True))
            self.project_update({"id": project_id, "token": token}, status=201)
        elif method == "POST" and (match := re.fullmatch(r"projects/([^/]+)/rotate", path)):
            token = db.rotate(key(match[1]))
            self.reply_found({"id": match[1], "token": token} if token else None)
        elif method == "POST" and (match := re.fullmatch(r"projects/([^/]+)/screening", path)):
            data = obj(self.body(), ("screened", "previous_screened"))
            if type(data["screened"]) is not bool or type(data["previous_screened"]) is not bool:
                raise InvalidInput("项目屏蔽状态无效。")
            self.project_update(db.set_project_screening(key(match[1]), data["screened"], data["previous_screened"]))
        elif method == "POST" and (match := re.fullmatch(r"projects/([^/]+)/team", path)):
            data = obj(self.body(), ("team", "previous_team"))
            team = label(data["team"], 100, empty=True)
            previous = label(data["previous_team"], 100, empty=True)
            self.project_update(db.update_team(key(match[1]), team, previous))
        elif method == "GET" and (match := re.fullmatch(r"projects/([^/]+)", path)):
            self.reply_found(db.project_detail(key(match[1])))
        elif method == "GET" and (match := re.fullmatch(r"projects/([^/]+)/activity", path)):
            project = key(match[1])
            with db.connect() as connection:
                rows = identity.project_activity(connection, project, int(time.time()))
            self.reply(200, {"workspaces": rows, "alerts": self.server.monitor.alert_center(project)["alerts"]})
        elif method == "GET" and (match := re.fullmatch(r"projects/([^/]+)/snapshots", path)):
            page = requested_page(parse_qs(url.query), default_size=10) or (1, 10)
            self.reply_found(db.list_project_snapshots(key(match[1]), page))
        elif method == "GET" and (match := re.fullmatch(r"projects/([^/]+)/diagnostics\.md", path)):
            self.download_diagnostics(key(match[1]))
        elif method == "GET" and (match := re.fullmatch(r"projects/([^/]+)/workflow", path)):
            query = parse_qs(url.query, keep_blank_values=True)
            trace = query.get("trace", [""])[0]
            workspace = query.get("workspace", [""])[0]
            gap = enum(query.get("gap", [""])[0], ("", *WORKFLOW_GAPS))
            if trace and gap:
                raise InvalidInput("请选择缺口列表或单轮明细。")
            as_of = None
            if "as_of" in query:
                stamp = query["as_of"]
                if len(stamp) != 1 or not re.fullmatch(r"[0-9]{1,12}", stamp[0]):
                    raise InvalidInput("协作记录窗口的截止时间无效。")
                as_of = int_range(int(stamp[0]), 1, int(time.time()))
            project = key(match[1])
            if "improvements" in query:
                # 仅在用户展开时计算整个窗口。范围与协作记录一致，不能拿局部筛选伪装全项目。
                if query["improvements"] != ["1"] or query.keys() - {"improvements", "as_of"}:
                    raise InvalidInput("改进分析只支持指定截止时间。")
                through = as_of or int(time.time())
                with db.connect() as connection:
                    connection.execute("BEGIN")
                    if not connection.execute("SELECT 1 FROM projects WHERE id=? AND screened=0", (project,)).fetchone():
                        raise HttpError(404, "没有找到对应项目。")
                    result = read_automation_diagnostics(connection, project, through - RECENT_REPORT_DAYS * 86400,
                                                         through, {"activity": ()}, project_scope=True)
                self.reply(200, result["improvements"])
                return
            framework = ""
            if "framework" in query:
                if not trace or not workspace or len(query["framework"]) != 1:
                    raise InvalidInput("请在查看单个工作区任务时指定一个版本。")
                framework = key(query["framework"][0], VERSION)
            result = db.workflow_page(project, key(trace, UUID) if trace else "", requested_page(query) or (1, 50),
                                      workspace=key(workspace, UUID) if workspace else "", gap=gap, as_of=as_of,
                                      framework=framework)
            if result is None:
                raise HttpError(404, "没有找到对应项目。")
            for item in result.get("gaps", ()):
                item["description"] = self.server.usage_descriptions.get(item["operation"], "")
            self.reply(200, result)
        elif method == "DELETE" and (match := re.fullmatch(r"(projects|screened-projects)/([^/]+)", path)):
            versions = parse_qs(url.query, keep_blank_values=True).get("revision")
            if versions is not None and len(versions) != 1:
                raise InvalidInput("请提供单个项目版本号。")
            deleted = db.delete_project(key(match[2]), expected_screened=match[1] == "screened-projects",
                                        expected_revision=versions[0] if versions else None,
                                        revoke_tokens=self.server.monitor.revoke_project_tokens)
            self.project_update({"deleted": True} if deleted else None)
        elif method == "GET" and (match := re.fullmatch(r"projects/([^/]+)/package-versions", path)):
            project_id = key(match[1])
            snapshot_ids = parse_qs(url.query, keep_blank_values=True).get("snapshot")
            if snapshot_ids:
                snapshot = db.project_snapshot(project_id, key(snapshot_ids[0], UUID))
                if snapshot is None:
                    raise HttpError(404, "没有找到对应环境快照。")
                packages = {item["id"]: {"registry": "snapshot", "latest": item["latest_compatible"]}
                            for item in snapshot["packages"] if "latest_compatible" in item}
                self.reply(200, {"packages": packages, "pending": False})
            else:
                detail = db.project_detail(project_id)
                if detail is None:
                    raise HttpError(404, "没有找到对应记录。")
                packages = {package["id"] for snapshot in detail["snapshots"] for package in snapshot["data"]["packages"]}
                self.reply(200, {"packages": self.server.registry_versions.for_packages(packages)})
        elif method == "GET" and (match := re.fullmatch(r"issues/([0-9]{1,15})/projects", path)):
            self.reply_found(db.issue_projects(int(match[1]), workspace_frameworks=self.server.monitor.workspace_frameworks))
        elif (match := re.fullmatch(r"issues/([0-9]{1,15})", path)):
            issue_id = int(match[1])
            if method == "GET":
                detail = db.issue_detail(issue_id, workspace_frameworks=self.server.monitor.workspace_frameworks)
                self.reply_found(None if detail is None else detail | {"assignees": sorted(self.server.accounts)})
            elif method == "DELETE":
                self.reply_found({"deleted": True} if db.delete_issue(issue_id) else None)
            elif method == "POST":
                data = obj(self.body(), ("revision", "status", "assignee", "note"), ("confirmed_receipt", "fixed_version"))
                int_range(data["revision"], 1, 1000000000)
                data.update(self.issue_changes(data))
                if "fixed_version" in data:
                    version = label(data["fixed_version"], 80, empty=True)
                    if version and package_version(version) is None:
                        raise InvalidInput("修复版本请填写完整包版本，例如 0.7.16。")
                    data["fixed_version"] = version
                if "confirmed_receipt" in data:
                    int_range(data["confirmed_receipt"], 1, MAX_ACTIVITY_ID)
                    if data["status"] != "closed":
                        raise InvalidInput("确认本次新发生时请保持已处理状态。")
                if not db.update_issue(issue_id, data, actor):
                    raise HttpError(404, "没有找到对应 Issue。")
                self.reply(200, {"updated": True})
        else:
            raise HttpError(404, "找不到请求的入口。")


def stop_on_signal(signum, _frame):
    """退出请求循环，让服务关闭监听并等待已开始的请求。"""
    raise KeyboardInterrupt(signal.Signals(signum).name)


def main():
    parser = argparse.ArgumentParser(description="nova-issues-server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--accounts", type=Path, default=ROOT / ".local" / "accounts.json")
    parser.add_argument("--dawei-webhook-file", type=Path, help="大为 Webhook 私有文件，默认读取账号文件同目录的 dawei-webhook")
    parser.add_argument("--retry-dawei", metavar="消息编号", help="核实飞书未收到后，将提交结果未知的通知重新排队")
    parser.add_argument("--init-accounts", action="store_true")
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--tls-cert", type=Path)
    parser.add_argument("--tls-key", type=Path)
    parser.add_argument("--gitlab-ssh-host", help="公司 GitLab 的 SSH 主机名，默认取内部 Nova 源码仓库的远端。")
    args = parser.parse_args()
    started = time.monotonic()
    stage = "读取启动配置"
    db_path = args.data_dir / "nova-issues.sqlite3"
    try:
        if args.init_accounts:
            stage = "初始化维护账号"
            seed_accounts(args.accounts)
            print("两个账号的密码摘要已保存。")
            return 0
        if args.backup:
            stage = "手动备份"
            backup(db_path, args.backup)
            print("数据库备份完成。")
            return 0
        if args.retry_dawei:
            stage = "大为通知重新排队"
            if not db_path.is_file() or not retry_unconfirmed(Database(db_path), args.retry_dawei):
                print("未找到待确认的通知，没有重新排队。", file=sys.stderr)
                return 1
            print("已按原消息编号重新排队，由已启用通知的服务发送。")
            return 0
        # 从终端、CI 或 launchd 继承的信号掩码可能屏蔽停止信号；服务启动时主动解除。
        try:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT, signal.SIGTERM})
        except (AttributeError, OSError):
            pass
        signal.signal(signal.SIGTERM, stop_on_signal)
        signal.signal(signal.SIGINT, stop_on_signal)
        service_log(f"启动 nova-issues-server，数据库={db_path.absolute()}，监听={args.host}:{args.port}，"
                    f"Python={sys.version.split()[0]}，SQLite={sqlite3.sqlite_version}。", sys.stdout)
        tls = None
        if bool(args.tls_cert) != bool(args.tls_key):
            raise ValueError("TLS 证书与私钥路径需同时提供。")
        if args.tls_cert:
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.minimum_version = ssl.TLSVersion.TLSv1_2
            tls.load_cert_chain(args.tls_cert, args.tls_key)
        if not args.accounts.is_file():
            raise ValueError("缺少部署用账号文件。请复制预置账号文件，或使用 --init-accounts。")
        accounts = read_accounts(args.accounts)
        gitlab_ssh_host = source_gitlab_ssh_host() if args.gitlab_ssh_host is None else args.gitlab_ssh_host
        stage = "打开并初始化数据库"
        database = Database(db_path)
        stage = "加载维护台并绑定监听端口"
        with NovaIssuesServer((args.host, args.port), database, accounts, tls,
                              gitlab_ssh_host=gitlab_ssh_host) as server:
            try:
                stage = "启动后台维护线程"
                server.maintenance.start()
                server.monitor.start()
                server.issue_notifier.start(args.dawei_webhook_file or args.accounts.with_name("dawei-webhook"))
                service_log(f"nova-issues-server listening on {server.server_address[0]}:{server.server_port} "
                            f"revision={server.revision[:12]}", sys.stdout)
                stage = "处理服务请求"
                server.serve_forever()
                reason = "服务循环正常结束"
            except KeyboardInterrupt as stop:
                reason = str(stop) or "键盘中断"
                service_log(f"收到停止请求（{reason}），正在结束服务。", sys.stdout)
            stage = "关闭监听并等待维护和请求结束"
        service_log(f"服务已退出，原因={reason}，运行 {time.monotonic() - started:.1f} 秒。", sys.stdout)
        return 0
    except KeyboardInterrupt as stop:
        if args.init_accounts or args.backup:
            raise
        service_log(f"服务在「{stage}」期间被中断，原因={str(stop) or '键盘中断'}，"
                    f"运行 {time.monotonic() - started:.1f} 秒。", sys.stdout)
        return 0
    except Exception as exc:
        stage = getattr(exc, "maintenance_step", stage)
        storage = ""
        if stage == "打开并初始化数据库" or isinstance(exc, sqlite3.Error):
            storage, _ = database_file_status(db_path)
        service_log(f"服务命令失败，步骤「{stage}」，{error_code(exc)}：{exc}。"
                    f"{storage}出错位置 {error_location(exc)}。退出码 1。", sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
