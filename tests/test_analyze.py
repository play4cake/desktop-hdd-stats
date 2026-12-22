import unittest

from hddstats import texts
from hddstats.analyze import Thresholds, compare
from hddstats.smart import parse

from .helpers import sample, standby_sample, with_attr, with_temp

TH = Thresholds(55, 50)


def state(s) -> dict:
    """disks row after storing snapshot s (only the fields compare reads)."""
    return {f: getattr(s, f) for f in ("realloc", "pending", "offline_unc", "reported_unc", "crc", "ata_errors",
                                       "nvme_media_errors", "smart_passed", "nvme_critical_warning",
                                       "percentage_used", "nvme_available_spare")} | {"overheat": False}


class AnalyzeTest(unittest.TestCase):
    def setUp(self):
        texts.set_lang("en")
        self.addCleanup(texts.set_lang, "en")
        self.base = sample("ata-wd-1t.json")
        self.prev = state(parse("sda", self.base))

    def test_no_change_no_events(self):
        ev, flags = compare(self.prev, parse("sda", self.base), TH)
        self.assertEqual(ev, [])
        self.assertFalse(flags["overheat"])

    def test_pending_growth_is_critical(self):
        ev, _ = compare(self.prev, parse("sda", with_attr(self.base, 197, 2)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_growth", "critical")])
        self.assertIn("pending sectors (197) 0 → 2", ev[0].message)
        self.assertIn("sda WD10EZEX-00WN4A0", ev[0].message)

    def test_messages_in_russian(self):
        texts.set_lang("ru")
        ev, _ = compare(self.prev, parse("sda", with_attr(self.base, 197, 2)), TH)
        self.assertEqual(ev[0].message, "sda WD10EZEX-00WN4A0: ожидающие сектора (197) 0 → 2")
        ev, _ = compare(self.prev, parse("sda", with_temp(self.base, 56)), TH)
        self.assertEqual(ev[0].message, "sda WD10EZEX-00WN4A0: перегрев 56° (порог 55°)")

    def test_crc_growth_is_warning(self):
        ev, _ = compare(self.prev, parse("sda", with_attr(self.base, 199, 5)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_growth", "warning")])

    def test_decrease_is_ignored(self):
        prev = dict(self.prev, crc=10)
        ev, _ = compare(prev, parse("sda", self.base), TH)
        self.assertEqual(ev, [])

    def test_first_seen_no_growth(self):
        ev, _ = compare(None, parse("sda", with_attr(self.base, 5, 8)), TH)
        self.assertEqual(ev, [])                    # baseline value, not growth

    def test_overheat_hysteresis(self):
        ev, f = compare(self.prev, parse("sda", with_temp(self.base, 56)), TH)
        self.assertEqual([e.kind for e in ev], ["overheat"])
        self.assertTrue(f["overheat"])
        hot = dict(self.prev, overheat=True)
        ev, f = compare(hot, parse("sda", with_temp(self.base, 53)), TH)   # between 50 and 55: no events
        self.assertEqual(ev, [])
        self.assertTrue(f["overheat"])
        ev, f = compare(hot, parse("sda", with_temp(self.base, 49)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("overheat_clear", "info")])
        self.assertFalse(f["overheat"])

    def test_health_failed(self):
        j = dict(self.base, smart_status={"passed": False})
        ev, _ = compare(self.prev, parse("sda", j), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("health_failed", "critical")])

    def test_standby_keeps_flags(self):
        ev, f = compare(dict(self.prev, overheat=True), parse("sda", standby_sample("sda")), TH)
        self.assertEqual(ev, [])
        self.assertTrue(f["overheat"])

    def test_ssd_wear_step(self):
        nv = sample("nvme-hp-512g.json")
        prev = state(parse("nvme0n1", nv)) | {"percentage_used": 79}
        nv2 = dict(nv, nvme_smart_health_information_log=dict(nv["nvme_smart_health_information_log"], percentage_used=81))
        ev, _ = compare(prev, parse("nvme0n1", nv2), TH)
        self.assertEqual([e.kind for e in ev], ["ssd_wear"])

    def test_nvme_media_errors_growth(self):
        nv = sample("nvme-hp-512g.json")
        prev = state(parse("nvme0n1", nv))
        nv2 = dict(nv, nvme_smart_health_information_log=dict(nv["nvme_smart_health_information_log"], media_errors=3))
        ev, _ = compare(prev, parse("nvme0n1", nv2), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_growth", "critical")])


if __name__ == "__main__":
    unittest.main()
