import unittest,tempfile,sys,shutil,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import install
class TestSetup(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name)/'QuickDub తెలుగు'
  self.app=self.root/'App'
  shutil.copytree(install.here/'Portable',self.app,ignore=shutil.ignore_patterns('__pycache__'))
  (self.root/'Start_Dubbing.cmd').touch()
  for name in 'qdplus saffron project_manager voice_route soundtools studio delivery inline_audio monitor multitrack'.split():
   (self.app/(name+'.py')).touch()
 def test_payload(self):
  self.assertEqual(install.preflight(self.root),0)
  for n in ('wizard.py','wizard_telugu.py','wizard_svara.py'):
   self.assertIn('acting.editor_route', (self.app/n).read_text('utf8'))
 def test_missing(self):
  (self.app/'delivery.py').unlink()
  with self.assertRaises(ValueError):install.preflight(self.root)
 def test_managed(self):
  (self.root/'QuickDub.install').touch()
  with self.assertRaises(ValueError):install.preflight(self.root)
 def test_wizard(self):
  for option in [2,6,7]:
   with patch.object(install,'message',side_effect=[1,option,1],create=True),patch.object(install,'pick_folder',return_value=self.root),patch.object(install,'setup') as run:
    install.wizard()
    if option==2:run.assert_not_called()
    else:run.assert_called_once_with(self.root.resolve(),option==6)
