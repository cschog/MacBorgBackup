import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine/python'))
from macborg.linux_inventory import COMMANDS, collect
from macborg.system import CommandError


class FakeRunner:
    def __init__(self, fail=None):
        self.fail = fail
        self.calls = []

    def capture_stdout(self, args, **kw):
        self.calls.append(args)
        assert kw['limit'] == 2*1024*1024
        assert 'SSH_AUTH_SOCK' not in kw['env']
        if self.fail and self.fail in args:
            raise CommandError('not available')
        return 'synthetic inventory\n'


@unittest.skipUnless(sys.platform.startswith('linux') and os.getuid() != 0, 'Linux non-root test')
class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.lookup = patch('macborg.linux_inventory.shutil.which', side_effect=lambda name, **_: '/usr/bin/' + name)
        self.lookup.start()
        self.addCleanup(self.lookup.stop)

    def test_inventory_private_and_no_configuration_claim(self):
        runner = FakeRunner()
        result = collect(self.state, runner=runner)
        self.assertTrue(result['complete'])
        self.assertFalse(result['configuration_files_backed_up'])
        self.assertEqual(len(result['sections']), len(COMMANDS))
        path = self.state / 'recovery-inventory.json'
        self.assertEqual(json.loads(path.read_text()), result)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(runner.calls), len(COMMANDS))
        self.assertNotIn('sudo', [Path(args[0]).name for args in runner.calls])

    def test_unavailable_section_is_partial(self):
        result = collect(self.state, runner=FakeRunner(fail='--user'))
        self.assertFalse(result['complete'])
        self.assertEqual(result['sections']['user_units']['status'], 'unavailable')
        self.assertEqual(result['sections']['apt_manual']['status'], 'ok')

    def test_missing_optional_flatpak_is_not_error(self):
        with patch('macborg.linux_inventory.shutil.which', side_effect=lambda name, **_: None if name == 'flatpak' else '/usr/bin/' + name):
            result = collect(self.state, runner=FakeRunner())
        self.assertTrue(result['complete'])
        self.assertEqual(result['sections']['flatpak_apps']['status'], 'not_installed')


if __name__ == '__main__':
    unittest.main()
