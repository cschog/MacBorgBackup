"""Request only the protected profile's own daily wake; never arbitrary pmset arguments."""
import json
import os
import subprocess
import uuid
from .deployment import INSTALL
from .system import CommandError


def configure(config, available, enabled):
    if enabled and not config['schedule'].get('wake_system',False):return
    if not enabled and not (INSTALL/'wake-schedule.json').exists():return
    action='wake-enable' if enabled else 'wake-disable'
    result=subprocess.run(['/usr/bin/sudo','-n',str(INSTALL/'bin/macborg-snapshot'),action,uuid.uuid4().hex,str(os.getpid()),available['config_digest']],capture_output=True,text=True,timeout=30)
    if result.returncode:
        raise CommandError('Automatik-Wecktermin konnte nicht angepasst werden: '+(result.stderr.strip() or str(result.returncode)))
    return json.loads(result.stdout)


def describe(config):
    enabled=config['schedule'].get('wake_system',False)
    try:
        value=json.loads((INSTALL/'wake-schedule.json').read_text())
        registered=value.get('owner')=='de.macborgbackup.scheduler'
    except (OSError,ValueError):registered=False
    return {'configured':enabled,'registered':registered,'time':f"{config['schedule']['hour']:02d}:{config['schedule']['minute']:02d}"}
