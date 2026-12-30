"""EN: Settings from the environment. Secrets come only from the environment, never from the image.
RU: Настройки из окружения. Секреты берутся только из окружения, никогда из образа.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from .texts import LANGS


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip())
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name, "").strip().lower()
    return default if not v else v in ("1", "true", "yes", "on")


@dataclass(frozen=True, slots=True)
class Config:
    pg_host: str
    pg_port: int
    pg_db: str
    pg_user: str
    pg_password: str
    # EN: POST /api/v1/report, put a TLS reverse proxy in front of it
    # RU: POST /api/v1/report, поставьте впереди обратный прокси с TLS
    ingest_port: int
    # EN: /health, /status, /metrics: keep it on an internal network
    # RU: /health, /status, /metrics: держите во внутренней сети
    status_port: int
    bind: str
    tg_token: str
    tg_chat: str
    tg_dry_run: bool
    tv_url: str  # optional alert gateway, POST ${TV_URL}/v1/send · необязательный шлюз алертов, POST ${TV_URL}/v1/send
    tv_token: str
    # EN: gateway down longer than this -> straight to the bot
    # RU: шлюз недоступен дольше этого -> сразу боту
    tv_fallback_s: int
    tz: str
    overheat_c: int
    overheat_clear_c: int
    # EN: a PC is "online" if its last report was collected within this window
    # RU: ПК "в сети", если его последний отчёт собран в пределах этого окна
    online_window_s: int
    rate_per_min: int           # reports per minute from one PC · отчётов в минуту от одного ПК
    raw_days: int
    sample_days: int
    report_days: int
    notif_days: int
    ui_lang: str = "en"
    # EN: Header with the client address set by the reverse proxy (its rightmost value is used). While it is set,
    #   the ingest port must be reachable only through that proxy, or clients can forge the header.
    #   Empty = socket peer address (clients connect directly, no proxy).
    # RU: Заголовок с адресом клиента, который ставит обратный прокси (берётся самое правое значение). Пока он задан,
    #   порт приёма должен быть доступен только через этот прокси, иначе клиенты смогут подделать заголовок.
    #   Пусто = адрес другой стороны сокета (клиенты подключаются напрямую, без прокси).
    real_ip_header: str = "X-Forwarded-For"
    # EN: read-only role, granted SELECT if it exists; empty = skip
    # RU: роль только для чтения, получает SELECT, если существует; пусто = пропустить
    grafana_role: str = "hddstats_grafana"

    @property
    def conninfo(self) -> str:
        from psycopg.conninfo import make_conninfo
        return make_conninfo(host=self.pg_host, port=self.pg_port, dbname=self.pg_db, user=self.pg_user,
                             password=self.pg_password)

    @classmethod
    def from_env(cls) -> Config:
        e = os.environ.get
        lang = e("UI_LANG", "").strip().lower() or "en"
        if lang not in LANGS:
            raise ValueError(f"UI_LANG={lang!r}: expected one of {', '.join(LANGS)}")
        return cls(
            pg_host=e("PG_HOST", "postgres"), pg_port=_int("PG_PORT", 5432),
            pg_db=e("PG_DB", "hddstats"), pg_user=e("PG_USER", "hddstats"),
            pg_password=e("PG_PASSWORD", ""),
            ingest_port=_int("INGEST_PORT", 8088), status_port=_int("STATUS_PORT", 9888), bind=e("BIND", "0.0.0.0"),
            tg_token=e("TG_BOT_TOKEN", ""), tg_chat=e("TG_CHAT_ID", ""), tg_dry_run=_bool("TG_DRY_RUN"),
            tv_url=e("TV_URL", ""), tv_token=e("TV_TOKEN", ""), tv_fallback_s=_int("TV_FALLBACK_AFTER", 600),
            tz=e("DISPLAY_TZ", "UTC") or "UTC",
            overheat_c=_int("OVERHEAT_C", 55), overheat_clear_c=_int("OVERHEAT_CLEAR_C", 50),
            online_window_s=_int("ONLINE_WINDOW_S", 25 * 60), rate_per_min=_int("RATE_PER_MIN", 30),
            raw_days=_int("RAW_RETENTION_DAYS", 90), sample_days=_int("SAMPLE_RETENTION_DAYS", 730),
            report_days=_int("REPORT_RETENTION_DAYS", 400), notif_days=_int("NOTIFY_RETENTION_DAYS", 180),
            ui_lang=lang,
            real_ip_header=e("REAL_IP_HEADER", "X-Forwarded-For").strip(),
            grafana_role=e("GRAFANA_ROLE", "hddstats_grafana").strip(),
        )
