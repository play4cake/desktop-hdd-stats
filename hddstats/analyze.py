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

# Other ATA attributes whose raw value must not grow: id -> (severity, attribute names or None = any name).
# Label and hint are texts "attr_<id>" / "hint_<id>". 160/172/181/182/183/200/202 mean different things
# on different vendors, so the attribute name from the smartctl database is checked too.
# Not watched on purpose: 1/7/195 (always grow on Seagate, normal), 192 (+1 on every shutdown on many drives),
# 9/12/193/241/242 (hours, power cycles, head parks, volume: not errors).
ATTR_GROWTH: dict[int, tuple[str, tuple[str, ...] | None]] = {
    10: ("warning", None),
    160: ("critical", ("Uncorrectable_Error_Cnt",)),
    171: ("warning", None),
    172: ("warning", ("Erase_Fail_Count", "Erase_Fail_Count_Chip")),
    174: ("warning", None),
    181: ("warning", ("Program_Fail_Cnt_Total", "Program_Fail_Count")),
    182: ("warning", ("Erase_Fail_Count_Total", "Erase_Fail_Count")),
    183: ("warning", ("Runtime_Bad_Block", "SATA_Downshift_Count", "SATA_Iface_Downshift")),
    184: ("critical", None),
    188: ("warning", None),
    189: ("warning", None),
    191: ("info", None),
    196: ("warning", None),
    200: ("warning", ("Multi_Zone_Error_Rate", "Write_Error_Rate")),
    202: ("warning", ("Data_Address_Mark_Errs",)),
}
# Spare counters: the raw value goes down = the SSD uses up its spare blocks (label: texts "attr_<id>")
ATTR_SHRINK: dict[int, tuple[str, ...]] = {
    161: ("Valid_Spare_Block_Cnt",),
    180: ("Unused_Rsvd_Blk_Cnt_Tot",),
}
# NVMe counters: field -> severity (label/hint: texts "growth_<field>" / "hint_<field>")
NVME_GROWTH = {"nvme_unsafe_shutdowns": "warning", "nvme_err_log_entries": "info"}
# NVMe critical_warning bits (NVMe spec, SMART / Health Information log, byte 0); text: "cw_<bit as 2 hex digits>"
NVME_CW_BITS = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20)
# Temperature attributes: covered by the overheat check, a second message would be noise
TEMP_ATTRS = frozenset({190, 194})
# What to do about a problem (the 👉 line of a message): texts keys "todo_*". Snapshot field / attribute id -> key;
# not listed = "todo_watch".
FIELD_TODO = {"realloc": "todo_watch", "pending": "todo_copy", "offline_unc": "todo_copy", "reported_unc": "todo_copy",
              "crc": "todo_cable", "ata_errors": "todo_xerror", "nvme_media_errors": "todo_copy",
              "nvme_unsafe_shutdowns": "todo_power"}
ATTR_TODO = {10: "todo_power", 160: "todo_copy", 171: "todo_ssd", 172: "todo_ssd", 174: "todo_power", 181: "todo_ssd",
             182: "todo_ssd", 183: "todo_cable", 184: "todo_replace", 188: "todo_cable", 189: "todo_vibration",
             196: "todo_watch", 200: "todo_copy", 202: "todo_copy"}


@dataclass(slots=True)
class Event:
    kind: str
    severity: str                 # info / warning / critical
    message: str                  # one short line in UI_LANG (Telegram and dashboard)
    details: dict = field(default_factory=dict)
    todo: str = ""                # what to do, in UI_LANG (the 👉 line in Telegram); not stored in the database


@dataclass(slots=True)
class Thresholds:
    overheat_c: int = 55          # overheat: >= this
    overheat_clear_c: int = 50    # back to normal: <= this (hysteresis, so a disk near the limit does not flap)


def label(s: DiskSnapshot) -> str:
    """Disk label in messages: "sdb WD10EZEX-00WN4A0"."""
    return f"{s.dev} {short_model(s.model)}".strip()


def short_serial(serial: str | None) -> str:
    """The tail of a serial number (6 characters): enough to find the disk in "smartctl -i" and on its label."""
    sn = (serial or "").strip()
    return sn if len(sn) <= 8 else "…" + sn[-6:]


