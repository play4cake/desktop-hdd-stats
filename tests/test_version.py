"""EN: One version for the server and the agent, --version, the agent log lines, the message texts (the PC in the first
   line, the disk with the tail of its serial number, old → new (+N), "👉 what to do", the next self-test) and the
   footer "desktop-hdd-stats X.Y.Z · PC". Reports of agent 1.4.0 keep format v1: older servers take them too, they
   just ignore the new field next_at.
RU: Одна версия у сервера и агента, --version, строки журнала агента, тексты сообщений (ПК в первой строке,
   диск с концом серийного номера, было → стало (+N), "👉 что делать", следующий самотест) и подпись
   "desktop-hdd-stats X.Y.Z · ПК". Отчёты агента 1.4.0 остаются в формате v1: более старые серверы их тоже принимают,
   просто не замечают новое поле next_at.
"""
import contextlib
import copy
import io
import re
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone

from hddstats import __main__ as server_main
from hddstats import __version__, texts
from hddstats.analyze import Event, Thresholds, compare
from hddstats.render import Renderer
from hddstats.report import parse_report
from hddstats.smart import parse

# EN: as a module: otherwise unittest would collect AgentTest a second time
# RU: модулем: иначе unittest собрал бы AgentTest второй раз
from . import test_agent
from .helpers import ROOT, sample, with_attr, with_temp
from .test_analyze import state

NOW = datetime(2026, 12, 21, 1, 17, tzinfo=timezone.utc)      # Monday 01:17 UTC · понедельник, 01:17 UTC
R = Renderer("UTC")
SIGN = f"desktop-hdd-stats {__version__}"
AGENT = str(ROOT / "agent" / "hdd-agent")


