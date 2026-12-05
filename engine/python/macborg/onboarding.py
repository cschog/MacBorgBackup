"""Project-only profile editing and untrusted local repository hints. No network."""
import contextlib
import copy
import fcntl
import hashlib
import json
import os
import pwd
import re
import stat
import sys
import tempfile
from pathlib import Path
from .config import load, operational_issues, require

FILES = ('host.json', 'includes.txt', 'excludes.txt')
FIELDS = {'revision', 'repository_id', 'ssh_key_path', 'repository_confirmed',
          'repository_reference', 'guard_confirmed', 'guard_reference', 'server_volume_uuid'}

def regular(path, limit=1048576):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022, 'Owned regular file without other writers required')
        require(info.st_size <= limit, 'File too large')
        data = os.read(fd, limit + 1)
        require(len(data) <= limit, 'File too large')
        return data
    finally: os.close(fd)

def scope(project, path):
    # Foundation canonicalizes /private/tmp to /tmp on macOS. Permit only this
    # system alias; project/profile symlinks remain forbidden after expansion.
    def mac_path(value):
        value = Path(value).absolute()
        if sys.platform == 'darwin' and (value == Path('/tmp') or Path('/tmp') in value.parents):
            value = Path('/private/tmp') / value.relative_to('/tmp')
        return value
    project, path = mac_path(project), mac_path(path)
    require(os.getuid() != 0, 'Use the standard user, never root')
    require(project == project.resolve() and path == path.resolve(), f'Symlinks are not allowed: {project} -> {project.resolve()}, {path} -> {path.resolve()}')
    require(not str(project).startswith('/Library/') and project != Path('/'), 'Project directory required')
    require(path.name == 'host.json' and path.parent.parent == project / 'config', 'Only project host profiles may be edited')
    require((project/'engine/python/macborg-config.py').is_file(), 'Project engine missing')
    for folder in (project, project/'config', path.parent):
        info = folder.stat()
        require(info.st_uid == os.getuid() and not info.st_mode & 0o022, 'Profile directories must belong to this user and reject other writers')
    for name in FILES:
        require((path.parent/name).resolve() == path.parent/name, 'Symlinked profile rules rejected')
        regular(path.parent/name)
    config = load(path)
    require(config['host'] == path.parent.name, 'Profile directory and host disagree')
    return path, config

@contextlib.contextmanager
def locked(project, path):
    path, _ = scope(project, path)
    fd = os.open(path.parent/'.profile.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, 'Unsafe profile lock')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield scope(project, path)
    finally: os.close(fd)

def revision(path):
    digest = hashlib.sha256()
    for name in FILES:
        value = regular(path.parent/name)
        digest.update(name.encode()+b'\0'+str(len(value)).encode()+b'\0'+value)
    return digest.hexdigest()

def report(path, config):
    evidence = config.get('verification', {})
    return {'schema_version': 1, 'ok': True, 'host': config['host'], 'revision': revision(path),
            'repository_url': config['repository']['url'], 'repository_id': config['repository']['id'] or '',
            'ssh_key_path': config['ssh']['key_path'] or '',
            'repository_confirmed': evidence.get('repository_confirmed', False),
            'repository_reference': evidence.get('repository_reference', ''),
            'guard_confirmed': evidence.get('guard_confirmed', False),
            'guard_reference': evidence.get('guard_reference', ''),
            'server_volume_uuid': evidence.get('server_volume_uuid', ''),
            'issues': operational_issues(config), 'hints': [],
            'note': 'Nur Projektprofil. Unabhängige Nachweise und spätere Abnahme bleiben erforderlich.'}

def read(project, path):
    with locked(project, path) as (path, config): return report(path, config)

def save(project, path, values):
    require(type(values) is dict and set(values) == FIELDS, 'Unknown or missing edit fields')
    for field in FIELDS - {'repository_confirmed', 'guard_confirmed'}:
        require(type(values[field]) is str and len(values[field]) <= 1024 and not any(ord(c)<32 or ord(c)==127 for c in values[field]), 'Invalid text field')
    for field in ('repository_confirmed','guard_confirmed'): require(type(values[field]) is bool, 'Confirmation must be boolean')
    for field in ('repository_reference','guard_reference'):
        require(not re.search(r'PRIVATE KEY|password\s*[:=]|passphrase\s*[:=]', values[field], re.I), 'Store references, never secrets')
    with locked(project, path) as (path, config):
        before = revision(path)
        require(values['revision'] == before, 'Profil wurde inzwischen geändert. Neu laden und Änderungen erneut prüfen.')
        candidate = copy.deepcopy(config)
        candidate['repository']['id'] = values['repository_id'].strip() or None
        candidate['ssh']['key_path'] = values['ssh_key_path'].strip() or None
        evidence = {k: values[k].strip() if type(values[k]) is str else values[k] for k in FIELDS - {'revision','repository_id','ssh_key_path'}}
        candidate['verification'] = evidence
        candidate['repository']['guard_verified'] = evidence['repository_confirmed'] and evidence['guard_confirmed']
        # Validate the entire candidate and unchanged rules before the single atomic commit.
        with tempfile.TemporaryDirectory(prefix='macborg-profile-') as tmp:
            test = Path(tmp)/'host.json'
            test.write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n')
            for name in FILES[1:]: (Path(tmp)/name).write_bytes(regular(path.parent/name))
            load(test)
            payload = test.read_bytes()
        require(revision(path) == before, 'Profile changed during validation')
        fd, temporary = tempfile.mkstemp(prefix='.host-', dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(payload); stream.flush(); os.fsync(stream.fileno())
            os.replace(temporary, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try: os.fsync(directory)
            finally: os.close(directory)
        finally:
            if os.path.exists(temporary): os.unlink(temporary)
        return report(path, candidate)

def discover(project, path):
    with locked(project, path) as (path, config):
        result = report(path, config)
        user = pwd.getpwuid(os.getuid())
        if config['user'] != user.pw_name or Path(config['home']) != Path(user.pw_dir):
            result['note'] = 'Dieses Profil gehört einem anderen Benutzer. Keine fremden Zugänge durchsucht.'
            return result
        security = Path(user.pw_dir)/'.config/borg/security'
        if security.is_dir() and security.resolve() == security:
            for entry in sorted(security.iterdir())[:256]:
                if not re.fullmatch('[a-f0-9]{64}', entry.name) or entry.is_symlink(): continue
                try:
                    location = regular(entry/'location',4096).decode().strip()
                    if location == config['repository']['url']:
                        result['hints'].append({'value': entry.name, 'source': str(entry/'location')})
                except (OSError,ValueError,UnicodeError): continue
        result['note'] = 'Lokale Borg-Historie ist kein unabhängiger Repository-Nachweis. Private Schlüssel werden nicht gelesen.'
        return result
