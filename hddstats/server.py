"""EN: Two HTTP servers (stdlib, one thread per request):

     INGEST_PORT  - only POST /api/v1/report, published through a TLS reverse proxy. Any other path or method
                    is an empty 404: there is no web interface.
     STATUS_PORT  - GET /health, /status, /metrics. Keep it on an internal network (Prometheus, healthcheck).
RU: Два HTTP-сервера (stdlib, по потоку на запрос):

     INGEST_PORT  - только POST /api/v1/report, публикуется через обратный прокси с TLS. На любой другой путь или
                    метод пустой ответ 404: веб-интерфейса нет.
     STATUS_PORT  - GET /health, /status, /metrics. Держите его во внутренней сети (Prometheus, healthcheck).
"""
from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import metrics
from .report import MAX_BODY
from .service import Service, utcnow

log = logging.getLogger("hddstats")
REPORT_PATH = "/api/v1/report"


class _Base(BaseHTTPRequestHandler):
    timeout = 30  # a silent connection must not hold a thread forever · молчащее соединение не должно держать поток вечно
    server_version = "hdd"
    sys_version = ""

    # EN: the service logs by itself, no per-request access log
    # RU: сервис ведёт журнал сам, без записи о каждом запросе
    def log_message(self, *a):
        pass

    def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain; charset=utf-8") -> None:
        self.send_response(code)
        if body:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, (json.dumps(obj, ensure_ascii=False) + "\n").encode(), "application/json; charset=utf-8")

    def _404(self) -> None:
        self._send(404)


def client_ip(header_value: str | None, peer: str) -> str:
    """EN: Client address from the proxy header: the rightmost entry, the one added by our own proxy (entries to its
       left come from the client and can be forged). No header: the socket peer address.
    RU: Адрес клиента из заголовка прокси: самая правая запись, её добавил наш прокси (записи левее
       приходят от клиента и могут быть поддельными). Нет заголовка: адрес другой стороны сокета.
    """
    if header_value:
        ip = header_value.split(",")[-1].strip()
        if ip:
            return ip
    return peer


def make_ingest_handler(svc: Service):
    real_ip_header = svc.cfg.real_ip_header

    class Ingest(_Base):
        def do_POST(self):
            if self.path != REPORT_PATH:
                return self._404()
            try:
                n = int(self.headers.get("Content-Length") or -1)
            except ValueError:
                n = -1
            if n < 0:
                return self._json(411, {"ok": False, "error": "Content-Length required"})
            if n > MAX_BODY:
                self.close_connection = True
                return self._json(413, {"ok": False, "error": "body too large"})
            body = self.rfile.read(n)
            # EN: PC address for the failed-key limiter. With REAL_IP_HEADER set the ingest port must be reachable
            #   only through the proxy that sets it; empty = socket peer address
            # RU: Адрес ПК для ограничителя неверных ключей. Если REAL_IP_HEADER задан, порт приёма должен быть доступен
            #   только через прокси, который ставит этот заголовок; пусто = адрес другой стороны сокета
            ip = client_ip(self.headers.get(real_ip_header) if real_ip_header else None, self.client_address[0])
            code, res = svc.handle_report(self.headers.get("Authorization"), body,
                                          self.headers.get("Content-Encoding"), ip)
            self._json(code, res)

        def do_GET(self):
            self._404()

        do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_GET
    return Ingest


def make_status_handler(svc: Service):
    class Status(_Base):
        def do_GET(self):
            if self.path == "/health":
                ok, _ = svc.health()
                return self._send(200 if ok else 503, b"ok\n" if ok else b"unhealthy\n")
            if self.path == "/status":
                ok, info = svc.health()
                return self._json(200, {"ok": ok, **info})
            if self.path == "/metrics":
                ok, info = svc.health()
                try:
                    data = svc.store.metrics_data()
                # EN: database down: still export the service's own metrics
                # RU: база недоступна: собственные метрики сервиса всё равно отдаём
                except Exception as e:
                    log.warning("/metrics: no data from the database (%s)", type(e).__name__)
                    data = {}
                text = metrics.render(data, utcnow(), svc.cfg.online_window_s,
                                      {"up": ok, "uptime_s": info["uptime_s"], "counters": info["counters"]})
                return self._send(200, text.encode(), "text/plain; version=0.0.4; charset=utf-8")
            self._404()
    return Status


def start(svc: Service) -> list[ThreadingHTTPServer]:
    servers = []
    for port, handler, name in ((svc.cfg.ingest_port, make_ingest_handler(svc), "ingest"),
                                (svc.cfg.status_port, make_status_handler(svc), "status")):
        srv = ThreadingHTTPServer((svc.cfg.bind, port), handler)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True, name=name).start()
        servers.append(srv)
        log.info("listening on %s:%d (%s)", svc.cfg.bind, port, name)
    return servers
