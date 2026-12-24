import unittest

from hddstats.smart import parse

from .helpers import sample, standby_sample, with_attr


class SmartParseTest(unittest.TestCase):
    def test_wd_hdd(self):
        s = parse("sda", sample("ata-wd-1t.json"))
        self.assertEqual(s.protocol, "ATA")
        self.assertEqual(s.model, "WDC WD10EZEX-00WN4A0")
        self.assertEqual(s.serial, "TESTSERIAL0005")
        self.assertEqual(s.key, "WDC WD10EZEX-00WN4A0|TESTSERIAL0005")
        self.assertEqual(s.temperature, 27)
        self.assertEqual(s.power_on_hours, 4484)
        self.assertEqual(s.realloc, 0)
        self.assertEqual(s.pending, 0)
        self.assertTrue(s.smart_passed)
        self.assertEqual(s.rotation_rate, 7200)
        self.assertFalse(s.is_ssd)
        self.assertEqual(s.short_minutes, 2)
        self.assertEqual(s.extended_minutes, 124)
        self.assertEqual(s.interface_speed, "6.0 Gb/s")
        self.assertEqual(s.interface_speed_bps, 6_000_000_000)
        self.assertGreater(len(s.selftests), 1)
        self.assertTrue(s.selftests[0].passed)
        self.assertEqual(s.selftests[0].lifetime_hours, 4451)
        self.assertIn(194, s.attrs)
        self.assertEqual(s.attrs[194]["raw"], 27)
        self.assertEqual(s.ata_errors, 0)

    def test_old_ide_seagate(self):
        s = parse("sda", sample("ata-ide-seagate-320g.json"))
        self.assertEqual(s.model, "ST3320620A")
        self.assertIsNone(s.rotation_rate)           # old IDE disk reports no rotation rate
        self.assertFalse(s.is_ssd)
        self.assertEqual(s.temperature, 34)
        self.assertEqual(s.power_on_hours, 7794)

    def test_seagate_packed_hours(self):
        # Seagate packs the raw value of attribute 9 ("7030 (53 190 0)"): power_on_time.hours is used
        s = parse("sde", sample("ata-seagate-4t-a.json"))
        self.assertEqual(s.power_on_hours, 7030)
        self.assertEqual(s.temperature, 37)                         # temperature.current (SCT), not 194 (36)
        self.assertEqual(s.data_written_bytes, 11336368045 * 512)   # Total_LBAs_Written

    def test_sata_ssd(self):
        s = parse("sdc", sample("ata-ssd-patriot-128g.json"))
        self.assertTrue(s.is_ssd)
        # P210: garbage in Device Statistics (temperature.current = -109) -> temperature from attribute 194,
        # and endurance_used (77, from the same Device Statistics) is not used
        self.assertEqual(s.temperature, 30)
        self.assertIsNone(s.percentage_used)
        self.assertEqual(s.data_written_bytes, 15090 * (32 << 20))  # Host_Writes_32MiB
        self.assertEqual(s.selftests, [])

    def test_nvme(self):
        s = parse("nvme0n1", sample("nvme-hp-512g.json"))
        self.assertEqual(s.protocol, "NVMe")
        self.assertTrue(s.is_ssd)
        self.assertEqual(s.temperature, 33)
        self.assertEqual(s.power_on_hours, 10278)
        self.assertEqual(s.power_cycles, 1547)
        self.assertEqual(s.percentage_used, 1)
        self.assertEqual(s.nvme_media_errors, 0)
        self.assertEqual(s.nvme_unsafe_shutdowns, 516)
        self.assertEqual(s.data_written_bytes, 27485903 * 512000)
        self.assertEqual(s.nvme_available_spare, 100)
        self.assertEqual(s.nvme_spare_threshold, 25)
        self.assertEqual(s.attrs, {})
        self.assertIsNone(s.realloc)
        self.assertEqual(s.selftests[0].passed, None)  # "Aborted: Self-test command" is not a disk error

    def test_sata_ssd_wear_trusted_with_sane_devstat(self):
        j = sample("ata-ssd-patriot-128g.json")
        j["temperature"]["current"] = 31
        s = parse("sdc", j)
        self.assertEqual(s.temperature, 31)
        self.assertEqual(s.percentage_used, 77)       # Device Statistics looks fine -> endurance_used is used

    def test_temperature_out_of_range(self):
        j = sample("ata-ssd-patriot-128g.json")
        j["temperature"]["current"] = 0
        self.assertEqual(parse("sdc", j).temperature, 30)         # 0 °C is not a reading, use 194
        j = with_attr(j, 194, 200)
        self.assertIsNone(parse("sdc", j).temperature)            # 194 is garbage too -> better empty

    def test_error_log_broken_header(self):
        # P210: broken Extended Error Log header - no count, or 65522 with "No Errors Logged"
        j = sample("ata-ssd-patriot-128g.json")
        j["ata_smart_error_log"] = {"extended": {"revision": 102, "sectors": 64}}
        self.assertIsNone(parse("sdc", j).ata_errors)
        j["ata_smart_error_log"] = {"extended": {"revision": 102, "sectors": 64, "count": 65522}}
        self.assertIsNone(parse("sdc", j).ata_errors)
        j["ata_smart_error_log"] = {"extended": {"revision": 102, "sectors": 64}, "summary": {"revision": 1, "count": 0}}
        self.assertEqual(parse("sdc", j).ata_errors, 0)           # broken extended -> summary
        j["ata_smart_error_log"] = {"extended": {"revision": 1, "sectors": 6, "count": 1106,
                                                 "table": [{"error_number": 1106, "lifetime_hours": 0}]}}
        self.assertEqual(parse("sdc", j).ata_errors, 1106)        # real entries -> the count is right

    def test_selftest_hours_unwrapped_after_65535(self):
        # power-on hours 85 853, 16-bit 20 313 and 15 218 in the self-test log
        j = sample("ata-wd-1t.json")
        j["power_on_time"]["hours"] = 85853
        tab = j["ata_smart_self_test_log"]["extended"]["table"]
        tab[0]["lifetime_hours"], tab[1]["lifetime_hours"] = 20313, 15218
        s = parse("sdb", j)
        self.assertEqual(s.selftests[0].lifetime_hours, 85849)
        self.assertEqual(s.selftests[1].lifetime_hours, 80754)
        tab[0]["lifetime_hours"] = (85853 + 5) % 65536                    # 5 h ahead of the counter
        self.assertEqual(parse("sdb", j).selftests[0].lifetime_hours, 85858)
        self.assertEqual(parse("sda", sample("ata-wd-1t.json")).selftests[0].lifetime_hours, 4451)  # < 65 536: unchanged

    def test_standby(self):
        s = parse("sdz", standby_sample("sdz"))
        self.assertTrue(s.standby)
        self.assertIsNone(s.temperature)
        self.assertIsNone(s.smart_passed)
        self.assertIsNone(s.key)                      # no serial number, no key

    def test_garbage_does_not_crash(self):
        s = parse("sdx", {"smartctl": {"exit_status": 2}, "temperature": {"current": "x"},
                          "ata_smart_attributes": {"table": [{"id": "bad"}, {"name": "no id"}]}})
        self.assertIsNone(s.temperature)
        self.assertEqual(s.attrs, {})


if __name__ == "__main__":
    unittest.main()
