"""在指定的 Codex 会话收尾时，核对该会话登记的阶段交付。"""

import argparse
import hashlib
import json
import re
import runpy
import shlex
import stat
import subprocess
import sys
import uuid
from pathlib import Path, PureWindowsPath


SCRIPT = Path(__file__).resolve()
CHECKER = SCRIPT.with_name("check-qa.py")
OBSERVER = SCRIPT.with_name("studio_observation.py")
STATUS_MESSAGES = {
    "not_assessed": "这次交付仍有待评的阻断条件，请用本会话清单里的构建、范围和结果复核缺项。",
    "failed": "这次交付有已失败的阻断条件，请核对同一构建的 QA 结果。",
    "wrong_build": "目标构建与验收清单或阻断项已有结果的版本不一致，请补本次构建的记录。",
    "deliverables": "阻断项承诺的交付文件仍有缺件、空文件或缺同版回报，请逐件核对。",
    "hash_mismatch": "至少一件阻断项的交付文件摘要与记录不符，请核对实际交付版本。",
    "invalid": "这次交付的清单、目标构建或验收记录无效，请用 check-qa.py 核对原始材料。",
    "config_error": "交付检查配置无效，请核对本会话清单和 QA 范围内的阻断条件。",
    "timeout": "交付检查超时，请用 check-qa.py 在本机复核。",
    "updated": "交付检查脚本已更新，请用 --group 重新生成分组并在 Codex 中审查。",
    "unavailable": "交付检查未能完成，请用 check-qa.py 在本机查看结果。",
}


def script_digest():
    """将本机审查的收尾脚本和验收脚本绑定到同一个版本。"""
    digest = hashlib.sha256()
    for path in (SCRIPT, CHECKER):
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def observation_digest():
    """可选脚本独立核验，缺失或变动仅暂停观测，不能改变验收决定。"""
    try:
        if OBSERVER.is_file() and not OBSERVER.is_symlink():
            return hashlib.sha256(OBSERVER.read_bytes()).hexdigest()
    except OSError:
        pass
    return None


def hook_group(project):
    """输出可追加到项目 Stop 数组的一个分组，保留项目已有条目和审查选择。"""
    arguments = [str(SCRIPT), "--project", str(project), "--digest", script_digest()]
    if observer := observation_digest():
        arguments.extend(["--observation-digest", observer])
    windows_args = " ".join("'" + value.replace("'", "''") + "'" for value in arguments)
    command = [shlex.quote(value) for value in arguments]
    return {"hooks": [{
        "type": "command",
        "command": "python3 -I -B " + " ".join(command),
        "commandWindows": (f"if (Get-Command pyw -ErrorAction SilentlyContinue) {{ pyw -3 -I -B {windows_args} }} "
                           f"else {{ pythonw -I -B {windows_args} }}"),
        "statusMessage": "Nova 核对本会话的交付",
        "timeout": 30,
    }]}


def project_file(project, name):
    """只允许项目内的相对路径；已有符号链接解析后也必须留在本工程。"""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("需要项目相对路径")
    relative = PureWindowsPath(name)
    if relative.anchor or not relative.parts or ".." in relative.parts:
        raise ValueError("需要项目相对路径")
    target = project.joinpath(*relative.parts).resolve()
    if project not in target.parents:
        raise ValueError("路径超出项目")
    return target


def read_manifest(path):
    """只读小型普通文件。一个会话使用一份指向既有项目验收材料的清单。"""
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024:
        raise ValueError("清单需要是小型普通文件")
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, dict) or set(manifest) != {"scope", "results", "build"}:
        raise ValueError("清单需要 scope、results 和 build")
    if not isinstance(manifest["build"], str) or not manifest["build"].strip():
        raise ValueError("需要本次核对的构建号")
    return manifest


