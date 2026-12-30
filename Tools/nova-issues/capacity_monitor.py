"""Nova Issues 服务机容量采样与维护告警，独立于业务数据库。"""

import json
import os
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import time

from report_time import beijing_day, beijing_time


HOUR = 3600
DAY = 24 * HOUR
GIB = 1024 ** 3
COMPONENTS = ("database_bytes", "wal_bytes", "backup_bytes", "log_bytes")
SAMPLE_KEYS = ("volume_free_bytes", *COMPONENTS)
MAX_EVENTS = 100


def weekly_trend(samples, latest=None):
    latest = latest or samples[-1]
    cutoff = latest["at"] - 7 * DAY
    base = next((s for s in reversed(samples) if s["at"] <= cutoff), None)
    if base is None or cutoff - base["at"] > HOUR:
        return None
    window = [s for s in samples if s["at"] >= base["at"]]
    if any(b["at"] - a["at"] > DAY for a, b in zip(window, window[1:])):
        return None
    components = {k: latest[k] - base[k] for k in COMPONENTS}
    change = latest["volume_free_bytes"] - base["volume_free_bytes"]
    days_to_critical = None
    if change < 0:
        days = (latest["at"] - base["at"]) / DAY
        remaining = max(0, latest["volume_free_bytes"] - 10 * GIB)
        days_to_critical = remaining * days / -change
    return {"free_change_bytes": change, "service_change_bytes": sum(components.values()),
            "component_changes": components, "days_to_critical": days_to_critical}


def alert(kind, code, level, message):
    return {"kind": kind, "code": code, "level": level, "message": message}


def disk_alert(disk, trend, last_backup_at, required_bytes):
    free = disk["volume_free_bytes"]
    if free < 10 * GIB:
        code, level, reason = "critical", "critical", "磁盘可用空间低于 10 GiB"
    elif free < 30 * GIB:
        code, level, reason = "low", "warning", "磁盘可用空间低于 30 GiB"
    elif trend and trend["days_to_critical"] is not None and trend["days_to_critical"] <= 7:
        code, level = "forecast", "warning"
        reason = f"按近 7 天净变化估算，约 {trend['days_to_critical']:.1f} 天后磁盘可用空间降至 10 GiB"
    else:
        return None
    message = f"{reason}，当前剩余 {free / GIB:.2f} GiB。"
    if trend:
        message += (f"近 7 天整盘可用空间变化 {trend['free_change_bytes'] / GIB:+.2f} GiB，"
                    f"服务占用变化 {trend['service_change_bytes'] / 1024**2:+.2f} MiB。")
    if level == "critical":
        stamp = beijing_time(last_backup_at) + "（北京时间）" if last_backup_at else "暂无记录"
        message += f"最近有效备份：{stamp}。"
        if required_bytes is not None:
            message += f"下一份备份预计需要 {required_bytes / 1024**2:.2f} MiB。"
        message += f"日常清理预计释放 {disk['routine_reclaimable_bytes'] / 1024**2:.2f} MiB。"
    return alert("disk", code, level, message)


