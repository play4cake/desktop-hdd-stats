"""Compare a new disk snapshot with the previous state from the database -> events.

Pure functions, no database or network (tested on their own). Severity:
  info     - stored and shown on the dashboard only;
  warning  - stored and sent to Telegram;
  critical - stored and sent to Telegram (with 🚨).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .smart import DiskSnapshot
from .texts import t

# Counters whose growth is a problem (snapshot field; the label is texts "growth_<field>")
GROWTH_FIELDS = ("realloc", "pending", "offline_unc", "reported_unc", "crc", "ata_errors", "nvme_media_errors")
# Growth of these is critical: the disk is actually losing sectors
CRITICAL_FIELDS = frozenset({"pending", "offline_unc", "nvme_media_errors"})
WEAR_STEPS = (80, 90, 100)   # SSD wear thresholds, %


@dataclass(slots=True)
class Event:
    kind: str
    severity: str                 # info / warning / critical
    message: str                  # one short line in UI_LANG (Telegram and dashboard)
    details: dict = field(default_factory=dict)


@dataclass(slots=True)
class Thresholds:
    overheat_c: int = 55          # overheat: >= this
    overheat_clear_c: int = 50    # back to normal: <= this (hysteresis, so a disk near the limit does not flap)


def label(s: DiskSnapshot) -> str:
    """Disk label in messages: "sdb WD10EZEX-00WN4A0"."""
    return f"{s.dev} {short_model(s.model)}".strip()


def short_model(model: str | None) -> str:
    m = (model or "?").strip()
    for p in ("WDC ", "HP SSD ", "Samsung SSD ", "KINGSTON "):
        if m.startswith(p):
            m = m[len(p):]
    return m[:16]


def compare(prev: dict | None, s: DiskSnapshot, th: Thresholds) -> tuple[list[Event], dict]:
    """prev is the disks row from the database (None = first time seen). Returns the events and the state
    flags (currently only overheat) to store with the disk."""
    ev: list[Event] = []
    flags = {"overheat": bool(prev and prev.get("overheat"))}
    if s.standby:
        return ev, flags                       # sleeping disk: no data, nothing to compare
    name = label(s)

    if prev is not None:
        for f in GROWTH_FIELDS:
            old, new = prev.get(f), getattr(s, f)
            if old is None or new is None or new <= old:
                continue
            sev = "critical" if f in CRITICAL_FIELDS else "warning"
            ev.append(Event("attr_growth", sev, f"{name}: {t('growth_' + f)} {old} → {new}",
                            {"field": f, "old": old, "new": new}))
        if prev.get("smart_passed") is not False and s.smart_passed is False:
            ev.append(Event("health_failed", "critical", t("ev_health_failed", name=name)))
        cw_old, cw = prev.get("nvme_critical_warning") or 0, s.nvme_critical_warning or 0
        if cw and cw != cw_old:
            ev.append(Event("nvme_critical_warning", "critical", f"{name}: NVMe critical warning = 0x{cw:02x}",
                            {"old": cw_old, "new": cw}))
        old_u, new_u = prev.get("percentage_used"), s.percentage_used
        if old_u is not None and new_u is not None:
            for step in WEAR_STEPS:
                if old_u < step <= new_u:
                    ev.append(Event("ssd_wear", "warning", t("ev_ssd_wear", name=name, pct=new_u), {"step": step}))
    elif s.smart_passed is False:
        ev.append(Event("health_failed", "critical", t("ev_health_failed", name=name)))

    if (s.nvme_available_spare is not None and s.nvme_spare_threshold
            and s.nvme_available_spare < s.nvme_spare_threshold
            and not (prev and prev.get("nvme_available_spare") is not None
                     and prev["nvme_available_spare"] < s.nvme_spare_threshold)):
        ev.append(Event("nvme_spare_low", "critical",
                        t("ev_nvme_spare_low", name=name, spare=s.nvme_available_spare,
                          threshold=s.nvme_spare_threshold)))

    temp = s.temperature
    if temp is not None:
        if not flags["overheat"] and temp >= th.overheat_c:
            flags["overheat"] = True
            ev.append(Event("overheat", "warning", t("ev_overheat", name=name, temp=temp, limit=th.overheat_c),
                            {"temp": temp}))
        elif flags["overheat"] and temp <= th.overheat_clear_c:
            flags["overheat"] = False
            ev.append(Event("overheat_clear", "info", t("ev_overheat_clear", name=name, temp=temp), {"temp": temp}))
    return ev, flags


def selftest_problem(entry) -> bool:
    """The self-test log entry reports a disk error (not an aborted test)."""
    return entry is not None and entry.passed is False
