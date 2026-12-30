<p align="center"><img src="docs/banner.png" alt="desktop-hdd-stats" width="100%"></p>

<p align="center">
  <a href="https://github.com/play4cake/desktop-hdd-stats/releases"><img src="https://img.shields.io/github/v/release/play4cake/desktop-hdd-stats?style=flat-square&amp;color=7cc4ff&amp;labelColor=231b4a" alt="Release"></a>
  <a href="https://github.com/play4cake/desktop-hdd-stats/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/play4cake/desktop-hdd-stats/ci.yml?branch=main&amp;label=CI&amp;style=flat-square&amp;labelColor=231b4a" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/play4cake/desktop-hdd-stats?style=flat-square&amp;color=a99be0&amp;labelColor=231b4a" alt="License: MIT"></a>
  <img src="docs/badges/smartctl.svg" alt="SMART via smartctl">
  <img src="docs/badges/postgresql.svg" alt="PostgreSQL">
  <img src="docs/badges/grafana.svg" alt="Grafana">
  <img src="docs/badges/telegram-alerts.svg" alt="Telegram alerts">
  <a href="https://github.com/play4cake/desktop-hdd-stats/pkgs/container/desktop-hdd-stats"><img src="docs/badges/container-image.svg" alt="Container image: Docker, Podman"></a>
</p>

<p align="center"><a href="#english">🇬🇧 English</a> · <a href="#russian">🇷🇺 Русский</a></p>

<a id="contents"></a>

## 📖 Contents · Содержание

