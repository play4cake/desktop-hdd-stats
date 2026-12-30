"""EN: Every user-visible text of the Telegram messages and stored events, in English and Russian.

   The language is process-wide: set_lang() once at start (Service does it from UI_LANG), then t(key, **kw).
   Event messages are stored in the database in the language that was active when the report arrived.
RU: Все видимые пользователю тексты сообщений Telegram и сохраняемых событий, на английском и русском.

   Язык один на весь процесс: set_lang() один раз при старте (Service берёт его из UI_LANG), затем t(key, **kw).
   Сообщения событий хранятся в базе на том языке, который действовал, когда пришёл отчёт.
"""
from __future__ import annotations

LANGS = ("en", "ru")
DEFAULT_LANG = "en"

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        # self-test kind words · слова для вида самотеста
        "kind_short": "short",
        "kind_long": "long",
        # disk row: "sda WD10EZEX-00WN4A0   1T 29° 4.4k h pend.2" · строка диска
        "hours_unit": "h",
        "row_realloc": "realloc.",
        "row_pending": "pend.",
        "row_offline_unc": "uncorr.",
        "row_nvme_media_errors": "err.",
        # Telegram messages · сообщения Telegram
        "late": "🕓 <i>collected {when}, delivered late</i>",
        "visor_bypass": "<i>⚠️ bypassing the gateway: down for {min} min</i>",
        "selftest_running": "▶️ <b>SMART: {kind} self-test running</b>",
        "selftest_times": "{start} → ~{end} · result ~{report}",
        "selftest_no_disks": "no disks to test",
        "selftest_ok": "✅ <b>SMART: {kind} self-test — {total}/{total} passed</b>",
        "selftest_issues": "⚠️ <b>SMART: {kind} self-test — issues: {bad} of {total}</b>",
        "problems_critical": "🚨 <b>SMART: serious disk problem</b>",
        "problems_warning": "⚠️ <b>SMART: disk warnings</b>",
        "disk_changes": "💽 <b>Disks: changes</b>",
        "kernel_errors": "⚠️ <b>Kernel: disk I/O errors — {total}</b>",
        "new_host": "🆕 <b>New PC in {service}</b> · disks: {disks}",
        "test_message": "🧪 <b>{service}: test message</b>\nbot and chat are working",
        # self-test result notes · примечания к итогу самотеста
        "note_running": "did not finish in time",
        "note_missing": "no entry in the self-test log",
        "note_unsupported": "the firmware keeps no self-test log",
        "note_error": "error",
        "note_aborted": "test aborted",
        # counters that must not grow (analyze.GROWTH_FIELDS) · счётчики, которые не должны расти (analyze.GROWTH_FIELDS)
        "growth_realloc": "reallocated sectors (5)",
        "growth_pending": "pending sectors (197)",
        "growth_offline_unc": "uncorrectable sectors (198)",
        "growth_reported_unc": "uncorrectable errors (187)",
        "growth_crc": "cable/port CRC errors (199)",
        "growth_ata_errors": "ATA error log entries",
        "growth_nvme_media_errors": "NVMe media errors",
        # EN: other ATA attributes (analyze.ATTR_GROWTH / ATTR_SHRINK): label and hint
        # RU: остальные ATA-атрибуты (analyze.ATTR_GROWTH / ATTR_SHRINK): подпись и подсказка
        "attr_10": "spin-up retries (10)",
        "hint_10": "motor or weak power supply",
        "attr_160": "SSD uncorrectable errors (160)",
        "hint_160": "data may have been lost",
        "attr_161": "SSD spare blocks (161)",
        "attr_171": "flash program failures (171)",
        "hint_171": "SSD wear",
        "attr_172": "flash erase failures (172)",
        "hint_172": "SSD wear",
        "attr_174": "unexpected power losses (174)",
        "hint_174": "shut down without flushing the cache: power or the power button",
        "attr_180": "SSD spare blocks (180)",
        "attr_181": "flash program failures (181)",
        "hint_181": "SSD wear",
        "attr_182": "flash erase failures (182)",
        "hint_182": "SSD wear",
        "attr_183": "runtime errors (183)",
        "hint_183": "SATA link or bad blocks",
        "attr_184": "end-to-end data errors (184)",
        "hint_184": "disk cache or controller",
        "attr_188": "command timeouts (188)",
        "hint_188": "cable, power or controller",
        "attr_189": "high fly writes (189)",
        "hint_189": "vibration or a knock",
        "attr_191": "shock sensor events (191)",
        "hint_191": "a knock or vibration",
        "attr_196": "reallocation events (196)",
        "hint_196": "the disk is moving bad sectors",
        "attr_200": "write errors (200)",
        "hint_200": "surface or heads",
        "attr_202": "data address mark errors (202)",
        "hint_202": "surface or heads",
        # NVMe counters (analyze.NVME_GROWTH) · счётчики NVMe (analyze.NVME_GROWTH)
        "growth_nvme_unsafe_shutdowns": "NVMe unsafe shutdowns",
        "hint_nvme_unsafe_shutdowns": "power was lost or the PC was switched off with the button",
        "growth_nvme_err_log_entries": "NVMe error log entries",
        "hint_nvme_err_log_entries": "usually harmless: this is how NVMe answers unsupported commands",
        # NVMe critical_warning bits · биты NVMe critical_warning
        "cw_01": "spare below threshold",
        "cw_02": "temperature out of range",
        "cw_04": "reliability degraded",
        "cw_08": "read-only",
        "cw_10": "volatile memory backup failed",
        "cw_20": "PMR read-only",
        "cw_unknown": "unknown bit",
        # events (stored in the database and shown in Telegram) · события (хранятся в базе и показываются в Telegram)
        "ev_health_failed": "{name}: SMART status FAILED (the drive reports its own failure)",
        "ev_ssd_wear": "{name}: SSD wear reached {pct}%",
        "ev_nvme_spare_low": "{name}: NVMe spare {spare}% below threshold {threshold}%",
        "ev_overheat": "{name}: overheat {temp}° (limit {limit}°)",
        "ev_overheat_clear": "{name}: temperature back to normal, {temp}°",
        "ev_ssd_spare_used": "{name}: {what} {old} → {new}{delta} — the SSD is using up its spare blocks",
        "ev_attr_failing": "{name}: attribute {aid} {attr} reached its threshold ({value} ≤ {thresh}) — the drive predicts its failure",
        "ev_attr_failed_past": "{name}: attribute {aid} {attr} has reached its threshold before (In_the_past)",
        "ev_link_speed_drop": "{name}: SATA link {old} → {new} — cable or port (the disk lowered its speed)",
        "ev_link_speed_restored": "{name}: SATA link back to {new}",
        "ev_nvme_critical_warning": "{name}: NVMe critical warning 0x{cw:02x} — {bits}",
        "ev_new_disk": "🆕 new disk: {label} {size} · {serial}",
        "ev_no_serial": "no serial",
        "ev_disk_moved": "🔀 disk moved from {old}: {label} · {serial}",
        "ev_disk_back": "✅ disk back in place: {label}",
        "ev_disk_missing": "❓ disk missing: {dev} {model} {size} · {serial} (absent from two reports in a row)",
        "ev_selftest_started": "{kind}: self-test started on {disks} disks",
        "ev_selftest_done": "{kind}: self-test — {ok}/{total} passed",
        "ev_kernel_io": "kernel: disk I/O errors {total}",
        # EN: the disk in event lines: "sdb WD10EZEX-00WN4A0 SN …AL0005" (the tail is enough to find it in smartctl -i)
        # RU: диск в строках событий: "sdb WD10EZEX-00WN4A0 SN …AL0005" (конца номера хватает, чтобы найти диск в smartctl -i)
        "disk_serial": "SN {sn}",
        # EN: what to do (the 👉 line of a message): one short hint per event, equal hints are shown once
        # RU: что делать (строка 👉 в сообщении): одна короткая подсказка на событие, одинаковые показываются один раз
        "todo_copy": "copy the important data off the disk, then run a long self-test (smartctl -t long)",
        "todo_replace": "copy the data and get a replacement disk ready",
        "todo_watch": "watch it on the Desktop disks dashboard; if it keeps growing, copy the data",
        "todo_cable": "reseat or replace the SATA cable, try another port",
        "todo_power": "check the power of the disk (cable, PSU) and shut the PC down properly",
        "todo_ssd": "the SSD is wearing out: copy the data, plan a replacement",
        "todo_cool": "check the airflow over the disk and the dust in the case",
        "todo_xerror": "error log: sudo smartctl -l xerror on this PC",
        "todo_vibration": "put the PC on a steady place, away from vibration",
        "todo_cable_power": "check the data and power cables of the disk, try another port",
        "todo_smartd": "details: sudo smartctl -x {dev} on this PC",
        "todo_kernel_log": "log: journalctl -k",
        "kernel_quiet": "(the next such message comes no earlier than in {min} min)",
        "selftest_next": "next self-test ~{when}",
        "pc_online": "🟢 {host} is online",
    },
    "ru": {
        "kind_short": "короткий",
        "kind_long": "длинный",
        "hours_unit": "ч",
        "row_realloc": "пере.",
        "row_pending": "ожид.",
        "row_offline_unc": "некор.",
        "row_nvme_media_errors": "ошиб.",
        "late": "🕓 <i>собрано {when}, доставлено с опозданием</i>",
        "visor_bypass": "<i>⚠️ мимо шлюза: недоступен {min} мин</i>",
        "selftest_running": "▶️ <b>SMART: {kind} самотест идёт</b>",
        "selftest_times": "{start} → ~{end} · итог ~{report}",
        "selftest_no_disks": "дисков для теста нет",
        "selftest_ok": "✅ <b>SMART: {kind} самотест — {total}/{total} без ошибок</b>",
        "selftest_issues": "⚠️ <b>SMART: {kind} самотест — замечаний: {bad} из {total}</b>",
        "problems_critical": "🚨 <b>SMART: серьёзная проблема с диском</b>",
        "problems_warning": "⚠️ <b>SMART: замечания по дискам</b>",
        "disk_changes": "💽 <b>Диски: изменения</b>",
        "kernel_errors": "⚠️ <b>Ядро: ошибки ввода-вывода дисков — {total}</b>",
        "new_host": "🆕 <b>Новый ПК в {service}</b> · дисков: {disks}",
        "test_message": "🧪 <b>{service}: тестовое сообщение</b>\nбот и чат работают",
        "note_running": "не завершился за отведённое время",
        "note_missing": "нет записи в журнале самотестов",
        "note_unsupported": "прошивка не ведёт журнал самотестов",
        "note_error": "ошибка",
        "note_aborted": "тест прерван",
        "growth_realloc": "переназначенные сектора (5)",
        "growth_pending": "ожидающие сектора (197)",
        "growth_offline_unc": "неисправимые сектора (198)",
        "growth_reported_unc": "неисправимые ошибки (187)",
        "growth_crc": "CRC-ошибки кабеля/порта (199)",
        "growth_ata_errors": "записи в журнале ошибок ATA",
        "growth_nvme_media_errors": "ошибки носителя NVMe",
        "attr_10": "повторные раскрутки шпинделя (10)",
        "hint_10": "мотор или слабое питание",
        "attr_160": "неисправимые ошибки SSD (160)",
        "hint_160": "данные могли потеряться",
        "attr_161": "резервные блоки SSD (161)",
        "attr_171": "сбои записи флеш-памяти (171)",
        "hint_171": "износ SSD",
        "attr_172": "сбои стирания флеш-памяти (172)",
        "hint_172": "износ SSD",
        "attr_174": "внезапные потери питания (174)",
        "hint_174": "выключение без сброса кэша: питание или кнопка",
        "attr_180": "резервные блоки SSD (180)",
        "attr_181": "сбои записи флеш-памяти (181)",
        "hint_181": "износ SSD",
        "attr_182": "сбои стирания флеш-памяти (182)",
        "hint_182": "износ SSD",
        "attr_183": "ошибки в работе (183)",
        "hint_183": "SATA-канал или плохие блоки",
        "attr_184": "ошибки сквозной проверки данных (184)",
        "hint_184": "кэш или контроллер диска",
        "attr_188": "таймауты команд (188)",
        "hint_188": "кабель, питание или контроллер",
        "attr_189": "высокие пролёты головок (189)",
        "hint_189": "вибрация или удар",
        "attr_191": "срабатывания датчика удара (191)",
        "hint_191": "удар или вибрация",
        "attr_196": "события переназначения (196)",
        "hint_196": "диск переносит сбойные сектора",
        "attr_200": "ошибки записи (200)",
        "hint_200": "поверхность или головки",
        "attr_202": "ошибки адресных меток (202)",
        "hint_202": "поверхность или головки",
        "growth_nvme_unsafe_shutdowns": "небезопасные выключения NVMe",
        "hint_nvme_unsafe_shutdowns": "питание пропало или ПК выключен кнопкой",
        "growth_nvme_err_log_entries": "записи журнала ошибок NVMe",
        "hint_nvme_err_log_entries": "обычно безвредны: так NVMe отвечает на неподдерживаемые команды",
        "cw_01": "резерв ниже порога",
        "cw_02": "температура вне нормы",
        "cw_04": "надёжность снижена",
        "cw_08": "только чтение",
        "cw_10": "резервная память (кэш) отказала",
        "cw_20": "PMR только чтение",
        "cw_unknown": "неизвестный бит",
        "ev_health_failed": "{name}: SMART-статус FAILED (диск сам сообщает об отказе)",
        "ev_ssd_wear": "{name}: износ SSD достиг {pct}%",
        "ev_nvme_spare_low": "{name}: резерв NVMe {spare}% ниже порога {threshold}%",
        "ev_overheat": "{name}: перегрев {temp}° (порог {limit}°)",
        "ev_overheat_clear": "{name}: температура снова в норме, {temp}°",
        "ev_ssd_spare_used": "{name}: {what} {old} → {new}{delta} — SSD расходует запас блоков",
        "ev_attr_failing": "{name}: атрибут {aid} {attr} дошёл до порога ({value} ≤ {thresh}) — диск предупреждает об отказе",
        "ev_attr_failed_past": "{name}: атрибут {aid} {attr} уже доходил до порога (In_the_past)",
        "ev_link_speed_drop": "{name}: SATA-канал {old} → {new} — кабель или порт (диск сбросил скорость)",
        "ev_link_speed_restored": "{name}: SATA-канал снова {new}",
        "ev_nvme_critical_warning": "{name}: NVMe critical warning 0x{cw:02x} — {bits}",
        "ev_new_disk": "🆕 новый диск: {label} {size} · {serial}",
        "ev_no_serial": "без серийного №",
        "ev_disk_moved": "🔀 диск переехал с {old}: {label} · {serial}",
        "ev_disk_back": "✅ диск снова на месте: {label}",
        "ev_disk_missing": "❓ пропал диск: {dev} {model} {size} · {serial} (нет в двух отчётах подряд)",
        "ev_selftest_started": "{kind}: самотест запущен на {disks} дисках",
        "ev_selftest_done": "{kind}: самотест — {ok}/{total} без ошибок",
        "ev_kernel_io": "ядро: ошибок ввода-вывода дисков {total}",
        "disk_serial": "№{sn}",
        "todo_copy": "скопируйте важные данные с диска, затем длинный самотест (smartctl -t long)",
        "todo_replace": "скопируйте данные и готовьте замену диска",
        "todo_watch": "следите за ростом на дашборде «Диски ПК»; растёт дальше — скопируйте данные",
        "todo_cable": "переподключите или замените SATA-кабель, попробуйте другой порт",
        "todo_power": "проверьте питание диска (кабель, БП) и выключайте ПК штатно",
        "todo_ssd": "SSD изнашивается: скопируйте данные, планируйте замену",
        "todo_cool": "проверьте обдув диска и пыль в корпусе",
        "todo_xerror": "журнал ошибок: sudo smartctl -l xerror на этом ПК",
        "todo_vibration": "поставьте ПК устойчиво, без вибрации",
        "todo_cable_power": "проверьте кабель данных и питания диска, попробуйте другой порт",
        "todo_smartd": "подробности: sudo smartctl -x {dev} на этом ПК",
        "todo_kernel_log": "журнал: journalctl -k",
        "kernel_quiet": "(следующее такое сообщение — не раньше чем через {min} мин)",
        "selftest_next": "следующий самотест ~{when}",
        "pc_online": "🟢 {host} онлайн",
    },
}

