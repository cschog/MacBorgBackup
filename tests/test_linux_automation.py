import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine/python'))
from macborg.linux_automation import AUTH, JOURNAL, ZONE, authorize, authorization, decision, due_slot, mains_online, record_decision
from macborg.linux_remote import profile_digest
from macborg.status import atomic_json
from macborg.system import CommandError


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.profile = {'repository':{'id':'a'*64},'excludes':[]}
        self.now = datetime(2026,12,22,17,0,tzinfo=ZONE)
        self.last = dict(phase='finished',mode='backup',remote=True,repository_verified=True,
                         exit_code=0,borg_exit_code=0,archive_created=True,restore_verified=True,
                         inventory_complete=True,archive='Frodo-test',
                         started_at=(self.now-timedelta(minutes=10)).isoformat(),
                         finished_at=(self.now-timedelta(minutes=5)).isoformat(),
                         profile_digest=profile_digest(self.profile),repository_id='a'*64,
                         onedrive_backup={'archive_verified':True})
        atomic_json(self.state/'last-backup.json',self.last)
        atomic_json(self.state/'dry-run-proof.json',{'finished_at':(self.now-timedelta(minutes=11)).isoformat()})

    def activate(self):
        with patch('macborg.linux_remote.dry_run_ready',return_value=True):
            return authorize(self.profile,self.state,confirmed=True,now=self.now)

    def test_explicit_and_bound_approval(self):
        self.assertEqual(decision(self.profile,self.state,now=self.now,power=True),'nicht-freigegeben')
        with self.assertRaises(CommandError):authorize(self.profile,self.state,now=self.now)
        self.activate()
        changed=dict(self.profile,excludes=['test'])
        self.assertFalse(authorization(changed,self.state))
        self.assertEqual(decision(changed,self.state,now=self.now,power=True),'nicht-freigegeben')

    def test_daily_slot_and_catch_up(self):
        self.activate()
        self.assertEqual(decision(self.profile,self.state,now=self.now,power=True),'heute-erledigt')
        next_day=self.now+timedelta(days=1)
        self.assertEqual(decision(self.profile,self.state,now=next_day,power=False),'kein-netzbetrieb')
        self.assertEqual(decision(self.profile,self.state,now=next_day,power=True),'faellig')
        self.assertEqual(due_slot(next_day.replace(hour=5)).date(),self.now.date())
        self.assertEqual(due_slot(next_day.replace(hour=6)).hour,6)
        summer = datetime(2027,3,28,7,tzinfo=ZONE)
        self.assertEqual(due_slot(summer).astimezone(timezone.utc).hour,4)

    def test_retry_cooldown_and_warning_not_success(self):
        self.activate()
        atomic_json(self.state/'last-backup.json',dict(self.last,exit_code=1))
        record_decision(self.state,'start',attempt=True,now=self.now)
        self.assertEqual(decision(self.profile,self.state,now=self.now+timedelta(minutes=15),power=True),'wiederholung-wartet')
        self.assertEqual(decision(self.profile,self.state,now=self.now+timedelta(minutes=30),power=True),'faellig')

    def test_power_unknown_and_accessory_battery_not_ac(self):
        root=self.state/'power'
        root.mkdir()
        (root/'BAT').mkdir(); (root/'BAT'/'type').write_text('Battery')
        (root/'BAT'/'online').write_text('1')
        self.assertFalse(mains_online(root))
        (root/'AC').mkdir(); (root/'AC'/'type').write_text('Mains')
        (root/'AC'/'online').write_text('0')
        self.assertFalse(mains_online(root))
        (root/'AC'/'online').write_text('1')
        self.assertTrue(mains_online(root))

    def test_approval_does_not_accept_warning_or_unverified_onedrive(self):
        for changed in (dict(self.last,exit_code=1),dict(self.last,onedrive_backup={'archive_verified':False})):
            atomic_json(self.state/'last-backup.json',changed)
            with self.assertRaises(CommandError):self.activate()

    def test_external_engine_lock(self):
        from macborg.linux_automation import engine_busy
        from macborg.status import lock
        self.assertFalse(engine_busy(self.state))
        with lock(self.state):
            self.assertTrue(engine_busy(self.state))
        self.assertFalse(engine_busy(self.state))
