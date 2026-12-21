"""Offline package selection and explicit standard-user commissioning commands."""
import fcntl
import json
import os
import pwd
import re
import subprocess
import sys
from pathlib import Path
from .config import load,operational_issues
from .deployment import INSTALL,sha256,inspect_installation
from .legacy import inventory,ensure_quiet
from .status import private_directory,atomic_json,now
from .system import Runner,CommandError


def package_for(project,config_path):
    project=Path(project).resolve();config_path=Path(config_path).resolve()
    config=load(config_path)
    if config_path!=project/'config'/config['host']/'host.json':raise ValueError('Project host profile required')
    descriptor=project/'releases'/('MacBorgBackup-'+config['host']+'-manual.json')
    if descriptor.is_symlink():raise ValueError('Descriptor symlink rejected')
    value=json.loads(descriptor.read_text())
    if value.get('schema_version')!=1 or value.get('host')!=config['host']:raise ValueError('Invalid manual package descriptor')
    release=value.get('release_id','')
    if not isinstance(release,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}',release):raise ValueError('Invalid release ID')
    name=value.get('package','')
    if name!=f'MacBorgBackup-{config["host"]}-{release}.pkg':raise ValueError('Invalid package name')
    package=descriptor.parent/name
    if package.is_symlink() or package.resolve().parent!=descriptor.parent:raise ValueError('Package escapes release directory')
    review=json.loads(package.with_suffix('.review.json').read_text())
    if review.get('operational_ready') is not True:raise ValueError('Package has open operational parameters')
    if review.get('release_id')!=release or review.get('sha256')!=value.get('sha256') or sha256(package)!=value.get('sha256'):raise ValueError('Package SHA256 mismatch')
    expected={n:sha256(config_path.parent/n) for n in ('host.json','includes.txt','excludes.txt')}
    if value.get('profile_files')!=expected:raise ValueError('Profile changed after package build; rebuild required')
    command=descriptor.parent/('Start-'+config['host']+'-Manual.command')
    if command.is_symlink() or sha256(command)!=value.get('launcher_sha256'):raise ValueError('Manual launcher changed')
    return config,value,package,command


def report(project,config_path):
    result={'schema_version':1,'can_start':False,'issues':[],'package':None,'release_id':None,'launch_path':None,'checked_at':now(),'host':Path(config_path).parent.name,'app_version':__import__('macborg',fromlist=['__version__']).__version__,'engine_version':None,'sha256':None,'profile_match':False,'operational_ready':False}
    try:
        config,value,package,command=package_for(project,config_path)
        review=json.loads(package.with_suffix('.review.json').read_text())
        result.update(sha256=sha256(package),profile_match=True,operational_ready=True,
                      app_version=review.get('app_version',value['release_id'].split('-')[0]),
                      engine_version=review.get('engine_version'))
        issues=operational_issues(config)
        if os.getuid()==0 or pwd.getpwuid(os.getuid()).pw_name!=config['user'] or str(Path.home())!=config['home']:issues.append('Dieses Profil gehört zu einem anderen Benutzer.')
        computer=subprocess.run(['/usr/sbin/scutil','--get','ComputerName'],capture_output=True,text=True,timeout=10)
        if computer.returncode or computer.stdout.strip()!=config['host']:issues.append('Dieses Profil gehört zu einem anderen Rechner.')
        result.update(can_start=not issues,issues=issues,package=package.name,release_id=value['release_id'],launch_path=str(command))
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:result['issues'].append(str(exc))
    try:
        import uuid
        directory=private_directory(Path(project)/'app/Logs')
        atomic_json(directory/('package-'+uuid.uuid4().hex+'.json'),result)
    except (OSError,CommandError) as exc:
        result['can_start']=False
        result['issues'].append('Prüfergebnis konnte nicht protokolliert werden: '+str(exc))
    return result


def confirm(message,word,input_fn=input):
    print('\n'+message)
    if input_fn('Zum Fortfahren '+word+' eingeben (sonst Abbruch): ').strip()!=word:raise CommandError('Abgebrochen',130)


def run_command(args):
    result=subprocess.run([str(x) for x in args])
    if result.returncode == 1 and str(args[-1]) in ('--once','--dry-run'):
        raise CommandError('Lauf mit Warnungen beendet (Code 1). Ergebnis und Protokollpfade siehe oben. Keine Freigabe; Automatik bleibt unverändert.',1)
    if result.returncode:raise CommandError('Schritt fehlgeschlagen: '+str(args[-1]),result.returncode)