WEEKDAYS: dict[str, tuple[str, ...]] = {
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "ru": ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"),
}

# EN: The agent reports why a disk was skipped in English; these are shown in the "self-test running" message.
# RU: Почему диск пропущен, агент сообщает на английском; эти тексты показываются в сообщении "самотест идёт".
SKIP_REASONS: dict[str, dict[str, str]] = {
    "ru": {
        "no response from smartctl": "не ответил smartctl",
        "excluded (NVMe)": "исключён (NVMe)",
        "excluded": "исключён",
        "asleep (not woken)": "спит (не будили)",
        "the firmware keeps no self-test log": "прошивка не ведёт журнал самотестов",
        "self-test not supported": "самотест не поддерживается",
        "test already running": "тест уже идёт",
        "failed to start": "не запустился",
    },
}

_lang = DEFAULT_LANG


def set_lang(lang: str) -> None:
    global _lang
    if lang not in LANGS:
        raise ValueError(f"unknown language {lang!r}, expected one of: {', '.join(LANGS)}")
    _lang = lang


def get_lang() -> str:
    return _lang


def t(key: str, **kw) -> str:
    s = TEXTS[_lang].get(key)
    if s is None:
        s = TEXTS[DEFAULT_LANG][key]
    return s.format(**kw) if kw else s


def has(key: str) -> bool:
    return key in TEXTS[DEFAULT_LANG]


def weekday(i: int) -> str:
    return WEEKDAYS[_lang][i]


def reason(text: str) -> str:
    """EN: Localised skip reason from the agent; unknown text is shown as is.
    RU: Переведённая причина пропуска от агента; незнакомый текст показывается как есть.
    """
    return SKIP_REASONS.get(_lang, {}).get(text, text)
