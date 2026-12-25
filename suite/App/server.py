from pathlib import Path
import sys,os,json,re,webbrowser,secrets,threading,io,wave,uuid,shutil,subprocess,tempfile,math,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
app=Path(__file__).resolve().parent
sys.path.insert(0,str(app))
import embedded_subtitles as es,performance as acting,qd_cleanup as trash
rt=app.parent/'MithiOffline'
data=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'QuickDubFreshData'
token=secrets.token_urlsafe(30)
voices='Satvik Anirban Nakul Vasant Siddhant Charvi Ahana Vaidehi Malini Jahnavi'.split()
styles='Normal Calm Tender Hesitant Worried Fearful Sad Angry Urgent Surprised Mocking Commanding Joyful Crying Whisper Shouting Disgusted Excited Heartbroken Furious Sarcastic Confused Determined Terrified Laughing'.split()
def parse(s):
    rows=[]
    for cue in es.parse_srt(s.lstrip('\ufeff')):
        m=re.fullmatch(r'(?:\[([^\]]+)\]\s*)?(?:<([A-Za-z]+)\s*(\d+)?%?>\s*)?(.*)',cue.pop('source'))
        name,e,k,t=m.groups()
        rows.append(dict(cue,speaker=name or 'Speaker',emotion=e if e in styles else 'Normal',strength=min(100,int(k or 60)),text=t,voice='Satvik',offset=0,left=0,right=0,takes=[],pick=0))
    return rows
def pid(x):
    if not re.fullmatch('[a-f0-9]{32}',str(x)):raise ValueError('Invalid project or audio ID.')
    return x
def info(folder):return json.loads((folder/'Project.json').read_text('utf8'))
def project(key):
    d=data/pid(key)
    if d.resolve()!=d or not d.is_dir():raise ValueError('Project not found.')
    return d
def write(d,p):
    tmp=d/'Project.tmp'
    tmp.write_text(json.dumps(p,ensure_ascii=False),'utf8')
    tmp.replace(d/'Project.json')
def speak(d,r):
    import numpy as np
    global engine
    text=acting.conversational(r)
    if len(text)>800 or not re.search('[అ-హ]',text) or any(c.isalpha() and not '\u0c00'<=c<='\u0c7f' for c in text):raise ValueError('Enter Telugu script for this line. Split long dialogue into shorter lines.')
    if r['voice'] not in voices:raise ValueError('Select a voice.')
    if engine is None:
        os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
        sys.path.insert(0,str(rt/'model'))
        import torch
        torch.set_num_threads(min(4,os.cpu_count() or 1))
        from run import Mithi
        engine=Mithi(device='cpu')
        engine.initial_pitch=engine.settings['pitch_shift']
    name,k,_=acting.plan(r)
    pitch,gap=0,.14
    if name in 'angry furious urgent shouting excited joyful surprised laughing terrified'.split():pitch,gap=1.7,.075
    elif name in 'sad calm tender heartbroken whisper crying hesitant'.split():pitch,gap=-1.25,.24
    elif name in 'fearful worried confused'.split():pitch,gap=1,.21
    elif name in 'commanding determined disgusted sarcastic mocking'.split():pitch,gap=-.65,.12
    engine.settings['pitch_shift']=engine.initial_pitch+k*pitch/100
    x=engine.synthesize(text,lang='te',voice=r['voice'].lower(),seed=secrets.randbelow(100000),gap=.14+k*(gap-.14)/100)
    if len(x)<240 or not np.isfinite(x).all() or np.max(abs(x))<.004:raise ValueError('No clear speech. Check the line and retry.')
    key=uuid.uuid4().hex
    engine.save(x,str(d/(key+'.wav')))
    return dict(id=key,duration=len(x)/24000,voice=r['voice'],text=r['text'],emotion=r['emotion'],strength=r['strength'])
