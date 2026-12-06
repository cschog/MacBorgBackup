import io,json,os,plistlib,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg import preflight,wake_dispatch

class ClosedLidTests(unittest.TestCase):
    def test_closed_requires_known_ac(self):
        for power,code in [("Now drawing from 'AC Power'",0),("Now drawing from 'Battery Power'",75),('',75)]:
            outputs=iter([plistlib.dumps([{'AppleClamshellState':True}]),power.encode()])
            with patch.object(sys,'stdout',io.StringIO()):
                result=preflight.require_open_lid(lambda *a,**k:subprocess.CompletedProcess(a,0,stdout=next(outputs)),allow_closed_on_ac=True)
            self.assertEqual(result,code)
    def test_unknown_lid_never_uses_power_to_allow_backup(self):
        run=Mock(return_value=subprocess.CompletedProcess([],0,stdout=plistlib.dumps([{}])))
        with patch.object(sys,'stdout',io.StringIO()):self.assertEqual(preflight.require_open_lid(run,allow_closed_on_ac=True),75)
        self.assertEqual(run.call_count,1)
    def test_dispatch_ineligible_never_opens_app_or_asserts(self):
        for field in ('enabled','registered','can_manage'):
            state=dict(enabled=True,registered=True,can_manage=True,paused=False,decision={'due':True});state[field]=False
            run=Mock();spawn=Mock()
            self.assertEqual(wake_dispatch.dispatch('unused',inspect=lambda p:state,run=run,spawn=spawn),0)
            run.assert_not_called();spawn.assert_not_called()
    def test_finite_lease_only_for_due_authorized_launch(self):
        state=dict(enabled=True,registered=True,can_manage=True,paused=False,decision={'due':True})
        lease=Mock();lease.poll.return_value=0
        spawn=Mock(return_value=lease);run=Mock(return_value=subprocess.CompletedProcess([],0))
        with patch('macborg.config.load',return_value={'schedule':{}}):
            self.assertEqual(wake_dispatch.dispatch('unused',inspect=lambda p:state,run=run,spawn=spawn),0)
        self.assertEqual(spawn.call_args.args[0],['/usr/bin/caffeinate','-i','-s','-t','120'])
        self.assertIn('macborgbackup://scheduled-check',run.call_args.args[0]);lease.wait.assert_called_once_with(timeout=125)

class WakeOwnershipTests(unittest.TestCase):
    def test_root_script_preserves_unmanaged_repeat_and_oneoffs(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work);base=root/'install';(base/'config').mkdir(parents=True)
            (base/'config/core-profile.sh').write_text('SCHEDULE_WAKE_SYSTEM=1\nSCHEDULE_ENABLED=1\nSCHEDULE_HOUR=5\nSCHEDULE_MINUTE=0\nCONFIG_DIGEST=test\n')
            state=root/'repeat';calls=root/'calls'
            fake=root/'pmset'
            fake.write_text('#!/bin/bash\nif [[ "$1" == -g ]]; then\n echo "Repeating power events:"\n cat '+repr(str(state))+'\n echo "Scheduled power events:"\n echo " [0] wake at 12/06/2026 20:00:00 by unrelated"\nelse\n echo "$*" >> '+repr(str(calls))+'\n if [[ "$2" == cancel ]]; then : > '+repr(str(state))+'; else echo " wake at $4 every day" > '+repr(str(state))+'; fi\nfi\n');fake.chmod(0o755)
            script=root/'wake.sh';source=(ROOT/'engine/merlin/wake-schedule.sh').read_text().replace("BASE='/Library/Application Support/MacBorgBackup'",'BASE='+repr(str(base))).replace('"$EUID" -eq 0','"1" -eq 1').replace('"$(stat -f %u "$receipt")" == 0','"1" == 1').replace('/usr/bin/pmset',str(fake));script.write_text(source)
            def run(action):return subprocess.run(['/bin/bash',str(script),action],capture_output=True,text=True)
            state.write_text(' wake at 07:00:00 every day\n')
            self.assertNotEqual(run('wake-enable').returncode,0);self.assertFalse(calls.exists())
            state.write_text('');a=run('wake-enable');self.assertEqual(a.returncode,0,a.stderr)
            self.assertTrue((base/'wake-schedule.json').exists())
            a=run('wake-enable');self.assertEqual(a.returncode,0,a.stderr)
            state.write_text(' wake at 08:00:00 every day\n');prior=calls.read_text()
            self.assertNotEqual(run('wake-disable').returncode,0);self.assertEqual(calls.read_text(),prior)
            value=json.loads((base/'wake-schedule.json').read_text());state.write_text(value['repeating_text']+'\n')
            a=run('wake-disable');self.assertEqual(a.returncode,0,a.stderr);self.assertFalse((base/'wake-schedule.json').exists());self.assertEqual(state.read_text(),'')
            self.assertNotIn('unrelated',calls.read_text())

if __name__=='__main__':unittest.main()
