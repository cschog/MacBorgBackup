"""Linux remote verification, dry-run and explicitly confirmed manual Home backup.

No prune, automatic scheduling, retention or root access. Borg receives the
passphrase via a fresh FD, never as plaintext argument/environment value.
"""
import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .linux_paths import RELEASE_ID, default_profile
from .linux_live import default_state
from .linux_secret import SECRET_RELATIVE_DIR, validate as validate_secret
from .result import evaluate
from .linux_diagnostics import scan_log
from .linux_onedrive import prepare_managed_snapshot, extra_excludes, digest_file
from .restore import verify
from .linux_inventory import collect
from .status import atomic_json, lock, now, private_directory
from .system import CommandError, Result

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROFILE = default_profile()


def secure_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f'Unsichere lokale Datei: {path.name}')
    return path


def load_profile(path=DEFAULT_PROFILE, *, expected_home=None):
    path = secure_file(Path(path))
    data = json.loads(path.read_text())
    if set(data) != {'schema_version','host','home','repository','ssh','excludes','guard_uuid','production_authorized'}:
        raise ValueError('Unbekannte oder fehlende Profilfelder')
    if data['schema_version'] != 1 or data['host'] != 'Frodo' or data['production_authorized'] is not False:
        raise ValueError('Nur das ungeprüfte Frodo-Testprofil ist zugelassen.')
    home = Path(data['home'])
    if home != (expected_home or Path.home()).resolve(strict=True) or not home.is_dir():
        raise ValueError('Das Profil muss zum aktuellen Benutzerverzeichnis gehören.')
    repo = data['repository']
    if set(repo) != {'url','id','encryption'} or not re.fullmatch(r'[a-f0-9]{64}', repo['id']) or repo['encryption'] != 'repokey-blake2':
        raise ValueError('Repository-ID oder Verschlüsselung ungültig.')
    url = urlsplit(repo['url'])
    if (url.scheme != 'ssh' or url.username != 'borg-frodo' or url.password or url.port is not None
            or not url.hostname or not re.fullmatch(r'[a-zA-Z0-9.-]+', url.hostname)
            or url.path != '/srv/backup10/borg-frodo' or url.query or url.fragment):
        raise ValueError('Nur das separate Frodo-Repository ist zugelassen.')
    if not re.fullmatch(r'[a-f0-9-]{36}', data['guard_uuid']):
        raise ValueError('Guard-UUID fehlt.')
    ssh = data['ssh']
    if set(ssh) != {'key_path','host_fingerprint'} or not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', ssh['host_fingerprint']):
        raise ValueError('SSH-Fingerabdruck fehlt.')
    key = Path(ssh['key_path'])
    if key != home / '.ssh/id_ed25519_borg_legolas':
        raise ValueError('Nur der dedizierte Frodo-Backup-Schlüssel ist erlaubt.')
    secure_file(key)
    known = secure_file(path.parent / 'known_hosts')
    fields = known.read_text().split()
    if len(fields) != 3 or fields[:2] != [url.hostname, 'ssh-ed25519']:
        raise ValueError('Dedizierte SSH-Hostkey-Datei stimmt nicht mit dem Ziel überein.')
    actual = 'SHA256:' + base64.b64encode(hashlib.sha256(base64.b64decode(fields[2], validate=True)).digest()).decode().rstrip('=')
    if actual != ssh['host_fingerprint']:
        raise ValueError('SSH-Hostkey-Fingerabdruck stimmt nicht überein.')
    if not isinstance(data['excludes'], list) or not data['excludes']:
        raise ValueError('Ausschlussliste fehlt.')
    for value in data['excludes']:
        if not isinstance(value, str) or not value or value.startswith('/') or '..' in Path(value).parts or str(Path(value)) != value or any(ord(c)<32 for c in value) or value=='.':
            raise ValueError('Ausschlüsse müssen relative kanonische Home-Pfade sein.')
    for required in ('.ssh/id_ed25519_borg_legolas', '.config/macborgbackup-linux/recovery', '.local/state/macborgbackup-linux'):
        if required not in data['excludes']:
            raise ValueError('Pflichtausschluss fehlt: ' + required)
    return data


