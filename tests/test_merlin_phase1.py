"""Changes to the reference shell integration; no production/network/APFS operations."""
import copy
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'engine/python'),str(ROOT/'installer')]
from merlin_profile import render
from macborg import shell_adapter
from macborg.merlin_schedule import decision
from macborg.automation import launch_agent
from macborg.config import load

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

class MerlinTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
        self.profile=self.base/'config';shutil.copytree(ROOT/'config/examples/multi-volume',self.profile)
        self.config=json.loads((self.profile/'host.json').read_text());self.config['host']='Merlin';self.config['backup']['files_cache']='default'
        self.config['state_dir']=str(self.base/'state');self.config['log_dir']=str(self.base/'logs')
        self.save()
    def save(self):
        (self.profile/'host.json').write_text(json.dumps(self.config))
    def test_reference_hashes(self):
        hashes=json.loads((ROOT/'docs/reference-sha256.json').read_text())
        if not (ROOT/'reference/Merlin').exists():self.skipTest('Originals are deliberately local')
        for name,value in hashes.items():self.assertEqual(hashlib.sha256((ROOT/'reference'/name).read_bytes()).hexdigest(),value,name)
    def test_profile_roundtrip_and_scope(self):
        render(self.config,self.profile/'host.json',self.profile)
        result=subprocess.run(['/bin/bash','-c','source "$1"; printf "%s\\n" "$REPO" "$EXPECTED_SOURCES" "$DOCKER_ENABLED"', 'test',str(self.profile/'core-profile.sh')],capture_output=True,text=True,check=True)
        self.assertEqual(result.stdout.splitlines(),[self.config['repository']['url'],'28','1'])
        self.config['host']='Blackpearl'
        with self.assertRaisesRegex(ValueError,'Merlin only'):render(self.config,self.profile/'host.json',self.profile)
        self.config['host']='Merlin';self.config['backup']['files_cache']='default';self.config['docker']['mode']='disabled';self.save()
        load(self.profile/'host.json');render(self.config,self.profile/'host.json',self.profile)
        self.assertIn('DOCKER_ENABLED=0', (self.profile/'core-profile.sh').read_text())
    def test_excludes_match_original(self):
        # Independently express the original fixed prefix, including paths with spaces.
        render(self.config,self.profile/'host.json',self.profile)
        actual=(self.profile/'core-excludes.txt').read_text().splitlines()
        original=(self.profile/'excludes.txt').read_text().splitlines()
        for line,source in zip(actual,original):
            if source.startswith('pp:Volumes/'):
                self.assertEqual(line,'pp:private/tmp/merlin-borg/'+source[3:])
            elif source.startswith('pp:'):
                self.assertEqual(line,'pp:private/tmp/merlin-borg/Data/'+source[3:])
            else:self.assertEqual(line,source)
    def test_ui_status_and_warning_preserved(self):
        lines='===== SNAPSHOTS ERSTELLEN =====\n===== BORG backup =====\nArchivname: Merlin-2026-12-05_12-00-00\nArchive name: Merlin-2026-12-05_12-00-00\nBorg: WARNUNGEN – Logauswertung erforderlich.\n===== AUTOMATISCHE NACHSICHERUNG =====\nVERIFIZIERT: file\nVerifiziert: 13/13\nFallback-Archiv: Merlin-Fallback-test\n===== MAILBERICHT =====\n'
        class Fake:
            stdout=io.StringIO(lines)
            def wait(self):return 1
            def poll(self):return 1
        with patch('macborg.legacy.ensure_quiet'),patch.dict(os.environ,{'BASH_ENV':'hostile','BORG_PASSPHRASE':'secret'}):
            def start(args,**kwargs):
                self.assertNotIn('BASH_ENV',kwargs['env']);self.assertNotIn('BORG_PASSPHRASE',kwargs['env'])
                self.assertTrue(args[1].endswith('/engine/merlin/agent.sh'));return Fake()
            result=shell_adapter.execute(self.config,self.profile/'host.json','--once',config_digest='a'*64,release_id='dev',runtime_check=lambda:None,process_factory=start)
        status=json.loads((self.base/'state/status.json').read_text())
        self.assertEqual(result,1);self.assertEqual(status['exit_code'],1);self.assertEqual(status['phase'],'finished')
        self.assertEqual(status['archive'],'Merlin-2026-12-05_12-00-00')
        self.assertIn('VERIFIZIERT',Path(status['fallback_log']).read_text())
        self.assertTrue(status['warnings']);self.assertTrue(status['archive_created'])
        self.assertIn('Hauptarchiv erstellt',status['summary'])
        self.assertIn('13/13',status['summary'])
        self.assertIn('hebt die Warnungen des Hauptlaufs nicht auf',status['summary'])
        self.assertIn('Ergebnis: '+status['summary'],Path(status['main_log']).read_text())
    def test_warning_without_archive_does_not_claim_creation(self):
        summary=shell_adapter.result_summary({'exit_code':1,'archive':'planned'})
        self.assertNotIn('erstellt',summary)
        self.assertIn('Warnungen',summary)
    def test_manual_warning_message_preserves_exit_code(self):
        from macborg.commissioning import run_command
        from macborg.system import CommandError
        with patch('macborg.commissioning.subprocess.run',return_value=subprocess.CompletedProcess([],1)):
            with self.assertRaises(CommandError) as caught:run_command(['agent','--once'])
        self.assertEqual(caught.exception.code,1)
        self.assertIn('Warnungen',str(caught.exception))
        self.assertNotIn('Schritt fehlgeschlagen',str(caught.exception))
    def test_timeout_is_visible_in_warnings(self):
        status={'mode':'run','warnings':[]}
        shell_adapter.consume(status,'ZEITLIMIT: Borg-Repository nach spätestens 120 Sekunden beendet.\n')
        self.assertEqual(len(status['warnings']),1)
    def test_deferred_summary_does_not_claim_success(self):
        summary=shell_adapter.result_summary({'exit_code':0,'deferred':True,'error':'Deckel geschlossen.'})
        self.assertIn('zurückgestellt',summary);self.assertIn('Kein Archiv erstellt',summary)
        self.assertNotIn('ohne Fehler',summary)
    def test_lid_guard_is_rendered(self):
        self.config['schedule']['require_open_lid']=True;self.save()
        render(self.config,self.profile/'host.json',self.profile)
        self.assertIn('SCHEDULE_REQUIRE_OPEN_LID=1', (self.profile/'core-profile.sh').read_text())
    def test_skip_is_not_backup_success(self):
        status={'mode':'run','warnings':[]};shell_adapter.consume(status,'[date] Übersprungen: Heute bereits versucht.\n')
        self.assertTrue(status['deferred'])
    def test_original_retry_markers_and_launchd(self):
        self.config['schedule'].update(enabled=True,hour=5,minute=0)
        now=datetime.fromisoformat('2026-12-05T07:00:00+01:00')
        self.assertTrue(decision(self.config,now)['due'])
        state=Path(self.config['state_dir'])/'original-agent';state.mkdir(parents=True)
        (state/'retry-date').write_text('2026-12-05')
        self.assertTrue(decision(self.config,now)['due'])
        (state/'last-attempt-date').write_text('2026-12-05')
        self.assertFalse(decision(self.config,now)['due'])
        agent=launch_agent(self.config)
        self.assertEqual(agent['AssociatedBundleIdentifiers'],['de.macborgbackup.preview'])
        self.assertEqual(agent['StartCalendarInterval'],{'Hour':5,'Minute':0})
        self.assertEqual(agent['StartInterval'],900);self.assertEqual(agent['ProgramArguments'][-1],'/Library/Application Support/MacBorgBackup/engine/python/macborg-wake-dispatch.py')
    def test_mail_retains_main_and_fallback_statistics(self):
        mail=module('reference_mail',ROOT/'engine/merlin/mail-client.py')
        log=self.base/'main.log';log.write_text('Archive name: Merlin-main\nNumber of files: 28\nThis archive: 20 GB 10 GB 1 GB\n===== AUTOMATISCHE NACHSICHERUNG =====\nArchive name: Merlin-Fallback\nNumber of files: 1\nVERIFIZIERT: example\n')
        summary,archive=mail.summarize(log,1)
        body=mail.format_mail_body({'summary':summary,'exit_code':1},'WARNUNG')
        self.assertEqual(archive,'Archive name: Merlin-main')
        self.assertIn('ARCHIV\nMerlin-main',body);self.assertIn('Anzahl: 28',body)
        self.assertIn('Merlin-Fallback',body);self.assertIn('VERIFIZIERT',body)
    def test_fallback_uses_original_sha256_stream_verification(self):
        env=dict(MB_BORG='/fake/borg',MB_REPO='repo',MB_SOCKET='/fake/socket',MB_USER='example',MB_HOST='Merlin',MB_KEYCHAIN_SERVICE='borg-example',MB_DOCUMENTS=str(self.base),MB_SNAPSHOT_ROOT='/private/tmp/merlin-borg')
        with patch.dict(os.environ,env):fallback=module('reference_fallback',ROOT/'engine/merlin/fallback.py')
        file=self.base/'file';file.write_bytes(b'backup content');expected={file:hashlib.sha256(file.read_bytes()).hexdigest()}
        class Fake:
            stdout=io.BytesIO(b'backup content')
            def wait(self):return 0
        with patch.object(fallback.subprocess,'Popen',return_value=Fake()):
            self.assertEqual(fallback.verify_archive('archive',[file],expected,{}),1)
        class Wrong(Fake):stdout=io.BytesIO(b'wrong content')
        with patch.object(fallback.subprocess,'Popen',return_value=Wrong()):
            self.assertEqual(fallback.verify_archive('archive',[file],expected,{}),0)

