"""EN: Parse smartctl JSON (smartmontools 7.x, `smartctl --json=c -x`) into a flat disk snapshot.

   Only the official JSON output is used, text output is never parsed. Fields a disk does not have
   (NVMe has no ATA attributes and vice versa) stay None.
RU: Разбор JSON от smartctl (smartmontools 7.x, `smartctl --json=c -x`) в плоский снимок диска.

   Используется только официальный вывод JSON, текстовый вывод не разбирается никогда. Поля, которых у диска нет
   (у NVMe нет атрибутов ATA и наоборот), остаются None.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ATA attributes copied to their own fields (raw value) · ATA-атрибуты, которые копируются в отдельные поля (значение raw)
ATTR_REALLOC = 5          # Reallocated_Sector_Ct · переназначенные сектора
ATTR_SPIN_RETRY = 10      # Spin_Retry_Count · повторы раскрутки
ATTR_REPORTED_UNC = 187   # Reported_Uncorrect · неисправленные ошибки, о которых сообщил диск
ATTR_CMD_TIMEOUT = 188    # Command_Timeout · таймауты команд
ATTR_LOAD_CYCLES = 193    # Load_Cycle_Count · парковки головок
ATTR_START_STOP = 4       # Start_Stop_Count · пуски и остановки
ATTR_PENDING = 197        # Current_Pending_Sector · ожидающие сектора
ATTR_OFFLINE_UNC = 198    # Offline_Uncorrectable · неисправимые сектора
ATTR_CRC = 199            # UDMA_CRC_Error_Count · ошибки CRC интерфейса

# EN: Plausible disk temperature, °C. Some firmware writes garbage into the Device Statistics log (GP log 0x04, page 5):
#   a Patriot P210 (Silicon Motion, firmware HDFED3.2) reports -101..-113 °C there with "Highest/Lowest" = 0, while
#   attribute 194 is correct (29-33). smartctl takes temperature.current from that page.
# RU: Правдоподобная температура диска, °C. Некоторые прошивки пишут мусор в журнал Device Statistics (GP log 0x04, стр. 5):
#   Patriot P210 (Silicon Motion, прошивка HDFED3.2) отдаёт там -101..-113 °C при "Highest/Lowest" = 0, а атрибут 194
#   при этом верный (29-33). smartctl берёт temperature.current именно из этой страницы.
TEMP_MIN, TEMP_MAX = 1, 100

# EN: Attributes whose changes go to attr_history (signs of trouble; hour/temperature counters are not here)
# RU: Атрибуты, изменения которых пишутся в attr_history (признаки проблем; счётчиков часов и температуры здесь нет)
HISTORY_ATTRS = frozenset({5, 10, 183, 184, 187, 188, 196, 197, 198, 199, 200})

# EN: JSON keys the agent strips before sending (large and not needed)
# RU: ключи JSON, которые агент вырезает перед отправкой (крупные и не нужны)
BULKY_KEYS = (
    "ata_sct_temperature_history", "ata_log_directory", "nvme_power_states",
    "nvme_optional_admin_commands", "nvme_optional_nvm_commands", "nvme_log_page_attributes",
    "nvme_firmware_update_capabilities", "local_time",
)


@dataclass(slots=True)
class SelfTestEntry:
    test_type: str            # for example "Short offline", "Extended offline", "Short" (NVMe) · вид теста
    status: str               # for example "Completed without error", "Aborted by host" · итог
    passed: bool | None  # True/False; None = test aborted (not a disk error) · None = тест прерван (это не ошибка диска)
    lifetime_hours: int | None
    lba_first_error: int | None = None


@dataclass(slots=True)
class DiskSnapshot:
    dev: str                              # sda, nvme0n1 (name on the PC at report time) · имя на ПК в момент отчёта
    protocol: str | None = None           # ATA / NVMe / SCSI · протокол: ATA / NVMe / SCSI
    model: str | None = None
    family: str | None = None
    serial: str | None = None
    firmware: str | None = None
    wwn: str | None = None
    size_bytes: int | None = None
    rotation_rate: int | None = None      # 0 = SSD, None = unknown · 0 = SSD, None = неизвестно
    form_factor: str | None = None
    standby: bool = False  # disk was asleep and not woken: no SMART data · диск спал, его не будили: данных SMART нет
    exit_status: int | None = None
    smart_passed: bool | None = None
    temperature: int | None = None
    power_on_hours: int | None = None
    power_cycles: int | None = None
    realloc: int | None = None
    pending: int | None = None
    offline_unc: int | None = None
    reported_unc: int | None = None
    crc: int | None = None
    load_cycles: int | None = None
    start_stops: int | None = None
    spin_retry: int | None = None
    cmd_timeout: int | None = None
    ata_errors: int | None = None         # number of ATA error log entries · число записей в журнале ошибок ATA
    interface_speed: str | None = None    # current SATA speed, "6.0 Gb/s" · текущая скорость SATA, "6.0 Gb/s"
    interface_speed_bps: int | None = None
    interface_speed_max_bps: int | None = None
    # EN: SSD wear, % (NVMe percentage_used / SATA endurance_used)
    # RU: износ SSD, % (NVMe percentage_used / SATA endurance_used)
    percentage_used: int | None = None
    nvme_available_spare: int | None = None
    nvme_spare_threshold: int | None = None
    nvme_media_errors: int | None = None
    nvme_critical_warning: int | None = None
    nvme_unsafe_shutdowns: int | None = None
    nvme_err_log_entries: int | None = None
    data_read_bytes: int | None = None
    data_written_bytes: int | None = None
    selftest_running: bool = False
    selftest_remaining: int | None = None  # % remaining · осталось, %
    short_minutes: int | None = None
    extended_minutes: int | None = None
    attrs: dict[int, dict] = field(default_factory=dict)
    selftests: list[SelfTestEntry] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    @property
    def key(self) -> str | None:
        """EN: Permanent disk key: model + serial number (a disk can be moved to another PC).
        RU: Постоянный ключ диска: модель + серийный номер (диск можно переставить в другой ПК).
        """
        if self.serial:
            return f"{(self.model or '?').strip()}|{self.serial.strip()}"
        if self.wwn:
            return f"wwn|{self.wwn}"
        return None

    @property
    def is_ssd(self) -> bool:
        return self.protocol == "NVMe" or self.rotation_rate == 0


def _int(v) -> int | None:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        s = v.strip().split()[0] if v.strip() else ""
        return int(s) if s.isdigit() else None
    return None


def _get(d, *path):
    for p in path:
        if isinstance(d, dict):
            d = d.get(p)
        elif isinstance(d, list) and isinstance(p, int) and -len(d) <= p < len(d):
            d = d[p]
        else:
            return None
    return d


def _raw(attr: dict) -> int | None:
    """EN: raw.value of an ATA attribute. For 194/190 (temperature) raw.value has min/max packed into the high
       bytes, so the first number of raw.string is used.
    RU: raw.value атрибута ATA. У 194/190 (температура) в старшие байты raw.value упакованы минимум и максимум,
       поэтому берётся первое число из raw.string.
    """
    raw = attr.get("raw") or {}
    if attr.get("id") in (190, 194):
        return _int(raw.get("string"))
    return _int(raw.get("value"))


def _temp(v) -> int | None:
    """EN: Temperature if it is plausible (TEMP_MIN..TEMP_MAX), otherwise None.
    RU: Температура, если она правдоподобна (TEMP_MIN..TEMP_MAX), иначе None.
    """
    t = _int(v)
    return t if t is not None and TEMP_MIN <= t <= TEMP_MAX else None


def _errlog_count(log) -> int | None:
    """EN: Number of ATA error log entries (extended or summary).
       A broken Extended Error Log header ("invalid SMART checksum", seen on a Patriot P210) has no count, or 65522
       with "No Errors Logged". A count without the entries themselves (table) is treated as garbage:
       smartctl -x always prints the latest entries when there are any.
    RU: Число записей журнала ошибок ATA (extended или summary).
       При испорченном заголовке Extended Error Log ("invalid SMART checksum", встречено на Patriot P210) числа нет или
       там 65522 при "No Errors Logged". Число без самих записей (table) считаем мусором:
       smartctl -x всегда печатает последние записи, если они есть.
    """
    if not isinstance(log, dict):
        return None
    n = _int(log.get("count"))
    if n is None or (n > 0 and not log.get("table")):
        return None
    return n


def _standby(j: dict) -> bool:
    msgs = " ".join(str(m.get("string", "")) for m in (_get(j, "smartctl", "messages") or []) if isinstance(m, dict))
    if any(w in msgs.upper() for w in ("STANDBY", "SLEEP")) and "smart_status" not in j:
        return True
    mode = str(_get(j, "power_mode", "string") or "").upper()  # newer smartctl · новые версии smartctl
    return mode in ("STANDBY", "SLEEP")


def _selftests_ata(j: dict) -> list[SelfTestEntry]:
    log = _get(j, "ata_smart_self_test_log", "extended") or _get(j, "ata_smart_self_test_log", "standard") or {}
    out = []
    for t in log.get("table") or []:
        st = t.get("status") or {}
        txt = str(st.get("string", ""))
        passed = st.get("passed")
        if passed is None and ("abort" in txt.lower() or "interrupt" in txt.lower()):
            passed = None
        elif passed is None:
            passed = "without error" in txt.lower()
        out.append(SelfTestEntry(
            test_type=str(_get(t, "type", "string") or "?"),
            status=txt or "?",
            passed=passed,
            lifetime_hours=_int(t.get("lifetime_hours")),
            lba_first_error=_int(t.get("lba")),
        ))
    return out


def _selftests_nvme(j: dict) -> list[SelfTestEntry]:
    out = []
    for t in _get(j, "nvme_self_test_log", "table") or []:
        res = t.get("self_test_result") or {}
        code = _int(res.get("value"))
        txt = str(res.get("string", "?"))
        if code == 0:
            passed = True
        # EN: 1-4: aborted by command / reset / namespace removal / format: not a disk failure
        # RU: 1-4: прерван командой / сбросом / удалением пространства имён / форматированием: не отказ диска
        elif code in (1, 2, 3, 4):
            passed = None
        else:
            passed = False
        out.append(SelfTestEntry(
            test_type=str(_get(t, "self_test_code", "string") or "?"),
            status=txt,
            passed=passed,
            lifetime_hours=_int(t.get("power_on_hours")),
            lba_first_error=_int(t.get("lba")),
        ))
    return out


def parse(dev: str, j: dict) -> DiskSnapshot:
    """EN: smartctl JSON -> DiskSnapshot. dev is the device name on the PC (sda, nvme0n1).
    RU: JSON от smartctl -> DiskSnapshot. dev - имя устройства на ПК (sda, nvme0n1).
    """
    s = DiskSnapshot(dev=dev)
    s.exit_status = _int(_get(j, "smartctl", "exit_status"))
    s.messages = [str(m.get("string")) for m in (_get(j, "smartctl", "messages") or []) if isinstance(m, dict)][:10]
    s.protocol = _get(j, "device", "protocol")
    s.model = (j.get("model_name") or _get(j, "scsi_model_name") or None)
    s.family = j.get("model_family")
    s.serial = j.get("serial_number")
    s.firmware = j.get("firmware_version")
    w = j.get("wwn")
    if isinstance(w, dict) and w.get("id") is not None:
        s.wwn = f"{w.get('naa', 0)}-{w.get('oui', 0):x}-{w.get('id', 0):x}"
    s.size_bytes = _int(_get(j, "user_capacity", "bytes")) or _int(j.get("nvme_total_capacity"))
    s.rotation_rate = _int(j.get("rotation_rate"))
    if s.protocol == "NVMe" and s.rotation_rate is None:
        s.rotation_rate = 0
    s.form_factor = _get(j, "form_factor", "name")
    s.standby = _standby(j)
    if s.standby:
        return s

    sp = _get(j, "smart_status", "passed")
    s.smart_passed = sp if isinstance(sp, bool) else None
    t_cur = _int(_get(j, "temperature", "current"))
    s.temperature = _temp(t_cur)
    devstat_bad = t_cur is not None and s.temperature is None   # garbage in Device Statistics · мусор в Device Statistics
    s.power_on_hours = _int(_get(j, "power_on_time", "hours"))
    s.power_cycles = _int(j.get("power_cycle_count"))
    s.interface_speed = _get(j, "interface_speed", "current", "string")
    for k, name in (("current", "interface_speed_bps"), ("max", "interface_speed_max_bps")):
        u, b = _int(_get(j, "interface_speed", k, "units_per_second")), _int(_get(j, "interface_speed", k, "bits_per_unit"))
        if u is not None and b is not None:
            setattr(s, name, u * b)

    # --- ATA disks · диски ATA ---
    for a in _get(j, "ata_smart_attributes", "table") or []:
        aid = _int(a.get("id"))
        if aid is None:
            continue
        s.attrs[aid] = {
            "name": a.get("name"), "value": _int(a.get("value")), "worst": _int(a.get("worst")),
            "thresh": _int(a.get("thresh")), "raw": _raw(a), "when_failed": a.get("when_failed") or "",
            "prefail": bool(_get(a, "flags", "prefailure")),
        }
    raw = lambda i: s.attrs[i]["raw"] if i in s.attrs else None  # noqa: E731
    s.realloc, s.pending, s.offline_unc = raw(ATTR_REALLOC), raw(ATTR_PENDING), raw(ATTR_OFFLINE_UNC)
    s.reported_unc, s.crc, s.load_cycles = raw(ATTR_REPORTED_UNC), raw(ATTR_CRC), raw(ATTR_LOAD_CYCLES)
    s.start_stops, s.spin_retry, s.cmd_timeout = raw(ATTR_START_STOP), raw(ATTR_SPIN_RETRY), raw(ATTR_CMD_TIMEOUT)
    if s.temperature is None:
        s.temperature = _temp(raw(194)) if 194 in s.attrs else None
    if s.temperature is None:
        s.temperature = _temp(raw(190)) if 190 in s.attrs else None
    if s.power_on_hours is None and 9 in s.attrs:
        s.power_on_hours = raw(9)
    el = j.get("ata_smart_error_log")
    if isinstance(el, dict):
        s.ata_errors = _errlog_count(el.get("extended"))
        if s.ata_errors is None:
            s.ata_errors = _errlog_count(el.get("summary"))
    st = _get(j, "ata_smart_data", "self_test", "status") or {}
    stv = _int(st.get("value"))
    if stv is not None and (stv >> 4) == 0xF:
        s.selftest_running = True
        s.selftest_remaining = _int(st.get("remaining_percent"))
    s.short_minutes = _int(_get(j, "ata_smart_data", "self_test", "polling_minutes", "short"))
    s.extended_minutes = _int(_get(j, "ata_smart_data", "self_test", "polling_minutes", "extended"))
    if s.protocol == "ATA" or s.attrs:
        s.selftests = _selftests_ata(j)
        # EN: Hours in the ATA self-test log are 16-bit and wrap after 65 535 h (a disk with 85 849 h shows 20 313).
        #   Unwrap against the current power-on hours: the closest value not above them with the same remainder mod 65 536.
        # RU: Часы в журнале самотестов ATA 16-битные и после 65 535 ч идут с нуля (диск с 85 849 ч показывает 20 313).
        #   Разворачиваем по текущей наработке: ближайшее не превышающее её значение с тем же остатком по модулю 65 536.
        if s.power_on_hours is not None and s.power_on_hours > 0xFFFF:
            for t in s.selftests:
                if t.lifetime_hours is not None and 0 <= t.lifetime_hours <= 0xFFFF:
                    back = (s.power_on_hours - t.lifetime_hours) % 0x10000
                    # EN: an entry up to 48 h "ahead" of the power-on counter is not pushed 65 536 h back
                    # RU: запись, которая до 48 ч "впереди" счётчика наработки, не отбрасывается на 65 536 ч назад
                    t.lifetime_hours = s.power_on_hours - (back - 0x10000 if back > 0x10000 - 48 else back)

    # --- NVMe disks · диски NVMe ---
    h = j.get("nvme_smart_health_information_log")
    if isinstance(h, dict):
        s.percentage_used = _int(h.get("percentage_used"))
        s.nvme_available_spare = _int(h.get("available_spare"))
        s.nvme_spare_threshold = _int(h.get("available_spare_threshold"))
        s.nvme_media_errors = _int(h.get("media_errors"))
        s.nvme_critical_warning = _int(h.get("critical_warning"))
        s.nvme_unsafe_shutdowns = _int(h.get("unsafe_shutdowns"))
        s.nvme_err_log_entries = _int(h.get("num_err_log_entries"))
        dr, dw = _int(h.get("data_units_read")), _int(h.get("data_units_written"))
        # EN: 1 unit = 1000 x 512 bytes
        # RU: 1 единица = 1000 x 512 байт
        s.data_read_bytes = dr * 512000 if dr is not None else None
        s.data_written_bytes = dw * 512000 if dw is not None else None
        if s.power_cycles is None:
            s.power_cycles = _int(h.get("power_cycles"))
        if s.power_on_hours is None:
            s.power_on_hours = _int(h.get("power_on_hours"))
        if s.temperature is None:
            s.temperature = _temp(h.get("temperature"))
    op = _get(j, "nvme_self_test_log", "current_self_test_operation", "value")
    if _int(op):
        s.selftest_running = True
        pct = _int(_get(j, "nvme_self_test_log", "current_self_test_completion_percent"))
        s.selftest_remaining = 100 - pct if pct is not None else None
    if s.protocol == "NVMe":
        s.selftests = _selftests_nvme(j)
        s.short_minutes = s.short_minutes or 2
        s.extended_minutes = s.extended_minutes or _int(j.get("nvme_extended_self_test_time")) or None

    # EN: SATA written/read (attributes 241/242): the unit depends on the vendor, so it is taken from the attribute
    #   name in the smartctl drive database; an unknown name is not converted (empty is better than wrong).
    # RU: Записано/прочитано на SATA (атрибуты 241/242): единица зависит от производителя, поэтому берётся по имени атрибута
    #   из базы дисков smartctl; незнакомое имя не пересчитывается (лучше пусто, чем неверно).
    for aid, fld in ((241, "data_written_bytes"), (242, "data_read_bytes")):
        if getattr(s, fld) is None and aid in s.attrs and s.attrs[aid]["raw"] is not None:
            unit = _LBA_UNITS.get(str(s.attrs[aid]["name"]))
            if unit:
                setattr(s, fld, s.attrs[aid]["raw"] * unit)
    # EN: smartctl takes endurance_used from Device Statistics too (page 7). If the temperature there is garbage, the wear
    #   is not trusted either (the P210 above reports "76 %" at 224 h with 14 average erases, and the value goes down).
    # RU: endurance_used smartctl тоже берёт из Device Statistics (стр. 7). Если температура там - мусор, износу тоже
    #   не верим (P210 выше показывает "76 %" при 224 ч и в среднем 14 стираниях, и значение уменьшается).
    if s.percentage_used is None and not devstat_bad:
        s.percentage_used = _int(_get(j, "endurance_used", "current_percent"))
    # EN: SATA SSD without endurance_used: wear from a normalized "life left" attribute (100 = new).
    #   The id differs between vendors, so the name is checked too (202 on a Seagate HDD is something else).
    # RU: SATA SSD без endurance_used: износ по нормализованному атрибуту остатка ресурса (100 = новый).
    #   Номер у производителей разный, поэтому сверяется и имя (202 у Seagate HDD - совсем другое).
    if s.percentage_used is None and s.is_ssd:
        for aid, names in _LIFE_ATTRS:
            a = s.attrs.get(aid)
            if a and str(a.get("name")) in names and a.get("value") is not None and 0 <= a["value"] <= 100:
                s.percentage_used = 100 - a["value"]
                break
    return s


_LIFE_ATTRS = (
    (231, ("SSD_Life_Left",)), (233, ("Media_Wearout_Indicator",)), (202, ("Percent_Lifetime_Remain",)),
    (169, ("Remaining_Lifetime_Perc",)), (177, ("Wear_Leveling_Count",)),
)


_LBA_UNITS = {
    "Total_LBAs_Written": 512, "Total_LBAs_Read": 512,
    "Host_Writes_32MiB": 32 << 20, "Host_Reads_32MiB": 32 << 20,
    "Host_Writes_MiB": 1 << 20, "Host_Reads_MiB": 1 << 20,
    "Host_Writes_GiB": 1 << 30, "Host_Reads_GiB": 1 << 30,
    "Lifetime_Writes_GiB": 1 << 30, "Lifetime_Reads_GiB": 1 << 30,
}


def latest_selftest(s: DiskSnapshot) -> SelfTestEntry | None:
    """EN: Newest self-test log entry (smartctl lists it first).
    RU: Самая новая запись журнала самотестов (smartctl ставит её первой).
    """
    return s.selftests[0] if s.selftests else None
