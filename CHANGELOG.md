# Changelog

## Unreleased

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
