#!/bin/bash
# The active root branch of merlin-backup.sh, with a fixed installed entry point.
set -euo pipefail
umask 077
BASE='/Library/Application Support/MacBorgBackup'
[[ "$EUID" -eq 0 && "$#" -eq 4 ]] || exit 2
source "$BASE/config/core-profile.sh"
MODE="$1"
[[ "$MODE" == probe || "$MODE" == backup || "$MODE" == dry-run || "$MODE" == wake-enable || "$MODE" == wake-disable ]] || exit 2
[[ "$SUDO_UID" == "$(id -u "$BACKUP_USER")" ]] || exit 2
[[ "$4" == "$CONFIG_DIGEST" ]] || exit 2
[[ "$(/usr/bin/shasum -a 256 "$BASE/config/host.json" | awk '{print $1}')" == "$CONFIG_DIGEST" ]] || exit 2
[[ "$(scutil --get ComputerName)" == "$HOST" && "$HOST" == Merlin ]] || exit 2
[[ ! -e "$BASE/.maintenance" ]] || exit 2
[[ "$MODE" != probe ]] || exit 0
if [[ "$MODE" == backup || "$MODE" == wake-enable ]]; then
    [[ "$(/usr/bin/plutil -extract backup_authorized raw -o - "$BASE/acceptance.json")" == true ]] || exit 2
    [[ "$(/usr/bin/plutil -extract config_digest raw -o - "$BASE/acceptance.json")" == "$CONFIG_DIGEST" ]] || exit 2
    [[ "$(/usr/bin/plutil -extract release_id raw -o - "$BASE/acceptance.json")" == "$(/usr/bin/plutil -extract release_id raw -o - "$BASE/installation.json")" ]] || exit 2
fi
if [[ "$MODE" == wake-enable || "$MODE" == wake-disable ]]; then
    exec /bin/bash "$BASE/engine/merlin/wake-schedule.sh" "$MODE"
fi
# Same log pipeline, fallback and mail order as the working Merlin root branch.
/usr/bin/caffeinate -i -w "$$" &
work="$(mktemp -d /private/tmp/macborg-report.XXXXXXXX)"
chmod 755 "$work"
log="$work/main.log"
touch "$log"; chown "$BACKUP_USER" "$log"
cleanup_report() { rm -f "$work/main.log" "$work/fallback-input.log"; rmdir "$work"; }
trap cleanup_report EXIT
set +e
/bin/bash "$BASE/engine/merlin/snapshot.sh" "$MODE" 2>&1 | /usr/bin/tee -a "$log"
result=${PIPESTATUS[0]}
set -e
if [[ "$MODE" == backup && "$result" -eq 1 && "$FALLBACK_ENABLED" == 1 ]]; then
    echo '===== AUTOMATISCHE NACHSICHERUNG =====' | /usr/bin/tee -a "$log"
    fallback_log="$work/fallback-input.log"
    cp "$log" "$fallback_log"; chown "$BACKUP_USER" "$fallback_log"
    set +e
    /usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/env \
        "MB_BORG=$BORG" "MB_REPO=$REPO" "MB_SOCKET=$SSH_SOCKET" \
        "MB_USER=$BACKUP_USER" "MB_HOST=$HOST" "MB_KEYCHAIN_SERVICE=$KEYCHAIN_SERVICE" \
        "MB_DOCUMENTS=$DOCUMENTS" "MB_SNAPSHOT_ROOT=$SNAPSHOT_ROOT" \
        "MB_FALLBACK_LOCK=$FALLBACK_LOCK" \
        "$PYTHON" "$BASE/engine/merlin/fallback.py" --log "$fallback_log" --run 2>&1 | /usr/bin/tee -a "$log"
    fallback_result=${PIPESTATUS[0]}
    set -e
    # Preserve main warnings; a failed supplement can never make a backup successful.
    if (( fallback_result > result )); then result=$fallback_result; fi
fi
if [[ "$MODE" == backup && "$MAIL_ENABLED" == 1 ]]; then
    echo '===== MAILBERICHT ====='
    if ! /usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/env \
        "MB_REPORT_LOG=$LOG_DIR/$2.log" "MB_MAIL_SENDER=$MAIL_SENDER" "MB_MAIL_RECIPIENT=$MAIL_RECIPIENT" \
        "MB_MAIL_ACCOUNT=$MAIL_ACCOUNT" "MB_MSMTP=$MSMTP" \
        "$PYTHON" "$BASE/engine/python/macborg-preflight.py" --seconds 75 --label "Mailbericht" -- \
        "$PYTHON" "$BASE/engine/merlin/mail-client.py" --machine "$HOST" --exit-code "$result" --log "$log"; then
        echo 'WARNUNG: Mailversand fehlgeschlagen oder in vorhandener Outbox vorgemerkt.'
    fi
fi
exit "$result"
