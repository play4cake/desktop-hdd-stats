"""EN: /metrics in the Prometheus text format.

   Disk metrics use the prometheus-community/smartctl_exporter names (smartctl_device_*) plus a host label (the PC),
   so existing smartctl_exporter dashboards and alert rules work unchanged.
   Disk metrics are exported only while the PC is "online" (report newer than ONLINE_WINDOW_S): a PC that is off
   shows a gap in the graph, not a flat line of the last value. The last state is always in the database.
RU: /metrics в текстовом формате Prometheus.

   Метрики дисков используют имена prometheus-community/smartctl_exporter (smartctl_device_*) плюс метку host (ПК),
   поэтому готовые дашборды и правила алертов для smartctl_exporter работают без изменений.
   Метрики дисков отдаются, только пока ПК "в сети" (отчёт новее ONLINE_WINDOW_S): у выключенного ПК
   на графике разрыв, а не ровная линия последнего значения. Последнее состояние всегда есть в базе.
"""
from __future__ import annotations

from datetime import datetime

from . import __version__


def _esc(v) -> str:
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


class _Out:
    """EN: Lines are grouped by metric name: in the Prometheus format a family must be one contiguous block.
    RU: Строки сгруппированы по имени метрики: в формате Prometheus семейство должно идти одним сплошным блоком.
    """

    def __init__(self):
        self.fam: dict[str, list[str]] = {}

    def add(self, name: str, typ: str, help_: str, labels: dict, value) -> None:
        if value is None:
            return
        if isinstance(value, bool):
            value = int(value)
        if name not in self.fam:
            self.fam[name] = [f"# HELP {name} {help_}", f"# TYPE {name} {typ}"]
        lab = ",".join(f'{k}="{_esc(v)}"' for k, v in labels.items() if v is not None)
        self.fam[name].append(f"{name}{{{lab}}} {value}" if lab else f"{name} {value}")

    @property
    def lines(self) -> list[str]:
        return [ln for block in self.fam.values() for ln in block]


