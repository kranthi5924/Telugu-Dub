"""Unit tests do not load the voice engines or change any real QuickDub project."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Portable'))
import performance as acting
import studio_svara

class TestActing(unittest.TestCase):
    def test_tags_and_strength(self):
        for label,tag in [('Angry','angry'),('Yelling','angry'),('Fear','fearful'),('Joy','happy'),('CryING','sad'),('ShockED','surprised'),('Disgusted','disgusted'),('Calm','neutral'),('Whisper','neutral'),('unknown','neutral')]:
            self.assertEqual(acting.plan(dict(emotion=label,strength=80))[2],tag)
        self.assertEqual(acting.plan(dict(emotion='Angry',strength=0))[2],'neutral')
        self.assertEqual(acting.plan(dict(emotion='Commanding',strength=64))[2],'neutral')
        self.assertEqual(acting.plan(dict(emotion='Commanding',strength=65))[2],'angry')
        self.assertEqual(acting.plan(dict(emotion='Angry',strength=None))[1],65)

    def test_subtitle_integrity_and_explicit_pronunciation(self):
        row=dict(text='జాన్, నువ్వు ఎక్కడికి వెళ్తున్నావు?',original='John, where are you going?',emotion='Angry',strength=90)
        old=dict(row)
        self.assertTrue(acting.wording(row).endswith('?'))
        self.assertEqual(row,old)
        row.update(spoken_text='జాన్… నువ్వు ఎక్కడికి వెళ్తున్నావు?',spoken_for=row['text'])
        self.assertEqual(acting.prepare(row)['text'],row['spoken_text'])
        self.assertEqual(row['original'],old['original'])
        self.assertEqual(row['text'],old['text'])
        row['text']='మరి నువ్వు?'
        self.assertEqual(acting.spoken(row),row['text'])

    def test_native_prompt(self):
        class Tokenizer:
            def __init__(self):self.strings=[]
            def encode(self,text,**_):self.strings.append(text);return [99]
        tok=Tokenizer()
        row=dict(text='నువ్వు రా',spoken_for='నువ్వు రా',spoken_text='నువ్వు… రా!',emotion='Urgent',strength=80,sv_mode='Telugu (Male)')
        studio_svara.prompt(tok,acting.prepare(row),[])
        self.assertEqual(tok.strings,['Telugu (Male): నువ్వు… రా! <anger>'])
        tok=Tokenizer()
        studio_svara.prompt(tok,dict(acting.prepare(row),sv_mode='Clone',original='Come here'),[1,2])
        self.assertEqual(tok.strings,['నువ్వు… రా! <angry>'])

    def test_signal_quality(self):
        sr=16000
        time=np.arange(sr*2)/sr
        tone=.14*np.sin(2*np.pi*140*time)
        f=acting.features(tone,sr)
        self.assertIsNotNone(f)
        self.assertGreater(f['voiced'],.8)
        self.assertLess(f['spread'],2)
        self.assertIsNone(acting.features(np.zeros(sr),sr))
        self.assertIsNone(acting.features(np.random.default_rng(1).normal(0,.05,sr),sr))
        self.assertIsNone(acting.features(tone[:sr//10],sr))
        self.assertIsNotNone(acting.features(np.column_stack((tone,tone)),sr))

    def test_baseline_and_review(self):
        typical=dict(level=-25,pitch=4,spread=2,rise=0,pause=.06,voiced=.8,elapsed=1.)
        loud=dict(typical,level=-14,pitch=8,spread=9,rise=1)
        rows=[dict(start=i*2,end=i*2+1,speaker='A',text='వెళ్ళు',emotion='Natural') for i in range(4)]
        with patch.object(acting,'analyse_line',side_effect=[typical,typical,typical,loud]):
            output=acting.scan('x.wav',rows,[0,1,2,3],['Calm','Urgent'],lambda *args:('Natural',.5))
        self.assertEqual(output[-1][1][0],'Urgent')
        self.assertTrue(all(r['emotion']=='Natural' for r in rows))
        with patch.object(acting,'analyse_line') as read:
            overlap=[dict(start=0,end=2,speaker='A'),dict(start=1,end=3,speaker='B')]
            output=acting.scan('x.wav',overlap,[0,1],['Urgent'])
        read.assert_not_called()
        self.assertTrue(all(x[1] is None for x in output))

if __name__=='__main__':unittest.main()
