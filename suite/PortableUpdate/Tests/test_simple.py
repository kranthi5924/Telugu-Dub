import sys, unittest, ast, io, uuid, hashlib,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np,soundfile as sf
src=Path(__file__).resolve().parents[1]/'Portable'
sys.path.insert(0,str(src))
import performance as acting
class EditorTest(unittest.TestCase):
 def test_normal(self):
  for name in ['Natural','Normal','Neutral']:
   row=acting.editor_route(dict(emotion=name,text='ఏంటి?!',strength=95,match=100),'OmniVoice','Clone')
   self.assertEqual((row['match'],row['strength'],acting.conversational(row),acting.delivery_rate(row)),(0,0,'ఏంటి?',1))
 def test_native(self):
  for choice in ['Mithi / Satvik','Svara / Telugu (Male)','Svara / Telugu (Female)']:
   row=acting.editor_route(dict(editor_voice=choice,emotion='Angry',strength=75,match=100,text='ఆగు.'),'OmniVoice','Clone')
   self.assertEqual(row['match'],0)
   self.assertEqual(acting.conversational(row),'ఆగు!')
   self.assertTrue(row['_engine']=='Mithi' or row['sv_mode']!='Clone')
   self.assertGreater(acting.delivery_rate(row),1)
   row.update(emotion='Calm',strength=70)
   self.assertLess(acting.delivery_rate(row),1)
 def test_mild(self):
  self.assertEqual(acting.conversational(dict(text='ఆగు!',emotion='Angry',strength=25)),'ఆగు.')
 def test_pronunciation(self):
  self.assertEqual(acting.conversational(dict(text='ఆగు',spoken_text='ఆగు…',emotion='Angry',strength=99)),'ఆగు…')
 def test_native_does_not_read_reference(self):
  with tempfile.TemporaryDirectory() as d:
   node=next(n for n in ast.parse((src/'wizard.py').read_text(encoding='utf8')).body if getattr(n,'name','')=='make')
   buf=io.BytesIO();sf.write(buf,np.linspace(-.3,.3,24000),24000,format='WAV')
   ref=Mock(side_effect=AssertionError('unexpected reference'))
   mt=SimpleNamespace(speak=Mock(return_value=buf.getvalue()))
   ns=dict(globals(),ref=ref,mt=mt,folder=lambda *a:Path(d),Cancelled=RuntimeError)
   exec(compile(ast.Module([node],type_ignores=[]),'make','exec'),ns)
   row=acting.editor_route(dict(start=0,end=2,editor_voice='Mithi / Nakul',text='అవును!',original='はい',strength=90,emotion='Natural'),'OmniVoice','Clone')
   path=ns['make']({},row)
   ref.assert_not_called();self.assertTrue(Path(path).is_file())
   self.assertEqual(mt.speak.call_args.args[1],'అవును.')
   self.assertEqual(row['mithi_voice'],'Nakul')
