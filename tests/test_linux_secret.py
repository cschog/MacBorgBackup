import os
import tempfile
import unittest
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.linux_secret import available,read,save,remove,secret_path


@unittest.skipUnless(sys.platform.startswith('linux') and os.getuid()!=0,'Linux non-root test')
class SecretTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name)

    def test_roundtrip_replace_and_remove(self):
        self.assertIsNone(read(self.home));self.assertFalse(available(self.home))
        save('synthetic test password',self.home);path=secret_path(self.home)
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777,0o700)
        self.assertEqual(read(self.home),'synthetic test password')
        save('replacement',self.home);self.assertEqual(read(self.home),'replacement')
        remove(self.home);self.assertFalse(available(self.home));self.assertIsNone(read(self.home))

    def test_world_readable_secret_rejected(self):
        save('synthetic',self.home);secret_path(self.home).chmod(0o644)
        with self.assertRaises(ValueError):read(self.home)

    def test_symbolic_link_rejected(self):
        save('synthetic',self.home);path=secret_path(self.home);other=self.home/'other'
        other.write_text('other');other.chmod(0o600);path.unlink();path.symlink_to(other)
        with self.assertRaises(ValueError):read(self.home)
        with self.assertRaises(ValueError):save('replacement',self.home)
        self.assertEqual(other.read_text(),'other')

    def test_unsafe_parent_rejected(self):
        save('synthetic',self.home);secret_path(self.home).parent.chmod(0o755)
        with self.assertRaises(ValueError):read(self.home)

    def test_newline_rejected(self):
        with self.assertRaises(ValueError):save('bad\npassword',self.home)
        self.assertFalse(available(self.home))
