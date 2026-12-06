"""Deployment and activation tests use only synthetic configs and copied scripts."""
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.config import load
from macborg.deployment import inspect_installation, require_runtime, sha256, trusted
from macborg.system import CommandError, environment

class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb03-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.install=self.root/'install';self.install.mkdir()
        for name in ('engine/python/macborg','engine/scripts','engine/merlin','bin','config'):(self.install/name).mkdir(parents=True,exist_ok=True)
        self.c=load(ROOT/'config/examples/home-only/host.json')
        self.c['repository'].update(id='a'*64,guard_verified=True)
        key=self.root/'existing-key';key.write_text('synthetic');key.chmod(0o600)
        self.c['ssh']['key_path']=str(key)
        program=self.root/'borg';program.write_text('# synthetic');program.chmod(0o755)
        self.c['programs']['borg']=str(program)
        self.c.update(state_dir=str(self.root/'state'),log_dir=str(self.root/'logs'))
        for name in ('host.json','includes.txt','excludes.txt'):
            if name=='host.json':(self.install/'config'/name).write_text(json.dumps(self.c))
            else:shutil.copyfile(ROOT/'config/examples/home-only'/name,self.install/'config'/name)
        shutil.copyfile(ROOT/'config/schema.json',self.install/'config/schema.json')
        for name in ('engine/python/macborg-agent.py','engine/python/macborg/deployment.py','engine/merlin/core.sh','engine/merlin/agent.sh','engine/merlin/snapshot.sh','config/core-profile.sh','config/core-includes.txt','config/core-excludes.txt','bin/macborg-snapshot'):
            (self.install/name).write_text('# synthetic\n')
        (self.install/'bin/macborg-snapshot').chmod(0o755)
        self.policy=self.root/'policy';self.policy.write_text('synthetic policy');self.policy.chmod(0o440)
        self.accept={'schema_version':1,'release_id':'test-release','config_digest':sha256(self.install/'config/host.json'),
                     'hardware_reviewed':False,'restore_reviewed':False,'legacy_reviewed':False,'backup_authorized':False}
        self.receipt={'schema_version':1,'release_id':'test-release','config_digest':self.accept['config_digest'],
                      'files':{str(p.relative_to(self.install)):sha256(p) for d in ('engine','bin','config') for p in (self.install/d).rglob('*') if p.is_file()}}
        version=self.install/'versions/test-release'
        version.mkdir(parents=True)
        for name in ('engine','bin','config'):shutil.copytree(self.install/name,version/name)
        self.write_receipts()
    def write_receipts(self):
        (self.install/'installation.json').write_text(json.dumps(self.receipt))
        (self.install/'acceptance.json').write_text(json.dumps(self.accept))
    def fixture_trust(self,path,owner):
        path=Path(path)
        for node in [path,*path.parents]:
            if not node.is_relative_to(self.root):break
            info=node.lstat()
            if stat.S_ISLNK(info.st_mode) or info.st_uid!=owner or info.st_mode&0o022:raise CommandError('Unsafe fixture path')
    def report(self,identity=None):
        return inspect_installation(self.install/'config/host.json',root=self.install,policy=self.policy,owner=os.getuid(),
                                    identity=identity or (self.c['user'],self.c['home']),trust=self.fixture_trust)
    def test_inactive_installation(self):
        (self.install/'installation.json').unlink();r=self.report()
        self.assertFalse(r['installed']);self.assertFalse(r['can_backup'])
    def test_staged_gates(self):
        r=self.report();self.assertTrue(r['can_check']);self.assertTrue(r['can_dry_run']);self.assertFalse(r['can_backup'])
        self.assertEqual(len(r['checks']),3)
    def test_reviewed_installation(self):
        for key in ('hardware_reviewed','restore_reviewed','legacy_reviewed','backup_authorized'):self.accept[key]=True
        self.write_receipts();self.assertTrue(self.report()['can_backup'])
    def test_review_binding(self):
        self.accept['config_digest']='b'*64;self.write_receipts();self.assertFalse(self.report()['can_backup'])
    def test_review_release_binding(self):
        self.accept['release_id']='old';self.write_receipts();self.assertFalse(self.report()['can_backup'])
    def test_tampered_code(self):
        (self.install/'engine/python/macborg-agent.py').write_text('changed')
        r=self.report();self.assertFalse(r['integrity']);self.assertFalse(r['can_check'])
    def test_tampered_immutable_version(self):
        (self.install/'versions/test-release/engine/python/macborg-agent.py').write_text('changed')
        self.assertFalse(self.report()['can_check'])
    def test_unknown_code_file(self):
        (self.install/'engine/python/extra.py').write_text('unexpected')
        self.assertFalse(self.report()['integrity'])
    def test_missing_code(self):
        (self.install/'engine/python/macborg-agent.py').unlink();self.assertFalse(self.report()['can_check'])
    def test_writable_file(self):
        (self.install/'engine/python/macborg-agent.py').chmod(0o666);self.assertFalse(self.report()['can_check'])
    def test_symlink(self):
        path=self.install/'engine/python/macborg-agent.py';path.unlink();path.symlink_to(self.policy)
        self.assertFalse(self.report()['can_check'])
    def test_maintenance(self):
        (self.install/'.maintenance').mkdir();self.assertFalse(self.report()['can_check'])
    def test_wrong_user(self):self.assertFalse(self.report(identity=('other','/Users/other'))['can_check'])
    def test_policy_mode(self):
        self.policy.chmod(0o644);r=self.report();self.assertTrue(r['can_check']);self.assertFalse(r['can_dry_run'])
    def test_open_config(self):
        self.c['repository']['id']=None
        path=self.install/'config/host.json';path.write_text(json.dumps(self.c))
        self.receipt['files']['config/host.json']=sha256(path);self.receipt['config_digest']=sha256(path);self.write_receipts()
        self.assertFalse(self.report()['can_check'])
    def test_development_operational_cli_refused(self):
        with self.assertRaises(CommandError):require_runtime(self.install/'config/host.json','--check')
    def test_traversal_in_manifest(self):
        self.receipt['files']['../outside']='a'*64;self.write_receipts();self.assertFalse(self.report()['can_check'])
    def test_insecure_key_permissions(self):
        Path(self.c['ssh']['key_path']).chmod(0o644);self.assertFalse(self.report()['can_check'])
    def test_missing_user_program(self):
        Path(self.c['programs']['borg']).unlink();self.assertFalse(self.report()['can_check'])
    def test_inherited_shell_hooks_removed(self):
        from unittest.mock import patch
        with patch.dict(os.environ,{'BASH_ENV':'evil','ENV':'evil','CDPATH':'evil','SHELLOPTS':'evil'}):
            env=environment();self.assertFalse({'BASH_ENV','ENV','CDPATH','SHELLOPTS'}&env.keys())
    def test_readiness_cli_is_offline(self):
        p=subprocess.run([sys.executable,str(ROOT/'engine/python/macborg-readiness.py'),'--config',str(self.install/'config/host.json')],capture_output=True,check=True)
        data=json.loads(p.stdout);self.assertTrue(data['profile_valid']);self.assertEqual(data['installed'],Path('/Library/Application Support/MacBorgBackup/installation.json').is_file())

