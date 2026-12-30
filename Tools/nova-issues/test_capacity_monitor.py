import errno
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from capacity_monitor import CapacityMonitor, COMPONENTS, DAY, GIB, HOUR


class CapacityMonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.monitor = CapacityMonitor(self.directory)
        self.start = 1800000000

    def update(self, hours, free=60, **changes):
        stamp = self.start + hours * HOUR
        disk = {k: 0 for k in COMPONENTS}
        disk.update(volume_free_bytes=free * GIB, routine_reclaimable_bytes=0, database_bytes=int(hours * 1000))
        args = {"stamp": stamp, "last_backup_at": stamp, "required_bytes": 100, "backup_error": None}
        return self.monitor.update(disk, **{**args, **changes})

    def test_database_history_keeps_last_sample_per_beijing_day(self):
        self.start = 1797264000  # 北京时间 2026-12-15 00:00
        for day in range(9):
            self.update(day * 24)
            self.update(day * 24 + 23)
        self.assertEqual(self.monitor.status()["database_history"], [
            {"at": self.start + (day * 24 + 23) * HOUR, "database_bytes": (day * 24 + 23) * 1000}
            for day in range(2, 9)])

    def test_hourly_trend_retention_and_thresholds(self):
        self.update(0, free=75)
        self.update(.1)
        self.assertEqual(self.monitor.status()["sample_count"], 1)
        for day in range(1, 7):
            self.update(day * 24)
        self.update(167, free=41)
        self.assertIsNone(self.monitor.status()["trend"])
        events = self.update(168, free=40)
        trend = self.monitor.status()["trend"]
        self.assertEqual(trend["free_change_bytes"], -35 * GIB)
        self.assertEqual(trend["service_change_bytes"], 168000)
        self.assertEqual(trend["days_to_critical"], 6)
        self.assertEqual([e["code"] for e in events], ["forecast"])
        self.assertEqual([e["code"] for e in self.update(169, free=29)], ["low"])
        self.assertEqual([e["code"] for e in self.update(170, free=9)], ["critical"])
        self.monitor = CapacityMonitor(self.directory)
        self.assertFalse(self.update(171, free=9))
        self.assertEqual(self.update(172)[0]["level"], "recovered")
        self.assertFalse(self.update(173))
        self.update(30 * 24 + 174)
        self.assertEqual(self.monitor.status()["sample_count"], 1)

    def test_same_hour_recovery_uses_current_free_space_for_forecast(self):
        for day in range(7):
            self.update(day * 24, free=45)
        self.update(168, free=6)
        events = self.update(168.25, free=310)
        self.assertEqual([(e["kind"], e["level"]) for e in events], [("disk", "recovered")])
        state = CapacityMonitor(self.directory).status()
        self.assertEqual(state["sample_count"], 8)
        self.assertEqual(state["sampled_at"], self.start + 168 * HOUR + 900)
        self.assertEqual(state["trend"]["free_change_bytes"], 265 * GIB)
        self.assertIsNone(state["trend"]["days_to_critical"])
        self.assertFalse(state["alerts"])
        self.assertFalse(self.update(168.5, free=310))

    def test_backup_grace_failure_and_recovery_across_restart(self):
        self.update(0, last_backup_at=None)
        self.monitor = CapacityMonitor(self.directory)
        self.assertFalse(self.update(36, last_backup_at=None))
        self.assertEqual(self.update(37, last_backup_at=None)[0]["code"], "overdue")
        self.assertEqual(self.update(38, last_backup_at=None, backup_error="备份盘空间不足")[0]["code"], "failed")
        self.monitor = CapacityMonitor(self.directory)
        self.assertFalse(self.update(39, last_backup_at=self.start))
        self.assertEqual(self.monitor.status()["alerts"][0]["level"], "critical")
        self.assertEqual(self.update(40)[0]["level"], "recovered")
        self.assertFalse(self.update(41))

    def test_refresh_keeps_hourly_baseline_backup_warning_and_real_forecast(self):
        for day in range(7):
            self.update(day * 24, free=75)
        self.update(168, free=8, backup_error="备份写入失败")
        original = self.monitor.status()
        disk = {**self.monitor.data["samples"][-1], "volume_free_bytes": 40 * GIB, "routine_reclaimable_bytes": 0}
        with patch("capacity_monitor.time", return_value=self.start + 168 * HOUR + 120):
            self.assertEqual([e["code"] for e in self.monitor.refresh_disk(disk)], ["forecast"])
            disk["volume_free_bytes"] = 310 * GIB
            self.assertEqual([e["level"] for e in self.monitor.refresh_disk(disk)], ["recovered"])
            with patch.object(self.monitor, "_save") as save:
                self.assertFalse(self.monitor.refresh_disk(disk))
                save.assert_not_called()
        state = self.monitor.status()
        self.assertEqual([a["kind"] for a in state["alerts"]], ["backup"])
        self.assertEqual(state["last_backup_at"], original["last_backup_at"])
        self.assertEqual(state["required_bytes"], original["required_bytes"])
        self.assertEqual(state["sample_count"], original["sample_count"])
        self.assertEqual(self.monitor.data["samples"][-1]["volume_free_bytes"], 8 * GIB)

    def test_full_disk_retains_observations_and_retries_in_same_hour(self):
        with patch.object(self.monitor, "_save", side_effect=OSError(errno.ENOSPC, "磁盘已满")):
            events = self.update(0, free=1)
            self.assertEqual([e["kind"] for e in events], ["disk", "storage"])
            self.assertFalse(self.update(.1, free=1))
        events = self.update(.2, free=1)
        self.assertEqual([(e["kind"], e["level"]) for e in events], [("storage", "recovered")])
        state = CapacityMonitor(self.directory).status()
        self.assertEqual(state["sample_count"], 1)
        self.assertEqual([e["kind"] for e in state["events"]], ["storage", "storage", "disk"])
        self.assertEqual([p.name for p in self.directory.iterdir()], ["capacity-monitor.json"])

    def test_days_without_sampling_disable_forecast(self):
        self.update(0, free=75)
        self.assertFalse(self.update(168, free=40))
        self.assertIsNone(self.monitor.status()["trend"])

    def test_read_error_preserves_history_until_writable_and_invalid_data_resumes(self):
        self.update(0)
        history = self.monitor.path.read_bytes()
        with patch.object(Path, "read_text", side_effect=PermissionError("暂不可读")):
            self.monitor = CapacityMonitor(self.directory)
            self.update(1, free=9)
        self.assertEqual(history, self.monitor.path.read_bytes())
        self.update(2)
        self.assertEqual(self.monitor.status()["sample_count"], 3)
        self.assertFalse(self.monitor.status()["alerts"])
        invalid = json.loads(self.monitor.path.read_bytes())
        invalid["alerts"]["backup"] = 42
        self.monitor.path.write_text(json.dumps(invalid))
        self.monitor = CapacityMonitor(self.directory)
        self.assertEqual(self.monitor.status()["alerts"][0]["code"], "invalid")
        self.update(3)
        self.assertEqual(CapacityMonitor(self.directory).status()["sample_count"], 1)
