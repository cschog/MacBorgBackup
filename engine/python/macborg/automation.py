"""Offline automation report and explicit per-user launchd management."""
import json
import os
import plistlib
import pwd
import subprocess
from datetime import datetime
from pathlib import Path
from .config import load
from .deployment import INSTALL, inspect_installation, require_runtime
from .scheduler import UTC, blank, decide, load_journal, read_control
from .status import atomic_json, lock, private_directory
from .system import CommandError

LABEL='de.macborgbackup.scheduler'

def agent_arguments():
    return ['/opt/homebrew/bin/python3','-I',str(INSTALL/'engine/python/macborg-wake-dispatch.py')]

def launch_agent(config):
    # Original Merlin launchd cadence. No replacement event watcher is required.
    return {'Label':LABEL, 'ProgramArguments':agent_arguments(), 'RunAtLoad':True,
            'AssociatedBundleIdentifiers':['de.macborgbackup.preview'],
            'StartCalendarInterval':{'Hour':config['schedule']['hour'],'Minute':config['schedule']['minute']},
            'StartInterval':config['schedule']['check_interval_seconds'],
            'StandardOutPath':str(Path(config['log_dir'])/'scheduler-events.log'),
            'StandardErrorPath':str(Path(config['log_dir'])/'scheduler-events.log')}

def report(profile_path, *, now=None, scenario=None, deployment=None):
    config=load(profile_path); now=now or datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('Explicit timezone required')
    installed=deployment if deployment is not None else inspect_installation(profile_path)
    actual_path=INSTALL/'config/host.json'
    if installed.get('active_host')==config['host'] and installed.get('integrity'):
        config=load(actual_path)
    state_error=None
    try:
        journal=load_journal(Path(config['state_dir'])/'scheduler.json',config)
        control=read_control(config['state_dir'])
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        state_error=str(exc);journal=blank(config);control=None
    conditions={'console_active':True,'portable':True,'lid_open':True}
    if scenario is not None:
        # Read-only simulation: never modify a real journal or control file.
        journal=blank(config);control=None;config=json.loads(json.dumps(config));config['schedule']['enabled']=True
        from zoneinfo import ZoneInfo
        zone=ZoneInfo(config['schedule'].get('timezone','Europe/Berlin'))
        local=now.astimezone(zone).replace(hour=8,minute=5,second=0,microsecond=0);now=local.astimezone(UTC)
        if scenario=='before-time':now=local.replace(hour=7,minute=45).astimezone(UTC)
        if scenario=='closed':conditions['lid_open']=False
        if scenario=='successful':journal['last_success_at']=now.isoformat()
        if scenario=='paused':control={'schema_version':1,'paused':True}
    decision=decide(config,journal,now,conditions,control)
    if config['host']=='Merlin' and scenario is None:
        from .merlin_schedule import decision as shell_decision
        decision=shell_decision(config,now,control)

    if state_error is not None and scenario is None:decision.update(due=False,code='state-error',reason=state_error)
    can_manage=state_error is None and installed.get('can_backup') is True and config['schedule']['enabled'] and scenario is None
    schedule_reasons=[] if config['schedule']['enabled'] else ['Zeitplan im installierten Profil deaktiviert; Paket mit aktiviertem Zeitplan installieren.']
    registration=Path(config['home'])/'Library/LaunchAgents'/f'{LABEL}.plist'
    last_error=None
    error_path=Path(config['state_dir'])/'scheduler-error.json'
    try:
        if error_path.is_file() and not error_path.is_symlink():
            value=json.loads(error_path.read_text())
            if value.get('schema_version')==1 and isinstance(value.get('error'),str):
                from .scheduler import instant
                previous=(journal['last_decision'] or {}).get('checked_at')
                if previous is None or instant(value['at'])>instant(previous):last_error=value['error']
    except (OSError,ValueError,RuntimeError,KeyError,TypeError):pass
    registered=False
    try:
        if registration.is_file() and not registration.is_symlink():
            definition=plistlib.loads(registration.read_bytes())
            registered=definition.get('Label')==LABEL and definition.get('ProgramArguments')==agent_arguments()
    except (OSError,ValueError,plistlib.InvalidFileException):pass
    return {'schema_version':1,'host':config['host'],'simulation':scenario is not None,
            'enabled':config['schedule']['enabled'],'timezone':config['schedule'].get('timezone','Europe/Berlin'),
            'hour':config['schedule']['hour'],'minute':config['schedule']['minute'],
            'interval_seconds':config['schedule']['check_interval_seconds'],
            'max_daily_attempts':config['retry']['max_daily_attempts'],
            'paused':bool(control and control['paused']),'registered':registered,
            'can_manage':can_manage,'can_pause':installed.get('can_check') is True and scenario is None,'reasons':schedule_reasons+installed.get('profile_issues',[])+installed.get('reasons',[])+([state_error] if state_error else []),
            'decision':decision,'journal_decision':journal['last_decision'],
            'conditions_assumed':True,
            'wake':__import__('macborg.wake_schedule',fromlist=['describe']).describe(config),
            'last_error':last_error,'note':('Merlin: täglich geplanter Wecktermin; geschlossen nur am Netzteil. ' if config['schedule'].get('wake_system',False) else '')+(f"Akku bei offenem Deckel: mindestens {config['schedule']['minimum_battery_percent']} %. " if config['schedule'].get('minimum_battery_percent',0) else '')+'Original-Tagesmarker und ein Retry; Vorschau ohne Hardware-/Netzprüfung.'}

