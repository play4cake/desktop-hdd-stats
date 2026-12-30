"""EN: Service: report ingest (PC key, rate and format checks) and a worker thread (Telegram outbox, retention).
RU: Сервис: приём отчётов (проверка ключа ПК, частоты и формата) и рабочий поток (очередь Telegram, очистка).
"""
from __future__ import annotations

import logging
import threading
import time
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone

import psycopg

from . import __version__, texts
from .analyze import Thresholds
from .config import Config
from .db import Store
from .render import Renderer
from .report import BadReport, decode_body, parse_report
from .telegram import Telegram, TgError

log = logging.getLogger("hddstats")

# EN: this many failed key attempts from one IP within 10 minutes -> 429 until the window passes
# RU: столько попыток с неверным ключом с одного IP за 10 минут -> 429, пока окно не пройдёт
AUTH_FAIL_LIMIT = 20
AUTH_FAIL_WINDOW = 600
OUTBOX_MAX_ATTEMPTS = 20


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class _Window:
    """EN: Sliding window: at most `limit` hits per `window` seconds per key.
    RU: Скользящее окно: не больше `limit` обращений за `window` секунд на ключ.
    """

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self.q: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def _trim(self, key: str, t: float) -> deque:
        q = self.q[key]
        while q and q[0] <= t - self.window:
            q.popleft()
        return q

    def hit(self, key: str, t: float) -> bool:
        """EN: Count a hit; False = limit reached (the hit is not counted).
        RU: Засчитать обращение; False = предел достигнут (обращение не засчитано).
        """
        with self.lock:
            q = self._trim(key, t)
            if len(q) >= self.limit:
                return False
            q.append(t)
            return True

    def over(self, key: str, t: float) -> bool:
        with self.lock:
            return len(self._trim(key, t)) >= self.limit


