-- EN: desktop-hdd-stats: PostgreSQL schema. Applied on every service start (idempotent, IF NOT EXISTS only).
--   A read-only role for Grafana (GRAFANA_ROLE) gets SELECT from the service if that role exists.
-- RU: desktop-hdd-stats: схема PostgreSQL. Применяется при каждом старте сервиса (идемпотентно, только IF NOT EXISTS).
--   Роль только для чтения для Grafana (GRAFANA_ROLE) получает SELECT от сервиса, если такая роль есть.

-- EN: PCs. The agent key is stored only as sha256 (the key itself is printed once by host-add).
-- RU: ПК. Ключ агента хранится только как sha256 (сам ключ один раз печатает host-add).
CREATE TABLE IF NOT EXISTS hosts (
    id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (name ~ '^[a-z0-9][a-z0-9-]{0,62}$'),
    token_sha256 TEXT NOT NULL UNIQUE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- EN: when the last report arrived (server time)
    -- RU: когда пришёл последний отчёт (время сервера)
    last_seen_at TIMESTAMPTZ,
    last_report_at TIMESTAMPTZ,            -- when it was collected on the PC · когда он был собран на ПК
    agent_version TEXT,
    -- EN: OS, kernel, CPU, RAM, board, BIOS (from the last boot)
    -- RU: ОС, ядро, CPU, ОЗУ, плата, BIOS (с последнего включения)
    info JSONB NOT NULL DEFAULT '{}'
);

-- EN: Every accepted agent report (report_uid guards against repeated delivery from the PC spool).
-- RU: Каждый принятый отчёт агента (report_uid защищает от повторной доставки из очереди ПК).
CREATE TABLE IF NOT EXISTS reports (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    host_id INT NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    report_uid UUID NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    boot_id UUID,
    disks INT NOT NULL DEFAULT 0,
    size_bytes INT NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS reports_host_time_idx ON reports (host_id, collected_at);

-- EN: PC boots: a session is booted_at .. last_report_at (accurate to the agent report period, 10 min).
-- RU: Включения ПК: сеанс - это booted_at .. last_report_at (с точностью до периода отчётов агента, 10 мин).
CREATE TABLE IF NOT EXISTS boots (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    host_id INT NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    boot_id UUID NOT NULL,
    booted_at TIMESTAMPTZ NOT NULL,
    first_report_at TIMESTAMPTZ NOT NULL,
    last_report_at TIMESTAMPTZ NOT NULL,
    reports INT NOT NULL DEFAULT 0,
    info JSONB NOT NULL DEFAULT '{}',
    UNIQUE (host_id, boot_id)
);
CREATE INDEX IF NOT EXISTS boots_host_time_idx ON boots (host_id, booted_at);

-- EN: Disks: a permanent card (by model and serial number) + the last SMART state.
--   host_id/device = where the disk is now: a disk can move to another PC and keeps its history.
-- RU: Диски: постоянная карточка (по модели и серийному номеру) + последнее состояние SMART.
--   host_id/device = где диск сейчас: диск можно переставить в другой ПК, его история сохранится.
CREATE TABLE IF NOT EXISTS disks (
    id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    disk_key TEXT NOT NULL UNIQUE,
    model TEXT, family TEXT, serial TEXT, firmware TEXT, wwn TEXT, protocol TEXT,
    size_bytes BIGINT, rotation_rate INT, form_factor TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    host_id INT REFERENCES hosts(id) ON DELETE SET NULL,
    device TEXT,
    -- EN: last report that had the disk (sleeping included)
    -- RU: последний отчёт, где был этот диск (в том числе спящий)
    last_seen_at TIMESTAMPTZ,
    last_data_at TIMESTAMPTZ,              -- last report with SMART data · последний отчёт с данными SMART
    -- EN: reports in a row where the disk was absent from its PC
    -- RU: отчётов подряд, где диска не было в его ПК
    missing_count INT NOT NULL DEFAULT 0,
    missing_since TIMESTAMPTZ,
    overheat BOOLEAN NOT NULL DEFAULT FALSE,
    standby BOOLEAN NOT NULL DEFAULT FALSE,
    exit_status INT, smart_passed BOOLEAN, temperature INT, power_on_hours INT, power_cycles BIGINT,
    realloc BIGINT, pending BIGINT, offline_unc BIGINT, reported_unc BIGINT, crc BIGINT,
    load_cycles BIGINT, start_stops BIGINT, spin_retry BIGINT, cmd_timeout BIGINT, ata_errors INT,
    interface_speed TEXT, interface_speed_bps BIGINT, interface_speed_max_bps BIGINT,
    percentage_used INT, nvme_available_spare INT, nvme_spare_threshold INT, nvme_media_errors BIGINT,
    nvme_critical_warning INT, nvme_unsafe_shutdowns BIGINT, nvme_err_log_entries BIGINT,
    data_read_bytes BIGINT, data_written_bytes BIGINT,
    selftest_running BOOLEAN NOT NULL DEFAULT FALSE, selftest_remaining INT,
    short_minutes INT, extended_minutes INT,
    last_selftest_type TEXT, last_selftest_status TEXT, last_selftest_passed BOOLEAN, last_selftest_hours INT,
    -- EN: all ATA attributes: {"5": {"name", "value", "worst", "thresh", "raw", ...}}
    -- RU: все ATA-атрибуты: {"5": {"name", "value", "worst", "thresh", "raw", ...}}
    attrs JSONB NOT NULL DEFAULT '{}',
    -- EN: last full smartctl output (for manual inspection)
    -- RU: последний полный вывод smartctl (для просмотра вручную)
    raw JSONB
);
CREATE INDEX IF NOT EXISTS disks_host_idx ON disks (host_id);

-- EN: Time series for graphs (every report where the disk was awake).
-- RU: Ряд значений для графиков (каждый отчёт, где диск не спал).
CREATE TABLE IF NOT EXISTS disk_samples (
    disk_id INT NOT NULL REFERENCES disks(id) ON DELETE CASCADE,
    ts TIMESTAMPTZ NOT NULL,
    host_id INT REFERENCES hosts(id) ON DELETE SET NULL,
    temperature INT, power_on_hours INT, realloc BIGINT, pending BIGINT, offline_unc BIGINT, crc BIGINT,
    ata_errors INT, data_written_bytes BIGINT, percentage_used INT,
    PRIMARY KEY (disk_id, ts)
);
CREATE INDEX IF NOT EXISTS disk_samples_ts_idx ON disk_samples (ts);

-- EN: Changes of the "warning" ATA attributes (5, 10, 183, 184, 187, 188, 196-200): the first row is the baseline.
-- RU: Изменения "тревожных" ATA-атрибутов (5, 10, 183, 184, 187, 188, 196-200): первая строка - исходное значение.
CREATE TABLE IF NOT EXISTS attr_history (
    disk_id INT NOT NULL REFERENCES disks(id) ON DELETE CASCADE,
    ts TIMESTAMPTZ NOT NULL,
    attr_id INT NOT NULL,
    name TEXT, value INT, worst INT, thresh INT, raw BIGINT,
    PRIMARY KEY (disk_id, attr_id, ts)
);

-- EN: Self-test log of the disks (read from the disks themselves, without duplicates).
-- RU: Журнал самотестов дисков (читается из самих дисков, без повторов).
CREATE TABLE IF NOT EXISTS selftests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    disk_id INT NOT NULL REFERENCES disks(id) ON DELETE CASCADE,
    host_id INT REFERENCES hosts(id) ON DELETE SET NULL,
    test_type TEXT NOT NULL, status TEXT NOT NULL, passed BOOLEAN,
    lifetime_hours INT NOT NULL DEFAULT -1, lba_first_error BIGINT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (disk_id, test_type, status, lifetime_hours)
);