def ssh_environment(profile, profile_path):
    env = {'PATH':'/usr/bin:/bin', 'LC_ALL':'C', 'HOME':profile['home'], 'BORG_EXIT_CODES':'legacy'}
    if os.environ.get('SSH_AUTH_SOCK'):
        env['SSH_AUTH_SOCK'] = os.environ['SSH_AUTH_SOCK']
    known = str(Path(profile_path).resolve().parent / 'known_hosts')
    args = ['/usr/bin/ssh', '-F', '/dev/null', '-i', profile['ssh']['key_path'],
            '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
            '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'UpdateHostKeys=no',
            '-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'UserKnownHostsFile=' + known,
            '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=20', '-o', 'ServerAliveCountMax=3']
    env['BORG_RSH'] = shlex.join(args)
    return env


def home_args(profile, archive, state, *, dry_run=True, onedrive_snapshot=None):
    home = Path(profile['home'])
    pattern = r'Frodo-DryRun-[a-f0-9]{32}' if dry_run else r'Frodo-\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}'
    if not re.fullmatch(pattern, archive):
        raise ValueError('Ungültiger Frodo-Archivname.')
    entries = [home / x for x in profile['excludes']]
    if not dry_run:
        entries.extend(home / x for x in extra_excludes(onedrive_snapshot))
    entries.append(home / SECRET_RELATIVE_DIR)  # Mandatory, even for an older local profile.
    if state.resolve().is_relative_to(home):
        entries.append(state.resolve())
    args = ['create','--one-file-system','--compression','lz4','--checkpoint-interval','600','--list','--filter=E']
    args += ['--dry-run'] if dry_run else ['--stats','--progress']
    for path in sorted(set(entries)):
        args += ['--exclude', 'pp:' + str(path).lstrip('/')]
    return [*args, profile['repository']['url']+'::'+archive, str(home)]


def dry_run_args(profile, archive, state):
    return home_args(profile, archive, state, dry_run=True)


def profile_digest(profile):
    return hashlib.sha256(json.dumps({'profile':profile,'source_policy':2},sort_keys=True,separators=(',',':')).encode()).hexdigest()


def dry_run_ready(profile,state):
    try:
        proof=json.loads(secure_file(Path(state)/'dry-run-proof.json').read_text())
        age=datetime.now(timezone.utc)-datetime.fromisoformat(proof['finished_at'])
        return (proof['profile_digest']==profile_digest(profile) and proof['repository_id']==profile['repository']['id']
                and proof['exit_code']==0 and timedelta(0)<=age<=timedelta(days=1))
    except (OSError,ValueError,TypeError,KeyError):return False


def prepare_recovery(profile,state,token,collector):
    home=Path(profile['home']);base=private_directory(home/'.config/macborgbackup-linux')
    directory=private_directory(base/'inventory')
    inventory=collector(state)
    atomic_json(directory/'recovery-inventory.json',inventory)
    marker=directory/'restore-marker.json'
    atomic_json(marker,{'schema_version':1,'host':'Frodo','run_id':token,'created_at':now()})
    return marker,inventory['complete']


class RestoreConnection:
    """Use the common verify() contract with the Linux FD-authenticated Borg runner."""
    def __init__(self,binary,repo,runner):
        self.c={'programs':{'borg':binary},'repository':{'url':repo}}
        self.env={};self.r=self;self.runner=runner

    def capture_stdout(self,args,*,env):
        result=self.runner.run(args[1:],capture=True)
        if result.returncode:raise CommandError('Archiv-Metadaten nicht lesbar.')
        return result.stdout

    def digest(self,archive,member,limit):
        result=self.runner.run(['extract','--stdout',self.c['repository']['url']+'::'+archive,'pf:'+member],capture=True)
        if result.returncode:raise CommandError('Restore-Stichprobe fehlgeschlagen.')
        data=result.stdout.encode('utf-8') # the generated reference is UTF-8 JSON, never arbitrary binary
        if len(data)>limit:raise CommandError('Restore-Stichprobe größer als erwartet.')
        return hashlib.sha256(data).hexdigest(),len(data)


