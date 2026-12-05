"""Regression: actual Merlin plist has MountPoint but no Mounted key."""
import copy
import plistlib
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.config import load
from macborg.system import Result, CommandError
from macborg.volumes import discover

class VolumeTests(unittest.TestCase):
    def setUp(self):
        self.volumes=load(ROOT/'config/Merlin/host.json')['volumes']
        self.values={v['mountpoint']:{'MountPoint':v['mountpoint'],'FilesystemType':'apfs','Internal':True,'Locked':False,'DeviceIdentifier':f'disk3s{i+1}','VolumeUUID':v['uuid'] or 'DD10EE47-99DC-44B3-8F2E-1CEE9773EF48','VolumeName':'Deutscher Anzeigename'} for i,v in enumerate(self.volumes)}
    def run(self, args=None, **kwargs):
        if isinstance(args,list):
            value=self.values.get(args[-1])
            return Result(0,plistlib.dumps(value).decode()) if value else Result(1,stderr='not found')
        return super().run(args,**kwargs)
    def test_present_without_mounted(self):
        self.assertEqual(len(discover(self,self.volumes)[0]),2)
    def test_explicit_mounted(self):
        for v in self.values.values():v['Mounted']=True
        self.test_present_without_mounted()
    def test_reject_deviations(self):
        for key,value in [('Mounted',False),('MountPoint','/'),('Locked',True),('FilesystemType','hfs'),('Internal',False)]:
            with self.subTest(key=key):
                original=copy.deepcopy(self.values)
                self.values['/System/Volumes/Data'][key]=value
                with self.assertRaises(CommandError):discover(self,self.volumes)
                self.values=original
    def test_missing(self):
        del self.values['/System/Volumes/Data']
        with self.assertRaisesRegex(CommandError,'diskutil info exit=1'):discover(self,self.volumes)
    def test_wrong_uuid(self):
        self.values['/Volumes/Merlin_Daten']['VolumeUUID']='bad'
        with self.assertRaisesRegex(CommandError,'expected=.*actual='):discover(self,self.volumes)
    def test_blackpearl_profile(self):
        volumes=load(ROOT/'config/Blackpearl/host.json')['volumes']
        self.assertEqual(len(discover(self,volumes)[0]),1)
