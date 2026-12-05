"""Conservative live supplement: bounded regular files, stable SHA256, no warning erasure."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath
from .system import CommandError

ERROR = re.compile(r'^(?P<path>.+): (?P<op>read|open|dir_open): \[Errno (?P<errno>[0-9]+)\]')

def candidate_paths(log, config, available, mounts):
    paths, unresolved = set(), []
    with Path(log).open(errors='replace') as lines:
        for line in lines:
            message, warning = line, False
            try:
                event = json.loads(line)
                if not isinstance(event, dict): continue
                message = event.get('message', '')
                warning = event.get('levelname') in ('WARNING', 'ERROR', 'CRITICAL')
            except ValueError:
                pass
            match = ERROR.match(message)
            if not match:
                if warning: unresolved.append(message)
                continue
            raw = match['path']
            if match['op'] not in ('read', 'open') or int(match['errno']) not in (60, 11) or '..' in PurePosixPath(raw).parts:
                unresolved.append(message); continue
            live = None
            for index, volume, _ in available:
                if index not in mounts: continue
                base = mounts[index]['base']
                normalized = raw.replace('/./', '/')
                prefix = base + ('/' + volume['archive_path'] if volume['archive_path'] else '')
                if normalized.startswith(prefix + '/'):
                    relative = normalized[len(prefix) + 1:]
                    # Restrict to configured sources, not merely the entire volume.
                    if any(source == '.' or relative == source or relative.startswith(source + '/') for source in volume['sources']):
                        mountpoint = '/' if volume['identity'] == 'system-data' else volume['mountpoint']
                        live = Path(mountpoint) / relative
                    break
            if live is None or not any(live.is_relative_to(Path(root)) and live != Path(root) for root in config['fallback']['allowed_roots']):
                unresolved.append(message); continue
            paths.add(live)
    return sorted(paths), unresolved

def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

def checksum(path, limit):
    # Strictly prohibit symlink traversal, including parent components.
    if path.resolve(strict=True) != path:
        raise ValueError('Symlink or noncanonical live path')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError('Not a regular bounded file')
        digest, total = hashlib.sha256(), 0
        while chunk := os.read(fd, 1024 * 1024):
            total += len(chunk)
            if total > limit: raise ValueError('File grew beyond limit')
            digest.update(chunk)
        if signature(before) != signature(os.fstat(fd)) or total != before.st_size:
            raise ValueError('File changed during hashing')
        return digest.hexdigest(), total, signature(before)
    finally:
        os.close(fd)

def supplement(connection, config, main_archive, log, available, mounts):
    result = {'state': 'warning', 'exit_code': 1, 'archive': None, 'candidates': 0, 'verified': 0,
              'unresolved': [], 'main_archive': main_archive}
    paths, unresolved = candidate_paths(log, config, available, mounts)
    result.update(candidates=len(paths), unresolved=unresolved)
    if not paths:
        result['unresolved'].append('Keine sicher nachsicherbaren Cloud-Lesefehler gefunden.')
        return result
    expected, total = {}, 0
    for path in paths:
        try:
            digest, size, info = checksum(path, config['fallback']['max_file_bytes'])
            if total + size > config['fallback']['max_total_bytes']:
                raise ValueError('Total size limit')
            total += size; expected[path] = (digest, size, info)
        except (OSError, ValueError) as exc:
            result['unresolved'].append(f'{path}: {exc}')
    if not expected: return result
    archive = main_archive + '-live'
    existing = connection.borg(['list', '--short', config['repository']['url']])
    if existing.returncode or main_archive not in existing.stdout.splitlines() or archive in existing.stdout.splitlines():
        result['unresolved'].append('Repositoryliste nicht lesbar, Hauptarchiv fehlt oder Ergänzungsarchiv bereits vorhanden.')
        result['exit_code'] = 2
        return result
    result['archive'] = archive
    created = connection.borg(['create', '--log-json', '--stats', '--compression', 'lz4', '--files-cache', 'disabled',
                               '--checkpoint-interval', '600', config['repository']['url'] + '::' + archive,
                               *['/./' + str(p).lstrip('/') for p in expected]], capture=False)
    if created.returncode:
        result['unresolved'].append('Ergänzungsarchiv nicht ohne Borg-Warnung erstellt.')
        result['exit_code'] = created.returncode if created.returncode > 0 else 128 - created.returncode
        return result
    for path, (digest, size, info) in expected.items():
        try:
            restored, restored_size = connection.digest(archive, str(path).lstrip('/'), size)
            current, current_size, current_info = checksum(path, config['fallback']['max_file_bytes'])
            if restored != digest or restored_size != size or current != digest or current_info != info or current_size != size:
                raise ValueError('SHA256/content identity changed')
            result['verified'] += 1
            print(f'VERIFIZIERT: {path}', file=connection.r.log, flush=True)
        except (OSError, ValueError, CommandError) as exc:
            result['unresolved'].append(f'{path}: {exc}')
    if result['verified'] == len(paths) and not result['unresolved']:
        result.update(state='verified', exit_code=0)
    return result
