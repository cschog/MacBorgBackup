#!/bin/bash
set -euo pipefail
umask 077

# Derived from reference/Merlin; see docs/MERLIN-PHASE1.md.
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
source "$BASE/config/core-profile.sh"
CORE="$BASE/engine/merlin/core.sh"
STATE="$AGENT_STATE"
KEY="$SSH_KEY"
SOCKET="$SSH_SOCKET"
MODE="${1:-run}"

export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"
export BORG_RELOCATED_REPO_ACCESS_IS_OK=yes

log() {
    printf '[%s] %s\n' "$(date '+%F %T')" "$*"
}

bounded() {
    local seconds="$1" label="$2"
    shift 2
    "$PYTHON" "$BASE/engine/python/macborg-preflight.py" --seconds "$seconds" --label "$label" -- "$@"
}

skip() {
    log "Übersprungen: $1"
    exit 0
}

# Ausschließlich als Benutzer chris ausführen.
[[ "$(id -un)" == "$BACKUP_USER" ]] || {
    log "Fehler: Falscher Backup-Benutzer."
    exit 2
}

mkdir -p "$STATE"

# Keine parallelen Starts des LaunchAgents.
LOCK="$STATE/running"

mkdir "$LOCK" 2>/dev/null || skip "Bereits ein Start aktiv."
trap 'rmdir "$LOCK" 2>/dev/null || true' EXIT

TODAY="$(date +%F)"
HOUR="$(date +%H)"

