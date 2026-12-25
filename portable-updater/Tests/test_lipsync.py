import tempfile,threading,sys,unittest
from pathlib import Path
import soundfile as sf,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Portable'))
import qd_timeline as tl
class TestEdit(unittest.TestCase):
 def test_trim(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.wav';sf.write(p,np.linspace(-.8,.8,8000),8000)
   old=p.read_bytes();r=dict(takes=[str(p),'b.wav'],pick=0)
   tl.set_window(r,[.125,.875])
   self.assertTrue(np.array_equal(tl.samples(r)[0],sf.read(p)[0][1000:7000]))
   r['pick']=1;self.assertIsNone(tl.window(r))
   r['pick']=0;tl.set_window(r,None)
   self.assertEqual(len(tl.samples(r)[0]),8000);self.assertEqual(p.read_bytes(),old)
 def test_partial(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'dub.wav'
   rows=[dict(takes=['b'],a=2,b=3),dict(takes=[],a=4,b=8),dict(takes=['a'],a=0,b=1)]
   items=tl.clips(rows,lambda r:(r['a'],r['b']))
   end=max(t[1] for t in items);self.assertEqual(end,3)
   tl.dub_audio(p,items,.5,end,lambda r,p:np.ones(48000)*.4,{},threading.Event())
   x,sr=sf.read(p);self.assertEqual(len(x),120000)
   self.assertTrue(np.allclose(x[24000:72000],0))
   self.assertTrue(np.all(x[:24000]>.39) and np.all(x[72000:]>.39))
 def test_overlap(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'dub.wav'
   tl.dub_audio(p,[(0,1,{}),(.5,1.5,{})],0,1.5,lambda r,p:np.ones(48000)*.3,{},threading.Event())
   self.assertAlmostEqual(sf.read(p)[0][35000],.6,places=3)