def ident(s: DiskSnapshot) -> str:
    """Disk in problem messages, with the tail of its serial number: "sdb WD10EZEX-00WN4A0 SN …AL0005"."""
    sn = short_serial(s.serial)
    return f"{label(s)} {t('disk_serial', sn=sn)}" if sn else label(s)


def delta(old: int, new: int) -> str:
    """How much a counter changed: " (+2)" / " (−3)"."""
    d = new - old
    return f" (+{d})" if d > 0 else f" (−{-d})" if d < 0 else ""


def todo(key: str) -> str:
    return t(key) if key else ""


def short_model(model: str | None) -> str:
    m = (model or "?").strip()
    for p in ("WDC ", "HP SSD ", "Samsung SSD ", "KINGSTON "):
        if m.startswith(p):
            m = m[len(p):]
    return m[:16]


def fmt_raw(aid: int, raw: int | None) -> str:
    """Raw value for a message. Seagate packs three 16-bit counters into 188: show them as "a/b/c"."""
    if aid == 188 and raw is not None and raw > 0xFFFF:
        return f"{(raw >> 32) & 0xFFFF}/{(raw >> 16) & 0xFFFF}/{raw & 0xFFFF}"
    return str(raw)


def fmt_bps(b: int | None) -> str:
    return f"{b / 1e9:.1f} Gb/s" if b else "?"


def _attr(attrs: dict | None, aid: int) -> dict | None:
    """An attribute from a snapshot (int keys) or from the database (JSONB, str keys)."""
    if not attrs:
        return None
    return attrs.get(aid) or attrs.get(str(aid))


def _name_ok(a: dict, names) -> bool:
    return names is None or str(a.get("name")) in names


def _failing(a: dict | None) -> bool:
    """The normalized value reached the vendor threshold (smartctl: FAILING_NOW)."""
    if not a:
        return False
    th, v = a.get("thresh"), a.get("value")
    return bool(th) and v is not None and v <= th or a.get("when_failed") == "now"


