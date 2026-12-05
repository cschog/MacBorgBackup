#!/bin/bash
# Installed by Apple's Installer into a root-owned immutable version directory.
# This file is NEVER executed from the development project as root.
set -euo pipefail
umask 022
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
unset BASH_ENV ENV CDPATH
BASE='/Library/Application Support/MacBorgBackup'
RUNTIME='/private/var/MacBorgBackup'
POLICY='/private/etc/sudoers.d/macborgbackup'
fail() { printf '%s\n' "$*" >&2; exit 2; }
trusted() {
    local p="$1" uid mode
    while [[ "$p" != / ]]; do
        [[ -e "$p" && ! -L "$p" ]] || fail "Untrusted/missing path: $p"
        uid=$(/usr/bin/stat -f %u "$p"); mode=$(/usr/bin/stat -f %Lp "$p")
        [[ "$uid" == 0 ]] && (( (8#$mode & 8#022) == 0 )) || fail "Root protection required: $p"
        p=$(/usr/bin/dirname "$p")
    done
}
[[ "$EUID" -eq 0 ]] || fail 'Activation is an explicit administrator action.'
VERSION="$(cd "$(/usr/bin/dirname "$0")/.." && pwd -P)"
[[ "$VERSION" == "$BASE/versions/"* && "$0" == "$VERSION/installer/macborg-activate.sh" ]] || fail 'Activation from a development directory is prohibited.'
trusted "$0"
trusted "$VERSION/installation-template.json"
json() { /usr/bin/plutil -extract "$1" raw -o - "$VERSION/config/host.json"; }
[[ "$(/usr/bin/plutil -extract operational_ready raw -o - "$VERSION/manifest.json")" == true ]] || fail 'Package has open configuration; rebuild after completing and reviewing it.'
[[ "$(json repository.guard_verified)" == true ]] || fail 'Guard verification required'
user="$(json user)" host="$(json host)"
[[ "$user" =~ ^[a-z_][a-z0-9_-]*$ ]] || fail 'Invalid user'
uid="$(/usr/bin/id -u "$user")"
[[ "$uid" != 0 && "$uid" =~ ^[0-9]+$ ]] || fail 'Standard backup user required'
[[ "$(/usr/sbin/scutil --get ComputerName)" == "$host" ]] || fail 'Package does not match this computer'
# Verify every packaged file, not just the executable entry point.
while IFS= read -r -d '' p; do trusted "$p"; done < <(/usr/bin/find "$VERSION" -print0)
(cd "$VERSION" && /usr/bin/shasum -a 256 -c SHA256SUMS >/dev/null) || fail 'Package integrity verification failed'
ACTION="${1:-activate}"
if [[ "$ACTION" != --locked ]]; then
    case "$ACTION" in activate|authorize-backup) ;; *) fail 'Unknown action';; esac
    if [[ -e "$BASE/engine" || -e "$BASE/bin" || -e "$BASE/config" ]]; then
        [[ -f "$BASE/installation.json" ]] || fail 'Unmanaged active installation will not be overwritten'
        trusted "$BASE/installation.json"
        for active in "$BASE/engine" "$BASE/bin" "$BASE/config"; do
            [[ ! -e "$active" ]] || while IFS= read -r -d '' p; do trusted "$p"; done < <(/usr/bin/find "$active" -print0)
        done
    fi
    /bin/mkdir "$BASE/.maintenance" || fail 'Another activation or unresolved maintenance is present'
    # Native lock wrapper owns the maintenance sentinel for the entire transaction.
    # Before exec failure, this shell removes only its own sentinel.
    trap '/bin/rmdir "$BASE/.maintenance" 2>/dev/null || true' EXIT
    export MACBORG_MAINTENANCE_LOCK=1
    lockpath="$(json state_dir)/engine.lock"
    if [[ -e "$BASE/config/host.json" ]]; then
        trusted "$BASE/config/host.json"
        active_user="$(/usr/bin/plutil -extract user raw -o - "$BASE/config/host.json")"
        [[ "$active_user" == "$user" ]] || fail 'Changing the active backup user requires separate migration review'
        lockpath="$(/usr/bin/plutil -extract state_dir raw -o - "$BASE/config/host.json")/engine.lock"
    fi
    "$VERSION/bin/macborg-maintenance" "$lockpath" "$uid" "$0" "$@"
    exit $?
fi
[[ "${MACBORG_MAINTENANCE_LOCK:-}" == 1 ]] || fail 'Native maintenance lock missing'
shift
ACTION="${1:-activate}"
shift || true
for legacy in /private/var/run/MacBorgBackup/session /private/var/run/MacBorgBackup/operation; do
    [[ ! -e "$legacy" && ! -L "$legacy" ]] || fail 'Legacy APFS journal present; manual inspection required'
done
[[ ! -e "$RUNTIME/session" && ! -e "$RUNTIME/operation" ]] || fail 'Snapshot session or APFS operation still present; inspect/recover first'
trap '/bin/rmdir "$BASE/.maintenance" 2>/dev/null || true' EXIT
if [[ "$ACTION" == authorize-backup ]]; then
    [[ "$#" -eq 3 && "$1" == --hardware-reviewed && "$2" == --restore-reviewed && "$3" == --legacy-reviewed ]] || fail 'Hardware, restore and legacy automation review must be explicit'
    trusted "$BASE/installation.json"
    expected="$(/usr/bin/plutil -extract config_digest raw -o - "$BASE/installation.json")"
    actual="$(/usr/bin/shasum -a 256 "$BASE/config/host.json" | /usr/bin/awk '{print $1}')"
    [[ "$actual" == "$expected" ]] || fail 'Installed configuration changed'
    release="$(/usr/bin/plutil -extract release_id raw -o - "$BASE/installation.json")"
    source_release="$(/usr/bin/plutil -extract release_id raw -o - "$VERSION/installation-template.json")"
    [[ "$release" == "$source_release" ]] || fail 'Review must use the active version'
    status="$(json state_dir)/status.json"
    [[ -f "$status" && ! -L "$status" ]] || fail 'Matching successful snapshot test is required'
    [[ "$(/usr/bin/stat -f %u "$status")" == "$uid" ]] || fail 'Snapshot test belongs to another user'
    value() { /usr/bin/plutil -extract "$1" raw -o - "$status"; }
    [[ "$(value schema_version)" == 1 && "$(value mode)" == --dry-run && "$(value phase)" == finished && "$(value exit_code)" == 0 && "$(value config_digest)" == "$expected" && "$(value host)" == "$host" && "$(value release_id)" == "$release" ]] || fail 'No successful snapshot test for this exact configuration'
    receipt="$BASE/.acceptance.$(/usr/bin/uuidgen).json"
    /usr/bin/plutil -create xml1 "$receipt"
    /usr/bin/plutil -insert schema_version -integer 1 "$receipt"
    /usr/bin/plutil -insert release_id -string "$release" "$receipt"
    /usr/bin/plutil -insert config_digest -string "$expected" "$receipt"
    for key in hardware_reviewed restore_reviewed legacy_reviewed backup_authorized; do /usr/bin/plutil -insert "$key" -bool YES "$receipt"; done
    /usr/bin/plutil -insert reviewed_at -string "$(/bin/date -u +%FT%TZ)" "$receipt"
    /usr/bin/plutil -convert json "$receipt"
    /bin/chmod 644 "$receipt"; /bin/mv "$receipt" "$BASE/acceptance.json"
    printf '%s\n' 'Manual backup authorization recorded. No backup or migration was started.'
    exit 0
fi
[[ "$ACTION" == activate && "$#" -eq 0 ]] || fail 'Unexpected activation parameters'
if [[ -e "$POLICY" ]]; then
    trusted "$POLICY"
    [[ -f "$BASE/installation.json" ]] || fail 'Existing unmanaged sudo policy will not be overwritten'
fi
/usr/sbin/visudo -cf "$VERSION/installer/macborgbackup.sudoers" >/dev/null || fail 'Invalid sudo policy'
TOKEN="$(/usr/bin/uuidgen)"
STAGE="$BASE/.activate-$TOKEN"
PREVIOUS="$BASE/.previous-$TOKEN"
/bin/mkdir -m 755 "$STAGE" "$PREVIOUS"
for name in engine bin config; do /bin/cp -R "$VERSION/$name" "$STAGE/$name"; done
/bin/cp "$VERSION/installation-template.json" "$STAGE/installation.json"
/bin/cp "$VERSION/acceptance-template.json" "$STAGE/acceptance.json"
/bin/cp "$VERSION/installer/macborgbackup.sudoers" "$STAGE/policy"
/bin/chmod 440 "$STAGE/policy"
committed=0
policy_installed=0
rollback() {
    local result=$?
    trap - EXIT INT TERM
    if (( ! committed )); then
        for name in engine bin config installation.json acceptance.json; do
            if [[ -e "$PREVIOUS/$name" ]]; then
                [[ ! -e "$BASE/$name" ]] || /bin/mv "$BASE/$name" "$STAGE/failed-$name"
                /bin/mv "$PREVIOUS/$name" "$BASE/$name" || result=2
            elif [[ -e "$STAGE/installed-$name" && -e "$BASE/$name" ]]; then
                /bin/mv "$BASE/$name" "$STAGE/failed-$name" || result=2
            fi
        done
        if [[ -e "$PREVIOUS/policy" ]]; then
            /bin/mv "$PREVIOUS/policy" "$POLICY" || result=2
        elif (( policy_installed )); then /bin/rm "$POLICY" || result=2; fi
        echo "Activation failed; protected transaction files retained: $STAGE" >&2
    fi
    /bin/rmdir "$BASE/.maintenance" 2>/dev/null || true
    exit "$result"
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
for name in engine bin config installation.json acceptance.json; do
    [[ ! -e "$BASE/$name" ]] || /bin/mv "$BASE/$name" "$PREVIOUS/$name"
    /usr/bin/touch "$STAGE/installed-$name"
    /bin/mv "$STAGE/$name" "$BASE/$name"
done
[[ ! -e "$POLICY" ]] || /bin/cp -p "$POLICY" "$PREVIOUS/policy"
# Same-directory replacement for sudo policy; no modification of the global sudoers file.
/usr/bin/install -o root -g wheel -m 440 "$STAGE/policy" "/private/etc/sudoers.d/.macborgbackup-$TOKEN"
/bin/mv "/private/etc/sudoers.d/.macborgbackup-$TOKEN" "$POLICY"
policy_installed=1
/usr/sbin/visudo -c >/dev/null || fail 'Global sudo policy validation failed'
/usr/bin/sudo -n -l -U "$user" "$BASE/bin/macborg-snapshot" probe 00000000000000000000000000000000 "$$" "$(/usr/bin/plutil -extract config_digest raw -o - "$BASE/installation.json")" >/dev/null || fail 'Installed sudo policy is not effective'
committed=1
printf '%s\n' 'Version activated. Connection check and snapshot test are available; real backup remains locked until review.'
# Previous code/config stay protected for explicit rollback via version activation.
