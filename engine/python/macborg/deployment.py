"""Offline deployment inspection and authoritative CLI release gates. No system commands."""
import hashlib
import json
import os
import pwd
import re
import stat
from pathlib import Path
from .config import load, operational, operational_issues
from .system import CommandError

INSTALL = Path('/Library/Application Support/MacBorgBackup')
POLICY = Path('/private/etc/sudoers.d/macborgbackup')

def sha256(path):
    with Path(path).open('rb') as stream:
        h = hashlib.sha256()
        while data := stream.read(1024 * 1024): h.update(data)
    return h.hexdigest()

def trusted(path, owner=0):
    path = Path(path).absolute()
    for node in [path, *path.parents]:
        info = node.lstat()
        if stat.S_ISLNK(info.st_mode) or info.st_uid != owner or info.st_mode & 0o022:
            raise CommandError(f'Unprotected installation path: {node}')

def inspect_installation(profile_path, *, root=INSTALL, policy=POLICY, owner=0, identity=None, trust=trusted):
    result = {'schema_version': 1, 'profile_valid': False, 'profile_issues': [], 'installed': False,
              'integrity': False, 'can_check': False, 'can_dry_run': False, 'can_backup': False,
              'release_id': None, 'config_digest': None, 'active_host': None, 'state_dir': None, 'log_dir': None, 'reasons': [], 'checks': []}
    try:
        profile = load(profile_path)
        result['profile_valid'] = True
        result['profile_issues'] = operational_issues(profile)
    except (OSError, ValueError, KeyError) as exc:
        result['profile_issues'].append(str(exc)); profile = None
    if not (root / 'installation.json').is_file():
        result['reasons'].append('Keine aktivierte geschützte Installation vorhanden.')
        return result
    result['installed'] = True
    try:
        trust(root / 'installation.json', owner)
        if (root / '.maintenance').exists(): raise CommandError('Installation befindet sich im Wartungsmodus.')
        receipt = json.loads((root / 'installation.json').read_text())
        if receipt.get('schema_version') != 1: raise CommandError('Unbekannte Installationsversion.')
        if not isinstance(receipt['release_id'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}', receipt['release_id']): raise CommandError('Ungültige Release-ID.')
        result['release_id'] = receipt['release_id']
        files = receipt['files']
        required = {'config/host.json', 'config/includes.txt', 'config/excludes.txt', 'config/schema.json',
                    'engine/python/macborg-agent.py', 'engine/python/macborg/deployment.py',
                    'engine/merlin/core.sh', 'engine/merlin/agent.sh', 'engine/merlin/snapshot.sh',
                    'config/core-profile.sh', 'config/core-includes.txt', 'config/core-excludes.txt', 'bin/macborg-snapshot'}
        if not isinstance(files, dict) or not required <= files.keys(): raise CommandError('Unvollständiger Installationsbeleg.')
        actual = set()
        for directory in ('engine', 'bin', 'config'):
            for path in (root / directory).rglob('*'):
                trust(path, owner)
                if path.is_file(): actual.add(str(path.relative_to(root)))
        if actual != set(files): raise CommandError('Unerwartete oder fehlende Installationsdateien.')
        for name, digest in files.items():
            relative = Path(name)
            if relative.is_absolute() or '..' in relative.parts or relative.parts[0] not in ('engine','bin','config'):
                raise CommandError('Ungültiger Manifestpfad.')
            trust(root / relative, owner)
            if sha256(root / relative) != digest: raise CommandError(f'Prüfsumme stimmt nicht: {name}')
            version_file = root / 'versions' / receipt['release_id'] / relative
            trust(version_file, owner)
            if sha256(version_file) != digest: raise CommandError(f'Immutable Version stimmt nicht: {name}')
        result['integrity'] = True
        config_path = root / 'config/host.json'
        config = load(config_path)
        digest = sha256(config_path)
        result['config_digest'] = digest
        if digest != receipt['config_digest']: raise CommandError('Konfiguration stimmt nicht mit Installationsbeleg überein.')
        operational(config)
        result.update(active_host=config['host'], state_dir=config['state_dir'], log_dir=config['log_dir'])
        if profile is None: raise CommandError('Gewähltes Projektprofil ist ungültig.')
        if profile and profile['host'] != config['host']: raise CommandError('Gewähltes Profil ist nicht auf diesem Rechner aktiviert.')
        current = identity or (pwd.getpwuid(os.getuid()).pw_name, str(Path.home()))
        if current != (config['user'], config['home']): raise CommandError('Aktive Installation gehört zu einem anderen Benutzer.')
        key = Path(config['ssh']['key_path'])
        info = key.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o777 not in (0o400, 0o600):
            raise CommandError('SSH-Schlüssel muss eine private reguläre Datei mit Modus 0600/0400 sein.')
        if not os.access(key, os.R_OK): raise CommandError('SSH-Schlüssel ist nicht lesbar.')
        for program in ['borg'] + (['msmtp'] if config['mail']['enabled'] else []):
            if not Path(config['programs'][program]).is_file() or not os.access(config['programs'][program], os.X_OK): raise CommandError(f'Benutzerprogramm fehlt: {program}')
        result['can_check'] = True
        trust(policy, owner)
        if policy.stat().st_mode & 0o777 != 0o440: raise CommandError('Sudo-Regel muss Modus 0440 haben.')
        if not os.access(root / 'bin/macborg-snapshot', os.X_OK): raise CommandError('APFS-Gateway ist nicht ausführbar.')
        result['can_dry_run'] = True
        trust(root / 'acceptance.json', owner)
        acceptance = json.loads((root / 'acceptance.json').read_text())
        if (acceptance.get('schema_version') != 1 or acceptance.get('release_id') != receipt['release_id']
                or acceptance.get('config_digest') != digest): raise CommandError('Abnahme gehört nicht zur aktiven Version/Konfiguration.')
        for field, label in [('hardware_reviewed','Hardware-/Snapshot-Abnahme'),('restore_reviewed','Restore-Abnahme'),('legacy_reviewed','Prüfung der bisherigen Backup-Automatik')]:
            okay = acceptance.get(field) is True
            result['checks'].append({'id': field, 'label': label, 'passed': okay})
            if not okay: result['reasons'].append(label + ' steht aus.')
        result['can_backup'] = all(c['passed'] for c in result['checks']) and acceptance.get('backup_authorized') is True
        if not result['can_backup'] and not result['reasons']: result['reasons'].append('Manuelle Backupfreigabe steht aus.')
    except (OSError, ValueError, KeyError, TypeError, CommandError) as exc:
        result['reasons'].append(str(exc))
    return result

def require_runtime(config_path, mode):
    if Path(config_path).absolute() != INSTALL / 'config/host.json':
        raise CommandError('Operative Engine-Aufrufe benötigen die feste geschützte Installation. Für lokale Daten --validate oder Simulation verwenden.')
    report = inspect_installation(config_path)
    if Path(__file__).resolve().parents[3] != INSTALL / 'versions' / str(report.get('release_id')):
        raise CommandError('Operative Engine muss aus der aktiven unveränderlichen Version gestartet werden.')
    key = {'--check': 'can_check', '--dry-run': 'can_dry_run', '--once': 'can_backup', 'run': 'can_backup'}[mode]
    if not report[key]: raise CommandError('Nicht freigegeben: ' + '; '.join(report['reasons']))
    return report
