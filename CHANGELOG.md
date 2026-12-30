# Changelog

## 1.5.1

- Disks whose firmware returns random data instead of the ATA error log and the self-test log no longer raise false
  alerts. The first one is **Patriot P210**: three reads in a row give three different logs with made-up errors, and a
  self-test is accepted but never runs. The agent drops both logs of such a disk and starts no self-test on it.
  SMART attributes, the health status and kernel I/O errors are watched as before.
- The self-test result shows such a disk as `➖ … the firmware keeps no self-test log`. It does not count as an issue.
- Another disk with the same trouble: put a part of its model name into `HDD_BROKEN_LOG_MODELS` in `/etc/hdd-agent.env`
  (comma-separated). `install.sh --keep-token` keeps this setting.
- `smartd` events `ErrorCount` and `SelfTest` of such disks are ignored too: `smartd` reads the same logs.
- "Last self-test" of a disk is cleared when its log is empty; before, an old entry stayed forever.
- Security: the agent does not follow HTTP redirects, so the PC key never goes to another address. The report stays in
  the queue and `hdd-agent status` shows the code.
- Update the server first, then the agents. The database schema and the report format (v1) are unchanged.

## 1.5.0

- The short self-test runs once a day (`HDD_SELFTEST_DAYS` is `1` by default, was `7`). After boot it starts on the first
  tick, in 2 minutes, even if a little less than a day has passed (6 hours of grace, a quarter of the period at most).
- Self-test messages say that the PC is up: `🟢 workstation is online` above the footer.
- Dashboards: "Last self-test" turns orange after 2 days and red after 8 (was 8 and 15).
- An installed agent keeps its `HDD_SELFTEST_DAYS`: run `install.sh --keep-token` again or edit `/etc/hdd-agent.env`.

- README: more pictures (Telegram chat, detailed diagram, terminals with an animated agent session, Grafana dashboard illustrations) and one row of badges; no code changes.

## 1.4.1

- Published images carry a signed build provenance attestation; the README shows how to check it.
- New example pictures in the docs.
- No code changes: agents 1.4.0 work with this server and need no update.

## 1.4.0

The version is visible everywhere, and alerts say what to do. Rebuild the server image and update the agent
on the PCs (`install.sh --keep-token`); the database schema and the report format (v1) are unchanged, so the server
and the agents can be updated in any order.

- One version for the project: the server and the agent are both 1.4.0 (the agent was 1.0.0); `tests/test_version.py`
  checks that they match, so the image does not build otherwise.
- `--version`: `hdd-agent --version` → `hdd-agent 1.4.0`, `python -m hddstats --version` → `desktop-hdd-stats 1.4.0`
  (no settings or database needed). `hdd-agent status` starts with the version too.
- Server log: the first line is `desktop-hdd-stats 1.4.0: starting (reports :8088, /metrics :9888; Telegram: …)`, where
  Telegram is "straight to the bot", "alerts via the gateway, self-tests straight to the bot", "TG_DRY_RUN (log only)"
  or "not configured".
- Agent log: every line starts with `hdd-agent 1.4.0:`; the first line of a run is the command and what it does, the
  last one is the summary, e.g. `tick: 6 disks (1 asleep, 0 not answering); events: selftest_started; sent 1 to
  hdd.example.com, spool empty`, or `…; not sent (no connection URLError): 3 in the spool, retry on the next run`.
- Message footer: `desktop-hdd-stats 1.4.0 · PC · tag · HH:MM` (was `PC · desktop-hdd-stats · tag · HH:MM`). The alert
  gateway gets `service: "desktop-hdd-stats 1.4.0"`. Footers of messages rendered by 1.3.0 that still wait in the
  queue are removed for the gateway as well.
- Messages:
  - the first line of every alert names the PC (`🚨 SMART: serious disk problem · my-pc`);
  - a disk in an alert carries the tail of its serial number (`sda WD10EZEX-00WN4A0 SN …AL0005`), so it can be found
    with `smartctl -i` or on its label; counters show old → new and by how much (`0 → 2 (+2)`);
  - a `👉` line says what to do (copy the data and run a long self-test, check the cable or port, the power, the
    cooling, plan a replacement) in SMART, smartd and kernel alerts, for a missing disk and for a failed self-test;
  - the self-test result says when the next one is due (`next self-test ~Mon 04.01 05:17`, agents 1.4.0+); the kernel
    alert says when the next one may come.
- The agent sends `next_at` (the time of the next self-test) with the self-test result. Older servers ignore the field;
  without it (older agents) the line is simply not shown.
- Event texts stored in the database changed with the messages (serial tail, `(+N)`): events stored before the upgrade
  keep their old texts.

## 1.3.0

Optional alert gateway and a roomier dashboard. Rebuild the server image and import the dashboards again; the agent and
the database schema are unchanged.

- Alert gateway (optional): `TV_URL`, `TV_TOKEN`, `TV_FALLBACK_AFTER` (default 600 s). When set, problem alerts go to
  `POST ${TV_URL}/v1/send` (the API of telegram-visord-notify) on behalf of the PC they are about, without our own footer —
  the gateway signs them and picks the bot. Self-test progress messages (running → result) still go straight to the bot,
  because they are deleted later by `message_id`. A rejected key (401/403) sends straight to the bot; a gateway that is down
  keeps the message in the queue, and after `TV_FALLBACK_AFTER` it goes straight to the bot with a note. With only the
  gateway set and no bot, messages still work.
