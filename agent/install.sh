#!/usr/bin/env bash
# EN: hdd-agent installer for a home PC (Debian/Ubuntu, Fedora/RHEL). Run as root:
#
#     printf '%s\n' "<host key>" | sudo bash install.sh --host my-pc --url https://hdd.example.com/api/v1/report
#
#     The host key is printed by the server (python -m hddstats host-add my-pc). It is read from stdin as ONE
#     line, so it never shows up in the process list or the shell history.
#     --host NAME     PC name, the same as in host-add (a-z, 0-9 and '-')
#     --url URL       report URL of the server; may be omitted with --keep-token if the env file has HDD_URL
#     --keep-token    read no key: keep the one from the existing /etc/hdd-agent.env (agent update)
#     --no-start      install everything, do not start the timer
#
#   Installs:
#     /usr/local/sbin/hdd-agent                         the agent (python3, standard library only)
#     /etc/hdd-agent.env                       root 600 URL, PC name, key, self-test settings
#     /etc/systemd/system/hdd-agent.{service,timer}     2 min after boot, then every 10 min
#     /etc/smartmontools/run.d/30-hdd-agent             smartd -> agent event, sent at once (Debian/Ubuntu only)
#     /etc/smartd.conf: a DEVICESCAN line with -a -C 197+ -U 198+ -R 5! and smartd-runner (Debian/Ubuntu only);
#                       the original file is saved once to /var/lib/hdd-agent/smartd.conf.orig (for uninstall.sh)
#     /var/lib/hdd-agent, /var/spool/hdd-agent          state and report spool (root 700)
#   Remove: sudo bash uninstall.sh [--purge]
# RU: Установщик hdd-agent для домашнего ПК (Debian/Ubuntu, Fedora/RHEL). Запускать от root:
#
#     printf '%s\n' "<ключ ПК>" | sudo bash install.sh --host my-pc --url https://hdd.example.com/api/v1/report
#
#     Ключ ПК печатает сервер (python -m hddstats host-add my-pc). Он читается из stdin ОДНОЙ строкой,
#     поэтому не попадает ни в список процессов, ни в историю команд.
#     --host NAME     имя ПК, такое же, как в host-add (a-z, 0-9 и '-')
#     --url URL       адрес для отчётов на сервере; с --keep-token можно не указывать, если HDD_URL есть в env-файле
#     --keep-token    не читать ключ: оставить тот, что уже в /etc/hdd-agent.env (обновление агента)
#     --no-start      всё установить, но не запускать таймер
#
#   Что ставит:
#     /usr/local/sbin/hdd-agent                         агент (python3, только стандартная библиотека)
#     /etc/hdd-agent.env                       root 600 адрес, имя ПК, ключ, настройки самотеста
#     /etc/systemd/system/hdd-agent.{service,timer}     через 2 мин после включения, затем каждые 10 мин
#     /etc/smartmontools/run.d/30-hdd-agent             smartd -> событие агента, уходит сразу (только Debian/Ubuntu)
#     /etc/smartd.conf: строка DEVICESCAN с -a -C 197+ -U 198+ -R 5! и smartd-runner (только Debian/Ubuntu);
#                       исходный файл один раз сохраняется в /var/lib/hdd-agent/smartd.conf.orig (для uninstall.sh)
#     /var/lib/hdd-agent, /var/spool/hdd-agent          состояние и очередь отчётов (root 700)
#   Удаление: sudo bash uninstall.sh [--purge]
set -euo pipefail

HOST_NAME=""
URL=""
KEEP_TOKEN=0
NO_START=0
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="/etc/hdd-agent.env"
STATE_DIR="/var/lib/hdd-agent"
SPOOL_DIR="/var/spool/hdd-agent"
UNIT_DIR="/etc/systemd/system"
HOOK="/etc/smartmontools/run.d/30-hdd-agent"
# EN: Debian/Ubuntu: smartd-runner runs every script in /etc/smartmontools/run.d. Fedora/RHEL have no such runner.
# RU: Debian/Ubuntu: smartd-runner запускает все скрипты из /etc/smartmontools/run.d. В Fedora/RHEL такого нет.
RUNNER="/usr/share/smartmontools/smartd-runner"
# EN: -C 197+ / -U 198+: report only growth of pending/offline-uncorrectable; -R 5!: changes of raw realloc;
#   -n standby: do not wake sleeping disks
# RU: -C 197+ / -U 198+: сообщать только о росте ожидающих и неисправимых секторов; -R 5!: об изменениях raw переназначенных;
#   -n standby: не будить спящие диски
SMARTD_LINE="DEVICESCAN -d removable -n standby -a -C 197+ -U 198+ -R 5! -m root -M exec ${RUNNER}"