-- EN: Self-test runs started by the agent (daily by default): start, end, result.
-- RU: Запуски самотестов агентом (по умолчанию раз в сутки): начало, конец, итог.
CREATE TABLE IF NOT EXISTS selftest_runs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    host_id INT NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    disks JSONB NOT NULL DEFAULT '[]',
    results JSONB,
    total INT, problems INT,
    UNIQUE (host_id, kind, started_at)
);

-- EN: Events: counter growth, overheat, new/missing disk, smartd, kernel errors, self-tests.
-- RU: События: рост счётчиков, перегрев, новый/пропавший диск, smartd, ошибки ядра, самотесты.
CREATE TABLE IF NOT EXISTS events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL,
    host_id INT REFERENCES hosts(id) ON DELETE CASCADE,
    disk_id INT REFERENCES disks(id) ON DELETE SET NULL,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS events_ts_idx ON events (ts);
CREATE INDEX IF NOT EXISTS events_host_idx ON events (host_id, ts);

-- EN: Telegram outbox: a message is stored together with its report and sent by a separate thread with retries.
--   grp = one self-test cycle of one PC: the result deletes the "running" message and the previous result (< 47 h).
-- RU: Очередь Telegram: сообщение сохраняется вместе со своим отчётом, отправляет его отдельный поток с повторами.
--   grp = один цикл самотеста одного ПК: итог удаляет сообщение "идёт" и прошлый итог (< 47 ч).
CREATE TABLE IF NOT EXISTS notifications (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    host_id INT REFERENCES hosts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    grp TEXT,
    text TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'sent', 'failed', 'deleted')),
    attempts INT NOT NULL DEFAULT 0,
    next_try_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    sent_at TIMESTAMPTZ,
    message_id BIGINT,
    last_error TEXT
);
CREATE INDEX IF NOT EXISTS notifications_pending_idx ON notifications (next_try_at) WHERE state = 'pending';
CREATE INDEX IF NOT EXISTS notifications_grp_idx ON notifications (grp) WHERE grp IS NOT NULL;

-- EN: Full smartctl snapshots: on boot, self-test result and problems. Kept RAW_RETENTION_DAYS.
-- RU: Полные снимки smartctl: при включении ПК, итоге самотеста и проблемах. Хранятся RAW_RETENTION_DAYS.
CREATE TABLE IF NOT EXISTS raw_snapshots (
    report_id BIGINT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    disk_id INT NOT NULL REFERENCES disks(id) ON DELETE CASCADE,
    ts TIMESTAMPTZ NOT NULL,
    raw JSONB NOT NULL,
    PRIMARY KEY (report_id, disk_id)
);
CREATE INDEX IF NOT EXISTS raw_snapshots_ts_idx ON raw_snapshots (ts);
