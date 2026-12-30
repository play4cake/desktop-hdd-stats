#!/usr/bin/env python3
"""EN: Builds the Grafana dashboards dashboards/desktop-hdd-en.json and dashboards/desktop-hdd-ru.json.

     python3 tools/make-dashboards.py          write both files
     python3 tools/make-dashboards.py --check  exit 1 if the files differ from what this script makes (CI)

   The dashboards need two data sources, chosen on the dashboard (variables, nothing to edit on import):
     Prometheus  that scrapes the job "desktop-hdd-stats" (deploy/prometheus/scrape.yml);
     PostgreSQL  the database of the service, best with the read-only role GRAFANA_ROLE.
   Only the standard library.
RU: Собирает дашборды Grafana dashboards/desktop-hdd-en.json и dashboards/desktop-hdd-ru.json.

     python3 tools/make-dashboards.py          записать оба файла
     python3 tools/make-dashboards.py --check  код 1, если файлы отличаются от того, что делает этот скрипт (CI)

   Дашбордам нужны два источника данных, они выбираются на самом дашборде (переменные, при импорте править нечего):
     Prometheus  который опрашивает job "desktop-hdd-stats" (deploy/prometheus/scrape.yml);
     PostgreSQL  база сервиса, лучше с ролью только для чтения GRAFANA_ROLE.
   Только стандартная библиотека.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dashboards"

GREEN, RED, ORANGE, BLUE, PURPLE, YELLOW, GREY, TEXT = ("#56A64B", "#E02F44", "#FF9830", "#3274D9", "#A352CC",
                                                        "#F2CC0C", "#8e8e8e", "text")
PROM = {"type": "prometheus", "uid": "${ds_prom}"}
PG = {"type": "grafana-postgresql-datasource", "uid": "${ds_pg}"}
J = 'job="desktop-hdd-stats"'
# EN: a PC is "online" if its last report is newer (ONLINE_WINDOW_S)
# RU: ПК "в сети", если его последний отчёт новее (ONLINE_WINDOW_S)
ONLINE = "interval '25 minutes'"
HOSTF = "h.name IN ($host)"
BAD = "(coalesce(d.realloc, 0) + coalesce(d.pending, 0) + coalesce(d.offline_unc, 0) + coalesce(d.nvme_media_errors, 0))"
DISKNAME = "h.name || ' ' || d.device || ' ' || coalesce(d.model, '')"
SAMPLES = "disk_samples s JOIN disks d ON d.id = s.disk_id JOIN hosts h ON h.id = s.host_id"

# EN: Old error counters (a CRC count from a bad cable years ago) come with every report and cannot be removed. The Disks
#   table highlights a counter only if it grew in GROWN_DAYS: "N ▲"; an old value that does not grow is grey text.
# RU: Старые счётчики ошибок (CRC из-за плохого кабеля много лет назад) приходят с каждым отчётом, убрать их нельзя. Таблица
#   дисков выделяет счётчик, только если он вырос за GROWN_DAYS: "N ▲"; старое значение без роста - серый текст.
GROWN_DAYS = 7


def grown(cur: str, base: str) -> str:
    """EN: SQL: the current value cur as text, with " ▲" if it is above base (the value GROWN_DAYS days ago).
    RU: SQL: текущее значение cur текстом, с " ▲", если оно выше base (значение GROWN_DAYS дней назад).
    """
    return (f"CASE WHEN {cur} IS NULL THEN NULL WHEN {cur} > coalesce(({base}), {cur}) THEN {cur}::text || ' ▲' "
            f"ELSE {cur}::text END")


def grown_sample(c: str) -> str:
    return grown(f"d.{c}", f"SELECT min(s.{c}) FROM disk_samples s WHERE s.disk_id = d.id "
                           f"AND s.ts > now() - interval '{GROWN_DAYS} days'")


def grown_attr(c: str, aid: int) -> str:
    # EN: not in disk_samples: attr_history (the last value before the window, otherwise the first one)
    # RU: нет в disk_samples: берём attr_history (последнее значение до начала окна, иначе самое первое)
    h = f"FROM attr_history a WHERE a.disk_id = d.id AND a.attr_id = {aid}"
    return grown(f"d.{c}", f"coalesce((SELECT a.raw {h} AND a.ts <= now() - interval '{GROWN_DAYS} days' "
                           f"ORDER BY a.ts DESC LIMIT 1), (SELECT a.raw {h} ORDER BY a.ts LIMIT 1))")

# --- texts · тексты ---
TX = {
    "en": {
        "title": "Desktop disks (SMART)", "pc": "PC", "service_row": "Service (desktop-hdd-stats)",
        "ingest": "Reports", "ingest_desc": "Prometheus reads /metrics of the service, and the service sees its database and its Telegram sender works",
        "online_pcs": "PCs online", "online_desc": "Report newer than 25 minutes (the agent sends every 10 minutes)",
        "reports24": "Reports in 24 h", "rejected24": "Refused in 24 h",
        "rejected_desc": "Wrong key, too often, broken report, database down (by reason: chart below)",
        "tg_pending": "Telegram: queued", "tg_failed": "Telegram: not sent",
        "tg_failed_desc": "Gave up after 20 tries or Telegram refused for good", "uptime": "Running", "version": "Version",
        "disks": "Disks", "bad_disks": "With bad sectors",
        "disks_desc": "Error counters (5, 197, 198, 187, 199, error log) are highlighted and marked ▲ only if they grew in the last 7 days; an old value that does not grow is grey",
        "bad_desc": "Reallocated (5), pending (197), uncorrectable (198) sectors or NVMe media errors above zero",
        "failed": "SMART FAILED", "missing": "Missing disks", "hottest": "Hottest now", "pcs_off": "PCs are off",
        "problems7": "Problems in 7 days", "problems7_desc": "Events warning/critical (they also went to Telegram)",
        "last_test": "Last self-test", "never": "none yet",
        "last_test_desc": "Time since the agent last started a short self-test (daily, 2 minutes after boot)",
        "tests_bad": "Self-tests with remarks (30 d)",
        "pcs_row": "PCs: state, hardware, sessions", "pcs": "PCs", "online": "online", "last_report": "last report",
        "booted": "booted", "running": "running", "boots7": "boots in 7 d", "os": "OS", "kernel": "kernel",
        "board": "board", "bios": "BIOS", "cpu": "CPU", "ram": "RAM, GiB", "agent": "agent", "off": "off",
        "hours_day": "PC hours per day", "hours": "hours",
        "hours_desc": "A session lasts from boot to the last report of the agent (about 10 minutes precision); days in the time zone of the tz variable",
        "boots_day": "Boots per day", "boots": "boots", "sessions": "Sessions (last 50 in the range)",
        "duration": "duration", "session": "session", "ongoing": "ongoing", "ended": "ended", "reports": "reports",
        "disks_row": "Disks: last SMART state", "disk": "disk", "model": "model", "serial": "serial", "size": "size",
        "type": "type", "state": "state", "working": "working", "asleep": "asleep", "gone": "missing", "nodata": "no data",
        "pc_off": "PC is off", "t": "t°", "poh": "power-on", "cycles": "power cycles", "realloc": "5 realloc",
        "pending": "197 pending", "offunc": "198 uncorr.", "crc": "199 CRC", "errlog": "error log", "loads": "193 loads",
        "spin": "10 spin retry", "wear": "SSD wear", "nvme_err": "NVMe errors", "written": "written",
        "iface": "interface", "last_selftest": "last self-test", "selftest_ago": "self-test, h ago",
        "data_at": "data from", "fw": "firmware", "temp_now": "Temperature now (PCs that are on)",
        "history_row": "History (points = agent reports; a gap = the PC was off)", "temps": "Disk temperature",
        "temps_desc": "Telegram warns at OVERHEAT_C (55° by default), \"back to normal\" at OVERHEAT_CLEAR_C (50°)",
        "bad_hist": "Bad sectors: 5 + 197 + 198 (only disks that have them)", "no_disks_ok": "no disk has any ✅",
        "bad_hist_desc": "Growth means: get a new disk ready. Telegram writes at every growth",
        "crc_hist": "CRC errors (199): cable or port",
        "crc_desc": "An old non-zero value that does not grow is fine; growth: change the SATA cable or port",
        "written_hist": "Written to SSD / NVMe", "errlog_hist": "Entries in the disk error log",
        "errlog_empty": "error logs are empty ✅",
        "tests_row": "Self-tests (short, daily, after boot; NVMe excluded by default)",
        "runs": "Started by the agent", "started": "started", "test": "test", "short": "short", "result": "result",
        "running_or_lost": "running / no result", "no_errors": "✅ no errors", "remarks": "⚠️ remarks: ",
        "to_result": "to result", "no_tests": "no self-tests in the range",
        "disk_log": "Self-test log (from the disks themselves)", "seen": "seen", "outcome": "outcome",
        "ok": "ok", "error": "error", "aborted": "aborted", "life_h": "power-on, h", "lba": "LBA of error",
        "disk_log_desc": "Entries the disk keeps itself (up to 21 last); with the first report of a PC all its history comes in",
        "events_row": "Events (warning and critical also went to Telegram)", "events_day": "Events per day",
        "events": "Events", "time": "time", "severity": "severity", "kind": "kind", "what": "what happened",
        "no_events": "no events in the range", "svc_row": "Service: reports, refusals, Telegram",
        "accepted": "Accepted reports", "by_result": "Requests by result",
        "by_result_desc": "ok: accepted; duplicate: repeated from the queue of a PC; auth: wrong key; rate: more than 30/min; bad: format; db: database down",
        "tg_msgs": "Telegram messages (last 30)", "created": "created", "sent_at": "sent", "tries": "tries",
        "sent": "sent", "replaced": "replaced by result", "queued": "queued", "not_sent": "not sent",
        "annot": "Disk problems", "tz_label": "Time zone",
        "pr_title": "What the problems are: warning/critical events in 7 days + self-tests with remarks in 30 days",
        "pr_desc": "Explains the tiles above; the full log is in Events below", "pr_none": "no problems ✅",
        "pr_what": "what", "pr_details": "details", "pr_todo": "what to do",
        "pr_selftest": ": self-test — {ok}/{total} passed", "pr_missing": "no result in the disk log",
        "pr_running": "did not finish in time", "pr_passed": "passed",
        "pr_passed_smart": "passed, but SMART shows problems", "pr_devices": "devices: ", "pr_type": "type: ",
        "hint_selftest": "❓ — the disk logged no result: the test was cut off (shutdown, sleep) or the controller/adapter does not pass self-tests through; ❌ — surface error, get a replacement ready. Runs again in a day",
        "hint_kernel_io": "The link to the disk failed (link reset, Handshk, CRC): check the SATA cable and power, the port, the adapter; if 5/197/198 grow too, it is the disk itself",
        "hint_disk_missing": "The system does not see the disk: cable, power, adapter or a dead disk",
        "hint_attr_growth": "A SMART error counter is growing — see the Disks table; growing 5/197/198 means get a replacement ready",
        "hint_failing": "The disk itself reports a failure — copy the data now and replace it",
        "hint_attr_failed_past": "An attribute once reached its threshold — keep an eye on it; if it happens again, replace",
        "hint_link_speed_drop": "SATA runs slower than it can: cable or port",
        "hint_overheat": "Above OVERHEAT_C (55° by default) — airflow, dust, space in the case",
        "hint_wear": "The SSD is wearing out — plan a replacement, keep a backup",
        "hint_nvme_critical_warning": "The NVMe set a critical warning — backup and replace",
        "hint_smartd": "A smartd message — read the text; if it repeats, check the disk",
    },
    "ru": {
        "title": "Диски ПК (SMART)", "pc": "ПК", "service_row": "Сервис (desktop-hdd-stats)",
        "ingest": "Приём отчётов", "ingest_desc": "Prometheus забирает /metrics сервиса, а сам сервис видит базу и его поток Telegram жив",
        "online_pcs": "ПК в сети", "online_desc": "Отчёт моложе 25 минут (агент шлёт раз в 10 мин)",
        "reports24": "Отчётов за 24 ч", "rejected24": "Отклонено за 24 ч",
        "rejected_desc": "Неверный ключ, частые запросы, испорченный отчёт, база недоступна (по причинам - график ниже)",
        "tg_pending": "Telegram: в очереди", "tg_failed": "Telegram: не отправлено",
        "tg_failed_desc": "Сдались после 20 попыток или Telegram отказал навсегда", "uptime": "Работает", "version": "Версия",
        "disks": "Дисков", "bad_disks": "С плохими секторами",
        "disks_desc": "Счётчики ошибок (5, 197, 198, 187, 199, журнал ошибок) выделяются и помечаются ▲, только если выросли за 7 дней; старое значение без роста — серым",
        "bad_desc": "Переназначенные (5), ожидающие (197), неисправимые (198) сектора или ошибки носителя NVMe больше нуля",
        "failed": "SMART FAILED", "missing": "Пропавших дисков", "hottest": "Самый горячий сейчас", "pcs_off": "ПК выключены",
        "problems7": "Проблем за 7 дней", "problems7_desc": "События warning/critical (они же ушли в Telegram)",
        "last_test": "Последний самотест", "never": "ещё не было",
        "last_test_desc": "Сколько прошло с последнего запуска короткого самотеста агентом (раз в сутки, после включения ПК — через 2 минуты)",
        "tests_bad": "Самотестов с замечаниями (30 дн)",
        "pcs_row": "ПК: состояние, железо, включения", "pcs": "ПК", "online": "в сети", "last_report": "последний отчёт",
        "booted": "включён", "running": "работает", "boots7": "включений за 7 дн", "os": "ОС", "kernel": "ядро",
        "board": "плата", "bios": "BIOS", "cpu": "процессор", "ram": "ОЗУ, ГиБ", "agent": "агент", "off": "выключен",
        "hours_day": "Время работы ПК по дням, ч", "hours": "часов",
        "hours_desc": "Сеанс = от включения до последнего отчёта агента (точность ~10 мин); сутки - по часовому поясу переменной tz",
        "boots_day": "Включений по дням", "boots": "включений", "sessions": "Сеансы (последние 50 за период)",
        "duration": "длительность", "session": "сеанс", "ongoing": "идёт", "ended": "завершён", "reports": "отчётов",
        "disks_row": "Диски: последнее состояние SMART", "disk": "диск", "model": "модель", "serial": "серийный №",
        "size": "объём", "type": "тип", "state": "состояние", "working": "в работе", "asleep": "спит", "gone": "пропал",
        "nodata": "нет данных", "pc_off": "ПК выключен", "t": "t°", "poh": "наработка", "cycles": "включений",
        "realloc": "5 переназн.", "pending": "197 ожид.", "offunc": "198 неиспр.", "crc": "199 CRC",
        "errlog": "журнал ошибок", "loads": "193 парковки", "spin": "10 раскрутка", "wear": "износ SSD",
        "nvme_err": "ошибки NVMe", "written": "записано", "iface": "интерфейс", "last_selftest": "последний самотест",
        "selftest_ago": "самотест, ч назад", "data_at": "данные от", "fw": "прошивка",
        "temp_now": "Температура сейчас (включённые ПК)",
        "history_row": "История (точки - отчёты агента; разрыв линии - ПК выключен)", "temps": "Температура дисков",
        "temps_desc": "Порог сообщения о перегреве - OVERHEAT_C (по умолчанию 55°), «снова норма» - OVERHEAT_CLEAR_C (50°)",
        "bad_hist": "Плохие сектора: 5 + 197 + 198 (только диски, где они есть)", "no_disks_ok": "ни у одного диска ✅",
        "bad_hist_desc": "Рост - повод готовить замену диска. Сообщение в Telegram приходит при каждом росте",
        "crc_hist": "CRC-ошибки (199): кабель или порт",
        "crc_desc": "Старое ненулевое значение без роста - не страшно; рост - менять кабель SATA или порт",
        "written_hist": "Записано на SSD / NVMe", "errlog_hist": "Записей в журнале ошибок диска",
        "errlog_empty": "журналы ошибок пусты ✅",
        "tests_row": "Самотесты (короткий раз в сутки, после включения ПК; NVMe по умолчанию не тестируется)",
        "runs": "Запуски агентом", "started": "начат", "test": "тест", "short": "короткий", "result": "итог",
        "running_or_lost": "идёт / не дошёл", "no_errors": "✅ без ошибок", "remarks": "⚠️ замечаний: ",
        "to_result": "до итога", "no_tests": "за период самотестов не было",
        "disk_log": "Журнал самотестов дисков (из самих дисков)", "seen": "замечен", "outcome": "итог",
        "ok": "ok", "error": "ошибка", "aborted": "прерван", "life_h": "наработка, ч", "lba": "LBA ошибки",
        "disk_log_desc": "Записи, которые диск хранит сам (до 21 последней); при первом отчёте ПК попадает вся его история",
        "events_row": "События (warning и critical ушли в Telegram)", "events_day": "События по дням",
        "events": "События", "time": "время", "severity": "важность", "kind": "тип", "what": "что случилось",
        "no_events": "за период событий нет", "svc_row": "Сервис: отчёты, отказы, Telegram",
        "accepted": "Принятые отчёты", "by_result": "Запросы по итогу",
        "by_result_desc": "ok - принят; duplicate - повтор из очереди ПК; auth - неверный ключ; rate - чаще 30/мин; bad - формат; db - база недоступна",
        "tg_msgs": "Сообщения Telegram (последние 30)", "created": "создано", "sent_at": "отправлено", "tries": "попыток",
        "sent": "отправлено", "replaced": "заменено итогом", "queued": "в очереди", "not_sent": "не отправлено",
        "annot": "Проблемы с дисками", "tz_label": "Часовой пояс",
        "pr_title": "Что за проблемы: события warning/critical за 7 дней + самотесты с замечаниями за 30 дней",
        "pr_desc": "Расшифровка плиток выше; полный журнал - в разделе «События» внизу", "pr_none": "проблем нет ✅",
        "pr_what": "что", "pr_details": "подробности", "pr_todo": "что делать",
        "pr_selftest": ": самотест — {ok}/{total} без ошибок", "pr_missing": "итога нет в журнале диска",
        "pr_running": "не успел завершиться", "pr_passed": "без ошибок",
        "pr_passed_smart": "без ошибок, но в SMART есть проблемы", "pr_devices": "устройства: ", "pr_type": "тип: ",
        "hint_selftest": "❓ — диск не записал итог: тест прервали (выключение, сон) или контроллер/переходник не пропускает самотест; ❌ — ошибка поверхности, готовить замену. Повтор через сутки",
        "hint_kernel_io": "Сбой связи с диском (сброс линка, Handshk, CRC): проверить кабель SATA и питание, порт, переходник; если вместе растут 5/197/198 — виноват сам диск",
        "hint_disk_missing": "Диск не виден системе: кабель, питание, переходник или отказ диска",
        "hint_attr_growth": "Растёт счётчик ошибок SMART — смотри таблицу «Диски»; рост 5/197/198 — готовить замену",
        "hint_failing": "Диск сам сообщает об отказе — срочно скопировать данные и менять",
        "hint_attr_failed_past": "Атрибут когда-то доходил до порога — следить; повторится — менять",
        "hint_link_speed_drop": "SATA работает медленнее, чем может: кабель или порт",
        "hint_overheat": "Выше OVERHEAT_C (по умолчанию 55°) — обдув, пыль, место в корпусе",
        "hint_wear": "SSD изнашивается — планировать замену, держать бэкап",
        "hint_nvme_critical_warning": "NVMe выставил критичный флаг — бэкап и замена",
        "hint_smartd": "Сообщение smartd — смотри текст; повторяется — проверить диск",
    },
}


class Builder:
    def __init__(self, lang: str):
        self.T = TX[lang]
        self.lang = lang
        self.next_id = 0

    def id(self) -> int:
        self.next_id += 1
        return self.next_id

    # --- panel helpers · помощники для панелей ---
    @staticmethod
    def tgt(expr, legend="", instant=False, interval=None):
        t = {"datasource": PROM, "expr": expr, "legendFormat": legend, "refId": "A", "range": not instant, "instant": instant}
        if interval:
            t["interval"] = interval
        return t

    @staticmethod
    def sql(q, fmt="table"):
        return {"datasource": PG, "refId": "A", "rawQuery": True, "editorMode": "code", "format": fmt, "rawSql": q}

    @staticmethod
    def steps(*pairs):
        return [{"color": c, "value": v} for c, v in pairs]

    def stat(self, title, targets, x, y, w=4, h=4, unit="none", text_mode="value", color_mode="background",
             mappings=None, st=None, decimals=None, desc="", no_value=None, ds=PROM):
        d = {"unit": unit, "color": {"mode": "thresholds"},
             "thresholds": {"mode": "absolute", "steps": st or self.steps((BLUE, None))}}
        if mappings:
            d["mappings"] = mappings
        if decimals is not None:
            d["decimals"] = decimals
        if no_value:
            d["noValue"] = no_value
        return {"id": self.id(), "type": "stat", "title": title, "description": desc, "datasource": ds,
                "gridPos": {"h": h, "w": w, "x": x, "y": y}, "targets": targets,
                "fieldConfig": {"defaults": d, "overrides": []},
                "options": {"colorMode": color_mode, "graphMode": "none", "justifyMode": "center",
                            "textMode": text_mode, "wideLayout": True, "showPercentChange": False, "orientation": "auto",
                            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}}

    def ts(self, title, targets, x, y, w, h, unit="none", overrides=None, draw="line", stack=False, desc="",
           decimals=None, ds=PG, gap_ms=1800000, no_value=None, soft_min=0):
        # EN: gap_ms: break the line when there are no points for longer (the PC was off)
        # RU: gap_ms: разрывать линию, если точек нет дольше этого (ПК был выключен)
        custom = {"drawStyle": draw, "lineWidth": 2 if draw == "line" else 1, "fillOpacity": 80 if draw == "bars" else 12,
                  "gradientMode": "opacity" if draw == "line" else "none", "showPoints": "never",
                  "lineInterpolation": "smooth" if draw == "line" else "linear", "spanNulls": False,
                  "insertNulls": gap_ms if draw == "line" else False,
                  "stacking": {"mode": "normal" if stack else "none", "group": "A"}, "barAlignment": 0}
        if soft_min is not None:
            custom["axisSoftMin"] = soft_min
        d = {"unit": unit, "custom": custom, "color": {"mode": "palette-classic"}}
        if decimals is not None:
            d["decimals"] = decimals
        if no_value:
            d["noValue"] = no_value
        return {"id": self.id(), "type": "timeseries", "title": title, "description": desc, "datasource": ds,
                "gridPos": {"h": h, "w": w, "x": x, "y": y}, "targets": targets,
                "fieldConfig": {"defaults": d, "overrides": overrides or []},
                "options": {"legend": {"displayMode": "table", "placement": "right", "showLegend": True,
                                       "calcs": ["max", "lastNotNull"] if draw == "line" else ["sum"]},
                            "tooltip": {"mode": "multi", "sort": "desc"}}}

    def table(self, title, q, x, y, w, h, overrides=None, desc="", no_value=None):
        d = {"custom": {"align": "auto", "cellOptions": {"type": "auto"}, "filterable": True}}
        if no_value:
            d["noValue"] = no_value
        return {"id": self.id(), "type": "table", "title": title, "description": desc, "datasource": PG,
                "gridPos": {"h": h, "w": w, "x": x, "y": y}, "targets": [self.sql(q)],
                "fieldConfig": {"defaults": d, "overrides": overrides or []},
                "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}}}

    def row(self, title, y):
        return {"id": self.id(), "type": "row", "title": title, "collapsed": False, "panels": [],
                "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}}

    @staticmethod
    def col(name, *props):
        return {"matcher": {"id": "byName", "options": name}, "properties": list(props)}

    @staticmethod
    def unit(u):
        return {"id": "unit", "value": u}

    @staticmethod
    def dec(n):
        return {"id": "decimals", "value": n}

    @staticmethod
    def width(px):
        return {"id": "custom.width", "value": px}

    WRAP = {"id": "custom.wrapText", "value": True}

    def bg(self, *pairs):
        return [{"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
                {"id": "thresholds", "value": {"mode": "absolute", "steps": self.steps(*pairs)}}]

    def ctext(self, *pairs):
        return [{"id": "custom.cellOptions", "value": {"type": "color-text"}},
                {"id": "thresholds", "value": {"mode": "absolute", "steps": self.steps(*pairs)}}]

    @staticmethod
    def grown_cell(zero, up, background=False):
        """EN: Cell colour for grown(): "0" - zero, "N ▲" (grew) - up, an old number without growth - grey.
        RU: Цвет ячейки для grown(): "0" - zero, "N ▲" (вырос) - up, старое число без роста - серый.
        """
        m = [{"type": "value", "options": {"0": {"color": zero, "index": 0}}},
             {"type": "regex", "options": {"pattern": "/▲$/", "result": {"color": up, "index": 1}}},
             {"type": "regex", "options": {"pattern": "/^[0-9]+$/", "result": {"color": GREY, "index": 2}}}]
        cell = {"type": "color-background", "mode": "basic"} if background else {"type": "color-text"}
        return [{"id": "mappings", "value": m}, {"id": "custom.cellOptions", "value": cell},
                {"id": "custom.align", "value": "right"}]

    @staticmethod
    def vmap(mapping: dict):
        return [{"id": "mappings", "value": [{"type": "value", "options": {
            k: {"text": t, "color": c, "index": i} for i, (k, (t, c)) in enumerate(mapping.items())}}]},
            {"id": "custom.cellOptions", "value": {"type": "color-text"}}]

    @staticmethod
    def color_ov(name, color):
        return {"matcher": {"id": "byName", "options": name},
                "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}

    # --- the dashboard · дашборд ---
    def build(self) -> dict:
        T, S, col, unit, dec = self.T, self.steps, self.col, self.unit, self.dec
        q = lambda s: s.replace('"', '""')          # noqa: E731  (column alias in double quotes · имя столбца в двойных кавычках)
        updown = [{"type": "value", "options": {"0": {"text": "OFFLINE", "color": RED, "index": 0},
                                                 "1": {"text": "ONLINE", "color": GREEN, "index": 1}}}]
        sev = {"critical": ("🔴 critical", RED), "warning": ("🟡 warning", ORANGE), "info": ("🔵 info", BLUE)}
        P = []
        y = 0
        P.append(self.row(T["service_row"], y)); y += 1
        P += [
            self.stat(T["ingest"], [self.tgt(f"min(up{{{J}}}) * min(desktop_hdd_stats_up{{{J}}})", instant=True)], 0, y, 3,
                      mappings=updown, st=S((RED, None), (GREEN, 1)), no_value="OFFLINE", desc=T["ingest_desc"]),
            self.stat(T["online_pcs"], [self.tgt(f"sum(desktop_hdd_host_online{{{J}}})", instant=True)], 3, y, 2,
                      color_mode="value", st=S((TEXT, None)), desc=T["online_desc"]),
            self.stat(T["reports24"], [self.tgt(f"sum(increase(desktop_hdd_reports_total{{{J}}}[24h]))", instant=True)],
                      5, y, 2, decimals=0, color_mode="value", st=S((GREEN, None))),
            self.stat(T["rejected24"], [self.tgt(f'sum(increase(desktop_hdd_stats_requests_total{{{J}, result!~"ok|duplicate"}}[24h]))',
                                                 instant=True)], 7, y, 3, decimals=0, no_value="0",
                      st=S((GREEN, None), (ORANGE, 1), (RED, 20)), desc=T["rejected_desc"]),
            self.stat(T["tg_pending"], [self.tgt(f'desktop_hdd_stats_notifications{{{J}, state="pending"}}', instant=True)],
                      10, y, 3, no_value="0", st=S((GREEN, None), (ORANGE, 1), (RED, 10))),
            self.stat(T["tg_failed"], [self.tgt(f'desktop_hdd_stats_notifications{{{J}, state="failed"}}', instant=True)],
                      13, y, 3, no_value="0", st=S((GREEN, None), (RED, 1)), desc=T["tg_failed_desc"]),
            self.stat(T["uptime"], [self.tgt(f"desktop_hdd_stats_uptime_seconds{{{J}}}", instant=True)], 16, y, 3, unit="s",
                      decimals=0, color_mode="value", st=S((TEXT, None))),
            self.stat(T["version"], [self.tgt(f"desktop_hdd_stats_info{{{J}}}", "{{version}}", instant=True)], 19, y, 3,
                      text_mode="name", color_mode="value", st=S((PURPLE, None))),
        ]
        y += 4
        DH = f"disks d JOIN hosts h ON h.id = d.host_id WHERE {HOSTF}"
        P += [
            self.stat(T["disks"], [self.sql(f"SELECT count(*) FROM {DH}")], 0, y, 3, ds=PG, color_mode="value", st=S((TEXT, None))),
            self.stat(T["bad_disks"], [self.sql(f"SELECT count(*) FROM {DH} AND {BAD} > 0")], 3, y, 2, ds=PG,
                      st=S((GREEN, None), (RED, 1)), desc=T["bad_desc"]),
            self.stat(T["failed"], [self.sql(f"SELECT count(*) FROM {DH} AND d.smart_passed = false")], 5, y, 2, ds=PG,
                      st=S((GREEN, None), (RED, 1))),
            self.stat(T["missing"], [self.sql(f"SELECT count(*) FROM {DH} AND d.missing_count >= 2")], 7, y, 3, ds=PG,
                      st=S((GREEN, None), (ORANGE, 1))),
            self.stat(T["hottest"], [self.sql(f"SELECT max(d.temperature) FROM {DH} AND d.last_data_at > now() - {ONLINE} "
                                              "AND NOT d.standby")], 10, y, 3, ds=PG, unit="celsius", no_value=T["pcs_off"],
                      st=S((GREEN, None), (YELLOW, 45), (ORANGE, 50), (RED, 55))),
            self.stat(T["problems7"], [self.sql(f"SELECT count(*) FROM events e JOIN hosts h ON h.id = e.host_id WHERE {HOSTF} "
                                                "AND e.severity IN ('warning', 'critical') AND e.ts > now() - interval '7 days'")],
                      13, y, 3, ds=PG, st=S((GREEN, None), (ORANGE, 1), (RED, 5)), desc=T["problems7_desc"]),
            self.stat(T["last_test"], [self.sql(f"SELECT extract(epoch FROM now() - max(r.started_at)) FROM selftest_runs r "
                                                f"JOIN hosts h ON h.id = r.host_id WHERE {HOSTF}")], 16, y, 3, ds=PG, unit="s",
                      decimals=0, color_mode="value", no_value=T["never"],
                      st=S((GREEN, None), (ORANGE, 2 * 86400), (RED, 8 * 86400)), desc=T["last_test_desc"]),
            self.stat(T["tests_bad"], [self.sql(f"SELECT count(*) FROM selftest_runs r JOIN hosts h ON h.id = r.host_id "
                                                f"WHERE {HOSTF} AND r.problems > 0 AND r.started_at > now() - interval '30 days'")],
                      19, y, 3, ds=PG, st=S((GREEN, None), (ORANGE, 1))),
        ]
        y += 4

        # EN: what the problems are: the tiles "problems in 7 days" and "self-tests with remarks" explained.
        #   A self-test of the last 7 days is already an event (selftest_done), so selftest_runs adds only older runs.
        # RU: что за проблемы: расшифровка плиток "проблемы за 7 дней" и "самотесты с замечаниями".
        #   Самотест за последние 7 дней уже есть среди событий (selftest_done), поэтому selftest_runs добавляет только более старые.
        lit = lambda s: s.replace("'", "''")      # noqa: E731  (text inside an SQL string literal · текст внутри строки SQL)
        selftest_msg = lit(T["pr_selftest"]).format(ok="' || (r.total - r.problems) || '", total="' || r.total || '")
        hints = [("kind IN ('selftest_done', 'selftest_run')", "hint_selftest"), ("kind = 'kernel_io'", "hint_kernel_io"),
                 ("kind = 'disk_missing'", "hint_disk_missing"), ("kind = 'attr_growth'", "hint_attr_growth"),
                 ("kind IN ('attr_failing', 'health_failed')", "hint_failing"),
                 ("kind = 'attr_failed_past'", "hint_attr_failed_past"), ("kind = 'link_speed_drop'", "hint_link_speed_drop"),
                 ("kind = 'overheat'", "hint_overheat"), ("kind IN ('ssd_wear', 'ssd_spare_used', 'nvme_spare_low')", "hint_wear"),
                 ("kind = 'nvme_critical_warning'", "hint_nvme_critical_warning"), ("kind = 'smartd'", "hint_smartd")]
        when = "\n".join(f"    WHEN {c} THEN '{lit(T[k])}'" for c, k in hints)
        P.append(self.table(T["pr_title"], f"""WITH p AS (
  SELECT e.ts, h.name AS host, d.device AS dev, e.severity, e.kind, e.message, e.details
  FROM events e LEFT JOIN hosts h ON h.id = e.host_id LEFT JOIN disks d ON d.id = e.disk_id
  WHERE (h.name IN ($host) OR h.name IS NULL) AND e.severity IN ('warning', 'critical') AND e.ts > now() - interval '7 days'
  UNION ALL
  SELECT r.started_at, h.name, NULL, 'warning', 'selftest_run', r.kind || '{selftest_msg}',
         jsonb_build_object('results', r.results)
  FROM selftest_runs r JOIN hosts h ON h.id = r.host_id
  WHERE {HOSTF} AND r.problems > 0 AND r.started_at > now() - interval '30 days'
    AND r.started_at <= now() - interval '7 days'
)
SELECT ts AS "{q(T['time'])}", host AS "{q(T['pc'])}", severity AS "{q(T['severity'])}", message AS "{q(T['pr_what'])}",
  CASE
    WHEN kind IN ('selftest_done', 'selftest_run') THEN (
      SELECT string_agg((x->>'dev') || ' ' || (x->>'icon') || ' ' || CASE
               WHEN x->>'state' = 'missing' THEN '{lit(T['pr_missing'])}'
               WHEN x->>'state' = 'running' THEN '{lit(T['pr_running'])}'
               WHEN x->>'passed' = 'true' AND x->>'icon' = '✅' THEN '{lit(T['pr_passed'])}'
               WHEN x->>'passed' = 'true' THEN '{lit(T['pr_passed_smart'])}'
               ELSE coalesce(nullif(x->>'status', ''), '{lit(T['aborted'])}') END, ' · ')
      FROM jsonb_array_elements(coalesce(details->'results', '[]'::jsonb)) x)
    WHEN kind = 'kernel_io' THEN
      '{lit(T['pr_devices'])}' || coalesce((SELECT string_agg(key || ' ×' || value, ', ')
                                            FROM jsonb_each_text(coalesce(details->'by_dev', '{{}}'::jsonb))), '?')
      || ' · ' || coalesce((SELECT string_agg(regexp_replace(s, '^\\S+ \\S+ kernel: ', ''), ' | ')
                            FROM jsonb_array_elements_text(coalesce(details->'sample', '[]'::jsonb)) s), '')
    WHEN kind = 'smartd' THEN '{lit(T['pr_type'])}' || coalesce(details->>'failtype', '?')
    ELSE coalesce(dev, '')
  END AS "{q(T['pr_details'])}",
  CASE
{when}
    ELSE ''
  END AS "{q(T['pr_todo'])}"
