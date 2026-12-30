"""Telegram message texts (HTML).

A disk row looks like "sda WD10EZEX-00WN4A0   1T 29° 4.4k h"; the footer is italic
"desktop-hdd-stats 1.4.0 · host · tag · HH:MM" (service and version first). The first line of an alert names the PC,
a "👉 what to do" line comes before the footer. Words come from texts.py in the configured language.
"""
from __future__ import annotations

import html
import socket
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import __version__, texts
from .analyze import Event, short_model
from .texts import t

SERVICE = "desktop-hdd-stats"
SIGN = f"{SERVICE} {__version__}"           # the footer, and the service name for the alert gateway
# what to do about a smartd event (SMARTD_FAILTYPE): texts key; an unknown type -> "todo_smartd"
SMARTD_TODO = {"Health": "todo_replace", "FailedHealthCheck": "todo_replace", "CurrentPendingSector": "todo_copy",
               "OfflineUncorrectableSector": "todo_copy", "SelfTest": "todo_copy", "ErrorCount": "todo_xerror",
               "Usage": "todo_watch", "Temperature": "todo_cool"}
LATE_AFTER = timedelta(minutes=15)
ROW_COUNTERS = ("realloc", "pending", "offline_unc", "nvme_media_errors")


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def kind_word(kind: str) -> str:
    key = f"kind_{kind}"
    return t(key) if texts.has(key) else kind


