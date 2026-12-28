"""Alert gateway (TV_URL / TV_TOKEN) in the Telegram client: what goes through it, what goes direct, the fallback.

The gateway and the Bot API are local HTTP stubs; the real Telegram is never touched.
"""
import http.server
import json
import threading
import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote_plus

from hddstats import __version__, texts
from hddstats.telegram import Telegram, TgError


class Stub:
    """POST stub: answers with `code`, remembers (path, Authorization header, body)."""

    def __init__(self, code=200, body=b'{"ok":true,"result":{"message_id":77}}'):
        self.code, self.body, self.got = code, body, []
        stub = self

        class Hd(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                stub.got.append((self.path, self.headers.get("Authorization"), self.rfile.read(n)))
                self.send_response(stub.code)
                self.end_headers()
                self.wfile.write(stub.body)

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hd)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


SIGN = f"desktop-hdd-stats {__version__}"
TEXT = f"🚨 <b>smartd: /dev/sda</b>\ntext\n<i>{SIGN} · desktop-1 · smartd · 12:00</i>"
OLD_TEXT = "🚨 <b>smartd: /dev/sda</b>\ntext\n<i>desktop-1 · desktop-hdd-stats · smartd · 12:00</i>"   # before 1.4.0


class VisorTest(unittest.TestCase):
    def setUp(self):
        texts.set_lang("en")
        self.tg_api, self.visor = Stub(), Stub(202, b'{"id":"x"}')
        self.addCleanup(self.tg_api.close)
        self.addCleanup(self.visor.close)

    def tg(self, visor_url=None, token="1:a"):
        return Telegram(token, "-1" if token else "", api=self.tg_api.url, timeout=5,
                        visor_url=self.visor.url if visor_url is None else visor_url, visor_token="k" * 20)

    def test_alert_via_visor_from_pc(self):
        now = datetime.now(timezone.utc)
        self.assertIsNone(self.tg().send(TEXT, kind="smartd", host="desktop-1", created=now))
        path, auth, raw = self.visor.got[0]
        body = json.loads(raw)
        self.assertEqual((path, auth), ("/v1/send", "Bearer " + "k" * 20))
        # service with the version: the gateway signs "desktop-hdd-stats 1.4.0 · desktop-1"
        self.assertEqual((body["service"], body["host"], body["level"]), (SIGN, "desktop-1", "warn"))
        self.assertEqual(body["text"], "🚨 <b>smartd: /dev/sda</b>\ntext")   # our footer removed: the gateway signs
        self.assertAlmostEqual(body["ts"], now.timestamp(), places=3)
        self.assertEqual(self.tg_api.got, [])

    def test_selftest_progress_direct_for_delete(self):
        mid = self.tg().send(TEXT, kind="selftest_started", host="desktop-1")
        self.assertEqual(mid, 77)                                        # message_id is needed to delete it later
        self.assertEqual(self.visor.got, [])
        self.assertIn("/bot1:a/sendMessage", self.tg_api.got[0][0])

    def test_rejected_key_goes_direct(self):
        self.visor.code = 401
        self.assertEqual(self.tg().send(TEXT, kind="smartd", host="desktop-1"), 77)
        # direct: with our own footer
        self.assertIn(f"<i>{SIGN} · desktop-1 · smartd · 12:00</i>", unquote_plus(self.tg_api.got[0][2].decode()))

    def test_bad_request_permanent(self):
        self.visor.code = 400
        with self.assertRaises(TgError) as e:
            self.tg().send(TEXT, kind="smartd")
        self.assertTrue(e.exception.permanent)
        self.assertEqual(self.tg_api.got, [])

    def test_visor_down_retry_then_direct(self):
        dead = "http://127.0.0.1:9"
        fresh = datetime.now(timezone.utc)
        with self.assertRaises(TgError) as e:
            self.tg(dead).send(TEXT, kind="smartd", created=fresh)
        self.assertFalse(e.exception.permanent)                          # the queue retries later
        self.assertEqual(self.tg_api.got, [])
        old = fresh - timedelta(minutes=11)
        self.assertEqual(self.tg(dead).send(TEXT, kind="smartd", created=old), 77)
        self.assertIn("bypassing the gateway", unquote_plus(self.tg_api.got[0][2].decode()))   # body is urlencoded

    def test_visor_only_without_bot(self):
        t = self.tg(token="")
        self.assertTrue(t.enabled)
        self.assertIsNone(t.send(TEXT, kind="smartd"))
        self.visor.code = 401
        with self.assertRaises(TgError) as e:
            t.send(TEXT, kind="smartd")
        self.assertTrue(e.exception.permanent)

    def test_old_footer_stripped_too(self):
        # messages rendered before 1.4.0 and still waiting in the database queue lose their footer too
        self.tg().send(OLD_TEXT, kind="problems", host="desktop-1")
        self.assertEqual(json.loads(self.visor.got[0][2])["text"], "🚨 <b>smartd: /dev/sda</b>\ntext")

    def test_no_visor_unchanged(self):
        t = Telegram("1:a", "-1", api=self.tg_api.url, timeout=5)
        self.assertEqual(t.send(TEXT, kind="smartd", host="desktop-1"), 77)
        self.assertEqual(self.visor.got, [])


if __name__ == "__main__":
    unittest.main()