FROM p ORDER BY ts DESC LIMIT 50""", 0, y, 24, 6, overrides=[
            col(T["time"], unit("dateTimeAsIso"), self.width(220)), col(T["pc"], self.width(130)),
            col(T["severity"], *self.vmap(sev), self.width(120)), col(T["pr_what"], self.width(303)),
            col(T["pr_details"], self.WRAP, self.width(953)), col(T["pr_todo"], self.WRAP, self.width(870)),
        ], desc=T["pr_desc"], no_value=T["pr_none"]))
        y += 6

        # --- PCs · ПК ---
        P.append(self.row(T["pcs_row"], y)); y += 1
        P.append(self.table(T["pcs"], f"""SELECT h.name AS "{q(T['pc'])}",
  CASE WHEN h.last_report_at > now() - {ONLINE} THEN 1 ELSE 0 END AS "{q(T['online'])}",
  h.last_report_at AS "{q(T['last_report'])}",
  b.booted_at AS "{q(T['booted'])}",
  CASE WHEN h.last_report_at > now() - {ONLINE} THEN extract(epoch FROM now() - b.booted_at) END AS "{q(T['running'])}",
  (SELECT count(*) FROM boots x WHERE x.host_id = h.id AND x.booted_at > now() - interval '7 days') AS "{q(T['boots7'])}",
  (SELECT count(*) FROM disks d WHERE d.host_id = h.id) AS "{q(T['disks'])}",
  h.info->>'os' AS "{q(T['os'])}", h.info->>'kernel' AS "{q(T['kernel'])}", h.info->>'board' AS "{q(T['board'])}",
  concat_ws(' · ', h.info->>'bios', h.info->>'bios_date') AS "{q(T['bios'])}",
  h.info->>'cpu' AS "{q(T['cpu'])}", round((h.info->>'mem_bytes')::numeric / 1073741824) AS "{q(T['ram'])}",
  h.agent_version AS "{q(T['agent'])}"