engine=None
lock=threading.Lock()
def api(route,q):
    if route=='list':
        items=[]
        for d in data.iterdir():
            if not re.fullmatch('[a-f0-9]{32}',d.name) or d.resolve()!=d:continue
            try:
                p=info(d);items.append(dict(id=d.name,name=p['name'],status=p['status'],count=len(p['rows']),date=d.stat().st_mtime))
            except (ValueError,KeyError,OSError):continue
        return dict(items=sorted(items,key=lambda i:-i['date']),voices=voices,styles=styles)
    if route=='tracks':
        import mkv
        path=Path(q['path'].strip().strip('"'))
        if not path.is_absolute() or str(path).startswith(chr(92)*2) or path.suffix.lower()!='.mkv' or not path.is_file():
            raise ValueError('Enter the full local path to an MKV file.')
        tracks=mkv.read(path)
        return [dict(name=t['lang']+' '+t['name'],srt=es.format_srt(t['rows'])) for t in tracks]
    if route=='parse':return parse(q['text'])
    if route=='srt':
        rows=[dict(r,emotion='Natural' if r['emotion']=='Normal' else r['emotion']) for r in q['rows']]
        return es.format_srt(rows,tagged=q['tagged'])
    if route=='new':
        key=uuid.uuid4().hex;d=data/key;d.mkdir()
        p=dict(id=key,status='Active',name=q['name'][:100],rows=[])
        write(d,p);return p
    d=project(q['id']);p=info(d)
    if route=='delete':
        if p['status']!='Trash' or p['name']!=q['confirm']:raise ValueError('Confirm the exact project name.')
        trash.remove(data,d,info,None,trash.check(data,d,info));return True
    if route=='status':
        if q['status'] not in ('Active','Trash'):raise ValueError('Invalid status.')
        p['status']=q['status'];write(d,p);return True
    if p['status']!='Active':raise ValueError('Restore the project first.')
    if route=='open':return p
    if route=='save':
        for r in q['rows']:
            if not (0<=r['start']<r['end']<=86400):raise ValueError('Check line start and end times.')
        p.update(rows=q['rows'],name=q['name'][:100]);write(d,p);return True
    if route=='dub':return speak(d,q['row'])
    raise ValueError('Unknown command.')
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send_bytes(self,b,typ='application/json',code=200):
        self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(b)
    def run(self):
        if self.headers.get('Host')!=self.server.host:return self.send_error(403)
        path=urlsplit(self.path).path
        prefix='/'+token+'/'
        if not path.startswith(prefix):return self.send_error(404)
        route=path[len(prefix):]
        if self.command=='GET':
            if route=='':return self.send_bytes((app/'index.html').read_bytes(),'text/html; charset=utf-8')
            if route.startswith('audio/'):
                _,d,t=route.split('/')
                return self.send_bytes((project(d)/(pid(t)+'.wav')).read_bytes(),'audio/wav')
            return self.send_error(404)
        if self.headers.get('Origin')!='http://'+self.server.host or self.headers.get('X-QD')!='1':return self.send_error(403)
        n=int(self.headers['Content-Length'])
        if n<0 or n>32000000:raise ValueError('Request too large.')
        q=json.loads(self.rfile.read(n))
        with lock:reply=api(route,q)
        self.send_bytes(json.dumps(reply,ensure_ascii=False).encode())
    def do_GET(self):
        try:self.run()
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:
            traceback.print_exc();self.send_bytes(json.dumps(str(e)).encode(),code=400)
    do_POST=do_GET
def serve():
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.host='127.0.0.1:'+str(server.server_port)
    return server
if __name__=='__main__':
    if '--test' in sys.argv:
        assert parse('1\n00:00:00,000 --> 00:00:01,000\n[Speaker] <Calm 40> హలో')[0]['strength']==40
        assert (app/'index.html').is_file()
        serve().server_close()
        if '--speech' in sys.argv:
            folder=Path(sys.argv[-1])
            take=speak(folder,dict(text='నమస్కారం. తెలుగు డబ్బింగ్ మొదలుపెడదాం.',voice='Satvik',emotion='Normal',strength=0))
            (folder/(take['id']+'.wav')).replace(folder/'sample.wav')
    else:
        data.mkdir(exist_ok=True,parents=True)
        server=serve();url='http://'+server.host+'/'+token+'/'
        print('QuickDub Fresh • Keep this window open. Close it to quit.\n'+url,flush=True)
        try:os.startfile(url) if sys.platform=='win32' else webbrowser.open(url)
        except OSError:print('Open the local address shown above in Edge or Chrome.')
        server.serve_forever()