- The Telegram queue returns the PC name with each message (for the gateway's `host`).
- Dashboards: taller "PCs" (11), "Disks" (17) and "Events" (12) panels; in the service row the Telegram messages table
  is on the left, "Requests by result" and "Accepted reports" are stacked on the right. Panel order follows Grafana's own
  (by position), so a dashboard saved from the UI compares cleanly with the generated one.

## 1.2.1

Fixes for disks that report garbage in SMART, and dashboards with a 24-hour clock. Rebuild the server image and import
the dashboards again; the agent and the database schema are unchanged.

A disk with more than 65 535 power-on hours: its self-tests stored before the upgrade keep the wrapped hours, and the
first report after the upgrade stores the same tests again with the real hours. To drop the old copies, run once after
that report:

```sql
DELETE FROM selftests t USING disks d
WHERE d.id = t.disk_id AND d.power_on_hours > 65535 AND t.lifetime_hours BETWEEN 0 AND 65535
  AND EXISTS (SELECT 1 FROM selftests x WHERE x.disk_id = t.disk_id AND x.test_type = t.test_type
              AND x.status = t.status AND x.lifetime_hours > 65535 AND x.lifetime_hours % 65536 = t.lifetime_hours);
```

- SMART parsing: a temperature outside 1–100 °C is not used; attribute 194, then 190 (checked the same way) is used
  instead. A Patriot P210 (Silicon Motion, firmware HDFED3.2) writes −101…−113 °C into Device Statistics while
  attribute 194 is correct.
- SMART parsing: `endurance_used` comes from the same Device Statistics log, so it is not used when the temperature
  there is garbage (that P210 reports "76 %" after 224 hours, and the value goes down).
- SMART parsing: an ATA error log count without the entries themselves is treated as garbage (a broken Extended Error
  Log header — "invalid SMART checksum", no count or 65522 with "No Errors Logged"); a broken extended log falls back
  to the summary log.
- SMART parsing: hours in the ATA self-test log are 16-bit and wrap after 65 535 h; they are unwrapped against the
  current power-on hours (a disk with 85 849 h showed 20 313); an entry up to 48 h ahead of the power-on counter is
  kept as it is.
- Dashboards: times in tables use a 24-hour clock (`dateTimeAsIso`); `dateTimeAsLocal` followed the browser language
  and showed AM/PM.
- Dashboards: in Disks, the counters 5 / 197 / 198 / 187 / 199 / error log are highlighted only if they grew in the last
  7 days ("N ▲"); an old value that does not grow is grey. These columns are text now, so they sort as text.
- Dependabot also watches the Python packages, the base image and the images in `compose.yaml` (new PostgreSQL major
  versions are skipped: they need a dump and restore).
- Dependencies (Dependabot): the base image is `python:3.15-alpine` (was 3.13), `psycopg[binary]>=3.3.10`, `tzdata>=2026.6`.
- Dashboards: the overheat hint and the temperature description name `OVERHEAT_C` / `OVERHEAT_CLEAR_C` instead of a fixed 55°.
- Dashboards: the self-test text goes into SQL through the same quoting as the other texts.
- SECURITY.md: the kernel log lines about disk errors are part of the stored data.

## 1.2.0

The dashboards explain what the problem counters mean.
Only the dashboards changed: import them again; the server, the agent and the database are unchanged.

- Dashboards: a table under the tiles explains "Problems in 7 days" and "Self-tests with remarks" — every warning or
  critical event with its details (self-test result per disk, kernel I/O lines, smartd type) and a hint what to do.
- Dashboards: narrower tiles for PCs online, reports, bad sectors and SMART FAILED; a wider model column in Disks.
- Repository: `SECURITY.md` (how to report a vulnerability) and Dependabot updates for GitHub Actions.

## 1.1.0

Telegram warnings for every sign of HDD, SSD and NVMe trouble, not only bad sectors.

- Cable, power, mechanics: command timeouts (188; Seagate's three packed counters are shown as `a/b/c`), spin-up retries (10),
  the SATA link dropping its speed, errors 183 / 184 / 189 / 200 / 202, reallocation events (196).
- SSD: uncorrectable errors (160), flash program / erase failures (171 / 172 / 181 / 182), unexpected power losses (174),
  spare blocks going down (161 / 180), wear of SATA SSDs from "life left" attributes (231 / 233 / 202 / 169 / 177).
- NVMe: unsafe shutdowns; critical warning bits are decoded ("reliability degraded, read-only").
- Any attribute that reached its vendor threshold (FAILING_NOW, once; temperatures 190 / 194 stay with the overheat check)
  or reached it in the past (In_the_past).
- Attribute ids whose meaning differs between vendors are matched by the attribute name as well.
- Stored only, no message: shock sensor (191), NVMe error log entries, SATA link back at full speed.
- `send-test` with `TG_DRY_RUN=1` says that nothing was sent instead of printing `message_id=None`.
- The agent is unchanged: the server uses the data it already sends.

## 1.0.0

First public version.

- Service `hddstats` (Python 3.13, PostgreSQL):
  - takes reports on `POST /api/v1/report` (key per PC, gzip, no double counting, blocks guessing of keys);
  - keeps PCs, boots, disks, history of values, self-tests, events;
  - Telegram messages in English or Russian, with a queue and retries; the self-test result replaces the "started" message;
  - `/metrics` with the names of smartctl_exporter.
- Agent `hdd-agent` (one Python file, standard library):
  - SMART every 10 minutes, sleeping disks are not woken;
  - short self-test every 7 days, 2 minutes after boot;
  - `smartd` events and kernel I/O errors;
  - queue on the disk while the server can't be reached.
- Docker Compose (with an optional Caddy), Podman Quadlet, Prometheus scrape and alert rules, Grafana dashboards in English and Russian.
