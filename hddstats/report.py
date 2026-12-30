"""EN: Validate and parse an agent report (body of POST /api/v1/report).

   Format (v1), JSON, usually gzip (Content-Encoding: gzip):
   {
     "v": 1, "id": "<uuid4>", "host": "desktop-1", "agent": "1.0.0",
     "kind": "tick" | "smartd",
     "collected_at": 1766400000.0,                          # unix time of collection on the PC
     "boot": {"id": "<uuid>", "booted_at": <unix>, "uptime_s": 600, "new": true, "info": {...}},
     "disks": [{"dev": "sda", "smartctl": {...smartctl -x JSON...}}],   # for tick: every disk of the PC
     "events": [{"type": "selftest_started" | "selftest_done" | "smartd" | "kernel_io", ...}]
   }
RU: Проверка и разбор отчёта агента (тело POST /api/v1/report).

   Формат (v1), JSON, обычно gzip (Content-Encoding: gzip):
   {
     "v": 1, "id": "<uuid4>", "host": "desktop-1", "agent": "1.0.0",
     "kind": "tick" | "smartd",
     "collected_at": 1766400000.0,                          # время сбора на ПК, unix
     "boot": {"id": "<uuid>", "booted_at": <unix>, "uptime_s": 600, "new": true, "info": {...}},
     "disks": [{"dev": "sda", "smartctl": {...JSON от smartctl -x...}}],   # для tick: все диски ПК
     "events": [{"type": "selftest_started" | "selftest_done" | "smartd" | "kernel_io", ...}]
   }
"""
from __future__ import annotations

import json
import re
import uuid
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

MAX_BODY = 2 << 20          # compressed body, bytes · сжатое тело, байты
MAX_JSON = 24 << 20         # after decompression (gzip bomb guard) · после распаковки (защита от gzip-бомбы)
MAX_DISKS = 64
MAX_EVENTS = 16
MAX_AGE = timedelta(days=45)        # the PC spool never keeps reports longer · очередь на ПК не хранит отчёты дольше
MAX_AHEAD = timedelta(minutes=15)   # PC clocks may run a little fast · часы ПК могут немного спешить

KINDS = ("tick", "smartd")
EVENT_TYPES = ("selftest_started", "selftest_done", "smartd", "kernel_io")
DEV_RE = re.compile(r"^[a-z][a-z0-9]{1,15}$")
INFO_KEYS = ("hostname", "os", "kernel", "cpu", "cpu_cores", "mem_bytes", "board", "bios", "bios_date",
             "smartctl", "python", "agent")


class BadReport(Exception):
    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code, self.reason = code, reason


@dataclass(slots=True)
class Report:
    uid: str
    host: str
    agent: str
    kind: str
    collected_at: datetime
    size: int
    boot_id: str | None = None
    booted_at: datetime | None = None
    uptime_s: int | None = None
    boot_new: bool = False
    boot_info: dict = field(default_factory=dict)
    disks: list[tuple[str, dict]] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)


def decode_body(body: bytes, encoding: str | None) -> dict:
    if len(body) > MAX_BODY:
        raise BadReport(413, "body too large")
    enc = (encoding or "").strip().lower()
    if enc == "gzip":
        # EN: decompress at most MAX_JSON + 1 bytes: a small body must not expand into gigabytes in memory
        # RU: распаковать не больше MAX_JSON + 1 байт: маленькое тело не должно развернуться в гигабайты памяти
        d = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
        try:
            raw = d.decompress(body, MAX_JSON + 1)
        except zlib.error:
            raise BadReport(400, "broken gzip") from None
        if len(raw) > MAX_JSON or d.unconsumed_tail:
            raise BadReport(413, "too large after decompression")
    elif enc in ("", "identity"):
        raw = body
    else:
        raise BadReport(415, "unknown Content-Encoding")
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise BadReport(400, "not JSON") from None
    if not isinstance(data, dict):
        raise BadReport(400, "expected a JSON object")
    return data


def _ts(v, now: datetime, what: str) -> datetime:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise BadReport(400, f"{what}: expected unix time")
    t = datetime.fromtimestamp(float(v), tz=timezone.utc)
    if t < now - MAX_AGE or t > now + MAX_AHEAD:
        raise BadReport(422, f"{what}: time outside the allowed window")
    return t


def _s(v, n: int = 200) -> str:
    return str(v)[:n] if v is not None else ""


def parse_report(data: dict, now: datetime, size: int) -> Report:
    if data.get("v") != 1:
        raise BadReport(400, "unknown format version")
    try:
        uid = str(uuid.UUID(str(data.get("id"))))
    except ValueError:
        raise BadReport(400, "id: expected a UUID") from None
    host = data.get("host")
    if not isinstance(host, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", host):
        raise BadReport(400, "host: invalid name")
    kind = data.get("kind")
    if kind not in KINDS:
        raise BadReport(400, "kind: unknown report kind")
    rep = Report(uid=uid, host=host, agent=_s(data.get("agent"), 32), kind=kind,
                 collected_at=_ts(data.get("collected_at"), now, "collected_at"), size=size)

    boot = data.get("boot")
    if isinstance(boot, dict) and boot.get("id"):
        try:
            rep.boot_id = str(uuid.UUID(str(boot["id"])))
        except ValueError:
            raise BadReport(400, "boot.id: expected a UUID") from None
        if boot.get("booted_at") is not None:
            # EN: boot time can be older than the spool window by any amount: check the type only
            # RU: время включения может быть старше окна очереди на сколько угодно: проверяем только тип
            bv = boot["booted_at"]
            if isinstance(bv, bool) or not isinstance(bv, (int, float)):
                raise BadReport(400, "boot.booted_at: expected unix time")
            rep.booted_at = datetime.fromtimestamp(float(bv), tz=timezone.utc)
        u = boot.get("uptime_s")
        rep.uptime_s = int(u) if isinstance(u, (int, float)) and not isinstance(u, bool) and u >= 0 else None
        rep.boot_new = boot.get("new") is True
        info = boot.get("info")
        if isinstance(info, dict):
            rep.boot_info = {k: (info[k] if isinstance(info[k], (int, float)) and not isinstance(info[k], bool)
                                 else _s(info[k])) for k in INFO_KEYS if info.get(k) is not None}

    disks = data.get("disks") or []
    if not isinstance(disks, list) or len(disks) > MAX_DISKS:
        raise BadReport(400, f"disks: expected a list (at most {MAX_DISKS})")
    seen = set()
    for d in disks:
        if not isinstance(d, dict) or not isinstance(d.get("smartctl"), dict):
            raise BadReport(400, "disks[]: dev and a smartctl object are required")
        dev = d.get("dev")
        if not isinstance(dev, str) or not DEV_RE.match(dev) or dev in seen:
            raise BadReport(400, "disks[].dev: invalid or duplicate device name")
        seen.add(dev)
        rep.disks.append((dev, d["smartctl"]))

    events = data.get("events") or []
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise BadReport(400, f"events: expected a list (at most {MAX_EVENTS})")
    for e in events:
        if not isinstance(e, dict) or e.get("type") not in EVENT_TYPES:
            raise BadReport(400, "events[].type: unknown type")
        rep.events.append(e)
    if kind == "smartd" and not any(e["type"] == "smartd" for e in rep.events):
        raise BadReport(400, "smartd report without a smartd event")
    return rep
