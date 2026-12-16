"""从同一份随包源码提取六个独立、可直接审查的脚本。此工具不在钩子进程中加载。"""

EVENTS = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "Interrupt", "UnityMcp")
MARKER = "# nova-hooks: "


def hook_scripts(source: bytes) -> dict[str, bytes]:
    """和 Editor 的 CodexEventScripts 同步。历史单脚本按原始字节比较，新脚本统一 LF。"""
    if MARKER.encode() not in source:
        return dict.fromkeys(EVENTS, source)
    lines = source.decode("utf-8-sig").replace("\r\n", "\n").split("\n")
    result = {name: [f"# Nova Codex hook\nNOVA_EVENT = '{name}'\n"] for name in EVENTS}
    selected = EVENTS
    for line in lines:
        if line.startswith(MARKER):
            scope = line[len(MARKER):]
            selected = EVENTS if scope == "all" else () if scope == "cli" else scope.split(" ")
            if len(set(selected)) != len(selected) or not set(selected) <= set(EVENTS):
                raise ValueError("无法确定自动反馈脚本所属事件")
            continue
        for name in selected:
            result[name].append(line + "\n")
    return {name: "".join(parts).encode("utf-8") for name, parts in result.items()}