if [[ "$MODE" == "run" ]]; then
    [[ "$SCHEDULE_ENABLED" == 1 ]] || skip "Automatik im Profil deaktiviert."
    (( 10#$HOUR * 60 + 10#$(date +%M) >= SCHEDULE_HOUR * 60 + SCHEDULE_MINUTE )) || skip "Vor konfigurierter Startzeit."

fi

if [[ ( "$MODE" == run || "$MODE" == --once ) && "${SCHEDULE_REQUIRE_OPEN_LID:-0}" == 1 ]]; then
    policy=--require-open-lid
    [[ "${SCHEDULE_ALLOW_CLOSED_ON_AC:-0}" != 1 ]] || policy=--allow-closed-on-ac
    policy_args=("$policy")
    [[ "${SCHEDULE_MIN_BATTERY_PERCENT:-0}" == 0 ]] || policy_args+=(--minimum-battery-percent "$SCHEDULE_MIN_BATTERY_PERCENT")
    if reason=$("$PYTHON" "$BASE/engine/python/macborg-preflight.py" "${policy_args[@]}" 2>&1); then
        [[ -z "$reason" ]] || log "$reason"
    else
        skip "$reason"
    fi
fi

[[ "$(stat -f %Su /dev/console)" == "$BACKUP_USER" ]] ||
    skip "chris ist nicht angemeldet."

[[ -d "$EXTRA_VOLUME" ]] ||
    skip "Merlin_Daten nicht vorhanden."

[[ "$(stat -f %d "$EXTRA_VOLUME")" != \
   "$(stat -f %d /Volumes)" ]] ||
    skip "Merlin_Daten nicht eingehängt."

[[ ! -d "$BACKUP_LOCK" ]] ||
    skip "Backup läuft bereits."

# Hold idle/system sleep on AC while awake. Lid-close sleep may still override this assertion.
/usr/bin/caffeinate -i -s -w "${MB_ENGINE_PID:-$$}" >/dev/null 2>&1 &

# Wartende Mailberichte unabhängig vom Backup erneut versenden.
# Fehler verhindern den regulären Backup-Ablauf nicht.
if [[ "$MAIL_ENABLED" == 1 ]] && ! bounded 75 "Mail-Outbox" "$PYTHON" \
    "$BASE/engine/merlin/mail-client.py" \
    --machine "$HOST" --flush; then
    log "Mail-Outbox konnte noch nicht vollständig versendet werden."
fi

# Flush pending reports even after today's backup attempt, but only while eligible/awake.
if [[ "$MODE" == run ]]; then
    if [[ -f "$STATE/last-attempt-date" ]] &&
       [[ "$(cat "$STATE/last-attempt-date")" == "$TODAY" ]]; then
        skip "Heute bereits versucht."
    fi
fi

# Prüfen, ob sudo ohne Passwort für genau diesen Aufruf erlaubt ist.
if ! /usr/bin/sudo -n -l "$GATEWAY" >/dev/null; then
    log "Fehler: Root-Berechtigung fehlt."
    exit 2
fi

# Zugriff auf Benutzer-Schlüsselbund prüfen.
log "Schlüsselbundzugriff wird geprüft (maximal 15 Sekunden)."
if ! bounded 15 "Schlüsselbund" /usr/bin/security find-generic-password \
    -a "$BACKUP_USER" -s "$KEYCHAIN_SERVICE" -w >/dev/null; then
    skip "Borg-Passphrase nicht verfügbar."
fi


# Bei nicht erreichbarem Legolas einmal täglich eine Fehlermail erzeugen.
notify_backup_unavailable() {
    local reason="$1"
    local marker="$STATE/unreachable-notified-date"
    local report="$STATE/unreachable-$(date +%F).log"

    [[ "$MODE" != "--check" && "$MODE" != "--dry-run" && "$MAIL_ENABLED" == 1 ]] || return 0

    if [[ -f "$marker" ]] &&
       [[ "$(<"$marker")" == "$TODAY" ]]; then
        return 0
    fi

    printf 'Backup-Start nicht möglich: %s\n' "$reason" > "$report"

    if bounded 75 "Fehlermail" "$PYTHON" \
        "$BASE/engine/merlin/mail-client.py" \
        --machine "$HOST" --exit-code 2 --log "$report"; then
        printf '%s\n' "$TODAY" > "$marker"
        log "Fehlermail vom SMTP-Dienst bestätigt."
    else
        printf '%s\n' "$TODAY" > "$marker"
        log "Fehlermail in der lokalen Outbox vorgemerkt."
    fi
}

# Netzwerkdiagnose für den LaunchAgent
log "Netzwerktest zu Legolas 192.168.100.20:22"

if /usr/bin/nc -G 5 -zv "$SSH_HOST" 22; then
    log "TCP-Verbindung zu Legolas erfolgreich."
else
    log "TCP-Verbindung zu Legolas fehlgeschlagen."
fi

# Test: SSH-Verbindung unmittelbar aus dem LaunchAgent aufbauen.
[[ ! -e "$SOCKET" ]] || skip "SSH-Socket bereits vorhanden."

cleanup_ssh() {
    bounded 8 "SSH-Cleanup" /usr/bin/ssh -S "$SOCKET" -O exit "$SSH_TARGET" >/dev/null 2>&1 || true
    rm -f "$SOCKET"
}

trap 'cleanup_ssh; rmdir "$LOCK" 2>/dev/null || true' EXIT

log "SSH-Masterverbindung wird aufgebaut."

if ! bounded 25 "SSH-Verbindungsaufbau" /usr/bin/ssh -M -N -f -S "$SOCKET" -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 "$SSH_TARGET"; then
    log "SSH-Masterverbindung fehlgeschlagen."
    notify_backup_unavailable "Legolas per SSH nicht erreichbar"
    exit 2
fi
log "SSH-Masterverbindung erfolgreich."

# Borg verwendet die bereits geöffnete SSH-Verbindung.
export BORG_RSH="/usr/bin/ssh -S $SOCKET -o ControlMaster=no -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=3"
export BORG_PASSCOMMAND="/usr/bin/security find-generic-password -a $BACKUP_USER -s $KEYCHAIN_SERVICE -w"

log "Borg-Repository wird geprüft (maximal 120 Sekunden)."
if ! bounded 120 "Borg-Repository" "$BORG" info "$REPO" >/dev/null; then
    notify_backup_unavailable "Borg-Repository nicht verfügbar"
    skip "Legolas oder Borg-Repository nicht verfügbar."
fi

if [[ "$MODE" == "--check" ]]; then
    log "Prüfung erfolgreich. Kein Backup gestartet."
    exit 0
fi

[[ "$MODE" == "run" || "$MODE" == "--once" || "$MODE" == "--dry-run" ]] || {
    log "Unbekannter Modus: $MODE"
    exit 2
}

# Erst nach erfolgreicher Vorprüfung als Tagesversuch markieren.
if [[ "$MODE" == "run" ]]; then
    printf '%s\n' "$TODAY" > "$STATE/last-attempt-date"
fi

log "Automatische Merlin-Sicherung wird gestartet."

# Original snapshot core obtains keychain/SSH access in the user context.
set +e
operation=backup
[[ "$MODE" != --dry-run ]] || operation=dry-run
/usr/bin/sudo -n "$GATEWAY" "$operation" "$RUN_TOKEN" "$$" "$CONFIG_DIGEST"
RESULT=$?
set -e

printf '%s\n' "$RESULT" > "$STATE/last-exit-status"

# Einmaliger Wiederholungsversuch bei schwerem Fehler.
# Exit-Code 1 bedeutet Borg-Warnungen und löst keine Wiederholung aus.
RETRY="$STATE/retry-date"

if [[ "$MODE" == "run" && "$RESULT" -ge 2 ]]; then
    if [[ ! -f "$RETRY" || "$(<"$RETRY")" != "$TODAY" ]]; then
        printf '%s\n' "$TODAY" > "$RETRY"
        rm -f "$STATE/last-attempt-date"
        log "Schwerer Fehler: ein weiterer Versuch ist erlaubt."
    else
        log "Wiederholungsversuch fehlgeschlagen; heute kein weiterer Start."
    fi
fi

log "Backup-Aufruf beendet mit Status $RESULT."
exit "$RESULT"
