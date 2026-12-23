"""Linux preview: simulated commands, no real Borg or external access."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine/python'))
from macborg.linux_live import SAMPLE, create_args, run_local_test
from macborg.status import lock
from macborg.system import CommandError, Result


class FakeRunner:
    def __init__(self, log, *, dry=0, create=0, bad_digest=False):
        self.log, self.dry, self.create, self.bad_digest = log, dry, create, bad_digest
        self.calls = []

    def run(self, args, **kw):
        self.calls.append(args[1:])
        assert kw['env']['HOME'] != os.environ.get('HOME')
        assert 'SSH_AUTH_SOCK' not in kw['env']
        command = args[1]
        if command == '--version':
            return Result(0, 'borg 1.2.8\n')
        if command == 'init':
            Path(args[-1]).mkdir()
            return Result(0)
        if command == 'create':
            return Result(self.dry if '--dry-run' in args else self.create)
        if command == 'info':
            return Result(0, json.dumps({'archives': [{'name': args[-1].split('::')[1]}]}))
        raise AssertionError(args)

    def capture_stdout(self, args, **kw):
        self.calls.append(args[1:])
        return json.dumps({'path': args[-1][3:], 'size': len(SAMPLE), 'type': '-'})

    def digest_stdout(self, args, **kw):
        self.calls.append(args[1:])
        return ('0' * 64 if self.bad_digest else hashlib.sha256(SAMPLE).hexdigest(), len(SAMPLE))


@unittest.skipUnless(sys.platform.startswith('linux') and os.getuid() != 0, 'Linux non-root test')
class LinuxLiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)

    def run_with(self, **params):
        def factory(log):
            self.runner = FakeRunner(log, **params)
            return self.runner
        return run_local_test(self.state, '/bin/true', runner_factory=factory)

    def test_test_only_and_restore_verified(self):
        result = self.run_with()
        self.assertEqual(result['exit_code'], 0)
        self.assertTrue(result['restore_verified'])
        self.assertTrue(result['dry_run_passed'])
        self.assertFalse(result['production_ready'])
        self.assertFalse(result['snapshot'])
        self.assertEqual(result['restore_sha256'], hashlib.sha256(SAMPLE).hexdigest())
        self.assertEqual(json.loads((self.state / 'status.json').read_text()), result)
        self.assertFalse(list(self.state.glob('local-test-*')))
        creates = [c for c in self.runner.calls if c[0] == 'create']
        self.assertEqual(len(creates), 2)
        for args in creates:
            self.assertIn('--one-file-system', args)
            self.assertIn('lz4', args)
            self.assertIn('600', args)
        self.assertIn('--dry-run', creates[0])
        self.assertNotIn('--dry-run', creates[1])

    def test_warning_not_cleared_by_restore(self):
        result = self.run_with(create=1)
        self.assertTrue(result['restore_verified'])
        self.assertEqual(result['result_status'], 'WARNUNG')
        self.assertEqual(result['borg_exit_code'], 1)

    def test_dry_run_warning_prevents_real_archive(self):
        result = self.run_with(dry=1)
        self.assertFalse(result['archive_created'])
        self.assertEqual(result['exit_code'], 1)
        self.assertEqual(len([c for c in self.runner.calls if c[0] == 'create']), 1)

    def test_failed_restore_is_error(self):
        result = self.run_with(bad_digest=True)
        self.assertTrue(result['archive_created'])
        self.assertFalse(result['restore_verified'])
        self.assertEqual(result['exit_code'], 2)
        self.assertEqual(result['borg_exit_code'], 0)

    def test_failed_create_not_reported_as_archive(self):
        result = self.run_with(create=2)
        self.assertFalse(result['archive_created'])
        self.assertFalse(result['restore_verified'])
        self.assertEqual(result['exit_code'], 2)

    def test_missing_borg_is_not_success(self):
        result = run_local_test(self.state, '/missing-borg')
        self.assertEqual(result['exit_code'], 2)
        self.assertFalse(result['restore_verified'])

    def test_parallel_run_rejected(self):
        with lock(self.state), self.assertRaises(CommandError):
            self.run_with()

    def test_missing_source_and_repo_overlap_rejected(self):
        repo = self.state / 'repo'
        repo.mkdir()
        archive = 'Frodo-Test-' + 'a' * 32
        for source in (self.state / 'missing', self.state):
            with self.assertRaises((ValueError, FileNotFoundError)):
                create_args(repo, archive, [source])
        with self.assertRaises(ValueError):
            create_args(repo, 'Merlin-prod', [self.state])


if __name__ == '__main__':
    unittest.main()
