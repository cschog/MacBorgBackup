"""All external effects are simulated; never invoke production tools."""
import copy
import json
import os
import plistlib
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg import backup
from macborg.agent import execute
from macborg.config import load, operational, ConfigError
from macborg.docker import Docker
from macborg.snapshot import Snapshots
from macborg.ssh import Connection
from macborg.status import atomic_json, lock
from macborg.system import Result, CommandError, environment
from macborg.volumes import discover

class Guard:
    def terminate(self): pass
    def wait(self, timeout=None): pass

class FakeRunner:
    def __init__(self):
        self.calls=[]; self.log=None; self.code=0; self.offline=False
        self.repo_id='a'*64; self.repo_fail=False; self.borg_version='borg 1.4.0'
        self.missing=set(); self.wrong_uuid=False; self.docker_running=False
        self.stop_fail=False; self.restore_fail=False; self.interrupt=False
    def run(self,args,**kwargs):
        self.calls.append(args)
        name=Path(args[0]).name
        if name=='diskutil':
            mount=args[-1]
            if mount in self.missing: return Result(1)
            data={'Mounted':True,'MountPoint':mount,'FilesystemType':'apfs','Internal':True,'APFSVolumeRole':['Data'],
                  'DeviceIdentifier':'disk3s5' if mount=='/System/Volumes/Data' else 'disk3s7',
                  'VolumeUUID':'bad' if self.wrong_uuid else '6C0E8074-C8FE-4169-B5C6-E8DD70331334'}
            return Result(0,plistlib.dumps(data).decode())
        if name=='pgrep': return Result(0 if self.docker_running else 1)
        if name=='docker':
            if args[1:3]==['desktop','status']: return Result(0,json.dumps({'Status':'running'}))
            if args[1]=='ps': return Result(0,'client\ndatabase\n')
            if args[1]=='stop' and self.stop_fail: return Result(2)
            if args[1:3]==['desktop','stop']: self.docker_running=False
            if args[1:3]==['desktop','start']:
                if self.restore_fail: return Result(2)
                self.docker_running=True
            if args[1]=='inspect': return Result(0,'healthy\n')
            return Result(0)
        if name=='security': return Result(0,'NEVER_LOG_THIS_SECRET')
        if name=='ssh': return Result(2 if self.offline and '-M' in args else 0)
        if name=='borg':
            if '--version' in args: return Result(0,self.borg_version)
            if args[1]=='info':
                return Result(2 if self.repo_fail else 0,json.dumps({'repository':{'id':self.repo_id}}))
            if args[1]=='create':
                if self.interrupt: raise KeyboardInterrupt
                return Result(self.code)
        raise AssertionError('Unexpected command: '+repr(args))
    def start_sleep_guard(self):
        self.calls.append(['caffeinate','-i','-s']); return Guard()