class OneVersionTest(unittest.TestCase):
    def test_agent_equals_server(self):
        with open(AGENT, encoding="utf-8") as f:
            src = f.read()
        self.assertEqual(re.search(r'^VERSION = "([^"]+)"', src, re.M).group(1), __version__)

    @unittest.skipUnless((ROOT / "CHANGELOG.md").exists(), "CHANGELOG.md is not copied into the image")
    def test_changelog_top(self):
        with open(ROOT / "CHANGELOG.md", encoding="utf-8") as f:
            top = next(ln for ln in f if ln.startswith("## "))
        self.assertEqual(top.strip(), f"## {__version__}")

    def test_agent_cli(self):
        for arg in ("--version", "version"):
            r = subprocess.run([sys.executable, AGENT, arg], capture_output=True, text=True, timeout=30)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, f"hdd-agent {__version__}\n", ""))

    def test_server_cli(self):
        for arg in ("--version", "version"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(server_main.main([arg]), 0)
            self.assertEqual(out.getvalue(), f"desktop-hdd-stats {__version__}\n")


class AgentLogTest(unittest.TestCase):
    """EN: Agent log: every line has the version; the first one is the command, the last one the summary.
    RU: Журнал агента: в каждой строке версия; первая строка - команда, последняя - сводка.
    """
    _A = test_agent.AgentTest
    setUp, tearDown, fake_run, conf = _A.setUp, _A.tearDown, _A.fake_run, _A.conf

    def tick(self, **kw):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.a.cmd_tick(self.conf(), **kw)
        return err.getvalue().splitlines()

    def test_every_line_has_version(self):
        lines = self.tick()
        self.assertTrue(lines)
        for ln in lines:
            self.assertTrue(ln.startswith(f"hdd-agent {__version__}: "), ln)
        self.assertEqual(lines[-1], f"hdd-agent {__version__}: tick: 3 disks (1 asleep, 0 not answering); "
                                    "events: selftest_started; sent 1 to example.invalid, spool empty")

    def test_offline_summary(self):
        self.a.post = lambda conf, body: (0, "URLError")
        self.tick()
        last = self.tick()[-1]
        self.assertTrue(last.endswith("; sent 0 to example.invalid; not sent (no connection URLError): "
                                      "2 in the spool, retry on the next run"), last)

    def test_first_line_is_mode(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            # EN: not root: "must run as root"; root (the image build): a tick on stubs
            # RU: не root: "must run as root"; root (сборка образа): tick на заглушках
            self.a.main(["tick"])
        self.assertEqual(err.getvalue().splitlines()[0],
                         f"hdd-agent {__version__}: tick: SMART snapshot of every disk, send the spool")

    def test_status_shows_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.a.cmd_status(self.conf())
        self.assertTrue(out.getvalue().startswith(f"hdd-agent {__version__}; PC: desktop-test"))

    def test_selftest_done_next_at_and_server_accepts(self):
        self.tick()                                                  # the self-test starts · самотест запускается
        done = sample("ata-wd-1t.json")
        done["ata_smart_self_test_log"]["extended"]["table"].insert(0, {
            "type": {"value": 1, "string": "Short offline"},
            "status": {"value": 0, "string": "Completed without error", "passed": True}, "lifetime_hours": 4484})
        self.disks["sda"] = done
        self.tick()
        ev = self.posted[1]["events"][0]
        self.assertEqual(ev["type"], "selftest_done")
        st = self.a.load_state()
        self.assertAlmostEqual(ev["next_at"], st["last_selftest_at"] + 86400, places=3)
        # EN: reports of agent 1.4.0 are still format v1, the server takes them (agent = the project version)
        # RU: отчёты агента 1.4.0 всё ещё в формате v1, сервер их принимает (agent = версия проекта)
        now = datetime.now(timezone.utc)
        for p in self.posted:
            rep = parse_report(copy.deepcopy(p), now, 1000)
            self.assertEqual(rep.agent, __version__)


class MessagesTest(unittest.TestCase):
    """EN: The PC in the first line; the disk with the tail of its serial; old → new (+N); 👉 what to do; the footer.
    RU: ПК в первой строке; диск с концом серийного номера; было → стало (+N); 👉 что делать; подпись.
    """

    def setUp(self):
        texts.set_lang("en")
        self.addCleanup(texts.set_lang, "en")
        self.base = sample("ata-wd-1t.json")
        self.prev = state(parse("sda", self.base))

    def test_problems_summary(self):
        ev, _ = compare(self.prev, parse("sda", with_temp(with_attr(self.base, 197, 2), 57)), Thresholds(55, 50))
        lines = R.problems("desktop-1", ev, NOW, NOW).splitlines()
        self.assertEqual(lines, [
            "🚨 <b>SMART: serious disk problem</b> · desktop-1",
            "🔴 sda WD10EZEX-00WN4A0 SN …AL0005: pending sectors (197) 0 → 2 (+2)",
            "🟡 sda WD10EZEX-00WN4A0 SN …AL0005: overheat 57° (limit 55°)",
            "👉 copy the important data off the disk, then run a long self-test (smartctl -t long); "
            "check the airflow over the disk and the dust in the case",
            f"<i>{SIGN} · desktop-1 · smart-alert · 01:17</i>"])

    def test_problems_summary_russian(self):
        texts.set_lang("ru")
        ev, _ = compare(self.prev, parse("sda", with_attr(self.base, 197, 2)), Thresholds(55, 50))
        lines = R.problems("desktop-1", ev, NOW, NOW).splitlines()
        self.assertEqual(lines[0], "🚨 <b>SMART: серьёзная проблема с диском</b> · desktop-1")
        self.assertEqual(lines[1], "🔴 sda WD10EZEX-00WN4A0 №…AL0005: ожидающие сектора (197) 0 → 2 (+2)")
        self.assertEqual(lines[2], "👉 скопируйте важные данные с диска, затем длинный самотест (smartctl -t long)")

    def test_crc_delta_and_cable_todo(self):
        ev, _ = compare(self.prev, parse("sda", with_attr(self.base, 199, 5)), Thresholds(55, 50))
        t = R.problems("desktop-2", ev, NOW, NOW)
        self.assertIn("cable/port CRC errors (199) 0 → 5 (+5)", t)
        self.assertIn("\n👉 reseat or replace the SATA cable, try another port\n", t)

    def test_same_hint_once(self):
        ev = [Event("attr_growth", "critical", "a", todo="copy"), Event("attr_growth", "critical", "b", todo="copy")]
        self.assertEqual(R.problems("h", ev, NOW, NOW).count("copy"), 1)

    def test_selftest_done_next_and_todo(self):
        rows = [("✅", "sda x", None), ("❌", "sdb y", "Completed: read failure")]
        t = R.selftest_done("desktop-1", "short", rows, NOW, NOW, NOW + timedelta(days=7))
        self.assertTrue(t.startswith("⚠️ <b>SMART: short self-test — issues: 1 of 2</b> · desktop-1\n"))
        self.assertIn("\n👉 copy the important data off the disk", t)
        self.assertIn("\nnext self-test ~Mon 28.12 01:17\n", t)
        self.assertTrue(t.endswith(f"<i>{SIGN} · desktop-1 · short-report · 01:17</i>"))
        # EN: agents before 1.4.0 send no next_at: no such line, the rest as before
        # RU: агенты до 1.4.0 не присылают next_at: такой строки нет, остальное как раньше
        t = R.selftest_done("desktop-1", "short", rows[:1], NOW, NOW)
        self.assertNotIn("next self-test", t)
        self.assertNotIn("👉", t)

    def test_smartd_todo(self):
        t = R.smartd("desktop-1", "/dev/sda [SAT]", "CurrentPendingSector", "2 Currently unreadable", NOW, NOW)
        self.assertTrue(t.startswith("🚨 <b>smartd: /dev/sda [SAT]</b> (CurrentPendingSector) · desktop-1\n"))
        self.assertIn("\n👉 copy the important data", t)
        t = R.smartd("desktop-1", "/dev/sdb [SAT]", "Strange", "x", NOW, NOW)
        self.assertIn("\n👉 details: sudo smartctl -x /dev/sdb on this PC\n", t)
        self.assertTrue(t.endswith(f"<i>{SIGN} · desktop-1 · smartd · 01:17</i>"))

    def test_kernel_quiet_and_disk_missing(self):
        t = R.kernel_errors("desktop-3", 3, {"sdb": 2, "ata5.00": 1}, ["x"], NOW, NOW, timedelta(hours=1))
        self.assertTrue(t.startswith("⚠️ <b>Kernel: disk I/O errors — 3</b> · desktop-3\nsdb ×2, ata5.00 ×1"))
        self.assertIn("journalctl -k (the next such message comes no earlier than in 60 min)", t)
        t = R.disk_changes("desktop-3", [Event("disk_missing", "warning", "❓ disk missing: sde")], NOW, NOW)
        self.assertTrue(t.startswith("💽 <b>Disks: changes</b> · desktop-3\n"))
        self.assertIn("\n👉 check the data and power cables of the disk, try another port\n", t)

    def test_send_test_signed(self):
        self.assertTrue(R.test_message(NOW, host="server-1").endswith(f"<i>{SIGN} · server-1 · send-test · 01:17</i>"))


if __name__ == "__main__":
    unittest.main()
