"""Thin UI/status adapter. Backup technique and daily retry belong to Merlin's shell core."""
import os
import re
import signal
import subprocess
import uuid
from pathlib import Path
from .status import atomic_json, lock, now, private_directory
from .scheduler import read_control
from .system import CommandError

PHASES = {'KONFIGURATION SICHERN':'config-backup', 'DOCKER STOPPEN':'docker-prepare',
          'SNAPSHOTS ERSTELLEN':'snapshots', 'BORG backup':'borg', 'BORG dry-run':'borg',
          'AUTOMATISCHE NACHSICHERUNG':'fallback', 'WIEDERHERSTELLUNG PRÜFEN':'verification',
          'MAILBERICHT':'cleanup'}

def consume(status, line):
    for marker, phase in PHASES.items():
        if line.strip() == '===== '+marker+' =====': status['phase']=phase
    if line.startswith('Archivname: ') and status['mode'] not in ('--check','--dry-run'):
        status['archive']=line.split(': ',1)[1].strip()
    if 'Übersprungen:' in line:
        status['deferred']=True;status['error']=line.split('Übersprungen:',1)[1].strip()
    if line.startswith(('WARNUNG:', 'Docker: WARNUNG', 'Borg: WARNUNGEN', 'ZEITLIMIT:')):
        status['warnings'].append(line.strip())
    if line.startswith('Archive name: ') and status.get('phase') == 'borg':
        status['archive_created']=True
    if line.startswith('Verifiziert: '):
        match=re.fullmatch(r'Verifiziert: (\d+)/(\d+)',line.strip())
        if match:
            status['fallback_verified']=int(match[1]);status['fallback_total']=int(match[2])
    if line.startswith('Fallback-Archiv: '):
        status['fallback_archive']=line.split(': ',1)[1].strip()

def result_summary(status):
    code=status['exit_code']
    if status.get('result_status') == 'OK_NACHSICHERUNG':
        return 'OK – nachgesichert. ' + status['live_fallback_note']
    if status.get('deferred') and not status.get('archive_created'):
        return 'Backup zurückgestellt: '+status.get('error','Voraussetzungen noch nicht erfüllt.')+' Kein Archiv erstellt.'
    if code == 1:
        message='Lauf mit Warnungen beendet (Code 1); keine automatische Freigabe.'
    elif code == 0:
        message='Lauf ohne Fehler beendet (Code 0).'
    else:
        message=f'Lauf fehlgeschlagen (Code {code}); Hauptprotokoll prüfen.'
    if status.get('archive_created'):
        message+=' Hauptarchiv erstellt: '+status['archive']+'.'
    if status.get('fallback_archive'):
        message+=' Nachsicherung: '+status['fallback_archive']+'.'
        message+=f" Wiederherstellungsvergleich: {status.get('fallback_verified',0)}/{status.get('fallback_total',0)} Dateien verifiziert."
        if code:
            message+=' Die Nachsicherung hebt die Warnungen des Hauptlaufs nicht auf.'
    return message

def execute(config, config_path, mode, *, config_digest, release_id, runtime_check, process_factory=subprocess.Popen):
    if config['host']!='Merlin':raise CommandError('Phase 1: only Merlin is enabled')
    state=private_directory(config['state_dir']);logs=private_directory(config['log_dir'])
    with lock(state) as fd:
        runtime_check()
        if mode != "--check":
            from .legacy import ensure_quiet
            from .system import Runner
            ensure_quiet(config,Runner())
        token=uuid.uuid4().hex
        status=dict(schema_version=1,run_id=token,host=config['host'],mode=mode,phase='preflight',
                    started_at=now(),exit_code=None,warnings=[],release_id=release_id,config_digest=config_digest,
                    main_log=str(logs/(token+'.log')),fallback_log=None)
        status_path=state/'status.json';atomic_json(status_path,status)
        code=2;process=None
        # No shell interpolation; the installed, protected shell profile is the only configuration.
        environment={k:v for k,v in os.environ.items() if not k.startswith(('BORG_', 'MB_', 'DYLD_', 'PYTHON')) and k not in ('BASH_ENV','ENV','CDPATH','SHELLOPTS','BASHOPTS')}
        environment['RUN_TOKEN']=token
        environment['MB_ENGINE_PID']=str(os.getpid())
        environment['PATH']='/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin'
        environment['TZ']=config['schedule']['timezone']
        command=['/bin/bash',str(Path(__file__).resolve().parents[2]/'merlin/agent.sh'),mode]
        try:
            with open(status['main_log'],'x') as log:
                if mode=='run' and (read_control(state) or {}).get('paused'):
                    status.update(deferred=True,error='Automatik pausiert');code=0
                else:
                    process=process_factory(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                            text=True,bufsize=1,env=environment,pass_fds=(fd,))
                    for line in process.stdout:
                        log.write(line);log.flush();consume(status,line)
                        if status['phase'] in ('fallback','verification'):
                            status['fallback_log']=str(logs/(token+'-fallback.log'))
                            with open(status['fallback_log'],'a') as fallback: fallback.write(line)
                        atomic_json(status_path,status)
                    code=process.wait()
                if code<0:code=128-code
                status.update(phase='finished',finished_at=now(),exit_code=code)
                if code == 1 and not status['warnings']:
                    status['warnings'].append('Shell-Kern meldet Warnungsstatus 1; Hauptprotokoll prüfen.')
                if code>=2:status.setdefault('error','Shell-Kern beendet mit Status '+str(code)+'; Hauptprotokoll prüfen.')
                from .result import evaluate
                log.flush()
                if mode in ('run', '--once'):
                    status.update(evaluate(Path(status['main_log']).read_text(), code))
                status['summary']=result_summary(status)
                log.write('Ergebnis: '+status['summary']+'\n')
                print('Ergebnis: '+status['summary'],flush=True)
                print('Hauptprotokoll: '+status['main_log'],flush=True)
                if status['fallback_log']:print('Nachsicherungsprotokoll: '+status['fallback_log'],flush=True)
                import json
                log.write(json.dumps(status,ensure_ascii=False)+'\n')
        except KeyboardInterrupt:
            # UI cancellation must not release the engine lock while root is cleaning up.
            # Let the shell finish its existing cleanup; never kill the privileged pipeline.
            if process is not None:
                previous={sig:signal.signal(sig,signal.SIG_IGN) for sig in (signal.SIGINT,signal.SIGTERM)}
                try:
                    for line in process.stdout:
                        with open(status['main_log'],'a') as log:log.write(line)
                        consume(status,line)
                    code=process.wait()
                    if code<0:code=128-code
                finally:
                    for sig,handler in previous.items():signal.signal(sig,handler)
            status.update(phase='finished',finished_at=now(),exit_code=code,warnings=status['warnings']+['Abbruch angefordert; laufende Shell-Kette kontrolliert beendet.'])
        except (OSError,ValueError) as exc:
            status.update(phase='finished',finished_at=now(),exit_code=2,error=str(exc));code=2
        finally:
            if process is not None and process.poll() is None:
                # Preserve the lock even if writing telemetry failed.
                for _ in process.stdout: pass
                process.wait()
            atomic_json(status_path,status)
        return code
