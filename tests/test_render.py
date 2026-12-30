import unittest
from datetime import datetime, timedelta, timezone

from hddstats import __version__, texts
from hddstats.analyze import Event
from hddstats.render import Renderer

NOW = datetime(2026, 12, 21, 1, 17, tzinfo=timezone.utc)      # Monday 01:17 UTC · понедельник, 01:17 UTC
R = Renderer("UTC")
R4 = Renderer("Asia/Dubai")                                   # UTC+4, no DST · UTC+4, без летнего времени
# EN: the footer starts with the service and its version
# RU: подпись начинается с сервиса и его версии
SIGN = f"desktop-hdd-stats {__version__}"


class RenderTest(unittest.TestCase):
    def setUp(self):
        texts.set_lang("en")
        self.addCleanup(texts.set_lang, "en")

    def test_size(self):
        self.assertEqual(R.size(1000204886016), "1T")
        self.assertEqual(R.size(4000787030016), "4T")
        self.assertEqual(R.size(512110190592), "512G")
        self.assertEqual(R.size(320072933376), "320G")
        self.assertEqual(R.size(128035676160), "128G")
        self.assertEqual(R.size(None), "?")

    def test_row(self):
        d = {"device": "sda", "model": "WDC WD10EZEX-00WN4A0", "size_bytes": 1000204886016, "temperature": 29,
             "power_on_hours": 4484}
        self.assertEqual(R.row(d), "sda WD10EZEX-00WN4A0   1T 29° 4.4k h")
        d2 = dict(d, device="sdf", model="ST4000VX007-2DT166", size_bytes=4000787030016, temperature=31,
                  power_on_hours=36193, pending=2)
        self.assertEqual(R.row(d2), "sdf ST4000VX007-2DT1   4T 31° 36.1k h pend.2")
        self.assertTrue(R.row_has_problem(d2))

    def test_selftest_done_ok(self):
        rows = [("✅", "sda WD10EZEX-00WN4A0   1T 29° 4.4k h", None)] * 6
        t = R.selftest_done("desktop-1", "short", rows, NOW, NOW)
        self.assertTrue(t.startswith("✅ <b>SMART: short self-test — 6/6 passed</b>"))
        self.assertTrue(t.endswith(f"<i>{SIGN} · desktop-1 · short-report · 01:17</i>"))
        self.assertIn("</pre>\n🟢 desktop-1 is online\n<i>", t)
        self.assertNotIn("🕓", t)

    def test_selftest_done_problems_and_late(self):
        rows = [("✅", "sda x", None), ("❌", "sdb <y>", "Completed: read failure")]
        t = R.selftest_done("desktop-2", "short", rows, NOW - timedelta(hours=3), NOW)
        self.assertIn("issues: 1 of 2", t)
        self.assertIn("sdb &lt;y&gt;", t)                    # HTML escaped · HTML экранирован
        self.assertIn("   └ Completed: read failure", t)
        # EN: previous day
        # RU: предыдущий день
        self.assertTrue(t.startswith("🕓 <i>collected Sun 20.12 22:17, delivered late</i>"))

    def test_selftest_started(self):
        t = R.selftest_started("desktop-1", "short", NOW, 2, 5, ["sda", "sdb"], [("nvme0n1", "excluded (NVMe)")], NOW)
        self.assertIn("\n🟢 desktop-1 is online\n<i>", t)
        self.assertIn("▶️ <b>SMART: short self-test running</b>", t)
        self.assertIn("01:17 → ~01:19 · result ~01:22", t)
        self.assertIn("⏭ nvme0n1 — excluded (NVMe)", t)

    def test_display_timezone(self):
        t = R4.selftest_done("desktop-1", "short", [("✅", "sda x", None)], NOW - timedelta(hours=3), NOW)
        self.assertTrue(t.startswith("🕓 <i>collected Mon 21.12 02:17, delivered late</i>"))
        self.assertTrue(t.endswith("· short-report · 05:17</i>"))

    def test_problems_header(self):
        t = R.problems("h", [Event("attr_growth", "critical", "sda: pending 0 → 2")], NOW, NOW)
        self.assertTrue(t.startswith("🚨 <b>SMART: serious disk problem</b>"))
        t = R.problems("h", [Event("overheat", "warning", "sda: overheat 56°")], NOW, NOW)
        self.assertTrue(t.startswith("⚠️ <b>SMART: disk warnings</b>"))

    def test_test_message_footer(self):
        t = R.test_message(NOW, host="server-1")
        self.assertTrue(t.endswith(f"<i>{SIGN} · server-1 · send-test · 01:17</i>"))

    def test_russian(self):
        texts.set_lang("ru")
        d = {"device": "sdf", "model": "ST4000VX007-2DT166", "size_bytes": 4000787030016, "temperature": 31,
             "power_on_hours": 36193, "pending": 2}
        self.assertEqual(R.row(d), "sdf ST4000VX007-2DT1   4T 31° 36.1k ч ожид.2")
        t = R.problems("h", [Event("attr_growth", "critical", "x")], NOW, NOW)
        self.assertTrue(t.startswith("🚨 <b>SMART: серьёзная проблема с диском</b>"))
        t = R4.selftest_done("h", "short", [("✅", "sda x", None), ("❌", "sdb y", None)], NOW - timedelta(hours=3), NOW)
        self.assertTrue(t.startswith("🕓 <i>собрано Пн 21.12 02:17, доставлено с опозданием</i>\n"
                                     "⚠️ <b>SMART: короткий самотест — замечаний: 1 из 2</b>"))
        t = R.selftest_started("h", "short", NOW, 2, 5, ["sda"], [("nvme0n1", "excluded (NVMe)")], NOW)
        self.assertIn("▶️ <b>SMART: короткий самотест идёт</b>", t)
        self.assertIn("⏭ nvme0n1 — исключён (NVMe)", t)   # agent reason translated · причина от агента переведена

    def test_unknown_language_rejected(self):
        with self.assertRaises(ValueError):
            texts.set_lang("de")


if __name__ == "__main__":
    unittest.main()
