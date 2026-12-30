import gzip
import json
import os
import unittest
from unittest import mock

from hddstats import texts
from hddstats.config import Config
from hddstats.db import IngestResult
from hddstats.server import client_ip
from hddstats.service import Service
from hddstats.telegram import TgError

from .helpers import report


def cfg(**kw) -> Config:
    base = dict(pg_host="x", pg_port=5432, pg_db="x", pg_user="x", pg_password="", ingest_port=0, status_port=0,
                bind="127.0.0.1", tg_token="t", tg_chat="c", tg_dry_run=False, tz="UTC", overheat_c=55,
                overheat_clear_c=50, online_window_s=1500, rate_per_min=3, raw_days=90, sample_days=730,
                report_days=400, notif_days=180, tv_url="", tv_token="", tv_fallback_s=600)
    base.update(kw)
    return Config(**base)


class FakeStore:
    def __init__(self):
        self.hosts = {"good-token-123456789012": {"id": 1, "name": "desktop-test", "last_seen_at": None}}
        self.ingested = []
        self.outbox = []
        self.sent, self.retried, self.deleted = [], [], []

    def host_by_token(self, tok):
        return self.hosts.get(tok)

    def ingest(self, host, rep, now):
        self.ingested.append(rep)
        return IngestResult(disks=len(rep.disks), events=0, notifications=1)

    def outbox_next(self, now):
        return self.outbox.pop(0) if self.outbox else None

    def outbox_sent(self, nid, mid, now):
        self.sent.append((nid, mid))

    def outbox_retry(self, nid, err, nxt, give_up):
        self.retried.append((nid, give_up))

    def outbox_to_delete(self, n, now):
        return [{"id": 7, "message_id": 70}] if n["kind"] == "selftest_done" else []

    def outbox_deleted(self, nid):
        self.deleted.append(nid)

    def ping(self):
        return True


class FakeTg:
    dry_run = False
    enabled = True

    def __init__(self, fail=None):
        self.fail, self.sent, self.deleted = fail, [], []

    def send(self, text, kind=None, host=None, created=None):
        if self.fail:
            raise self.fail
        self.sent.append(text)
        self.meta = getattr(self, "meta", []) + [(kind, host)]
        return 100 + len(self.sent)

    def delete(self, mid):
        self.deleted.append(mid)
        return True


def body(p: dict) -> bytes:
    return gzip.compress(json.dumps(p).encode())


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        self.svc = Service(cfg(), store=self.store, tg=FakeTg())

    def call(self, token="good-token-123456789012", p=None, ip="1.2.3.4"):
        return self.svc.handle_report(f"Bearer {token}" if token else None, body(p or report()), "gzip", ip)

    def test_ok(self):
        code, res = self.call()
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(len(self.store.ingested), 1)

    def test_auth(self):
        self.assertEqual(self.call(token=None)[0], 401)
        self.assertEqual(self.call(token="wrong-token-0000000000")[0], 401)

    def test_auth_bruteforce_blocked(self):
        for _ in range(20):
            self.call(token="wrong-token-0000000000", ip="9.9.9.9")
        # EN: even with a valid key, until the window passes
        # RU: даже с верным ключом, пока окно не пройдёт
        self.assertEqual(self.call(ip="9.9.9.9")[0], 429)
        self.assertEqual(self.call(ip="8.8.8.8")[0], 200)          # another IP is not affected · другой IP не затронут

    def test_host_mismatch(self):
        code, _ = self.call(p=report(host="desktop-other"))
        self.assertEqual(code, 403)
        self.assertEqual(self.store.ingested, [])

    def test_rate_limit(self):
        codes = [self.call()[0] for _ in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429])

    def test_bad_body(self):
        code, _ = self.svc.handle_report("Bearer good-token-123456789012", b"garbage", "gzip", "1.1.1.1")
        self.assertEqual(code, 400)

    def test_outbox_send_and_cleanup(self):
        self.store.outbox = [{"id": 1, "kind": "selftest_done", "grp": "g", "text": "result", "attempts": 0}]
        self.assertEqual(self.svc.process_outbox(), 1)
        self.assertEqual(self.store.sent, [(1, 101)])
        # EN: the previous message of the cycle is deleted
        # RU: прошлое сообщение цикла удалено
        self.assertEqual(self.svc.tg.deleted, [70])
        self.assertEqual(self.store.deleted, [7])

    def test_outbox_retry_and_give_up(self):
        self.svc.tg = FakeTg(fail=TgError("network", permanent=False))
        self.store.outbox = [{"id": 2, "kind": "problems", "grp": None, "text": "x", "attempts": 0}]
        self.svc.process_outbox()
        self.assertEqual(self.store.retried, [(2, False)])
        self.svc.tg = FakeTg(fail=TgError("HTTP 400", permanent=True))
        self.store.outbox = [{"id": 3, "kind": "problems", "grp": None, "text": "x", "attempts": 0}]
        self.svc.process_outbox()
        self.assertEqual(self.store.retried[-1], (3, True))

    def test_service_sets_language(self):
        self.addCleanup(texts.set_lang, "en")
        Service(cfg(ui_lang="ru"), store=self.store, tg=FakeTg())
        self.assertEqual(texts.get_lang(), "ru")


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            c = Config.from_env()
        self.assertEqual((c.pg_host, c.pg_db, c.pg_user, c.ingest_port, c.status_port), ("postgres", "hddstats",
                                                                                          "hddstats", 8088, 9888))
        self.assertEqual((c.ui_lang, c.tz, c.real_ip_header, c.grafana_role),
                         ("en", "UTC", "X-Forwarded-For", "hddstats_grafana"))

    def test_values(self):
        env = {"UI_LANG": "RU", "REAL_IP_HEADER": "", "GRAFANA_ROLE": "", "OVERHEAT_C": "60", "RATE_PER_MIN": "--5"}
        with mock.patch.dict(os.environ, env, clear=True):
            c = Config.from_env()
        self.assertEqual((c.ui_lang, c.real_ip_header, c.grafana_role, c.overheat_c, c.rate_per_min),
                         # EN: a malformed number falls back to the default
                         # RU: вместо испорченного числа берётся значение по умолчанию
                         ("ru", "", "", 60, 30))

    def test_bad_language(self):
        with mock.patch.dict(os.environ, {"UI_LANG": "de"}, clear=True), self.assertRaises(ValueError):
            Config.from_env()


class ClientIpTest(unittest.TestCase):
    def test_rightmost_proxy_entry(self):
        # EN: left part is forgeable
        # RU: левую часть можно подделать
        self.assertEqual(client_ip("1.1.1.1, 203.0.113.7", "10.0.0.2"), "203.0.113.7")
        self.assertEqual(client_ip("203.0.113.7", "10.0.0.2"), "203.0.113.7")
        self.assertEqual(client_ip(None, "10.0.0.2"), "10.0.0.2")
        self.assertEqual(client_ip(" ", "10.0.0.2"), "10.0.0.2")


if __name__ == "__main__":
    unittest.main()
