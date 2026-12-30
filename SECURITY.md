# Security policy

## What this project touches

- **The agent** (`hdd-agent`) runs as root on every PC, because `smartctl` needs it. Its systemd unit adds
  `ProtectSystem=full`, `ProtectHome`, `PrivateTmp`, `NoNewPrivileges` and idle I/O priority. It only reads
  SMART data, the `smartd` events and the kernel log, and starts a short self-test. It never starts a test
  on a sleeping disk and never wakes one.
- **The PC key** lives in `/etc/hdd-agent.env` (root, `600`). `install.sh` takes it on stdin, not on the
  command line, so it does not end up in the shell history or in `ps`. Reports waiting in the queue are
  written with mode `600` too. The PC never holds the Telegram token.
- **The key is sent** as `Authorization: Bearer` with every report. Use an `https://` address in `HDD_URL`
  (the Caddy profile and `deploy/caddy/Caddyfile` give you one): over plain HTTP anyone on the way can read
  the key and send reports in the name of that PC. The agent does not follow redirects,
  so the key never goes to an address you did not set.
- **The server keeps only a SHA-256 of each key.** A lost key can't be read back from the database; make a
  new one with `host-rotate`. The Grafana role can read the disk tables, but not the key column of `hosts`.
- **The ingest port** (8088) answers only `POST /api/v1/report` with a valid key; any other path or method
  gets an empty 404. After 20 wrong keys in 10 minutes an address gets 429 until the 10 minutes pass.
  A body is limited to 2 MB, and a gzip body is never unpacked past 24 MB (a gzip bomb is refused).
  A key can only report for its own PC.
- **The client address** comes from `REAL_IP_HEADER` (default `X-Forwarded-For`, rightmost entry: the one
  your own proxy adds). While it is set, port 8088 must be reachable **only through that proxy**, or clients
  can pick their own address and get around the block. Without a proxy in front, set `REAL_IP_HEADER=`.
- **The status port** (9888: `/health`, `/status`, `/metrics`) has no key. It gives PC names, disk models
  and serial numbers and the SMART values. Keep it on an internal network for Prometheus; both ports are
  published only on `127.0.0.1` in the ready files.
- **The container** runs as `nobody` (65534), with a read-only root file system, all capabilities dropped,
  `no-new-privileges` and memory and process limits. It needs the network for PostgreSQL and Telegram only.
- Everything that comes from a report (PC and disk names, models, messages) is HTML-escaped before it goes
  into a Telegram message.

## What the data gives away

The database and the metrics hold the names of your PCs, disk models and serial numbers, hours of work and
the history of errors, including lines of the kernel log about disk I/O errors (up to 5 lines of 200 characters
per event; they also go to Telegram). Treat dumps of the database and screenshots of the dashboard the same way.

## Reporting a vulnerability

Please use GitHub's private reporting: **Security → Report a vulnerability** on this repository.
Do not open a public issue for security problems. You can expect a first answer within a week.

## Supported versions

Only the latest release.
