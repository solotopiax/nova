#!/usr/bin/env python3
"""双击同步服务 Mac 上的 Nova，按需刷新已注册的服务。"""

import argparse
import inspect
from pathlib import Path
import re
import shlex
import subprocess
import sys


HOST = "172.16.22.175"
DEFAULT_USER = "solar"
REPOSITORY = "/Users/solar/Desktop/Nova"
SSH_OPTIONS = ["-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
               "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", "-o", "NumberOfPasswordPrompts=1"]


def show_result(message, *, success):
    """只给本机终端的最终结果着色，重定向的日志保留纯文本。"""
    stream = sys.stdout if success else sys.stderr
    if stream.isatty():
        prefix = "\033[1;32m✓" if success else "\033[1;31m✗"
        message = f"{prefix} {message}\033[0m"
    print(message, file=stream, flush=True)


def setup_ssh(destination, verbose):
    """仅在用户显式选择设置时，通过系统工具登记一把已有公钥，并验证日常登录。"""
    if not sys.stdin.isatty():
        raise SystemExit("请在本机终端中设置 SSH 登录。")
    folder = Path.home() / ".ssh"
    public = next((p for p in (folder / "id_ed25519.pub", folder / "id_rsa.pub")
                   if p.is_file() and p.with_suffix("").is_file()), None)
    if public is None:
        raise SystemExit("找不到本机 SSH 密钥对。可先在终端用 ssh-keygen -t ed25519 创建，再重新设置。")
    lines = public.read_text().splitlines()
    if len(lines) != 1 or not lines[0].startswith(("ssh-ed25519 ", "ssh-rsa ")):
        raise SystemExit(f"请确认 {public} 只含一把 SSH 公钥。")
    print(f"将 {public} 加入 {destination} 的 SSH 登录授权。")
    print("持有对应私钥即可登录这个账号。日常更新无需管理员密码。")
    if input("确认授权？[y/N] ").strip().lower() not in ("y", "yes"):
        print("已取消，未修改登录授权。")
        return 0

    options = [*SSH_OPTIONS, "-o", "ControlPath=none"]
    copied = subprocess.run(["ssh-copy-id", "-i", str(public), *options, destination],
                            capture_output=not verbose, text=True, errors="replace")
    if copied.returncode:
        if copied.stderr:
            print(copied.stderr.strip(), file=sys.stderr)
        raise SystemExit("未能完成 SSH 公钥设置，请检查上方提示。")
    # 必须新建连接，仅允许公钥验证。不能把复用会话或再次输入密码算作成功。
    verified = subprocess.run(["ssh", *options, "-o", "BatchMode=yes", "-o", "PreferredAuthentications=publickey",
                               "-T", destination, "true"])
    if verified.returncode:
        raise SystemExit("公钥已提交，但免交互登录验证未通过。请核对服务机授权和本机密钥是否已解锁。")
    show_result("公钥登录验证通过。以后直接双击 nova-services-remote.command 更新服务。", success=True)
    return 0


