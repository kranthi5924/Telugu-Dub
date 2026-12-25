import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Portable'))
import studio_svara as s
class Check(unittest.TestCase):
 def encode(self,text,add_special_tokens):
  self.words.append((text,add_special_tokens))
  return [88]
 def test_demo(self):
  for emotion,tail in [('Natural',''),('Fearful',' <fear>'),('Angry',' <anger>'),('Surprised',' <surprise>'),('Disgusted',' <disgust>')]:
   self.words=[]
   row=dict(text='ఎందుకు?',sv_mode='Telugu (Male)',emotion=emotion)
   self.assertEqual(s.prompt(self,row,[]),[128259,88,128009,128260])
   self.assertEqual(self.words,[('Telugu (Male): ఎందుకు?'+tail,True)])
 def test_clone(self):
  self.words=[]
  row=dict(text='ఎందుకు?',sv_mode='Clone',original='何ですか')
  self.assertIn(222222,s.prompt(self,row,[222222]))
  self.assertEqual(self.words,[('ఎందుకు? <neutral>',False)])
  self.assertEqual(row['original'],'何ですか')
  with self.assertRaises(ValueError):s.prompt(self,row,[])
  with self.assertRaises(ValueError):s.prompt(self,dict(row,text='Why ఎందుకు?'),[222222])