class FakeSnapshots:
    fail=False; omit_optional=False; cleanup_fail=False
    def __init__(self,path,runner,token):
        self.r=runner; self.path=path; self.started=False
    def recover(self): self.r.calls.append(['snapshot-recover'])
    def begin(self,available):
        self.started=True; self.r.calls.append(['snapshot-begin'])
        if self.fail: raise CommandError('Mount failed')
        mounts={}
        for i,v,_ in available:
            if self.omit_optional and not v['required']: continue
            base=Path(self.path).parent/f'mounted-{i}'
            for source in v['sources']:
                (base/v['archive_path']/source).mkdir(parents=True,exist_ok=True)
            mounts[i]={'base':str(base),'snapshot_at':'2026-12-02-080000'}
        return mounts
    def end(self):
        if self.started:
            self.r.calls.append(['snapshot-end'])
            if self.cleanup_fail: raise CommandError('Unmount failed')

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb-',dir='/private/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.path=self.base/'host.json'
        self.c=load(ROOT/'config/examples/home-only/host.json')
        self.c.update(state_dir=str(self.base/'state'),log_dir=str(self.base/'logs'))
        self.c['config_backup']={'enabled':False}
        self.c['repository'].update(id='a'*64,guard_verified=True)
        self.c['ssh']['key_path']=str(self.base/'key')
        self.c['volumes'][0]['sources']=['Users/example']
        self.c['programs']['docker']=str(self.base/'docker')
        self.c['docker']['dependency_order']=['database']
        (self.base/'excludes.txt').write_text('pp:Users/example/Library/Caches\nsh:**/.DS_Store\n')
        self.r=FakeRunner()
        FakeSnapshots.fail=False; FakeSnapshots.omit_optional=False; FakeSnapshots.cleanup_fail=False
    def run_engine(self,mode='--once'):
        return execute(self.c,self.path,mode,self.r,snapshots_factory=FakeSnapshots)
    def status(self): return json.loads((self.base/'state/status.json').read_text())
    def test_example_profiles(self):
        for profile in ('multi-volume','home-only'):
            load(ROOT/f'config/examples/{profile}/host.json')
    def test_local_profiles_when_present(self):
        for host in ('Merlin','Blackpearl'):
            p=ROOT/f'config/{host}/host.json'
            if p.exists(): load(p)
    def test_open_identity_blocks(self):
        self.c['repository']['id']=None
        with self.assertRaises(ConfigError): operational(self.c)
    def test_unknown_security_key(self):
        self.c['ssh']['insecure']=True
        self.write_config()
        with self.assertRaises(ConfigError): load(self.path)
    def write_config(self):
        self.path.write_text(json.dumps(self.c))
        (self.base/'includes.txt').write_text('/Users/example\n')
    def test_invalid_source(self):
        self.c['volumes'][0]['sources']=['../../etc']
        self.write_config()
        with self.assertRaises(ConfigError): load(self.path)
    def test_duplicate_json_key(self):
        self.path.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaises(ConfigError): load(self.path)
    def test_secret_config_rejected(self):
        self.c['passphrase']='secret'; self.write_config()
        with self.assertRaises(ConfigError): load(self.path)
    def test_include_disagreement(self):
        self.write_config(); (self.base/'includes.txt').write_text('/Users/other\n')
        with self.assertRaises(ConfigError): load(self.path)
    def test_internal_only_backup(self):
        self.assertEqual(self.run_engine(),0)
        creates=[a for a in self.r.calls if len(a)>1 and a[1]=='create']
        self.assertEqual(len(creates),1)
        self.assertIn('--files-cache',creates[0])
        self.assertEqual(self.status()['exit_code'],0)
        self.assertNotIn('NEVER_LOG_THIS_SECRET',Path(self.status()['main_log']).read_text())
    def extra(self,required):
        v=copy.deepcopy(self.c['volumes'][0]); v.update(id='extra',mountpoint='/Volumes/Extra',identity='uuid',uuid='6C0E8074-C8FE-4169-B5C6-E8DD70331334',required=required,archive_path='Volumes/Extra',sources=['.'])
        self.c['volumes'].append(v)
    def test_required_missing(self):
        self.extra(True); self.r.missing.add('/Volumes/Extra')
        self.assertEqual(self.run_engine(),2); self.assertTrue(self.status()['deferred'])
        self.assertFalse(any('create' in a for a in self.r.calls))
    def test_optional_missing(self):
        self.extra(False); self.r.missing.add('/Volumes/Extra')
        self.assertEqual(self.run_engine(),1)
    def test_optional_snapshot_missing(self):
        self.extra(False); FakeSnapshots.omit_optional=True
        self.assertEqual(self.run_engine(),1)
    def test_multiple_volumes(self):
        self.extra(True); self.assertEqual(self.run_engine(),0)
        self.assertEqual(len(self.status()['snapshots']),2)
    def test_uuid_mismatch(self):
        self.extra(True); self.r.wrong_uuid=True
        self.assertEqual(self.run_engine(),2)
        self.assertFalse(any('create' in a for a in self.r.calls))
    def test_borg_codes(self):
        for code in (0,1,2,7,130):
            with self.subTest(code=code):
                self.r.code=code; self.assertEqual(self.run_engine(),code)
    def test_borg_modern_inherited_mode_ignored(self):
        with patch.dict(os.environ,{'BORG_EXIT_CODES':'modern','BORG_PASSPHRASE':'secret','BORG_REPO':'wrong'}):
            env=environment()
            self.assertEqual(env['BORG_EXIT_CODES'],'legacy'); self.assertNotIn('BORG_PASSPHRASE',env); self.assertNotIn('BORG_REPO',env)
    def test_version_rejected(self):
        self.r.borg_version='borg 2.0.0'; self.assertEqual(self.run_engine(),2)
    def test_ssh_unavailable(self):
        self.r.offline=True; self.assertEqual(self.run_engine(),2)
    def test_repository_guard_unavailable_or_locked(self):
        self.r.repo_fail=True; self.assertEqual(self.run_engine(),2)
    def test_wrong_repository(self):
        self.r.repo_id='b'*64; self.assertEqual(self.run_engine(),2)
    def test_docker_absent(self):
        self.assertEqual(Docker(self.c,self.r,self.base/'journal').probe()['state'],'not-installed')
    def test_docker_stopped(self):
        (self.base/'docker').touch()
        self.assertEqual(self.run_engine(),0)
        self.assertFalse(any(a[1:3]==['desktop','start'] for a in self.r.calls))
    def test_docker_running_stop_restore_order(self):
        (self.base/'docker').touch(); self.r.docker_running=True
        self.assertEqual(self.run_engine(),0)
        stops=[a[-1] for a in self.r.calls if len(a)>1 and a[1]=='stop']
        starts=[a[-1] for a in self.r.calls if len(a)>1 and a[1]=='start']
        self.assertEqual(stops,['client','database']); self.assertEqual(starts,['database','client'])
        self.assertTrue(self.r.docker_running)
    def test_docker_failure_no_snapshot(self):
        (self.base/'docker').touch(); self.r.docker_running=True; self.r.stop_fail=True
        self.assertEqual(self.run_engine(),2)
        self.assertNotIn(['snapshot-begin'],self.r.calls)
        self.assertTrue(self.r.docker_running)
    def test_recovery_journal(self):
        (self.base/'docker').touch(); self.r.docker_running=True; self.r.restore_fail=True
        self.assertEqual(self.run_engine(),2)
        self.assertTrue((self.base/'state/docker-recovery.json').exists())
        self.r.restore_fail=False
        self.assertEqual(self.run_engine(),0)
        self.assertFalse((self.base/'state/docker-recovery.json').exists())
    def test_check_is_nonmutating(self):
        (self.base/'docker').touch(); self.r.docker_running=True
        self.assertEqual(self.run_engine('--check'),0)
        self.assertFalse(any('create' in a or a[1:2]==['stop'] for a in self.r.calls))
        self.assertNotIn(['snapshot-begin'],self.r.calls)
        self.assertNotIn(['snapshot-recover'],self.r.calls)
    def test_dry_run(self):
        self.assertEqual(self.run_engine('--dry-run'),0)
        args=next(a for a in self.r.calls if len(a)>1 and a[1]=='create')
        self.assertIn('--dry-run',args)
        self.assertIsNone(self.status()['archive'])
    def test_mount_failure_cleanup(self):
        FakeSnapshots.fail=True; self.assertEqual(self.run_engine(),2)
        self.assertIn(['snapshot-end'],self.r.calls)
    def test_cleanup_failure_not_success(self):
        FakeSnapshots.cleanup_fail=True; self.assertEqual(self.run_engine(),2)
    def test_interruption_cleanup(self):
        self.r.interrupt=True; self.assertEqual(self.run_engine(),130)
        self.assertIn(['snapshot-end'],self.r.calls)
        self.assertTrue(any('-O' in a for a in self.r.calls))
    def test_parallel_lock_and_crash_release(self):
        directory=self.base/'locking'; directory.mkdir()
        with lock(directory):
            with self.assertRaises(CommandError):
                with lock(directory): pass
        # Kernel releases flock after SIGKILL; no stale PID-file heuristic.
        code="import sys,time;from pathlib import Path;sys.path.insert(0,sys.argv[1]);from macborg.status import lock\nwith lock(sys.argv[2]):\n print('locked',flush=True)\n time.sleep(20)"
        child=subprocess.Popen([sys.executable,'-c',code,str(ROOT/'engine/python'),str(directory)],stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(child.stdout.readline().strip(),'locked'); child.kill(); child.wait()
            with lock(directory): pass
        finally:
            if child.poll() is None: child.kill(); child.wait()
            child.stdout.close()
    def test_exclusion_translation_and_archive_paths(self):
        available,_=discover(self.r,self.c['volumes'])
        mounts=FakeSnapshots(self.path,self.r,'x').begin(available)
        sources,excludes=backup.sources_and_excludes(available,mounts,['pp:Users/example/Library/Caches','sh:**/.DS_Store'])
        self.assertTrue(sources[0].endswith('/./Users/example'))
        self.assertTrue(any(x.endswith('/Users/example/Library/Caches') and 'mounted-0' in x for x in excludes))
    def test_source_symlink_escape(self):
        available,_=discover(self.r,self.c['volumes']); base=self.base/'bad'; (base/'Users').mkdir(parents=True)
        (base/'Users/example').symlink_to(self.base)
        with self.assertRaises(CommandError): backup.sources_and_excludes(available,{0:{'base':str(base)}},[])
    def test_no_destructive_borg_commands(self):
        self.run_engine()
        forbidden={'init','prune','delete','compact','break-lock'}
        self.assertFalse(any(Path(a[0]).name=='borg' and forbidden.intersection(a[1:]) for a in self.r.calls))
    def test_borg_child_keeps_lock_after_agent_kill(self):
        import time
        directory=self.base/'inherited'; directory.mkdir()
        marker=self.base/'borg-child.pid'
        code="""import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from macborg.status import lock
from macborg.system import Runner
with lock(sys.argv[2]) as fd:
 r=Runner();r.lock_fd=fd
 r.run([sys.executable,'-c','import os,sys,time;from pathlib import Path;Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(20)',sys.argv[3]],capture=False)
"""
        parent=subprocess.Popen([sys.executable,'-c',code,str(ROOT/'engine/python'),str(directory),str(marker)])
        child_pid=None
        try:
            for _ in range(100):
                if marker.exists(): break
                time.sleep(0.02)
            self.assertTrue(marker.exists()); child_pid=int(marker.read_text())
            parent.kill();parent.wait()
            with self.assertRaises(CommandError):
                with lock(directory): pass
        finally:
            if parent.poll() is None: parent.kill();parent.wait()
            if child_pid:
                os.kill(child_pid,signal.SIGKILL)
        for _ in range(100):
            try:
                with lock(directory): return
            except CommandError: time.sleep(0.02)
        self.fail('Orphan Borg lock not released')

    def test_real_runner_does_not_log_secrets(self):
        from macborg.system import Runner
        import io
        log=io.StringIO(); runner=Runner(log)
        result=runner.run([sys.executable,'-c',"print('synthetic-secret')"],secret=True)
        self.assertIn('synthetic-secret',result.stdout)
        self.assertEqual(log.getvalue(),'')

    def test_run_entrypoint(self):
        self.assertEqual(self.run_engine('run'),0)
        self.assertEqual(self.status()['mode'],'run')

    def test_development_privilege_boundary(self):
        with self.assertRaises(CommandError): Snapshots(self.path,self.r,'a'*32).call('begin')
        self.assertFalse(self.r.calls)

if __name__=='__main__': unittest.main()
