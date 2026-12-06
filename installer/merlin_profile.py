"""Translate the existing JSON host profile into quoted constants for the Merlin shell core.
No runtime code generation, APFS changes or Blackpearl assumptions.
"""
import hashlib
import shlex
from pathlib import Path
from urllib.parse import urlparse

def render(config, profile, destination):
    if config['host'] != 'Merlin':
        raise ValueError('Phase 1 supports Merlin only; Blackpearl waits for Merlin acceptance')
    volumes = config['volumes']
    if len(volumes) != 2 or volumes[0]['mountpoint'] != '/System/Volumes/Data' or volumes[0]['archive_path'] != '' or volumes[1]['archive_path'] != volumes[1]['mountpoint'].lstrip('/') or volumes[1]['sources'] != ['.']:
        raise ValueError('Phase 1 retains the tested Merlin two-volume layout')
    if (config['backup']['compression'], config['backup']['checkpoint_interval']) != ('lz4', 600):
        raise ValueError('Phase 1 retains Merlin Borg parameters: lz4 / checkpoint 600')
    if config['docker']['mode'] not in ('auto', 'disabled') or len(config['docker']['dependency_order']) > 1:
        raise ValueError('Phase 1 retains the existing optional Docker/database ordering')
    if config['fallback']['allowed_roots'] != [config['home']+'/Documents'] or config['fallback']['max_file_bytes'] != 10*1024**3 or config['fallback']['max_total_bytes'] != 25*1024**3:
        raise ValueError('Phase 1 retains the original Merlin fallback scope and limits')
    if config['retry']['max_daily_attempts'] != 2:
        raise ValueError('Phase 1 retains one retry after a severe error')
    if config['backup']['files_cache'] != 'default':
        raise ValueError('Phase 1 retains the original Borg default file cache; use files_cache=default')
    if not config.get('config_backup',{}).get('enabled'):
        raise ValueError('Phase 1 requires configuration backup')
    if config['retry']['interval_seconds'] != config['schedule']['check_interval_seconds']:
        raise ValueError('Original retry runs at the next launchd check interval')
    root='/private/tmp/merlin-borg' # Keep original excludes and fallback paths stable.
    home=config['home']; user=config['user']; dest=Path(destination)
    values=dict(HOST=config['host'], BACKUP_USER=user, BORG=config['programs']['borg'],
        REPO=config['repository']['url'], SSH_KEY=config['ssh']['key_path'], SSH_TARGET=config['ssh']['alias'],
        SSH_HOST=urlparse(config['repository']['url']).hostname, SSH_SOCKET=home+'/.ssh/merlin-borg-master',
        KEYCHAIN_SERVICE=config['keychain_service'], BACKUP_LOCK='/private/var/run/com.chris.merlin-borg.running',
        SNAPSHOT_ROOT=root, DATA_VOLUME=volumes[0]['mountpoint'], EXTRA_VOLUME=volumes[1]['mountpoint'],
        LOG_DIR=config['log_dir'], EXPECTED_SOURCES=sum(len(v['sources']) for v in volumes), DOCKER=config['programs']['docker'],
        DOCKER_ENABLED=int(config['docker']['mode']!='disabled'), DOCKER_DATABASE=next(iter(config['docker']['dependency_order']),''),
        AGENT_STATE=config['state_dir']+'/original-agent', SCHEDULE_ENABLED=int(config['schedule']['enabled']),
        SCHEDULE_REQUIRE_OPEN_LID=int(config['schedule'].get('require_open_lid',False)),
        SCHEDULE_ALLOW_CLOSED_ON_AC=int(config['schedule'].get('allow_closed_lid_on_ac',False)),
        SCHEDULE_WAKE_SYSTEM=int(config['schedule'].get('wake_system',False)),
        SCHEDULE_MIN_BATTERY_PERCENT=config['schedule'].get('minimum_battery_percent',0),
        SCHEDULE_HOUR=config['schedule']['hour'], SCHEDULE_MINUTE=config['schedule']['minute'],
        CONFIG_BACKUP_DEST=home+'/.config/merlin-borg', LEGACY_BASE='/Library/Application Support/MerlinBorg',
        PYTHON='/opt/homebrew/bin/python3', GATEWAY='/Library/Application Support/MacBorgBackup/bin/macborg-snapshot',
        CONFIG_DIGEST=hashlib.sha256(Path(profile).read_bytes()).hexdigest(),
        FALLBACK_ENABLED=int(config['fallback']['enabled']), FALLBACK_LOCK=home+'/Library/Caches/merlin-borg-fallback.lock',
        DOCUMENTS=home+'/Documents', MAIL_ENABLED=int(config['mail']['enabled']),
        MAIL_SENDER=config['mail']['sender'], MAIL_RECIPIENT=config['mail']['recipient'],
        MAIL_ACCOUNT=config['mail']['account'], MSMTP=config['programs']['msmtp'])
    # Borg's SSH/PASSCOMMAND values use shell syntax. Keep those original-compatible identifiers.
    import re
    if not re.fullmatch(r'[a-z_][a-z0-9_-]*',user) or not re.fullmatch(r'[A-Za-z0-9_.-]+',config['keychain_service']) or ' ' in values['SSH_SOCKET']:
        raise ValueError('Unsupported original Merlin command identity/socket format')
    (dest/'core-profile.sh').write_text('# Generated at package build; root-owned after installation.\n'+''.join(f'{k}={shlex.quote(str(v))}\n' for k,v in values.items())+''.join(f'export MB_{key}={shlex.quote(str(values[value]))}\n' for key,value in [('MAIL_SENDER','MAIL_SENDER'),('MAIL_RECIPIENT','MAIL_RECIPIENT'),('MAIL_ACCOUNT','MAIL_ACCOUNT'),('MSMTP','MSMTP')]))
    (dest/'core-includes.txt').write_bytes((Path(profile).parent/'includes.txt').read_bytes())
    lines=[]
    for line in (Path(profile).parent/'excludes.txt').read_text().splitlines():
        if line.startswith('pp:'):
            path=line[3:]; base=root if path.startswith(volumes[1]['archive_path']+'/') or path==volumes[1]['archive_path'] else root+'/Data'
            line='pp:'+base.lstrip('/')+'/'+path
        lines.append(line)
    (dest/'core-excludes.txt').write_text('\n'.join(lines)+'\n')
