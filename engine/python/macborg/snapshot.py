"""Protocol to the fixed, separately trusted system-shell APFS helper."""
from pathlib import Path
import re
from .system import CommandError, checked

INSTALL = Path('/Library/Application Support/MacBorgBackup')
HELPER = INSTALL / 'bin/macborg-snapshot'

class Snapshots:
    def __init__(self, config_path, runner, token):
        self.path, self.r, self.token = Path(config_path), runner, token
        self.started = False
        self.config_digest = None

    def call(self, action):
        # Dev profiles cannot authorize privileged execution of mutable project code.
        if self.path.resolve() != INSTALL / 'config/host.json':
            raise CommandError('Privileged APFS operations require the future protected installation; development uses simulated commands only')
        from .deployment import sha256
        digest = self.config_digest or sha256(self.path)
        return self.r.run(['/usr/bin/sudo', '-n', str(HELPER), action, self.token, str(__import__('os').getpid()), digest], timeout=300)

    def recover(self):
        checked(self.call('recover'), 'Snapshot recovery failed')

    def begin(self, available):
        self.started = True  # partial failures must also be cleaned up
        result = checked(self.call('begin'), 'Snapshot creation/mount failed')
        mounts = {}
        for line in result.stdout.splitlines():
            fields = line.split('\t')
            if len(fields) != 4 or fields[0] != 'VOLUME':
                continue
            _, index, path, stamp = fields
            if not index.isdigit() or not re.fullmatch(r'\d{4}-\d{2}-\d{2}-\d{6}', stamp):
                raise CommandError('Invalid snapshot helper response')
            expected = f'/private/var/MacBorgBackup/session/{self.token}/v{index}'
            if path != expected or int(index) in mounts:
                raise CommandError('Unexpected snapshot mount path')
            mounts[int(index)] = {'base': path, 'snapshot_at': stamp}
        required = {i for i, v, _ in available if v['required']}
        if not required <= mounts.keys():
            raise CommandError('Required snapshot missing')
        return mounts

    def end(self):
        if self.started:
            checked(self.call('end'), 'Snapshot cleanup failed; root journal retained')
            self.started = False