class CapacityMonitor:
    """后台检查备份，后台和维护台共用同一份磁盘采样与告警记录。"""

    def __init__(self, data_dir):
        self.path = Path(data_dir) / "capacity-monitor.json"
        self.lock = Lock()
        self.data = {"started_at": None, "samples": [], "alerts": {}, "events": [],
                     "backup_failure": None, "last_backup_at": None, "required_bytes": None}
        self.dirty = False
        self.retry_read = False
        self._read_history(int(time()))

    def _read_history(self, stamp):
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self._validate(saved)
        except FileNotFoundError:
            self.retry_read = False
            return
        except OSError as error:
            self.retry_read = True
            self._set_alert("storage", alert("storage", "read", "warning", f"容量监控历史暂时无法读取：{error}"), stamp)
            return
        except (ValueError, TypeError, KeyError) as error:
            self.retry_read = False
            self._set_alert("storage", alert("storage", "invalid", "warning", f"容量监控历史格式异常，重新采样：{error}"), stamp)
            return
        if self.retry_read:
            # 保留读失败期间的观察和告警；磁盘文件能重新读取后才允许替换。
            pending = self.data
            samples = {s["at"] // HOUR: s for s in saved["samples"] + pending["samples"]}
            saved["samples"] = sorted(samples.values(), key=lambda s: s["at"])
            saved["events"] = (pending["events"] + saved["events"])[:MAX_EVENTS]
            saved["alerts"].update(pending["alerts"])
            if pending["backup_failure"]:
                saved["backup_failure"] = pending["backup_failure"]
            self.dirty = True
        self.data = saved
        self.retry_read = False

    @staticmethod
    def _validate(data):
        def stamp(value):
            return type(value) is int and 0 <= value < 253402300800

        def notice(value):
            return (isinstance(value, dict) and value.get("kind") in ("disk", "backup", "storage")
                    and value.get("level") in ("warning", "critical", "recovered")
                    and isinstance(value.get("message"), str))

        def sample(s):
            return (isinstance(s, dict) and stamp(s.get("at"))
                    and ("monitor_bytes" not in s or (type(s["monitor_bytes"]) is int and s["monitor_bytes"] >= 0))
                    and all(type(s.get(k)) is int and s[k] >= 0 for k in SAMPLE_KEYS))

        valid = (isinstance(data, dict) and stamp(data["started_at"])
                 and (data["last_backup_at"] is None or stamp(data["last_backup_at"]))
                 and (data["required_bytes"] is None or type(data["required_bytes"]) is int)
                 and isinstance(data["alerts"], dict)
                 and all(notice(v) and v["kind"] == k and isinstance(v.get("code"), str)
                         for k, v in data["alerts"].items())
                 and isinstance(data["events"], list) and len(data["events"]) <= MAX_EVENTS
                 and all(notice(v) and stamp(v.get("at")) for v in data["events"])
                 and isinstance(data["samples"], list) and len(data["samples"]) <= 30 * 24 + 1
                 and all(map(sample, data["samples"])))
        failure = data.get("backup_failure") if isinstance(data, dict) else None
        if not valid or "backup_failure" not in data or (failure is not None and not (
                isinstance(failure, dict) and stamp(failure.get("at")) and isinstance(failure.get("message"), str))):
            raise ValueError("容量记录格式不正确")
        if any(a["at"] >= b["at"] for a, b in zip(data["samples"], data["samples"][1:])):
            raise ValueError("采样时间顺序错误")
        # 旧记录只有小时采样。单独的即时读数失效时仍保留完整历史。
        if "latest" in data and (not sample(data["latest"]) or not data["samples"]
                                 or data["latest"]["at"] // HOUR != data["samples"][-1]["at"] // HOUR):
            data.pop("latest")

    def _save(self):
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", dir=self.path.parent, prefix=".capacity-monitor-",
                                    encoding="utf-8", delete=False) as tmp:
                temporary = Path(tmp.name)
                json.dump(self.data, tmp, ensure_ascii=False, separators=(",", ":"))
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _set_alert(self, kind, current, stamp):
        active = self.data["alerts"]
        prior = active.get(kind)
        if current:
            active[kind] = current
            if prior and prior["code"] == current["code"]:
                return None
            event = {**current, "at": stamp}
        elif prior:
            del active[kind]
            title = {"disk": "磁盘容量", "backup": "自动备份", "storage": "容量监控记录"}[kind]
            event = {"kind": kind, "level": "recovered", "message": f"{title}已恢复。", "at": stamp}
        else:
            return None
        events = self.data["events"]
        events.insert(0, event)
        del events[MAX_EVENTS:]
        return event

    def update(self, disk, *, last_backup_at, backup_error, required_bytes, stamp=None, backup_verified=False):
        last_backup_at = int(last_backup_at) if last_backup_at is not None else None
        return self._observe(disk, stamp, (last_backup_at, backup_error, required_bytes, backup_verified))

    def refresh_disk(self, disk):
        """只更新磁盘读数，页面刷新不代表备份已重新校验。"""
        return self._observe(disk, None, None)

    def _backup_alert(self, stamp, last_backup_at, backup_error, required_bytes, backup_verified):
        data = self.data
        failure = data["backup_failure"]
        if backup_error:
            if not failure or failure["message"] != backup_error:
                failure = {"at": stamp, "message": backup_error}
        elif failure and (backup_verified or last_backup_at is not None and last_backup_at >= failure["at"]):
            failure = None
        data.update(backup_failure=failure, last_backup_at=last_backup_at, required_bytes=required_bytes)
        if failure:
            return alert("backup", "failed", "critical", f"新备份失败：{failure['message']}")
        if stamp - (last_backup_at if last_backup_at is not None else data["started_at"]) > 36 * HOUR:
            return alert("backup", "overdue", "warning", "已超过 36 小时没有成功备份，请检查每日维护记录。")
        return None

    def _observe(self, disk, stamp, backup_check):
        with self.lock:
            stamp = int(time()) if stamp is None else int(stamp)
            if self.retry_read:
                self._read_history(stamp)
            data = self.data
            if data["started_at"] is None:
                data["started_at"] = stamp
            samples = data["samples"]
            hourly = not samples or stamp // HOUR != samples[-1]["at"] // HOUR
            # 固定每小时第一份读数作历史基准，避免刷新时间挪动七天前的对照点。
            sample = {"at": stamp, **{k: disk[k] for k in SAMPLE_KEYS}}
            if "monitor_bytes" in disk:
                sample["monitor_bytes"] = disk["monitor_bytes"]
            if hourly:
                samples[:] = [s for s in samples if stamp - 30 * DAY < s["at"] < stamp]
                samples.append(sample)
            data["latest"] = sample
            backup_changed = False
            if backup_check is not None:
                previous = (data["backup_failure"], data["last_backup_at"], data["required_bytes"])
                backup = self._backup_alert(stamp, *backup_check)
                backup_changed = previous != (data["backup_failure"], data["last_backup_at"], data["required_bytes"])
            current = disk_alert(disk, weekly_trend(samples, sample), data["last_backup_at"], data["required_bytes"])
            changes = [self._set_alert("disk", current, stamp)]
            if backup_check is not None:
                changes.append(self._set_alert("backup", backup, stamp))
            events = [e for e in changes if e]
            if self.retry_read:
                return events
            if not (hourly or events or self.dirty or "storage" in data["alerts"] or backup_changed):
                return events
            # 把恢复事件和积压样本写在一起；只有写入成功才报告恢复。
            old_storage = data["alerts"].get("storage")
            old_events = data["events"].copy()
            recovery = self._set_alert("storage", None, stamp)
            try:
                self._save()
            except OSError as error:
                data["events"] = old_events
                if old_storage:
                    data["alerts"]["storage"] = old_storage
                notice = self._set_alert("storage", alert("storage", "write", "warning",
                                         f"容量监控记录写盘失败，本次结果暂存内存：{error}"), stamp)
                if notice:
                    events.append(notice)
                self.dirty = True
            else:
                self.dirty = False
                if recovery:
                    events.append(recovery)
            return events

    def active_alert_count(self):
        with self.lock:
            return len(self.data["alerts"])

    def status(self):
        with self.lock:
            data = self.data
            samples = data["samples"]
            latest = data.get("latest") or (samples[-1] if samples else None)
            daily = {}
            if latest:
                today = beijing_day(latest["at"])
                for sample in reversed([*samples, latest]):
                    day = beijing_day(sample["at"])
                    if (today - day).days >= 7:
                        break
                    daily.setdefault(day, {k: sample[k] for k in ("at", "database_bytes", "monitor_bytes") if k in sample})
            return {"database_history": list(reversed(daily.values())), "sampled_at": latest["at"] if latest else None,
                    "sample_count": len(samples), "trend": weekly_trend(samples, latest) if latest else None,
                    "last_backup_at": data["last_backup_at"],
                    "required_bytes": data["required_bytes"], "alerts": deepcopy(list(data["alerts"].values())),
                    "events": deepcopy(data["events"])}
