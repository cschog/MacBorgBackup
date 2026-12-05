"""APFS discovery via structured diskutil output, never fixed disk numbers."""
import plistlib
import re
from .system import CommandError

class Deferred(CommandError):
    pass

def inspect(runner, volume):
    result = runner.run(['/usr/sbin/diskutil', 'info', '-plist', volume['mountpoint']])
    if result.returncode:
        raise Deferred(f"Volume unavailable: {volume['id']}: diskutil info exit={result.returncode}; stderr={result.stderr.strip()[:500]!r}")
    try:
        data = plistlib.loads(result.stdout.encode())
    except Exception as exc:
        raise CommandError('Invalid diskutil plist') from exc
    if not isinstance(data, dict):
        raise CommandError(f"Invalid diskutil plist dictionary: {volume['id']}")
    # Modern diskutil omits Mounted even for mounted volumes. MountPoint is
    # authoritative in that case; an explicit false must still be rejected.
    if ('Mounted' in data and data['Mounted'] is not True) or data.get('MountPoint') != volume['mountpoint']:
        raise Deferred(f"Volume unavailable: {volume['id']}: expected MountPoint={volume['mountpoint']!r}; actual MountPoint={data.get('MountPoint')!r}, Mounted={data.get('Mounted', 'absent')!r}")
    if data.get('Locked', False) is not False:
        raise Deferred(f"Volume locked: {volume['id']}: Locked={data.get('Locked')!r}")
    if str(data.get('FilesystemType', '')).lower() != 'apfs':
        raise CommandError(f"Not APFS: {volume['id']}: expected=apfs; actual={data.get('FilesystemType')!r}")
    if not re.fullmatch(r'disk[0-9]+s[0-9]+(?:s[0-9]+)?', data.get('DeviceIdentifier', '')):
        raise CommandError('Invalid APFS device identifier')
    if volume['identity'] == 'uuid' and data.get('VolumeUUID', '').upper() != volume['uuid'].upper():
        raise Deferred(f"Wrong UUID: {volume['id']}: expected={volume['uuid']!r}; actual={data.get('VolumeUUID')!r}")
    if volume['identity'] == 'system-data':
        # Root helper independently verifies the same stable identity.
        if volume['mountpoint'] != '/System/Volumes/Data' or data.get('Internal') is not True:
            raise CommandError(f"System Data volume must be internal: {volume['id']}: MountPoint={data.get('MountPoint')!r}, Internal={data.get('Internal')!r}")
        # The canonical system mountpoint plus Internal/APFS is the stable identity.
        # diskutil info does not expose a portable APFSVolumeRole key on all macOS releases.
    return data

def discover(runner, volumes):
    available, warnings = [], []
    devices = set()
    for index, volume in enumerate(volumes):
        try:
            data = inspect(runner, volume)
        except Deferred as exc:
            if volume['required']:
                raise Deferred(f"Required volume unavailable: {volume['id']}: {exc}") from exc
            warnings.append(f"Optional volume unavailable: {volume['id']}: {exc}")
            continue
        if data['DeviceIdentifier'] in devices:
            raise CommandError('Two configured volumes resolve to the same device')
        devices.add(data['DeviceIdentifier'])
        available.append((index, volume, data))
    if not available:
        raise Deferred('No configured volume is available')
    return available, warnings