def refresh_registered(repo, verbose):
    """只维护当前账号已注册的服务。随本机脚本发送，兼容服务机现有的安装入口。"""
    import fcntl
    import os
    from pathlib import Path
    import re
    import runpy
    import shutil
    import signal
    import sys
    import syslog

    tools = repo / "Tools"
    issues_dir = tools / "nova-issues"
    sys.path.insert(0, str(issues_dir))
    issues = runpy.run_path(str(issues_dir / "nova-issues-server-macos.py"))
    registry = runpy.run_path(str(tools / "nova-verdaccio/nova-verdaccio-macos.py"))
    launchd = issues["macos_launchd"]
    account = launchd.deployment_account()

    def running(config, port, *, legacy_path=False):
        """核对配置来源、服务归属及监听端口，拒绝接管手动实例。"""
        label = config["Label"]
        destination = launchd.DAEMON_DIR / (label + ".plist")
        if not launchd.verify_existing(config, destination, keep_installed_path=legacy_path):
            raise RuntimeError(f"{label} 尚未注册。请用 --repair 安装服务。")
        pid = launchd.service_pid(label)
        process = launchd.read_process(pid) if pid and pid > 1 else None
        if not process or process.uid != os.geteuid():
            raise RuntimeError(f"{label} 未运行或不属于当前账号。")
        launchd.wait_ready(config, port, None, update=False)
        if launchd.service_pid(label) != pid or launchd.read_process(pid) != process:
            raise RuntimeError(f"{label} 进程已变化，请重试。")
        return pid, process

    # 与服务机的安装入口共用注册锁。日常更新不写 plist，不接管端口。
    log_dir = Path(account.pw_dir) / "Library/Logs/nova-services"
    with (log_dir / ".register.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("正在注册服务，请稍后重试。")

        node = Path(shutil.which("node")).absolute()
        cli = Path(shutil.which("verdaccio")).absolute()
        config_path = registry["CONFIG_PATH"]
        arguments = [str(cli), "-c", str(config_path)]
        verdaccio = launchd.daemon_config(
            account, registry["VERDACCIO_LABEL"], config_path.parent, arguments,
            search_path=(str(node.parent), str(cli.parent)),
        )
        host, port, protocol, _ = registry["verdaccio_listener"](str(node), arguments)
        running(verdaccio, port)
        host = {"0.0.0.0": "127.0.0.1", "::": "::1", "*": "127.0.0.1"}.get(host, host)
        if launchd.probe_json(host, port, "/-/ping", protocol) != {}:
            raise RuntimeError("Verdaccio 暂未就绪。")

        label, port = issues["ISSUES_LABEL"], issues["ISSUES_PORT"]
        script = issues_dir / "serve.py"
        config = launchd.daemon_config(account, label, repo, [
            sys.executable, "-B", str(script), "--host", "0.0.0.0", "--port", str(port),
        ])
        issues["read_accounts"](issues_dir / ".local/accounts.json")
        revision = issues["runtime_revision"]()
        pid, process = running(config, port, legacy_path=True)
        health = launchd.probe_json("127.0.0.1", port, "/health")
        if (not isinstance(health, dict) or health.get("service") != "nova-issues-server"
                or health.get("status") != "ok" or not isinstance(health.get("revision"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", health["revision"])):
            raise RuntimeError("Nova Issues 健康检查没有确认版本，已保留现有进程。")
        if health["revision"] == revision:
            if verbose:
                print(f"Nova Issues {revision[:12]} 已是目标版本，无需重启。")
            return

        # 只向本账号、此仓库且由 launchd 持续托管的旧实例发送一次正常退出请求。
        state = launchd.service_state(label)
        disabled = launchd.command(launchd.LAUNCHCTL, "print-disabled", "system").stdout
        if (not re.search(r"^\s*properties = .*\bkeepalive\b", state, re.MULTILINE)
                or re.search(rf'"{re.escape(label)}"\s*=>\s*(disabled|true)', disabled)):
            raise RuntimeError("无法确认 Nova Issues 会自动重启，已保留现有进程。")
        if not issues["matches_issues_process"](pid, process, script):
            raise RuntimeError(f"无法确认 PID {pid} 的启动命令对应当前 Nova Issues，未重启。")
        if launchd.service_pid(label) != pid or launchd.read_process(pid) != process:
            raise RuntimeError("核对期间 Nova Issues 进程已变化，未重启。请稍后重试。")
        if verbose:
            print(f"正在加载 Nova Issues {revision[:12]}…")
        try:
            syslog.syslog(syslog.LOG_NOTICE, f"{label} 部署请求：向 PID {pid} 请求 SIGTERM。目标版本={revision[:12]}。")
        except OSError:
            pass
        os.kill(pid, signal.SIGTERM)
        launchd.wait_ready(config, port, lambda: issues["check_revision"](revision), update=False)
        new_pid, _ = running(config, port, legacy_path=True)
        if new_pid == pid or issues["check_revision"](revision) is not True:
            raise RuntimeError("Nova Issues 尚未加载新版本，请检查服务日志。")


def update_on_mac(root, check, verbose=False, repair=False):
    """通过 SSH 直接传送此函数，服务机无需预先安装远程更新脚本。"""
    import fcntl
    import os
    from pathlib import Path
    import shutil
    import subprocess
    import sys

    def git(*args):
        """仅压缩已知的成功提示，保留其他警告和失败原因。"""
        action = args[0]
        quiet = not verbose and action in ("fetch", "merge")
        command = ["git", "--no-optional-locks", action]
        if quiet:
            command.append("--quiet")
        result = subprocess.run([*command, *args[1:]], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE if quiet else None, text=True, errors="replace")
        if result.returncode:
            if result.stderr:
                print(result.stderr.strip(), file=sys.stderr)
            if action in ("fetch", "merge") and result.stdout:
                print(result.stdout.strip(), file=sys.stderr)
            raise SystemExit(f"Git {action} 失败，已停止部署。")
        if quiet:
            for line in result.stderr.splitlines():
                if line.startswith("This repository is configured for Git LFS but 'git-lfs' was not found"):
                    print("提示：服务机找不到 Git LFS，大文件可能未同步。", file=sys.stderr)
                elif line.strip():
                    print(line, file=sys.stderr)
        elif verbose and action in ("fetch", "merge") and result.stdout:
            print(result.stdout.strip())
        return result.stdout.strip()

    def verify_checkout():
        """保留服务机现场，避免部署错误分支或未提交的本地内容。"""
        if git("branch", "--show-current") != "develop":
            raise SystemExit("服务机未检出 develop，已停止。请先核对分支。")
        changes = git("status", "--porcelain", "--untracked-files=normal")
        if changes:
            print("\n".join(changes.splitlines()[:5]))
            raise SystemExit("服务机有未提交或未跟踪的文件，已停止。请先处理这些文件。")

    if sys.platform != "darwin" or sys.version_info < (3, 10) or os.geteuid() == 0:
        raise SystemExit("请使用服务 Mac 的普通部署账号和 Python 3.10 或更高版本。")
    for tool in ("git", "node", "verdaccio"):
        if not shutil.which(tool):
            raise SystemExit(f"服务机登录环境找不到 {tool}，请检查部署账号的 PATH。")
    os.chdir(root)
    repo = Path(root).resolve()
    if Path(git("rev-parse", "--show-toplevel")).resolve() != repo:
        raise SystemExit("指定路径不是 Nova 仓库根目录，已停止。")
    origin = git("remote", "get-url", "origin").rstrip("/").removesuffix(".git")
    if origin not in ("git@git.solotopia.net:engine/nova", "ssh://git@git.solotopia.net/engine/nova",
                      "https://git.solotopia.net/engine/nova"):
        raise SystemExit("服务机 origin 未指向 git.solotopia.net 的 engine/nova，已停止。")
    entry = repo / "Tools/nova-services-macos.py"
    if not check:
        # 同一台机器重复双击时，互斥范围覆盖拉取和两个服务启动的全过程。
        lock = Path(git("rev-parse", "--git-path", "nova-services-update.lock")).open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("已有一次远程更新正在进行，请等待其结束。")
    verify_checkout()
    before = git("rev-parse", "HEAD")
    if verbose:
        print(f"服务机目录 {repo}，develop 当前提交 {before[:12]}。")
    if check:
        latest = git("ls-remote", "--exit-code", "origin", "refs/heads/develop").split()[0]
        if not entry.is_file():
            raise SystemExit(f"当前检出缺少 {entry}。")
        print(f"服务机 {before[:12]} · origin/develop {latest[:12]}。")
        return

    # 分两步完成快进拉取。即使服务机领先于远端，也不能把私有提交当成最新版本部署。
    if not repair:
        os.environ["GIT_TERMINAL_PROMPT"] = "0"
    print("正在同步 develop…")
    git("fetch", "--no-tags", "origin", "refs/heads/develop:refs/remotes/origin/develop")
    target = git("rev-parse", "--verify", "refs/remotes/origin/develop^{commit}")
    if before != target:
        ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", before, target])
        if ancestor.returncode:
            raise SystemExit("服务机有独立提交或历史分叉，无法快进。未合并、未重启。")
        verify_checkout()
        if git("rev-parse", "HEAD") != before:
            raise SystemExit("拉取期间检出版本已改变，请重新检查。")
        git("merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", target)
    verify_checkout()
    if git("rev-parse", "HEAD") != target or not entry.is_file():
        raise SystemExit("拉取后的版本或服务入口不符合预期，未启动服务。")
    # 兼容尚未更新 macos_launchd.py 的服务机，避免中文 ps 日期使进程字段错位。
    os.environ["LC_ALL"] = "C"
    if repair:
        print(f"正在安装或修复系统服务 · develop {target[:12]}…")
        services = subprocess.run([sys.executable, "-B", str(entry)],
                                  env=dict(os.environ, SUDO_PROMPT="服务机管理员密码："))
        if services.returncode:
            raise SystemExit(services.returncode)
    else:
        print(f"正在检查并更新服务 · develop {target[:12]}…")
        try:
            refresh_registered(repo, verbose)
        except (OSError, RuntimeError, ValueError, ImportError, KeyError, subprocess.SubprocessError) as error:
            raise SystemExit(f"代码已同步至 {target[:12]}，服务更新未完成。{error}")


def main():
    """日常更新不请求管理员权限。仅显式修复时调用系统注册入口。"""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只核对远端环境、仓库和最新提交")
    mode.add_argument("--setup-ssh", action="store_true", help="一次性设置本机公钥登录，不更新服务")
    mode.add_argument("--repair", action="store_true", help="同步代码后安装或修复系统服务，需要管理员授权")
    parser.add_argument("-v", "--verbose", action="store_true", help="显示 Git 和服务启动详情")
    parser.add_argument("--user", default=DEFAULT_USER, help=f"服务 Mac 上的部署账号短名，默认 {DEFAULT_USER}")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", args.user) or args.user.lower() == "root":
        parser.error("--user 请填写服务 Mac 上普通部署账号的短名，不含主机名。")
    destination = f"{args.user}@{HOST}"
    if args.setup_ssh:
        return setup_ssh(destination, args.verbose)
    source = inspect.getsource(refresh_registered) + "\n" + inspect.getsource(update_on_mac) + f"""
try:
    update_on_mac({REPOSITORY!r}, {args.check!r}, {args.verbose!r}, {args.repair!r})
except (OSError, subprocess.CalledProcessError) as error:
    raise SystemExit(f"服务机执行失败：{{error}}")
"""
    # 登录 shell 沿用部署账号的 Homebrew / Node 环境。程序通过命令参数传送，保留标准输入。
    command = shlex.join(
        ["/bin/zsh", "-lic", "exec python3 -I -B -u -c " + shlex.quote("import subprocess\n" + source)])
    ssh = ["ssh", *SSH_OPTIONS]
    if not args.verbose:
        ssh += ["-o", "LogLevel=ERROR"]
    interactive = (args.repair or args.check) and sys.stdin.isatty()
    ssh += ["-t"] if interactive else ["-T", "-o", "BatchMode=yes"]
    print(f"正在连接 {destination}…", flush=True)
    result = subprocess.run([*ssh, destination, command])
    if result.returncode == 0:
        show_result("只读检查通过，未执行更新。" if args.check else "更新成功 · Verdaccio 和 Nova Issues 已就绪。", success=True)
    elif result.returncode == 255:
        show_result("SSH 会话中断。如提示登录被拒绝，请先双击 nova-services-setup-ssh.command 设置公钥登录。", success=False)
    else:
        show_result("只读检查失败。" if args.check else "更新失败。", success=False)
    return result.returncode


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        show_result("操作已中断。", success=False)
        code = 130
    except (OSError, EOFError) as error:
        show_result(f"执行失败，{str(error) or '输入已结束。'}", success=False)
        code = 1
    except SystemExit as error:
        if not error.code:
            raise
        show_result(error.code if isinstance(error.code, str) else "执行失败，请检查启动参数。", success=False)
        code = error.code if isinstance(error.code, int) else 1
    sys.exit(code)
