"""Local FFmpeg text subtitle discovery, extraction and QuickDub SRT formatting.

No Whisper, OCR, external services or additional models are used by this module.
"""
import html
import math
import re
import subprocess
from pathlib import Path

TEXT_CODECS = frozenset({
    'ass', 'ssa', 'subrip', 'srt', 'mov_text', 'webvtt', 'text', 'microdvd',
    'sami', 'subviewer', 'subviewer1', 'jacosub', 'mpl2', 'realtext', 'pjs',
    'vplayer', 'ttml', 'stl', 'eia_608', 'scc',
})
STREAM = re.compile(
    r'^\s*Stream #0:(\d+)(?:\[[^\]]*\])?(?:\(([^)]*)\))?\s*:\s*'
    r'([^:]+):\s*([^\s,]+)(.*)$', re.I)
CUE = re.compile(
    r'^\s*(\d+)[ \t]*\n'
    r'(\d{2,}:\d{2}:\d{2}[,.]\d{3})[ \t]*-->[ \t]*'
    r'(\d{2,}:\d{2}:\d{2}[,.]\d{3})[^\n]*\n', re.M)
FORMATTING = re.compile(r'</?(?:b|i|u|s|font|span)(?:\s+[^<>]*)?\s*>|<br\s*/?>', re.I)
EN = {'en', 'eng', 'english'}
TE = {'te', 'tel', 'telugu'}

def capture(args):
    """CLI runner for testing; GUI supplies its cancellable runner instead."""
    proc = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=False,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return proc.returncode, proc.stdout, proc.stderr

def parse_streams(report):
    """FFmpeg -i stream listing, including MP4 stream IDs and titles."""
    tracks = []
    current = None
    for line in report.splitlines():
        match = STREAM.match(line)
        if match:
            index, lang, kind, codec, flags = match.groups()
            current = None
            if kind.strip().lower() != 'subtitle':
                continue
            codec = codec.lower()
            current = dict(index=int(index), language=(lang or 'und').lower(),
                           codec=codec, title='', text=codec in TEXT_CODECS,
                           default='(default)' in flags.lower(),
                           forced='(forced)' in flags.lower())
            tracks.append(current)
        elif current:
            title = re.match(r'^\s+title\s*:\s*(.*)$', line, flags=re.I)
            if title:
                current['title'] = title.group(1).strip()
    return tracks

def probe(ff, video, run=capture):
    rc, stdout, stderr = run([str(ff), '-hide_banner', '-nostdin', '-i', str(video)])
    # FFmpeg returns 1 for an input-only invocation (no output requested).
    report = stderr.decode('utf-8', 'replace')
    if not re.search(r'^Input #0,', report, re.M):
        raise ValueError('Cannot inspect video subtitles: ' + report.strip()[-500:])
    return parse_streams(report)

def language(track):
    value = track.get('language', '').lower()
    if value in EN or value.startswith('en-'):
        return 'en'
    if value in TE or value.startswith('te-'):
        return 'te'
    if value not in ('', 'und', 'unknown'):
        return 'other'
    title = track.get('title', '')
    if re.search(r'\b(?:english|eng)\b', title, re.I):return 'en'
    if re.search(r'\b(?:telugu|tel)\b|తెలుగు', title, re.I):return 'te'
    return 'unknown'

def label(track):
    title = ' - ' + track['title'][:75] if track.get('title') else ''
    flags = ', forced' if track.get('forced') else ''
    flags += ', default' if track.get('default') else ''
    return f"#{track['index']}  {track['language'].upper()}{title} [{track['codec']}{flags}]"

def preferred(tracks, translate=True):
    """Prefer full Telugu (no translation needed), then full English."""
    def key(pair):
        i, t = pair
        title = t.get('title', '')
        partial = bool(t.get('forced') or re.search(r'\b(signs?|songs?|forced|commentary|karaoke)\b', title, re.I))
        lang = language(t)
        rank = ({'te':0,'en':1,'unknown':2,'other':3} if translate
                else {'en':0,'te':1,'unknown':2,'other':3})[lang]
        return partial, rank, not t.get('default', False), i
    return min(enumerate(tracks), key=key)[0] if tracks else None

def seconds(value):
    h, m, s = value.replace(',', '.').split(':')
    return round(int(h)*3600 + int(m)*60 + float(s), 3)

