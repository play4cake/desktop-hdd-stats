import copy
import json
import unittest

from hddstats import texts
from hddstats.analyze import Thresholds, compare
from hddstats.smart import parse

from .helpers import sample, standby_sample, with_attr, with_temp

TH = Thresholds(55, 50)


def state(s) -> dict:
    """EN: disks row after storing snapshot s (only the fields compare reads; attrs as JSONB, with str keys).
    RU: Строка disks после сохранения снимка s (только поля, которые читает compare; attrs как JSONB, с ключами str).
    """
    return {f: getattr(s, f) for f in ("realloc", "pending", "offline_unc", "reported_unc", "crc", "ata_errors",
                                       "nvme_media_errors", "smart_passed", "nvme_critical_warning",
                                       "percentage_used", "nvme_available_spare", "interface_speed_bps",
                                       "nvme_unsafe_shutdowns", "nvme_err_log_entries")} | {
        "overheat": False, "attrs": json.loads(json.dumps({str(k): v for k, v in s.attrs.items()}))}


def with_norm(j: dict, attr_id: int, value: int, when_failed: str = "") -> dict:
    """EN: Copy of a sample with another normalized value of an ATA attribute.
    RU: Копия примера с другим нормализованным значением ATA-атрибута.
    """
    j = copy.deepcopy(j)
    for a in j["ata_smart_attributes"]["table"]:
        if a["id"] == attr_id:
            a["value"], a["when_failed"] = value, when_failed
    return j


def with_link(j: dict, gbps10: int) -> dict:
    """EN: Copy of a sample with another current SATA speed (in tenths of Gb/s: 60, 30, 15).
    RU: Копия примера с другой текущей скоростью SATA (в десятых долях Gb/s: 60, 30, 15).
    """
    j = copy.deepcopy(j)
    j["interface_speed"]["current"] = {"string": f"{gbps10 / 10:.1f} Gb/s", "units_per_second": gbps10,
                                       "bits_per_unit": 100000000}
    return j


