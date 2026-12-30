import gzip
import json
import time
import unittest
from datetime import datetime, timezone

from hddstats.report import BadReport, decode_body, parse_report

from .helpers import report, sample


def now():
    return datetime.now(timezone.utc)


class ReportTest(unittest.TestCase):
    def test_gzip_roundtrip(self):
        p = report(disks={"sda": sample("ata-wd-1t.json")}, new_boot=True, info={"os": "Ubuntu", "evil": "x"})
        body = gzip.compress(json.dumps(p).encode())
        rep = parse_report(decode_body(body, "gzip"), now(), len(body))
        self.assertEqual(rep.host, "desktop-test")
        self.assertEqual(rep.disks[0][0], "sda")
        self.assertTrue(rep.boot_new)
        self.assertEqual(rep.boot_info, {"os": "Ubuntu"})  # unknown info keys dropped · неизвестные ключи info отброшены

    def test_zip_bomb(self):
        body = gzip.compress(b"{" + b" " * (30 << 20) + b"}")
        with self.assertRaises(BadReport) as cm:
            decode_body(body, "gzip")
        self.assertEqual(cm.exception.code, 413)

    def test_bad_encoding_and_json(self):
        with self.assertRaises(BadReport):
            decode_body(b"{}", "br")
        with self.assertRaises(BadReport):
            decode_body(b"not json", None)
        with self.assertRaises(BadReport):
            decode_body(b"[1]", None)

    def test_time_window(self):
        with self.assertRaises(BadReport) as cm:
            parse_report(report(collected_at=time.time() - 60 * 86400), now(), 1)
        self.assertEqual(cm.exception.code, 422)
        with self.assertRaises(BadReport):
            parse_report(report(collected_at=time.time() + 3600), now(), 1)

    def test_bad_fields(self):
        for bad in ({"host": "Bad Host"}, {"kind": "wat"}, {"id": "x"}, {"v": 2},
                    {"disks": [{"dev": "../etc", "smartctl": {}}]},
                    {"disks": [{"dev": "sda", "smartctl": {}}, {"dev": "sda", "smartctl": {}}]},
                    {"events": [{"type": "rm -rf"}]}):
            with self.subTest(bad=bad), self.assertRaises(BadReport):
                parse_report(report() | bad, now(), 1)

    def test_smartd_needs_event(self):
        with self.assertRaises(BadReport):
            parse_report(report(kind="smartd"), now(), 1)
        rep = parse_report(report(kind="smartd", events=[{"type": "smartd", "device": "/dev/sda"}]), now(), 1)
        self.assertEqual(rep.kind, "smartd")


if __name__ == "__main__":
    unittest.main()