FROM hosts h LEFT JOIN LATERAL (SELECT booted_at FROM boots WHERE host_id = h.id ORDER BY booted_at DESC LIMIT 1) b ON true
WHERE {HOSTF} ORDER BY 1""", 0, y, 24, 11, overrides=[
            col(T["online"], *self.vmap({"1": (T["online"], GREEN), "0": (T["off"], GREY)})),
            col(T["last_report"], unit("dateTimeFromNow")), col(T["booted"], unit("dateTimeAsIso")),
            col(T["running"], unit("s"), dec(0)),
        ]))
        y += 11
        P += [
            self.ts(T["hours_day"], [self.sql(f"""WITH days AS (
  SELECT (dl AT TIME ZONE '$tz') AS d0, ((dl + interval '1 day') AT TIME ZONE '$tz') AS d1
  FROM generate_series(date_trunc('day', $__timeFrom()::timestamptz AT TIME ZONE '$tz'),
                       $__timeTo()::timestamptz AT TIME ZONE '$tz', interval '1 day') AS dl)
SELECT days.d0 AS time, h.name AS metric,
  round(sum(extract(epoch FROM LEAST(b.last_report_at, days.d1) - GREATEST(b.booted_at, days.d0)))::numeric / 3600, 1) AS "{q(T['hours'])}"
