"""EN: PostgreSQL: schema, ingest of one report in one transaction, Telegram outbox, /metrics data, retention.

   A report is stored completely or not at all (one transaction): the report, the PC boot, disk state, time
   series, self-test log, events and Telegram messages. Delivering the same report again (report_uid) changes nothing.
RU: PostgreSQL: схема, приём одного отчёта в одной транзакции, очередь Telegram, данные для /metrics, очистка.

   Отчёт сохраняется целиком или не сохраняется вовсе (одна транзакция): сам отчёт, включение ПК, состояние дисков, ряды
   значений, журнал самотестов, события и сообщения Telegram. Повторная доставка того же отчёта (report_uid) ничего не меняет.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from importlib import resources

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .analyze import Event, Thresholds, compare, label, short_model
from .render import Renderer
from .report import Report
from .smart import HISTORY_ATTRS, DiskSnapshot, parse
from .texts import t

log = logging.getLogger("hddstats")

# EN: Read-only role for Grafana (GRAFANA_ROLE). It is created outside the service; if it exists, every start
#   grants it SELECT. From hosts only the public columns: never token_sha256.
# RU: Роль только для чтения для Grafana (GRAFANA_ROLE). Создаётся вне сервиса; если она есть, каждый старт
#   даёт ей SELECT. Из hosts только открытые столбцы: никогда не token_sha256.
GRAFANA_TABLES = ("reports", "boots", "disks", "disk_samples", "attr_history", "selftests", "selftest_runs",
                  "events", "notifications", "raw_snapshots")
HOST_PUBLIC_COLS = ("id", "name", "enabled", "created_at", "last_seen_at", "last_report_at", "agent_version", "info")

IDENT_FIELDS = ("model", "family", "serial", "firmware", "wwn", "protocol", "size_bytes", "rotation_rate",
                "form_factor")
STATE_FIELDS = ("exit_status", "smart_passed", "temperature", "power_on_hours", "power_cycles", "realloc", "pending",
                "offline_unc", "reported_unc", "crc", "load_cycles", "start_stops", "spin_retry", "cmd_timeout",
                "ata_errors", "interface_speed", "interface_speed_bps", "interface_speed_max_bps", "percentage_used",
                "nvme_available_spare", "nvme_spare_threshold", "nvme_media_errors", "nvme_critical_warning",
                "nvme_unsafe_shutdowns", "nvme_err_log_entries", "data_read_bytes", "data_written_bytes",
                "selftest_running", "selftest_remaining", "short_minutes", "extended_minutes")
DISK_CHANGE_KINDS = ("new_disk", "disk_missing", "disk_back", "disk_moved")
SMARTD_CRITICAL = ("Health", "FailedHealthCheck", "CurrentPendingSector", "OfflineUncorrectableSector")
# EN: a bot cannot delete messages older than 48 h
# RU: бот не может удалять сообщения старше 48 ч
TG_DELETE_WINDOW = timedelta(hours=47)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


@dataclass(slots=True)
class IngestResult:
    duplicate: bool = False
    disks: int = 0
    events: int = 0
    notifications: int = 0


@dataclass(slots=True)
class _Ctx:
    c: psycopg.Connection
    host: dict
    report_id: int
    rep: Report
    now: datetime
    events: list[tuple[Event, int | None]] = field(default_factory=list)   # (event, disk_id) · (событие, disk_id)
    notes: list[tuple[str, str | None, str]] = field(default_factory=list)  # (kind, grp, text) · (вид, группа, текст)


class Store:
    def __init__(self, conninfo: str, renderer: Renderer, th: Thresholds,
                 kernel_notify_every: timedelta = timedelta(hours=1), grafana_role: str = "hddstats_grafana"):
        self.conninfo = conninfo
        self.r = renderer
        self.th = th
        self.kernel_notify_every = kernel_notify_every
        self.grafana_role = grafana_role

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(self.conninfo, row_factory=dict_row, connect_timeout=5,
                               application_name="desktop-hdd-stats")

    # --- schema · схема ---
    def migrate(self) -> None:
        ddl = resources.files("hddstats").joinpath("schema.sql").read_text(encoding="utf-8")
        with self.connect() as c:
            c.execute(ddl)
            if self.grafana_role and c.execute("SELECT 1 FROM pg_roles WHERE rolname = %s",
                                               (self.grafana_role,)).fetchone():
                role = sql.Identifier(self.grafana_role)
                for tbl in GRAFANA_TABLES:
                    c.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(sql.Identifier(tbl), role))
                c.execute(sql.SQL("GRANT SELECT ({}) ON hosts TO {}").format(
                    sql.SQL(", ").join(map(sql.Identifier, HOST_PUBLIC_COLS)), role))

    def ping(self) -> bool:
        try:
            with self.connect() as c:
                c.execute("SELECT 1")
            return True
        except psycopg.Error as e:
            log.warning("database unavailable: %s", type(e).__name__)
            return False

    # --- PCs (agents) · ПК (агенты) ---
    def host_by_token(self, token: str) -> dict | None:
        with self.connect() as c:
            return c.execute("SELECT * FROM hosts WHERE token_sha256 = %s AND enabled", (token_hash(token),)).fetchone()

    def host_add(self, name: str) -> str:
        tok = new_token()
        with self.connect() as c:
            c.execute("INSERT INTO hosts (name, token_sha256) VALUES (%s, %s)", (name, token_hash(tok)))
        return tok

    def host_rotate(self, name: str) -> str | None:
        tok = new_token()
        with self.connect() as c:
            r = c.execute("UPDATE hosts SET token_sha256 = %s WHERE name = %s RETURNING id", (token_hash(tok), name))
            return tok if r.fetchone() else None

    def host_enable(self, name: str, enabled: bool) -> bool:
        with self.connect() as c:
            return c.execute("UPDATE hosts SET enabled = %s WHERE name = %s RETURNING id",
                             (enabled, name)).fetchone() is not None

    def host_list(self) -> list[dict]:
        with self.connect() as c:
            return c.execute("SELECT name, enabled, created_at, last_seen_at, agent_version, "
                             "(SELECT count(*) FROM disks d WHERE d.host_id = hosts.id) AS disks "
                             "FROM hosts ORDER BY name").fetchall()

    # --- report ingest · приём отчёта ---
    def ingest(self, host: dict, rep: Report, now: datetime) -> IngestResult:
        snaps: list[tuple[DiskSnapshot, dict]] = []
        for dev, j in rep.disks:
            try:
                snaps.append((parse(dev, j), j))
            # EN: broken JSON of one disk must not drop the whole report
            # RU: испорченный JSON одного диска не должен ронять весь отчёт
            except Exception as e:
                log.warning("%s: could not parse SMART of %s: %s", rep.host, dev, type(e).__name__)
        with self.connect() as c, c.transaction():
            row = c.execute(
                "INSERT INTO reports (host_id, report_uid, kind, collected_at, received_at, boot_id, disks, size_bytes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (report_uid) DO NOTHING RETURNING id",
                (host["id"], rep.uid, rep.kind, rep.collected_at, now, rep.boot_id, len(snaps), rep.size)).fetchone()
            if row is None:
                return IngestResult(duplicate=True)
            host = c.execute("SELECT * FROM hosts WHERE id = %s FOR UPDATE", (host["id"],)).fetchone()
            first_report = host["last_seen_at"] is None
            ctx = _Ctx(c, host, row["id"], rep, now)
            c.execute(
                "UPDATE hosts SET last_seen_at = %s, last_report_at = GREATEST(COALESCE(last_report_at, %s), %s), "
                "agent_version = %s, info = CASE WHEN %s THEN %s ELSE info END WHERE id = %s",
                (now, rep.collected_at, rep.collected_at, rep.agent or None, bool(rep.boot_info),
                 Jsonb(rep.boot_info), host["id"]))
            if rep.boot_id:
                booted = rep.booted_at or rep.collected_at
                c.execute(
                    "INSERT INTO boots (host_id, boot_id, booted_at, first_report_at, last_report_at, reports, info) "
                    "VALUES (%s, %s, %s, %s, %s, 1, %s) ON CONFLICT (host_id, boot_id) DO UPDATE SET "
                    "first_report_at = LEAST(boots.first_report_at, EXCLUDED.first_report_at), "
                    "last_report_at = GREATEST(boots.last_report_at, EXCLUDED.last_report_at), "
                    "reports = boots.reports + 1, "
                    "info = CASE WHEN EXCLUDED.info = '{}'::jsonb THEN boots.info ELSE EXCLUDED.info END",
                    (host["id"], rep.boot_id, booted, rep.collected_at, rep.collected_at, Jsonb(rep.boot_info)))

            has_done = any(e.get("type") == "selftest_done" for e in rep.events)
            by_dev: dict[str, dict] = {}
            for s, j in snaps:
                drow = self._disk(ctx, s, j, keep_raw=rep.boot_new or has_done, first_report=first_report)
                by_dev[s.dev] = drow
            if rep.kind == "tick" and snaps:
                self._missing(ctx, [d["id"] for d in by_dev.values()])
            for e in rep.events:
                self._agent_event(ctx, e, by_dev)

            # EN: disk events -> messages: changes of the disk set in one message, problems in another
            # RU: события дисков -> сообщения: изменения состава дисков в одном сообщении, проблемы в другом
            if first_report and rep.kind == "tick":
                rows = [self.r.row(d) for d in sorted(by_dev.values(), key=lambda d: d["device"] or "")]
                ctx.notes.append(("new_host", None, self.r.new_host(rep.host, rep.boot_info, rows, now)))
            else:
                changes = [e for e, _ in ctx.events if e.kind in DISK_CHANGE_KINDS]
                if changes:
                    ctx.notes.append(("disk_changes", None, self.r.disk_changes(rep.host, changes, rep.collected_at, now)))
            probs = [e for e, _ in ctx.events if e.severity in ("warning", "critical")
                     and e.kind not in DISK_CHANGE_KINDS and e.kind not in ("smartd", "kernel_io", "selftest_done")]
            if probs:
                ctx.notes.append(("problems", None, self.r.problems(rep.host, probs, rep.collected_at, now)))

            for ev, disk_id in ctx.events:
                c.execute("INSERT INTO events (ts, host_id, disk_id, kind, severity, message, details) "
                          "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                          (rep.collected_at, host["id"], disk_id, ev.kind, ev.severity, ev.message, Jsonb(ev.details)))
            for kind, grp, text in ctx.notes:
                c.execute("INSERT INTO notifications (created_at, host_id, kind, grp, text, next_try_at) "
                          "VALUES (%s, %s, %s, %s, %s, %s)", (now, host["id"], kind, grp, text, now))
            return IngestResult(disks=len(snaps), events=len(ctx.events), notifications=len(ctx.notes))

    def _disk(self, ctx: _Ctx, s: DiskSnapshot, j: dict, keep_raw: bool, first_report: bool) -> dict:
        c, host, rep = ctx.c, ctx.host, ctx.rep
        # EN: no serial number: bind to the PC and the device name
        # RU: нет серийного номера: привязка к ПК и имени устройства
        key = s.key or f"{host['name']}|{s.dev}"
        prev = c.execute("SELECT * FROM disks WHERE disk_key = %s FOR UPDATE", (key,)).fetchone()
        stale = bool(prev and prev["last_data_at"] and rep.collected_at < prev["last_data_at"])
        events: list[Event] = []
        flags = {"overheat": bool(prev and prev["overheat"])}
        if not stale:
            events, flags = compare(prev, s, self.th)

        if prev is None:
            if not first_report:
                events.append(Event("new_disk", "info", t("ev_new_disk", label=label(s), size=self.r.size(s.size_bytes),
                                                          serial=s.serial or t("ev_no_serial"))))
        else:
            if prev["host_id"] is not None and prev["host_id"] != host["id"]:
                old = c.execute("SELECT name FROM hosts WHERE id = %s", (prev["host_id"],)).fetchone()
                events.append(Event("disk_moved", "info", t("ev_disk_moved", old=old["name"] if old else "?",
                                                            label=label(s), serial=s.serial or "?")))
            elif prev["missing_count"] >= 2:
                events.append(Event("disk_back", "info", t("ev_disk_back", label=label(s))))

        vals: dict[str, object] = {"host_id": host["id"], "device": s.dev, "missing_count": 0, "missing_since": None}
        for f in IDENT_FIELDS:
            v = getattr(s, f)
            if v is not None:
                vals[f] = v
        if not stale:
            vals["standby"] = s.standby
            if not s.standby:
                for f in STATE_FIELDS:
                    vals[f] = getattr(s, f)
                vals["overheat"] = flags["overheat"]
                vals["last_data_at"] = rep.collected_at
                vals["attrs"] = Jsonb({str(k): v for k, v in s.attrs.items()})
                vals["raw"] = Jsonb(j)
                # EN: an empty log (or one dropped by the agent) clears the previous result
                # RU: пустой журнал (или вырезанный агентом) сбрасывает прошлый итог
                last = s.selftests[0] if s.selftests else None
                vals.update(last_selftest_type=last and last.test_type, last_selftest_status=last and last.status,
                            last_selftest_passed=last and last.passed, last_selftest_hours=last and last.lifetime_hours)

        if prev is None:
            cols = ["disk_key", "last_seen_at", *vals.keys()]
            row = c.execute(sql.SQL("INSERT INTO disks ({}) VALUES ({}) RETURNING *").format(
                sql.SQL(", ").join(map(sql.Identifier, cols)), sql.SQL(", ").join([sql.Placeholder()] * len(cols))),
                [key, rep.collected_at, *vals.values()]).fetchone()
        else:
            sets = [sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder()) for k in vals]
            sets.append(sql.SQL("last_seen_at = GREATEST(COALESCE(last_seen_at, {}), {})").format(
                sql.Placeholder(), sql.Placeholder()))
            row = c.execute(sql.SQL("UPDATE disks SET {} WHERE id = {} RETURNING *").format(
                sql.SQL(", ").join(sets), sql.Placeholder()),
                [*vals.values(), rep.collected_at, rep.collected_at, prev["id"]]).fetchone()
        did = row["id"]

        if not s.standby:
            c.execute("INSERT INTO disk_samples (disk_id, ts, host_id, temperature, power_on_hours, realloc, pending, "
                      "offline_unc, crc, ata_errors, data_written_bytes, percentage_used) "
                      "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                      (did, rep.collected_at, host["id"], s.temperature, s.power_on_hours, s.realloc, s.pending,
                       s.offline_unc, s.crc, s.ata_errors, s.data_written_bytes, s.percentage_used))
            old_attrs = (prev or {}).get("attrs") or {}
            for aid in sorted(HISTORY_ATTRS & s.attrs.keys()):
                a, p = s.attrs[aid], old_attrs.get(str(aid))
                if p is None or p.get("raw") != a["raw"] or p.get("value") != a["value"]:
                    c.execute("INSERT INTO attr_history (disk_id, ts, attr_id, name, value, worst, thresh, raw) "
                              "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                              (did, rep.collected_at, aid, a["name"], a["value"], a["worst"], a["thresh"], a["raw"]))
            for st in s.selftests:
                c.execute("INSERT INTO selftests (disk_id, host_id, test_type, status, passed, lifetime_hours, "
                          "lba_first_error, first_seen_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                          "ON CONFLICT (disk_id, test_type, status, lifetime_hours) DO NOTHING",
                          (did, host["id"], st.test_type, st.status, st.passed,
                           st.lifetime_hours if st.lifetime_hours is not None else -1, st.lba_first_error, ctx.now))
            if keep_raw or any(e.severity != "info" for e in events):
                c.execute("INSERT INTO raw_snapshots (report_id, disk_id, ts, raw) VALUES (%s, %s, %s, %s) "
                          "ON CONFLICT DO NOTHING", (ctx.report_id, did, rep.collected_at, Jsonb(j)))
        ctx.events.extend((e, did) for e in events)
        return row

    def _missing(self, ctx: _Ctx, present: list[int]) -> None:
        """EN: Disks of this PC missing from the report. Reported on the second report in a row, not on a one-off
           polling glitch.
        RU: Диски этого ПК, которых нет в отчёте. Сообщаем на втором отчёте подряд, а не при разовом
           сбое опроса.
        """
        rows = ctx.c.execute("SELECT * FROM disks WHERE host_id = %s AND NOT (id = ANY(%s)) FOR UPDATE",
                             (ctx.host["id"], present)).fetchall()
        for d in rows:
            cnt = d["missing_count"] + 1
            ctx.c.execute("UPDATE disks SET missing_count = %s, missing_since = COALESCE(missing_since, %s) WHERE id = %s",
                          (cnt, ctx.rep.collected_at, d["id"]))
            if cnt == 2:
                ctx.events.append((Event(
                    "disk_missing", "warning",
                    t("ev_disk_missing", dev=d["device"], model=short_model(d["model"]),
                      size=self.r.size(d["size_bytes"]), serial=d["serial"] or "?")), d["id"]))

    def _agent_event(self, ctx: _Ctx, e: dict, by_dev: dict[str, dict]) -> None:
        c, rep, host, now = ctx.c, ctx.rep, ctx.host, ctx.now
        etype = e.get("type")
        kind = str(e.get("kind") or "short")[:8]
        grp = f"selftest:{host['id']}:{kind}"
        if etype == "selftest_started":
            started = _ts(e.get("started_at"), rep.collected_at)
            disks = [str(d.get("dev"))[:16] for d in e.get("disks") or [] if isinstance(d, dict)]
            skipped = [(str(d.get("dev"))[:16], str(d.get("reason"))[:80]) for d in e.get("skipped") or []
                       if isinstance(d, dict)]
            minutes, report_in = _int(e.get("minutes"), 2), _int(e.get("report_in"), 5)
            c.execute("INSERT INTO selftest_runs (host_id, kind, started_at, disks) VALUES (%s, %s, %s, %s) "
                      "ON CONFLICT (host_id, kind, started_at) DO NOTHING", (host["id"], kind, started, Jsonb(disks)))
            ctx.events.append((Event("selftest_started", "info", t("ev_selftest_started", kind=kind, disks=len(disks)),
                                     {"disks": disks, "skipped": skipped}), None))
            ctx.notes.append(("selftest_started", grp, self.r.selftest_started(
                rep.host, kind, started, minutes, report_in, disks, skipped, now)))
        elif etype == "selftest_done":
            started = _ts(e.get("started_at"), rep.collected_at)
            rows, results = [], []
            for res in e.get("results") or []:
                if not isinstance(res, dict):
                    continue
                dev = str(res.get("dev"))[:16]
                d = by_dev.get(dev) or {"device": dev, "model": res.get("model")}
                state = res.get("state")
                passed = res.get("passed")
                status = str(res.get("status") or "")[:80]
                if state == "running":
                    icon, note = "⏳", t("note_running")
                elif state == "unsupported":
                    icon, note = "➖", t("note_unsupported")
                    status = note
                elif state == "missing":
                    icon, note = "❓", t("note_missing")
                elif passed is True:
                    # EN: the test passed, but the disk already has bad counters: not a clean result
                    # RU: тест пройден, но у диска уже есть плохие счётчики: это не чистый результат
                    icon, note = ("⚠️" if self.r.row_has_problem(d) else "✅"), None
                elif passed is False:
                    icon, note = "❌", status or t("note_error")
                else:
                    icon, note = "⚠️", status or t("note_aborted")
                rows.append((icon, self.r.row(d), note))
                results.append({"dev": dev, "state": state, "passed": passed, "status": status, "icon": icon})
            # EN: ➖: a disk without self-tests, not an issue
            # RU: ➖: диск без самотестов, это не замечание
            total = sum(1 for r in rows if r[0] != "➖")
            bad = sum(1 for r in rows if r[0] not in ("✅", "➖"))
            c.execute("INSERT INTO selftest_runs (host_id, kind, started_at, finished_at, results, total, problems) "
                      "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (host_id, kind, started_at) DO UPDATE SET "
                      "finished_at = EXCLUDED.finished_at, results = EXCLUDED.results, total = EXCLUDED.total, "
                      "problems = EXCLUDED.problems",
                      (host["id"], kind, started, rep.collected_at, Jsonb(results), total, bad))
            ctx.events.append((Event("selftest_done", "warning" if bad else "info",
                                     t("ev_selftest_done", kind=kind, ok=total - bad, total=total),
                                     {"results": results}), None))
            # EN: agents 1.4.0+ send next_at, the time of the next self-test (older agents do not: no "next" line)
            # RU: агенты 1.4.0+ присылают next_at, время следующего самотеста (более старые нет: строки "следующий" не будет)
            nxt = e.get("next_at")
            next_at = _ts(nxt, None) if isinstance(nxt, (int, float)) and not isinstance(nxt, bool) and 0 < nxt < 4e9 \
                else None
            ctx.notes.append(("selftest_done", grp, self.r.selftest_done(rep.host, kind, rows, rep.collected_at, now,
                                                                         next_at)))
        elif etype == "smartd":
            dev, ft = str(e.get("device") or "?")[:80], str(e.get("failtype") or "?")[:40]
            msg = str(e.get("message") or "")[:1000]
            sev = "critical" if ft in SMARTD_CRITICAL else "warning"
            ctx.events.append((Event("smartd", sev, f"smartd {dev}: {ft} — {msg[:200]}", {"failtype": ft}), None))
            ctx.notes.append(("smartd", None, self.r.smartd(rep.host, dev, ft, msg, rep.collected_at, now)))
        elif etype == "kernel_io":
            total = _int(e.get("total"), 0)
            if total <= 0:
                return
            by = {str(k)[:16]: _int(v, 0) for k, v in (e.get("by_dev") or {}).items()} if isinstance(e.get("by_dev"), dict) else {}
            sample = [str(x)[:200] for x in (e.get("sample") or [])[:5]]
            ctx.events.append((Event("kernel_io", "warning", t("ev_kernel_io", total=total),
                                     {"by_dev": by, "sample": sample}), None))
            recent = c.execute("SELECT 1 FROM notifications WHERE host_id = %s AND kind = 'kernel_io' AND created_at > %s",
                               (host["id"], now - self.kernel_notify_every)).fetchone()
            if not recent:
                ctx.notes.append(("kernel_io", None, self.r.kernel_errors(rep.host, total, by, sample, rep.collected_at, now,
                                                                          self.kernel_notify_every)))

    # --- Telegram outbox · очередь Telegram ---
    def outbox_next(self, now: datetime) -> dict | None:
        with self.connect() as c:
            # EN: the PC name goes to the alert gateway: the message is signed with the PC it is about
            # RU: имя ПК идёт в шлюз алертов: сообщение подписывается тем ПК, о котором оно
            return c.execute("SELECT n.*, h.name AS host_name FROM notifications n LEFT JOIN hosts h ON h.id = n.host_id "
                             "WHERE n.state = 'pending' AND n.next_try_at <= %s ORDER BY n.id LIMIT 1", (now,)).fetchone()

    def outbox_sent(self, nid: int, message_id: int | None, now: datetime) -> None:
        with self.connect() as c:
            c.execute("UPDATE notifications SET state = 'sent', sent_at = %s, message_id = %s, attempts = attempts + 1, "
                      "last_error = NULL WHERE id = %s", (now, message_id, nid))

    def outbox_retry(self, nid: int, err: str, next_try: datetime, give_up: bool) -> None:
        with self.connect() as c:
            c.execute("UPDATE notifications SET attempts = attempts + 1, last_error = %s, next_try_at = %s, "
                      "state = CASE WHEN %s THEN 'failed' ELSE state END WHERE id = %s",
                      (err[:300], next_try, give_up, nid))

    def outbox_to_delete(self, n: dict, now: datetime) -> list[dict]:
        """EN: After a self-test result: earlier messages of the same cycle ("running" and the previous result) that
           can still be deleted.
        RU: После итога самотеста: прежние сообщения того же цикла ("идёт" и прошлый итог), которые
           ещё можно удалить.
        """
        if n["kind"] != "selftest_done" or not n["grp"]:
            return []
        with self.connect() as c:
            return c.execute("SELECT id, message_id FROM notifications WHERE grp = %s AND id < %s AND state = 'sent' "
                             "AND message_id IS NOT NULL AND kind IN ('selftest_started', 'selftest_done') "
                             "AND sent_at > %s ORDER BY id", (n["grp"], n["id"], now - TG_DELETE_WINDOW)).fetchall()

    def outbox_deleted(self, nid: int) -> None:
        with self.connect() as c:
            c.execute("UPDATE notifications SET state = 'deleted' WHERE id = %s", (nid,))

    # --- /metrics and retention · /metrics и очистка ---
    def metrics_data(self) -> dict:
        with self.connect() as c:
            return {
                "hosts": c.execute(
                    "SELECT h.id, h.name, h.enabled, h.last_seen_at, h.last_report_at, h.agent_version, h.info, "
                    "b.booted_at, (SELECT count(*) FROM boots WHERE host_id = h.id) AS boots "
                    "FROM hosts h LEFT JOIN LATERAL (SELECT booted_at FROM boots WHERE host_id = h.id "
                    "ORDER BY booted_at DESC LIMIT 1) b ON true ORDER BY h.name").fetchall(),
                "disks": c.execute("SELECT d.*, h.name AS host FROM disks d JOIN hosts h ON h.id = d.host_id "
                                   "ORDER BY h.name, d.device").fetchall(),
                "events": c.execute("SELECT COALESCE(h.name, '') AS host, e.kind, e.severity, count(*) AS n FROM events e "
                                    "LEFT JOIN hosts h ON h.id = e.host_id GROUP BY 1, 2, 3").fetchall(),
                "reports": c.execute("SELECT h.name AS host, r.kind, count(*) AS n FROM reports r JOIN hosts h "
                                     "ON h.id = r.host_id GROUP BY 1, 2").fetchall(),
                "outbox": c.execute("SELECT state, count(*) AS n FROM notifications GROUP BY 1").fetchall(),
            }

    def retention(self, now: datetime, raw_days: int, sample_days: int, report_days: int, notif_days: int) -> dict:
        out = {}
        with self.connect() as c:
            for name, q, days in (
                ("raw_snapshots", "DELETE FROM raw_snapshots WHERE ts < %s", raw_days),
                ("disk_samples", "DELETE FROM disk_samples WHERE ts < %s", sample_days),
                ("reports", "DELETE FROM reports WHERE collected_at < %s", report_days),
                ("notifications", "DELETE FROM notifications WHERE state <> 'pending' AND created_at < %s", notif_days),
            ):
                out[name] = c.execute(q, (now - timedelta(days=days),)).rowcount
        return out


def _int(v, default: int) -> int:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _ts(v, default: datetime) -> datetime:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        return datetime.fromtimestamp(float(v), tz=timezone.utc)
    return default