log() { printf '\e[32m[hdd-agent]\e[0m %s\n' "$*"; }
warn() { printf '\e[33m[hdd-agent]\e[0m %s\n' "$*" >&2; }
die() { printf '\e[31m[hdd-agent] ERROR:\e[0m %s\n' "$*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host) HOST_NAME="${2:-}"; shift 2 ;;
    --url) URL="${2:-}"; shift 2 ;;
    --keep-token) KEEP_TOKEN=1; shift ;;
    --no-start) NO_START=1; shift ;;
    -h|--help)
      case ${LC_ALL:-${LC_MESSAGES:-${LANG:-}}} in ru*) l=RU ;; *) l=EN ;; esac
      awk -v l="$l:" 'NR > 1 && !/^#/ {exit} /^# (EN|RU): / {on = $2 == l; sub(/(EN|RU): /, "")} on {sub(/^# ?/, ""); print}' "$0"
      exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

[[ $EUID -eq 0 ]] || die "run as root (sudo)"
[[ "${HOST_NAME}" =~ ^[a-z0-9][a-z0-9-]{0,62}$ ]] || die "--host <PC name> is required, e.g. --host my-pc"
if [[ -z "${URL}" && "${KEEP_TOKEN}" == 1 && -r "${ENV_FILE}" ]]; then
  URL="$(sed -n 's/^HDD_URL=//p' "${ENV_FILE}" | head -1)"
