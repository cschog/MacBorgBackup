#!/bin/bash
# Fixed root operation, invoked only after core.sh validates caller and installed profile.
set -euo pipefail
umask 077
BASE='/Library/Application Support/MacBorgBackup'
[[ "$EUID" -eq 0 && "$#" -eq 1 ]] || exit 2
source "$BASE/config/core-profile.sh"
ACTION="$1"
[[ "$ACTION" == wake-enable || "$ACTION" == wake-disable ]] || exit 2
receipt="$BASE/wake-schedule.json"
mkdir "$BASE/.wake-lock" 2>/dev/null || { echo 'Weckplan wird bereits bearbeitet.' >&2; exit 75; }
work="$(mktemp -d /private/tmp/macborg-wake.XXXXXXXX)"
cleanup() { rm -rf "$work"; rmdir "$BASE/.wake-lock"; }
trap cleanup EXIT
repeat_block() {
    /usr/bin/pmset -g sched | /usr/bin/awk '/^Repeating power events:/{inside=1;next} /^Scheduled power events:/{inside=0} inside && NF{print}'
}
repeat_block > "$work/current"
owned=0
if [[ -e "$receipt" || -L "$receipt" ]]; then
    [[ -f "$receipt" && ! -L "$receipt" && "$(stat -f %u "$receipt")" == 0 ]] || exit 2
    [[ "$(/usr/bin/plutil -extract owner raw -o - "$receipt")" == de.macborgbackup.scheduler ]] || exit 2
    /usr/bin/plutil -extract repeating_text raw -o - "$receipt" > "$work/owned"
    # plutil prints one terminal newline, matching awk's nonempty block.
    if cmp -s "$work/current" "$work/owned"; then owned=1; fi
fi
if [[ -s "$work/current" && "$owned" != 1 ]]; then
    echo 'Fremder oder veränderter wiederkehrender Weckplan; keine Änderung vorgenommen.' >&2; exit 2
fi
if [[ "$ACTION" == wake-disable ]]; then
    [[ ! -s "$work/current" ]] || /usr/bin/pmset repeat cancel
    rm -f "$receipt"
    echo '{"wake_enabled":false}'
    exit 0
fi
[[ "${SCHEDULE_WAKE_SYSTEM:-0}" == 1 && "$SCHEDULE_ENABLED" == 1 ]] || exit 2
[[ "$SCHEDULE_HOUR" =~ ^[0-9]+$ && "$SCHEDULE_MINUTE" =~ ^[0-9]+$ ]] || exit 2
(( SCHEDULE_HOUR < 24 && SCHEDULE_MINUTE < 60 )) || exit 2
printf -v wake_time '%02d:%02d:00' "$SCHEDULE_HOUR" "$SCHEDULE_MINUTE"
old_time=''
if [[ "$owned" == 1 ]]; then
    old_time="$(/usr/bin/plutil -extract wake_time raw -o - "$receipt")"
    [[ "$old_time" =~ ^[0-2][0-9]:[0-5][0-9]:00$ ]] || exit 2
fi
rollback() {
    if [[ -n "$old_time" ]]; then /usr/bin/pmset repeat wake MTWRFSU "$old_time"; else /usr/bin/pmset repeat cancel; fi
}
/usr/bin/pmset repeat wake MTWRFSU "$wake_time"
# If receipt creation fails, restore the previous owned schedule.
trap 'rollback; cleanup' EXIT
repeat_block > "$work/new"
[[ -s "$work/new" ]] || exit 2
/usr/bin/plutil -create xml1 "$work/receipt.plist"
/usr/bin/plutil -insert owner -string de.macborgbackup.scheduler "$work/receipt.plist"
/usr/bin/plutil -insert wake_time -string "$wake_time" "$work/receipt.plist"
/usr/bin/plutil -insert config_digest -string "$CONFIG_DIGEST" "$work/receipt.plist"
/usr/bin/plutil -insert repeating_text -string "$(cat "$work/new")" "$work/receipt.plist"
/usr/bin/plutil -convert json -o "$work/receipt.json" "$work/receipt.plist"
chmod 644 "$work/receipt.json"
mv "$work/receipt.json" "$receipt"
trap cleanup EXIT
echo '{"wake_enabled":true}'