FROM days JOIN boots b ON b.booted_at < days.d1 AND b.last_report_at > days.d0
JOIN hosts h ON h.id = b.host_id WHERE {HOSTF} GROUP BY 1, 2 ORDER BY 1""", fmt="time_series")],
                    0, y, 12, 8, draw="bars", decimals=1, unit="h", desc=T["hours_desc"]),
            self.ts(T["boots_day"], [self.sql(f"SELECT $__timeGroupAlias(b.booted_at, '1d'), h.name AS metric, count(*) AS "
                                             f"\"{q(T['boots'])}\" FROM boots b JOIN hosts h ON h.id = b.host_id "
                                             f"WHERE $__timeFilter(b.booted_at) AND {HOSTF} GROUP BY 1, 2 ORDER BY 1",
                                             fmt="time_series")], 12, y, 12, 8, draw="bars", decimals=0),
        ]
        y += 8
        P.append(self.table(T["sessions"], f"""SELECT h.name AS "{q(T['pc'])}", b.booted_at AS "{q(T['booted'])}",
  b.last_report_at AS "{q(T['last_report'])}",
  extract(epoch FROM b.last_report_at - b.booted_at) AS "{q(T['duration'])}",
  CASE WHEN b.last_report_at > now() - {ONLINE} AND b.id = (SELECT id FROM boots z WHERE z.host_id = h.id ORDER BY booted_at DESC LIMIT 1)
       THEN '{T['ongoing']}' ELSE '{T['ended']}' END AS "{q(T['session'])}",
  b.reports AS "{q(T['reports'])}", b.info->>'kernel' AS "{q(T['kernel'])}", b.info->>'os' AS "{q(T['os'])}"
