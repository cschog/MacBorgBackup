"""Exercise restart ordering with fake commands; never touch Docker or LaunchServices."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class DockerBackgroundTests(unittest.TestCase):
    def run_restart(self,ready):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work);events=root/'events'
            fake=root/'fake.py'
            fake.write_text('''#!/usr/bin/env python3
import json,os,sys
with open(os.environ['EVENTS'],'a') as f:f.write(json.dumps(sys.argv[1:])+'\\n')
if sys.argv[1]=='info' and os.environ['READY']=='0':sys.exit(1)
if sys.argv[1]=='inspect':print('healthy')
''');fake.chmod(0o755)
            source=(ROOT/'engine/merlin/docker.sh').read_text().replace('/usr/bin/sudo',str(fake)).replace('/bin/sleep','/usr/bin/true')
            script=root/'test.sh';script.write_text(source+f'''
BACKUP_USER=example
DOCKER_DATABASE=db
DOCKER_RESTORE_NEEDED=1
DOCKER_RUNNING_BEFORE=(app db)
docker_user() {{ "{fake}" "$@"; }}
docker_after_backup
rc=$?
echo "restore_needed=$DOCKER_RESTORE_NEEDED"
exit "$rc"
''')
            result=subprocess.run(['/bin/bash',str(script)],capture_output=True,text=True,env={**os.environ,'EVENTS':str(events),'READY':str(int(ready))})
            return result,[json.loads(line) for line in events.read_text().splitlines()]
    def test_hidden_launch_preserves_container_order(self):
        result,events=self.run_restart(True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(events[0],['-H','-u','example','/usr/bin/open','-gj','-a','/Applications/Docker.app'])
        self.assertEqual([e for e in events if e[0]=='start'],[['start','db'],['start','app']])
        self.assertIn('restore_needed=0',result.stdout)
    def test_startup_timeout_preserves_recovery_requirement(self):
        result,events=self.run_restart(False)
        self.assertEqual(result.returncode,2)
        self.assertNotIn('start',[e[0] for e in events]);self.assertIn('restore_needed=1',result.stdout)
if __name__=='__main__':unittest.main()
