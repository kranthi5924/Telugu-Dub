"""Exercise the actual wizard routing with GUI/engine doubles.
The full proprietary Windows runtime is not included in this patch.
"""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Portable'))
import embedded_subtitles as es
TREE=ast.parse((ROOT/'Portable/wizard.py').read_text('utf8'))
APP=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='app')

def load_function(name,env):
    node=next(n for n in APP.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'wizard.py','exec'),env)
    return env[name]

class Workflow(unittest.TestCase):
    def test_no_tracks_routes_to_existing_asr_and_typed_bypasses_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'video.mkv';f.write_bytes(b'media')
            state={'p':{'video':str(f)}}
            call=Mock()
            def worker(status,fn,done):done(fn())
            env=dict(Path=Path,embedded=es,state=state,commit=lambda:None,subtitle_worker=call,
                     worker=worker,subtitle_info=lambda path:(None,[],''),mb=Mock())
            fn=load_function('auto_subtitles',env)
            fn(True)
            call.assert_called_once_with(True)
            call.reset_mock();fn(True,True);call.assert_called_once_with(True,True)
    def test_direct_original_and_telugu_do_not_start_worker_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            cue=dict(start=.4,end=1.6,source='నమస్కారం!')
            for translate in [False,True]:
                with self.subTest(translate=translate):
                    rows=[]
                    p={'video':'test.mkv','rows':rows}
                    fake_es=Mock(wraps=es)
                    fake_es.extract.return_value=[dict(cue)]
                    call=Mock()
                    env=dict(Path=Path,sys=sys,embedded=fake_es,ff='ffmpeg',subtitle_capture=Mock(),
                        sf=SimpleNamespace(info=lambda path:SimpleNamespace(duration=4)),
                        plus=SimpleNamespace(cfg={'asr':'base','auto':False,'strict':False}),
                        state={'p':p},selected=lambda:[],commit=lambda:None,
                        rows=lambda:rows,stem=lambda p:dest/'vocals.wav',folder=lambda p,k:dest,
                        mb=SimpleNamespace(askyesno=lambda *args:False),refresh=lambda x:None,
                        msg=Mock(),q=Mock(),guard=lambda:None,profiles={'Natural','Angry'},
                        sp=SimpleNamespace(Popen=call),uuid=__import__('uuid'))
                    env['worker']=lambda status,work,ready:ready(work())
                    fn=load_function('subtitle_worker',env)
                    fn(translate,track={'index':3,'text':True},track_language='te')
                    call.assert_not_called()
                    self.assertEqual(len(rows),1)
                    self.assertEqual(rows[0]['source_text'],cue['source'])
                    self.assertEqual(rows[0]['text'],cue['source'] if translate else '')
                    self.assertEqual(rows[0]['original'],'')
                    self.assertEqual((rows[0]['start'],rows[0]['end']),(.4,1.6))
    def test_english_embedded_uses_existing_translation_only_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp);python=dest/'python.exe';python.touch()
            rows=[];p={'video':'test.mkv','rows':rows};cue=dict(start=.4,end=1.6,source='Hello!')
            fake_es=Mock(wraps=es);fake_es.extract.return_value=[cue]
            calls=[]
            class FakeProcess:
                def __init__(self,args,**kwargs):
                    req=json.loads(Path(args[-2]).read_text('utf8'));calls.append(req)
                    Path(args[-1]).write_text(json.dumps([dict(start=0,end=9,text='నమస్కారం!')]),encoding='utf8')
                    self.stdout=iter(['QD: Translating selected text\n'])
                    self.returncode=0
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def wait(self):return 0
            env=dict(Path=Path,sys=SimpleNamespace(executable=str(python)),embedded=fake_es,ff='ffmpeg',subtitle_capture=Mock(),
                sf=SimpleNamespace(info=lambda path:SimpleNamespace(duration=4)),
                plus=SimpleNamespace(cfg={'asr':'base','auto':False,'strict':False,'device':'CPU'}),
                state={'p':p},selected=lambda:[],commit=lambda:None,
                rows=lambda:rows,stem=lambda p:dest/'vocals.wav',folder=lambda p,k:dest,
                mb=SimpleNamespace(askyesno=lambda *args:False,askokcancel=lambda *args:True),refresh=lambda x:None,
                msg=Mock(),q=Mock(),guard=lambda:None,watch=lambda p:None,profiles={'Natural','Angry'},
                sp=SimpleNamespace(Popen=FakeProcess,PIPE=-1,CREATE_NO_WINDOW=0),home=dest,
                json=json,uuid=__import__('uuid'))
            env['worker']=lambda status,work,ready:ready(work())
            # Existing external module is provided by the Windows QuickDub install.
            from unittest.mock import patch
            with patch.dict(sys.modules,{'telugu_dialogue':SimpleNamespace(models=lambda:[])}):
                fn=load_function('subtitle_worker',env)
                fn(True,track={'index':3,'text':True},track_language='en')
            self.assertEqual(calls[0]['typed'],[cue])
            self.assertTrue(calls[0]['translate'])
            self.assertEqual(rows[0]['source_text'],'Hello!')
            self.assertEqual(rows[0]['text'],'నమస్కారం!')
            self.assertEqual((rows[0]['start'],rows[0]['end']),(.4,1.6))
if __name__=='__main__':unittest.main()
