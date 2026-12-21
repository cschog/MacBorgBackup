"""Commissioning uses disposable files and injected launchctl/install commands."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg import legacy,commissioning,restore
from macborg.config import load
from macborg.system import Runner,Result,CommandError

class LegacyRunner:
    def __init__(self,loaded=False,running=False,disabled=True):self.loaded=loaded;self.running=running;self.disabled=disabled;self.calls=[]
    def run(self,args,**kwargs):
        self.calls.append(args)
        if args[1]=='print':return Result(0,'state = '+('running' if self.running else 'not running')+'\n') if self.loaded else Result(113,'','Could not find service "old.backup"')
        return Result(0,'"old.backup" => '+('disabled' if self.disabled else 'enabled'))

class Spec06Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb06-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.c={'legacy':{'services':[{'domain':'gui','label':'old.backup'}],'lock_paths':[str(self.root/'old.lock')]},'state_dir':str(self.root/'state'),'host':'ExampleMac'}
    def test_quiet_legacy(self):self.assertTrue(legacy.ensure_quiet(self.c,LegacyRunner())['quiet'])
    def test_loaded_idle_blocks(self):
        with self.assertRaises(CommandError):legacy.ensure_quiet(self.c,LegacyRunner(loaded=True))
    def test_enabled_unloaded_blocks(self):
        with self.assertRaises(CommandError):legacy.ensure_quiet(self.c,LegacyRunner(disabled=False))
    def test_stale_lock_blocks(self):
        (self.root/'old.lock').mkdir()
        with self.assertRaises(CommandError):legacy.ensure_quiet(self.c,LegacyRunner())
    def test_unknown_launchctl_error_blocks(self):
        class Error(LegacyRunner):
            def run(self,args,**kwargs):return Result(1,'','permission denied')
        with self.assertRaises(CommandError):legacy.ensure_quiet(self.c,Error())
    def test_pause_never_kills_running_service(self):
        calls=[]
        with self.assertRaises(CommandError):commissioning.pause_legacy(self.c,LegacyRunner(True,True),calls.append)
        self.assertEqual(calls,[])
    def test_pause_records_then_disables_and_unloads(self):
        runner=LegacyRunner(True,False,False);calls=[]
        def run(args):
            self.assertTrue((self.root/'state/legacy-before-commissioning.json').exists());calls.append(args)
            if 'disable' in args:runner.disabled=True
            if 'bootout' in args:runner.loaded=False
        commissioning.pause_legacy(self.c,runner,run)
        self.assertEqual([x[-2] for x in calls],['disable','bootout']);self.assertFalse(any('kill' in x for row in calls for x in row))
    def test_resume_preserves_original_legacy_state(self):
        runner=LegacyRunner(True,False,False)
        def run(args):
            if 'disable' in args:runner.disabled=True
            if 'bootout' in args:runner.loaded=False
        commissioning.pause_legacy(self.c,runner,run)
        record=self.root/'state/legacy-before-commissioning.json'
        original=record.read_bytes()
        commissioning.pause_legacy(self.c,runner,run)
        self.assertEqual(record.read_bytes(),original)
    def test_race_running_after_disable_does_not_bootout(self):
        runner=LegacyRunner(True,False,False);calls=[]
        def run(args):calls.append(args);runner.disabled=True;runner.running=True
        with self.assertRaises(CommandError):commissioning.pause_legacy(self.c,runner,run)
        self.assertEqual(len(calls),1);self.assertEqual(calls[0][-2],'disable')
    def restore_connection(self,body=b'hello',entries=None):
        file=self.root/'reference';file.write_bytes(body)
        class Capture:
            def capture_stdout(inner,*args,**kwargs):return '\n'.join(json.dumps(x) for x in (entries if entries is not None else [{'path':'Users/example/file','type':'-','size':len(body)}]))
        class Connection:
            r=Capture();env={};c={'programs':{'borg':'/test/borg'},'repository':{'url':'/test/repo'}}
            def digest(inner,archive,member,limit):return hashlib.sha256(body).hexdigest(),len(body)
        return Connection(),file
    def test_restore_hash(self):
        connection,file=self.restore_connection();r=restore.verify(connection,'Archive','Users/example/file',file)
        self.assertTrue(r['verified']);self.assertEqual(r['bytes'],5);self.assertEqual(file.read_bytes(),b'hello')
    def test_restore_exact_regular_metadata_required(self):
        for entries in [[],[{'path':'Users/example/file','type':'d','size':5}],[{'path':'wrong','type':'-','size':5}],[{'path':'Users/example/file','type':'-','size':4}],[{'path':'Users/example/file','type':'-','size':5}]*2]:
            connection,file=self.restore_connection(entries=entries)
            with self.assertRaises(CommandError):restore.verify(connection,'Archive','Users/example/file',file)
    def test_restore_mismatch(self):
        connection,file=self.restore_connection();connection.digest=lambda *args:('0'*64,5)
        with self.assertRaisesRegex(CommandError,'mismatch'):restore.verify(connection,'Archive','Users/example/file',file)
    def test_restore_symlink_rejected(self):
        connection,file=self.restore_connection();link=self.root/'link';link.symlink_to(file)
        with self.assertRaises(ValueError):restore.verify(connection,'Archive','Users/example/file',link)
    def test_restore_path_archive_rejected(self):
        connection,file=self.restore_connection()
        for archive,member in [('x::y','Users/example/file'),('x','../bad'),('x','/absolute'),('x','pf:injected'),('x','double//slash')]:
            with self.assertRaises(ValueError):restore.verify(connection,archive,member,file)
    def test_restore_reference_change_rejected(self):
        connection,file=self.restore_connection()
        def change(*args):file.write_bytes(b'other');return hashlib.sha256(b'hello').hexdigest(),5
        connection.digest=change
        with self.assertRaisesRegex(CommandError,'Reference changed'):restore.verify(connection,'Archive','Users/example/file',file)
    def test_bounded_metadata(self):
        with self.assertRaisesRegex(CommandError,'exceeds'):Runner().capture_stdout([sys.executable,'-c','print("x"*10000)'],env={},limit=100)
    def test_metadata_deadline(self):
        with self.assertRaisesRegex(CommandError,'timed out'):Runner().capture_stdout([sys.executable,'-c','import time;time.sleep(30)'],env={},timeout=0.1)
    def test_development_restore_refused(self):
        with self.assertRaises(CommandError):restore.execute(load(ROOT/'config/examples/home-only/host.json'),ROOT/'config/examples/home-only/host.json','Archive','some/file',self.root/'file')
    def make_package(self):
        c=load(ROOT/'config/examples/home-only/host.json');p=self.root/'config'/c['host']/'host.json';p.parent.mkdir(parents=True)
        p.write_text(json.dumps(c))
        for name in ('includes.txt','excludes.txt'):shutil.copyfile(ROOT/'config/examples/home-only'/name,p.parent/name)
        directory=self.root/'releases';directory.mkdir();release='0.6.0-test';package=directory/f'MacBorgBackup-{c["host"]}-{release}.pkg';package.write_bytes(b'synthetic-not-an-installer')
        launcher=directory/f'Start-{c["host"]}-Manual.command';launcher.write_text('synthetic')
        value={'schema_version':1,'host':c['host'],'package':package.name,'release_id':release,'sha256':commissioning.sha256(package),'launcher_sha256':commissioning.sha256(launcher),'profile_files':{n:commissioning.sha256(p.parent/n) for n in ('host.json','includes.txt','excludes.txt')}}
        package.with_suffix('.review.json').write_text(json.dumps({'operational_ready':True,'release_id':release,'sha256':value['sha256']}))
        (directory/f'MacBorgBackup-{c["host"]}-manual.json').write_text(json.dumps(value));return p,package,launcher
    def test_package_snapshot(self):
        p,package,launcher=self.make_package();self.assertEqual(commissioning.package_for(self.root,p)[2],package)
        p.write_text(p.read_text()+'\n')
        with self.assertRaisesRegex(ValueError,'changed'):commissioning.package_for(self.root,p)
    def test_package_tamper(self):
        p,package,launcher=self.make_package();package.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'SHA256'):commissioning.package_for(self.root,p)
    def test_launcher_tamper(self):
        p,package,launcher=self.make_package();launcher.write_text('changed')
        with self.assertRaisesRegex(ValueError,'launcher'):commissioning.package_for(self.root,p)
    def test_report_success_metadata_and_persistence(self):
        p,package,_=self.make_package()
        review=package.with_suffix('.review.json');value=json.loads(review.read_text())
        value.update(app_version='0.6.1',engine_version='1.0.0-spec06');review.write_text(json.dumps(value))
        config=load(p)
        with patch.object(commissioning,'operational_issues',return_value=[]),patch.object(commissioning.os,'getuid',return_value=os.stat(self.root).st_uid),patch.object(commissioning.pwd,'getpwuid') as user,patch.object(commissioning.Path,'home',return_value=Path(config['home'])),patch.object(commissioning.subprocess,'run') as command:
            user.return_value.pw_name=config['user'];command.return_value.returncode=0;command.return_value.stdout=config['host']
            result=commissioning.report(self.root,p)
        self.assertTrue(result['can_start']);self.assertTrue(result['profile_match'])
        self.assertEqual(result['sha256'],commissioning.sha256(package));self.assertEqual(result['engine_version'],'1.0.0-spec06')
        self.assertEqual(result['app_version'],'0.6.1');self.assertTrue(result['checked_at'])
        records=list((self.root/'app/Logs').glob('*.json'));self.assertEqual(len(records),1)
        self.assertEqual(json.loads(records[0].read_text()),result)
    def test_report_tamper_is_persisted_failure(self):
        p,package,_=self.make_package();package.write_bytes(b'changed')
        result=commissioning.report(self.root,p)
        self.assertFalse(result['can_start']);self.assertIn('SHA256',';'.join(result['issues']))
        self.assertEqual(len(list((self.root/'app/Logs').glob('*.json'))),1)
    def test_report_unknown_engine_is_not_invented(self):
        p,_,_=self.make_package();result=commissioning.report(self.root,p)
        self.assertIsNone(result['engine_version'])
    def test_report_persistence_error_blocks_start(self):
        p,_,_=self.make_package()
        with patch.object(commissioning,'private_directory',side_effect=OSError('read only')):
            result=commissioning.report(self.root,p)
        self.assertFalse(result['can_start']);self.assertIn('read only',';'.join(result['issues']))
    def test_install_only_without_prompts_or_backup_operations(self):
        c={'host':'ExampleMac','state_dir':str(self.root/'state')}
        calls=[]
        def no_prompt(_):raise AssertionError('No interactive questions expected')
        with patch.object(commissioning,'report',return_value={'can_start':True}),patch.object(commissioning,'package_for',return_value=(c,{'release_id':'test','sha256':'a'*64},self.root/'test.pkg',self.root/'start.command')),patch.object(commissioning,'pause_legacy') as pause,patch.object(commissioning,'inspect_installation',return_value={'integrity':False}):
            commissioning.interactive(self.root,'ExampleMac',no_prompt,calls.append)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][1],'/usr/sbin/installer')
        self.assertEqual(calls[1][1],'/bin/bash')
        self.assertTrue(str(calls[1][2]).startswith('/Library/Application Support/MacBorgBackup/versions/'))
        self.assertEqual(calls[1][-1],'activate');pause.assert_not_called()
    def test_matching_installation_needs_no_commands(self):
        c={'host':'ExampleMac','state_dir':str(self.root/'state')};calls=[]
        with patch.object(commissioning,'report',return_value={'can_start':True}),patch.object(commissioning,'package_for',return_value=(c,{'release_id':'test','sha256':'a'*64},self.root/'test.pkg',self.root/'start.command')),patch.object(commissioning,'inspect_installation',return_value={'integrity':True,'release_id':'test'}):
            commissioning.interactive(self.root,'ExampleMac',lambda _:self.fail('Unexpected prompt'),calls.append)
        self.assertEqual(calls,[])
    def test_native_install_uses_one_dialog_and_only_installs(self):
        c={'state_dir':str(self.root/'state')};calls=[]
        package=self.root/'test.pkg';package.write_bytes(b'checked package')
        staged_paths=[]
        def native(args,**kwargs):
            import shlex
            staged=Path(shlex.split(args[3])[2]);staged_paths.append(staged)
            self.assertEqual(staged.read_bytes(),package.read_bytes())
            self.assertEqual(staged.parent.parent,Path('/private/tmp'))
            calls.append(args);return subprocess.CompletedProcess(args,0,stdout='',stderr='')
        with patch.object(commissioning,'report',return_value={'can_start':True}),patch.object(commissioning,'package_for',return_value=(c,{'release_id':'test','sha256':commissioning.sha256(package)},self.root/'test.pkg',self.root/'start.command')),patch.object(commissioning,'inspect_installation',return_value={'integrity':False}),patch.object(commissioning,'ensure_quiet') as quiet:
            commissioning.install_gui(self.root,'Merlin',run=native)
        quiet.assert_called_once();self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][:2],['/usr/bin/osascript','-e'])
        self.assertIn('with administrator privileges',calls[0][2])
        self.assertIn('/usr/sbin/installer',calls[0][3]);self.assertIn(' activate',calls[0][3])
        self.assertNotIn('authorize-backup',calls[0][3]);self.assertNotIn('--dry-run',calls[0][3])
        self.assertFalse(staged_paths[0].exists())
    def test_native_install_readiness_failure_never_prompts(self):
        calls=[]
        with patch.object(commissioning,'report',return_value={'can_start':False,'issues':['Invalid package']}):
            with self.assertRaisesRegex(CommandError,'Invalid package'):
                commissioning.install_gui(self.root,'Merlin',run=lambda *args,**kwargs:calls.append(args))
        self.assertEqual(calls,[])
    def test_package_excludes_finder_metadata_before_hashing(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('build_spec06',ROOT/'installer/build-release.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        source=self.root/'source';source.mkdir()
        for name in ('engine','installer','config'):
            shutil.copytree(ROOT/name,source/name,ignore=shutil.ignore_patterns('build','__pycache__','*.pyc'))
        (source/'engine/.DS_Store').write_bytes(b'synthetic finder metadata')
        (source/'engine/._metadata').write_bytes(b'synthetic appledouble')
        module.ROOT=source
        output=module.assemble(source/'config/examples/merlin-shell/host.json',self.root/'out',build_package=False)
        self.assertFalse((output/'engine/.DS_Store').exists())
        self.assertFalse((output/'engine/._metadata').exists())
        sums=(output/'SHA256SUMS').read_text()
        self.assertNotIn('.DS_Store',sums);self.assertNotIn('._metadata',sums)
    def test_confirmation_aborts(self):
        with self.assertRaises(CommandError):commissioning.confirm('No operations','YES',lambda _:'no')

if __name__=='__main__':unittest.main()