FAKE=r'''import json,os,shutil,subprocess,sys
from pathlib import Path
name=Path(sys.argv[0]).name;args=sys.argv[1:];root=Path(os.environ['FAKE_ROOT'])
with (root/'calls.jsonl').open('a') as f:f.write(json.dumps([name,*args])+'\n')
if name=='id':print(os.getuid())
elif name=='scutil':print('ExampleMac')
elif name=='visudo':sys.exit(1 if (root/'fail-visudo').exists() and args==['-c'] else 0)
elif name=='sudo':sys.exit(0)
elif name=='install':
 dest=Path(args[-1]);shutil.copyfile(args[-2],dest);dest.chmod(0o440)
elif name=='macborg-maintenance':
 env=dict(os.environ,MACBORG_MAINTENANCE_LOCK='1');sys.exit(subprocess.run(['/bin/bash',args[2],'--locked',*args[3:]],env=env).returncode)
else:sys.exit(3)
'''

class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb03-activate-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.base=self.root/'install';self.version=self.base/'versions/test-release'
        self.version.mkdir(parents=True);self.runtime=self.root/'runtime';self.policy=self.root/'sudoers/macborgbackup';self.policy.parent.mkdir()
        for name in ('engine','bin','config','installer'):(self.version/name).mkdir()
        self.c=load(ROOT/'config/examples/home-only/host.json');self.c.update(state_dir=str(self.root/'state'),log_dir=str(self.root/'logs'))
        self.c['repository'].update(id='a'*64,guard_verified=True);self.c['ssh']['key_path']=str(self.root/'key')
        (self.version/'config/host.json').write_text(json.dumps(self.c))
        for name in ('includes.txt','excludes.txt'):shutil.copyfile(ROOT/'config/examples/home-only'/name,self.version/'config'/name)
        (self.version/'engine/marker').write_text('new version')
        (self.version/'installer/macborgbackup.sudoers').write_text('# synthetic\n')
        self.receipt={'schema_version':1,'release_id':'test-release','config_digest':sha256(self.version/'config/host.json')}
        (self.version/'installation-template.json').write_text(json.dumps(self.receipt))
        (self.version/'acceptance-template.json').write_text(json.dumps({**self.receipt,'backup_authorized':False}))
        (self.version/'manifest.json').write_text(json.dumps({'operational_ready':True}))
        self.fake=self.root/'fake';self.fake.mkdir()
        for name in ('id','scutil','visudo','sudo','install','macborg-maintenance'):
            p=(self.version/'bin'/name) if name=='macborg-maintenance' else self.fake/name
            p.write_text('#!'+sys.executable+'\n'+FAKE);p.chmod(0o755)
        script=(ROOT/'installer/macborg-activate.sh').read_text()
        script=script.replace("BASE='/Library/Application Support/MacBorgBackup'",'BASE='+repr(str(self.base)))
        script=script.replace("RUNTIME='/private/var/MacBorgBackup'",'RUNTIME='+repr(str(self.runtime)))
        script=script.replace("POLICY='/private/etc/sudoers.d/macborgbackup'",'POLICY='+repr(str(self.policy)))
        script=script.replace('/private/etc/sudoers.d/.macborgbackup-',str(self.policy.parent/'temporary-'))
        script=script.replace('[[ "$EUID" -eq 0 ]]','true')
        script=script.replace('trusted "$0"','trusted() { :; }\ntrusted "$0"',1)
        for name,parent in [('id','/usr/bin/'),('scutil','/usr/sbin/'),('visudo','/usr/sbin/'),('sudo','/usr/bin/'),('install','/usr/bin/')]:script=script.replace(parent+name+' ',str(self.fake/name)+' ')
        self.script=self.version/'installer/macborg-activate.sh';self.script.write_text(script)
        self.rehash()
    def rehash(self):
        files=sorted(p for p in self.version.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
        (self.version/'SHA256SUMS').write_text(''.join(f'{sha256(p)}  {p.relative_to(self.version)}\n' for p in files))
    def call(self,*args):
        return subprocess.run(['/bin/bash',str(self.script),*args],capture_output=True,text=True,env=dict(os.environ,FAKE_ROOT=str(self.root)))
    def okay(self,p):self.assertEqual(p.returncode,0,p.stdout+p.stderr)
    def test_activate_no_backup_authorization(self):
        self.okay(self.call('activate'))
        self.assertEqual((self.base/'engine/marker').read_text(),'new version')
        self.assertFalse(json.loads((self.base/'acceptance.json').read_text())['backup_authorized'])
        self.assertFalse((self.base/'.maintenance').exists());self.assertEqual(self.policy.stat().st_mode&0o777,0o440)
    def test_open_config_blocks_activation(self):
        (self.version/'manifest.json').write_text('{"operational_ready":false}');self.rehash()
        self.assertNotEqual(self.call('activate').returncode,0);self.assertFalse((self.base/'engine').exists())
    def test_active_snapshot_blocks_activation(self):
        (self.runtime/'session').mkdir(parents=True)
        self.assertNotEqual(self.call('activate').returncode,0);self.assertFalse((self.base/'engine').exists())
    def test_corrupt_release_blocks_activation(self):
        (self.version/'engine/marker').write_text('tampered');self.assertNotEqual(self.call('activate').returncode,0)
        self.assertFalse((self.base/'engine').exists())
    def test_unmanaged_policy_not_overwritten(self):
        self.policy.write_text('existing unrelated policy')
        self.assertNotEqual(self.call('activate').returncode,0);self.assertEqual(self.policy.read_text(),'existing unrelated policy')
    def test_failed_activation_rolls_back_first_install(self):
        (self.root/'fail-visudo').touch();self.assertNotEqual(self.call('activate').returncode,0)
        self.assertFalse((self.base/'engine').exists());self.assertFalse(self.policy.exists())
    def test_failed_upgrade_restores_previous(self):
        self.okay(self.call('activate'));(self.base/'engine/marker').write_text('previous code')
        oldpolicy=self.policy.read_text();(self.root/'fail-visudo').touch()
        self.assertNotEqual(self.call('activate').returncode,0)
        self.assertEqual((self.base/'engine/marker').read_text(),'previous code');self.assertEqual(self.policy.read_text(),oldpolicy)
    def test_review_requires_successful_bound_dry_run(self):
        self.okay(self.call('activate'))
        args=('authorize-backup','--hardware-reviewed','--restore-reviewed','--legacy-reviewed')
        self.assertNotEqual(self.call(*args).returncode,0)
        (self.root/'state').mkdir();status={**self.receipt,'mode':'--dry-run','phase':'finished','exit_code':0,'host':'ExampleMac'}
        (self.root/'state/status.json').write_text(json.dumps(status));self.okay(self.call(*args))
        self.assertTrue(json.loads((self.base/'acceptance.json').read_text())['backup_authorized'])
    def test_old_release_dry_run_not_accepted(self):
        self.okay(self.call('activate'));(self.root/'state').mkdir()
        status={**self.receipt,'release_id':'old','mode':'--dry-run','phase':'finished','exit_code':0,'host':'ExampleMac'}
        (self.root/'state/status.json').write_text(json.dumps(status))
        self.assertNotEqual(self.call('authorize-backup','--hardware-reviewed','--restore-reviewed','--legacy-reviewed').returncode,0)
    def test_production_script_refuses_user_development(self):
        p=subprocess.run(['/bin/bash',str(ROOT/'installer/macborg-activate.sh')],capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)

class NativeGatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='mb03-native-',dir='/private/tmp');cls.root=Path(cls.tmp.name)
        for name,source in [('gateway','SnapshotGateway.swift'),('maintenance','MaintenanceLock.swift')]:
            subprocess.run(['/usr/bin/xcrun','swiftc','-swift-version','6','-module-cache-path',str(cls.root/'cache'),str(ROOT/'installer/native'/source),'-o',str(cls.root/name)],check=True,capture_output=True)
        # User-only copies exercise clean exec and flock without any root execution.
        gateway=(ROOT/'installer/native/SnapshotGateway.swift').read_text()
        cls.gateway_script=cls.root/'gateway-target.sh'
        cls.gateway_script.write_text('#!/bin/bash\nprintf \'ARG=<%s>\\n\' \"$@\"\n/usr/bin/env\n')
        gateway=gateway.replace('guard geteuid() == 0 else','guard true else').replace('"/Library/Application Support/MacBorgBackup/engine/scripts/macborg-snapshot.sh"', '"'+str(cls.gateway_script)+'"')
        (cls.root/'GatewayTest.swift').write_text(gateway)
        maintenance=(ROOT/'installer/native/MaintenanceLock.swift').read_text().replace('geteuid() == 0,','geteuid() == getuid(),').replace('trusted(args[3]) else','true else')
        (cls.root/'LockTest.swift').write_text(maintenance)
        for source,target in [('GatewayTest.swift','gateway-test'),('LockTest.swift','lock-test')]:
            subprocess.run(['/usr/bin/xcrun','swiftc','-module-cache-path',str(cls.root/'cache'),str(cls.root/source),'-o',str(cls.root/target)],check=True,capture_output=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_gateway(self,*args):return subprocess.run([str(self.root/'gateway'),*args],capture_output=True).returncode
    def test_gateway_rejects_bad_action(self):self.assertEqual(self.run_gateway('shell','a'*32,'1','b'*64),64)
    def test_gateway_rejects_extra_arguments(self):self.assertEqual(self.run_gateway('begin','a'*32,'1','b'*64,'extra'),64)
    def test_gateway_rejects_bad_token(self):self.assertEqual(self.run_gateway('begin','../../file','1','b'*64),64)
    def test_gateway_rejects_bad_pid(self):self.assertEqual(self.run_gateway('begin','a'*32,'-1','b'*64),64)
    def test_gateway_rejects_bad_digest(self):self.assertEqual(self.run_gateway('begin','a'*32,'1','b'*63),64)
    def test_valid_protocol_still_requires_root(self):
        self.assertNotEqual(os.geteuid(),0);self.assertEqual(self.run_gateway('probe','a'*32,'1','b'*64),77)
    def test_maintenance_refuses_standard_user(self):
        p=subprocess.run([str(self.root/'maintenance'),'/any/lock','501','/any/script'],capture_output=True)
        self.assertEqual(p.returncode,2)

    def test_gateway_forwards_exact_protocol_arguments(self):
        env=dict(os.environ,SUDO_UID=str(os.getuid()))
        args=['recover','a'*32,'123','b'*64]
        p=subprocess.run([str(self.root/'gateway-test'),*args],env=env,capture_output=True,text=True,check=True)
        self.assertEqual(p.stdout.splitlines()[:4],['ARG=<'+x+'>' for x in args])
        self.assertEqual(self.run_gateway('--dry-run','a'*32,'123','b'*64),64)

    def test_gateway_exec_has_fresh_environment(self):
        marker=self.root/'evil-marker';hook=self.root/'bash-hook';hook.write_text('touch '+str(marker)+'\n')
        env=dict(os.environ,SUDO_UID=str(os.getuid()),BASH_ENV=str(hook),ENV=str(hook),UNSAFE_EXTRA='bad')
        p=subprocess.run([str(self.root/'gateway-test'),'probe','a'*32,'1','b'*64],env=env,capture_output=True,text=True,check=True)
        self.assertFalse(marker.exists());self.assertNotIn('UNSAFE_EXTRA',p.stdout);self.assertNotIn('BASH_ENV',p.stdout)
        self.assertIn('SUDO_UID='+str(os.getuid()),p.stdout)
    def test_maintenance_obeys_existing_engine_lock(self):
        lock_path=self.root/'engine.lock';lock_path.touch()
        from macborg.status import lock
        script=self.root/'safe-maintenance.sh';script.write_text('#!/bin/bash\necho safe\n')
        # macborg.status uses engine.lock in this same directory.
        with lock(self.root):
            p=subprocess.run([str(self.root/'lock-test'),str(lock_path),str(os.getuid()),str(script)],capture_output=True)
            self.assertNotEqual(p.returncode,0)
        p=subprocess.run([str(self.root/'lock-test'),str(lock_path),str(os.getuid()),str(script)],capture_output=True,text=True,check=True)
        self.assertIn('safe',p.stdout)
    def test_maintenance_lock_survives_exec(self):
        lock_path=self.root/'inherited.lock';lock_path.touch()
        script=self.root/'inspect-lock.sh'
        check="import fcntl,sys;f=open(sys.argv[1]);fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)"
        script.write_text('#!/bin/bash\n'+str(Path(sys.executable))+" -c '"+check+"' "+str(lock_path)+' 2>/dev/null && exit 5\necho inherited-lock-held\n')
        p=subprocess.run([str(self.root/'lock-test'),str(lock_path),str(os.getuid()),str(script)],capture_output=True,text=True,check=True)
        self.assertIn('inherited-lock-held',p.stdout)

class ReleasePackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='mb03-package-',dir='/private/tmp');cls.root=Path(cls.tmp.name)
        spec=importlib.util.spec_from_file_location('release_builder',ROOT/'installer/build-release.py')
        cls.builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.builder)
        cls.package=cls.builder.assemble(ROOT/'config/examples/merlin-shell/host.json',cls.root/'out')
        cls.expanded=cls.root/'expanded'
        subprocess.run(['/usr/sbin/pkgutil','--expand-full',str(cls.package),str(cls.expanded)],check=True,capture_output=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_core_gateway_rejects_old_protocol_and_unprivileged_calls(self):
        binary=next(self.expanded.rglob('macborg-snapshot'))
        old=subprocess.run([str(binary),'begin','0'*32,'1','a'*64],capture_output=True)
        self.assertEqual(old.returncode,64)
        valid=subprocess.run([str(binary),'backup','0'*32,'1','a'*64],capture_output=True)
        self.assertEqual(valid.returncode,77)
    def test_payload_contains_derived_core_and_generated_profile(self):
        profile=next(self.expanded.rglob('core-profile.sh'))
        core=next(self.expanded.rglob('core.sh'))
        self.assertIn('EXPECTED_SOURCES=28',profile.read_text())
        self.assertIn('engine/merlin/snapshot.sh',core.read_text())
        self.assertTrue(list(self.expanded.rglob('fallback.py')))
    def test_strict_build_rejects_open_profile(self):
        with self.assertRaises(ValueError):self.builder.assemble(ROOT/'config/examples/merlin-shell/host.json',self.root/'strict',strict=True)
    def test_review_marks_inactive_unsigned_package(self):
        report=json.loads(self.package.with_suffix('.review.json').read_text())
        self.assertFalse(report['operational_ready']);self.assertFalse(report['signed'])
        self.assertEqual(len(report['issues']),3);self.assertEqual(report['sha256'],sha256(self.package))
    def test_payload_is_only_versioned_staging(self):
        p=subprocess.run(['/usr/sbin/pkgutil','--payload-files',str(self.package)],check=True,capture_output=True,text=True)
        paths=p.stdout.splitlines()
        self.assertTrue(any('/versions/' in x and x.endswith('/bin/macborg-snapshot') for x in paths))
        for path in paths:
            self.assertNotIn('sudoers.d/',path);self.assertNotIn('LaunchAgents/',path);self.assertNotIn('Applications/',path)
    def test_package_has_no_root_execution_scripts(self):
        import xml.etree.ElementTree as ET
        packages=list(self.expanded.rglob('PackageInfo'));self.assertTrue(packages)
        for path in packages:
            self.assertIsNone(ET.parse(path).getroot().find('scripts'))
    def test_gateway_payload_owner_is_root(self):
        bom=next(self.expanded.rglob('Bom'))
        text=subprocess.run(['/usr/bin/lsbom',str(bom)],check=True,capture_output=True,text=True).stdout
        lines=[line for line in text.splitlines() if '\t' in line and line.split('\t')[0].endswith('/bin/macborg-snapshot')]
        self.assertEqual(len(lines),1);self.assertTrue(lines[0].split('\t')[2].startswith('0/'),lines[0])

    def test_root_gateways_do_not_link_appkit(self):
        for name in ('macborg-snapshot','macborg-maintenance'):
            binary=next(self.expanded.rglob(name))
            links=subprocess.run(['/usr/bin/otool','-L',str(binary)],capture_output=True,text=True,check=True).stdout
            self.assertNotIn('AppKit.framework',links)
    def test_original_cadence_is_packaged_with_inert_template(self):
        self.assertFalse(list(self.expanded.rglob('macborg-events')))
        template=next(self.expanded.rglob('scheduler.plist'))
        value=__import__('plistlib').loads(template.read_bytes())
        self.assertEqual(value['Label'],'de.macborgbackup.scheduler')
        self.assertEqual(value['ProgramArguments'][-1],'/Library/Application Support/MacBorgBackup/engine/python/macborg-wake-dispatch.py')
        self.assertEqual(value['StartCalendarInterval'],{'Hour':5,'Minute':0})
        self.assertEqual(value['StartInterval'],900)

if __name__=='__main__':unittest.main()
