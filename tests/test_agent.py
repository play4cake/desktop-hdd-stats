"""EN: PC agent: self-test logic, spool, kernel log, a full tick with fake smartctl and network (no root, no disks).
RU: Агент на ПК: логика самотеста, очередь, журнал ядра, полный tick с подставными smartctl и сетью (без root и дисков).
"""
import copy
import gzip
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

from .helpers import load_agent, sample, standby_sample


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hdd-agent-test-")
        self.state, self.spool = os.path.join(self.tmp, "state"), os.path.join(self.tmp, "spool")
        os.makedirs(self.state)
        with open(os.path.join(self.state, "agent.env"), "w") as f:
            f.write("HDD_URL=https://example.invalid/api/v1/report\nHDD_HOST=desktop-test\nHDD_TOKEN='tok'\n")
        self.a = load_agent(self.state, self.spool)
        self.posted = []
        self.real_post = self.a.post
        self.a.post = lambda conf, body: (self.posted.append(json.loads(gzip.decompress(body))) or (200, ""))
        self.calls = []
        self.a.run = self.fake_run
        self.disks = {"sda": sample("ata-wd-1t.json"), "nvme0n1": sample("nvme-hp-512g.json"),
                      "sdz": standby_sample("sdz")}
        self.a.list_disks = lambda: sorted(self.disks)
        self.a.smart = lambda dev: copy.deepcopy(self.disks.get(dev))
        self.a.boot = lambda: ("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", time.time() - 3600, 3600)
        self.a.host_info = lambda: {"os": "Test OS"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_run(self, cmd, timeout=90):
        self.calls.append(cmd)
        out = ""
        if cmd[0] == "journalctl":
            out = "-- cursor: s=1;i=2\n"
        return subprocess.CompletedProcess(cmd, 0, out, "")

    def conf(self):
        return self.a.Conf()

    def test_conf(self):
        c = self.conf()
        self.assertEqual(c.token, "tok")
        self.assertEqual(c.exclude, "^nvme")
        self.assertTrue(c.ready())

    def test_tick_starts_daily_selftest(self):
        self.a.cmd_tick(self.conf())
        self.assertEqual(len(self.posted), 1)
        p = self.posted[0]
        self.assertEqual(p["host"], "desktop-test")
        self.assertTrue(p["boot"]["new"])
        self.assertEqual(p["boot"]["info"], {"os": "Test OS"})
        self.assertEqual([d["dev"] for d in p["disks"]], ["nvme0n1", "sda", "sdz"])
        ev = p["events"][0]
        self.assertEqual(ev["type"], "selftest_started")
        # EN: NVMe excluded, sleeping disk not woken
        # RU: NVMe исключён, спящий диск не разбужен
        self.assertEqual([d["dev"] for d in ev["disks"]], ["sda"])
        self.assertIn({"dev": "nvme0n1", "reason": "excluded (NVMe)"}, ev["skipped"])
        self.assertIn({"dev": "sdz", "reason": "asleep (not woken)"}, ev["skipped"])
        tests = [c for c in self.calls if c[:2] == ["smartctl", "-t"]]
        self.assertEqual(tests, [["smartctl", "-t", "short", "/dev/sda"]])
        # EN: separate result check
        # RU: отдельная проверка итога
        self.assertTrue(any(c[0] == "systemd-run" for c in self.calls))
        self.assertNotIn("ata_sct_temperature_history", json.dumps(p))
        self.assertEqual(self.a.spool_files(), [])                         # everything delivered · всё доставлено

        # EN: second tick: the test is still running -> no result; then it finished -> selftest_done
        # RU: второй tick: тест ещё идёт -> итога нет; потом закончился -> selftest_done
        self.disks["sda"] = copy.deepcopy(self.disks["sda"])
        self.disks["sda"]["ata_smart_data"]["self_test"]["status"] = {"value": 249, "string": "in progress",
                                                                      "remaining_percent": 90}
        self.a.cmd_tick(self.conf())
        self.assertEqual(self.posted[1]["events"], [])
        self.assertFalse(self.posted[1]["boot"]["new"])
        done = sample("ata-wd-1t.json")
        done["ata_smart_self_test_log"]["extended"]["table"].insert(0, {
            "type": {"value": 1, "string": "Short offline"},
            "status": {"value": 0, "string": "Completed without error", "passed": True}, "lifetime_hours": 4484})
        self.disks["sda"] = done
        self.a.cmd_tick(self.conf())
        ev = self.posted[2]["events"][0]
        self.assertEqual(ev["type"], "selftest_done")
        self.assertEqual(ev["results"][0]["state"], "done")
        self.assertTrue(ev["results"][0]["passed"])
        # fourth tick: a day has not passed -> no self-test · четвёртый tick: сутки не прошли -> самотеста нет
        self.a.cmd_tick(self.conf())
        self.assertEqual(self.posted[3]["events"], [])

    def test_selftest_due_daily(self):
        c, now, h = self.conf(), 1_800_000_000.0, 3600
        self.assertEqual(c.selftest_days, 1)

        def due(ago_h, up_h):
            return self.a.selftest_due({"last_selftest_at": now - ago_h * h}, now, c, up_h * h)
        self.assertFalse(due(23, 30))  # 30 h up, the last test 23 h ago · работает 30 ч, последний тест 23 ч назад
        self.assertTrue(due(24, 30))
        # EN: booted 2 min ago, a bit earlier than yesterday
        # RU: включён 2 мин назад, чуть раньше, чем вчера
        self.assertTrue(due(23, 0.04))
        self.assertFalse(due(12, 0.04))  # a reboot in the evening of the same day · перезагрузка вечером того же дня
        self.assertTrue(self.a.selftest_due({}, now, c, 120))
        c.selftest_days = 7
        self.assertFalse(due(6 * 24, 0.04))
        self.assertTrue(due(7 * 24 - 5, 0.04))

    def test_selftest_results_hours_wrap(self):
        # EN: older disks log self-test hours in 16 bits: 70000 h is 4464 in the log
        # RU: старые диски пишут часы самотеста в 16 бит: 70000 ч в журнале - это 4464
        j = sample("ata-wd-1t.json")
        j["ata_smart_self_test_log"]["extended"]["table"][0]["lifetime_hours"] = 70001 % 65536
        pend = {"disks": ["sda"], "start_hours": {"sda": 70000}}
        r = self.a.selftest_results(pend, {"sda": j}, [])
        self.assertEqual(r[0]["state"], "done")
        pend = {"disks": ["sda"], "start_hours": {"sda": 5000}}  # old entry -> no result · старая запись -> итога нет
        self.assertEqual(self.a.selftest_results(pend, {"sda": j}, [])[0]["state"], "missing")
        self.assertEqual(self.a.selftest_results(pend, {"sda": None}, [])[0]["state"], "missing")
        self.assertEqual(self.a.selftest_results(pend, {"sda": j}, ["sda"])[0]["state"], "running")

    def test_offline_queue_then_delivery(self):
        self.a.post = lambda conf, body: (0, "URLError")
        self.a.cmd_tick(self.conf())
        self.a.cmd_tick(self.conf())
        self.assertEqual(len(self.a.spool_files()), 2)
        st = self.a.load_state()
        self.assertEqual(st["last_error"]["code"], 0)
        self.a.post = lambda conf, body: (self.posted.append(json.loads(gzip.decompress(body))) or (200, ""))
        self.a.cmd_tick(self.conf())
        self.assertEqual(len(self.posted), 3)
        self.assertEqual(self.a.spool_files(), [])
        self.assertLess(self.posted[0]["collected_at"], self.posted[2]["collected_at"])  # in order · по порядку

    def test_rejected_report_does_not_block_queue(self):
        codes = iter([422, 200])
        self.a.post = lambda conf, body: (next(codes), "bad")
        self.a.spool_write({"kind": "tick", "x": 1})
        time.sleep(0.001)
        self.a.spool_write({"kind": "tick", "x": 2})
        st = {}
        self.a.flush(self.conf(), st)
        self.assertEqual(self.a.spool_files(), [])
        self.assertEqual(len(os.listdir(os.path.join(self.spool, "rejected"))), 1)

    def test_spool_trim_keeps_events(self):
        self.a.SPOOL_MAX_FILES = 3
        for i in range(3):
            self.a.spool_write({"kind": "tick", "i": i})
        self.a.spool_write({"kind": "smartd", "i": 9})
        files = self.a.spool_files()
        self.assertEqual(len(files), 3)
        self.assertTrue(any(f.endswith("-smartd.json.gz") for f in files))

    def test_kernel_errors(self):
        lines = ("2026-12-22T10:00:00+00:00 host kernel: ata5.00: exception Emask 0x0 SAct 0x0\n"
                 "2026-12-22T10:00:01+00:00 host kernel: I/O error, dev sdb, sector 123 op 0x0:(READ)\n"
                 "2026-12-22T10:00:02+00:00 host kernel: Buffer I/O error on dev sdb1, logical block 7\n"
                 "2026-12-22T10:00:03+00:00 host kernel: nouveau 0000:01:00.0: gr: TRAP\n"
                 "-- cursor: s=2;i=9\n")
        self.a.run = lambda cmd, timeout=90: subprocess.CompletedProcess(cmd, 0, lines, "")
        st = {}
        self.assertIsNone(self.a.kernel_errors(st))           # first run: cursor only · первый запуск: только курсор
        self.assertEqual(st["kernel_cursor"], "s=2;i=9")
        ev = self.a.kernel_errors(st)
        self.assertEqual(ev["total"], 3)
        self.assertEqual(ev["by_dev"], {"ata5.00": 1, "sdb": 2})

    def test_redirect_not_followed(self):
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append((self.path, self.headers.get("Authorization")))
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(302)
                self.send_header("Location", "/other")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            conf = self.conf()
            conf.url = f"http://127.0.0.1:{srv.server_port}/api/v1/report"
            code, _ = self.real_post(conf, b"{}")
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(code, 302)  # the report stays in the spool · отчёт остаётся в очереди
        self.assertEqual(seen, [("/api/v1/report", "Bearer tok")])

    def test_broken_logs_model(self):
        p210 = sample("ata-ssd-patriot-128g.json")
        p210["ata_smart_error_log"] = {"extended": {"revision": 102, "count": 1670, "table": [{"error_number": 1670}]}}
        p210["ata_smart_self_test_log"] = {"extended": {"revision": 69, "count": 19, "table": [
            {"type": {"value": 8, "string": "Reserved (0x08)"}, "lifetime_hours": 224,
             "status": {"value": 131, "string": "Completed: handling damage??", "passed": False}}]}}
        self.disks["sdc"] = p210
        self.a.cmd_tick(self.conf())
        sent = {d["dev"]: d["smartctl"] for d in self.posted[0]["disks"]}
        self.assertNotIn("ata_smart_error_log", sent["sdc"])
        self.assertNotIn("ata_smart_self_test_log", sent["sdc"])
        self.assertIn("ata_smart_attributes", sent["sdc"])
        self.assertIn("ata_smart_self_test_log", sent["sda"])  # other disks are untouched · остальные диски не тронуты
        ev = self.posted[0]["events"][0]
        self.assertEqual([d["dev"] for d in ev["disks"]], ["sda"])
        self.assertIn("sdc", [d["dev"] for d in ev["skipped"]])
        self.assertNotIn(["smartctl", "-t", "short", "/dev/sdc"], self.calls)
        self.a.cmd_tick(self.conf())
        res = {r["dev"]: r["state"] for r in self.posted[1]["events"][0]["results"]}
        self.assertEqual(res["sdc"], "unsupported")

    def test_broken_logs_setting(self):
        c = self.conf()
        self.assertTrue(self.a.broken_logs("Patriot P210 1024GB", c))
        self.assertFalse(self.a.broken_logs("Patriot Burst Elite", c))
        # EN: an empty setting does not match everything
        # RU: пустая настройка не совпадает со всем подряд
        self.assertFalse(self.a.broken_logs(None, c))
        with open(os.path.join(self.state, "agent.env"), "a") as f:
            f.write("HDD_BROKEN_LOG_MODELS=burst elite, , Foo X1\n")
        c = self.conf()
        self.assertTrue(self.a.broken_logs("Patriot Burst Elite", c))
        self.assertTrue(self.a.broken_logs("Patriot P210 128GB", c))
        self.assertFalse(self.a.broken_logs("WDC WD10EZEX-00WN4A0", c))

    def test_smartd_event_broken_logs(self):
        env = {"SMARTD_DEVICESTRING": "/dev/sda [SAT]", "SMARTD_FAILTYPE": "ErrorCount",
               "SMARTD_DEVICEINFO": "Patriot P210 128GB, S/N:TEST, FW:HDFED3.2, 128 GB"}
        os.environ.update(env)
        try:
            self.a.cmd_smartd(self.conf())
            self.assertEqual(self.posted, [])
            # EN: real problems still go through
            # RU: настоящие проблемы по-прежнему проходят
            os.environ["SMARTD_FAILTYPE"] = "Health"
            self.a.cmd_smartd(self.conf())
        finally:
            for k in env:
                os.environ.pop(k, None)
        self.assertEqual(self.posted[0]["events"][0]["failtype"], "Health")

    def test_smartd_event(self):
        os.environ.update(SMARTD_DEVICESTRING="/dev/sda [SAT]", SMARTD_FAILTYPE="CurrentPendingSector",
                          SMARTD_FULLMESSAGE="Device: /dev/sda [SAT], 2 Currently unreadable (pending) sectors")
        try:
            self.a.cmd_smartd(self.conf())
        finally:
            for k in ("SMARTD_DEVICESTRING", "SMARTD_FAILTYPE", "SMARTD_FULLMESSAGE"):
                os.environ.pop(k, None)
        self.assertEqual(self.posted[0]["kind"], "smartd")
        self.assertEqual(self.posted[0]["events"][0]["failtype"], "CurrentPendingSector")


if __name__ == "__main__":
    unittest.main()