FROM boots b JOIN hosts h ON h.id = b.host_id
WHERE {HOSTF} AND b.last_report_at > $__timeFrom()::timestamptz ORDER BY b.booted_at DESC LIMIT 50""", 0, y, 24, 7, overrides=[
            col(T["booted"], unit("dateTimeAsIso")), col(T["last_report"], unit("dateTimeAsIso")),
            col(T["duration"], unit("s"), dec(0)),
            col(T["session"], *self.vmap({T["ongoing"]: (T["ongoing"], GREEN), T["ended"]: (T["ended"], GREY)})),
        ]))
        y += 7

        # --- disks now · диски сейчас ---
        P.append(self.row(T["disks_row"], y)); y += 1
        P.append(self.table(T["disks"], f"""SELECT h.name AS "{q(T['pc'])}", d.device AS "{q(T['disk'])}",
  d.model AS "{q(T['model'])}", d.serial AS "{q(T['serial'])}", d.size_bytes AS "{q(T['size'])}",
  CASE WHEN d.protocol = 'NVMe' THEN 'NVMe' WHEN d.rotation_rate = 0 THEN 'SSD' ELSE 'HDD' END AS "{q(T['type'])}",
  CASE WHEN d.missing_count >= 2 THEN 'gone' WHEN d.last_data_at IS NULL OR d.last_data_at < now() - {ONLINE} THEN 'nodata'
       WHEN d.standby THEN 'asleep' ELSE 'working' END AS "{q(T['state'])}",
  CASE WHEN d.smart_passed THEN 'PASSED' WHEN d.smart_passed = false THEN 'FAILED' END AS "SMART",
  d.temperature AS "{q(T['t'])}", d.power_on_hours AS "{q(T['poh'])}", d.power_cycles AS "{q(T['cycles'])}",
  {grown_sample('realloc')} AS "{q(T['realloc'])}", {grown_sample('pending')} AS "{q(T['pending'])}",
  {grown_sample('offline_unc')} AS "{q(T['offunc'])}", {grown_attr('reported_unc', 187)} AS "187",
  {grown_sample('crc')} AS "{q(T['crc'])}", {grown_sample('ata_errors')} AS "{q(T['errlog'])}",
  d.load_cycles AS "{q(T['loads'])}", d.spin_retry AS "{q(T['spin'])}", d.percentage_used AS "{q(T['wear'])}",
  d.nvme_media_errors AS "{q(T['nvme_err'])}", d.data_written_bytes AS "{q(T['written'])}",
  d.interface_speed AS "{q(T['iface'])}",
  CASE WHEN d.last_selftest_passed THEN '✅ ' WHEN d.last_selftest_passed = false THEN '❌ ' ELSE '' END
    || coalesce(d.last_selftest_status, '—') AS "{q(T['last_selftest'])}",
  CASE WHEN d.last_selftest_hours IS NOT NULL AND d.power_on_hours IS NOT NULL
       THEN ((d.power_on_hours - d.last_selftest_hours) % 65536 + 65536) % 65536 END AS "{q(T['selftest_ago'])}",
  d.last_data_at AS "{q(T['data_at'])}", d.firmware AS "{q(T['fw'])}"
