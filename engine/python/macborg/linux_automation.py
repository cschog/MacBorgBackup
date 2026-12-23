"""Frodo's explicitly authorized daily schedule, independent of the GUI."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .status import atomic_json
from .system import CommandError

ZONE = ZoneInfo('Europe/Berlin')
HOUR = 6
RETRY = timedelta(minutes=30)
AUTH = 'automatic-authorization.json'
JOURNAL = 'automatic-status.json'


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError('Zeitstempel ohne Zeitzone.')
    return dt


def due_slot(now):
    local = now.astimezone(ZONE)
    slot = local.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    return slot if local >= slot else slot - timedelta(days=1)


def mains_online(root=Path('/sys/class/power_supply')):
    """Require an explicit online AC supply; unknown is not AC."""
    try:
        supplies = [p for p in Path(root).iterdir() if (p/'type').read_text().strip() == 'Mains']
        return any((p/'online').read_text().strip() == '1' for p in supplies)
    except OSError:
        return False


def read_private_json(path):
    from .linux_remote import secure_file
    try:
        value = json.loads(secure_file(Path(path)).read_text())
        if not isinstance(value, dict):
            raise ValueError('Ungültige Statusdatei.')
        return value
    except FileNotFoundError:
        return {}


def successful(status):
    return (status.get('phase') == 'finished' and status.get('mode') == 'backup'
            and status.get('remote') is True and status.get('repository_verified') is True
            and status.get('exit_code') == 0 and status.get('borg_exit_code') == 0
            and status.get('archive_created') is True and status.get('restore_verified') is True
            and status.get('inventory_complete') is True
            and (not status.get('onedrive_backup') or status['onedrive_backup'].get('archive_verified') is True)
            and bool(status.get('archive')))


def authorize(profile, state, *, confirmed=False, now=None):
    """Bind the explicit activation to the tested profile, not to the app session."""
    from .linux_remote import profile_digest, dry_run_ready
    if not confirmed:
        raise CommandError('Automatik muss ausdrücklich freigegeben werden.')
    now = now or datetime.now(timezone.utc)
    last = read_private_json(Path(state)/'last-backup.json')
    proof = read_private_json(Path(state)/'dry-run-proof.json')
    if not successful(last) or not dry_run_ready(profile, state):
        raise CommandError('Erfolgreiches manuelles Backup und aktuelle Vorprüfung erforderlich.')
    digest = profile_digest(profile)
    if last.get('profile_digest', digest) != digest or last.get('repository_id', profile['repository']['id']) != profile['repository']['id']:
        raise CommandError('Letztes Backup gehört zu einem anderen Profil.')
    if not (instant(proof['finished_at']) <= instant(last['started_at']) <= instant(last['finished_at']) <= now):
        raise CommandError('Manueller Nachweis muss nach der passenden Vorprüfung liegen.')
    record = {'schema_version':1, 'profile_digest':digest,
              'repository_id':profile['repository']['id'], 'hour':HOUR, 'timezone':str(ZONE),
              'verified_archive':last['archive'], 'verified_finished_at':last['finished_at'],
              'authorized_at':now.isoformat()}
    atomic_json(Path(state)/AUTH, record)
    return record


def authorization(profile, state):
    from .linux_remote import profile_digest
    record = read_private_json(Path(state)/AUTH)
    if (record.get('schema_version') != 1 or record.get('profile_digest') != profile_digest(profile)
        or record.get('repository_id') != profile['repository']['id'] or record.get('hour') != HOUR
        or record.get('timezone') != str(ZONE)):
        return {}
    return record


def decision(profile, state, *, now=None, power=None, cooldown=True):
    """Return a reason without accessing the server or reading the password."""
    from .linux_remote import profile_digest
    now = now or datetime.now(timezone.utc)
    slot = due_slot(now)
    auth = authorization(profile,state)
    if not auth:
        return 'nicht-freigegeben'
    last = read_private_json(Path(state)/'last-backup.json')
    # Legacy completion is accepted only if it is the exact verified archive
    # bound at explicit approval. New runs must carry the profile and repo ID.
    bound = (last.get('profile_digest') == profile_digest(profile)
             and last.get('repository_id') == profile['repository']['id']) or (
             last.get('archive') == auth.get('verified_archive')
             and last.get('finished_at') == auth.get('verified_finished_at'))
    if bound and successful(last) and slot <= instant(last['finished_at']) <= now:
        return 'heute-erledigt'
    if not (mains_online() if power is None else power):
        return 'kein-netzbetrieb'
    journal = read_private_json(Path(state)/JOURNAL)
    attempt = journal.get('last_attempt_at')
    if cooldown and attempt:
        delta = now - instant(attempt)
        if delta < RETRY:
            return 'wiederholung-wartet'
    return 'faellig'


def record_decision(state, reason, *, attempt=False, result=None, now=None):
    now = now or datetime.now(timezone.utc)
    path = Path(state)/JOURNAL
    old = read_private_json(path)
    old.update(schema_version=1, checked_at=now.isoformat(), decision=reason)
    if attempt:
        old['last_attempt_at'] = now.isoformat()
    if result is not None:
        old['last_result'] = result
    atomic_json(path, old)
    return old


def engine_busy(state):
    """Observe the engine flock without ever creating or replacing its inode."""
    import fcntl
    import os
    try:
        fd = os.open(Path(state)/'engine.lock', os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)
