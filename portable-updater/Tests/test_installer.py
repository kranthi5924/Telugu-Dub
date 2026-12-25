"""Installer integration tests against synthetic installation/patch fixtures."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import install

class TestInstaller(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/'QuickDub'
        self.app=self.root/'App'
        self.app.mkdir(parents=True)
        (self.root/'Start_Dubbing.cmd').write_text('demo')
        self.package=Path(self.tmp.name)/'Package'
        (self.package/'Portable').mkdir(parents=True)
        self.manifest={}
        for name,old in [('wizard.py',b'old wizard'),('performance.py',None),('wizard_svara.py',None)]:
            dst=self.app/name
            if old is not None:dst.write_bytes(old)
            src=self.package/'Portable'/name
            src.write_bytes(('patched '+name).encode())
            self.manifest[name]={'accepted':[install.digest(dst),install.digest(src)],'new':install.digest(src),'optional':name=='wizard_svara.py'}
        (self.package/'Portable.json').write_text(json.dumps(self.manifest))
        (self.root/'Projects').mkdir()
        (self.root/'Projects'/'Project.json').write_bytes(b'user project')
        self.mock=patch.object(install,'here',self.package)
        self.mock.start()

    def tearDown(self):
        self.mock.stop()
        self.tmp.cleanup()

    def test_install_restore_and_repeat(self):
        self.assertTrue(install.apply(self.root))
        self.assertFalse(install.apply(self.root))
        self.assertFalse((self.app/'wizard_svara.py').exists())
        self.assertTrue((self.app/'performance.py').exists())
        self.assertTrue(install.apply(self.root,True))
        self.assertFalse(install.apply(self.root,True))
        self.assertEqual((self.app/'wizard.py').read_bytes(),b'old wizard')
        self.assertFalse((self.app/'performance.py').exists())
        self.assertEqual((self.root/'Projects'/'Project.json').read_bytes(),b'user project')

    def test_unknown_version_refused(self):
        (self.app/'wizard.py').write_bytes(b'unknown build')
        with self.assertRaises(ValueError):install.apply(self.root)
        self.assertEqual((self.app/'wizard.py').read_bytes(),b'unknown build')
        self.assertFalse((self.app/'performance.py').exists())

    def test_failure_rolls_back(self):
        original=install.put
        def fail(src,dst,h):
            if dst==self.app/'performance.py' and h is not None:raise OSError('simulated write failure')
            return original(src,dst,h)
        with patch.object(install,'put',side_effect=fail):
            with self.assertRaises(OSError):install.apply(self.root)
        self.assertEqual((self.app/'wizard.py').read_bytes(),b'old wizard')
        self.assertFalse((self.app/'performance.py').exists())

if __name__=='__main__':unittest.main()