FROM disks d JOIN hosts h ON h.id = d.host_id WHERE {HOSTF} ORDER BY 1, 2""", 0, y, 24, 17, overrides=[
            col(T["size"], unit("decbytes"), dec(0)), col(T["written"], unit("decbytes"), dec(1)),
            col(T["poh"], unit("h"), dec(0)),
            col(T["t"], *self.bg((GREEN, None), (YELLOW, 45), (ORANGE, 50), (RED, 55))),
            col(T["realloc"], *self.grown_cell(GREEN, RED, True)), col(T["pending"], *self.grown_cell(GREEN, RED, True)),
            col(T["offunc"], *self.grown_cell(GREEN, RED, True)), col("187", *self.grown_cell(TEXT, ORANGE)),
            col(T["crc"], *self.grown_cell(TEXT, ORANGE)), col(T["errlog"], *self.grown_cell(TEXT, ORANGE)),
            col(T["nvme_err"], *self.bg((GREEN, None), (RED, 1))),
            col(T["wear"], unit("percent"), *self.ctext((GREEN, None), (ORANGE, 80), (RED, 90))),
            col("SMART", *self.vmap({"PASSED": ("PASSED", GREEN), "FAILED": ("FAILED", RED)})),
            col(T["state"], *self.vmap({"working": (T["working"], GREEN), "asleep": ("💤 " + T["asleep"], BLUE),
                                        "gone": ("❓ " + T["gone"], RED), "nodata": (T["pc_off"], GREY)})),
            col(T["data_at"], unit("dateTimeFromNow")), col(T["model"], self.width(272)),
        ], desc=T["disks_desc"]))
        y += 17
        P.append({"id": self.id(), "type": "bargauge", "title": T["temp_now"], "datasource": PG,
                  "gridPos": {"h": 7, "w": 24, "x": 0, "y": y},
                  "targets": [self.sql(f"SELECT {DISKNAME} AS metric, d.temperature AS value FROM {DH} "
                                       f"AND d.last_data_at > now() - {ONLINE} AND NOT d.standby AND d.temperature IS NOT NULL "
                                       "ORDER BY 1")],
                  "fieldConfig": {"defaults": {"unit": "celsius", "min": 15, "max": 65, "noValue": T["pcs_off"],
                                               "color": {"mode": "thresholds"},
                                               "thresholds": {"mode": "absolute",
                                                              "steps": S((GREEN, None), (YELLOW, 45), (ORANGE, 50), (RED, 55))}},
                                  "overrides": []},
                  "options": {"orientation": "horizontal", "displayMode": "gradient", "showUnfilled": True,
                              "valueMode": "color", "namePlacement": "left", "sizing": "auto",
                              "reduceOptions": {"calcs": ["lastNotNull"], "fields": "/^value$/", "values": True}}})
        y += 7

        # --- history · история ---
        P.append(self.row(T["history_row"], y)); y += 1
        P.append(self.ts(T["temps"], [self.sql(f"SELECT $__timeGroupAlias(s.ts, '10m'), {DISKNAME} AS metric, "
                                               f"max(s.temperature) AS \" \" FROM {SAMPLES} WHERE $__timeFilter(s.ts) "
                                               f"AND {HOSTF} GROUP BY 1, 2 ORDER BY 1", fmt="time_series")],
                         0, y, 24, 9, unit="celsius", decimals=0, soft_min=None, desc=T["temps_desc"]))
        y += 9
        P += [
            self.ts(T["bad_hist"], [self.sql(
                f"SELECT $__timeGroupAlias(s.ts, '1h'), {DISKNAME} AS metric, "
                "max(coalesce(s.realloc, 0) + coalesce(s.pending, 0) + coalesce(s.offline_unc, 0)) AS \" \" "
                f"FROM {SAMPLES} WHERE $__timeFilter(s.ts) AND {HOSTF} AND s.disk_id IN (SELECT disk_id FROM disk_samples "
                "WHERE coalesce(realloc, 0) + coalesce(pending, 0) + coalesce(offline_unc, 0) > 0) GROUP BY 1, 2 ORDER BY 1",
                fmt="time_series")], 0, y, 12, 8, decimals=0, gap_ms=6 * 3600000, no_value=T["no_disks_ok"],
                desc=T["bad_hist_desc"]),
            self.ts(T["crc_hist"], [self.sql(
                f"SELECT $__timeGroupAlias(s.ts, '1h'), {DISKNAME} AS metric, max(s.crc) AS \" \" "
                f"FROM {SAMPLES} WHERE $__timeFilter(s.ts) AND {HOSTF} AND s.disk_id IN (SELECT disk_id FROM disk_samples "
                "WHERE crc > 0) GROUP BY 1, 2 ORDER BY 1", fmt="time_series")], 12, y, 12, 8, decimals=0,
                gap_ms=6 * 3600000, no_value=T["no_disks_ok"], desc=T["crc_desc"]),
        ]
        y += 8
        P += [
            self.ts(T["written_hist"], [self.sql(
                f"SELECT $__timeGroupAlias(s.ts, '1h'), {DISKNAME} AS metric, max(s.data_written_bytes) AS \" \" "
                f"FROM {SAMPLES} WHERE $__timeFilter(s.ts) AND {HOSTF} AND (d.rotation_rate = 0 OR d.protocol = 'NVMe') "
                "AND s.data_written_bytes IS NOT NULL GROUP BY 1, 2 ORDER BY 1", fmt="time_series")],
                0, y, 12, 8, unit="decbytes", gap_ms=6 * 3600000, soft_min=None),
            self.ts(T["errlog_hist"], [self.sql(
                f"SELECT $__timeGroupAlias(s.ts, '1h'), {DISKNAME} AS metric, max(s.ata_errors) AS \" \" "
                f"FROM {SAMPLES} WHERE $__timeFilter(s.ts) AND {HOSTF} AND s.disk_id IN (SELECT disk_id FROM disk_samples "
                "WHERE ata_errors > 0) GROUP BY 1, 2 ORDER BY 1", fmt="time_series")], 12, y, 12, 8, decimals=0,
                gap_ms=6 * 3600000, no_value=T["errlog_empty"]),
        ]
        y += 8

        # --- self-tests · самотесты ---
        P.append(self.row(T["tests_row"], y)); y += 1
        P.append(self.table(T["runs"], f"""SELECT r.started_at AS "{q(T['started'])}", h.name AS "{q(T['pc'])}",
  CASE WHEN r.kind = 'short' THEN '{T['short']}' ELSE r.kind END AS "{q(T['test'])}",
  CASE WHEN r.finished_at IS NULL THEN '{T['running_or_lost']}' WHEN r.problems = 0 THEN '{T['no_errors']}'
       ELSE '{T['remarks']}' || r.problems END AS "{q(T['result'])}",
  r.total AS "{q(T['disks'])}", extract(epoch FROM r.finished_at - r.started_at) AS "{q(T['to_result'])}",
  (SELECT string_agg((x->>'icon') || ' ' || (x->>'dev'), '  ')
     FROM jsonb_array_elements(coalesce(r.results, '[]'::jsonb)) x) AS "{q(T['disk'])}"