class FdBorg:
    def __init__(self, binary, env, passphrase, log, lock_fd):
        self.binary, self.env, self.passphrase, self.log, self.lock_fd = binary, env, passphrase, log, lock_fd

    def run(self, args, *, capture=False, timeout=60, digest_limit=None):
        if digest_limit is not None and (not capture or digest_limit < 0):
            raise ValueError('Ungültiger Hash-Stream.')
        secret = validate_secret(self.passphrase)
        r,w = os.pipe()
        p = None
        try:
            try:
                os.write(w,secret)
            finally:
                os.close(w)
            env = dict(self.env, BORG_PASSPHRASE_FD=str(r))
            # Capture bounded metadata or stream binary restore data into a hash.
            p = subprocess.Popen([self.binary,*args], env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE if capture else self.log,
                                 stderr=self.log, pass_fds=(r,self.lock_fd), close_fds=True)
        finally:
            os.close(r)
        try:
            if capture:
                import selectors, time
                output=bytearray(); deadline=time.monotonic()+timeout
                digest=hashlib.sha256(); total=0
                with selectors.DefaultSelector() as selector:
                    selector.register(p.stdout,selectors.EVENT_READ)
                    while selector.get_map():
                        remaining=deadline-time.monotonic()
                        if remaining<=0:raise subprocess.TimeoutExpired(args,timeout)
                        for event,_ in selector.select(min(remaining,1)):
                            chunk=os.read(event.fileobj.fileno(),65536)
                            if not chunk:selector.unregister(event.fileobj);continue
                            if digest_limit is not None:
                                total += len(chunk)
                                if total > digest_limit:raise CommandError('Restore-Daten größer als erwartet.')
                                digest.update(chunk)
                            else:
                                output.extend(chunk)
                                if len(output)>2*1024*1024:raise CommandError('Borg-Metadaten zu groß.')
                p.stdout.close()
                value = json.dumps({'sha256':digest.hexdigest(),'bytes':total}) if digest_limit is not None else output.decode('utf-8')
                return Result(p.wait(timeout=max(0.01,deadline-time.monotonic())),value)
            return Result(p.wait(timeout=timeout))
        finally:
            if p is not None:
                if p.stdout is not None:p.stdout.close()
                if p.poll() is None:
                    p.terminate()
                    try:p.wait(timeout=15)
                    except subprocess.TimeoutExpired:p.kill();p.wait()


