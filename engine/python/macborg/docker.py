"""User Docker lifecycle with durable pre-stop journal for crash recovery."""
import json
from pathlib import Path
from .status import atomic_json, now
from .system import CommandError, checked

class Docker:
    def __init__(self, config, runner, journal):
        self.c, self.r, self.journal = config, runner, Path(journal)

    def command(self, *args):
        return self.r.run([self.c['programs']['docker'], *args], timeout=180)

    def probe(self):
        binary = Path(self.c['programs']['docker'])
        if not binary.is_file():
            return {'state': 'not-installed', 'containers': []}
        p = self.r.run(['/usr/bin/pgrep', '-f', '^/Applications/Docker.app/Contents/MacOS/com[.]docker[.]backend( |$)'])
        if p.returncode == 1:
            return {'state': 'stopped', 'containers': []}
        checked(p, 'Cannot inspect Docker backend')
        status = json.loads(checked(self.command('desktop', 'status', '--format', 'json'), 'Docker state unavailable').stdout)['Status']
        if status != 'running':
            raise CommandError('Docker is transitioning or its state is unknown')
        containers = checked(self.command('ps', '--format', '{{.Names}}'), 'Cannot list Docker containers').stdout.splitlines()
        return {'state': 'running', 'containers': containers}

    def prepare(self):
        state = self.probe()
        if state['state'] != 'running':
            return state
        # Written BEFORE the first mutation. Recovery is idempotent and uses the same lock.
        atomic_json(self.journal, {'schema_version': 1, 'recorded_at': now(), **state})
        order = self.c['docker']['dependency_order']
        names = state['containers']
        for name in [n for n in names if n not in order] + [n for n in reversed(order) if n in names]:
            checked(self.command('stop', '--timeout', '120', name), 'Docker stop failed')
        checked(self.command('desktop', 'stop', '--timeout', '120'), 'Docker Desktop stop failed')
        p = self.r.run(['/usr/bin/pgrep', '-f', '^/Applications/Docker.app/Contents/MacOS/com[.]docker[.]backend( |$)'])
        if p.returncode != 1:
            raise CommandError('Docker backend remains active or cannot be checked')
        return state

    def restore(self):
        if not self.journal.exists():
            return
        state = json.loads(self.journal.read_text())
        if state.get('schema_version') != 1 or state.get('state') != 'running' or not isinstance(state.get('containers'), list):
            raise CommandError('Invalid Docker recovery journal')
        import re
        if any(not isinstance(n, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', n) is None for n in state['containers']):
            raise CommandError('Invalid Docker recovery container')
        checked(self.command('desktop', 'start', '--timeout', '120'), 'Docker Desktop restore failed')
        order = self.c['docker']['dependency_order']
        names = state['containers']
        for name in [n for n in order if n in names] + [n for n in names if n not in order]:
            checked(self.command('start', name), 'Docker container restore failed')
            if name in order:
                # Wait for dependency health before starting clients.
                import time
                for _ in range(60):
                    result = checked(self.command('inspect', '--format', '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}', name), 'Docker health unavailable')
                    if result.stdout.strip() in ('healthy', 'running'):
                        break
                    time.sleep(2)
                else:
                    raise CommandError('Docker dependency did not become ready')
        self.journal.unlink()