FROM selftest_runs r JOIN hosts h ON h.id = r.host_id
WHERE {HOSTF} AND $__timeFilter(r.started_at) ORDER BY r.started_at DESC LIMIT 100""", 0, y, 12, 8, overrides=[
            col(T["started"], unit("dateTimeAsIso")), col(T["to_result"], unit("s"), dec(0)),
        ], no_value=T["no_tests"]))
        P.append(self.table(T["disk_log"], f"""SELECT t.first_seen_at AS "{q(T['seen'])}", h.name AS "{q(T['pc'])}",
  d.device AS "{q(T['disk'])}", d.model AS "{q(T['model'])}", t.test_type AS "{q(T['test'])}",
  t.status AS "{q(T['result'])}",
  CASE WHEN t.passed THEN 'ok' WHEN t.passed = false THEN 'error' ELSE 'aborted' END AS "{q(T['outcome'])}",
  NULLIF(t.lifetime_hours, -1) AS "{q(T['life_h'])}", t.lba_first_error AS "{q(T['lba'])}"
FROM selftests t JOIN disks d ON d.id = t.disk_id LEFT JOIN hosts h ON h.id = d.host_id
WHERE (h.name IN ($host) OR h.name IS NULL) ORDER BY t.first_seen_at DESC, t.lifetime_hours DESC LIMIT 200""", 12, y, 12, 8,
            overrides=[col(T["seen"], unit("dateTimeAsIso")),
                       col(T["outcome"], *self.vmap({"ok": (T["ok"], GREEN), "error": (T["error"], RED),
                                                     "aborted": (T["aborted"], ORANGE)}))],
            desc=T["disk_log_desc"]))
        y += 8

        # --- events · события ---
        P.append(self.row(T["events_row"], y)); y += 1
        P.append(self.ts(T["events_day"], [self.sql("SELECT $__timeGroupAlias(e.ts, '1d'), e.severity AS metric, count(*) AS \" \" "
                                                    "FROM events e LEFT JOIN hosts h ON h.id = e.host_id WHERE $__timeFilter(e.ts) "
                                                    "AND (h.name IN ($host) OR h.name IS NULL) GROUP BY 1, 2 ORDER BY 1",
                                                    fmt="time_series")], 0, y, 8, 12, draw="bars", stack=True, decimals=0,
                         overrides=[self.color_ov("critical", RED), self.color_ov("warning", ORANGE),
                                    self.color_ov("info", BLUE)]))
        P.append(self.table(T["events"], f"""SELECT e.ts AS "{q(T['time'])}", h.name AS "{q(T['pc'])}", d.device AS "{q(T['disk'])}",
  e.severity AS "{q(T['severity'])}", e.kind AS "{q(T['kind'])}", e.message AS "{q(T['what'])}"