def run_remote(mode,passphrase, *, profile_path=DEFAULT_PROFILE,state_dir=None,runner_factory=FdBorg, expected_home=None,manual_confirm=False,inventory_factory=collect,automatic=False):
    if mode not in ('check','dry-run','backup') or os.getuid()==0:
        raise CommandError('Nur als normaler Benutzer zugelassen.')
    if automatic and mode != 'backup':
        raise CommandError('Automatik ist nur für Backups zulässig.')
    if mode=='backup' and not manual_confirm and not automatic:
        raise CommandError('Manueller Backup-Start muss ausdrücklich bestätigt werden.')
    profile=load_profile(profile_path,expected_home=expected_home)
    state=private_directory(state_dir or default_state());logs=private_directory(state/'logs')
    token=uuid.uuid4().hex; log_path=logs/(token+'-remote.log'); status_path=state/'remote-status.json'
    proof_path=state/'dry-run-proof.json'
    status=dict(schema_version=1,run_id=token,host='Frodo',mode=mode,phase='preflight',started_at=now(),
                main_log=str(log_path),release_id=RELEASE_ID,exit_code=None,warnings=[],
                connected=False,repository_verified=False,archive_created=False,snapshot=False,production_ready=False,
                dry_run_passed=False,remote=True,restore_verified=False,
                automatic=automatic,profile_digest=profile_digest(profile),repository_id=profile['repository']['id'])
    with lock(state) as fd,log_path.open('x') as log:
        if automatic:
            from .linux_automation import decision
            reason = decision(profile,state,cooldown=False)
            if reason != 'faellig':
                raise CommandError('Automatik nicht fällig: '+reason)
        if mode=='backup' and not automatic and not dry_run_ready(profile,state):
            raise CommandError('Zuerst einen erfolgreichen Home-Dry-Run mit diesem Profil durchführen.')
        if mode=='dry-run':proof_path.unlink(missing_ok=True)
        def save(**fields):
            status.update(fields);atomic_json(status_path,status)
        def note(text):
            log.write(text+'\n');log.flush()
        code=2;borg_code=None;save()
        try:
            binary=shutil.which('borg',path='/usr/bin:/bin')
            if not binary:raise CommandError('Borg ist nicht installiert.')
            runner=runner_factory(binary,ssh_environment(profile,profile_path),passphrase,log,fd)
            version=runner.run(['--version'],capture=True)
            if version.returncode or not re.fullmatch(r'borg 1\.[24]\.\d+[^\s]*',version.stdout.strip()):
                raise CommandError('Borg 1.2.x oder 1.4.x erforderlich.')
            save(borg_version=version.stdout.strip())
            note('Legolas: verschlüsseltes Repository und Identität prüfen …')
            info=runner.run(['info','--json',profile['repository']['url']],capture=True)
            if info.returncode:raise CommandError('Verbindung/Entschlüsselung fehlgeschlagen (Borg-Code '+str(info.returncode)+').')
            result=json.loads(info.stdout)
            if (result['repository']['id']!=profile['repository']['id'] or
                result['encryption']['mode']!=profile['repository']['encryption'] or
                result['repository']['location']!=profile['repository']['url']):
                raise CommandError('Repository-ID, Verschlüsselung oder Ziel stimmt nicht überein.')
            save(connected=True,repository_verified=True)
            note('Repository-ID, Ziel und Verschlüsselung bestätigt.')
            code=0
            if mode=='dry-run':
                save(phase='borg')
                note('Live-Dry-Run des Home-Verzeichnisses; kein Archiv und kein Snapshot.')
                result=runner.run(dry_run_args(profile,'Frodo-DryRun-'+token,state),timeout=7200)
                borg_code=result.returncode if result.returncode>=0 else 128-result.returncode
                code=borg_code
                if code:status['warnings'].append('Dry-Run meldet Exit-Code '+str(code)+'.')
                save(dry_run_passed=code==0)
                if code==0:atomic_json(proof_path,{'profile_digest':profile_digest(profile),'repository_id':profile['repository']['id'],'exit_code':0,'finished_at':now()})
            elif mode=='backup':
                if automatic:
                    from .linux_automation import decision
                    reason = decision(profile,state,cooldown=False)
                    if reason != 'faellig':
                        raise CommandError('Automatik vor Sicherungsbeginn zurückgestellt: '+reason)
                save(phase='config-backup')
                marker,inventory_complete=prepare_recovery(profile,state,token,inventory_factory)
                save(inventory_complete=inventory_complete)
                save(phase='onedrive')
                note('OneDrive: konsistente SQLite-Kopie vorbereiten (falls vorhanden).')
                onedrive = prepare_managed_snapshot(Path(profile['home']), profile['excludes'], note=note)
                if onedrive:
                    save(onedrive_backup=onedrive)
                    note('OneDrive: SQLite-Integrität bestätigt; Live-Datenbankdateien werden durch die Kopie ersetzt.')
                if not inventory_complete:status['warnings'].append('Systeminventar teilweise – aktuelle Benutzerdateien werden trotzdem gesichert.')
                if automatic:
                    from .linux_automation import decision
                    reason = decision(profile,state,cooldown=False)
                    if reason != 'faellig':
                        raise CommandError('Automatik vor Archive-Erstellung zurückgestellt: '+reason)
                archive='Frodo-'+datetime.now().astimezone().strftime('%Y-%m-%d_%H-%M-%S')+'-'+token[:8]
                save(phase='borg',planned_archive=archive)
                note(('Automatisches' if automatic else 'Manuelles')+' Home-Backup (Live-Sicherung): '+archive)
                result=runner.run(home_args(profile,archive,state,dry_run=False,onedrive_snapshot=onedrive),timeout=86400)
                borg_code=result.returncode if result.returncode>=0 else 128-result.returncode
                code=borg_code
                if code>=2:raise CommandError('Borg-Archiv nicht bestätigt (Code '+str(code)+').',code)
                confirmed=runner.run(['info','--json',profile['repository']['url']+'::'+archive],capture=True)
                if confirmed.returncode:raise CommandError('Neues Archiv konnte nicht bestätigt werden.')
                metadata=json.loads(confirmed.stdout)
                archives=metadata['archives']
                if (metadata['repository']['id']!=profile['repository']['id'] or len(archives)!=1 or archives[0]['name']!=archive):
                    raise CommandError('Archivname oder Repository-ID stimmt nicht überein.')
                save(archive=archive,archive_created=True,archive_stats=archives[0].get('stats',{}),phase='verification')
                proof=verify(RestoreConnection(binary,profile['repository']['url'],runner),archive,str(marker).lstrip('/'),marker)
                save(restore_verified=True,restore_sha256=proof['sha256'],restore_bytes=proof['bytes'])
                note('SHA256-Restore-Nachweis für die Wiederherstellungs-Markierungsdatei erfolgreich.')
                if onedrive:
                    member = onedrive['member']
                    archive_url = profile['repository']['url']+'::'+archive
                    listing = runner.run(['list','--json-lines',archive_url,'pf:'+member],capture=True)
                    entries = [json.loads(line) for line in listing.stdout.splitlines() if line.strip()]
                    if listing.returncode or len(entries)!=1 or entries[0].get('path')!=member or entries[0].get('type')!='-' or entries[0].get('size')!=onedrive['bytes']:
                        raise CommandError('OneDrive-Datenbankkopie im Archiv nicht eindeutig bestätigt.')
                    extracted = runner.run(['extract','--stdout',archive_url,'pf:'+member],capture=True,
                                           digest_limit=onedrive['bytes'],timeout=1800)
                    expected = {'sha256':onedrive['sha256'],'bytes':onedrive['bytes']}
                    if extracted.returncode or json.loads(extracted.stdout)!=expected or digest_file(Path(onedrive['reference']))!=(onedrive['sha256'],onedrive['bytes']):
                        raise CommandError('OneDrive-Datenbankkopie: SHA256-Restore fehlgeschlagen.')
                    onedrive['archive_verified'] = True
                    save(onedrive_backup=onedrive)
                    note('OneDrive: archivierte SQLite-Kopie lesend per SHA256 bestätigt.')
                if borg_code==1:status['warnings'].append('Borg meldet Warnungen; Restore hebt diese nicht auf.')
                if not inventory_complete and code==0:code=1
                note('Keine Archive gelöscht; Zeitplan unverändert.')
            else:note('Keine produktive Sicherung gestartet, keine Archive gelöscht.')
        except (CommandError,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
            code=exc.code if isinstance(exc,CommandError) else 2;status['error']=str(exc);note('Prüfung fehlgeschlagen: '+str(exc))
        except KeyboardInterrupt:
            code=130;status['error']='Prüfung abgebrochen.'
        finally:
            log.flush()
            with log_path.open('rb') as diagnostics:
                diagnostics.seek(max(0,log_path.stat().st_size-262144));tail=diagnostics.read().decode('utf-8',errors='replace')
            assessment=evaluate(tail,code)
            assessment['result_status']='OK' if code==0 else 'WARNUNG' if code==1 else 'FEHLER'
            assessment['borg_exit_code']=borg_code
            status.update(assessment)
            if code != 0:
                status['linux_diagnostics'] = scan_log(state, status)
            save(phase='finished',finished_at=now(),exit_code=code,summary=('Backup erfolgreich.' if mode=='backup' else 'Prüfung erfolgreich.') if code==0 else ('Backup nicht fehlerfrei.' if mode=='backup' else 'Prüfung nicht fehlerfrei.'))
            if mode=='backup':atomic_json(state/'last-backup.json',status)
    if mode=='backup':
        from .linux_mail import safe_submit
        safe_submit(profile,profile_path,state,status)
    return status
