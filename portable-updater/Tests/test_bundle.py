from pathlib import Path
import tempfile,sys,unittest,shutil,json
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import install
class Bundle(unittest.TestCase):
 def setUp(self):
  m=tempfile.TemporaryDirectory()
  self.addCleanup(m.cleanup)
  base=Path(m.name).resolve()
  self.root=base/'App install'
  self.pkg=base/'Updater'
  (self.root/'App').mkdir(parents=True)
  (self.root/'Start_Dubbing.cmd').touch()
  (self.root/'App/wizard.py').write_text('old')
  (self.pkg/'MithiOffline').mkdir(parents=True)
  test=self.pkg/'MithiOffline/python.exe'
  test.write_text('test')
  (self.pkg/'Runtime.json').write_text(json.dumps({'python.exe':install.checksum(test)}))
  self.dest=self.root/'MithiOffline'
  for p in [patch.object(install,'here',self.pkg),patch.object(install,'check_voice'),patch.object(install,'apply')]:
   p.start();self.addCleanup(p.stop)
 def test_new(self):
  install.setup(self.root)
  self.assertTrue((self.dest/'python.exe').exists())
  install.check_voice.assert_called_once()
 def test_existing(self):
  self.dest.mkdir();(self.dest/'custom').touch()
  install.setup(self.root)
  self.assertTrue((self.dest/'custom').exists())
  self.assertFalse((self.dest/'python.exe').exists())
 def test_failed_speech(self):
  install.check_voice.side_effect=ValueError()
  with self.assertRaises(ValueError):install.setup(self.root)
  self.assertFalse(self.dest.exists());install.apply.assert_not_called()
 def test_revert(self):
  install.apply.side_effect=ValueError()
  with self.assertRaises(ValueError):install.setup(self.root)
  self.assertFalse(self.dest.exists())
 def test_corrupt(self):
  (self.pkg/'MithiOffline/python.exe').write_text('bad')
  with self.assertRaises(ValueError):install.setup(self.root)
  self.assertFalse(self.dest.exists());install.check_voice.assert_not_called()
 def test_app_only(self):
  install.setup(self.root,False)
  install.check_voice.assert_not_called();install.apply.assert_called_once()