| 🇬🇧 English | 🇷🇺 Русский |
| --- | --- |
| [💽 desktop-hdd-stats](#english) | [💽 desktop-hdd-stats](#russian) |
| [✨ What it tells you](#en-what) | [✨ О чём пишет](#ru-what) |
| [🧭 How it works](#en-how) | [🧭 Как устроено](#ru-how) |
| [🐳 1. Server with Docker](#en-docker) | [🐳 1. Сервер с Docker](#ru-docker) |
| [🦭 Or with Podman](#en-podman) | [🦭 Или с Podman](#ru-podman) |
| [🦭 Or with Podman compose](#en-podman-compose) | [🦭 Или с Podman compose](#ru-podman-compose) |
| [🐳 Or with Docker, without compose](#en-docker-run) | [🐳 Или с Docker без compose](#ru-docker-run) |
| [🦭 Or with Podman, without Quadlet](#en-podman-run) | [🦭 Или с Podman без Quadlet](#ru-podman-run) |
| [🖥️ 2. Add a PC](#en-pc) | [🖥️ 2. Подключить ПК](#ru-pc) |
| [📊 Grafana](#en-grafana) | [📊 Grafana](#ru-grafana) |
| [⚙️ Settings](#en-settings) | [⚙️ Настройки](#ru-settings) |
| [🛠️ Commands](#en-commands) | [🛠️ Команды](#ru-commands) |
| [🔒 Safety](#en-safety) | [🔒 Безопасность](#ru-safety) |
| [🧹 Update and remove](#en-remove) | [🧹 Обновить и удалить](#ru-remove) |
| [❓ Problems](#en-problems) | [❓ Если что-то не так](#ru-problems) |

<a id="english"></a>

# 💽 desktop-hdd-stats

The disks of your home PCs in one place: SMART every 10 minutes, a short self-test once a day, a message in Telegram when something goes wrong, the whole history in PostgreSQL and a detailed dashboard in Grafana.

- **Agent** on each Linux PC: one Python file, no packages besides `smartmontools`. Every 10 minutes it reads `smartctl --json`, does not wake sleeping disks, and sends the report over HTTPS. If the server can't be reached, reports wait on the disk (about three weeks).
- **Service** on your server (a container): takes the reports, keeps the history, writes to Telegram and gives metrics to Prometheus.
- There is no web page: the server answers only `POST /api/v1/report` with the key of the PC. The Telegram bot token is only on the server.

<a id="en-what"></a>
## ✨ What it tells you

| Message | When |
|---|---|
| ▶️ ✅ ⚠️ | short self-test started, then its result for every disk. The result replaces the "started" message |
| 🚨 🔴 | the disk loses sectors: pending (197), uncorrectable (198), NVMe media errors grow; SSD uncorrectable errors (160), end-to-end errors (184); any attribute reached its vendor threshold; SMART status FAILED; NVMe critical warning (bits decoded); NVMe spare below the threshold |
| ⚠️ 🟡 | bad sectors: reallocated (5), reallocation events (196), reported uncorrectable (187), the ATA error log grows |
| ⚠️ 🟡 | cable, power, mechanics: CRC errors (199), command timeouts (188, Seagate's three counters shown as `a/b/c`), spin-up retries (10), the SATA link drops its speed, errors 183 / 189 / 200 / 202, an attribute reached its threshold in the past |
| ⚠️ 🟡 | SSD and NVMe: flash program / erase failures (171 / 172 / 181 / 182), unexpected power losses (174), NVMe unsafe shutdowns, spare blocks go down (161 / 180), wear reaches 80/90/100 %; overheat ≥ 55 °C |
| 💽 | a new disk, a disk is missing (two reports in a row), a disk is back, a disk moved to another PC |
| 🚨 smartd | an event from `smartd` on the PC, right away |
| ⚠️ kernel | I/O errors of disks in the kernel log (at most once an hour) |
| 🆕 | the first report of a new PC with its disks |

Stored for the dashboard only, without a message: shock sensor events (191), new NVMe error log entries (usually harmless), the SATA link back at full speed.
Not watched on purpose: 1 / 7 / 195 (they always grow on Seagate drives) and 192 (+1 on every normal shutdown on many drives).
Attributes whose meaning differs between vendors (160, 172, 181–183, 200, 202) are checked by the attribute name as well.

<p align="center"><img src="docs/example-en.png" alt="Example messages" width="70%"></p>

An alert names the PC in its first line. It shows each disk with the tail of its serial number (`sda WD10EZEX-00WN4A0 SN …AL0005`) and how much a counter grew (`0 → 2 (+2)`). The last line, with 👉, says what to do: copy the data and run a long self-test, check the cable or the port, the power, the cooling, plan a replacement.

The self-test result says when the next one is due. The footer carries the version: `desktop-hdd-stats 1.4.0 · my-pc · smart-alert · 21:40`.

Reports that came late (the PC was offline) are marked "🕓 collected …, delivered late". Messages are in English or Russian (`UI_LANG`). Boots of the PCs are not reported, they are on the dashboard.

<p align="center"><img src="docs/alerts-chat-en.png" alt="A Telegram chat with alerts: serious disk problem, kernel I/O errors, a disk missing and back" width="80%"><br><sub>A chat with the bot: growing bad sectors (critical), disk I/O errors in the kernel log, a disk that went missing and came back.</sub></p>

<a id="en-how"></a>
## 🧭 How it works

<p align="center"><img src="docs/architecture.png" alt="How it works: agent on each PC, spool, reverse proxy, service, PostgreSQL, Telegram, Prometheus and Grafana" width="100%"></p>

The same as text:

```
PC: hdd-agent (systemd timer, root)               smartd (-a -C 197+ -U 198+ -R 5!)
     │ every 10 min: smartctl --json -x -n standby  │ run.d hook → hdd-agent smartd-event
     ▼                                              ▼
   queue /var/spool/hdd-agent (waits while the server can't be reached)
     │ POST https://hdd.example.com/api/v1/report  (key of the PC, gzip)
     ▼
reverse proxy with TLS (Caddy example included): only POST /api/v1/report, anything else → 404
     ▼
desktop-hdd-stats  :8088 reports   :9888 /health /status /metrics
     ├─▶ PostgreSQL: PCs, boots, disks, history of values, self-tests, events, Telegram queue
     ├─▶ Telegram (queue with retries)
     └─▶ Prometheus ─▶ Grafana (dashboards/desktop-hdd-en.json, -ru.json)
```

- The self-test is short (about 2 minutes, the disk keeps working), once a day, 2 minutes after boot. NVMe disks are skipped by default: many of them never finish a self-test while the PC is in use. Their SMART is still read.
- The key of a PC is stored only as SHA-256. Each report has an id: a report repeated from the queue is not counted twice.
- Metric names are the same as in [smartctl_exporter](https://github.com/prometheus-community/smartctl_exporter) (`smartctl_device_*`), with the label `host` = the PC.

<a id="en-docker"></a>
## 🐳 1. Server with Docker

You need a host with Docker that the PCs can reach, a DNS name for it, and a Telegram bot ([@BotFather](https://t.me/BotFather)) with the chat it writes to.

```bash
git clone https://github.com/play4cake/desktop-hdd-stats && cd desktop-hdd-stats
cp .env.example .env && chmod 600 .env && nano .env
docker compose --profile caddy up -d --build
```

- In `.env` fill in `PG_PASSWORD`, `TG_BOT_TOKEN`, `TG_CHAT_ID`, `UI_LANG` (`en` or `ru`) and `HDD_DOMAIN`.
- The last command starts PostgreSQL, the service and Caddy with a free certificate.

Check the service and send a test message to Telegram:

```bash
curl -s http://127.0.0.1:9888/status
docker compose exec hddstats python -m hddstats send-test
```

The status should have `"ok": true`.

Without the `caddy` profile the service listens on `127.0.0.1:8088`: put your own reverse proxy with TLS in front of it, see [deploy/caddy/Caddyfile](deploy/caddy/Caddyfile). Ports 80 and 443 must be open for the free certificate.

<p align="center"><img src="docs/terminal-server.png" alt="Terminal: docker compose up, host-add, the server log, host-list and /status" width="90%"><br><sub>Server side: start, a key for a new PC, the log (version and where messages go in the first line), the list of PCs, <code>/status</code>.</sub></p>

**Ready image.** Each release is also published to the GitHub Container Registry: `ghcr.io/play4cake/desktop-hdd-stats:<version>` (and `:latest`). No login is needed. To skip the build, pull it (`docker pull ghcr.io/play4cake/desktop-hdd-stats:1.4.1` or `podman pull …`) and use that name instead of the locally built `desktop-hdd-stats` image, in `compose.yaml` (`image:`, without `--build`) or in the commands below.

**Signed image.** Since 1.4.1 every published image carries a signed build provenance attestation (SLSA): it proves that the image was built by this repository's release workflow from the tagged commit. To check it, run `gh attestation verify oci://ghcr.io/play4cake/desktop-hdd-stats:1.4.1 --repo play4cake/desktop-hdd-stats` (GitHub CLI; the image digest is checked against the attestation).

<a id="en-podman"></a>
### 🦭 Or with Podman

```bash
podman build -t localhost/desktop-hdd-stats .
install -m 600 .env.example /etc/desktop-hdd-stats.env && nano /etc/desktop-hdd-stats.env
install -d /etc/desktop-hdd-stats && install -m 755 deploy/postgres/init-grafana-role.sh /etc/desktop-hdd-stats/
install -m 644 deploy/quadlet/* /etc/containers/systemd/
systemctl daemon-reload && systemctl start hddstats-postgres hddstats
```

Run these commands as root. In `/etc/desktop-hdd-stats.env` keep `PG_HOST=postgres` and fill in the password and the Telegram settings.

Your own PostgreSQL instead of `hddstats-postgres`: make a database and an owner role, set `PG_HOST`, `PG_DB`, `PG_USER`, `PG_PASSWORD`. The service makes its tables itself at every start.

<a id="en-podman-compose"></a>
### 🦭 Or with Podman compose

The same `compose.yaml`. `podman compose` runs docker-compose or podman-compose, whichever is installed. With docker-compose, start the Podman socket first:

```bash
systemctl enable --now podman.socket
```

With rootless Podman use this command instead:

```bash
systemctl --user enable --now podman.socket
```

Then build the image and start the containers:

```bash
cp .env.example .env && chmod 600 .env && nano .env
podman build --format docker -t desktop-hdd-stats -f Containerfile .
podman compose up -d
```

- The image is built by `podman build`, so the build does not depend on the provider.
- `--format docker` keeps the health check of the image (the OCI format has none).
- To start Caddy too, use `podman compose --profile caddy up -d`.

<a id="en-docker-run"></a>
### 🐳 Or with Docker, without compose

PostgreSQL takes `PG_*` from the same `.env`, like the Quadlet file does:

```bash
docker build -t desktop-hdd-stats -f Containerfile .
docker network create hddstats
docker run -d --name hddstats-postgres --network hddstats --network-alias postgres --restart unless-stopped \
  --env-file .env --shm-size 128m -v hddstats-pgdata:/var/lib/postgresql \
  -v "$PWD/deploy/postgres/init-grafana-role.sh:/docker-entrypoint-initdb.d/10-grafana-role.sh:ro" \
  --health-cmd "pg_isready -h 127.0.0.1" --health-interval 10s --health-timeout 5s --health-retries 10 \
  --entrypoint /bin/sh docker.io/library/postgres:18-alpine \
  -c 'export POSTGRES_DB="${PG_DB:-hddstats}" POSTGRES_USER="${PG_USER:-hddstats}" POSTGRES_PASSWORD="$PG_PASSWORD"; exec docker-entrypoint.sh postgres'
until [ "$(docker inspect -f '{{.State.Health.Status}}' hddstats-postgres)" = healthy ]; do sleep 2; done
docker run -d --name hddstats --network hddstats --restart unless-stopped --env-file .env -e PG_HOST=postgres \
  -p 127.0.0.1:8088:8088 -p 127.0.0.1:9888:9888 \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --memory 192m --pids-limit 64 \
  --log-opt max-size=2m --log-opt max-file=3 \
  desktop-hdd-stats
curl -s http://127.0.0.1:9888/status
```

The last command should answer with `"ok": true`. The health check of the service comes from the image. Caddy: run `caddy:2-alpine` with [deploy/caddy/Caddyfile](deploy/caddy/Caddyfile) on the same network, or use your own reverse proxy.

<a id="en-podman-run"></a>
### 🦭 Or with Podman, without Quadlet

```bash
podman build -t localhost/desktop-hdd-stats -f Containerfile .
podman network create hddstats
podman run -d --name hddstats-postgres --network hddstats --network-alias postgres --restart unless-stopped \
  --env-file .env --shm-size 128m -v hddstats-pgdata:/var/lib/postgresql \
  -v "$PWD/deploy/postgres/init-grafana-role.sh:/docker-entrypoint-initdb.d/10-grafana-role.sh:ro,Z" \
  --health-cmd "pg_isready -h 127.0.0.1" --health-interval 10s --health-timeout 5s --health-retries 10 \
  --entrypoint /bin/sh docker.io/library/postgres:18-alpine \
  -c 'export POSTGRES_DB="${PG_DB:-hddstats}" POSTGRES_USER="${PG_USER:-hddstats}" POSTGRES_PASSWORD="$PG_PASSWORD"; exec docker-entrypoint.sh postgres'
until [ "$(podman inspect -f '{{.State.Health.Status}}' hddstats-postgres)" = healthy ]; do sleep 2; done
podman run -d --name hddstats --network hddstats --restart unless-stopped --env-file .env -e PG_HOST=postgres \
  -p 127.0.0.1:8088:8088 -p 127.0.0.1:9888:9888 \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --memory 192m --pids-limit 64 \
  --health-cmd "python -m hddstats healthcheck" --health-interval 30s --health-timeout 5s --health-retries 3 \
  --health-start-period 30s \
  localhost/desktop-hdd-stats
```

Podman builds images in the OCI format, which has no health check, so it is given here. `--restart` does not survive a reboot of the host by itself: use Quadlet above for that, or enable `podman-restart.service`.

<a id="en-pc"></a>
## 🖥️ 2. Add a PC

On the server, make a key for the PC. It is shown **once**:

```bash
docker compose exec hddstats python -m hddstats host-add my-pc
```

On the PC (Debian, Ubuntu, Fedora and similar, with systemd and Python 3.9+), from a copy of this repository:

```bash
printf '%s\n' '<key of my-pc>' | sudo bash agent/install.sh --host my-pc --url https://hdd.example.com/api/v1/report
sudo systemctl start hdd-agent.service
sudo hdd-agent status
```

The second command sends the first report now, not in 10 minutes. The third one shows the state of the agent.

<p align="center"><img src="docs/terminal-agent.svg" alt="Animated terminal: install the agent, first report, disk table, spool after a network outage, flush" width="90%"><br><sub>On the PC: install, the first report, <code>hdd-agent print</code>, then <code>status</code> with reports waiting in the spool after an outage and <code>flush</code>. A still frame: <a href="docs/terminal-agent.png">terminal-agent.png</a>.</sub></p>

The installer puts `smartmontools` in place if it is missing, the agent into `/usr/local/sbin/hdd-agent`, the settings into `/etc/hdd-agent.env` (root, 600) and a timer: 2 minutes after boot, then every 10 minutes. On Debian and Ubuntu it also connects `smartd` (one `DEVICESCAN` line, the old file is saved in `/var/lib/hdd-agent/smartd.conf.orig`). The key goes through stdin, so it is not in the list of processes or in the shell history.

<a id="en-grafana"></a>
## 📊 Grafana

1. Prometheus: add [deploy/prometheus/scrape.yml](deploy/prometheus/scrape.yml) (job `desktop-hdd-stats`), optional alert rules in [deploy/prometheus/alerts.yml](deploy/prometheus/alerts.yml).
2. PostgreSQL data source: the role `GRAFANA_ROLE` (`hddstats_grafana`) can only read, and it never sees the hashes of the PC keys. With compose it is made on the first start if `GRAFANA_DB_PASSWORD` is set; for an existing database run this:
   ```sql
   CREATE ROLE hddstats_grafana LOGIN PASSWORD '...';
   GRANT CONNECT ON DATABASE hddstats TO hddstats_grafana;
   GRANT USAGE ON SCHEMA public TO hddstats_grafana;
   ```
   The service grants `SELECT` on the tables itself at every start, so restart it after this.

   Grafana must reach PostgreSQL: in [compose.yaml](compose.yaml) uncomment the `ports` of `postgres`, or put Grafana into the same network.
3. Import [dashboards/desktop-hdd-en.json](dashboards/desktop-hdd-en.json) (or `-ru.json`), then choose the two data sources and your time zone at the top of the dashboard.

On the dashboard: state of the service; what the problems of the last 7 days are, with details and what to do; PCs with hardware, hours per day and sessions; every disk with its SMART values in colour; temperature, bad sectors, CRC errors and writes over time; self-tests and the logs of the disks; events; Telegram messages.

<p align="center"><img src="docs/dashboard-overview.png" alt="Grafana dashboard: service state, disk totals, the problems table and disk temperature over 7 days" width="100%"><br><sub>Top of the dashboard: the service, totals, what the problems are and what to do, temperature history (gaps = the PC was off).</sub></p>

<p align="center"><img src="docs/dashboard-disks.png" alt="Grafana dashboard: table of all disks with SMART values in colour, temperature now and bad sectors over time" width="100%"><br><sub>Disks: last SMART state of every disk, temperature now, bad sectors 5 + 197 + 198 over time. Illustrations with made-up data.</sub></p>

<a id="en-settings"></a>
## ⚙️ Settings

Server (`.env` or `/etc/desktop-hdd-stats.env`):

| Setting | Default | Meaning |
|---|---|---|
| `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD` | `postgres`, 5432, `hddstats`, `hddstats`, — | the database |
| `GRAFANA_ROLE` | `hddstats_grafana` | read-only role that gets SELECT; empty = none |
| `TG_BOT_TOKEN`, `TG_CHAT_ID` | — | Telegram; empty = no messages |
| `TG_DRY_RUN` | `0` | `1` = write the messages to the log instead |
| `TV_URL`, `TV_TOKEN` | — | optional alert gateway (`POST ${TV_URL}/v1/send`, e.g. telegram-visord-notify); alerts go there as service `desktop-hdd-stats <version>` signed with the PC name, self-test progress always goes straight to the bot |
| `TV_FALLBACK_AFTER` | `600` | gateway down longer than this (seconds) → straight to the bot with a note |
| `UI_LANG` | `en` | `en` or `ru` |
| `DISPLAY_TZ` | `UTC` | time zone of the times in the messages, for example `Europe/Berlin` |
| `OVERHEAT_C`, `OVERHEAT_CLEAR_C` | `55`, `50` | overheat, and back to normal |
| `INGEST_PORT`, `STATUS_PORT`, `BIND` | `8088`, `9888`, `0.0.0.0` | port for reports; port for `/health`, `/status`, `/metrics`; address to listen on |
| `REAL_IP_HEADER` | `X-Forwarded-For` | the address of the PC is the last entry of this header, the one your proxy adds. While it is set, port 8088 must be reachable only through the proxy. Empty = the TCP peer, for PCs that connect directly |
| `ONLINE_WINDOW_S` | `1500` | a PC is online if its report is not older than so many seconds |
| `RATE_PER_MIN` | `30` | reports per minute from one PC |
| `RAW_RETENTION_DAYS`, `SAMPLE_RETENTION_DAYS`, `REPORT_RETENTION_DAYS`, `NOTIFY_RETENTION_DAYS` | `90`, `730`, `400`, `180` | how many days to keep full smartctl outputs, chart points, reports, messages. Events, self-tests, boots: forever |

Agent (`/etc/hdd-agent.env`):

| Setting | Default | Meaning |
|---|---|---|
| `HDD_URL`, `HDD_HOST`, `HDD_TOKEN` | — | where to send, the name and the key of this PC |
| `HDD_SELFTEST_DAYS` | `1` | short self-test once in so many days |
| `HDD_SELFTEST_EXCLUDE` | `^nvme` | regular expression of disks without self-test; empty = test all, NVMe too |
| `HDD_SELFTEST_MIN_UPTIME_S` | `120` | not earlier than so many seconds after boot |
| `HDD_BROKEN_LOG_MODELS` | — | more disk models with broken logs: parts of the model name, comma-separated. Their error and self-test logs are ignored and no self-test is started. Patriot P210 is built in |
| `HDD_KERNEL_IO` | `1` | look for disk I/O errors in the kernel log |

<a id="en-commands"></a>
## 🛠️ Commands

Server: `python -m hddstats <command>` in the container.

| Command | What it does |
|---|---|
| `host-add <name>` | new PC, prints its key once |
| `host-rotate <name>` | new key instead of the old one |
| `host-disable <name>`, `host-enable <name>` | stop and allow reports of a PC |
| `host-list` | PCs, disks, last report |
| `send-test` | a test message to Telegram (with `TG_DRY_RUN=1` only to the log, and it says so) |
| `migrate` | make or update the tables (also done at every start) |
| `version`, `--version` | `desktop-hdd-stats 1.4.1` (needs no settings) |

The first log line of the server has its version and where the messages go (`docker compose logs hddstats`).

PC: `sudo hdd-agent <command>`: `status`, `print` (the disks, nothing is sent), `selftest-now`, `flush` (send the queue), `version` (`hdd-agent --version` → `hdd-agent 1.4.1`).
Every line of its log (`journalctl -u hdd-agent`) starts with the version; the last line of a run is the summary: disks, events, how many reports were sent or are still in the spool.

<a id="en-safety"></a>
## 🔒 Safety

- The server takes only `POST /api/v1/report` with a valid key; after 20 wrong keys in 10 minutes an address is blocked for a while. Bodies are limited to 2 MB, gzip bombs are refused.
- The container runs as `nobody`, read-only, without capabilities; ports 8088 and 9888 are published only on `127.0.0.1`.
- PC keys are stored as SHA-256 only. The Grafana role can't read them.
- The agent runs as root (smartctl needs it), with `ProtectSystem`, `ProtectHome`, `PrivateTmp`, idle I/O priority. It never starts a self-test on a sleeping disk and never wakes it.

More in [SECURITY.md](SECURITY.md), including how to report a vulnerability.

<a id="en-remove"></a>
## 🧹 Update and remove

- Server: `git pull && docker compose up -d --build`. Remove: `docker compose down` (add `-v` to delete the database).
- PC: run `sudo bash agent/install.sh --host my-pc --keep-token` from the new copy. Remove: `sudo bash agent/uninstall.sh`. The settings with the key are deleted too, the state and the queue stay; `--purge` deletes them as well.

<a id="en-problems"></a>
## ❓ Problems

| Problem | What to do |
|---|---|
| `sudo hdd-agent status` shows a queue | the server can't be reached or refuses: `journalctl -u hdd-agent -n 30` shows the answer |
| 401 | wrong key: `host-rotate` on the server, then `install.sh --host … --url …` with the new key |
| 403 | the key belongs to another PC name |
| no messages | `send-test`; check `TG_BOT_TOKEN`, `TG_CHAT_ID`, that the bot is in the chat; `TG_DRY_RUN=0` |
| the dashboard is empty | choose the data sources at the top; the PostgreSQL role needs `GRANT USAGE ON SCHEMA public` |
| `➖ … the firmware keeps no self-test log` | the disk firmware returns random data instead of its logs (Patriot P210): not a fault of the disk, its SMART attributes are still watched. The same false errors on another model: add it to `HDD_BROKEN_LOG_MODELS` |
| a disk is "asleep" all the time | it is in standby at every report: that is fine, it is not woken. SMART comes when it is awake |

📄 License: [MIT](LICENSE).

---

<a id="russian"></a>

# 💽 desktop-hdd-stats

Диски домашних ПК в одном месте: SMART каждые 10 минут, короткий самотест раз в сутки, сообщение в Telegram, если что-то не так, вся история в PostgreSQL и подробный дашборд в Grafana.

- **Агент** на каждом ПК с Linux: один файл на Python, кроме `smartmontools` ничего не нужно. Раз в 10 минут читает `smartctl --json`, спящие диски не будит и отправляет отчёт по HTTPS. Если сервер недоступен, отчёты ждут на диске (около трёх недель).
- **Сервис** на вашем сервере (контейнер): принимает отчёты, хранит историю, пишет в Telegram и отдаёт метрики в Prometheus.
- Веб-страницы нет: сервер отвечает только на `POST /api/v1/report` с ключом ПК. Токен бота Telegram есть только на сервере.

<a id="ru-what"></a>
## ✨ О чём пишет

| Сообщение | Когда |
|---|---|
| ▶️ ✅ ⚠️ | начался короткий самотест, потом итог по каждому диску. Итог заменяет сообщение «идёт» |
| 🚨 🔴 | диск теряет сектора: растут ожидающие (197), неисправимые (198), ошибки носителя NVMe; неисправимые ошибки SSD (160), ошибки сквозной проверки (184); любой атрибут дошёл до порога производителя; SMART FAILED; NVMe critical warning (с расшифровкой битов); резерв NVMe ниже порога |
| ⚠️ 🟡 | плохие сектора: растут переназначенные (5), события переназначения (196), неисправимые ошибки (187), журнал ошибок ATA |
| ⚠️ 🟡 | кабель, питание, механика: CRC-ошибки (199), таймауты команд (188, у Seagate три счётчика `a/b/c`), повторные раскрутки (10), SATA-канал сбросил скорость, ошибки 183 / 189 / 200 / 202, атрибут уже доходил до порога |
| ⚠️ 🟡 | SSD и NVMe: сбои записи и стирания флеша (171 / 172 / 181 / 182), внезапные потери питания (174), небезопасные выключения NVMe, убывают резервные блоки (161 / 180), износ 80/90/100 %; перегрев ≥ 55 °C |
| 💽 | новый диск, диск пропал (два отчёта подряд), вернулся, переехал в другой ПК |
| 🚨 smartd | событие `smartd` на ПК, сразу |
| ⚠️ ядро | ошибки ввода-вывода дисков в журнале ядра (не чаще раза в час) |
| 🆕 | первый отчёт нового ПК со списком дисков |

Только в базу и на дашборд, без сообщения: срабатывания датчика удара (191), новые записи журнала ошибок NVMe (обычно безвредны), SATA-канал снова на полной скорости.
Намеренно не отслеживаются: 1 / 7 / 195 (у дисков Seagate растут всегда) и 192 (у многих дисков +1 на каждое обычное выключение).
Атрибуты, у которых номер значит разное у разных производителей (160, 172, 181–183, 200, 202), сверяются и по имени.

<p align="center"><img src="docs/example-ru.png" alt="Пример сообщений" width="70%"></p>

В первой строке алерта указан ПК. У каждого диска виден хвост серийного номера (`sda WD10EZEX-00WN4A0 №…AL0005`) и на сколько вырос счётчик (`0 → 2 (+2)`). Последняя строка, с 👉, говорит, что делать: скопировать данные и запустить длинный самотест, проверить кабель или порт, питание, охлаждение, готовить замену.

В итоге самотеста сказано, когда следующий. В подписи указана версия: `desktop-hdd-stats 1.4.0 · my-pc · smart-alert · 21:40`.

Отчёты, пришедшие с опозданием (ПК был без сети), помечаются «🕓 собрано …, доставлено с опозданием». Сообщения на английском или русском (`UI_LANG`). О включениях ПК сообщений нет, они на дашборде.

<p align="center"><img src="docs/alerts-chat-ru.png" alt="Чат Telegram с алертами: серьёзная проблема с диском, ошибки ввода-вывода в ядре, диск пропал и вернулся" width="80%"><br><sub>Чат с ботом: растут плохие сектора (критично), ошибки ввода-вывода в журнале ядра, диск пропал и вернулся.</sub></p>

<a id="ru-how"></a>
## 🧭 Как устроено

<p align="center"><img src="docs/architecture.png" alt="Как устроено: агент на каждом ПК, очередь, обратный прокси, сервис, PostgreSQL, Telegram, Prometheus и Grafana" width="100%"></p>

То же текстом:

```
ПК: hdd-agent (таймер systemd, root)              smartd (-a -C 197+ -U 198+ -R 5!)
     │ раз в 10 минут: smartctl --json -x -n standby │ хук run.d → hdd-agent smartd-event
     ▼                                               ▼
   очередь /var/spool/hdd-agent (ждёт, пока сервер недоступен)
     │ POST https://hdd.example.com/api/v1/report  (ключ ПК, gzip)
     ▼
обратный прокси с TLS (есть пример для Caddy): только POST /api/v1/report, остальное → 404
     ▼
desktop-hdd-stats  :8088 отчёты   :9888 /health /status /metrics
     ├─▶ PostgreSQL: ПК, включения, диски, история значений, самотесты, события, очередь Telegram
     ├─▶ Telegram (очередь с повторами)
     └─▶ Prometheus ─▶ Grafana (dashboards/desktop-hdd-en.json, -ru.json)
```

- Самотест короткий (около 2 минут, диск продолжает работать), раз в сутки, через 2 минуты после включения. NVMe по умолчанию пропускаются: многие из них не завершают самотест, пока ПК занят. SMART у них всё равно читается.
- Ключ ПК хранится только как SHA-256. У каждого отчёта свой id: повтор из очереди не считается дважды.
- Метрики названы как у [smartctl_exporter](https://github.com/prometheus-community/smartctl_exporter) (`smartctl_device_*`), с меткой `host` = ПК.

<a id="ru-docker"></a>
## 🐳 1. Сервер с Docker

Нужен хост с Docker, до которого достают ПК, DNS-имя для него и бот Telegram ([@BotFather](https://t.me/BotFather)) с чатом, куда он пишет.

```bash
git clone https://github.com/play4cake/desktop-hdd-stats && cd desktop-hdd-stats
cp .env.example .env && chmod 600 .env && nano .env
docker compose --profile caddy up -d --build
```

- В `.env` заполните `PG_PASSWORD`, `TG_BOT_TOKEN`, `TG_CHAT_ID`, `UI_LANG` (`en` или `ru`) и `HDD_DOMAIN`.
- Последняя команда запускает PostgreSQL, сервис и Caddy с бесплатным сертификатом.

Проверьте сервис и отправьте пробное сообщение в Telegram:

```bash
curl -s http://127.0.0.1:9888/status
docker compose exec hddstats python -m hddstats send-test
```

В ответе status должно быть `"ok": true`.

Без профиля `caddy` сервис слушает `127.0.0.1:8088`: поставьте перед ним свой обратный прокси с TLS, см. [deploy/caddy/Caddyfile](deploy/caddy/Caddyfile). Для бесплатного сертификата должны быть открыты порты 80 и 443.

<p align="center"><img src="docs/terminal-server.png" alt="Терминал: docker compose up, host-add, журнал сервера, host-list и /status" width="90%"><br><sub>Сервер: запуск, ключ для нового ПК, журнал (в первой строке версия и куда уходят сообщения), список ПК, <code>/status</code>.</sub></p>

**Готовый образ.** Каждый релиз публикуется и в GitHub Container Registry: `ghcr.io/play4cake/desktop-hdd-stats:<версия>` (и `:latest`). Входить в реестр не нужно. Чтобы не собирать образ, скачайте его (`docker pull ghcr.io/play4cake/desktop-hdd-stats:1.4.1` или `podman pull …`) и подставьте это имя вместо собранного локально `desktop-hdd-stats`: в `compose.yaml` (`image:`, без `--build`) или в командах ниже.

**Подпись образа.** Начиная с 1.4.1 у каждого опубликованного образа есть подписанная аттестация происхождения сборки (SLSA): она подтверждает, что образ собран процессом релиза этого репозитория из коммита с тегом. Проверка: `gh attestation verify oci://ghcr.io/play4cake/desktop-hdd-stats:1.4.1 --repo play4cake/desktop-hdd-stats` (GitHub CLI; дайджест образа сверяется с аттестацией).

<a id="ru-podman"></a>
### 🦭 Или с Podman

```bash
podman build -t localhost/desktop-hdd-stats .
install -m 600 .env.example /etc/desktop-hdd-stats.env && nano /etc/desktop-hdd-stats.env
install -d /etc/desktop-hdd-stats && install -m 755 deploy/postgres/init-grafana-role.sh /etc/desktop-hdd-stats/
install -m 644 deploy/quadlet/* /etc/containers/systemd/
systemctl daemon-reload && systemctl start hddstats-postgres hddstats
```

Команды выполняются от root. В `/etc/desktop-hdd-stats.env` оставьте `PG_HOST=postgres` и впишите пароль и настройки Telegram.

Свой PostgreSQL вместо `hddstats-postgres`: создайте базу и роль-владельца, задайте `PG_HOST`, `PG_DB`, `PG_USER`, `PG_PASSWORD`. Таблицы сервис создаёт сам при каждом старте.

<a id="ru-podman-compose"></a>
### 🦭 Или с Podman compose

Тот же `compose.yaml`. `podman compose` запускает docker-compose или podman-compose, смотря что установлено. Для docker-compose сначала включите сокет Podman:

```bash
systemctl enable --now podman.socket
```

Если Podman запущен без root, вместо этого нужна такая команда:

```bash
systemctl --user enable --now podman.socket
```

Потом соберите образ и запустите контейнеры:

```bash
cp .env.example .env && chmod 600 .env && nano .env
podman build --format docker -t desktop-hdd-stats -f Containerfile .
podman compose up -d
```

- Образ собирает `podman build`, поэтому сборка не зависит от провайдера.
- `--format docker` сохраняет проверку здоровья из образа (в формате OCI её нет).
- Чтобы запустить и Caddy, выполните `podman compose --profile caddy up -d`.

<a id="ru-docker-run"></a>
### 🐳 Или с Docker без compose

PostgreSQL берёт `PG_*` из того же `.env`, как и файл Quadlet:

```bash
docker build -t desktop-hdd-stats -f Containerfile .
docker network create hddstats
docker run -d --name hddstats-postgres --network hddstats --network-alias postgres --restart unless-stopped \
  --env-file .env --shm-size 128m -v hddstats-pgdata:/var/lib/postgresql \
  -v "$PWD/deploy/postgres/init-grafana-role.sh:/docker-entrypoint-initdb.d/10-grafana-role.sh:ro" \
  --health-cmd "pg_isready -h 127.0.0.1" --health-interval 10s --health-timeout 5s --health-retries 10 \
  --entrypoint /bin/sh docker.io/library/postgres:18-alpine \
  -c 'export POSTGRES_DB="${PG_DB:-hddstats}" POSTGRES_USER="${PG_USER:-hddstats}" POSTGRES_PASSWORD="$PG_PASSWORD"; exec docker-entrypoint.sh postgres'
until [ "$(docker inspect -f '{{.State.Health.Status}}' hddstats-postgres)" = healthy ]; do sleep 2; done
docker run -d --name hddstats --network hddstats --restart unless-stopped --env-file .env -e PG_HOST=postgres \
  -p 127.0.0.1:8088:8088 -p 127.0.0.1:9888:9888 \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --memory 192m --pids-limit 64 \
  --log-opt max-size=2m --log-opt max-file=3 \
  desktop-hdd-stats
curl -s http://127.0.0.1:9888/status
```

В ответе последней команды должно быть `"ok": true`. Проверка здоровья сервиса встроена в образ. Caddy: запустите `caddy:2-alpine` с [deploy/caddy/Caddyfile](deploy/caddy/Caddyfile) в той же сети или поставьте свой обратный прокси.

<a id="ru-podman-run"></a>
### 🦭 Или с Podman без Quadlet

```bash
podman build -t localhost/desktop-hdd-stats -f Containerfile .
podman network create hddstats
podman run -d --name hddstats-postgres --network hddstats --network-alias postgres --restart unless-stopped \
  --env-file .env --shm-size 128m -v hddstats-pgdata:/var/lib/postgresql \
  -v "$PWD/deploy/postgres/init-grafana-role.sh:/docker-entrypoint-initdb.d/10-grafana-role.sh:ro,Z" \
  --health-cmd "pg_isready -h 127.0.0.1" --health-interval 10s --health-timeout 5s --health-retries 10 \
  --entrypoint /bin/sh docker.io/library/postgres:18-alpine \
  -c 'export POSTGRES_DB="${PG_DB:-hddstats}" POSTGRES_USER="${PG_USER:-hddstats}" POSTGRES_PASSWORD="$PG_PASSWORD"; exec docker-entrypoint.sh postgres'
until [ "$(podman inspect -f '{{.State.Health.Status}}' hddstats-postgres)" = healthy ]; do sleep 2; done
podman run -d --name hddstats --network hddstats --restart unless-stopped --env-file .env -e PG_HOST=postgres \
  -p 127.0.0.1:8088:8088 -p 127.0.0.1:9888:9888 \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --memory 192m --pids-limit 64 \
  --health-cmd "python -m hddstats healthcheck" --health-interval 30s --health-timeout 5s --health-retries 3 \
  --health-start-period 30s \
  localhost/desktop-hdd-stats
```

Podman собирает образы в формате OCI, где нет проверки здоровья, поэтому она задана здесь. Сам по себе `--restart` перезагрузку хоста не переживает: для этого есть Quadlet выше или служба `podman-restart.service`.

<a id="ru-pc"></a>
## 🖥️ 2. Подключить ПК

На сервере создайте ключ ПК. Он показывается **один раз**:

```bash
docker compose exec hddstats python -m hddstats host-add my-pc
```

На ПК (Debian, Ubuntu, Fedora и похожие, с systemd и Python 3.9+), из копии этого репозитория:

```bash
printf '%s\n' '<ключ my-pc>' | sudo bash agent/install.sh --host my-pc --url https://hdd.example.com/api/v1/report
sudo systemctl start hdd-agent.service
sudo hdd-agent status
```

Вторая команда отправляет первый отчёт сразу, а не через 10 минут. Третья показывает состояние агента.

<p align="center"><img src="docs/terminal-agent.svg" alt="Анимированный терминал: установка агента, первый отчёт, таблица дисков, очередь после обрыва сети, flush" width="90%"><br><sub>На ПК: установка, первый отчёт, <code>hdd-agent print</code>, затем <code>status</code> с отчётами в очереди после обрыва сети и <code>flush</code>. Статичный кадр: <a href="docs/terminal-agent.png">terminal-agent.png</a>.</sub></p>

Установщик ставит `smartmontools`, если их нет, агент в `/usr/local/sbin/hdd-agent`, настройки в `/etc/hdd-agent.env` (root, 600) и таймер: через 2 минуты после включения, потом каждые 10 минут. На Debian и Ubuntu подключает и `smartd` (одна строка `DEVICESCAN`, прежний файл сохраняется в `/var/lib/hdd-agent/smartd.conf.orig`). Ключ идёт через stdin, поэтому его не видно в списке процессов и в истории оболочки.

<a id="ru-grafana"></a>
## 📊 Grafana

1. Prometheus: добавьте [deploy/prometheus/scrape.yml](deploy/prometheus/scrape.yml) (job `desktop-hdd-stats`), при желании правила оповещений [deploy/prometheus/alerts.yml](deploy/prometheus/alerts.yml).
2. Источник PostgreSQL: роль `GRAFANA_ROLE` (`hddstats_grafana`) только читает и не видит хеши ключей ПК. С compose она создаётся при первом старте, если задан `GRAFANA_DB_PASSWORD`; для готовой базы выполните:
   ```sql
   CREATE ROLE hddstats_grafana LOGIN PASSWORD '...';
   GRANT CONNECT ON DATABASE hddstats TO hddstats_grafana;
   GRANT USAGE ON SCHEMA public TO hddstats_grafana;
   ```
   Право `SELECT` на таблицы сервис выдаёт сам при каждом старте, поэтому после этого перезапустите его.

   Grafana должна доставать до PostgreSQL: раскомментируйте `ports` у `postgres` в [compose.yaml](compose.yaml) или подключите Grafana к той же сети.
3. Импортируйте [dashboards/desktop-hdd-ru.json](dashboards/desktop-hdd-ru.json) (или `-en.json`) и выберите вверху два источника данных и свой часовой пояс.

На дашборде: состояние сервиса; что за проблемы были за 7 дней, с подробностями и подсказкой, что делать; ПК с железом, временем работы по дням и сеансами; все диски со значениями SMART в цвете; температура, плохие сектора, CRC-ошибки и запись на графиках; самотесты и журналы самих дисков; события; сообщения Telegram.

<p align="center"><img src="docs/dashboard-overview.png" alt="Дашборд Grafana: состояние сервиса, итоги по дискам, таблица проблем и температура дисков за 7 дней" width="100%"><br><sub>Верх дашборда: сервис, итоги, что за проблемы и что делать, история температуры (разрыв значит, что ПК был выключен).</sub></p>

<p align="center"><img src="docs/dashboard-disks.png" alt="Дашборд Grafana: таблица всех дисков со значениями SMART в цвете, температура сейчас и плохие сектора на графике" width="100%"><br><sub>Диски: последнее состояние SMART каждого диска, температура сейчас, плохие сектора 5 + 197 + 198 на графике. Иллюстрации с вымышленными данными, подписи как в английском дашборде.</sub></p>

<a id="ru-settings"></a>
## ⚙️ Настройки

Сервер (`.env` или `/etc/desktop-hdd-stats.env`):

| Настройка | По умолчанию | Что значит |
|---|---|---|
| `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD` | `postgres`, 5432, `hddstats`, `hddstats`, — | база данных |
| `GRAFANA_ROLE` | `hddstats_grafana` | роль только для чтения, которой выдаётся SELECT; пусто = никакой |
| `TG_BOT_TOKEN`, `TG_CHAT_ID` | — | Telegram; пусто = без сообщений |
| `TG_DRY_RUN` | `0` | `1` = писать сообщения в журнал, а не отправлять |
| `TV_URL`, `TV_TOKEN` | — | необязательный шлюз алертов (`POST ${TV_URL}/v1/send`, например telegram-visord-notify); алерты уходят туда от имени сервиса `desktop-hdd-stats <версия>` с именем ПК в подписи, ход самотеста всегда идёт сразу ботом |
| `TV_FALLBACK_AFTER` | `600` | шлюз недоступен дольше стольких секунд → сразу ботом, с пометкой |
| `UI_LANG` | `en` | `en` или `ru` |
| `DISPLAY_TZ` | `UTC` | часовой пояс времени в сообщениях, например `Europe/Berlin` |
| `OVERHEAT_C`, `OVERHEAT_CLEAR_C` | `55`, `50` | перегрев и возврат к норме |
| `INGEST_PORT`, `STATUS_PORT`, `BIND` | `8088`, `9888`, `0.0.0.0` | порт для отчётов; порт для `/health`, `/status`, `/metrics`; адрес, на котором слушать |
| `REAL_IP_HEADER` | `X-Forwarded-For` | адресом ПК считается последняя запись этого заголовка, её добавляет ваш прокси. Пока он задан, порт 8088 должен быть доступен только через прокси. Пусто = адрес TCP-соединения, для ПК, которые подключаются напрямую |
| `ONLINE_WINDOW_S` | `1500` | ПК онлайн, если его отчёт не старше стольких секунд |
| `RATE_PER_MIN` | `30` | отчётов в минуту от одного ПК |
| `RAW_RETENTION_DAYS`, `SAMPLE_RETENTION_DAYS`, `REPORT_RETENTION_DAYS`, `NOTIFY_RETENTION_DAYS` | `90`, `730`, `400`, `180` | сколько дней хранить полный вывод smartctl, точки графиков, отчёты, сообщения. События, самотесты, включения хранятся всегда |

Агент (`/etc/hdd-agent.env`):

| Настройка | По умолчанию | Что значит |
|---|---|---|
| `HDD_URL`, `HDD_HOST`, `HDD_TOKEN` | — | куда отправлять, имя и ключ этого ПК |
| `HDD_SELFTEST_DAYS` | `1` | короткий самотест раз в столько дней |
| `HDD_SELFTEST_EXCLUDE` | `^nvme` | регулярное выражение для дисков без самотеста; пусто = тестировать все, и NVMe тоже |
| `HDD_SELFTEST_MIN_UPTIME_S` | `120` | не раньше стольких секунд после включения |
| `HDD_BROKEN_LOG_MODELS` | — | ещё модели дисков с битыми журналами: части названия модели через запятую. Их журналы ошибок и самотестов не учитываются, самотест не запускается. Patriot P210 уже учтён |
| `HDD_KERNEL_IO` | `1` | искать ошибки ввода-вывода дисков в журнале ядра |

<a id="ru-commands"></a>
## 🛠️ Команды

Сервер: `python -m hddstats <команда>` в контейнере.

| Команда | Что делает |
|---|---|
| `host-add <имя>` | новый ПК, ключ печатается один раз |
| `host-rotate <имя>` | новый ключ вместо старого |
| `host-disable <имя>`, `host-enable <имя>` | запретить и разрешить отчёты ПК |
| `host-list` | ПК, диски, последний отчёт |
| `send-test` | пробное сообщение в Telegram (с `TG_DRY_RUN=1` только в журнал, о чём команда и скажет) |
| `migrate` | создать или обновить таблицы (делается и при каждом старте) |
| `version`, `--version` | `desktop-hdd-stats 1.4.1` (настройки не нужны) |

В первой строке журнала сервера видны версия и куда уходят сообщения (`docker compose logs hddstats`).

ПК: `sudo hdd-agent <команда>`: `status`, `print` (диски, ничего не отправляет), `selftest-now`, `flush` (отправить очередь), `version` (`hdd-agent --version` → `hdd-agent 1.4.1`).
Каждая строка журнала агента (`journalctl -u hdd-agent`) начинается с версии; в последней строке запуска итог: диски, события, сколько отчётов ушло на сервер или осталось в очереди.

<a id="ru-safety"></a>
## 🔒 Безопасность

- Сервер принимает только `POST /api/v1/report` с верным ключом; после 20 неверных ключей за 10 минут адрес на время блокируется. Тело ограничено 2 МБ, gzip-бомбы отклоняются.
- Контейнер работает от `nobody`, только на чтение, без capabilities; порты 8088 и 9888 опубликованы только на `127.0.0.1`.
- Ключи ПК хранятся только как SHA-256, роль Grafana их не читает.
- Агент работает от root (так нужно smartctl), с `ProtectSystem`, `ProtectHome`, `PrivateTmp` и фоновым приоритетом ввода-вывода. Самотест на спящем диске не запускает и диск не будит.

Подробнее в [SECURITY.md](SECURITY.md) (на английском). Там же сказано, как сообщить об уязвимости.

<a id="ru-remove"></a>
## 🧹 Обновить и удалить

- Сервер: `git pull && docker compose up -d --build`. Удалить: `docker compose down` (с `-v` удалится и база).
- ПК: запустите из новой копии `sudo bash agent/install.sh --host my-pc --keep-token`. Удалить: `sudo bash agent/uninstall.sh`. Настройки с ключом тоже удалятся, состояние и очередь останутся; `--purge` удалит и их.

<a id="ru-problems"></a>
## ❓ Если что-то не так

| Проблема | Что делать |
|---|---|
| `sudo hdd-agent status` показывает очередь | сервер недоступен или отказывает: ответ виден в `journalctl -u hdd-agent -n 30` |
| 401 | неверный ключ: `host-rotate` на сервере, потом `install.sh --host … --url …` с новым ключом |
| 403 | ключ выдан другому имени ПК |
| нет сообщений | `send-test`; проверьте `TG_BOT_TOKEN`, `TG_CHAT_ID`, что бот есть в чате; `TG_DRY_RUN=0` |
| дашборд пустой | выберите вверху источники данных; роли PostgreSQL нужен `GRANT USAGE ON SCHEMA public` |
| `➖ … прошивка не ведёт журнал самотестов` | прошивка диска отдаёт вместо журналов случайные данные (Patriot P210): это не поломка, атрибуты SMART проверяются как обычно. Такие же ложные ошибки у другой модели — добавьте её в `HDD_BROKEN_LOG_MODELS` |
| диск всё время «спит» | он в standby при каждом отчёте: это нормально, его не будят. SMART придёт, когда он проснётся |

📄 Лицензия: [MIT](LICENSE).
