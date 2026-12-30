#!/usr/bin/env bash
# EN: hdd-agent removal. Run as root:  sudo bash uninstall.sh [--purge]
#     Without --purge the spool of unsent reports and the state (/var/lib, /var/spool) are kept.
#     /etc/smartd.conf is restored from /var/lib/hdd-agent/smartd.conf.orig if install.sh changed it.
# RU: Удаление hdd-agent. Запускать от root:  sudo bash uninstall.sh [--purge]
#     Без --purge очередь неотправленных отчётов и состояние (/var/lib, /var/spool) остаются.
#     /etc/smartd.conf восстанавливается из /var/lib/hdd-agent/smartd.conf.orig, если его менял install.sh.
set -euo pipefail
PURGE=0
case "${1:-}" in
  "") ;;
  --purge) PURGE=1 ;;
  -h|--help)
    case ${LC_ALL:-${LC_MESSAGES:-${LANG:-}}} in ru*) l=RU ;; *) l=EN ;; esac
    awk -v l="$l:" 'NR > 1 && !/^#/ {exit} /^# (EN|RU): / {on = $2 == l; sub(/(EN|RU): /, "")} on {sub(/^# ?/, ""); print}' "$0"
    exit 0 ;;
  *) echo "unknown option: $1" >&2; exit 1 ;;
esac
[[ $EUID -eq 0 ]] || { echo "run as root (sudo)" >&2; exit 1; }
log() { printf '\e[32m[hdd-agent]\e[0m %s\n' "$*"; }

HOOK=/etc/smartmontools/run.d/30-hdd-agent
SMARTD_CHANGED=0
[[ -e "${HOOK}" ]] && SMARTD_CHANGED=1

systemctl disable --now hdd-agent.timer >/dev/null 2>&1 || true
systemctl stop hdd-agent.service >/dev/null 2>&1 || true
# EN: pending self-test result checks started with systemd-run
# RU: ожидающие проверки итога самотеста, запущенные через systemd-run
systemctl list-units --all --plain --no-legend 'hdd-agent-check-*' 2>/dev/null | awk '{print $1}' |
  while read -r u; do [[ -n "${u}" ]] && systemctl stop "${u}" >/dev/null 2>&1 || true; done
rm -f /etc/systemd/system/hdd-agent.service /etc/systemd/system/hdd-agent.timer \
      "${HOOK}" /usr/local/sbin/hdd-agent /etc/hdd-agent.env
if [[ -f /var/lib/hdd-agent/smartd.conf.orig ]]; then
  install -m 644 /var/lib/hdd-agent/smartd.conf.orig /etc/smartd.conf
  rm -f /var/lib/hdd-agent/smartd.conf.orig
  SMARTD_CHANGED=1
  log "smartd.conf restored"
fi
systemctl daemon-reload
if [[ "${SMARTD_CHANGED}" == 1 ]]; then
  systemctl restart smartmontools.service 2>/dev/null || systemctl restart smartd.service 2>/dev/null || true
fi
if [[ "${PURGE}" == 1 ]]; then
  rm -rf /var/lib/hdd-agent /var/spool/hdd-agent
  log "removed, together with the spool and state"
else
  log "removed; spool and state kept (/var/lib/hdd-agent, /var/spool/hdd-agent; --purge removes them)"
fi