class Renderer:
    def __init__(self, tz: str = "UTC"):
        self.tz = ZoneInfo(tz)

    # --- time ------------------------------------------------------------------------------------------------
    def local(self, when: datetime) -> datetime:
        return when.astimezone(self.tz)

    def hm(self, when: datetime) -> str:
        return self.local(when).strftime("%H:%M")

    def day_hm(self, when: datetime) -> str:
        when = self.local(when)
        return f"{texts.weekday(when.weekday())} {when:%d.%m %H:%M}"

    def till(self, a: datetime, b: datetime) -> str:
        """End of an interval: time only if on the same day, otherwise weekday, date and time."""
        return self.hm(b) if self.local(a).date() == self.local(b).date() else self.day_hm(b)

    def foot(self, host: str, tag: str, when: datetime) -> str:
        return f"<i>{esc(SIGN)} · {esc(host)} · {esc(tag)} · {self.hm(when)}</i>"

    @staticmethod
    def online(host: str) -> str:
        """The line above the footer of self-test messages: the PC is up and reporting."""
        return t("pc_online", host=esc(host)) + "\n"

    @staticmethod
    def todo(items) -> str:
        """The "👉 what to do" line from the hints of the events (each hint once, at most three); none -> ""."""
        out: list[str] = []
        for x in items:
            if x and x not in out:
                out.append(x)
        return ("👉 " + esc("; ".join(out[:3])) + "\n") if out else ""

    def late(self, collected: datetime, now: datetime) -> str:
        if now - collected < LATE_AFTER:
            return ""
        return t("late", when=self.day_hm(collected)) + "\n"

    # --- disk row ----------------------------------------------------------------------------------------------
    @staticmethod
    def size(b: int | None) -> str:
        """Capacity as printed on the box (SI, whole number): 1T, 4T, 512G, 320G."""
        if not b:
            return "?"
        for unit, mul in (("P", 10**15), ("T", 10**12), ("G", 10**9), ("M", 10**6)):
            if b >= mul:
                return f"{int(b / mul + 0.5)}{unit}"
        return f"{b}B"

    @classmethod
    def row(cls, d: dict) -> str:
        """d is a disks row (device, model, size_bytes, temperature, power_on_hours, realloc, ...)."""
        extra = ""
        for f in ROW_COUNTERS:
            if (d.get(f) or 0) > 0:
                extra += f" {t('row_' + f)}{d[f]}"
        if d.get("standby"):
            extra += " 💤"
        temp = d.get("temperature")
        h = d.get("power_on_hours")
        unit = t("hours_unit")
        hours = f"{h // 1000}.{(h % 1000) // 100}k {unit}" if h is not None else f"? {unit}"
        return (f"{str(d.get('device') or '?'):<3} {short_model(d.get('model')):<16} {cls.size(d.get('size_bytes')):>4} "
                f"{(str(temp) if temp is not None else '?'):>2}° {hours}{extra}")

    @staticmethod
    def row_has_problem(d: dict) -> bool:
        return any((d.get(f) or 0) > 0 for f in ROW_COUNTERS)

    # --- messages ----------------------------------------------------------------------------------------------
    def selftest_started(self, host: str, kind: str, started: datetime, minutes: int, report_in: int,
                         disks: list[str], skipped: list[tuple[str, str]], now: datetime) -> str:
        end = started + timedelta(minutes=minutes)
        rep = started + timedelta(minutes=report_in)
        lines = [t("selftest_running", kind=kind_word(kind)),
                 t("selftest_times", start=self.hm(started), end=self.till(started, end),
                   report=self.till(started, rep)),
                 esc(" ".join(disks)) if disks else t("selftest_no_disks")]
        for dev, why in skipped:
            lines.append(f"⏭ {esc(dev)} — {esc(texts.reason(why))}")
        return self.late(started, now) + "\n".join(lines) + "\n" + self.online(host) + self.foot(host, f"{kind}-run", now)

    def selftest_done(self, host: str, kind: str, rows: list[tuple[str, str, str | None]], collected: datetime,
                      now: datetime, next_at: datetime | None = None) -> str:
        """rows: (icon ✅/⚠️/❌/⏳/❓/➖, disk row, note or None). next_at: the next self-test (sent by agents 1.4.0+)."""
        total = sum(1 for icon, _, _ in rows if icon != "➖")
        bad = sum(1 for icon, _, _ in rows if icon not in ("✅", "➖"))
        if bad == 0:
            head = t("selftest_ok", kind=kind_word(kind), total=total) + f" · {esc(host)}"
        else:
            head = t("selftest_issues", kind=kind_word(kind), bad=bad, total=total) + f" · {esc(host)}"
        body = []
        for icon, text, note in rows:
            body.append(f"{icon} {esc(text)}")
            if note:
                body.append(f"   └ {esc(note)}")
        tail = self.todo([t("todo_copy") if icon == "❌" else t("todo_watch") if icon == "⚠️" else ""
                          for icon, _, _ in rows])
        if next_at:
            tail += t("selftest_next", when=self.day_hm(next_at)) + "\n"
        return (self.late(collected, now) + head + "\n<pre>" + "\n".join(body) + "</pre>\n" + tail
                + self.online(host) + self.foot(host, f"{kind}-report", now))

    def problems(self, host: str, events: list[Event], collected: datetime, now: datetime) -> str:
        crit = any(e.severity == "critical" for e in events)
        head = t("problems_critical") if crit else t("problems_warning")
        lines = [("🔴 " if e.severity == "critical" else "🟡 ") + esc(e.message) for e in events]
        return (self.late(collected, now) + head + f" · {esc(host)}\n" + "\n".join(lines) + "\n"
                + self.todo(e.todo for e in events) + self.foot(host, "smart-alert", now))

    def disk_changes(self, host: str, events: list[Event], collected: datetime, now: datetime) -> str:
        """New, missing or moved disk."""
        lines = [esc(e.message) for e in events]
        todo = self.todo(t("todo_cable_power") if e.kind == "disk_missing" else "" for e in events)
        return (self.late(collected, now) + t("disk_changes") + f" · {esc(host)}\n" + "\n".join(lines) + "\n"
                + todo + self.foot(host, "disks", now))

    def smartd(self, host: str, device: str, failtype: str, message: str, collected: datetime, now: datetime) -> str:
        key = SMARTD_TODO.get(failtype)
        todo = t(key) if key else t("todo_smartd", dev=device.split()[0] if device.strip() else "?")
        return (self.late(collected, now) + f"🚨 <b>smartd: {esc(device)}</b> ({esc(failtype)}) · {esc(host)}\n"
                + esc(message.strip()[:900]) + "\n" + self.todo([todo]) + self.foot(host, "smartd", now))

    def kernel_errors(self, host: str, total: int, by_dev: dict[str, int], sample: list[str],
                      collected: datetime, now: datetime, quiet: timedelta | None = None) -> str:
        """quiet: no second kernel message for this PC within this time (said in the message)."""
        devs = ", ".join(f"{esc(k)} ×{v}" for k, v in sorted(by_dev.items(), key=lambda kv: -kv[1])[:8])
        lines = [t("kernel_errors", total=total) + f" · {esc(host)}"]
        if devs:
            lines.append(devs)
        if sample:
            lines.append("<pre>" + "\n".join(esc(s[:160]) for s in sample[:5]) + "</pre>")
        todo = t("todo_cable_power") + "; " + t("todo_kernel_log")
        if quiet:
            todo += " " + t("kernel_quiet", min=int(quiet.total_seconds() // 60))
        return (self.late(collected, now) + "\n".join(lines) + "\n" + "👉 " + esc(todo) + "\n"
                + self.foot(host, "kernel-io", now))

    def new_host(self, host: str, info: dict, rows: list[str], now: datetime) -> str:
        bits = [info.get(k) for k in ("os", "board", "cpu") if info.get(k)]
        txt = t("new_host", service=SERVICE, disks=len(rows)) + ("\n" + esc(" · ".join(bits)) if bits else "")
        if rows:
            txt += "\n<pre>" + "\n".join(esc(r) for r in rows) + "</pre>"
        return txt + "\n" + self.foot(host, "new-host", now)

    def test_message(self, now: datetime, host: str | None = None) -> str:
        """Footer host is the server's own hostname (inside a container: the container hostname)."""
        return t("test_message", service=SERVICE) + "\n" + self.foot(host or socket.gethostname(), "send-test", now)
