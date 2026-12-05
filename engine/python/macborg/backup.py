"""Stable archive roots and runtime exclusion translation for Borg 1.4."""
from pathlib import Path
from .config import read_rules
from .system import CommandError

def sources_and_excludes(available, mounts, rules):
    sources, excludes = [], []
    for i, volume, _ in available:
        if i not in mounts:
            continue
        base = mounts[i]['base']
        archive = volume['archive_path']
        for source in volume['sources']:
            suffix = '/'.join(x for x in (archive, '' if source == '.' else source) if x)
            path = base + '/./' + suffix
            if not Path(path).exists():
                raise CommandError(f'Missing snapshot source: {suffix}')
            # Refuse symlink traversal outside the snapshot mount.
            mount = Path(base) / archive
            if not Path(path).resolve().is_relative_to(mount.resolve()):
                raise CommandError('Source escapes snapshot mount')
            sources.append(path)
        for rule in rules:
            style, pattern = rule[:3], rule[3:]
            if pattern.startswith('**/'):
                excludes.append(rule)
            elif not archive or pattern == archive or pattern.startswith(archive + '/'):
                excludes.append(style + base.lstrip('/') + '/' + pattern)
    if not sources:
        raise CommandError('No snapshot sources')
    return sources, sorted(set(excludes))

def create(connection, config, available, mounts, config_path, workdir, archive, dry_run):
    sources, excludes = sources_and_excludes(available, mounts, read_rules(Path(config_path).parent / 'excludes.txt'))
    exclusion_file = Path(workdir) / 'excludes.runtime.txt'
    exclusion_file.write_text('\n'.join(excludes) + '\n')
    options = ['create', '--log-json', '--one-file-system', '--compression', config['backup']['compression'],
               '--checkpoint-interval', str(config['backup']['checkpoint_interval']),
               '--files-cache', 'disabled', '--exclude-from', str(exclusion_file)]
    options += ['--dry-run', '--list', '--filter=E'] if dry_run else ['--stats', '--progress', '--list', '--filter=E']
    result = connection.borg([*options, config['repository']['url'] + '::' + archive, *sources], capture=False)
    code = result.returncode if result.returncode >= 0 else 128 - result.returncode
    if not dry_run and code <= 1:
        info = connection.borg(['info', config['repository']['url'] + '::' + archive])
        if info.returncode:
            code = max(1, code)
    return code
