import tempfile,sys,unittest,io,ast,hashlib,uuid
from pathlib import Path
from types import SimpleNamespace
import numpy as np,soundfile as sf
src=Path(__file__).resolve().parents[1]/'Portable'
sys.path.insert(0,str(src))
import qd_cleanup as trash
class TestUpdate(unittest.TestCase):
 def test_trash(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d).resolve();target=root/'Test';target.mkdir()
   active=root/'Other';active.mkdir()
   (target/'Project.json').write_text('{"rows":[]}')
   info=lambda p:dict(status='Trash')
   snap=trash.check(root,target,info)
   for args in [(root,target,info,target/'Project.json'),(root,target,lambda p:dict(status='Active'),None),(active,target,info,None)]:
    with self.assertRaises(ValueError):trash.remove(*args,snap)
   (target/'Takes').mkdir()
   with self.assertRaises(ValueError):trash.remove(root,target,info,None,snap)
   trash.remove(root,target,info,None,trash.check(root,target,info))
   self.assertTrue(active.exists());self.assertFalse(target.exists())
 def test_omnivoice(self):
  with tempfile.TemporaryDirectory() as d:
   node=next(n for n in ast.parse((src/'wizard.py').read_text(encoding='utf8')).body if getattr(n,'name','')=='make')
   buf=io.BytesIO();sf.write(buf,np.linspace(-.3,.3,24000),24000,format='WAV')
   requests=[]
   ns=dict(globals(),post=lambda route,data,*a:requests.append(data) or buf.getvalue(),ref=lambda *a:b'sample',folder=lambda *a:Path(d),vr=SimpleNamespace(marker=str),acting=SimpleNamespace(wording=lambda r:'edited'))
   exec(compile(ast.Module([node],type_ignores=[]),'make','exec'),ns)
   for retry in [False,True]:
    path=ns['make']({},dict(start=13.44,end=16.34,text='కవాకీ!',original='sample words',_natural_retry=retry))
    self.assertTrue(Path(path).is_file())
   self.assertEqual(requests[0]['duration'],3.2)
   self.assertNotIn('duration',requests[1])
   self.assertEqual(requests[1]['text'],'కవాకీ!')
   self.assertEqual(requests[1]['ref_text'],'sample words')
