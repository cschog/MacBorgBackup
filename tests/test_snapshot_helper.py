"""Run the actual helper control flow against fake APFS tools in a sandbox.
Only the copied test script has ownership checks disabled and paths substituted.
The shipped helper keeps its fixed paths, root checks and absolute Apple tools.
"""
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

FAKE=r'''import json,os,plistlib,sys
from pathlib import Path
name=Path(sys.argv[0]).name
args=sys.argv[1:]
root=Path(os.environ['FAKE_ROOT'])
settings=json.loads((root/'settings.json').read_text())
with (root/'calls.jsonl').open('a') as f: f.write(json.dumps([name,*args])+'\n')
def emit(v):
 if settings.get('no_mounted'): v.pop('Mounted',None)
 if settings.get('not_mounted') and 'MountPoint' in v: v['Mounted']=False
 sys.stdout.buffer.write(plistlib.dumps(v))
if name=='kill': sys.exit(1 if '999999999' in args else 0)
elif name=='ps':
 if '999999999' in args: sys.exit(1)
 print(os.getuid() if args[-1]=='uid=' else 'Wed Dec 2 08:00:00 2026')
elif name=='id': print(os.getuid())
elif name=='scutil': print('ExampleMac')
elif name=='tmutil': print('Created local snapshot with date: 2026-12-02-080000')
elif name=='diskutil':
 if args[:2]==['apfs','listSnapshots']:
  entry={'SnapshotName':'com.apple.TimeMachine.2026-12-02-080000.local','SnapshotUUID':'00000000-0000-0000-0000-000000000001','SnapshotXID':48401536,'Purgeable':True}
  if settings.get('wrong_snapshot_name'): entry['SnapshotName']='com.apple.TimeMachine.2026-12-01-080000.local'
  if settings.get('missing_snapshot_name'): entry['Name']=entry.pop('SnapshotName')
  emit({'Snapshots':[] if settings.get('no_snapshot') else [entry]})
 elif args[:2]==['info','-plist']:
  point=args[-1]
  if point=='/System/Volumes/Data': emit({'MountPoint':point,'Mounted':True,'Internal':True,'FilesystemType':'apfs','DeviceIdentifier':'disk3s5'})
  elif point=='/Volumes/Extra':
   if settings.get('missing_extra'): sys.exit(1)
   emit({'MountPoint':point,'Mounted':True,'Internal':False,'FilesystemType':'apfs','DeviceIdentifier':'disk3s7','VolumeUUID':'bad' if settings.get('wrong_uuid') else '00000000-0000-0000-0000-000000000001'})
  else: emit({'MountPoint':point if (Path(point)/'.fake-mounted').exists() else '/', 'Mounted':True})
 else: sys.exit(3)
elif name=='mount_apfs':
 if settings.get('mount_fail'): sys.exit(2)
 (Path(args[-1])/'.fake-mounted').touch()
elif name=='umount':
 if settings.get('unmount_fail'): sys.exit(2)
 (Path(args[-1])/'.fake-mounted').unlink()
elif name=='mount': pass
else: sys.exit(3)
'''

