# Changelog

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
