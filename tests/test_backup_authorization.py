"""Authorization preflight never starts backup or grants review implicitly."""
import importlib.util
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
import macborg  # Bind tests to the working tree before loading the production helper.
spec=importlib.util.spec_from_file_location('backup_authorization',ROOT/'installer/authorize-backup.py')
auth=importlib.util.module_from_spec(spec);spec.loader.exec_module(auth)

class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)
        self.ready={'can_dry_run':True,'release_id':'0.7.2-test','config_digest':'a'*64}
        self.status={'schema_version':1,'host':'Merlin','mode':'--dry-run','phase':'finished','exit_code':0,
                     'release_id':'0.7.2-test','config_digest':'a'*64,'warnings':[]}
    def execute(self):
        (self.state/'status.json').write_text(json.dumps(self.status))
        with patch.object(auth.os,'getuid',return_value=502),patch.object(auth,'inspect_installation',return_value=self.ready),patch.object(auth,'load',return_value={'host':'Merlin','state_dir':str(self.state)}),patch.object(auth,'ensure_quiet') as quiet:
            calls=[]
            auth.authorize(lambda args,**kwargs: calls.append(args) or subprocess.CompletedProcess(args,0))
            quiet.assert_called_once()
            return calls
    def test_only_protected_authorization_command(self):
        calls=self.execute();self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][:2],['/usr/bin/osascript','-e'])
        self.assertIn('with administrator privileges',calls[0][2])
        command=shlex.split(calls[0][3])
        self.assertEqual(command[0],'/bin/bash')
        self.assertEqual(command[1],'/Library/Application Support/MacBorgBackup/versions/0.7.2-test/installer/macborg-activate.sh')
        self.assertEqual(command[2:],['authorize-backup','--hardware-reviewed','--restore-reviewed','--legacy-reviewed'])
    def test_failed_or_outdated_test_blocks_authorization(self):
        for field,value in [('exit_code',77),('release_id','old'),('config_digest','b'*64),('mode','--check'),('warnings',['warning']),('deferred',True)]:
            with self.subTest(field=field):
                original=dict(self.status);self.status[field]=value
                with self.assertRaises(auth.CommandError):self.execute()
                self.status=original
    def test_cancelled_native_dialog_is_failure(self):
        (self.state/'status.json').write_text(json.dumps(self.status))
        with patch.object(auth.os,'getuid',return_value=502),patch.object(auth,'inspect_installation',return_value=self.ready),patch.object(auth,'load',return_value={'host':'Merlin','state_dir':str(self.state)}),patch.object(auth,'ensure_quiet'):
            with self.assertRaisesRegex(auth.CommandError,'cancelled'):
                auth.authorize(lambda args,**kwargs: subprocess.CompletedProcess(args,1,stderr='User cancelled'))
    def test_invalid_release_blocks_authorization(self):
        self.ready['release_id']='../escape'
        with self.assertRaises(auth.CommandError):self.execute()
    def test_unready_installation_blocks_authorization(self):
        self.ready['can_dry_run']=False
        with self.assertRaises(auth.CommandError):self.execute()

if __name__=='__main__':unittest.main()