def manage(config_path, action, *, runner=None, readiness=None, home=None):
    if action not in ('register','unregister','pause','resume'):raise CommandError('Unknown automation action')
    config=load(config_path)
    if os.geteuid()==0 or pwd.getpwuid(os.getuid()).pw_name!=config['user'] or str(Path.home())!=config['home']:
        raise CommandError('Configured standard user required')
    # Operational management is available only through the protected immutable engine.
    available=readiness if readiness is not None else require_runtime(config_path,'--once' if action in ('register','resume') else '--check')
    if action in ('register','resume') and (not available.get('can_backup') or not config['schedule']['enabled']):
        raise CommandError('Automatic backup is not authorized/enabled')
    state=private_directory(config['state_dir']);private_directory(config['log_dir'])
    agents=Path(home or config['home'])/'Library/LaunchAgents'
    path=agents/(LABEL+'.plist')
    run=runner or (lambda args:subprocess.run(args,capture_output=True,timeout=30).returncode)
    from .wake_schedule import configure
    if action in ('pause','resume'):
        if action=='resume':configure(config,available,True)
        # Separate control lock permits pause while a backup holds the engine lock.
        controls=private_directory(state/'controls')
        with lock(controls):atomic_json(state/'automation-control.json',{'schema_version':1,'paused':action=='pause'})
        if action=='pause':
            try:configure(config,available,False)
            except CommandError as exc:raise CommandError('Backups sind pausiert. '+str(exc))
        return {'state':'paused' if action=='pause' else 'resumed','active_backup':'not interrupted'}
    with lock(state):
        if path.is_symlink():raise CommandError('LaunchAgent symlink rejected')
        if path.exists():
            existing=plistlib.loads(path.read_bytes())
            if existing.get('Label')!=LABEL or existing.get('ProgramArguments')!=agent_arguments():
                raise CommandError('Existing unmanaged agent will not be overwritten')
        if action=='unregister':
            configure(config,available,False)
            if path.exists():
                result=run(['/bin/launchctl','bootout',f'gui/{os.getuid()}/{LABEL}'])
                if result:raise CommandError('Could not unload own agent; file retained')
                path.unlink()
            return {'state':'unregistered'}
        if not (read_control(config['state_dir']) or {}).get('paused',False):configure(config,available,True)
        if path.exists():
            # Idempotent registration: do not terminate/reload a potentially active watcher.
            if plistlib.loads(path.read_bytes())==launch_agent(config):
                if run(['/bin/launchctl','print',f'gui/{os.getuid()}/{LABEL}'])==0:
                    if run(['/bin/launchctl','kickstart',f'gui/{os.getuid()}/{LABEL}']):raise CommandError('Agent kickstart failed; definition retained')
                    return {'state':'registered','changed':False}
                if run(['/bin/launchctl','bootstrap',f'gui/{os.getuid()}',str(path)]):raise CommandError('Agent bootstrap failed; existing definition retained')
                return {'state':'registered','changed':False}
            raise CommandError('Changed agent definition requires explicit unregister first')
        agents.mkdir(parents=True,exist_ok=True)
        if agents.is_symlink() or agents.stat().st_uid!=os.getuid() or agents.stat().st_mode&0o022:
            raise CommandError('Unsafe user LaunchAgents directory')
        import tempfile
        fd,temp=tempfile.mkstemp(prefix='.macborg-',dir=agents)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(plistlib.dumps(launch_agent(config)))
            os.chmod(temp,0o600);os.replace(temp,path)
        finally:
            if os.path.exists(temp):os.unlink(temp)
        result=run(['/bin/launchctl','bootstrap',f'gui/{os.getuid()}',str(path)])
        if result:
            path.unlink();raise CommandError('Agent bootstrap failed; new definition removed')
        return {'state':'registered','changed':True}
