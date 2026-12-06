"""Bound user-context probes only; never wrap the privileged snapshot/backup pipeline."""
import argparse
import math
import os
import plistlib
import re
import signal
import subprocess
import sys
import time
from .conditions import find_lid


def stop_probe(process):
    # The probe owns its session. Kill remaining grandchildren even if its leader exits first.
    try:os.killpg(process.pid,signal.SIGTERM)
    except ProcessLookupError:pass
    try:process.wait(timeout=2)
    except subprocess.TimeoutExpired:pass
    try:os.killpg(process.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    process.wait()


def bounded(command,seconds,label,*,wall_clock=time.time,monotonic=time.monotonic):
    if not command or not math.isfinite(seconds) or seconds<=0:raise ValueError('Positive finite timeout and command required')
    wall_deadline=wall_clock()+seconds;active_deadline=monotonic()+seconds
    process=subprocess.Popen(command,start_new_session=True)
    try:
        while True:
            finished=process.poll()
            if finished is not None:return finished
            remaining=min(wall_deadline-wall_clock(),active_deadline-monotonic())
            if remaining<=0:
                stop_probe(process)
                print(f'ZEITLIMIT: {label} nach spätestens {seconds:g} Sekunden beendet.',file=sys.stderr,flush=True)
                return 124
            try:return process.wait(timeout=min(remaining,0.25))
            except subprocess.TimeoutExpired:pass
    except KeyboardInterrupt:
        stop_probe(process);return 130
    except BaseException:
        stop_probe(process);raise


def read_power(run):
    """Unknown source/charge cannot authorize battery operation."""
    try:
        result=run(['/usr/bin/pmset','-g','batt'],capture_output=True,timeout=5)
        output=result.stdout.decode() if isinstance(result.stdout,bytes) else result.stdout
        if result.returncode or not isinstance(output,str):return None,None
        first=output.splitlines()[0] if output.splitlines() else ''
        source='ac' if first=="Now drawing from 'AC Power'" else 'battery' if first=="Now drawing from 'Battery Power'" else None
        charges=re.findall(r'(?:^|\s)([0-9]{1,3})%;',output)
        charge=int(charges[0]) if len(charges)==1 else None
        if charge is not None and not 0<=charge<=100:charge=None
        return source,charge
    except (OSError,ValueError,TypeError,subprocess.TimeoutExpired):return None,None


def require_open_lid(run=subprocess.run, *, allow_closed_on_ac=False, minimum_battery_percent=0):
    if type(minimum_battery_percent) is not int or not 0<=minimum_battery_percent<=100:
        raise ValueError('Battery threshold must be an integer from 0 to 100')
    try:
        result=run(['/usr/sbin/ioreg','-a','-r','-k','AppleClamshellState','-d','4'],capture_output=True,timeout=5)
        state=find_lid(plistlib.loads(result.stdout)) if result.returncode==0 else None
    except (OSError,ValueError,TypeError,subprocess.TimeoutExpired):state=None
    if state is None:
        print('Deckelstatus unklar; Backup wird vorerst zurückgestellt.',flush=True)
        return 75
    if state is False and not allow_closed_on_ac:
        print('Deckel geschlossen; Backup wird beim Öffnen nachgeholt.',flush=True)
        return 75
    if state is True and minimum_battery_percent==0:return 0
    source,charge=read_power(run)
    if source=='ac':
        print('Netzteil erkannt; Backup darf starten.' if state else 'Deckel geschlossen, Netzteil erkannt; Backup darf starten.',flush=True)
        return 0
    if state is False:
        print('Deckel geschlossen, kein sicher erkanntes Netzteil; Backup zurückgestellt.',flush=True)
        return 75
    if source=='battery' and charge is not None:
        if charge>=minimum_battery_percent:
            print(f'Deckel offen, Akku {charge} % (mindestens {minimum_battery_percent} %); Backup darf starten.',flush=True)
            return 0
        print(f'Akku {charge} %; mindestens {minimum_battery_percent} % oder Netzteil erforderlich. Backup zurückgestellt.',flush=True)
        return 75
    print('Stromquelle oder Akkuladung unklar; Backup zurückgestellt.',flush=True)
    return 75


def main(argv=None):
    p=argparse.ArgumentParser(description='Bound preflight probes, not backup duration')
    p.add_argument('--seconds',type=float);p.add_argument('--label',default='Vorprüfung')
    policy=p.add_mutually_exclusive_group()
    policy.add_argument('--require-open-lid',action='store_true');policy.add_argument('--allow-closed-on-ac',action='store_true')
    p.add_argument('--minimum-battery-percent',type=int,default=0)
    p.add_argument('command',nargs=argparse.REMAINDER)
    a=p.parse_args(argv)
    if a.require_open_lid or a.allow_closed_on_ac:
        if a.command or a.seconds is not None:p.error('Lid check does not accept a command')
        if not 0<=a.minimum_battery_percent<=100:p.error('Battery threshold must be from 0 to 100')
        return require_open_lid(allow_closed_on_ac=a.allow_closed_on_ac,minimum_battery_percent=a.minimum_battery_percent)
    if a.minimum_battery_percent:p.error('Battery threshold requires lid policy')
    command=a.command[1:] if a.command[:1]==['--'] else a.command
    if a.seconds is None or not command or not math.isfinite(a.seconds) or a.seconds<=0:p.error('Positive finite timeout and command required')
    # Direct termination of a probe must also close its isolated subprocess tree.
    def interrupted(signum,frame):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupted)
    try:return bounded(command,a.seconds,a.label)
    except OSError as exc:print(str(exc),file=sys.stderr);return 75
