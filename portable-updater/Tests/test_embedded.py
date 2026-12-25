"""FFmpeg integration and exact timestamp/QuickDub formatting tests."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Portable'))
import embedded_subtitles as es

class Parsing(unittest.TestCase):
    def test_stream_report(self):
        tracks=es.parse_streams('''Input #0, matroska, from 'x':
  Stream #0:0: Video: h264
  Stream #0:1[0x2](eng): Subtitle: mov_text (tx3g) (forced)
      Metadata:
        title           : English Signs
  Stream #0:2(eng): Subtitle: ass (ssa) (default)
      Metadata:
        title           : English Full
  Stream #0:3(tel): Subtitle: subrip
  Stream #0:4(jpn): Audio: opus
      Metadata:
        title           : Not a subtitle title
  Stream #0:5: Subtitle: hdmv_pgs_subtitle (pgssub)
''')
        self.assertEqual([t['index'] for t in tracks],[1,2,3,5])
        self.assertEqual(tracks[2]['title'],'')
        self.assertFalse(tracks[3]['text'])
        self.assertEqual(es.preferred(tracks[:3]),2)
        self.assertEqual(es.preferred(tracks[:3],False),1)
    def test_cues_and_markup(self):
        s='1\r\n00:00:00,125 --> 00:00:01,520\r\n<font face="test">Be<i>lie</i>ve &amp; hope</font>\r\n\r\n2\r\n00:00:01,000 --> 00:00:03,000\r\nఅవును!\r\nసరే.\r\n'
        rows=es.parse_srt(s,2.5)
        self.assertEqual(rows,[dict(start=.125,end=1.52,source='Believe & hope'),dict(start=1,end=2.5,source='అవును! సరే.')])
        result=es.merge_translation(rows,[dict(start=2,end=3,source='changed',text='నమ్ము!'),dict(text='సరే.')])
        self.assertEqual(result[0]['source'],'Believe & hope')
        self.assertEqual((result[0]['start'],result[0]['end']),(.125,1.52))
        self.assertEqual(es.project_row(result[0],True)['original'],'')
        self.assertEqual(es.project_row(rows[0])['text'],'')
        result[0].update(speaker='Ravi',emotion='Angry',strength=85)
        srt=es.format_srt(result,tagged=True,profiles={'Natural','Angry'})
        self.assertIn('[Ravi] <Angry 85> నమ్ము!',srt)
        self.assertIn('00:00:00,125 --> 00:00:01,520',srt)
        self.assertIn('<Natural 65> సరే.',srt)
        with self.assertRaises(ValueError):es.merge_translation(rows,[{'text':'one'}])
        with self.assertRaises(ValueError):es.parse_srt('nothing')
        with self.assertRaises(ValueError):es.extract('ffmpeg','ignored',{'text':False})
    def test_invalid_probe_not_no_tracks(self):
        with self.assertRaises(ValueError):es.probe('ffmpeg','ignored',lambda args:(1,b'',b'Invalid data'))

@unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg unavailable')
class MediaIntegration(unittest.TestCase):
    def test_real_multitrack_mkv_and_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            en=d/'en.srt';te=d/'te.srt'
            en.write_text('1\n00:00:00,400 --> 00:00:01,600\nHello!\n\n2\n00:00:02,000 --> 00:00:03,000\nGood morning.\n','utf8')
            te.write_text('1\n00:00:00,500 --> 00:00:01,600\nనమస్కారం!\n','utf8')
            base=d/'no subtitles.mp4'
            def run(*args):
                subprocess.run(['ffmpeg','-v','error','-y',*map(str,args)],check=True,capture_output=True)
            run('-f','lavfi','-i','color=c=black:s=160x90:r=10','-t','4','-c:v','mpeg4',base)
            self.assertEqual(es.probe('ffmpeg',base),[])
            mkv=d/'multi track.mkv'
            run('-i',base,'-i',en,'-i',te,'-map','0:v','-map','1:0','-map','2:0','-c:v','copy','-c:s','srt','-metadata:s:s:0','language=eng','-metadata:s:s:0','title=English full','-metadata:s:s:1','language=tel',mkv)
            tracks=es.probe('ffmpeg',mkv)
            self.assertEqual(len(tracks),2)
            self.assertEqual(es.preferred(tracks),1)
            english=es.extract('ffmpeg',mkv,tracks[0],4)
            self.assertEqual(len(english),2)
            self.assertEqual((english[0]['start'],english[0]['end']),(.4,1.6))
            telugu=es.extract('ffmpeg',mkv,tracks[1],4)
            self.assertEqual(telugu[0]['source'],'నమస్కారం!')
            mp4=d/'movtext.mp4'
            run('-i',base,'-i',en,'-map','0:v','-map','1:0','-c:v','copy','-c:s','mov_text','-metadata:s:s:0','language=eng',mp4)
            tracks=es.probe('ffmpeg',mp4)
            self.assertEqual(tracks[0]['codec'],'mov_text')
            self.assertEqual(es.extract('ffmpeg',mp4,tracks[0],4)[1]['source'],'Good morning.')
    @unittest.skipUnless(os.getenv('QUICKDUB_TEST_VIDEO'),'Optional user video')
    def test_user_video(self):
        path=os.environ['QUICKDUB_TEST_VIDEO']
        tracks=es.probe('ffmpeg',path)
        self.assertEqual(sum(t['text'] for t in tracks),8)
        t=next(t for t in tracks if t['index']==3)
        rows=es.extract('ffmpeg',path,t,1453.664)
        self.assertEqual(len(rows),406)
        self.assertEqual(rows[0]['source'],'The age of the shinobi is over.')
        self.assertEqual((rows[0]['start'],rows[0]['end']),(1.567,3.697))
if __name__=='__main__':unittest.main()
