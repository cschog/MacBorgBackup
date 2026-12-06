"""Power boundary and manual/automatic deferral without touching real backups."""
import io,os,plistlib,pwd,shlex,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg import preflight,wake_dispatch

class BatteryPolicyTests(unittest.TestCase):
    def policy(self,closed,power,code=0):
        replies=iter([subprocess.CompletedProcess([],0,stdout=plistlib.dumps([{'AppleClamshellState':closed}])),subprocess.CompletedProcess([],code,stdout=power.encode())])
        with patch.object(sys,'stdout',io.StringIO()) as output:
            result=preflight.require_open_lid(lambda *a,**k:next(replies),allow_closed_on_ac=True,minimum_battery_percent=50)
        return result,output.getvalue()
    def test_exact_fifty_boundary_and_ac_exemption(self):
        for percent,expected in [(0,75),(49,75),(50,0),(51,0),(100,0)]:
            with self.subTest(percent=percent):
                result,message=self.policy(False,f"Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t{percent}%; discharging; present: true")
                self.assertEqual(result,expected);self.assertIn(f'{percent} %',message)
        self.assertEqual(self.policy(False,"Now drawing from 'AC Power'\n -InternalBattery-0\t1%; charging;")[0],0)
        self.assertEqual(self.policy(False,"Now drawing from 'AC Power'")[0],0)
    def test_closed_battery_never_allowed_even_above_threshold(self):
        self.assertEqual(self.policy(True,"Now drawing from 'Battery Power'\n 100%; discharging;")[0],75)
        self.assertEqual(self.policy(True,"Now drawing from 'AC Power'\n 1%; charging;")[0],0)
    def test_unknown_invalid_and_failed_power_read_defer(self):
        for text,code in [("Now drawing from 'Battery Power'",0),("Now drawing from 'Battery Power'\n 101%; discharging;",0),("Now drawing from 'Battery Power'\n 60%; discharging;\n 80%; discharging;",0),("unknown\n 99%; discharging;",0),("Now drawing from 'AC Power'",1)]:
            with self.subTest(text=text):self.assertEqual(self.policy(False,text,code)[0],75)
    def test_power_timeout_defers_open_backup(self):
        calls=iter([subprocess.CompletedProcess([],0,stdout=plistlib.dumps([{'AppleClamshellState':False}])),None])
        def run(*a,**kw):
            result=next(calls)
            if result is None:raise subprocess.TimeoutExpired(a,5)
            return result
        with patch.object(sys,'stdout',io.StringIO()):self.assertEqual(preflight.require_open_lid(run,minimum_battery_percent=50),75)
    def test_dispatch_does_not_start_app_on_insufficient_battery(self):
        state=dict(enabled=True,registered=True,can_manage=True,paused=False,decision={'due':True})
        with patch('macborg.config.load',return_value={'schedule':{'require_open_lid':True,'minimum_battery_percent':50}}),patch('macborg.wake_dispatch.require_open_lid',return_value=75) as policy:
            spawn=Mock();run=Mock()
            self.assertEqual(wake_dispatch.dispatch('unused',inspect=lambda p:state,run=run,spawn=spawn),0)
            spawn.assert_not_called();run.assert_not_called();self.assertEqual(policy.call_args.kwargs['minimum_battery_percent'],50)
    def test_manual_and_automatic_deferral_before_network_and_daily_marker(self):
        for mode in ('run','--once'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as work:
                root=Path(work);(root/'config').mkdir();merlin=root/'engine/merlin';merlin.mkdir(parents=True);python=root/'engine/python';python.mkdir()
                (merlin/'agent.sh').write_text((ROOT/'engine/merlin/agent.sh').read_text())
                (python/'macborg-preflight.py').write_text("import sys;assert sys.argv[1:]==['--allow-closed-on-ac','--minimum-battery-percent','50'];print('Akku 49 %; mindestens 50 % oder Netzteil erforderlich. Backup zurückgestellt.');sys.exit(75)\n")
                state=root/'state';state.mkdir();marker=state/'last-attempt-date';marker.write_text('unchanged\n')
                values=dict(BACKUP_USER=pwd.getpwuid(os.getuid()).pw_name,AGENT_STATE=state,SSH_KEY='unused',SSH_SOCKET=root/'socket',PYTHON=sys.executable,SCHEDULE_ENABLED=1,SCHEDULE_HOUR=0,SCHEDULE_MINUTE=0,SCHEDULE_REQUIRE_OPEN_LID=1,SCHEDULE_ALLOW_CLOSED_ON_AC=1,SCHEDULE_MIN_BATTERY_PERCENT=50)
                (root/'config/core-profile.sh').write_text(''.join(f'{k}={shlex.quote(str(v))}\n' for k,v in values.items()))
                result=subprocess.run(['/bin/bash',str(merlin/'agent.sh'),mode],capture_output=True,text=True,timeout=5)
                self.assertEqual(result.returncode,0,result.stderr);self.assertIn('Übersprungen: Akku 49 %',result.stdout)
                self.assertEqual(marker.read_text(),'unchanged\n');self.assertFalse((state/'running').exists())

if __name__=='__main__':unittest.main()
