"""Every user-visible text of the Telegram messages and stored events, in English and Russian.

The language is process-wide: set_lang() once at start (Service does it from UI_LANG), then t(key, **kw).
Event messages are stored in the database in the language that was active when the report arrived.
"""
from __future__ import annotations

LANGS = ("en", "ru")
DEFAULT_LANG = "en"

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        # self-test kind words
        "kind_short": "short",
        "kind_long": "long",
        # disk row: "sda WD10EZEX-00WN4A0   1T 29° 4.4k h pend.2"
        "hours_unit": "h",
        "row_realloc": "realloc.",
        "row_pending": "pend.",
        "row_offline_unc": "uncorr.",
        "row_nvme_media_errors": "err.",
        # Telegram messages
        "late": "🕓 <i>collected {when}, delivered late</i>",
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
        # self-test result notes
        "note_running": "did not finish in time",
        "note_missing": "no entry in the self-test log",
        "note_error": "error",
        "note_aborted": "test aborted",
        # counters that must not grow (analyze.GROWTH_FIELDS)
        "growth_realloc": "reallocated sectors (5)",
        "growth_pending": "pending sectors (197)",
        "growth_offline_unc": "uncorrectable sectors (198)",
        "growth_reported_unc": "uncorrectable errors (187)",
        "growth_crc": "cable/port CRC errors (199)",
        "growth_ata_errors": "ATA error log entries",
        "growth_nvme_media_errors": "NVMe media errors",
        # events (stored in the database and shown in Telegram)
        "ev_health_failed": "{name}: SMART status FAILED (the drive reports its own failure)",
        "ev_ssd_wear": "{name}: SSD wear reached {pct}%",
        "ev_nvme_spare_low": "{name}: NVMe spare {spare}% below threshold {threshold}%",
        "ev_overheat": "{name}: overheat {temp}° (limit {limit}°)",
        "ev_overheat_clear": "{name}: temperature back to normal, {temp}°",
        "ev_new_disk": "🆕 new disk: {label} {size} · {serial}",
        "ev_no_serial": "no serial",
        "ev_disk_moved": "🔀 disk moved from {old}: {label} · {serial}",
        "ev_disk_back": "✅ disk back in place: {label}",
        "ev_disk_missing": "❓ disk missing: {dev} {model} {size} · {serial} (absent from two reports in a row)",
        "ev_selftest_started": "{kind}: self-test started on {disks} disks",
        "ev_selftest_done": "{kind}: self-test — {ok}/{total} passed",
        "ev_kernel_io": "kernel: disk I/O errors {total}",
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
        "note_error": "ошибка",
        "note_aborted": "тест прерван",
        "growth_realloc": "переназначенные сектора (5)",
        "growth_pending": "ожидающие сектора (197)",
        "growth_offline_unc": "неисправимые сектора (198)",
        "growth_reported_unc": "неисправимые ошибки (187)",
        "growth_crc": "CRC-ошибки кабеля/порта (199)",
        "growth_ata_errors": "записи в журнале ошибок ATA",
        "growth_nvme_media_errors": "ошибки носителя NVMe",
        "ev_health_failed": "{name}: SMART-статус FAILED (диск сам сообщает об отказе)",
        "ev_ssd_wear": "{name}: износ SSD достиг {pct}%",
        "ev_nvme_spare_low": "{name}: резерв NVMe {spare}% ниже порога {threshold}%",
        "ev_overheat": "{name}: перегрев {temp}° (порог {limit}°)",
        "ev_overheat_clear": "{name}: температура снова в норме, {temp}°",
        "ev_new_disk": "🆕 новый диск: {label} {size} · {serial}",
        "ev_no_serial": "без серийного №",
        "ev_disk_moved": "🔀 диск переехал с {old}: {label} · {serial}",
        "ev_disk_back": "✅ диск снова на месте: {label}",
        "ev_disk_missing": "❓ пропал диск: {dev} {model} {size} · {serial} (нет в двух отчётах подряд)",
        "ev_selftest_started": "{kind}: самотест запущен на {disks} дисках",
        "ev_selftest_done": "{kind}: самотест — {ok}/{total} без ошибок",
        "ev_kernel_io": "ядро: ошибок ввода-вывода дисков {total}",
    },
}

WEEKDAYS: dict[str, tuple[str, ...]] = {
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "ru": ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"),
}

# The agent reports why a disk was skipped in English; these are shown in the "self-test running" message.
SKIP_REASONS: dict[str, dict[str, str]] = {
    "ru": {
        "no response from smartctl": "не ответил smartctl",
        "excluded (NVMe)": "исключён (NVMe)",
        "excluded": "исключён",
        "asleep (not woken)": "спит (не будили)",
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
    """Localised skip reason from the agent; unknown text is shown as is."""
    return SKIP_REASONS.get(_lang, {}).get(text, text)
