"""Short AC sleep assertion bridges launchd wake to the app-owned backup engine."""
import subprocess
import sys
from .deployment import INSTALL, require_runtime
from .automation import report
from .preflight import require_open_lid


def dispatch(config_path, *, inspect=report, run=subprocess.run, spawn=subprocess.Popen):
    state=inspect(config_path)
    if not (state['enabled'] and state['registered'] and not state['paused'] and state['can_manage'] and state['decision']['due']):
        return 0
    from .config import load
    config=load(config_path)
    schedule=config['schedule']
    if schedule.get('require_open_lid',False) and require_open_lid(run,allow_closed_on_ac=schedule.get('allow_closed_lid_on_ac',False),minimum_battery_percent=schedule.get('minimum_battery_percent',0)):
        return 0
    # No pipe inherited by the app. A finite lease ends even when GUI dispatch fails.
    lease=spawn(['/usr/bin/caffeinate','-i','-s','-t','120'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        result=run(['/usr/bin/open','-gj','-b','de.macborgbackup.preview','macborgbackup://scheduled-check'],capture_output=True,timeout=15)
        if result.returncode:return result.returncode
        lease.wait(timeout=125)
        return 0
    finally:
        if lease.poll() is None:
            lease.terminate()
            try:lease.wait(timeout=3)
            except subprocess.TimeoutExpired:lease.kill();lease.wait()


def main():
    try:
        require_runtime(INSTALL/'config/host.json','run')
        return dispatch(INSTALL/'config/host.json')
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        print(f'Automatischer Start zurückgestellt: {exc}',file=sys.stderr)
        return 1
