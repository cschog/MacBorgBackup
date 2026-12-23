import base64
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.linux_remote import FdBorg, load_profile, run_remote, dry_run_ready
from macborg.system import CommandError
from macborg.system import Result


@unittest.skipUnless(sys.platform.startswith('linux') and os.getuid()!=0,'Linux non-root test')
class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.home=self.root/'home';self.home.mkdir()
        (self.home/'.ssh').mkdir();key=self.home/'.ssh/id_ed25519_borg_legolas';key.touch(mode=0o600)
        self.profile=self.root/'host.json';self.pin=self.root/'known_hosts'
        key_blob=b'synthetic public host key'
        self.pin.write_text('example.invalid ssh-ed25519 '+base64.b64encode(key_blob).decode()+'\n');self.pin.chmod(0o600)
        self.data={'schema_version':1,'host':'Frodo','home':str(self.home),'repository':{'url':'ssh://borg-frodo@example.invalid/srv/backup10/borg-frodo','id':'a'*64,'encryption':'repokey-blake2'},'ssh':{'key_path':str(key),'host_fingerprint':'SHA256:'+base64.b64encode(hashlib.sha256(key_blob).digest()).decode().rstrip('=')},'excludes':['.ssh/id_ed25519_borg_legolas','.config/macborgbackup-linux/recovery','.local/state/macborgbackup-linux'],'guard_uuid':'a'*36,'production_authorized':False}
        self.write_profile();self.state=self.root/'state'

    def write_profile(self):
        self.profile.write_text(json.dumps(self.data));self.profile.chmod(0o600)

    def execute(self,mode,*,wrong_id=False,wrong_encryption=False,code=0):
        calls=[]
        repo=self.data['repository']
        class Fake:
            def run(_,args,**kw):
                calls.append(args)
                if args[0]=='--version':return Result(0,'borg 1.2.8')
                if args[0]=='info':return Result(0,json.dumps({'repository':{'id':'b'*64 if wrong_id else repo['id'],'location':repo['url']},'encryption':{'mode':'none' if wrong_encryption else 'repokey-blake2'}}))
                if args[0]=='create':return Result(code)
                raise AssertionError(args)
        def factory(binary,env,password,log,fd):
            self.assertNotIn(password,str(env));self.assertIn('StrictHostKeyChecking=yes',env['BORG_RSH']);return Fake()
        with patch('macborg.linux_remote.shutil.which',return_value='/usr/bin/borg'):
            result=run_remote(mode,'synthetic-password',profile_path=self.profile,state_dir=self.state,runner_factory=factory,expected_home=self.home)
        return result,calls

    def test_check_does_not_create(self):
        status,calls=self.execute('check')
        self.assertEqual(status['exit_code'],0);self.assertTrue(status['repository_verified'])
        self.assertEqual([x[0] for x in calls],['--version','info'])
        self.assertFalse(status['production_ready']);self.assertFalse(status['archive_created'])

    def test_dry_run_only_and_exclusions(self):
        status,calls=self.execute('dry-run')
        self.assertTrue(status['dry_run_passed']);self.assertFalse(status['archive_created'])
        self.assertIn('--dry-run',calls[-1]);self.assertIn('--one-file-system',calls[-1]);self.assertIn('pp:'+str(self.home/'.ssh/id_ed25519_borg_legolas').lstrip('/'),calls[-1]);self.assertIn('pp:'+str(self.home/'.config/macborgbackup-linux/secrets').lstrip('/'),calls[-1]);self.assertNotIn('synthetic-password',str(calls))

    def test_wrong_repository_never_creates(self):
        for kw in ({'wrong_id':True},{'wrong_encryption':True}):
            with self.subTest(kw=kw):
                status,calls=self.execute('dry-run',**kw)
                self.assertEqual(status['exit_code'],2);self.assertFalse(status['repository_verified']);self.assertEqual(len(calls),2)

    def test_warning_is_not_success(self):
        status,_=self.execute('dry-run',code=1)
        self.assertEqual(status['result_status'],'WARNUNG');self.assertFalse(status['dry_run_passed'])

    def test_tampered_host_key_refused(self):
        self.pin.write_text('example.invalid ssh-ed25519 '+base64.b64encode(b'wrong').decode()+'\n')
        with self.assertRaises(ValueError):load_profile(self.profile,expected_home=self.home)

    def test_production_cannot_be_authorized_by_profile(self):
        self.data['production_authorized']=True;self.write_profile()
        with self.assertRaises(ValueError):load_profile(self.profile,expected_home=self.home)

    def backup(self,*,code=0,partial=False,bad_restore=False,confirm=True,automatic=False):
        calls=[];repo=self.data['repository'];home=self.home
        class Fake:
            def run(_,args,**kw):
                calls.append(args)
                if args[0]=='--version':return Result(0,'borg 1.2.8')
                if args[0]=='info':
                    value={'repository':{'id':repo['id'],'location':repo['url']},'encryption':{'mode':repo['encryption']}}
                    if '::' in args[-1]:value['archives']=[{'name':args[-1].split('::')[1],'stats':{'nfiles':2}}]
                    return Result(0,json.dumps(value))
                if args[0]=='create':return Result(code)
                if args[0]=='list':
                    member=args[-1][3:];data=(Path('/')/member).read_bytes()
                    return Result(0,json.dumps({'path':member,'type':'-','size':len(data)}))
                if args[0]=='extract':
                    member=args[-1][3:]
                    if kw.get('digest_limit') is not None:
                        data=(Path('/')/member).read_bytes()
                        return Result(0,json.dumps({'sha256':hashlib.sha256(data).hexdigest(),
                                                    'bytes':len(data)}))
                    data=(Path('/')/member).read_text()
                    return Result(0,'mismatch' if bad_restore else data)
                raise AssertionError(args)
        def factory(binary,env,password,log,fd):
            if code == 1:
                log.write('/home/example/sync/state.sqlite: file changed while we backed it up\n')
                log.write('progress record\r' * 20000)
                log.flush()
            return Fake()
        with patch('macborg.linux_remote.shutil.which',return_value='/usr/bin/borg'), patch('macborg.linux_onedrive.OneDriveService.state',return_value='inactive'):
            result=run_remote('backup','synthetic-password',profile_path=self.profile,state_dir=self.state,
                runner_factory=factory,expected_home=home,manual_confirm=confirm,
                inventory_factory=lambda state:{'complete':not partial,'sections':{}},automatic=automatic)
        return result,calls

    def test_manual_backup_requires_confirmation_and_fresh_proof(self):
        with self.assertRaises(CommandError):self.backup(confirm=False)
        with self.assertRaises(CommandError):self.backup()
        self.execute('dry-run')
        self.assertTrue(dry_run_ready(self.data,self.state))
        self.data['excludes'].append('.cache');self.write_profile()
        with self.assertRaises(CommandError):self.backup()

    def test_automatic_requires_approval_and_rechecks_before_create(self):
        with self.assertRaisesRegex(CommandError, 'nicht-freigegeben'):
            self.backup(confirm=False,automatic=True)
        with patch('macborg.linux_automation.decision', side_effect=['faellig','faellig','kein-netzbetrieb']):
            result,calls=self.backup(confirm=False,automatic=True)
        self.assertFalse(any(x[0]=='create' for x in calls))
        self.assertEqual(result['exit_code'],2)
        with patch('macborg.linux_automation.decision', return_value='faellig'):
            result,calls=self.backup(confirm=False,automatic=True)
        self.assertTrue(result['automatic'])
        self.assertEqual(result['exit_code'],0)

    def test_manual_backup_and_restore(self):
        self.execute('dry-run')
        status,calls=self.backup()
        self.assertEqual(status['exit_code'],0);self.assertTrue(status['archive_created']);self.assertTrue(status['restore_verified'])
        self.assertFalse(status['snapshot']);self.assertFalse(status['production_ready'])
        self.assertTrue((self.home/'.config/macborgbackup-linux/inventory/recovery-inventory.json').is_file())
        create=next(x for x in calls if x[0]=='create')
        self.assertNotIn('--dry-run',create);self.assertIn('--stats',create);self.assertIn('--progress',create)
        self.assertIn('pp:'+str(self.home/'.config/macborgbackup-linux/secrets').lstrip('/'),create)
        self.assertEqual(json.loads((self.state/'last-backup.json').read_text()),status)

    def test_onedrive_snapshot_is_archived_and_verified(self):
        from macborg.linux_onedrive import LIVE, LIVE_FILES, STAGED
        source=self.home/LIVE
        source.parent.mkdir(parents=True)
        with sqlite3.connect(source) as conn:
            conn.execute('CREATE TABLE sync_state (value TEXT)')
            conn.execute("INSERT INTO sync_state VALUES ('test')")
        self.execute('dry-run')
        result,calls=self.backup()
        self.assertEqual(result['exit_code'],0)
        self.assertTrue(result['onedrive_backup']['archive_verified'])
        self.assertTrue((self.home/STAGED).exists())
        create=next(x for x in calls if x[0]=='create')
        for path in LIVE_FILES:
            self.assertIn('pp:'+str(self.home/path).lstrip('/'),create)
        self.assertNotIn('pp:'+str(self.home/STAGED).lstrip('/'),create)
        self.assertTrue(source.exists())

    def test_onedrive_failure_does_not_create_archive(self):
        from macborg.linux_onedrive import LIVE
        source=self.home/LIVE
        source.parent.mkdir(parents=True)
        source.write_bytes(b'not sqlite')
        self.execute('dry-run')
        result,calls=self.backup()
        self.assertEqual(result['exit_code'],2)
        self.assertFalse(result['archive_created'])
        self.assertFalse(any(x[0]=='create' for x in calls))

    def test_binary_restore_hash_stream_is_bounded(self):
        payload=b'\xff\x00' * (2*1024*1024)
        with (self.root/'log').open('w') as log:
            runner=FdBorg(sys.executable,{'PATH':'/usr/bin:/bin'},'synthetic-secret',log,log.fileno())
            args=['-c',"import sys; sys.stdout.buffer.write(bytes([255,0])*(2*1024*1024))"]
            result=runner.run(args,capture=True,digest_limit=len(payload))
            self.assertEqual(json.loads(result.stdout),{'sha256':hashlib.sha256(payload).hexdigest(),'bytes':len(payload)})
            with self.assertRaises(CommandError):
                runner.run(args,capture=True,digest_limit=1)

    def test_manual_warning_not_promoted(self):
        self.execute('dry-run')
        result,_=self.backup(code=1)
        self.assertTrue(result['restore_verified']);self.assertEqual(result['result_status'],'WARNUNG')
        self.assertEqual(result['linux_diagnostics']['count'],1)
        self.assertEqual(result['linux_diagnostics']['examples'][0]['category'],'changed')
        self.assertEqual(json.loads((self.state/'last-backup.json').read_text())['linux_diagnostics'],result['linux_diagnostics'])
        result,_=self.backup(partial=True)
        self.assertEqual(result['exit_code'],1);self.assertEqual(result['borg_exit_code'],0)

    def test_manual_restore_mismatch_is_failure(self):
        self.execute('dry-run')
        result,_=self.backup(bad_restore=True)
        self.assertTrue(result['archive_created']);self.assertFalse(result['restore_verified']);self.assertEqual(result['exit_code'],2)

    def test_passphrase_only_in_inherited_fd(self):
        with (self.root/'log').open('w') as log:
            r=FdBorg(sys.executable,{'PATH':'/usr/bin:/bin'},'synthetic-secret',log,log.fileno())
            code="import os; f=int(os.environ['BORG_PASSPHRASE_FD']); assert os.read(f,1024)==b'synthetic-secret'; assert 'BORG_PASSPHRASE' not in os.environ; print('ok')"
            result=r.run(['-c',code],capture=True)
            self.assertEqual(result.returncode,0);self.assertEqual(result.stdout.strip(),'ok')
        self.assertNotIn('synthetic-secret',(self.root/'log').read_text())


if __name__=='__main__':unittest.main()
