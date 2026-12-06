"""Strict schema validation, including offline profiles with explicit open values."""
import json
import re
from pathlib import Path, PurePosixPath

class ConfigError(ValueError):
    pass

def require(ok, message):
    if not ok:
        raise ConfigError(message)

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'Duplicate JSON key: {key}')
        result[key] = value
    return result

def validate(value, schema, location='$'):
    if 'enum' in schema:
        require(value in schema['enum'] and not (isinstance(value, bool) and schema.get('type') == 'integer'), f'{location}: unsupported value')
    types = schema.get('type', [])
    types = [types] if isinstance(types, str) else types
    checks = {'object': lambda: type(value) is dict, 'array': lambda: type(value) is list,
              'string': lambda: type(value) is str, 'integer': lambda: type(value) is int,
              'boolean': lambda: type(value) is bool, 'null': lambda: value is None}
    require(any(checks[t]() for t in types), f'{location}: wrong type')
    if value is None:
        return
    if isinstance(value, dict):
        props = schema['properties']
        require(set(value) <= set(props), f'{location}: unknown keys {set(value) - set(props)}')
        require(set(schema['required']) <= set(value), f'{location}: missing keys {set(schema["required"]) - set(value)}')
        for key, item in value.items():
            validate(item, props[key], f'{location}.{key}')
    elif isinstance(value, list):
        require(len(value) >= schema.get('minItems', 0), f'{location}: too few items')
        for i, item in enumerate(value):
            validate(item, schema['items'], f'{location}[{i}]')
    elif isinstance(value, str):
        require(not any(ord(c) < 32 or ord(c) == 127 for c in value), f'{location}: control character')
        if 'pattern' in schema:
            require(re.fullmatch(schema['pattern'], value) is not None, f'{location}: invalid format')
    elif type(value) is int:
        require(schema.get('minimum', value) <= value <= schema.get('maximum', value), f'{location}: out of range')

def absolute(path):
    return isinstance(path, str) and path.startswith('/') and '..' not in PurePosixPath(path).parts and '//' not in path and '/./' not in path

