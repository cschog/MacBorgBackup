"""Private, durable Linux backup reports; delivery through a pinned SSH relay."""
import hashlib
import json
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .linux_progress import archive_metrics, duration
from .linux_secret import SECRET_RELATIVE_DIR
from .status import atomic_json, lock, now, private_directory
from .system import CommandError

ZONE = ZoneInfo('Europe/Berlin')
ENABLE = 'mail-enabled.json'
TEST = 'mail-test.json'
KEY = 'legolas-mail-ed25519'


def format_date(value):
    try:
        return datetime.fromisoformat(value).astimezone(ZONE).strftime('%d.%m.%Y, %H:%M:%S Uhr')
    except (ValueError,TypeError):
        return 'Nicht verfügbar'


def report(status):
    code = status['exit_code']
    verdict = 'OK' if code == 0 else 'WARNUNG' if code == 1 else 'FEHLER'
    stats = archive_metrics(status)
    if not stats:
        stats = {k:'Nicht verfügbar' for k in ('files','original','compressed','deduplicated')}
    one = status.get('onedrive_backup') or {}
    text = [
        'Backup-Bericht – Frodo', '',
        'STATUS', 'Ergebnis: '+verdict, f'Exit-Code: {code}',
        'Ausführung: '+('Automatisch' if status.get('automatic') else 'Manuell'),
        'Live-Sicherung (kein Dateisystem-Snapshot)', '', 'ARCHIV',
        status.get('archive') or 'Kein bestätigtes Archiv', '', 'ZEITEN',
        'Beginn: '+format_date(status.get('started_at')), 'Ende: '+format_date(status.get('finished_at')),
        'Dauer: '+duration(status), '', 'DATEIEN', 'Anzahl: '+stats['files'],
        '', 'GRÖSSEN', 'Dieses Archiv:', '  Original: '+stats['original'],
        '  Komprimiert: '+stats['compressed'], '  Dedupliziert: '+stats['deduplicated'],
        '', 'PRÜFUNGEN',
        'Systeminventar: '+('vollständig' if status.get('inventory_complete') else 'nicht bestätigt'),
        'SHA256-Wiederherstellungsstichprobe: '+('bestanden' if status.get('restore_verified') else 'nicht bestätigt'),
        'OneDrive-Datenbank: '+('SQLite-Integrität und Archiv-SHA256 bestätigt' if one.get('archive_verified')
                                 else 'Kopie vorbereitet, Archivprüfung offen' if one.get('sqlite_verified')
                                 else 'kein gesonderter Nachweis'),
        '', 'WARNUNGEN UND FEHLER']
    messages = [str(x) for x in status.get('warnings', [])]
    if status.get('error'):
        messages.append(str(status['error']))
    diagnostics = status.get('linux_diagnostics') or {}
    if diagnostics.get('count'):
        messages.append(f"{diagnostics['count']} erkannte Dateidiagnose(n); vollständige Details im lokalen Protokoll.")
    text.extend(messages or ['Keine erfassten Warnungen oder Fehler.' if code == 0 else 'Protokoll prüfen.'])
    text.extend(['', 'PROTOKOLL', str(status.get('main_log') or 'Nicht verfügbar')])
    return {'machine':'Frodo','run_id':status['run_id'],'exit_code':code,
            'result_status':verdict,'summary':'\n'.join(text)}


def key_path(profile):
    return Path(profile['home'])/SECRET_RELATIVE_DIR/KEY


def binding(profile, profile_path):
    from .linux_remote import secure_file, profile_digest
    key = secure_file(key_path(profile))
    secure_file(Path(profile_path).parent/'known_hosts')
    info = key.stat()
    return {'profile_digest':profile_digest(profile),'key_inode':info.st_ino,
            'key_mtime_ns':info.st_mtime_ns,'key_size':info.st_size}


def enabled(profile, profile_path, state):
    from .linux_automation import read_private_json
    try:
        value = read_private_json(Path(state)/ENABLE)
        return bool(value) and value.get('binding') == binding(profile, profile_path)
    except (OSError,ValueError,KeyError):
        return False