def render(data: dict, now: datetime, online_window_s: int, service: dict) -> str:
    o = _Out()
    o.add("desktop_hdd_stats_info", "gauge", "Service version", {"version": __version__}, 1)
    o.add("desktop_hdd_stats_up", "gauge", "1 = database reachable and the worker thread alive", {}, service.get("up"))
    o.add("desktop_hdd_stats_uptime_seconds", "counter", "Service uptime", {}, service.get("uptime_s"))
    for k, v in sorted((service.get("counters") or {}).items()):
        o.add("desktop_hdd_stats_requests_total", "counter", "Report ingest requests by result", {"result": k}, v)
    for r in data.get("outbox", []):
        o.add("desktop_hdd_stats_notifications", "gauge", "Telegram messages by state", {"state": r["state"]}, r["n"])

    online: dict[str, bool] = {}
    for h in data.get("hosts", []):
        name = h["name"]
        lr = h["last_report_at"]
        on = bool(lr and (now - lr).total_seconds() <= online_window_s)
        online[name] = on
        lab = {"host": name}
        o.add("desktop_hdd_host_online", "gauge", "1 = PC is on (report newer than the online window)", lab, on)
        o.add("desktop_hdd_host_enabled", "gauge", "1 = the agent is allowed to send reports", lab, h["enabled"])
        if lr:
            o.add("desktop_hdd_host_last_report_timestamp_seconds", "gauge", "When the last report was collected", lab,
                  int(lr.timestamp()))
        if h["last_seen_at"]:
            o.add("desktop_hdd_host_last_seen_timestamp_seconds", "gauge", "When the last report arrived at the server", lab,
                  int(h["last_seen_at"].timestamp()))
        if h["booted_at"]:
            o.add("desktop_hdd_host_boot_timestamp_seconds", "gauge", "Time of the last boot", lab,
                  int(h["booted_at"].timestamp()))
            if on:
                o.add("desktop_hdd_host_uptime_seconds", "gauge", "PC uptime since the last boot", lab,
                      max(0, int((now - h["booted_at"]).total_seconds())))
        o.add("desktop_hdd_host_boots_total", "counter", "PC boots known to the service", lab, h["boots"])
        info = h.get("info") or {}
        o.add("desktop_hdd_host_info", "gauge", "PC information from the last boot",
              {"host": name, "os": info.get("os"), "kernel": info.get("kernel"), "cpu": info.get("cpu"),
               "board": info.get("board"), "bios": info.get("bios"), "agent": h.get("agent_version")}, 1)
    for r in data.get("reports", []):
        o.add("desktop_hdd_reports_total", "counter", "Accepted agent reports", {"host": r["host"], "kind": r["kind"]}, r["n"])
    for r in data.get("events", []):
        o.add("desktop_hdd_events_total", "counter", "Disk and PC events",
              {"host": r["host"], "kind": r["kind"], "severity": r["severity"]}, r["n"])

    for d in data.get("disks", []):
        host = d["host"]
        base = {"host": host, "device": d["device"]}
        o.add("desktop_hdd_disk_present", "gauge", "1 = the disk was in the last report of its PC",
              {**base, "serial_number": d["serial"]}, d["missing_count"] == 0)
        if not online.get(host):
            continue
        o.add("desktop_hdd_disk_standby", "gauge", "1 = the disk was asleep, SMART not read", base, d["standby"])
        o.add("smartctl_device", "gauge", "Disk information",
              {**base, "model_family": d["family"], "model_name": d["model"], "serial_number": d["serial"],
               "firmware_version": d["firmware"], "protocol": d["protocol"],
               "form_factor": d["form_factor"]}, 1)
        if d["standby"]:
            continue
        o.add("smartctl_device_smart_status", "gauge", "1 = SMART status PASSED", base, d["smart_passed"])
        o.add("smartctl_device_temperature", "gauge", "Temperature, °C", {**base, "temperature_type": "current"},
              d["temperature"])
        if d["power_on_hours"] is not None:
            o.add("smartctl_device_power_on_seconds", "counter", "Power-on time, seconds", base, d["power_on_hours"] * 3600)
        o.add("smartctl_device_power_cycle_count", "counter", "Disk power cycles", base, d["power_cycles"])
        o.add("smartctl_device_capacity_bytes", "gauge", "Capacity", base, d["size_bytes"])
        o.add("smartctl_device_rotation_rate", "gauge", "Rotation rate (0 = SSD)", base, d["rotation_rate"])
        if d["interface_speed_bps"]:
            o.add("smartctl_device_interface_speed", "gauge", "Interface speed, bits/s",
                  {**base, "speed_type": "current"}, d["interface_speed_bps"])
        if d["interface_speed_max_bps"]:
            o.add("smartctl_device_interface_speed", "gauge", "Interface speed, bits/s",
                  {**base, "speed_type": "max"}, d["interface_speed_max_bps"])
        o.add("smartctl_device_error_log_count", "gauge", "Error log entries",
              {**base, "error_log_type": "summary"}, d["ata_errors"] if d["ata_errors"] is not None else d["nvme_err_log_entries"])
        o.add("smartctl_device_percentage_used", "gauge", "SSD wear, %", base, d["percentage_used"])
        o.add("smartctl_device_available_spare", "gauge", "NVMe available spare, %", base, d["nvme_available_spare"])
        o.add("smartctl_device_available_spare_threshold", "gauge", "NVMe available spare threshold, %", base, d["nvme_spare_threshold"])
        o.add("smartctl_device_media_errors", "counter", "NVMe media errors", base, d["nvme_media_errors"])
        o.add("smartctl_device_critical_warning", "gauge", "NVMe critical warning", base, d["nvme_critical_warning"])
        o.add("smartctl_device_bytes_read", "counter", "Bytes read", base, d["data_read_bytes"])
        o.add("smartctl_device_bytes_written", "counter", "Bytes written", base, d["data_written_bytes"])
        o.add("desktop_hdd_disk_unsafe_shutdowns", "counter", "NVMe unsafe shutdowns", base, d["nvme_unsafe_shutdowns"])
        o.add("desktop_hdd_disk_selftest_running", "gauge", "1 = self-test running", base, d["selftest_running"])
        if d["last_selftest_passed"] is not None:
            o.add("desktop_hdd_disk_selftest_last_passed", "gauge", "1 = last self-test passed", base,
                  d["last_selftest_passed"])
        for aid, a in sorted((d.get("attrs") or {}).items(), key=lambda kv: int(kv[0])):
            for vt in ("value", "worst", "thresh", "raw"):
                o.add("smartctl_device_attribute", "gauge", "ATA SMART attribute",
                      {**base, "attribute_id": aid, "attribute_name": a.get("name"), "attribute_value_type": vt},
                      a.get(vt))
    return "\n".join(o.lines) + "\n"
