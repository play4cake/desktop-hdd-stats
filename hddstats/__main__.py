"""desktop-hdd-stats server.

usage: python -m hddstats [command]

  run                      serve (default)
  healthcheck              exit 0 if the running service is healthy (container HEALTHCHECK)
  migrate                  apply the database schema
  host-add <name>          add a PC and print its key (shown only once), e.g. host-add desktop-1
  host-rotate <name>       issue a new key for a PC (the old one stops working)
  host-disable <name>      reject reports from a PC
  host-enable <name>       accept reports from a PC again
  host-list                list PCs
  send-test                send a test message to Telegram
  version, --version       print "desktop-hdd-stats X.Y.Z" (needs no settings and no database)

In a container: docker compose exec hddstats python -m hddstats host-add my-pc
"""
from __future__ import annotations

import logging
import re
import signal
import sys
import threading
import urllib.request

from . import __version__
from .config import Config


def _setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "run"
    if cmd in ("version", "--version"):
        print(f"desktop-hdd-stats {__version__}")
        return 0
    try:
        cfg = Config.from_env()
    except ValueError as e:
        print(f"configuration error: {e}", file=sys.stderr)
        return 2

    if cmd == "healthcheck":            # for HEALTHCHECK: no psycopg import, only HTTP to ourselves
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{cfg.status_port}/health", timeout=4) as r:
                return 0 if r.status == 200 else 1
        except Exception:
            return 1

    _setup_logging()
    from .service import Service, utcnow

    svc = Service(cfg)
    if cmd == "run":
        from . import server
        # the first log line: the version and where the messages go (no addresses, no keys)
        tg = ("TG_DRY_RUN (log only)" if cfg.tg_dry_run else
              "alerts via the gateway, self-tests straight to the bot" if cfg.tv_url and cfg.tv_token else
              "straight to the bot" if cfg.tg_token and cfg.tg_chat else "not configured")
        logging.getLogger("hddstats").info("desktop-hdd-stats %s: starting (reports :%d, /metrics :%d; Telegram: %s)",
                                           __version__, cfg.ingest_port, cfg.status_port, tg)
        svc.store.migrate()
        server.start(svc)
        svc.start_worker()
        stop = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
        stop.wait()
        svc.stop()
        logging.getLogger("hddstats").info("stopped")
        return 0
    if cmd == "migrate":
        svc.store.migrate()
        print("schema applied")
        return 0
    if cmd in ("host-add", "host-rotate", "host-disable", "host-enable"):
        if len(argv) != 2 or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", argv[1]):
            print(f"usage: {cmd} <PC name: a-z, 0-9 and '-', e.g. desktop-1>", file=sys.stderr)
            return 2
        name = argv[1]
        svc.store.migrate()
        if cmd == "host-add":
            print(svc.store.host_add(name))
            return 0
        if cmd == "host-rotate":
            tok = svc.store.host_rotate(name)
            if tok is None:
                print("no such PC", file=sys.stderr)
                return 1
            print(tok)
            return 0
        ok = svc.store.host_enable(name, cmd == "host-enable")
        print("done" if ok else "no such PC")
        return 0 if ok else 1
    if cmd == "host-list":
        for h in svc.store.host_list():
            print(f"{h['name']:<24} {'on ' if h['enabled'] else 'OFF'}  disks={h['disks']}  agent={h['agent_version'] or '-'}"
                  f"  last report={h['last_seen_at'] or '-'}")
        return 0
    if cmd == "send-test":
        from .telegram import TgError
        if not svc.tg.enabled:
            print("Telegram is not configured: set TG_BOT_TOKEN and TG_CHAT_ID (or TG_DRY_RUN=1)", file=sys.stderr)
            return 1
        try:
            mid = svc.tg.send(svc.renderer.test_message(utcnow()))
        except TgError as e:
            print(f"not sent: {e}", file=sys.stderr)
            return 1
        if svc.tg.dry_run:
            print("dry run (TG_DRY_RUN=1): the message was written to the log, not sent to Telegram")
        else:
            print(f"sent, message_id={mid}")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