def pause_legacy(config,runner= None,run=run_command):
    runner=runner or Runner();before=inventory(config,runner)
    if before['locks'] or any(s['running'] for s in before['services']):raise CommandError('Bisherige Sicherung läuft oder Sperre vorhanden. Später erneut versuchen.')
    state=private_directory(config['state_dir']);record=state/'legacy-before-commissioning.json'
    # Keep the first snapshot; a restart must not overwrite the rollback information.
    if not record.exists():atomic_json(record,{'schema_version':1,'at':now(),'host':config['host'],**before})
    for service in before['services']:
        prefix=['/usr/bin/sudo'] if service['domain']=='system' else []
        if not service['disabled']:run([*prefix,'/bin/launchctl','disable',service['target']])
        current=inventory(config,runner)
        found=next(s for s in current['services'] if s['target']==service['target'])
        if current['locks'] or found['running']:raise CommandError('Bisheriger Lauf ist inzwischen gestartet; nicht entladen. Nach seinem Ende wiederholen.')
        if found['loaded']:run([*prefix,'/bin/launchctl','bootout',service['target']])
    ensure_quiet(config,runner)
    print('Bisherige Dienste pausiert. Ausgangszustand: '+str(record))


def interactive(project,host,input_fn=input,run=run_command):
    project=Path(project).resolve();path=project/'config'/host/'host.json'
    readiness=report(project,path)
    if not readiness['can_start']:raise CommandError('; '.join(readiness['issues']))
    config,value,package,_=package_for(project,path)
    state=private_directory(config['state_dir'])
    fd=os.open(state/'commissioning.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        import stat
        info=os.fstat(fd)
        if info.st_uid!=os.getuid() or not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise CommandError('Unsafe commissioning lock')
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise CommandError('Eine Inbetriebnahme läuft bereits') from None
        print('MacBorgBackup – Installation auf '+host)
        print('Paket: '+package.name+'\nSHA256: '+value['sha256'])
        active=inspect_installation(path)
        if not (active['integrity'] and active['release_id']==value['release_id']):
            print('Geprüftes Paket installieren und aktivieren. Administratorpasswort wird bei Bedarf im Terminal abgefragt.')
            package_for(project,path)
            run(['/usr/bin/sudo','/usr/sbin/installer','-pkg',package,'-target','/'])
            protected=INSTALL/'versions'/value['release_id']/'installer/macborg-activate.sh'
            run(['/usr/bin/sudo','/bin/bash',protected,'activate'])
        else:
            print('Die gewählte Version ist bereits installiert und aktiviert.')
        print('Installation abgeschlossen. In der GUI „Einrichtung prüfen“ wählen; Verbindungstest und Snapshot-Test dort separat starten.')
        print('Backup-Freigabe bleibt eine getrennte manuelle Abnahme. Es wurde kein Backup gestartet und keine Automatik geändert.')
    finally:os.close(fd)


def install_gui(project,host,run=subprocess.run):
    """Install and activate the reviewed package with one native admin dialog."""
    import shlex
    project=Path(project).resolve();path=project/'config'/host/'host.json'
    readiness=report(project,path)
    if not readiness['can_start']:raise CommandError('; '.join(readiness['issues']))
    config,value,package,_=package_for(project,path)
    state=private_directory(config['state_dir'])
    fd=os.open(state/'commissioning.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        import stat
        info=os.fstat(fd)
        if info.st_uid!=os.getuid() or not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise CommandError('Unsafe commissioning lock')
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise CommandError('Eine Inbetriebnahme läuft bereits') from None
        active=inspect_installation(path)
        if active['integrity'] and active.get('release_id')==value['release_id']:
            return 'Die gewählte Version ist bereits installiert und aktiviert.'
        ensure_quiet(config,Runner())
        package_for(project,path)
        protected=INSTALL/'versions'/value['release_id']/'installer/macborg-activate.sh'
        # The privileged installer cannot reliably read a package in Documents
        # under macOS privacy controls. Stage the reviewed bytes outside it.
        import tempfile
        import shutil
        with tempfile.TemporaryDirectory(prefix='macborg-install-', dir='/private/tmp') as staging:
            staged=Path(staging)/package.name
            shutil.copyfile(package,staged)
            staged.chmod(0o600)
            if sha256(staged)!=value['sha256']:
                raise CommandError('Staged package SHA256 mismatch')
            command=shlex.join(['/usr/sbin/installer','-pkg',str(staged),'-target','/'])+' && '+shlex.join(['/bin/bash',str(protected),'activate'])
            script='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges\nend run'
            result=run(['/usr/bin/osascript','-e',script,command],capture_output=True,text=True)
        if result.returncode:raise CommandError('Installation fehlgeschlagen: '+(result.stderr or '').strip(),result.returncode)
        return 'Paket installiert und aktiviert. Snapshot-Test und persönliche Abnahme sind für diese Version erforderlich. Automatik nicht registriert; kein Backup gestartet.'
    finally:os.close(fd)