class Service:
    def __init__(self, cfg: Config, store: Store | None = None, tg: Telegram | None = None):
        self.cfg = cfg
        texts.set_lang(cfg.ui_lang)
        self.renderer = Renderer(cfg.tz)
        self.store = store or Store(cfg.conninfo, self.renderer, Thresholds(cfg.overheat_c, cfg.overheat_clear_c),
                                    grafana_role=cfg.grafana_role)
        self.tg = tg or Telegram(cfg.tg_token, cfg.tg_chat, dry_run=cfg.tg_dry_run, visor_url=cfg.tv_url,
                                 visor_token=cfg.tv_token, visor_fallback=cfg.tv_fallback_s)
        self.started = time.monotonic()
        self.counters: Counter = Counter()
        self.per_host = _Window(cfg.rate_per_min, 60)
        self.auth_fail = _Window(AUTH_FAIL_LIMIT, AUTH_FAIL_WINDOW)
        self.worker_beat = time.monotonic()
        self._db_ok = (0.0, False)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._tg_warned = False

    # --- report ingest · приём отчёта ---
    def handle_report(self, auth: str | None, body: bytes, encoding: str | None, client_ip: str) -> tuple[int, dict]:
        t = time.monotonic()
        now = utcnow()
        if self.auth_fail.over(client_ip, t):
            return self._res(429, "auth_blocked", "too many invalid keys")
        token = auth[7:].strip() if auth and auth[:7].lower() == "bearer " else ""
        if not token or len(token) > 200:
            self.auth_fail.hit(client_ip, t)
            return self._res(401, "auth", "PC key required")
        try:
            host = self.store.host_by_token(token)
        except psycopg.Error as e:
            log.warning("ingest: database unavailable (%s)", type(e).__name__)
            return self._res(503, "db", "database unavailable, retry later")
        if host is None:
            self.auth_fail.hit(client_ip, t)
            log.warning("ingest: invalid key from %s", client_ip)
            return self._res(401, "auth", "invalid key")
        if not self.per_host.hit(host["name"], t):
            return self._res(429, "rate", "too many reports")
        try:
            rep = parse_report(decode_body(body, encoding), now, len(body))
        except BadReport as e:
            log.warning("ingest: %s rejected (%d %s)", host["name"], e.code, e.reason)
            return self._res(e.code, "bad", e.reason)
        if rep.host != host["name"]:
            log.warning("ingest: key of %s but report host=%s, rejected", host["name"], rep.host)
            return self._res(403, "host_mismatch", "the key belongs to another PC")
        try:
            res = self.store.ingest(host, rep, now)
        except psycopg.Error as e:
            log.error("ingest: %s database error %s: %s", host["name"], type(e).__name__, str(e).splitlines()[0][:200])
            return self._res(503, "db", "database error, retry later")
        what = "duplicate" if res.duplicate else "ok"
        self.counters[what] += 1
        if not res.duplicate:
            log.info("ingest: %s %s disks=%d events=%d messages=%d", host["name"], rep.kind, res.disks, res.events,
                     res.notifications)
            if res.notifications:
                self.wake()
        return 200, {"ok": True, "duplicate": res.duplicate, "events": res.events}

    def _res(self, code: int, counter: str, msg: str) -> tuple[int, dict]:
        self.counters[counter] += 1
        return code, {"ok": False, "error": msg}

    # --- worker thread · рабочий поток ---
    def wake(self) -> None:
        self._wake.set()

    def start_worker(self) -> threading.Thread:
        th = threading.Thread(target=self._loop, daemon=True, name="worker")
        th.start()
        return th

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def _loop(self) -> None:
        next_retention = time.monotonic() + 60
        while not self._stop.is_set():
            self.worker_beat = time.monotonic()
            try:
                self.process_outbox()
                if time.monotonic() >= next_retention:
                    next_retention = time.monotonic() + 3600
                    c = self.cfg
                    out = self.store.retention(utcnow(), c.raw_days, c.sample_days, c.report_days, c.notif_days)
                    if any(out.values()):
                        log.info("retention: %s", out)
            except psycopg.Error as e:
                log.warning("worker: database unavailable (%s)", type(e).__name__)
            except Exception:
                log.exception("worker: unexpected error")
            self._wake.wait(5)
            self._wake.clear()

    def process_outbox(self, limit: int = 20) -> int:
        if not self.tg.enabled:
            if not self._tg_warned:
                log.warning("Telegram is not configured (no TG_BOT_TOKEN/TG_CHAT_ID): messages stay in the outbox")
                self._tg_warned = True
            return 0
        sent = 0
        for _ in range(limit):
            now = utcnow()
            n = self.store.outbox_next(now)
            if n is None:
                break
            try:
                mid = self.tg.send(n["text"], kind=n.get("kind"), host=n.get("host_name"),
                                   created=n.get("created_at"))
            except TgError as e:
                attempts = n["attempts"] + 1
                give_up = e.permanent or attempts >= OUTBOX_MAX_ATTEMPTS
                delay = min(30 * 2 ** min(attempts, 10), 1800)
                self.store.outbox_retry(n["id"], str(e), now + timedelta(seconds=delay), give_up)
                log.warning("Telegram: message %d not sent (%s)%s", n["id"], e,
                            ", giving up" if give_up else f", retry in {delay} s")
                break
            self.store.outbox_sent(n["id"], mid, now)
            sent += 1
            for old in self.store.outbox_to_delete(n, now):
                self.tg.delete(old["message_id"])
                self.store.outbox_deleted(old["id"])
        return sent

    # --- status · состояние ---
    def db_ok(self) -> bool:
        t, ok = self._db_ok
        if time.monotonic() - t > 15:
            ok = self.store.ping()
            self._db_ok = (time.monotonic(), ok)
        return ok

    def health(self) -> tuple[bool, dict]:
        db = self.db_ok()
        beat = time.monotonic() - self.worker_beat
        ok = db and beat < 120
        return ok, {"version": __version__, "db": db, "worker_beat_s": int(beat),
                    "uptime_s": int(time.monotonic() - self.started), "telegram": self.tg.enabled,
                    "telegram_dry_run": self.tg.dry_run, "counters": dict(self.counters)}
