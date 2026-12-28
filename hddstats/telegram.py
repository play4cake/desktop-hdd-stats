"""Telegram Bot API: send and delete messages (urllib, no external libraries).

The bot token lives only in the server environment; the PCs never see it.
TG_DRY_RUN=1: nothing is sent, the text goes to the log.

Optional alert gateway (TV_URL, TV_TOKEN, TV_FALLBACK_AFTER; telegram-visord-notify or anything with the same
POST ${TV_URL}/v1/send API): alerts go there on behalf of the PC (host), the gateway signs them and picks the bot.
Self-test progress messages (selftest_started / selftest_done) always go straight to the bot: they are deleted
later by message_id, and the gateway does not return one. Key rejected (401/403) -> straight to the bot; gateway
down -> retried from the queue, and after TV_FALLBACK_AFTER seconds sent straight to the bot with a note.
The gateway gets service = "desktop-hdd-stats X.Y.Z" (it signs the message "desktop-hdd-stats X.Y.Z · PC").
"""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .render import SIGN
from .texts import t

log = logging.getLogger("hddstats")

DIRECT_KINDS = ("selftest_started", "selftest_done")   # deleted later by message_id: only straight to the bot
# our own footer (render.foot): "desktop-hdd-stats 1.4.0 · PC · ..." and the older "PC · desktop-hdd-stats · ..."
# (queued messages are rendered when the report arrives: right after an upgrade some still have the old footer)
FOOT_RE = re.compile(r"\n?<i>(?:desktop-hdd-stats \d[\w.+-]*|[^<\n]* · desktop-hdd-stats) · [^<\n]*</i>\s*\Z")


class TgError(Exception):
    def __init__(self, msg: str, permanent: bool):
        super().__init__(msg)
        self.permanent = permanent


class Telegram:
    def __init__(self, token: str, chat_id: str, dry_run: bool = False, timeout: int = 20,
                 api: str = "https://api.telegram.org", visor_url: str = "", visor_token: str = "",
                 visor_fallback: int = 600):
        self.token, self.chat_id, self.dry_run, self.timeout, self.api = token, chat_id, dry_run, timeout, api
        self.visor_url, self.visor_token, self.visor_fallback = visor_url.rstrip("/"), visor_token, visor_fallback
        self._dry_id = 0

    @property
    def enabled(self) -> bool:
        return self.dry_run or bool(self.token and self.chat_id) or bool(self.visor_url and self.visor_token)

    def _visor(self, text: str, host: str | None, created: datetime | None) -> int:
        """POST to the gateway: HTTP status (0 = network error, no answer)."""
        body = {"service": SIGN, "text": FOOT_RE.sub("", text), "level": "warn"}
        if host:
            body["host"] = host
        if created:
            body["ts"] = created.timestamp()
        req = urllib.request.Request(self.visor_url + "/v1/send", json.dumps(body, ensure_ascii=False).encode(),
                                     {"Content-Type": "application/json",
                                      "Authorization": "Bearer " + self.visor_token}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return 0

    def _call(self, method: str, params: dict) -> dict:
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(f"{self.api}/bot{self.token}/{method}", data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                desc = json.loads(e.read() or b"{}").get("description", "")
            except ValueError:
                desc = ""
            # 400/403: the message or the chat is broken, a retry will not help; 429 and 5xx: retry later
            raise TgError(f"HTTP {e.code} {desc}"[:200], permanent=e.code in (400, 403)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            # the exception text may contain the URL with the bot token: log only its type
            raise TgError(f"network: {type(e).__name__}", permanent=False) from None
        except ValueError:
            raise TgError("response is not JSON", permanent=False) from None
        if not body.get("ok"):
            raise TgError(str(body.get("description", "ok=false"))[:200], permanent=False)
        return body.get("result") or {}

    def send(self, text: str, kind: str | None = None, host: str | None = None,
             created: datetime | None = None) -> int | None:
        if self.dry_run:
            self._dry_id += 1
            log.info("TG_DRY_RUN: message #%d:\n%s", self._dry_id, text)
            return None
        if self.visor_url and self.visor_token and kind not in DIRECT_KINDS:
            code = self._visor(text, host, created)
            if 200 <= code < 300:
                return None
            if code in (400, 413):
                raise TgError(f"gateway rejected the message: HTTP {code}", permanent=True)
            if code in (401, 403):
                log.warning("the gateway did not accept TV_TOKEN (HTTP %d), sending straight to the bot", code)
            else:
                age = (datetime.now(timezone.utc) - created).total_seconds() if created else 0.0
                if age < self.visor_fallback or not (self.token and self.chat_id):
                    raise TgError(f"gateway unavailable (HTTP {code or 'no answer'})", permanent=False)
                text += "\n" + t("visor_bypass", min=int(age // 60))
            if not (self.token and self.chat_id):
                raise TgError("the gateway did not accept the key and there is no bot to send directly", permanent=True)
        res = self._call("sendMessage", {"chat_id": self.chat_id, "text": text, "parse_mode": "HTML",
                                         "disable_web_page_preview": "true"})
        return res.get("message_id")

    def delete(self, message_id: int) -> bool:
        if self.dry_run:
            log.info("TG_DRY_RUN: delete message %s", message_id)
            return True
        try:
            self._call("deleteMessage", {"chat_id": self.chat_id, "message_id": message_id})
            return True
        except TgError as e:
            log.info("Telegram: could not delete %s (%s): already deleted or older than 48 h", message_id, e)
            return False