FROM events e LEFT JOIN hosts h ON h.id = e.host_id LEFT JOIN disks d ON d.id = e.disk_id
WHERE $__timeFilter(e.ts) AND (h.name IN ($host) OR h.name IS NULL) ORDER BY e.ts DESC LIMIT 300""", 8, y, 16, 12, overrides=[
            col(T["time"], unit("dateTimeAsIso")), col(T["severity"], *self.vmap(sev)),
        ], no_value=T["no_events"]))
        y += 12

        # --- service details · подробности сервиса ---
        P.append(self.row(T["svc_row"], y)); y += 1
        # EN: Telegram messages on the left (11x15), "by result" and "accepted" stacked on the right;
        #   panel order = Grafana's own (by y, then x), so a dashboard saved from the UI compares cleanly
        # RU: Сообщения Telegram слева (11x15), "по итогу" и "принятые" друг над другом справа;
        #   порядок панелей - как в самой Grafana (по y, затем по x), чтобы дашборд, сохранённый из интерфейса, сравнивался без лишних отличий
        P += [
            self.table(T["tg_msgs"], f"""SELECT n.created_at AS "{q(T['created'])}", h.name AS "{q(T['pc'])}",
  n.kind AS "{q(T['kind'])}", n.state AS "{q(T['state'])}", n.attempts AS "{q(T['tries'])}",
  n.sent_at AS "{q(T['sent_at'])}", n.last_error AS "{q(T['error'])}"
FROM notifications n LEFT JOIN hosts h ON h.id = n.host_id ORDER BY n.id DESC LIMIT 30""", 0, y, 11, 15, overrides=[
                col(T["created"], unit("dateTimeAsIso")), col(T["sent_at"], unit("dateTimeAsIso")),
                col(T["state"], *self.vmap({"sent": (T["sent"], GREEN), "deleted": (T["replaced"], GREY),
                                            "pending": (T["queued"], ORANGE), "failed": (T["not_sent"], RED)}))]),
            self.ts(T["by_result"], [self.tgt(f"sum by (result) (increase(desktop_hdd_stats_requests_total{{{J}}}[$__interval]))",
                                              "{{result}}", interval="1h")], 11, y, 12, 7, draw="bars", stack=True, decimals=0,
                    ds=PROM, desc=T["by_result_desc"],
                    overrides=[self.color_ov("ok", GREEN), self.color_ov("duplicate", GREY), self.color_ov("auth", RED),
                               self.color_ov("auth_blocked", RED), self.color_ov("rate", ORANGE),
                               self.color_ov("bad", ORANGE), self.color_ov("host_mismatch", RED),
                               self.color_ov("db", PURPLE)]),
            self.ts(T["accepted"], [self.tgt(f"sum by (host) (increase(desktop_hdd_reports_total{{{J}}}[$__interval]))", "{{host}}",
                                             interval="1h")], 11, y + 7, 12, 8, draw="bars", stack=True, decimals=0, ds=PROM),
        ]

        return {
            "uid": f"desktop-hdd-{self.lang}", "title": T["title"],
            "tags": ["desktop-hdd-stats", "smart", "disks"], "timezone": "browser", "schemaVersion": 39,
            "editable": True, "graphTooltip": 1, "refresh": "5m", "time": {"from": "now-7d", "to": "now"},
            "templating": {"list": [
                {"name": "ds_prom", "label": "Prometheus", "type": "datasource", "query": "prometheus", "refresh": 1,
                 "current": {}, "hide": 0},
                {"name": "ds_pg", "label": "PostgreSQL", "type": "datasource", "query": "grafana-postgresql-datasource",
                 "refresh": 1, "current": {}, "hide": 0},
                {"name": "host", "label": T["pc"], "type": "query", "datasource": PG, "refresh": 1, "multi": True,
                 "includeAll": True, "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
                 "query": "SELECT name FROM hosts ORDER BY 1", "definition": "SELECT name FROM hosts ORDER BY 1", "sort": 1},
                {"name": "tz", "label": T["tz_label"], "type": "textbox", "query": "UTC",
                 "current": {"text": "UTC", "value": "UTC"}, "hide": 0},
            ]},
            "annotations": {"list": [{
                "name": T["annot"], "datasource": PG, "enable": True, "iconColor": RED,
                "target": {"rawQuery": True, "format": "table", "editorMode": "code",
                           "rawSql": "SELECT e.ts AS time, h.name || ': ' || e.message AS text, e.severity AS tags FROM events e "
                                     "LEFT JOIN hosts h ON h.id = e.host_id WHERE $__timeFilter(e.ts) AND e.severity <> 'info' "
                                     "AND (h.name IN ($host) OR h.name IS NULL)"}}]},
            "panels": P,
        }


def render(lang: str) -> str:
    return json.dumps(Builder(lang).build(), ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str]) -> int:
    check = "--check" in argv
    bad = 0
    for lang in TX:
        path = OUT / f"desktop-hdd-{lang}.json"
        text = render(lang)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print(f"{path.relative_to(ROOT)} is out of date: run python3 tools/make-dashboards.py")
                bad = 1
        else:
            OUT.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