def compare(prev: dict | None, s: DiskSnapshot, th: Thresholds) -> tuple[list[Event], dict]:
    """prev is the disks row from the database (None = first time seen). Returns the events and the state
    flags (currently only overheat) to store with the disk."""
    ev: list[Event] = []
    flags = {"overheat": bool(prev and prev.get("overheat"))}
    if s.standby:
        return ev, flags                       # sleeping disk: no data, nothing to compare
    name = ident(s)

    if prev is not None:
        for f in GROWTH_FIELDS:
            old, new = prev.get(f), getattr(s, f)
            if old is None or new is None or new <= old:
                continue
            sev = "critical" if f in CRITICAL_FIELDS else "warning"
            ev.append(Event("attr_growth", sev, f"{name}: {t('growth_' + f)} {old} → {new}{delta(old, new)}",
                            {"field": f, "old": old, "new": new}, todo(FIELD_TODO.get(f, "todo_watch"))))
        old_attrs = prev.get("attrs") or {}
        for aid, (sev, names) in ATTR_GROWTH.items():
            a, p = s.attrs.get(aid), _attr(old_attrs, aid)
            if not a or not p or not _name_ok(a, names):
                continue
            old, new = p.get("raw"), a.get("raw")
            if old is None or new is None or new <= old:
                continue
            # Seagate packs three counters into the raw value of 188: the difference of the packed number means nothing
            dd = "" if aid == 188 and max(old, new) > 0xFFFF else delta(old, new)
            ev.append(Event("attr_growth", sev,
                            f"{name}: {t(f'attr_{aid}')} {fmt_raw(aid, old)} → {fmt_raw(aid, new)}{dd} — {t(f'hint_{aid}')}",
                            {"attr": aid, "old": old, "new": new}, todo(ATTR_TODO.get(aid, "todo_watch"))))
        for aid, names in ATTR_SHRINK.items():
            a, p = s.attrs.get(aid), _attr(old_attrs, aid)
            if not a or not p or not _name_ok(a, names):
                continue
            old, new = p.get("raw"), a.get("raw")
            if old is not None and new is not None and new < old:
                ev.append(Event("ssd_spare_used", "warning", t("ev_ssd_spare_used", name=name, what=t(f"attr_{aid}"),
                                                                old=old, new=new, delta=delta(old, new)),
                                {"attr": aid, "old": old, "new": new}, todo("todo_ssd")))
        for aid, a in sorted(s.attrs.items()):
            p = _attr(old_attrs, aid)
            if a.get("when_failed") == "past" and not (p and p.get("when_failed") in ("past", "now")) and not _failing(a):
                ev.append(Event("attr_failed_past", "warning",
                                t("ev_attr_failed_past", name=name, aid=aid, attr=a.get("name")), {"attr": aid},
                                todo("todo_watch")))

        ob, nb = prev.get("interface_speed_bps"), s.interface_speed_bps
        if ob and nb and nb < ob:
            ev.append(Event("link_speed_drop", "warning", t("ev_link_speed_drop", name=name, old=fmt_bps(ob), new=fmt_bps(nb)),
                            {"old": ob, "new": nb}, todo("todo_cable")))
        elif ob and nb and nb > ob:
            ev.append(Event("link_speed_restored", "info", t("ev_link_speed_restored", name=name, new=fmt_bps(nb)),
                            {"old": ob, "new": nb}))

        for f, sev in NVME_GROWTH.items():
            old, new = prev.get(f), getattr(s, f)
            if old is not None and new is not None and new > old:
                ev.append(Event("attr_growth", sev,
                                f"{name}: {t('growth_' + f)} {old} → {new}{delta(old, new)} — {t('hint_' + f)}",
                                {"field": f, "old": old, "new": new}, todo(FIELD_TODO.get(f, ""))))

        if prev.get("smart_passed") is not False and s.smart_passed is False:
            ev.append(Event("health_failed", "critical", t("ev_health_failed", name=name), todo=todo("todo_replace")))
        cw_old, cw = prev.get("nvme_critical_warning") or 0, s.nvme_critical_warning or 0
        if cw and cw != cw_old:
            bits = ", ".join(t(f"cw_{b:02x}") for b in NVME_CW_BITS if cw & b) or t("cw_unknown")
            ev.append(Event("nvme_critical_warning", "critical", t("ev_nvme_critical_warning", name=name, cw=cw, bits=bits),
                            {"old": cw_old, "new": cw}, todo("todo_replace")))
        old_u, new_u = prev.get("percentage_used"), s.percentage_used
        if old_u is not None and new_u is not None:
            for step in WEAR_STEPS:
                if old_u < step <= new_u:
                    ev.append(Event("ssd_wear", "warning", t("ev_ssd_wear", name=name, pct=new_u), {"step": step},
                                    todo("todo_ssd")))
    elif s.smart_passed is False:
        ev.append(Event("health_failed", "critical", t("ev_health_failed", name=name), todo=todo("todo_replace")))

    # A normalized value reached the vendor threshold (also for a new disk): reported once,
    # until the attribute is above the threshold again.
    old_attrs = (prev or {}).get("attrs") or {}
    for aid, a in sorted(s.attrs.items()):
        if aid in TEMP_ATTRS:
            continue
        if _failing(a) and not (prev is not None and _failing(_attr(old_attrs, aid))):
            ev.append(Event("attr_failing", "critical",
                            t("ev_attr_failing", name=name, aid=aid, attr=a.get("name"), value=a.get("value"),
                              thresh=a.get("thresh")), {"attr": aid, "value": a.get("value"), "thresh": a.get("thresh")},
                            todo("todo_replace")))

    if (s.nvme_available_spare is not None and s.nvme_spare_threshold
            and s.nvme_available_spare < s.nvme_spare_threshold
            and not (prev and prev.get("nvme_available_spare") is not None
                     and prev["nvme_available_spare"] < s.nvme_spare_threshold)):
        ev.append(Event("nvme_spare_low", "critical",
                        t("ev_nvme_spare_low", name=name, spare=s.nvme_available_spare,
                          threshold=s.nvme_spare_threshold), todo=todo("todo_replace")))

    temp = s.temperature
    if temp is not None:
        if not flags["overheat"] and temp >= th.overheat_c:
            flags["overheat"] = True
            ev.append(Event("overheat", "warning", t("ev_overheat", name=name, temp=temp, limit=th.overheat_c),
                            {"temp": temp}, todo("todo_cool")))
        elif flags["overheat"] and temp <= th.overheat_clear_c:
            flags["overheat"] = False
            ev.append(Event("overheat_clear", "info", t("ev_overheat_clear", name=name, temp=temp), {"temp": temp}))
    return ev, flags


def selftest_problem(entry) -> bool:
    """The self-test log entry reports a disk error (not an aborted test)."""
    return entry is not None and entry.passed is False
