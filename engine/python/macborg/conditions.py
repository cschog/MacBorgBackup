"""Read-only macOS console/lid checks; commands injectable in tests."""
import os
import plistlib
import pwd
from .system import CommandError

def find_lid(value):
    if isinstance(value,dict):
        if type(value.get('AppleClamshellState')) is bool:return not value['AppleClamshellState']
        for child in value.values():
            found=find_lid(child)
            if found is not None:return found
    elif isinstance(value,list):
        for child in value:
            found=find_lid(child)
            if found is not None:return found
    return None

def read_conditions(config,runner):
    console=os.stat('/dev/console').st_uid==pwd.getpwnam(config['user']).pw_uid
    lid=runner.run(['/usr/sbin/ioreg','-a','-r','-k','AppleClamshellState','-d','4'],secret=True)
    battery=runner.run(['/usr/sbin/ioreg','-a','-r','-c','AppleSmartBattery'],secret=True)
    try:
        if lid.returncode or battery.returncode:raise ValueError('IORegistry query failed')
        lid_open=find_lid(plistlib.loads(lid.stdout.encode()))
        batteries=plistlib.loads(battery.stdout.encode())
        if not isinstance(batteries,list):raise ValueError('Invalid battery plist')
        portable=True if lid_open is not None or batteries else False
    except (ValueError,TypeError,plistlib.InvalidFileException):
        portable=None;lid_open=None
    return {'console_active':console,'portable':portable,'lid_open':lid_open}
