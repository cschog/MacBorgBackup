"""Offline editor checks in disposable project profiles; no real user profile writes."""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg import onboarding as editor
from macborg.config import load,ConfigError

class EditorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mb05-',dir='/private/tmp');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/'engine/python').mkdir(parents=True)
        (self.root/'engine/python/macborg-config.py').touch()
        self.config=load(ROOT/'config/examples/home-only/host.json')
        self.path=self.root/'config'/self.config['host']/'host.json';self.path.parent.mkdir(parents=True)
        for name in editor.FILES[1:]:shutil.copyfile(ROOT/'config/examples/home-only'/name,self.path.parent/name)
        self.path.write_text(json.dumps(self.config))
    def values(self):
        r=editor.read(self.root,self.path)
        return {'revision':r['revision'],'repository_id':'','ssh_key_path':'','repository_confirmed':False,
                'repository_reference':'','guard_confirmed':False,'guard_reference':'','server_volume_uuid':''}
    def test_roundtrip_partial_draft(self):
        v=self.values();v['repository_id']='a'*64
        result=editor.save(self.root,self.path,v)
        self.assertTrue(result['ok']);self.assertEqual(result['repository_id'],'a'*64)
        self.assertFalse(load(self.path)['repository']['guard_verified'])
        self.assertNotEqual(v['revision'],result['revision'])
    def test_full_review(self):
        v=self.values();v.update(repository_id='b'*64,ssh_key_path='/Users/demo/.ssh/existing',repository_confirmed=True,
            repository_reference='Independent admin record, 2026-12-02',guard_confirmed=True,
            guard_reference='Server guard reviewed, 2026-12-02',server_volume_uuid='590e524b-8df1-4898-b254-fa0315a455db')
        editor.save(self.root,self.path,v)
        self.assertTrue(load(self.path)['repository']['guard_verified'])
    def test_invalid_is_atomic(self):
        for changes in [{'repository_id':'bad'},{'ssh_key_path':'relative'}, {'repository_confirmed':True},
                        {'guard_confirmed':True}, {'repository_reference':'password=secret'},
                        {'server_volume_uuid':'invalid'}, {'repository_confirmed':'true'}, {'extra':True}]:
            with self.subTest(changes=changes):
                v=self.values();v.update(changes);before=self.path.read_bytes()
                with self.assertRaises((ValueError,OSError)):editor.save(self.root,self.path,v)
                self.assertEqual(self.path.read_bytes(),before)
    def test_optimistic_conflict(self):
        v=self.values();self.path.write_text(self.path.read_text()+'\n')
        with self.assertRaisesRegex(ValueError,'inzwischen'):editor.save(self.root,self.path,v)
    def test_rule_conflict(self):
        v=self.values();p=self.path.parent/'excludes.txt';p.write_text(p.read_text()+'\n# external edit\n')
        with self.assertRaisesRegex(ValueError,'inzwischen'):editor.save(self.root,self.path,v)
    def test_symlink_profile_rejected(self):
        other=self.root/'other.json';self.path.rename(other);self.path.symlink_to(other)
        with self.assertRaises(ValueError):editor.read(self.root,self.path)
    def test_symlink_rules_rejected(self):
        rules=self.path.parent/'excludes.txt';other=self.root/'rules';rules.rename(other);rules.symlink_to(other)
        with self.assertRaises(ValueError):editor.read(self.root,self.path)
    def test_unsafe_file_rejected(self):
        self.path.chmod(0o666)
        with self.assertRaises(ValueError):editor.read(self.root,self.path)
    def test_concurrent_editor_rejected(self):
        import fcntl
        v=self.values();before=self.path.read_bytes()
        with (self.path.parent/'.profile.lock').open('r+') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):editor.save(self.root,self.path,v)
        self.assertEqual(self.path.read_bytes(),before)
    def test_external_profile_rejected(self):
        with self.assertRaises(ValueError):editor.read(self.root/'sub',self.path)
    def test_unsafe_directory_rejected(self):
        self.path.parent.chmod(0o777)
        with self.assertRaises(ValueError):editor.read(self.root,self.path)
    def test_lock_symlink_rejected(self):
        (self.path.parent/'.profile.lock').symlink_to(self.path)
        with self.assertRaises(OSError):editor.read(self.root,self.path)
    def test_foreign_user_no_discovery(self):
        result=editor.discover(self.root,self.path)
        self.assertEqual(result['hints'],[]);self.assertIn('anderen Benutzer',result['note'])
    def test_discovery_does_not_confirm_or_write(self):
        import pwd
        fake=pwd.struct_passwd(('example',None,os.getuid(),0,'',str(self.root),''))
        self.config.update(user='example',home=str(self.root));self.path.write_text(json.dumps(self.config))
        cache=self.root/'.config/borg/security'/('c'*64);cache.mkdir(parents=True)
        (cache/'location').write_text(self.config['repository']['url']+'\n')
        before=self.path.read_bytes()
        with patch.object(editor.pwd,'getpwuid',return_value=fake):r=editor.discover(self.root,self.path)
        self.assertEqual([x['value'] for x in r['hints']],['c'*64]);self.assertFalse(r['repository_confirmed'])
        self.assertEqual(self.path.read_bytes(),before)
        (cache/'location').unlink();(cache/'location').symlink_to(self.path)
        with patch.object(editor.pwd,'getpwuid',return_value=fake):self.assertEqual(editor.discover(self.root,self.path)['hints'],[])
    def test_guard_flags_fail_closed(self):
        v=self.values();editor.save(self.root,self.path,v)
        c=json.loads(self.path.read_text());c['repository']['guard_verified']=True;self.path.write_text(json.dumps(c))
        with self.assertRaisesRegex(ValueError,'disagree'):load(self.path)
    @unittest.skipUnless(sys.platform == 'darwin', 'macOS system alias')
    def test_foundation_tmp_alias(self):
        alias=Path('/tmp')/self.root.relative_to('/private/tmp')
        self.assertTrue(editor.read(alias,alias/self.path.relative_to(self.root))['ok'])
    def test_root_rejected(self):
        with patch.object(editor.os,'getuid',return_value=0):
            with self.assertRaisesRegex(ValueError,'never root'):editor.read(self.root,self.path)

if __name__=='__main__':unittest.main()
