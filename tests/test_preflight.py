"""Bound disposable child processes and fake lid data; no real backup/system mutations."""
import io,json,os,plistlib,pwd,shlex,signal,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg import preflight

class ProbeTests(unittest.TestCase):
    def test_success_and_failure_codes_preserved(self):
        for code in [0,1,2]:
            self.assertEqual(preflight.bounded([sys.executable,'-c',f'raise SystemExit({code})'],5,'test'),code)
    def test_hanging_probe_is_bounded(self):
        start=time.monotonic()
        with patch.object(sys,'stderr',io.StringIO()) as log:
            self.assertEqual(preflight.bounded([sys.executable,'-c','import time;time.sleep(30)'],0.2,'Repository'),124)
        self.assertLess(time.monotonic()-start,4);self.assertIn('ZEITLIMIT: Repository',log.getvalue())
    def test_wall_time_jump_expires_after_resume(self):
        values=iter([0,100])
        with patch.object(sys,'stderr',io.StringIO()):
            code=preflight.bounded([sys.executable,'-c','import time;time.sleep(30)'],30,'resume',wall_clock=lambda:next(values),monotonic=lambda:0)
        self.assertEqual(code,124)
    def test_timeout_kills_grandchild_that_ignores_term(self):
        created=[];real_popen=subprocess.Popen
        def capture(*args,**kwargs):
            process=real_popen(*args,stdout=subprocess.PIPE,**kwargs);created.append(process);return process
        code="import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',\"import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);print('ready',flush=True);time.sleep(30)\"]);time.sleep(30)"
        with patch.object(preflight.subprocess,'Popen',side_effect=capture),patch.object(sys,'stderr',io.StringIO()):
            self.assertEqual(preflight.bounded([sys.executable,'-c',code],1,'tree'),124)
        # EOF proves no grandchild keeps the adapter's output pipe open after its leader exits.
        output,_=created[0].communicate(timeout=2)
        self.assertIn(b'ready',output)
    def test_invalid_limits_never_start_process(self):
        with patch.object(preflight.subprocess,'Popen') as start:
            for seconds in [0,-1,float('nan'),float('inf')]:
                with self.assertRaises(ValueError):preflight.bounded(['unused'],seconds,'test')
            start.assert_not_called()
    def test_lid_closed_and_unknown_defer_open_succeeds(self):
        for value,expected in [([{'AppleClamshellState':False}],0),([{'AppleClamshellState':True}],75),([{}],75)]:
            with self.subTest(value=value),patch.object(sys,'stdout',io.StringIO()):
                result=preflight.require_open_lid(lambda *a,**k:subprocess.CompletedProcess(a,0,stdout=plistlib.dumps(value)))
                self.assertEqual(result,expected)
    def test_lid_timeout_defers(self):
        def unavailable(*a,**k):raise subprocess.TimeoutExpired(a,5)
        with patch.object(sys,'stdout',io.StringIO()):self.assertEqual(preflight.require_open_lid(unavailable),75)
    def test_closed_lid_shell_does_not_probe_network_or_consume_attempt(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work);(root/'config').mkdir();engine=root/'engine';(engine/'merlin').mkdir(parents=True);(engine/'python').mkdir()
            source=(ROOT/'engine/merlin/agent.sh').read_text();(engine/'merlin/agent.sh').write_text(source)
            marker=root/'calls'
            (engine/'python/macborg-preflight.py').write_text("import sys;from pathlib import Path;Path("+repr(str(marker))+").write_text(' '.join(sys.argv[1:]));assert sys.argv[1:]==['--require-open-lid'];print('Deckel geschlossen');sys.exit(75)\n")
            values={'BACKUP_USER':pwd.getpwuid(os.getuid()).pw_name,'AGENT_STATE':root/'state','SSH_KEY':'unused','SSH_SOCKET':root/'socket','PYTHON':sys.executable,'SCHEDULE_ENABLED':1,'SCHEDULE_HOUR':0,'SCHEDULE_MINUTE':0,'SCHEDULE_REQUIRE_OPEN_LID':1}
            (root/'config/core-profile.sh').write_text(''.join(f'{key}={shlex.quote(str(value))}\n' for key,value in values.items()))
            result=subprocess.run(['/bin/bash',str(engine/'merlin/agent.sh'),'run'],capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,0,result.stderr);self.assertIn('Übersprungen: Deckel',result.stdout)
            self.assertEqual(marker.read_text(),'--require-open-lid')
            self.assertFalse((root/'state/last-attempt-date').exists());self.assertFalse((root/'state/running').exists())

if __name__=='__main__':unittest.main()