def check_delivery(project, manifest):
    """由既有 QA 命令核对同版结果和交付文件，宿主只接收状态说明。"""
    scope = project_file(project, manifest["scope"])
    results = project_file(project, manifest["results"])
    check = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", str(CHECKER), str(scope), str(results),
         "--build=" + manifest["build"], "--delivery-child"],
        cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        report = json.loads(check.stdout)
    except ValueError:
        return "unavailable"
    expected = {"ready": 0, "not_assessed": 1, "failed": 1, "invalid": 2}
    if isinstance(report, dict) and report.get("status") in expected:
        status = report["status"]
        if expected[status] == check.returncode:
            blocking = [item for item in report.get("items", []) if item["blocking"]]
            files = {file["status"] for item in blocking for file in item.get("deliverables", [])}
            if status == "failed" and "hash_mismatch" in files:
                return "hash_mismatch"
            if status == "not_assessed":
                if report.get("build", manifest["build"]) != manifest["build"] or any(
                        item.get("otherBuilds") for item in blocking):
                    return "wrong_build"
                if not blocking:
                    return "config_error"
                if files.intersection({"missing", "empty", "unreported"}):
                    return "deliverables"
            return status
    return "unavailable"


def on_stop(project, digest, event, receipt=None):
    """只处理绑定工作区内有明确交付清单的主会话，失败最多请求继续一次。"""
    if not isinstance(event, dict) or event.get("hook_event_name") != "Stop":
        return {}
    session = event.get("session_id")
    cwd = event.get("cwd")
    if not isinstance(session, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
        return {}
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        return {}
    folder = Path(cwd).resolve()
    if folder != project and project not in folder.parents:
        return {}

    name = f"Library/Nova/Studio/{session}.json"
    reviewed = False
    try:
        try:
            (project / name).lstat()
        except FileNotFoundError:
            return {}
        reviewed = digest == script_digest()
        if reviewed:
            manifest = read_manifest(project_file(project, name))
            status = check_delivery(project, manifest)
        else:
            status = "updated"
    except subprocess.TimeoutExpired:
        status = "timeout"
    except (OSError, ValueError, RuntimeError):
        status = "config_error"
    if reviewed and receipt is not None:
        receipt["status"] = status
    if status == "ready":
        return {"systemMessage": "本会话清单中同版的阻断条件已通过交付核对。"}
    message = STATUS_MESSAGES[status]
    if event.get("stop_hook_active"):
        return {"systemMessage": message}
    return {"decision": "block", "reason": message + " 请处理可补齐的项，并在回复中列出仍需协助的事项。"}


def _observe_stop(project, event, status, result):
    """只在宿主响应已写出后确认请求。工具错误仅记终态，首次请求和后续提醒按同一轮次关联。"""
    try:
        # 仅接受宿主 UUID。缺少规范编号时使用本次随机编号，禁止从构建、文件、正文取指纹。
        trace = uuid.uuid4().hex
        for key in ("turn_id", "session_id"):
            value = event.get(key)
            if isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9-]{32,36}", value):
                try:
                    identifier = uuid.UUID(value)
                except ValueError:
                    continue
                if identifier.int:
                    trace = hashlib.sha256(b"studio-stop:" + identifier.bytes).hexdigest()[:32]
                    break
        repeat = bool(event.get("stop_hook_active"))
        invocation = hashlib.sha256((trace + (":retry:" + status if repeat else ":first")).encode()).hexdigest()[:32]
        decision = None
        if status in ("ready", "not_assessed", "failed", "deliverables", "hash_mismatch"):
            decision = "reminder" if repeat else "block" if result.get("decision") == "block" else "allow"
        runpy.run_path(str(OBSERVER))["observe"](
            __file__, "check", "delivery-stop", "execute", status,
            root=project, trace=trace, invocation=invocation, decision=decision)
    except Exception:
        pass  # 反馈不可用时不影响宿主收到的结果。


def main():
    """打印项目专属分组，或从标准输入处理已独立审查的 Codex 回调。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="本次登记的项目根目录")
    parser.add_argument("--observation-digest", help="供本机核验可选观测脚本的摘要")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--group", action="store_true", help="只打印供审查的一个 Stop 分组")
    mode.add_argument("--digest", help="当前已审查的脚本摘要，由生成的命令传入")
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    if not project.is_dir():
        parser.error("项目路径需要是目录")
    if args.group:
        print(json.dumps(hook_group(project), ensure_ascii=True, indent=2))
        return
    event = json.load(sys.stdin.buffer)
    receipt = {}
    result = on_stop(project, args.digest, event, receipt)
    print(json.dumps(result, ensure_ascii=True, indent=2), flush=True)
    if receipt and args.observation_digest and args.observation_digest == observation_digest():
        _observe_stop(project, event, receipt["status"], result)


if __name__ == "__main__":
    main()
