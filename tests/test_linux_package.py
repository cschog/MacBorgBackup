import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.linux_paths import default_profile, local_profile
from macborg.system import CommandError


def module(filename):
    spec=importlib.util.spec_from_file_location(filename,ROOT/'installer/linux'/filename)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PackageTests(unittest.TestCase):
    def test_installed_profile_is_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'home'
            self.assertEqual(default_profile(root,home),root/'config/Frodo/host.json')
            (root/'linux-package.json').touch()
            self.assertEqual(default_profile(root,home),local_profile(home))

    def test_unit_paths(self):
        units=module('prepare-automation.py').units
        old=units(ROOT)
        new=units(Path('/usr/lib/macborgbackup'),Path('/home/example/.config/macborgbackup-linux/host.json'))
        self.assertEqual(old['macborgbackup-linux.timer'],new['macborgbackup-linux.timer'])
        self.assertIn('/usr/lib/macborgbackup/engine/python/',new['macborgbackup-linux.service'])
        self.assertIn('/home/example/.config/macborgbackup-linux/host.json',new['macborgbackup-linux.service'])

    def test_import_preserves_profile(self):
        migrate=module('migrate-profile.py')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'project/config/Frodo';source.mkdir(parents=True)
            target=root/'private/host.json'
            for name,data in [('host.json','{}'),('known_hosts','synthetic')]:
                p=source/name;p.write_text(data);p.chmod(0o600)
            with patch.object(migrate,'load_profile',return_value={}):
                migrate.import_profile(root/'project',target)
                migrate.import_profile(root/'project',target)
                self.assertEqual(target.read_bytes(),(source/'host.json').read_bytes())
                self.assertEqual(target.stat().st_mode&0o777,0o600)
                self.assertEqual((target.parent/'known_hosts').read_text(),'synthetic')
                target.write_text('different')
                with self.assertRaises(CommandError):migrate.import_profile(root/'project',target)
                self.assertEqual(target.read_text(),'different')

    @unittest.skipUnless(shutil.which('dpkg-deb'),'dpkg-deb required')
    def test_package_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            package=module('build-deb.py').build(root)
            output=root/'unpacked'
            subprocess.run(['dpkg-deb','-R',str(package),str(output)],check=True)
            base=output/'usr/lib/macborgbackup'
            self.assertFalse((base/'config').exists())
            self.assertFalse(any(p.name in ('secrets','known_hosts','host.json','__pycache__') for p in output.rglob('*')))
            self.assertEqual({p.name for p in (output/'DEBIAN').iterdir()},{'control'})
            self.assertTrue((base/'linux-package.json').is_file())
            self.assertTrue((output/'usr/share/applications/macborgbackup.desktop').is_file())
            self.assertTrue((output/'usr/share/icons/hicolor/256x256/apps/macborgbackup.png').is_file())
            self.assertTrue((output/'usr/bin/macborgbackup').stat().st_mode&0o111)
            for path in base.rglob('*.py'):
                compile(path.read_bytes(),str(path),'exec')
            for name in ('automatic','mail','remote','test'):
                subprocess.run([sys.executable,str(base/f'engine/python/macborg-linux-{name}.py'),'--help'],check=True,capture_output=True)
