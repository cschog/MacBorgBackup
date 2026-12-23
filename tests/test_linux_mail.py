import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine/python'))
from macborg.linux_mail import report, submit, enable, test_relay, enabled, transport, key_path
from macborg.system import CommandError


class MailTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state=Path(self.temp.name)
        self.profile={'home':str(self.state),'repository':{'id':'a'*64,'url':'ssh://borg-frodo@legolas.invalid/srv/backup10/borg-frodo'}}
        self.profile_path=self.state/'host.json'
        (self.state/'known_hosts').touch(mode=0o600)
        key=key_path(self.profile)
        key.parent.mkdir(parents=True,mode=0o700)
        key.write_text('synthetic test key')
        key.chmod(0o600)
        self.backup={'run_id':'test-run','exit_code':0,'archive':'Frodo-example','automatic':True,
                     'archive_stats':{'nfiles':1234,'original_size':1230000,'compressed_size':1000000,'deduplicated_size':200000},
                     'started_at':'2026-12-22T05:00:00+00:00','finished_at':'2026-12-22T05:01:00+00:00',
                     'inventory_complete':True,'restore_verified':True,'onedrive_backup':{'archive_verified':True}}

    def activate(self):
        test_relay(self.profile,self.profile_path,self.state,sender=lambda *_:True)
        enable(self.profile,self.profile_path,self.state,confirmed=True)

    def test_preview_and_warning(self):
        payload=report(self.backup)
        self.assertEqual(payload['machine'],'Frodo')
        self.assertIn('06:00:00 Uhr',payload['summary'])
        self.assertIn('1.234',payload['summary'])
        self.assertIn('SQLite-Integrität und Archiv-SHA256 bestätigt',payload['summary'])
        self.assertNotIn('synthetic test key',str(payload))
        self.assertEqual(report(dict(self.backup,exit_code=1))['result_status'],'WARNUNG')

    def test_disabled_no_transport_and_requires_test(self):
        sender=Mock(return_value=True)
        self.assertEqual(submit(self.profile,self.profile_path,self.state,self.backup,sender=sender)['state'],'disabled')
        sender.assert_not_called()
        with self.assertRaises(CommandError):enable(self.profile,self.profile_path,self.state,confirmed=True)

    def test_queue_and_retry_once(self):
        self.activate()
        sender=Mock(return_value=False)
        self.assertEqual(submit(self.profile,self.profile_path,self.state,self.backup,sender=sender)['pending'],1)
        sender.return_value=True
        self.assertEqual(submit(self.profile,self.profile_path,self.state,sender=sender)['sent'],1)
        self.assertEqual(submit(self.profile,self.profile_path,self.state,self.backup,sender=sender)['sent'],0)
        self.assertEqual(sender.call_count,2)

    def test_key_rotation_revokes_enable(self):
        self.activate()
        self.assertTrue(enabled(self.profile,self.profile_path,self.state))
        key_path(self.profile).write_text('different test key')
        self.assertFalse(enabled(self.profile,self.profile_path,self.state))

    def test_pinned_ssh_no_remote_command(self):
        with patch('macborg.linux_mail.subprocess.run',return_value=Mock(returncode=0)) as invoke:
            self.assertTrue(transport(self.profile,self.profile_path,report(self.backup)))
        args=invoke.call_args.args[0]
        self.assertEqual(args[-1],'borg-mail@legolas.invalid')
        self.assertIn('StrictHostKeyChecking=yes',args)
        self.assertIn('UserKnownHostsFile='+str(self.state/'known_hosts'),args)
        self.assertEqual(json.loads(invoke.call_args.kwargs['input'])['machine'],'Frodo')
