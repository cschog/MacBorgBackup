import copy
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.config import load,ConfigError
from macborg.config_backup import save
from macborg.fallback import candidate_paths,checksum,supplement
from macborg.mail import report_message,submit
from macborg.preview import simulate
from macborg.status import lock
from macborg.system import Runner,Result,CommandError

class FallbackConnection:
    def __init__(self):
        self.r=Runner(io.StringIO());self.code=0;self.duplicate=False;self.bad_digest=False;self.calls=[];self.change=None
    def borg(self,args,capture=True):
        self.calls.append(args)
        if args[0]=='list':return Result(0,'Test-main\nTest-main-live\n' if self.duplicate else 'Test-main\n')
        return Result(self.code)
    def digest(self,archive,path,limit):
        if self.change:self.change()
        p=Path('/'+path);data=p.read_bytes()
        return ('bad' if self.bad_digest else hashlib.sha256(data).hexdigest()),len(data)

class Spec02Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb02-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.c=load(ROOT/'config/examples/home-only/host.json')
        self.c['state_dir']=str(self.root/'state');self.c['home']=str(self.root/'home');(self.root/'home').mkdir()
        self.live=self.root/'live';(self.live/'Documents').mkdir(parents=True)
        self.file=self.live/'Documents/test.txt';self.file.write_text('test content')
        self.c['fallback']['allowed_roots']=[str(self.live/'Documents')]
        self.c['fallback']['max_file_bytes']=100;self.c['fallback']['max_total_bytes']=1000
        self.v={'identity':'uuid','mountpoint':str(self.live),'archive_path':'Volumes/Test','sources':['.']}
        self.available=[(0,self.v,{})];self.mounts={0:{'base':str(self.root/'snapshot')}}
        self.log=self.root/'main.log';self.event('Documents/test.txt')
        self.conn=FallbackConnection()
    def event(self,path,errno=60,operation='read',extra=None):
        message=f'{self.root}/snapshot/Volumes/Test/{path}: {operation}: [Errno {errno}] Synthetic error'
        self.log.write_text(json.dumps({'type':'log_message','levelname':'WARNING','message':message})+'\n'+(extra or ''))
    def run_fallback(self):return supplement(self.conn,self.c,'Test-main',self.log,self.available,self.mounts)
    def test_candidate_mapping(self):
        files,unknown=candidate_paths(self.log,self.c,self.available,self.mounts)
        self.assertEqual(files,[self.file]);self.assertEqual(unknown,[])
    def test_other_errno_not_eligible(self):
        self.event('Documents/test.txt',errno=5)
        files,unknown=candidate_paths(self.log,self.c,self.available,self.mounts)
        self.assertEqual(files,[]);self.assertEqual(len(unknown),1)
    def test_open_errno11_eligible(self):
        self.event('Documents/test.txt',errno=11,operation='open');self.assertEqual(self.run_fallback()['verified'],1)
    def test_path_traversal_rejected(self):
        self.event('Documents/../../secret')
        self.assertEqual(self.run_fallback()['verified'],0)
    def test_outside_allowed_root(self):
        self.event('Downloads/file');self.assertEqual(self.run_fallback()['verified'],0)
    def test_source_scope_enforced(self):
        self.v['sources']=['Other'];self.assertEqual(self.run_fallback()['verified'],0)
    def test_symlink_rejected(self):
        self.file.unlink();self.file.symlink_to(self.root/'main.log')
        self.assertEqual(self.run_fallback()['verified'],0);self.assertFalse(self.conn.calls)
    def test_parent_symlink_rejected(self):
        self.file.unlink();self.file.parent.rmdir();self.file.parent.symlink_to(self.root)
        (self.root/'test.txt').write_text('outside');self.assertEqual(self.run_fallback()['verified'],0)
    def test_size_limit(self):
        self.c['fallback']['max_file_bytes']=2;self.assertEqual(self.run_fallback()['verified'],0)
    def test_total_limit(self):
        self.c['fallback']['max_total_bytes']=2;self.assertEqual(self.run_fallback()['verified'],0)
    def test_success_sha256(self):
        result=self.run_fallback();self.assertEqual(result['state'],'verified');self.assertEqual(result['verified'],1)
        self.assertEqual(result['archive'],'Test-main-live')
    def test_digest_mismatch(self):
        self.conn.bad_digest=True;self.assertEqual(self.run_fallback()['exit_code'],1)
    def test_changed_live_file(self):
        self.conn.change=lambda:self.file.write_text('changed')
        self.assertEqual(self.run_fallback()['exit_code'],1)
    def test_duplicate_archive(self):
        self.conn.duplicate=True;self.assertEqual(self.run_fallback()['exit_code'],2)
        self.assertFalse(any(x[0]=='create' for x in self.conn.calls))
    def test_borg_warning_preserved(self):
        self.conn.code=1;self.assertEqual(self.run_fallback()['exit_code'],1)
    def test_borg_error_preserved(self):
        self.conn.code=7;self.assertEqual(self.run_fallback()['exit_code'],7)
    def test_unknown_warning_stays(self):
        extra=json.dumps({'levelname':'WARNING','message':'Other warning'})+'\n'
        self.event('Documents/test.txt',extra=extra)
        result=self.run_fallback();self.assertEqual(result['verified'],1);self.assertEqual(result['exit_code'],1)
    def report(self,code=1):
        return {'schema_version':1,'run_id':'test-run','host':'ExampleMac','exit_code':code,'main_exit_code':code,
                'archive':'Test-main','fallback':{'state':'verified','candidates':1,'verified':1},'warnings':['Cleanup warning'],
                'main_log':'main.log','fallback_log':'fallback.log'}
    def test_combined_mail(self):
        message=report_message(self.c,self.report())
        text=message.get_content();self.assertIn('SHA256 verifiziert: 1/1',text);self.assertIn('Hauptbackup: Exit 1',text);self.assertIn('Cleanup warning',text)
    def test_queue_and_retry(self):
        failed=submit(self.c,self.report(),transport=lambda _:False);self.assertEqual(failed['pending'],1)
        sent=submit(self.c,None,transport=lambda _:True);self.assertEqual(sent['pending'],0);self.assertEqual(sent['sent'],1)
    def test_idempotent_report(self):
        calls=[]
        for _ in range(2):submit(self.c,self.report(),transport=lambda r: calls.append(r) or True)
        self.assertEqual(len(calls),1)
    def test_mail_parallel_lock(self):
        submit(self.c,self.report(),transport=lambda _:False)
        with lock(self.root/'state/mail-outbox'):
            with self.assertRaises(CommandError):submit(self.c,None,transport=lambda _:True)
    def test_recipient_bound_to_queue(self):
        submit(self.c,self.report(),transport=lambda _:False)
        self.c['mail']['recipient']='new@example.invalid';reports=[]
        submit(self.c,None,transport=lambda r:reports.append(r) or True)
        self.assertIn('recipient@example.invalid',reports[0]['message']);self.assertNotIn('new@example.invalid',reports[0]['message'])
    def test_config_backup(self):
        profile=self.root/'profile';profile.mkdir()
        for name in ('host.json','includes.txt','excludes.txt'):(profile/name).write_text('{}' if name.endswith('.json') else '# synthetic\n')
        destination=save(self.c,profile/'host.json')
        with tarfile.open(destination) as archive:
            names=archive.getnames();self.assertIn('config/host.json',names)
            self.assertFalse(any('.ssh' in p or 'reference/' in p for p in names))
    def test_preview_success_warning_failure(self):
        for scenario,code in [('success',0),('warning',1),('failure',2)]:
            with self.subTest(scenario=scenario):
                self.assertEqual(simulate(self.root/'demo','TestMac',scenario,delay=0),code)
                data=json.loads((self.root/'demo/TestMac/status.json').read_text())
                self.assertTrue(data['simulation']);self.assertEqual(data['exit_code'],code)
    def test_preview_interruption(self):
        with patch('macborg.preview.time.sleep',side_effect=KeyboardInterrupt):
            self.assertEqual(simulate(self.root/'demo','TestMac','success'),130)
    def test_preview_bad_host(self):
        with self.assertRaises(ValueError):simulate(self.root/'demo','../../other','success',delay=0)
    def test_digest_streaming_limit_and_timeout(self):
        runner=Runner()
        digest,size=runner.digest_stdout([sys.executable,'-c',"print('sample',end='')"],env=os.environ,limit=6)
        self.assertEqual(size,6);self.assertEqual(digest,hashlib.sha256(b'sample').hexdigest())
        with self.assertRaises(CommandError):runner.digest_stdout([sys.executable,'-c',"print('too long')"],env=os.environ,limit=1)
        with self.assertRaises(CommandError):runner.digest_stdout([sys.executable,'-c',"import time;time.sleep(10)"],env=os.environ,limit=1,timeout=.05)
    def test_agent_fallback_does_not_clear_warning(self):
        from test_engine import EngineTests
        case=EngineTests('test_internal_only_backup');case.setUp()
        try:
            case.c['fallback']['enabled']=True;case.r.code=1
            with patch('macborg.agent.supplement',return_value={'state':'verified','exit_code':0,'verified':1,'candidates':1}):
                self.assertEqual(case.run_engine(),1)
            status=case.status();self.assertEqual(status['main_exit_code'],1)
            self.assertEqual(status['fallback']['state'],'verified')
            self.assertTrue(Path(status['fallback_log']).is_file())
        finally:case.doCleanups()
    def test_agent_mail_queue_exposes_warning(self):
        from test_engine import EngineTests
        case=EngineTests('test_internal_only_backup');case.setUp()
        try:
            case.c['mail']['enabled']=True
            with patch('macborg.agent.submit_mail',return_value={'state':'queued','pending':1,'sent':0}) as send:
                self.assertEqual(case.run_engine(),1);send.assert_called_once()
            self.assertEqual(case.status()['backup_exit_code'],0)
        finally:case.doCleanups()
    def test_check_dry_run_never_send_or_supplement(self):
        from test_engine import EngineTests
        case=EngineTests('test_internal_only_backup');case.setUp()
        try:
            case.c['mail']['enabled']=True;case.c['fallback']['enabled']=True
            with patch('macborg.agent.submit_mail') as send,patch('macborg.agent.supplement') as fallback:
                case.run_engine('--check');case.r.code=1;case.run_engine('--dry-run')
                send.assert_not_called();fallback.assert_not_called()
        finally:case.doCleanups()
    def test_config_inspection_json(self):
        p=subprocess.run([sys.executable,str(ROOT/'engine/python/macborg-config.py'),'--config',str(ROOT/'config/examples/home-only/host.json'),'--json'],capture_output=True,check=True)
        data=json.loads(p.stdout);self.assertTrue(data['valid']);self.assertFalse(data['ready']);self.assertEqual(len(data['issues']),3)

if __name__=='__main__':unittest.main()