def transport(profile, profile_path, payload):
    """No user-specified command or recipient; the server's forced relay sets them."""
    binding(profile,profile_path)
    host = urlsplit(profile['repository']['url']).hostname
    pin = Path(profile_path).resolve().parent/'known_hosts'
    args = ['/usr/bin/ssh','-F','/dev/null','-T','-i',str(key_path(profile)),
            '-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
            '-o','HostKeyAlgorithms=ssh-ed25519','-o','UpdateHostKeys=no',
            '-o','GlobalKnownHostsFile=/dev/null','-o','UserKnownHostsFile='+str(pin),
            '-o','ConnectTimeout=10','-o','ServerAliveInterval=10','-o','ServerAliveCountMax=2',
            'borg-mail@'+host]
    result = subprocess.run(args,input=json.dumps(payload,ensure_ascii=False).encode(),
                            capture_output=True,timeout=60)
    return result.returncode == 0


def submit(profile, profile_path, state, status=None, *, sender=transport):
    """Queue once per run; mail failures never alter the backup result."""
    if not enabled(profile, profile_path, state):
        return {'state':'disabled','pending':0,'sent':0}
    outbox = private_directory(Path(state)/'mail-outbox-linux')
    sent = 0
    with lock(outbox):
        if status is not None:
            payload = report(status)
            key = hashlib.sha256(payload['run_id'].encode()).hexdigest()
            item = outbox/(key+'.json')
            if not item.exists() and not item.with_suffix('.sent').exists():
                atomic_json(item,{'payload':payload,'binding':binding(profile,profile_path)})
        from .linux_automation import read_private_json
        for item in sorted(outbox.glob('*.json'))[:20]:
            receipt = item.with_suffix('.sent')
            if receipt.exists():
                item.unlink()
                continue
            try:
                entry = read_private_json(item)
                if entry.get('binding') != binding(profile,profile_path):
                    break
                if not sender(profile,profile_path,entry['payload']):
                    break
                atomic_json(receipt,{'run_id':entry['payload']['run_id'],'accepted_at':now()})
                item.unlink()
                sent += 1
            except (OSError,ValueError,TypeError,KeyError,CommandError,subprocess.SubprocessError):
                break
        pending = sum(1 for _ in outbox.glob('*.json'))
        result = {'state':'queued' if pending else 'sent' if sent or any(outbox.glob('*.sent')) else 'idle','pending':pending,'sent':sent,'checked_at':now()}
        atomic_json(Path(state)/'mail-status.json',result)
        return result


def test_relay(profile,profile_path,state,*,sender=transport):
    payload = {'machine':'Frodo','run_id':'test-'+uuid.uuid4().hex,'exit_code':0,
               'result_status':'OK','summary':'TESTMAIL – Frodo MacBorgBackup. Kein Backup-Ergebnis.'}
    if not sender(profile,profile_path,payload):
        raise CommandError('Legolas-Mailleitstelle hat die Testmail nicht bestätigt.')
    atomic_json(Path(state)/TEST,{'binding':binding(profile,profile_path),'tested_at':now(),'run_id':payload['run_id']})


def enable(profile,profile_path,state,*,confirmed=False):
    from .linux_automation import read_private_json
    proof = read_private_json(Path(state)/TEST)
    if not confirmed or proof.get('binding') != binding(profile,profile_path):
        raise CommandError('Bestätigte Testmail und ausdrückliche Freigabe erforderlich.')
    atomic_json(Path(state)/ENABLE,{'binding':proof['binding'],'enabled_at':now()})


def safe_submit(profile, profile_path, state, status=None):
    """Report transport health separately, never modify the backup's exit code."""
    try:
        return submit(profile,profile_path,state,status)
    except (OSError,ValueError,TypeError,KeyError,CommandError,subprocess.SubprocessError) as exc:
        result = {'state':'error','error':str(exc),'checked_at':now()}
        try:
            atomic_json(Path(state)/'mail-status.json',result)
        except OSError:
            pass
        return result


def flush_latest(profile,profile_path,state):
    """Retry the outbox and recover a report missed due to a competing flush."""
    from .linux_automation import read_private_json, instant
    try:
        if not enabled(profile,profile_path,state):
            return {'state':'disabled'}
        activation = read_private_json(Path(state)/ENABLE)
        status = read_private_json(Path(state)/'last-backup.json')
        if not status or instant(status['finished_at']) < instant(activation['enabled_at']):
            status = None
        return safe_submit(profile,profile_path,state,status)
    except (OSError,ValueError,TypeError,KeyError,CommandError):
        return safe_submit(profile,profile_path,state)
