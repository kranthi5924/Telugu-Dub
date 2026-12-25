"""Read uncompressed Matroska ASS/SSA and UTF-8 text tracks without FFmpeg."""
import re,struct,html
def vint(f,keep=False):
    b=f.read(1)
    if not b or not b[0]:raise ValueError('Invalid Matroska header.')
    n=9-b[0].bit_length()
    tail=f.read(n-1)
    if len(tail)!=n-1:raise ValueError('Truncated element.')
    value=int.from_bytes(b+tail,'big')
    return value if keep else value&((1<<(7*n))-1)
def parts(f,start,end):
    f.seek(start)
    while f.tell()<end:
        tag=vint(f,True);size=vint(f);a=f.tell();b=min(end,a+size)
        yield tag,a,b
        f.seek(b)
def integer(f,a,b):
    if b-a>8:raise ValueError('Bad numeric element.')
    f.seek(a);return int.from_bytes(f.read(b-a),'big')
def read(path):
    tracks={};clusters=[];scale=1000000
    with path.open('rb') as f:
        for tag,u,v in parts(f,0,path.stat().st_size):
            if tag!=0x18538067:continue
            for k,a,b in parts(f,u,v):
                if k==0x1549A966:
                    for t,x,y in parts(f,a,b):
                        if t==0x2AD7B1:scale=integer(f,x,y)
                if k==0x1F43B675:clusters.append((a,b))
                if k!=0x1654AE6B:continue
                for t,x,y in parts(f,a,b):
                    if t!=0xae:continue
                    meta={}
                    for e,l,h in parts(f,x,y):
                        if e==0xd7:meta[e]=integer(f,l,h)
                        if e in (0x86,0x22b59c,0x536e):meta[e]=f.read(min(256,h-l)).decode('utf8','replace')
                    if meta.get(0x86) in ('S_TEXT/UTF8','S_TEXT/ASS','S_TEXT/SSA'):
                        tracks[meta[0xd7]]=dict(lang=meta.get(0x22b59c,'und'),name=meta.get(0x536e,''),codec=meta[0x86],rows=[])
        for a,b in clusters:
            base=0
            for t,x,y in parts(f,a,b):
                if t==0xe7:base=integer(f,x,y)
                if t!=0xa0:continue
                block=None;dur=0
                for e,l,h in parts(f,x,y):
                    if e==0x9b:dur=integer(f,l,h)
                    if e==0xa1:
                        track=vint(f)
                        if track in tracks and 3<=h-f.tell()<65536:
                            delta,flags=struct.unpack('>hB',f.read(3))
                            if not flags&6:block=(track,delta,f.read(h-f.tell()).decode('utf8','replace'))
                if not block or not dur:continue
                track,delta,s=block;target=tracks[track]
                if target['codec']!='S_TEXT/UTF8':s=s.split(',',8)[-1]
                s=html.unescape(re.sub(r'\{[^}]*\}|</?[ibu]>','',s).replace('\\N',' ')).strip()
                if not s:continue
                start=(base+delta)*scale/1e9
                target['rows'].append(dict(start=round(start,3),end=round(start+dur*scale/1e9,3),text=s))
    return [t for t in tracks.values() if t['rows']]