def with_nvme(j: dict, **kw) -> dict:
    return dict(j, nvme_smart_health_information_log=dict(j["nvme_smart_health_information_log"], **kw))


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
        self.assertEqual(ev[0].message, "sda WD10EZEX-00WN4A0 №…AL0005: ожидающие сектора (197) 0 → 2 (+2)")
        self.assertEqual(ev[0].todo, "скопируйте важные данные с диска, затем длинный самотест (smartctl -t long)")
        ev, _ = compare(self.prev, parse("sda", with_temp(self.base, 56)), TH)
        self.assertEqual(ev[0].message, "sda WD10EZEX-00WN4A0 №…AL0005: перегрев 56° (порог 55°)")

    def test_crc_growth_is_warning(self):
        ev, _ = compare(self.prev, parse("sda", with_attr(self.base, 199, 5)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_growth", "warning")])

    def test_decrease_is_ignored(self):
        prev = dict(self.prev, crc=10)
        ev, _ = compare(prev, parse("sda", self.base), TH)
        self.assertEqual(ev, [])

    def test_first_seen_no_growth(self):
        ev, _ = compare(None, parse("sda", with_attr(self.base, 5, 8)), TH)
        self.assertEqual(ev, [])                    # baseline value, not growth · исходное значение, а не рост

    def test_overheat_hysteresis(self):
        ev, f = compare(self.prev, parse("sda", with_temp(self.base, 56)), TH)
        self.assertEqual([e.kind for e in ev], ["overheat"])
        self.assertTrue(f["overheat"])
        hot = dict(self.prev, overheat=True)
        # EN: between 50 and 55: no events
        # RU: между 50 и 55: событий нет
        ev, f = compare(hot, parse("sda", with_temp(self.base, 53)), TH)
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

    # --- other signs of HDD / SSD / NVMe trouble · другие признаки неполадок HDD / SSD / NVMe ---
    def seagate(self):
        j = sample("ata-seagate-4t-a.json")
        return j, state(parse("sdc", j))

    def test_seagate_cmd_timeout_packed(self):
        j, prev = self.seagate()
        ev, _ = compare(prev, parse("sdc", with_attr(j, 188, 4295032835)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_growth", "warning")])
        self.assertIn("command timeouts (188) 1/1/2 → 1/1/3 — cable, power or controller", ev[0].message)
        texts.set_lang("ru")
        ev, _ = compare(prev, parse("sdc", with_attr(j, 188, 4295032835)), TH)
        self.assertIn("таймауты команд (188) 1/1/2 → 1/1/3 — кабель, питание или контроллер", ev[0].message)

    def test_spin_retry_and_end_to_end(self):
        j, prev = self.seagate()
        ev, _ = compare(prev, parse("sdc", with_attr(with_attr(j, 10, 1), 184, 2)), TH)
        self.assertEqual(sorted((e.details["attr"], e.severity) for e in ev), [(10, "warning"), (184, "critical")])

    def test_seagate_noisy_counters_ignored(self):
        j, prev = self.seagate()
        noisy = with_attr(with_attr(with_attr(with_attr(j, 1, 999999999), 7, 99999999), 195, 999999999), 192, 500)
        ev, _ = compare(prev, parse("sdc", noisy), TH)
        # EN: 1/7/195 always grow on Seagate, 192 = normal shutdowns
        # RU: 1/7/195 у Seagate растут всегда, 192 = обычные выключения
        self.assertEqual(ev, [])

    def test_attr_202_only_by_name(self):
        j = sample("ata-ide-seagate-320g.json")
        prev = state(parse("sdb", j))
        ev, _ = compare(prev, parse("sdb", with_attr(j, 202, 3)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_growth", "warning")])
        self.assertIn("data address mark errors (202) 0 → 3", ev[0].message)
        renamed = copy.deepcopy(j)
        for a in renamed["ata_smart_attributes"]["table"]:
            if a["id"] == 202:
                a["name"] = "Percent_Lifetime_Remain"
        prev2 = state(parse("sdb", renamed))
        ev, _ = compare(prev2, parse("sdb", with_attr(renamed, 202, 3)), TH)
        self.assertEqual(ev, [])

    def test_attr_failing_once(self):
        j, prev = self.seagate()
        bad = with_norm(j, 5, 10, "now")
        ev, _ = compare(prev, parse("sdc", bad), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_failing", "critical")])
        self.assertIn("attribute 5 Reallocated_Sector_Ct reached its threshold (10 ≤ 10)", ev[0].message)
        ev, _ = compare(state(parse("sdc", bad)), parse("sdc", bad), TH)
        self.assertEqual(ev, [])                    # already reported · уже сообщили
        ev, _ = compare(None, parse("sdc", bad), TH)
        # EN: a new disk is reported too
        # RU: о новом диске тоже сообщаем
        self.assertEqual([e.kind for e in ev], ["attr_failing"])

    def test_temperature_attr_at_threshold_is_overheat_only(self):
        j, prev = self.seagate()
        ev, _ = compare(prev, parse("sdc", with_temp(with_norm(j, 190, 40), 56)), TH)
        self.assertEqual([e.kind for e in ev], ["overheat"])

    def test_failed_in_past(self):
        j, prev = self.seagate()
        ev, _ = compare(prev, parse("sdc", with_norm(j, 7, 46, "past")), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("attr_failed_past", "warning")])

    def test_link_speed_drop_and_restore(self):
        j, prev = self.seagate()
        ev, _ = compare(prev, parse("sdc", with_link(j, 15)), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("link_speed_drop", "warning")])
        self.assertIn("SATA link 6.0 Gb/s → 1.5 Gb/s — cable or port", ev[0].message)
        slow = state(parse("sdc", with_link(j, 15)))
        ev, _ = compare(slow, parse("sdc", j), TH)
        self.assertEqual([(e.kind, e.severity) for e in ev], [("link_speed_restored", "info")])

    def test_ssd_spare_blocks_used(self):
        j = sample("ata-ssd-patriot-128g.json")
        prev = state(parse("sda", j))
        ev, _ = compare(prev, parse("sda", with_attr(with_attr(j, 161, 70), 160, 1)), TH)
        self.assertEqual(sorted((e.kind, e.severity) for e in ev),
                         [("attr_growth", "critical"), ("ssd_spare_used", "warning")])

    def test_nvme_power_loss_and_error_log(self):
        nv = sample("nvme-hp-512g.json")
        prev = state(parse("nvme0n1", nv))
        ev, _ = compare(prev, parse("nvme0n1", with_nvme(nv, unsafe_shutdowns=517, num_err_log_entries=36)), TH)
        self.assertEqual(sorted((e.details["field"], e.severity) for e in ev),
                         [("nvme_err_log_entries", "info"), ("nvme_unsafe_shutdowns", "warning")])

    def test_nvme_critical_warning_decoded(self):
        nv = sample("nvme-hp-512g.json")
        ev, _ = compare(state(parse("nvme0n1", nv)), parse("nvme0n1", with_nvme(nv, critical_warning=0x0c)), TH)
        self.assertEqual(len(ev), 1)
        self.assertIn("0x0c — reliability degraded, read-only", ev[0].message)

    def test_sata_ssd_wear_from_life_attr(self):
        j = copy.deepcopy(sample("ata-ssd-patriot-128g.json"))
        j.pop("endurance_used", None)
        j["ata_smart_attributes"]["table"].append(
            {"id": 231, "name": "SSD_Life_Left", "value": 88, "worst": 88, "thresh": 10, "when_failed": "",
             "flags": {"prefailure": False}, "raw": {"value": 88, "string": "88"}})
        self.assertEqual(parse("sda", j).percentage_used, 12)
        # EN: 202 on an HDD is not "life left": no wear
        # RU: 202 у HDD - это не "остаток ресурса": износа нет
        hdd = sample("ata-ide-seagate-320g.json")
        self.assertIsNone(parse("sdb", hdd).percentage_used)


if __name__ == "__main__":
    unittest.main()
