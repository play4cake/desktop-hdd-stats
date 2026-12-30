"""EN: Integration test with a real PostgreSQL. Runs only with HDD_TEST_PG (conninfo) and HDD_TEST_PG_DESTRUCTIVE=1:
   the public schema of that database is DROPPED and recreated, so point it at a throwaway database
   (see the README, "Tests"). Skipped during the image build.
RU: Интеграционный тест с настоящим PostgreSQL. Идёт только с HDD_TEST_PG (conninfo) и HDD_TEST_PG_DESTRUCTIVE=1:
   схема public этой базы УДАЛЯЕТСЯ и создаётся заново, поэтому укажите одноразовую базу
   (см. README, раздел "Tests"). При сборке образа пропускается.
"""
import os
import time
import unittest
from datetime import datetime, timedelta, timezone

from hddstats import metrics, texts
from hddstats.analyze import Thresholds
from hddstats.db import Store, token_hash
from hddstats.render import Renderer
from hddstats.report import parse_report

from .helpers import report, sample, with_attr, with_temp

PG = os.environ.get("HDD_TEST_PG")
DESTRUCTIVE = os.environ.get("HDD_TEST_PG_DESTRUCTIVE") == "1"
ROLE = "hddstats_grafana"


@unittest.skipUnless(PG and DESTRUCTIVE, "needs HDD_TEST_PG and HDD_TEST_PG_DESTRUCTIVE=1")
class StorePgTest(unittest.TestCase):
    def setUp(self):
        texts.set_lang("en")
        self.addCleanup(texts.set_lang, "en")
        self.store = Store(PG, Renderer("UTC"), Thresholds(55, 50), grafana_role=ROLE)
        with self.store.connect() as c:
            c.execute("DROP SCHEMA public CASCADE")
            c.execute("CREATE SCHEMA public")
            c.execute(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') "
                      f"THEN CREATE ROLE {ROLE} NOLOGIN; END IF; END $$")
            c.execute(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        self.store.migrate()
        self.store.migrate()  # applying the schema again is safe · повторно применять схему безопасно
        self.token = self.store.host_add("desktop-test")
        self.t0 = time.time() - 3000
        self.n = 0

    def host(self, name="desktop-test"):
        with self.store.connect() as c:
            return c.execute("SELECT * FROM hosts WHERE name = %s", (name,)).fetchone()

    def ingest(self, disks, events=None, kind="tick", new_boot=False, host="desktop-test", info=None):
        self.n += 1
        p = report(host=host, disks=disks, events=events, kind=kind, new_boot=new_boot, info=info,
                   collected_at=self.t0 + self.n * 60)
        now = datetime.now(timezone.utc)
        rep = parse_report(p, now, 1000)
        return self.store.ingest(self.host(host), rep, now), p

    def q(self, sql, *args):
        with self.store.connect() as c:
            return c.execute(sql, args).fetchall()

    def notes(self):
        return self.q("SELECT kind, grp, text FROM notifications ORDER BY id")

    def test_full_flow(self):
        wd, sg, nv = sample("ata-wd-1t.json"), sample("ata-seagate-4t-a.json"), sample("nvme-hp-512g.json")
        self.assertEqual(self.store.host_by_token(self.token)["name"], "desktop-test")
        self.assertIsNone(self.store.host_by_token("wrong"))
        self.assertEqual(self.host()["token_sha256"], token_hash(self.token))

        # EN: 1. first report of a PC: one "new PC" message, no separate "new disk" messages
        # RU: 1. первый отчёт ПК: одно сообщение "новый ПК", без отдельных сообщений "новый диск"
        res, p = self.ingest({"sda": wd, "sde": sg, "nvme0n1": nv}, new_boot=True, info={"os": "Ubuntu 26.04"})
        self.assertEqual((res.disks, res.notifications), (3, 1))
        self.assertEqual([n["kind"] for n in self.notes()], ["new_host"])
        self.assertIn("disks: 3", self.notes()[0]["text"])
        self.assertEqual(self.q("SELECT count(*) AS n FROM raw_snapshots")[0]["n"], 3)
        self.assertEqual(self.q("SELECT count(*) AS n FROM boots")[0]["n"], 1)
        self.assertGreater(self.q("SELECT count(*) AS n FROM selftests")[0]["n"], 3)
        self.assertEqual(self.host()["info"], {"os": "Ubuntu 26.04"})
        # EN: the queue returns the PC name (JOIN hosts) for the "host" field of the alert gateway
        # RU: очередь возвращает имя ПК (JOIN hosts) для поля "host" шлюза алертов
        nxt = self.store.outbox_next(datetime.now(timezone.utc) + timedelta(minutes=5))
        self.assertEqual((nxt["kind"], nxt["host_name"]), ("new_host", "desktop-test"))

        # 2. delivering the same report again changes nothing · 2. повторная доставка того же отчёта ничего не меняет
        now = datetime.now(timezone.utc)
        self.assertTrue(self.store.ingest(self.host(), parse_report(p, now, 1), now).duplicate)

        # EN: 3. pending sectors grow + overheat -> one problems message
        # RU: 3. растут ожидающие сектора + перегрев -> одно сообщение о проблемах
        self.ingest({"sda": with_attr(wd, 197, 2), "sde": with_temp(sg, 57), "nvme0n1": nv})
        n = self.notes()[-1]
        self.assertEqual(n["kind"], "problems")
        # EN: after a "🕓 delivered late" line (t0 is past)
        # RU: после строки "🕓 доставлено с опозданием" (t0 в прошлом)
        self.assertIn("🚨 <b>SMART: serious disk problem", n["text"])
        self.assertIn("pending sectors (197) 0 → 2", n["text"])
        self.assertIn("overheat 57°", n["text"])
        ev = {(r["kind"], r["severity"]) for r in self.q("SELECT kind, severity FROM events")}
        self.assertTrue({("attr_growth", "critical"), ("overheat", "warning")} <= ev)
        self.assertEqual(self.q("SELECT count(*) AS n FROM attr_history a JOIN disks d ON d.id = a.disk_id "
                                # EN: baseline 0 + growth to 2
                                # RU: исходное значение 0 + рост до 2
                                "WHERE a.attr_id = 197 AND d.device = 'sda'")[0]["n"], 2)

        # EN: 4. a missing disk is reported only on the second report in a row; its return is reported too
        # RU: 4. о пропавшем диске сообщаем только на втором отчёте подряд; о его возвращении тоже сообщаем
        cnt = len(self.notes())
        self.ingest({"sda": with_attr(wd, 197, 2), "nvme0n1": nv})
        self.assertEqual(len(self.notes()), cnt)
        self.ingest({"sda": with_attr(wd, 197, 2), "nvme0n1": nv})
        self.assertEqual(self.notes()[-1]["kind"], "disk_changes")
        self.assertIn("disk missing: sde", self.notes()[-1]["text"])
        self.ingest({"sda": with_attr(wd, 197, 2), "sde": sg, "nvme0n1": nv})
        self.assertIn("back in place", self.notes()[-1]["text"])

        # EN: 5. self-test: "running" -> result; the result deletes "running" (once sent)
        # RU: 5. самотест: "идёт" -> итог; итог удаляет "идёт" (если оно отправлено)
        st = self.t0 + 600
        self.ingest({"sda": with_attr(wd, 197, 2)}, events=[{"type": "selftest_started", "kind": "short",
                    "started_at": st, "minutes": 2, "report_in": 5, "disks": [{"dev": "sda"}],
                    "skipped": [{"dev": "nvme0n1", "reason": "excluded (NVMe)"}]}])
        started = self.q("SELECT * FROM notifications WHERE kind = 'selftest_started'")[0]
        self.store.outbox_sent(started["id"], 555, datetime.now(timezone.utc))
        self.ingest({"sda": with_attr(wd, 197, 2)}, events=[{"type": "selftest_done", "kind": "short",
                    "started_at": st, "results": [{"dev": "sda", "state": "done", "passed": True,
                                                    "status": "Completed without error"}],
                    "next_at": st + 7 * 86400}])
        done = self.q("SELECT * FROM notifications WHERE kind = 'selftest_done'")[0]
        # EN: test passed, but pending sectors exist
        # RU: тест пройден, но есть ожидающие сектора
        self.assertIn("⚠️ sda WD10EZEX-00WN4A0", done["text"])
        self.assertIn("pend.2", done["text"])
        self.assertIn("\nnext self-test ~", done["text"])  # agent 1.4.0+ sends next_at · next_at присылает агент 1.4.0+
        self.assertEqual([r["message_id"] for r in self.store.outbox_to_delete(done, datetime.now(timezone.utc))], [555])
        run = self.q("SELECT * FROM selftest_runs")[0]
        self.assertEqual((run["total"], run["problems"]), (1, 1))

        # EN: 6. smartd and kernel errors (a second kernel message within an hour is not sent)
        # RU: 6. smartd и ошибки ядра (второе сообщение о ядре в течение часа не отправляется)
        self.ingest({}, kind="smartd", events=[{"type": "smartd", "device": "/dev/sda [SAT]",
                    "failtype": "CurrentPendingSector", "message": "2 Currently unreadable sectors"}])
        self.assertEqual(self.notes()[-1]["kind"], "smartd")
        for _ in range(2):
            self.ingest({"sda": with_attr(wd, 197, 2)}, events=[{"type": "kernel_io", "total": 3,
                        "by_dev": {"sda": 3}, "sample": ["I/O error, dev sda"]}])
        self.assertEqual(sum(1 for n in self.notes() if n["kind"] == "kernel_io"), 1)
        self.assertIn("no earlier than in 60 min", [n for n in self.notes() if n["kind"] == "kernel_io"][0]["text"])
        self.assertEqual(self.q("SELECT count(*) AS n FROM events WHERE kind = 'kernel_io'")[0]["n"], 2)

        # 7. a disk moved to another PC · 7. диск переставлен в другой ПК
        self.store.host_add("desktop-two")
        self.ingest({"sdb": sg}, host="desktop-two")
        self.ingest({"sdb": sg}, host="desktop-two")
        two = [n for n in self.notes() if "moved" in n["text"]]
        # EN: first report of a new PC: only "new PC"
        # RU: первый отчёт нового ПК: только "новый ПК"
        self.assertEqual(len(two), 0)
        self.assertEqual(self.q("SELECT h.name FROM disks d JOIN hosts h ON h.id = d.host_id "
                                "WHERE d.model = 'ST4000VX013-2XG104'")[0]["name"], "desktop-two")

        # 8. /metrics from real database rows · 8. /metrics из настоящих строк базы
        txt = metrics.render(self.store.metrics_data(), datetime.now(timezone.utc), 10**6, {"up": True})
        self.assertIn('smartctl_device_temperature{host="desktop-test",device="sda"', txt)
        self.assertIn('desktop_hdd_events_total{host="desktop-test",kind="attr_growth",severity="critical"}', txt)

        # 9. Grafana role: tables are readable, the PC key is not · 9. роль Grafana: таблицы читаются, ключ ПК нет
        r = self.q(f"SELECT has_table_privilege('{ROLE}', 'disks', 'SELECT') AS t, "
                   f"has_column_privilege('{ROLE}', 'hosts', 'name', 'SELECT') AS n, "
                   f"has_column_privilege('{ROLE}', 'hosts', 'token_sha256', 'SELECT') AS k")[0]
        self.assertEqual((r["t"], r["n"], r["k"]), (True, True, False))

        # EN: a disk with broken logs: ➖ is not an issue, an old garbage result is cleared
        # RU: диск с испорченными журналами: ➖ - это не замечание, старый мусорный итог сбрасывается
        ssd = sample("ata-ssd-patriot-128g.json")
        self.store.host_add("desktop-ssd")
        bad = dict(ssd, ata_smart_self_test_log={"extended": {"table": [
            {"type": {"string": "Reserved (0x08)"}, "lifetime_hours": 488,
             "status": {"string": "Completed: handling damage??", "passed": False}}]}})
        self.ingest({"sda": wd, "sdc": bad}, host="desktop-ssd")
        garbage = "SELECT last_selftest_passed AS p, last_selftest_status AS s FROM disks WHERE model LIKE 'Patriot%%'"
        self.assertIs(self.q(garbage)[0]["p"], False)
        clean = {k: v for k, v in ssd.items() if k not in ("ata_smart_error_log", "ata_smart_self_test_log")}
        self.ingest({"sda": wd, "sdc": clean}, host="desktop-ssd", events=[{"type": "selftest_done", "kind": "short",
                    "started_at": self.t0 + 900, "results": [
                        {"dev": "sda", "state": "done", "passed": True, "status": "Completed without error"},
                        {"dev": "sdc", "state": "unsupported"}]}])
        self.assertEqual(self.q(garbage)[0], {"p": None, "s": None})
        txt = self.notes()[-1]["text"]
        self.assertIn("✅ <b>SMART: short self-test — 1/1 passed", txt)
        self.assertIn("➖ sdc Patriot P210", txt)
        self.assertIn("└ the firmware keeps no self-test log", txt)
        run = self.q("SELECT r.* FROM selftest_runs r JOIN hosts h ON h.id = r.host_id WHERE h.name = 'desktop-ssd'")[0]
        self.assertEqual((run["total"], run["problems"]), (1, 0))

        # 10. retention · 10. очистка
        out = self.store.retention(datetime.now(timezone.utc) + timedelta(days=1), 0, 0, 10, 10)
        self.assertGreater(out["raw_snapshots"], 0)
        self.assertGreater(out["disk_samples"], 0)
        self.assertEqual(out["reports"], 0)

    def test_messages_in_russian(self):
        texts.set_lang("ru")
        wd = sample("ata-wd-1t.json")
        self.ingest({"sda": wd})                                   # first report: "new PC" · первый отчёт: "новый ПК"
        self.assertIn("🆕 <b>Новый ПК в desktop-hdd-stats</b> · дисков: 1", self.notes()[-1]["text"])
        self.ingest({"sda": with_attr(wd, 197, 2)})
        self.assertIn("ожидающие сектора (197) 0 → 2 (+2)", self.notes()[-1]["text"])
        self.assertIn("\n👉 скопируйте важные данные с диска", self.notes()[-1]["text"])
        self.assertEqual(self.q("SELECT message FROM events WHERE kind = 'attr_growth'")[0]["message"],
                         "sda WD10EZEX-00WN4A0 №…AL0005: ожидающие сектора (197) 0 → 2 (+2)")


if __name__ == "__main__":
    unittest.main()