fi
[[ -n "${URL}" ]] || die "--url is required, e.g. --url https://hdd.example.com/api/v1/report"
[[ "${URL}" =~ ^https?:// ]] || die "--url: expected an http(s) address"
[[ -f "${SRC_DIR}/hdd-agent" ]] || die "hdd-agent not found next to install.sh"
command -v python3 >/dev/null || die "python3 is required"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || die "python3 >= 3.9 is required"

# --- host key · ключ ПК ---
TOKEN=""
if [[ "${KEEP_TOKEN}" == 1 ]]; then
  [[ -r "${ENV_FILE}" ]] || die "--keep-token: ${ENV_FILE} not found"
  TOKEN="$(sed -n 's/^HDD_TOKEN=//p' "${ENV_FILE}" | head -1)"
  [[ -n "${TOKEN}" ]] || die "--keep-token: HDD_TOKEN is empty in ${ENV_FILE}"
else
  [[ -t 0 ]] && die "pass the host key on stdin: printf '%s\\n' \"<host key>\" | sudo bash install.sh --host ${HOST_NAME} --url ${URL}"
  IFS= read -r TOKEN || true
  TOKEN="${TOKEN//[$'\r\n\t ']/}"
  [[ "${TOKEN}" =~ ^[A-Za-z0-9_-]{20,200}$ ]] || die "host key: expected 20-200 characters of letters, digits, - and _"
fi

# --- smartmontools · установка smartmontools ---
if ! command -v smartctl >/dev/null; then
  if command -v apt-get >/dev/null; then
    log "installing smartmontools (apt-get)"
    DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 apt-get install -y -q --no-install-recommends smartmontools >/dev/null
  elif command -v dnf >/dev/null; then
    log "installing smartmontools (dnf)"
    dnf install -y -q smartmontools >/dev/null
  else
    die "smartctl not found and neither apt-get nor dnf is available: install smartmontools by hand"
  fi
fi
smartctl --version | head -1 | grep -qE 'smartctl (7|8)\.' || warn "smartctl older than 7.0: its JSON output may be incomplete"

# --- agent and settings · агент и настройки ---
log "installing /usr/local/sbin/hdd-agent"
install -m 755 -o root -g root "${SRC_DIR}/hdd-agent" /usr/local/sbin/hdd-agent
install -d -m 700 -o root -g root "${STATE_DIR}" "${SPOOL_DIR}"

log "writing ${ENV_FILE} (root 600)"
# the list of extra disk models survives a reinstall · список добавленных моделей дисков сохраняется при переустановке
BROKEN_LOG_MODELS="$(sed -n 's/^HDD_BROKEN_LOG_MODELS=//p' "${ENV_FILE}" 2>/dev/null | tail -n 1 || true)"
umask 077
tmp="$(mktemp "${ENV_FILE}.XXXXXX")"
{
  echo "# hdd-agent settings (install.sh $(date +%F)). The key is a secret: keep this file root 600."
  echo "HDD_URL=${URL}"
  echo "HDD_HOST=${HOST_NAME}"
  echo "HDD_TOKEN=${TOKEN}"
  echo "# short self-test every N days (1 = daily; after boot on the first tick, in 2 minutes)"
  echo "HDD_SELFTEST_DAYS=1"
  echo "# devices matching this regex get no self-test (SMART is still read): some NVMe drives never finish"
  echo "# a self-test under desktop load"
  echo "HDD_SELFTEST_EXCLUDE=^nvme"
  echo "HDD_SELFTEST_MIN_UPTIME_S=120"
  echo "# more disk models (parts of the name, comma-separated) whose firmware returns broken error and self-test"
  echo "# logs; Patriot P210 is built in"
  echo "HDD_BROKEN_LOG_MODELS=${BROKEN_LOG_MODELS}"
  echo "# disk errors in the kernel log (I/O error, ata exception, nvme timeout) -> event"
  echo "HDD_KERNEL_IO=1"
} > "${tmp}"
chmod 600 "${tmp}"
mv -f "${tmp}" "${ENV_FILE}"
umask 022
unset TOKEN

log "writing systemd units"
cat > "${UNIT_DIR}/hdd-agent.service" <<'UNIT'
# EN: hdd-agent (install.sh): SMART snapshot -> desktop-hdd-stats, daily short self-test
# RU: hdd-agent (install.sh): снимок SMART -> desktop-hdd-stats, короткий самотест раз в сутки
[Unit]
Description=hdd-agent: disk SMART -> desktop-hdd-stats
Wants=network-online.target
After=network-online.target
ConditionPathExists=/etc/hdd-agent.env

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/hdd-agent tick
Nice=10
IOSchedulingClass=idle
TimeoutStartSec=15min
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=full
NoNewPrivileges=yes
UNIT
cat > "${UNIT_DIR}/hdd-agent.timer" <<'UNIT'
# EN: hdd-agent (install.sh): 2 min after boot, then every 10 min
# RU: hdd-agent (install.sh): через 2 мин после включения, затем каждые 10 мин
[Unit]
Description=hdd-agent: every 10 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=10min
AccuracySec=15s

[Install]
WantedBy=timers.target
UNIT

# --- smartd · настройка smartd ---
SMARTD_HOOKED=0
if [[ -x "${RUNNER}" && -d /etc/smartmontools ]]; then
  install -d -m 755 /etc/smartmontools/run.d
  cat > "${HOOK}" <<'HOOK'
#!/bin/sh
# EN: hdd-agent (install.sh): smartd -> agent event -> desktop-hdd-stats -> Telegram. The PC has no bot token.
#   smartd-runner passes SMARTD_DEVICE, SMARTD_FAILTYPE, SMARTD_MESSAGE ... in the environment.
# RU: hdd-agent (install.sh): smartd -> событие агента -> desktop-hdd-stats -> Telegram. Токена бота на ПК нет.
#   smartd-runner передаёт SMARTD_DEVICE, SMARTD_FAILTYPE, SMARTD_MESSAGE ... через окружение.
exec /usr/local/sbin/hdd-agent smartd-event
HOOK
  chmod 755 "${HOOK}"
  SMARTD_HOOKED=1
  conf=/etc/smartd.conf
  if [[ -f "${conf}" ]] && ! grep -qxF "${SMARTD_LINE}" "${conf}"; then
    [[ -f "${STATE_DIR}/smartd.conf.orig" ]] || install -m 600 "${conf}" "${STATE_DIR}/smartd.conf.orig"
    log "smartd.conf: DEVICESCAN line replaced (original saved to ${STATE_DIR}/smartd.conf.orig)"
    sed -i -E 's/^([[:space:]]*DEVICESCAN.*)$/# hdd-agent: \1/' "${conf}"
    printf '%s\n%s\n' "# hdd-agent ($(date +%F)): only GROWTH of 197/198 and raw 5, health, self-tests, error log; do not wake sleeping disks" \
      "${SMARTD_LINE}" >> "${conf}"
  fi
  # EN: syntax check without polling the disks (onecheck would poll them and might send something)
  # RU: проверка синтаксиса без опроса дисков (onecheck опросил бы их и мог бы что-то отправить)
  smartd -q showtests -c "${conf}" >/dev/null 2>&1 || warn "smartd did not accept ${conf}: check the file"
else
  warn "no ${RUNNER} (Fedora/RHEL have no run.d hooks): smartd hook skipped, smartd warnings will not reach the server"
  warn "SMART snapshots, self-tests and kernel I/O errors are reported as usual"
fi

systemctl daemon-reload
if [[ "${NO_START}" == 1 ]]; then
  log "--no-start: installed, timer not started"
  exit 0
fi
systemctl enable --now hdd-agent.timer >/dev/null
if [[ "${SMARTD_HOOKED}" == 1 ]]; then
  systemctl restart smartmontools.service 2>/dev/null || systemctl restart smartd.service 2>/dev/null || warn "smartd not restarted"
fi
log "done, timer started. Check: sudo hdd-agent status ; journalctl -u hdd-agent -n 30"
log "first report now: sudo systemctl start hdd-agent.service (or wait up to 10 min)"