def load(path):
    path = Path(path).absolute()
    schema = json.loads((Path(__file__).resolve().parents[3] / 'config/schema.json').read_text())
    config = json.loads(path.read_text(), object_pairs_hook=unique_object)
    validate(config, schema)
    require(absolute(config['home']), 'home: absolute path required')
    for name in ('state_dir', 'log_dir'):
        require(absolute(config[name]), f'{name}: absolute path required')
    for name in ('borg', 'docker', 'msmtp'):
        require(absolute(config['programs'][name]), f'programs.{name}: absolute path required')
    require(config['repository']['url'].startswith('ssh://') and '::' not in config['repository']['url'], 'SSH repository URL required')
    require(config['ssh']['key_path'] is None or absolute(config['ssh']['key_path']), 'key_path invalid')
    ids, mounts, archives = set(), set(), set()
    for v in config['volumes']:
        require(v['id'] not in ids and v['mountpoint'] not in mounts and v['archive_path'] not in archives, 'duplicate volume mapping')
        ids.add(v['id']); mounts.add(v['mountpoint']); archives.add(v['archive_path'])
        require(absolute(v['mountpoint']), 'volume mountpoint invalid')
        archive = v['archive_path']
        require(not archive.startswith('/') and '..' not in PurePosixPath(archive).parts and (not archive or str(PurePosixPath(archive)) == archive), 'archive_path invalid')
        require(v['snapshot_required'], 'Snapshots are required for every volume')
        require(v['identity'] == 'system-data' and v['mountpoint'] == '/System/Volumes/Data' or v['identity'] == 'uuid' and v['uuid'] is not None, 'stable volume identity required')
        for source in v['sources']:
            require(not source.startswith('/') and '..' not in PurePosixPath(source).parts and (source == '.' or str(PurePosixPath(source)) == source), 'source must be canonical relative path')
    for entry in config['docker']['dependency_order']:
        require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', entry) is not None, 'invalid container name')
    for root in config['fallback']['allowed_roots']:
        require(absolute(root), 'fallback root invalid')
    if config['mail']['enabled']:
        require(isinstance(config['mail']['account'], str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', config['mail']['account']) is not None, 'mail.account invalid')
        for field in ('sender', 'recipient'):
            require(isinstance(config['mail'][field], str) and re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+', config['mail'][field]) is not None, f'mail.{field} invalid')
    if config['fallback']['enabled']:
        require(bool(config['fallback']['allowed_roots']), 'fallback requires allowed roots')
    if 'timezone' in config['schedule'] or config['schedule']['enabled']:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        require('timezone' in config['schedule'], 'Enabled automation requires an explicit timezone')
        try: ZoneInfo(config['schedule']['timezone'])
        except (ValueError, ZoneInfoNotFoundError): raise ConfigError('Unknown schedule timezone') from None
    require(not config['schedule'].get('allow_closed_lid_on_ac',False) or config['schedule'].get('require_open_lid',False), 'Closed-lid AC exception requires lid checking')
    require(not config['schedule'].get('minimum_battery_percent',0) or config['schedule'].get('require_open_lid',False), 'Battery threshold requires lid checking')
    # Includes are a second, human-readable declaration; disagreement is an error.
    includes = read_rules(path.parent / 'includes.txt')
    expected = [str(PurePosixPath(v['mountpoint']) / s) for v in config['volumes'] for s in v['sources']]
    # The internal APFS Data volume is exposed through macOS firmlinks.
    expected = [p.removeprefix('/System/Volumes/Data') or '/' if p.startswith('/System/Volumes/Data/') else p for p in expected]
    require(sorted(includes) == sorted(expected) and len(includes) == len(set(includes)), 'includes.txt disagrees with volumes.sources')
    for rule in read_rules(path.parent / 'excludes.txt'):
        require(rule.startswith(('pp:', 'sh:')) and len(rule) > 3, 'only explicit pp: and sh: exclusion patterns supported')
    for entry in config.get('legacy', {}).get('lock_paths', []):
        require(absolute(entry), 'Legacy lock path must be absolute')
    if 'legacy' in config:
        targets=[(s['domain'],s['label']) for s in config['legacy']['services']]
        require(len(targets)==len(set(targets)), 'Duplicate legacy service')
        require(all(s['label']!='de.macborgbackup.scheduler' for s in config['legacy']['services']), 'Own scheduler cannot be a legacy service')
    if 'commissioning' in config:
        member=config['commissioning']['restore_member']
        require(bool(member) and not member.startswith('/') and str(PurePosixPath(member))==member and '..' not in PurePosixPath(member).parts and ':' not in member, 'Invalid restore member')
        require(absolute(config['commissioning']['restore_reference']), 'Invalid restore reference')
    if 'verification' in config:
        evidence = config['verification']
        for field in ('repository_reference', 'guard_reference'):
            require(len(evidence[field]) <= 1024, 'Evidence reference too long')
            require(not re.search(r'PRIVATE KEY|password\s*[:=]|passphrase\s*[:=]', evidence[field], re.I), 'Evidence must not contain secrets')
        if evidence['repository_confirmed']:
            require(config['repository']['id'] is not None and bool(evidence['repository_reference'].strip()), 'Independent repository reference required')
        if evidence['guard_confirmed']:
            require(evidence['repository_confirmed'] and bool(evidence['guard_reference'].strip()) and bool(evidence['server_volume_uuid']), 'Independent guard reference and volume UUID required')
        require(config['repository']['guard_verified'] == (evidence['repository_confirmed'] and evidence['guard_confirmed']), 'Guard flags disagree with evidence')
    return config

def read_rules(path):
    return [line for line in Path(path).read_text().splitlines() if line and not line.startswith('#')]

def operational_issues(config):
    issues = []
    if config['repository']['id'] is None: issues.append('Repository-ID muss unabhängig geprüft und ergänzt werden.')
    if config['ssh']['key_path'] is None: issues.append('Pfad des bestehenden SSH-Schlüssels fehlt.')
    if not config['repository']['guard_verified']: issues.append('Unabhängiger Guard-Nachweis fehlt.')
    return issues

def operational(config):
    issues = operational_issues(config)
    require(not issues, 'Open configuration: ' + '; '.join(issues))