class SnapshotShellTests(unittest.TestCase):
    setUp=MerlinTests.setUp
    save=MerlinTests.save
    # Run an isolated copy with external tools replaced by fakes. Never call diskutil/tmutil/sudo.
    def run_snapshot(self,create_code=0,unmount_code=0):
        engine=self.base/'engine/merlin';engine.mkdir(parents=True)
        render(self.config,self.profile/'host.json',self.profile)
        source=(ROOT/'engine/merlin/snapshot.sh').read_text()
        source=source.replace('[[ "$EUID" -eq 0 ]] || exit 2','').replace('[[ -S "$SOCKET" ]]','[[ -f "$SOCKET" ]]')
        tools=self.base/'tools';tools.mkdir();events=self.base/'events'
        fake=tools/'fake.py'
        fake.write_text('''#!/usr/bin/env python3
import os,sys,json
from pathlib import Path
name=Path(sys.argv[0]).name;args=sys.argv[1:]
with open(os.environ['EVENTS'],'a') as f:f.write(json.dumps([name,*args])+'\\n')
if name=='sudo':
    if args[:2]==['-H','-u']:args=args[3:]
    os.execv(args[0],args)
elif name=='caffeinate':os.execv(args[1],args[1:])
elif name=='scutil':print('Merlin')
elif name=='diskutil':
    if args[0]=='info':print('Device Identifier: disk1s1' if args[1]=='/System/Volumes/Data' else 'Device Identifier: disk2s1')
    else:print('com.apple.TimeMachine.2026-12-05-120000.local')
elif name=='tmutil':print('Created local snapshot with date: 2026-12-05-120000')
elif name=='borg' and args[0]=='create':sys.exit(int(os.environ['CREATE_CODE']))
elif name=='umount':sys.exit(int(os.environ['UNMOUNT_CODE']))
''');fake.chmod(0o755)
        for name in ('sudo','caffeinate','scutil','diskutil','tmutil','borg','umount','mount_apfs','mount'):(tools/name).symlink_to(fake)
        # Replace absolute production executables in the test copy only.
        source=source.replace('/usr/bin/sudo',str(tools/'sudo')).replace('/sbin/umount',str(tools/'umount'))
        source=source.replace('export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"', 'export PATH="'+str(tools)+':/usr/bin:/bin:/usr/sbin:/sbin"')
        (engine/'snapshot.sh').write_text(source)
        shutil.copytree(ROOT/'engine/python',engine.parent/'python',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        (engine/'config-backup.sh').write_text('#!/bin/bash\necho configuration-backup\n')
        (engine/'docker.sh').write_text('docker_before_backup() { echo docker-stop; }\ndocker_after_backup() { echo docker-start; }\n')
        root=self.base/'snapshot';lock=self.base/'backup-lock';socket=self.base/'socket'
        socket.touch()
        with (self.profile/'core-profile.sh').open('a') as f:
            import shlex
            for key,value in dict(SNAPSHOT_ROOT=root,SSH_SOCKET=socket,BACKUP_LOCK=lock,BORG=tools/'borg').items():f.write(f'{key}={shlex.quote(str(value))}\n')
        for line in (self.profile/'includes.txt').read_text().splitlines():
            path=root/line.lstrip('/') if line.startswith('/Volumes/') else root/'Data'/line.lstrip('/')
            path.mkdir(parents=True,exist_ok=True)
        result=subprocess.run(['/bin/bash',str(engine/'snapshot.sh'),'backup'],capture_output=True,text=True,env={**os.environ,'EVENTS':str(events),'CREATE_CODE':str(create_code),'UNMOUNT_CODE':str(unmount_code)})
        return result,[json.loads(line) for line in events.read_text().splitlines()],lock
    def test_snapshot_shell_borg_parameters_and_cleanup(self):
        result,events,lock=self.run_snapshot()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        mounts=[e for e in events if e[0]=='mount_apfs'];self.assertEqual(len(mounts),2)
        self.assertTrue(all(e[1:3]==['-o','rdonly,nobrowse'] for e in mounts))
        borg=next(e for e in events if e[:2]==['borg','create'])
        self.assertEqual(borg[2:7],['--one-file-system','--compression','lz4','--checkpoint-interval','600'])
        self.assertNotIn('--files-cache',borg);self.assertEqual(len([e for e in events if e[0]=='umount']),2)
        self.assertFalse(lock.exists())
    def test_borg_warning_preserved(self):
        result,events,lock=self.run_snapshot(create_code=1)
        self.assertEqual(result.returncode,1,result.stdout+result.stderr);self.assertFalse(lock.exists())
    def test_failed_unmount_keeps_shared_lock(self):
        result,events,lock=self.run_snapshot(unmount_code=1)
        self.assertEqual(result.returncode,2,result.stdout+result.stderr);self.assertTrue(lock.exists())

if __name__=='__main__':unittest.main()