class SnapshotHelperTests(unittest.TestCase):
    def setUp(self):
        if sys.platform!='darwin': self.skipTest('Apple plutil required')
        self.tmp=tempfile.TemporaryDirectory(prefix='mb-root-',dir='/private/tmp'); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.install=self.base/'install'; (self.install/'config').mkdir(parents=True)
        self.runtime=self.base/'runtime'
        self.c=json.loads((ROOT/'config/examples/home-only/host.json').read_text())
        self.c['user']=__import__('pwd').getpwuid(os.getuid()).pw_name
        self.settings={}; self.token='a'*32
        self.bin=self.base/'fake'; self.bin.mkdir()
        for name in ('diskutil','tmutil','mount_apfs','umount','scutil','id','mount','ps','kill'):
            p=self.bin/name;p.write_text('#!'+sys.executable+'\n'+FAKE);p.chmod(0o700)
        script=(ROOT/'engine/scripts/macborg-snapshot.sh').read_text()
        script=script.replace("BASE='/Library/Application Support/MacBorgBackup'",'BASE='+repr(str(self.install))).replace("RUNTIME='/private/var/MacBorgBackup'",'RUNTIME='+repr(str(self.runtime)))
        script=script.replace('[[ "$EUID" -eq 0 && "$#" -eq 4 ]]','[[ "$#" -eq 4 ]]')
        script=script.replace('trusted "$BASE/engine/scripts/macborg-snapshot.sh"','trusted() { :; }\ntrusted "$BASE/engine/scripts/macborg-snapshot.sh"')
        for name in ('diskutil','tmutil','mount_apfs','umount','scutil','id','mount','ps','kill'):
            for parent in ('/usr/sbin/','/usr/bin/','/sbin/','/bin/'):
                script=script.replace(parent+name+' ',str(self.bin/name)+' ')
        script=script.replace('/private/var/run/MacBorgBackup',str(self.base/'legacy'))
        # Avoid prefix replacement of mount_apfs by replacing only command + space.
        self.script=self.install/'engine/scripts/macborg-snapshot.sh';self.script.parent.mkdir(parents=True);self.script.write_text(script)
    def call(self,action):
        (self.install/'config/host.json').write_text(json.dumps(self.c))
        (self.base/'settings.json').write_text(json.dumps(self.settings))
        env=dict(os.environ,FAKE_ROOT=str(self.base),SUDO_UID=str(os.getuid()))
        return subprocess.run(['/bin/bash',str(self.script),action,self.token,str(os.getpid()),__import__('hashlib').sha256((self.install/'config/host.json').read_bytes()).hexdigest()],capture_output=True,text=True,env=env)
    def assert_ok(self,p): self.assertEqual(p.returncode,0,p.stdout+p.stderr)
    def extra(self,required):
        v=dict(self.c['volumes'][0]);v.update(id='extra',mountpoint='/Volumes/Extra',identity='uuid',uuid='00000000-0000-0000-0000-000000000001',required=required,archive_path='Volumes/Extra',sources=['.']);self.c['volumes'].append(v)
    def test_legacy_journal_blocks_new_runtime(self):
        legacy=self.base/'legacy/session';legacy.mkdir(parents=True)
        p=self.call('recover')
        self.assertNotEqual(p.returncode,0)
        self.assertIn('Legacy APFS journal present',p.stderr)
        self.assertFalse(self.runtime.exists())
        self.assertTrue(legacy.exists())

    def test_runtime_parent_passes_unchanged_trust_policy(self):
        script=(ROOT/'engine/scripts/macborg-snapshot.sh').read_text()
        policy=script[script.index('fail() {'):script.index('trusted "$BASE/engine/scripts')]
        p=subprocess.run(['/bin/bash','-c',policy+'\ntrusted /private/var'],capture_output=True,text=True)
        self.assert_ok(p)
        self.assertIn("RUNTIME='/private/var/MacBorgBackup'",script)
        for name in ('engine/python/macborg/snapshot.py','engine/python/macborg/agent.py','installer/macborg-activate.sh'):
            self.assertIn('/private/var/MacBorgBackup', (ROOT/name).read_text())

    def test_python_forwards_only_gateway_protocol(self):
        from unittest.mock import Mock
        sys.path.insert(0,str(ROOT/'engine/python'))
        from macborg.snapshot import Snapshots, INSTALL, HELPER
        runner=Mock()
        snapshots=Snapshots(INSTALL/'config/host.json',runner,self.token)
        snapshots.config_digest='b'*64
        snapshots.call('recover')
        runner.run.assert_called_once_with(['/usr/bin/sudo','-n',str(HELPER),'recover',self.token,str(os.getpid()),'b'*64],timeout=300)

    def test_create_mount_cleanup(self):
        p=self.call('begin');self.assert_ok(p);self.assertIn('VOLUME\t0\t',p.stdout)
        self.assert_ok(self.call('end'));self.assertFalse((self.runtime/'session').exists())
        calls=[json.loads(x) for x in (self.base/'calls.jsonl').read_text().splitlines()]
        mount=next(x for x in calls if x[0]=='mount_apfs');self.assertIn('rdonly,nobrowse',mount)
    def test_modern_plist_without_mounted(self):
        self.extra(True);self.settings['no_mounted']=True
        self.assert_ok(self.call('begin'));self.assert_ok(self.call('end'))
    def test_explicit_unmounted_rejected(self):
        self.settings['not_mounted']=True
        p=self.call('begin');self.assertNotEqual(p.returncode,0)
        self.assertIn('Mounted=false',p.stderr)
        self.assertNotIn('"tmutil"',(self.base/'calls.jsonl').read_text())
        self.assert_ok(self.call('end'))
    def test_required_mount_failure(self):
        self.settings['mount_fail']=True;self.assertNotEqual(self.call('begin').returncode,0)
        self.assert_ok(self.call('end'))
    def test_unmount_failure_preserves_journal(self):
        self.assert_ok(self.call('begin'));self.settings['unmount_fail']=True
        self.assertNotEqual(self.call('end').returncode,0);self.assertTrue((self.runtime/'session/mount-0').exists())
        self.settings['unmount_fail']=False;self.assert_ok(self.call('end'))
    def test_missing_required_snapshot(self):
        self.settings['no_snapshot']=True;self.assertNotEqual(self.call('begin').returncode,0);self.assert_ok(self.call('end'))
    def test_snapshot_name_key_required(self):
        self.settings['missing_snapshot_name']=True
        p=self.call('begin')
        self.assertEqual(p.returncode,2)
        self.assertIn('SnapshotName missing',p.stderr)
        self.assertNotIn('"mount_apfs"',(self.base/'calls.jsonl').read_text())
        self.assert_ok(self.call('end'))
    def test_other_snapshot_not_used(self):
        self.settings['wrong_snapshot_name']=True
        p=self.call('begin')
        self.assertEqual(p.returncode,2)
        self.assertIn('Required snapshot missing',p.stderr)
        self.assertNotIn('"mount_apfs"',(self.base/'calls.jsonl').read_text())
        self.assert_ok(self.call('end'))
    def test_optional_volume_absent(self):
        self.extra(False);self.settings['missing_extra']=True
        p=self.call('begin');self.assert_ok(p);self.assertNotIn('VOLUME\t1\t',p.stdout);self.assert_ok(self.call('end'))
    def test_wrong_uuid_no_snapshot_created(self):
        self.extra(True);self.settings['wrong_uuid']=True;self.assertNotEqual(self.call('begin').returncode,0)
        calls=(self.base/'calls.jsonl').read_text();self.assertNotIn('"tmutil"',calls);self.assert_ok(self.call('end'))
    def test_recover_dead_owner(self):
        self.assert_ok(self.call('begin'))
        (self.runtime/'session/pid').write_text('999999999\n')
        self.assert_ok(self.call('recover'));self.assertFalse((self.runtime/'session').exists())
    def test_recover_active_owner_refused(self):
        self.assert_ok(self.call('begin'));self.assertNotEqual(self.call('recover').returncode,0);self.assert_ok(self.call('end'))
    def test_other_token_cannot_cleanup(self):
        self.assert_ok(self.call('begin'));self.token='b'*32
        self.assertNotEqual(self.call('end').returncode,0)
        self.token='a'*32;self.assert_ok(self.call('end'))
    def test_shipped_helper_refuses_development(self):
        p=subprocess.run(['/bin/bash',str(ROOT/'engine/scripts/macborg-snapshot.sh'),'begin',self.token,str(os.getpid()),'a'*64],capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)

if __name__=='__main__': unittest.main()