def parse_srt(raw, duration=None):
    """Keep overlapping cues, normalized timestamps and spoken source text.
    Strip formatting only, not sign/caption content, and never invent speech.
    """
    if isinstance(raw, bytes): raw = raw.decode('utf-8-sig')
    raw = raw.replace('\r\n', '\n').replace('\r', '\n')
    headers = list(CUE.finditer(raw))
    if not headers:
        raise ValueError('Embedded subtitle stream contains no timed text.')
    result = []
    for k, match in enumerate(headers):
        a, b = map(seconds, match.groups()[1:])
        if duration is not None:
            b = min(b, round(duration, 3))
        # FFmpeg's SRT can include nested font/italic markup and CRLF lines.
        body = raw[match.end():headers[k+1].start() if k+1<len(headers) else len(raw)]
        body = re.sub(r'<br\s*/?>', ' ', body, flags=re.I)
        body = FORMATTING.sub('', body)
        body = ' '.join(html.unescape(body).replace('\ufeff', '').split())
        if 0 <= a < b and body:
            result.append(dict(start=a,end=b,source=body))
    result.sort(key=lambda row: row['start'])
    if not result:
        raise ValueError('No usable subtitle cues fall inside this video.')
    return result

def extract(ff, video, track, duration=None, run=capture):
    if not track.get('text'):
        raise ValueError('Image-based or unsupported subtitles need OCR; choose a text track or Whisper.')
    rc, stdout, stderr = run([str(ff),'-hide_banner','-v','error','-nostdin','-i',str(video),
                              '-map',f"0:{int(track['index'])}",'-c:s','srt','-f','srt','pipe:1'])
    if rc:
        raise ValueError('Could not extract subtitle track: '+stderr.decode('utf8','replace')[-600:])
    return parse_srt(stdout, duration)

def merge_translation(inputs, result):
    """Existing translation-only worker must return one translation per cue.
    Keep the source track timestamps and exact source text, even if worker
    normalizes its time or source fields.
    """
    if not isinstance(result, list) or len(result) != len(inputs):
        raise ValueError('Translation did not return one line per subtitle. Original timings were not changed.')
    merged = []
    for i, (source, item) in enumerate(zip(inputs,result),1):
        if not isinstance(item,dict) or not isinstance(item.get('text'),str) or not item['text'].strip():
            raise ValueError(f'Translation missing for subtitle {i}.')
        merged.append(dict(item,**source))
    return merged

def stamp(value):
    n = round(value*1000)
    h,n=divmod(n,3600000); m,n=divmod(n,60000); s,ms=divmod(n,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def format_srt(rows, key='text', tagged=False, profiles=None):
    blocks=[]
    for row in rows:
        text=' '.join(str(row.get(key) or '').split())
        if not text:continue
        a,b=float(row['start']),float(row['end'])
        if not math.isfinite(a) or not math.isfinite(b) or a<0 or round(a*1000)>=round(b*1000):
            raise ValueError('Invalid subtitle timing.')
        if tagged:
            name=str(row.get('emotion') or 'Natural').strip().title()
            if not re.fullmatch(r'[A-Za-z]+',name) or (profiles is not None and name not in profiles):
                name='Natural'
            try: strength=max(0,min(100,int(float(row.get('strength',65)))))
            except (TypeError,ValueError,OverflowError):strength=65
            speaker=re.sub(r'[\[\]\r\n]+',' ',str(row.get('speaker') or '')).strip()[:60]
            text=(f'[{speaker}] ' if speaker else '')+f'<{name} {strength}> '+text
        blocks.append(f'{len(blocks)+1}\n{stamp(a)} --> {stamp(b)}\n{text}')
    if not blocks:raise ValueError('No dialogue to save.')
    return '\n\n'.join(blocks)+'\n'

def project_row(cue, translated=False):
    a,b=cue['start'],cue['end']
    row=dict(start=a,end=b,mute=[a,b],emotion=cue.get('emotion','Natural'),
             strength=cue.get('strength',65),match=cue.get('match',0),gain=.16,
             ref=f'{a}-{b}',original='',source_text=cue['source'],
             text=cue.get('text','') if translated else '',takes=[],pick=0)
    if cue.get('speaker'):row['speaker']=cue['speaker']
    return row
