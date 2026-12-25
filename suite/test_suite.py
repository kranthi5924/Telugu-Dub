import tempfile,io,sys,os,unittest
from pathlib import Path
from unittest.mock import patch
import install as s
class Stream(io.BytesIO):
    def geturl(self):return 'https://github.com/test'
class Test(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.exe=self.root/'tmp.exe'
        for hook in [patch.object(s,'here',self.root),patch.dict(os.environ,LOCALAPPDATA=str(self.root),APPDATA=str(self.root)),patch.object(s,'SIZE',3),patch.object(s,'SHA',s.hashlib.sha256(b'abc').hexdigest())]:
            hook.start();self.addCleanup(hook.stop)
    def test_local(self):
        (self.root/s.NAME).write_bytes(b'abc');s.acquire(self.exe)
    def test_download(self):
        with patch.object(s.urllib.request,'urlopen',return_value=Stream(b'abc')):s.acquire(self.exe)
    def test_corrupt(self):
        (self.root/s.NAME).write_bytes(b'xyz')
        with patch.object(s.subprocess,'run') as run:
            with self.assertRaises(ValueError):s.pro()
            run.assert_not_called()
    def test_existing(self):
        folder=self.root/'QuickDubPro';folder.mkdir();(folder/'QuickDub.install').touch()
        with patch.object(s,'msg',return_value=6),patch.object(s,'acquire') as get:
            s.pro();get.assert_not_called()
    def test_route(self):
        for mode in [2,6,7]:
            with patch.object(s,'msg',return_value=mode),patch.object(s,'pro',return_value='ok') as pro,patch.object(s.fresh_install,'install',return_value=None) as fresh:
                self.assertEqual(s.main(),0)
                self.assertEqual(pro.called,mode==6);self.assertEqual(fresh.called,mode!=2)
if __name__=='__main__':unittest.main()
