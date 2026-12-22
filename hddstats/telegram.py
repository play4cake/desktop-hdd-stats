"""Telegram Bot API: send and delete messages (urllib, no external libraries).

The bot token lives only in the server environment; the PCs never see it.
TG_DRY_RUN=1: nothing is sent, the text goes to the log.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("hddstats")


class TgError(Exception):
    def __init__(self, msg: str, permanent: bool):
        super().__init__(msg)
        self.permanent = permanent


class Telegram:
    def __init__(self, token: str, chat_id: str, dry_run: bool = False, timeout: int = 20,
                 api: str = "https://api.telegram.org"):
        self.token, self.chat_id, self.dry_run, self.timeout, self.api = token, chat_id, dry_run, timeout, api
        self._dry_id = 0

    @property
    def enabled(self) -> bool:
        return self.dry_run or bool(self.token and self.chat_id)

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

    def send(self, text: str) -> int | None:
        if self.dry_run:
            self._dry_id += 1
            log.info("TG_DRY_RUN: message #%d:\n%s", self._dry_id, text)
            return None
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
