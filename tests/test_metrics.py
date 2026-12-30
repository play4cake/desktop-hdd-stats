import re
import unittest
from datetime import datetime, timedelta, timezone

from hddstats import metrics

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)


def disk(host, dev, **kw):
    d = {"host": host, "device": dev, "serial": f"S-{dev}", "model": "WDC WD10EZEX", "family": "WD Blue",
         "firmware": "01.01", "protocol": "ATA", "form_factor": None, "missing_count": 0, "standby": False,
         "smart_passed": True, "temperature": 30, "power_on_hours": 100, "power_cycles": 5, "size_bytes": 10**12,
         "rotation_rate": 7200, "interface_speed_bps": 6 * 10**9, "interface_speed_max_bps": 6 * 10**9,
         "ata_errors": 0, "nvme_err_log_entries": None, "percentage_used": None, "nvme_available_spare": None,
         "nvme_spare_threshold": None, "nvme_media_errors": None, "nvme_critical_warning": None,
         "data_read_bytes": None, "data_written_bytes": None, "nvme_unsafe_shutdowns": None,
         "selftest_running": False, "last_selftest_passed": True,
         "attrs": {"5": {"name": "Reallocated_Sector_Ct", "value": 200, "worst": 200, "thresh": 140, "raw": 0},
                   "197": {"name": "Current_Pending_Sector", "value": 200, "worst": 200, "thresh": 0, "raw": 0}}}
    d.update(kw)
    return d


def host(name, age_s):
    return {"name": name, "enabled": True, "last_report_at": NOW - timedelta(seconds=age_s),
            "last_seen_at": NOW - timedelta(seconds=age_s), "booted_at": NOW - timedelta(hours=1), "boots": 3,
            "agent_version": "1.0.0", "info": {"os": "Ubuntu 26.04", "board": 'ASUS "PRIME"'}}


class MetricsTest(unittest.TestCase):
    def render(self):
        data = {"hosts": [host("desktop-on", 60), host("desktop-off", 7200)],
                "disks": [disk("desktop-on", "sda"), disk("desktop-on", "sdb", temperature=41),
                          disk("desktop-on", "sdc", standby=True), disk("desktop-off", "sda")],
                "events": [{"host": "desktop-on", "kind": "overheat", "severity": "warning", "n": 2}],
                "reports": [{"host": "desktop-on", "kind": "tick", "n": 10}],
                "outbox": [{"state": "sent", "n": 4}]}
        return metrics.render(data, NOW, 1500, {"up": True, "uptime_s": 5, "counters": {"ok": 3}})

    def test_online_only_disk_metrics(self):
        t = self.render()
        self.assertIn('smartctl_device_temperature{host="desktop-on",device="sdb",temperature_type="current"} 41', t)
        self.assertNotIn('smartctl_device_temperature{host="desktop-off"', t)   # PC off: gap · ПК выключен: разрыв
        self.assertIn('desktop_hdd_host_online{host="desktop-off"} 0', t)
        self.assertIn('desktop_hdd_disk_present{host="desktop-off",device="sda",serial_number="S-sda"} 1', t)
        self.assertIn('desktop_hdd_disk_standby{host="desktop-on",device="sdc"} 1', t)
        self.assertNotIn('smartctl_device_temperature{host="desktop-on",device="sdc"', t)
        self.assertIn('smartctl_device_attribute{host="desktop-on",device="sda",attribute_id="197",'
                      'attribute_name="Current_Pending_Sector",attribute_value_type="raw"} 0', t)
        self.assertIn('smartctl_device_power_on_seconds{host="desktop-on",device="sda"} 360000', t)
        self.assertIn('board="ASUS \\"PRIME\\""', t)                            # quotes escaped · кавычки экранированы

    def test_families_contiguous(self):
        # EN: Prometheus format: one TYPE per metric and all of its lines together
        # RU: Формат Prometheus: один TYPE на метрику и все её строки вместе
        t = self.render()
        names = [re.match(r"[a-z_]+", ln).group(0) for ln in t.splitlines() if ln and not ln.startswith("#")]
        seen, prev = set(), None
        for n in names:
            if n != prev:
                self.assertNotIn(n, seen, f"family {n} is split")
                seen.add(n)
            prev = n
        self.assertEqual(t.count("# TYPE smartctl_device_temperature "), 1)


if __name__ == "__main__":
    unittest.main()
