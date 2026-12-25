# Opt in before importing GUI dependencies so Windows renders fonts at native DPI.
import sys
if sys.platform == 'win32':
 import ctypes
 ctypes.windll.user32.SetProcessDPIAware()
import voice_route as vr
import qd_timeline as tl, qd_mithi as mt
import soundtools as stools
import shutil
import monitor
import multitrack,hashlib
import qdplus as plus
import studio
import performance as acting
import embedded_subtitles as embedded
from delivery import profiles, express, label
import json,sys,os,time,subprocess as sp,re,threading,queue,winsound,uuid,io,urllib.request as net
from pathlib import Path
import numpy as np,soundfile as sf,imageio_ffmpeg
from scipy.signal import resample_poly,butter,sosfilt,fftconvolve
import tkinter as tk
from tkinter import simpledialog,ttk,filedialog as fd,messagebox as mb
profiles.update(plus.extra)
home=Path(__file__).resolve().parent
os.chdir(home)
base=home.parent
if not (base/'DKC-VoiceStudio').exists():base=Path.home()/'Documents/Codex/2026-12-17/new-chat'
jobs=base/'DKC-Studio-Data/dub_jobs'
ff=imageio_ffmpeg.get_ffmpeg_exe()
url='http://127.0.0.1:18797/'
opener=net.build_opener(net.ProxyHandler({}))
def ensure():
 def ready():
  try:return b'DKC Voice Studio' in opener.open(url,timeout=2).read()
  except Exception:return False
 if ready():return
 p=sp.Popen([sys.executable,str(base/'DKC-VoiceStudio/launch_dkc.py'),'--test'],creationflags=sp.CREATE_NO_WINDOW)
 for _ in range(150):
  if ready():return
  if p.poll()!=None:break
  time.sleep(1)
 raise RuntimeError('Open DKC Voice Studio on port 18797 and retry.')
def post(route,fields,wav,key):
 data=b''.join(f'--dkc123\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k,v in fields.items() if v!='')
 data+=f'--dkc123\r\nContent-Disposition: form-data; name="{key}"; filename="audio.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode()+wav+b'\r\n--dkc123--\r\n'
 req=net.Request(url+route,data,{'Origin':url[:-1],'Content-Type':'multipart/form-data; boundary=dkc123'})
 try:return opener.open(req,timeout=600).read()
 except net.HTTPError as e:raise ValueError(e.read().decode()[:400]) from e
def run(*args,raw=None):
 guard()
 with sp.Popen([ff,'-v','error','-nostdin',*map(str,args)],stdin=sp.PIPE if raw is not None else sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW) as child:
  watch(child);output,error=child.communicate(raw)
  guard()
  if child.returncode:raise ValueError(error.decode(errors='replace')[-400:])
  return output

def subtitle_capture(args):
 guard()
 with sp.Popen(args,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW) as child:
  watch(child);output,error=child.communicate()
  guard()
  return child.returncode,output,error

def subtitle_info(video):
 # Only cache the listing for the unchanged file. A failed probe does not
 # prevent a video from being used with the existing transcription workflow.
 path=Path(video).resolve()
 st=path.stat();key=(str(path),st.st_size,st.st_mtime_ns)
 try:return key,embedded.probe(ff,path,subtitle_capture),''
 except Cancelled:raise
 except Exception as exc:return key,[],str(exc)

def prepare(video):
 ensure()
 audio=run('-i',video,'-vn','-ac',2,'-ar',44100,'-f','wav','-')
 j=json.loads(post('dub/upload',dict(input_type='audio',source_lang='te',separate_background='true'),audio,'video'))['job_id']
 for _ in range(600):
  guard()
  try:
   if min(sf.info(jobs/j/f).duration for f in ('vocals.wav','no_vocals.wav'))>0:
    time.sleep(1)
    return dict(video=str(video),job=j,rows=[])
  except Exception:pass
  time.sleep(1)
 raise ValueError('Stem separation timed out. Check VoiceStudio.')
def stem(p):return jobs/p['job']/'vocals.wav'
main=home.parent
projects=main/'Projects'
projects.mkdir(exist_ok=True)
bank=main/'Voices'
def folder(p,kind):
 d=projects/p['_folder']/kind
 d.mkdir(parents=True,exist_ok=True)
 return d
def organize(p,path):
 path=Path(path).resolve()
 if path.parent.parent==projects and path.name=='Project.json':
  key=path.parent.name
 else:
  name=re.sub(r'[^\w .-]','_',Path(p['video']).stem)[:42].strip(' .') or 'Video'
  key=name+'_'+path.stem[-12:]
  if (projects/key/'Project.json').exists():key+='_'+uuid.uuid4().hex[:6]
 p['_folder']=key
 for k in ('Takes','Previews','Exports','Subtitles'):folder(p,k)
 for r in p['rows']:
  takes=[]
  for t in r['takes']:
   src=(path.parent/t).resolve()
   if not src.exists() and not Path(t).is_absolute():src=(home/t).resolve()
   dst=folder(p,'Takes')/src.name
   if src!=dst and src.is_file():
    if dst.exists() and dst.read_bytes()!=src.read_bytes():dst=dst.with_name(uuid.uuid4().hex+'.wav')
    if not dst.exists():shutil.copy2(src,dst)
   takes.append(str(dst if dst.exists() else src))
  r['takes']=takes
 return projects/key/'Project.json'
def persist(p,path):
 obj=dict(p,rows=[dict(r,takes=[os.path.relpath(t,path.parent) if Path(t).is_relative_to(path.parent) else t for t in r['takes']]) for r in p['rows']])
 tmp=path.with_suffix('.tmp')
 tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
 tmp.replace(path)
bank.mkdir(exist_ok=True)
def voices():
 return {v['name']:v for v in [json.loads(f.read_text(encoding='utf8')) for f in bank.glob('*.json')]}
def detect(p):
 with sf.SoundFile(stem(p)) as f:
  dt=.04
  vals=[np.sqrt(np.mean(x**2)) for x in f.blocks(blocksize=round(f.samplerate*dt),dtype='float32')]
  duration=len(f)/f.samplerate
 x=np.array(vals)
 idx=np.flatnonzero(x>max(.0035,np.percentile(x,97)*.065))
 out=[]
 for group in np.split(idx,np.where(np.diff(idx)>9)[0]+1):
  if len(group)<5:continue
  a=max(0,group[0]*dt-.08);b=min(duration,group[-1]*dt+.16)
  while b-a>10:
   l=int((a+4)/dt);h=int((a+9)/dt)
   t=(l+np.argmin(x[l:h]))*dt
   out.append((a,t));a=t
  out.append((a,b))
 return [dict(start=round(float(a),3),end=round(float(b),3),mute=[round(float(a),3),round(float(b),3)],gain=.16,ref=f'{a:.3f}-{b:.3f}',original='',text='',takes=[],pick=0) for a,b in out]
def ref(p,row):
 v=voices().get(row['ref'])
 if v:return (bank/v['file']).read_bytes()
 if row['ref'] in ('Ravana','Hanuman calm','Hanuman roar'):
  return Path({'Ravana':'lanka','Hanuman calm':'anj','Hanuman roar':'anjfull'}[row['ref']]+'.wav').read_bytes()
 with sf.SoundFile(stem(p)) as f:
  r=f.samplerate
  parts=[]
  for pair in row['ref'].split(','):
   a,b=map(float,pair.split('-'))
   if not 0<=a<b<=len(f)/r+.03:raise ValueError('Check reference seconds')
   f.seek(round(a*r));parts.append(f.read(round((b-a)*r),always_2d=True).mean(1))
 y=np.concatenate(parts)
 if not .99<=len(y)/r<=15.01:raise ValueError('Choose 1 to 15 seconds of a single voice. Combine clips like 1-4,54-57')
 out=io.BytesIO();sf.write(out,resample_poly(y,24000,r),24000,format='WAV')
 return out.getvalue()
def is_scene(p):
 if p['job'] in ('3da7f5df','b13cc8a6'):return True
 try:
  f=stem(p).with_name('original.wav')
  g=jobs/'b13cc8a6/original.wav'
  if sf.info(f).frames!=sf.info(g).frames:return False
  return all(np.array_equal(sf.read(f,start=i,frames=8000)[0],sf.read(g,start=i,frames=8000)[0]) for i in (590000,1600000,3300000))
 except Exception:return False
def transcribe_local(data):
 from faster_whisper import WhisperModel
 cache=Path.home()/'AppData/Local/OmniVoice/hf_cache/models--Systran--faster-whisper-base/snapshots'
 folder=next(cache.glob('*/model.bin')).parent
 if not hasattr(transcribe_local,'model'):
  transcribe_local.model=WhisperModel(str(folder),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
 x,s=sf.read(io.BytesIO(data))
 if x.ndim>1:x=x.mean(1)
 chunks,_=transcribe_local.model.transcribe(resample_poly(x,16000,s).astype('float32'),vad_filter=False,beam_size=3,condition_on_previous_text=False)
 return ' '.join(c.text.strip() for c in chunks if c.avg_logprob> -1.0 and c.no_speech_prob<.55).strip()
class Cancelled(Exception):pass
localtask=threading.local()
def guard():
 stop=getattr(localtask,'event',None)
 if stop and stop.is_set():raise Cancelled()
def watch(proc):
 stop=getattr(localtask,'event',None)
 if stop is None:return
 def monitor():
  while proc.poll() is None:
   if stop.wait(.15):
    if proc.poll() is None:proc.kill()
    return
 threading.Thread(target=monitor,daemon=True).start()

def interruptible(stop,fn,*args):
 if stop.is_set():raise Cancelled()
 result=queue.Queue()
 def call():
  try:
   if not stop.is_set():result.put((True,fn(*args)))
  except Exception as e:result.put((False,e))
 threading.Thread(target=call,daemon=True).start()
 while not stop.is_set():
  try:ok,value=result.get(timeout=.08)
  except queue.Empty:continue
  if stop.is_set():break
  if ok:return value
  raise value
 raise Cancelled()
def make(p,row,stop=None):
 def wait(fn,*args):
  return interruptible(stop,fn,*args) if stop is not None else fn(*args)
 a,b=row['start'],row['end']
 lock=p.get('locks',{}).get(row.get('speaker'))
 if lock:
  if row['ref']!=lock['ref']:raise ValueError('Restore the locked reference or unlock this speaker first.')
  row['original']=lock['original'] or row['original']
 native=row.get('_engine')=='Mithi' or row.get('_engine')=='Svara' and row.get('sv_mode','Clone')!='Clone'
 if native and lock:raise ValueError('This character has a locked voice. Select Clone or unlock the character first.')
 audio=b'' if native else ref(p,row)
 if lock:
  digest=p.get('voice_hashes',{}).get(row['speaker'])
  if digest and digest!=hashlib.sha256(audio).hexdigest():raise ValueError('Locked audio has changed. Check the sample and lock again.')
 engine=row.get('_engine','OmniVoice')
 phrase=acting.conversational(row) if row.get('_editor_delivery') else acting.wording(row)
 if engine=='Mithi':wav=mt.speak(row,phrase,stop,Cancelled)
 elif engine=='Svara':
  prompt=acting.prepare(row)
  if row.get('_editor_delivery'):prompt['text']=phrase
  wav=vr.run_svara(sys.modules[__name__],prompt,audio,stop)
 else:
  def request():
   fields=dict(text=phrase,language='te',engine='omnivoice',ref_text=row['original'],effect_preset='raw')
   if row.get('_natural_retry'):
    fields['text']=row['text'].strip()
   elif not row.get('_editor_delivery'):fields['duration']=round(max(.7,b-a+.30),3)
   return wait(post,'generate',fields,audio,'ref_audio')
  try:wav=request()
  except ValueError as e:
   if 'REFERENCE_STT_MISSING' not in str(e):raise
   try:words=wait(transcribe_local,audio)
   except Cancelled:raise
   except Exception:words=''
   if not words:raise ValueError('Sample transcript missing. Click Hear sample. Type what the speaker says in Original words, or choose a clear 3 to 10 second recording of that speaker. Then retry.')
   row['original']=words
   wav=request()
 x,r=sf.read(io.BytesIO(wav))
 if x.ndim>1:x=x.mean(1)
 active=np.flatnonzero(abs(x)>.013)
 if len(active)<100:raise ValueError('Empty take. Try a cleaner reference.')
 path=folder(p,'Takes')/(('mithi' if engine=='Mithi' else vr.marker(engine))+'_'+uuid.uuid4().hex+'.wav')
 path.parent.mkdir(exist_ok=True)
 sf.write(path,x[max(0,active[0]-int(.065*r)):active[-1]+int(.09*r)],r)
 return str(path)
def fit(row,p=None):
 x,r=tl.samples(row)
 dur=row['end']-row['start']
 if x.ndim>1:x=x.mean(axis=1)
 if not len(x) or dur<=0:raise ValueError('Empty take or invalid duration.')
 speed=min(3,max(.45,plus.speed(row)))
 # Reuse pitch-preserving atempo stages. Avoid scaling beyond the subtitle boundary.
 full=sf.info(row['takes'][row['pick']]).duration if tl.window(row) else len(x)/r
 goal=min(dur,full/max(.84,full/dur)/speed)*(len(x)/r/full)
 simple=Path(row['takes'][row['pick']]).name in row.get('editor_delivery_takes',{})
 if simple:
  if not acting.plan(row)[1]:row=dict(row,match=0,strength=0,emotion='Natural')
  goal=min(dur,len(x)/r/speed/acting.delivery_rate(row))
 filters,n=plus.atempo(x,r,max(.02,goal))
 raw=run('-f','f32le','-ar',r,'-ac',1,'-i','-','-af',f'aresample=48000,{filters}','-f','f32le','-',raw=x.astype('f').tobytes())
 y=np.frombuffer(raw,dtype='f').astype(float)
 n=min(n,max(1,round(dur*48000)))
 if not len(y) or len(y)<.70*n:
  y=np.interp(np.linspace(0,len(x)-1,n),np.arange(len(x)),x)
 elif len(y)>n:y=np.interp(np.linspace(0,len(y)-1,n),np.arange(len(y)),y)
 y=sosfilt(butter(2,57,'highpass',fs=48000,output='sos'),y)
 y+=.15*sosfilt(butter(2,1800,'highpass',fs=48000,output='sos'),y)
 y*=row['gain']/max(np.std(y),.001)
 if not simple or acting.plan(row)[1]:
  y=plus.enhance(express(y,row),row)
 if p is not None and (not simple or row.get('match',0)):y=studio.direct(y,row,stem(p))
 if row.get('master',True):y=studio.master(y)
 y=.78*np.tanh(y/.78)
 m=min(360,len(y)//2)
 y[:m]*=np.linspace(0,1,m);y[-m:]*=np.linspace(1,0,m)
 return y*row.get('dublevel',100)/100
def render(p,out,window=None,report=None,with_bgm=True):
 if not p['rows']:raise ValueError('Add a line first')
 s=48000
 offset=window[0] if window else 0
 seek=['-ss',offset,'-t',window[1]-offset] if window else []
 src=np.frombuffer(run(*seek,'-i',p['video'],'-vn','-ac',2,'-ar',s,'-f','f32le','-'),dtype='f').reshape(-1,2)
 bgfile=stem(p).with_name('no_vocals.wav')
 sr=sf.info(bgfile).samplerate
 bg,r=sf.read(bgfile,start=round(offset*sr),frames=round(len(src)*sr/s) if window else -1,always_2d=True,dtype='float32')
 bg=resample_poly(bg,s,r,axis=0)
 if abs(len(bg)-len(src))>s*.25:raise ValueError('Wrong background length')
 mix=src.copy();direct=np.zeros(len(src),dtype='f')
 mask=np.zeros_like(direct);duck=mask.copy()
 def fade(env,a,b,f):
  i,j=max(0,round(a*s)),min(len(src),round(b*s))
  if i>=j:raise ValueError('Check times')
  t=np.arange(j-i)
  env[i:j]=np.maximum(env[i:j],np.minimum(1,np.minimum(t+1,j-i-t)/(s*f)))
 for ix,row in enumerate(p['rows']):
  guard()
  if report:report(ix,len(p['rows']))
  if not row['takes']:raise ValueError('Generate all clips first')
  a,b=(t-offset for t in plus.timing(row))
  fade(mask,row['mute'][0]-offset-.06,row['mute'][1]-offset+.06,.06)
  fade(duck,a-.09,b+.1,.12)
  i=round(a*s);y=fit(row,p)[:len(src)-i];direct[i:i+len(y)]+=y
 n=min(len(src),len(bg))
 mix[:n]+=(bg[:n]-mix[:n])*mask[:n,None]
 mix*=(1-.24*duck[:,None])
 if not with_bgm:mix.fill(0)
 mix*=p.get('music',100)/100
 direct*=p.get('dialogue',100)/100
 if with_bgm:
  for item in p['rows']:
   i=max(0,round((item['start']-offset)*s));j=min(len(mix),round((item['end']-offset)*s))
   if j<=i:continue
   if item.get('bedlevel',100)!=100:
    gain=item['bedlevel']/100
    ramp=np.minimum(1,np.minimum(np.arange(j-i)+1,np.arange(j-i,0,-1))/480)
    mix[i:j]*=(1+(gain-1)*ramp[:,None])
  for item in p['rows']:
   if not item.get('fxfile'):continue
   i=max(0,round((item['start']-offset)*s));j=min(len(mix),round((item['end']-offset)*s))
   if j>i:mix[i:j]+=multitrack.fx(item,folder(p,'Takes'),j-i)[:,None]
 mix+=direct[:,None]
 rng=np.random.default_rng(32)
 for k in range(2):
  t=np.arange(int(.79*s))/s
  ir=rng.normal(size=len(t))*np.exp(-t*8.2)*(t>.038)
  ir=sosfilt(butter(2,4200,fs=s,output='sos'),ir)
  ir*=.107/np.linalg.norm(ir)
  ir[int((.066+.016*k)*s)]+=.079
  ir[int((.156-.018*k)*s)]+=.054
  mix[:,k]+=fftconvolve(direct,ir.astype('f'))[:len(src)]
 hot=abs(mix)>.78
 mix[hot]=np.sign(mix[hot])*(.78+.2*np.tanh((abs(mix[hot])-.78)/.2))
 if report:report(len(p['rows']),len(p['rows']))
 if out is None:return monitor.tempmix(mix)
 codec=['-c:v','copy'] if not window and Path(p['video']).suffix.lower() in ['.mp4','.m4v'] else ['-c:v','libx264','-preset','veryfast','-crf','17','-pix_fmt','yuv420p']
 run('-n',*seek,'-i',p['video'],'-f','f32le','-ar',s,'-ac',2,'-i','-','-map','0:v:0','-map','1:a:0',*codec,'-c:a','aac','-b:a','320k','-metadata:s:a:0','language=tel','-movflags','+faststart',out,raw=mix.tobytes())
def preview(p,row,out):
 if not row['takes']:raise ValueError('Generate a take first.')
 a=max(0,min(plus.timing(row)[0],row['mute'][0])-.65)
 b=min(sf.info(stem(p)).duration,max(plus.timing(row)[1],row['mute'][1])+.85)
 render(dict(p,rows=[row]),out,(a,b))
 return out
class SamplePlayer:
 def __init__(self,root):
  import tempfile
  self.root=root
  self.temp=tempfile.TemporaryDirectory(prefix='QuickDubVoice_')
  self.seq=0
  self.current=None
  self.results=queue.Queue()
  self.closed=False
 def stop(self,event=None):
  self.seq+=1
  if self.current:
   winsound.PlaySound(None,0)
   try:self.current.unlink(missing_ok=True)
   except OSError:pass
   self.current=None
 def listen(self,source):
  self.stop()
  token=self.seq
  def prepare():
   try:
    data=source() if callable(source) else source
    if not self.closed and token==self.seq:self.results.put((token,data))
   except Exception as exc:self.results.put((token,exc))
  threading.Thread(target=prepare,daemon=True).start()
  def poll_sample():
   if self.closed or token!=self.seq:return
   while True:
    try:key,data=self.results.get_nowait()
    except queue.Empty:self.root.after(20,poll_sample);return
    if key==token:break
   try:
    if isinstance(data,Exception):raise data
    self.current=Path(self.temp.name)/f'{token}.wav'
    self.current.write_bytes(data)
    winsound.PlaySound(str(self.current),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
   except Exception as e:mb.showerror('Voice preview',str(e),parent=self.root)
  self.root.after(10,poll_sample)
 def bind(self,box,event,callback):
  box.bind(event,self.stop,add='+')
  box.bind('<Destroy>',self.stop,add='+')
  box.bind('<Double-Button-1>',lambda e:box.after_idle(callback),add='+')
  box.bind('<Return>',lambda e:callback(),add='+')
  box.winfo_toplevel().bind('<Escape>',self.stop,add='+')
 def close(self):
  self.closed=True
  self.stop()
  try:self.temp.cleanup()
  except OSError:pass
def app():
 root=tk.Tk();audition=SamplePlayer(root);root.title('QuickDub Pro   |   Studio Tools')
 dpi=ctypes.windll.user32.GetDpiForSystem() if sys.platform=='win32' else root.winfo_fpixels('1i')
 scale=max(1,min(dpi/96,(root.winfo_screenwidth()-32)/1100,(root.winfo_screenheight()-76)/720))
 def dpi_px(n,factor=scale):return round(n*factor)
 root.tk.call('tk','scaling',scale*96/72)
 root.geometry(f'{min(dpi_px(1240),root.winfo_screenwidth()-32)}x{min(dpi_px(828),root.winfo_screenheight()-76)}')
 root.minsize(min(dpi_px(920),root.winfo_screenwidth()-32),min(dpi_px(620),root.winfo_screenheight()-76))
 ink='#f5f3f0';dim='#b1ada9';nav='#141416';paper='#0e0e10';white='#19191c';teal='#ff8b28';mint='#ffa041';edge='#2a2a2e'
 root.config(bg=paper)
 state=dict(i=None,busy=False,page=0);q=queue.Queue();msg=tk.StringVar()
 buttons=[]
 ink0=ink
 nav='#141416'
 paper,white,teal,ink,dim,edge=plus.colors.get(plus.cfg['theme'],plus.colors['Midnight']);root.config(bg=paper)
 st=ttk.Style();st.theme_use('clam')
 st.configure('Treeview',background=white,fieldbackground=white,foreground=ink,rowheight=dpi_px(40),font=('Nirmala UI',11),borderwidth=0)
 st.map('Treeview',background=[('selected','#65320d')],foreground=[('selected','#f5f3f0')])
 st.configure('Treeview.Heading',font=('Segoe UI',10,'bold'),foreground=dim,background='#202023',padding=6,relief='flat')
 for name in ['TEntry','TCombobox']:
  st.configure(name,padding=6,fieldbackground=white,bordercolor=edge,lightcolor=edge,darkcolor=edge)
  st.map(name,bordercolor=[('focus',teal)])
  st.configure(name,foreground=ink,insertcolor=ink,background='#2a2a2e',arrowcolor=ink)
  st.map(name,fieldbackground=[('readonly',white)],foreground=[('readonly',ink)])
 root.option_add('*TCombobox*Listbox.background',white)
 root.option_add('*TCombobox*Listbox.foreground',ink)
 root.option_add('*Listbox.background',white)
 root.option_add('*Listbox.foreground',ink)
 st.configure('TLabel',background=white,foreground=ink)
 st.configure('TFrame',background=white)
 st.configure('Vertical.TScrollbar',background='#3c3b3f',troughcolor=paper,bordercolor=paper,lightcolor=paper,darkcolor=paper,arrowcolor=dim,arrowsize=11)
 st.map('Vertical.TScrollbar',background=[('active','#60564c')])
 st.map('Treeview.Heading',background=[('active',edge)])
 st.configure('Treeview',bordercolor=edge,lightcolor=edge,darkcolor=edge)
 root.option_add('*TCombobox*Listbox.selectBackground','#60350f')
 root.option_add('*TCombobox*Listbox.selectForeground','#fff6e7')
 st.configure('Horizontal.TProgressbar',background=teal,troughcolor=edge)
 def F(p,bg=None,**kw):return tk.Frame(p,bg=bg or p['bg'],**kw)
 def L(p,t='',sz=10,fg=ink,b=False,**kw):
  return tk.Label(p,text=t,font=('Segoe UI',sz,'bold' if b else 'normal'),fg=fg,bg=p['bg'],anchor='w',justify='left',**kw)
 def button(p,t,fn,main=False,side='left'):
  def safe():
   if state['busy']:
    if state.get('review') and w in listen_buttons:
     try:
      if w is audio_btn:save_audio()
      elif w is dub_btn:
       state['review'].stop()
       play()
      else:
       audition.stop()
       state['review'].listen(listen_buttons[w])
     except Exception as e:mb.showerror('QuickDub',str(e))
    return
   try:fn()
   except Exception as e:mb.showerror('QuickDub',str(e))
  col=teal if main else '#2a2a2e';hover='#ffac56' if main else '#3c3b3f'
  w=tk.Button(p,text=t,command=safe,relief='flat',bd=0,highlightthickness=0,font=('Segoe UI',9,'bold' if main else 'normal'),cursor='hand2',padx=8,pady=6,bg=col,fg='#211307' if main and plus.cfg['theme']=='Saffron' else ink,activebackground=hover,activeforeground='#221305' if main else ink)
  if getattr(p,'master',None) is rail:w.config(pady=5)
  w.bind('<Enter>',lambda e:w.config(bg=hover));w.bind('<Leave>',lambda e:w.config(bg=col))
  if side:w.pack(side=side,padx=(0,7))
  buttons.append(w);return w
 def strip(p,gap=5):
  f=F(p);f.pack(fill='x',pady=gap);return f
 def card(p):
  return F(p,white,highlightthickness=1,highlightbackground=edge,padx=13,pady=11)
 import saffron as desk
 def choose_settings():plus.page_settings(root,sys.modules[__name__],worker,msg)
 shell=desk.Shell(root,dpi_px,state,dict(home=lambda:navigate(0),video=lambda:navigate(1),new=lambda:new(),browse=lambda:project(),wand=lambda:browsevoices('Design'),people=lambda:browsevoices(),folder=lambda:manage_projects(),tracks=lambda:open_multitrack(),settings=choose_settings))
 rail=shell.rail
 steps=['Video','Subtitles','Voices','Takes','Export']
 labels=['Home','Subtitles','Voices','Takes','Export']
 hints=['','Import or edit dialogue and assign each line to a speaker.','Choose a reference for each speaker.','Adjust delivery, generate takes and compare the results.','Watch your dub and choose the background audio.']
 tabs=[]
 for i,(name,k) in enumerate(zip(steps,('video','cc','people','mic','upload'))):
  w=L(rail,'',10,ink,False,padx=dpi_px(11),pady=dpi_px(7),compound='left',image=desk.icon(k,dim,dpi_px(18)),cursor='hand2')
  w.key=k;w.pack(fill='x',padx=dpi_px(10),pady=1);tabs.append(w)
  w.bind('<Button-1>',lambda e,k=i:navigate(k))
  w.bind('<Enter>',lambda e,k=i:e.widget.config(bg=desk.HOVER) if k!=state['page'] else None)
  w.bind('<Leave>',lambda e,k=i:e.widget.config(bg=nav) if k!=state['page'] else None)
 desk.rule(rail,padx=12,pady=dpi_px(9))
 stats=F(rail,nav,padx=4,pady=4)
 status=L(stats,'Project progress',9,dim,True);status.pack(anchor='w')
 gauge=tk.Canvas(stats,height=4,width=126,bg=edge,highlightthickness=0);gauge.pack(fill='x',pady=(7,6))
 count=L(stats,'',9,dim);count.pack(anchor='w')
 tools=F(rail);tools.pack(side='bottom',fill='x',padx=10,pady=(3,9))
 for caption,key in [('Voice design','wand'),('Voice library','people'),('Settings','settings')]:
  desk.action(tools,caption,key,lambda k=key:shell.go(k),dpi_px).pack(fill='x',pady=1)
 frame_edge=F(root,edge,width=1);frame_edge.pack(side='left',fill='y')
 area=F(root,padx=dpi_px(18),pady=dpi_px(12));area.pack(fill='both',expand=True)
 state['engine']=vr.default(Path(__file__).stem)
 meta=F(area);meta.pack(fill='x')
 shell.header(area,meta)

 enginebox=ttk.Combobox(meta,state='readonly',width=12,values=['OmniVoice','Svara','Mithi'])
 enginebox.set(state['engine']);enginebox.pack(side='right')
 L(meta,'Dub engine   ',9,dim,True).pack(side='right')
 state['sv_mode']='Clone'
 modebox=ttk.Combobox(meta,state='readonly',width=16,values=['Clone','Telugu (Male)','Telugu (Female)'])
 mbox=ttk.Combobox(meta,state='readonly',width=12,values=mt.VOICES)
 mbox.current(0)
 def assign_mithi(e):
  if state['busy'] or state.get('i') is None or not state.get('p'):return
  r=rows()[state['i']];name=r.get('speaker')
  for item in rows():
   if item is r or (name and item.get('speaker')==name):item['mithi_voice']=mbox.get()
  save();msg.set('Mithi voice set for '+(name or 'this line')+'. Generate a new take.')
 mbox.bind('<<ComboboxSelected>>',assign_mithi)
 def resetmode():
  modebox.set(state['sv_mode'])
  modebox.pack_forget();mbox.pack_forget()
  if state['engine']=='Mithi':mbox.pack(side='right',padx=(0,10))
  if state['engine']=='Svara':modebox.pack(side='right',padx=(0,14))
 def pickmode(e):
  state['sv_mode']=modebox.get()
  msg.set('Using assigned voices.' if state['sv_mode']=='Clone' else 'One built-in voice for new takes. Locked characters require Clone.')
 modebox.bind('<<ComboboxSelected>>',pickmode)
 resetmode()
 def change_engine(name):
  if state['busy']:enginebox.set(state['engine']);return
  if name=='Svara':
   try:vr.preflight()
   except Exception:
    enginebox.set(state['engine']);raise
  if name=='Mithi':mt.ready()
  else:vr.remember(name)
  state['engine']=name;enginebox.set(name);resetmode();display_cue()
  msg.set('New takes use '+name+'. Saved takes are unchanged.')
 def pickengine(e):
  try:change_engine(enginebox.get())
  except Exception as exc:enginebox.set(state['engine']);mb.showerror('Dub engine',str(exc))
 enginebox.bind('<<ComboboxSelected>>',pickengine)
 title=L(meta,'',10,ink,True);title.pack(side='left',fill='x',expand=True)
 head=L(area,'',16,ink,True);head.pack(fill='x',pady=(4,0))
 hint=L(area,'',10,dim);hint.pack(fill='x',pady=(0,12))
 footer=F(area);footer.pack(side='bottom',fill='x',pady=(10,0))
 progress=ttk.Progressbar(area,mode='indeterminate')
 body=F(area);body.pack(fill='both',expand=True)
 pages=[card(body) for _ in steps]
 landing,sub,voice,takes,final=pages
 library=F(body)
 table=ttk.Treeview(library,columns=('num','time','ref','count','feel','line','source','who'),show='headings',height=3,selectmode='extended')
 for c,t,w in [('num','S.No',52),('source','Original dialogue',210),('who','Speaker',110),('time','Time (s)',122),('ref','Speaker / sample',153),('count','Take',62),('feel','Emotion',137),('line','Telugu dialogue',280)]:
  table.heading(c,text=t,anchor='w');table.column(c,width=w,stretch=c in ('line','source'),minwidth=50)
 scroll=ttk.Scrollbar(library,command=table.yview);scroll.pack(side='right',fill='y')
 table.tag_configure('stripe',background='#202023')
 table.configure(yscrollcommand=scroll.set);table.pack(fill='both',expand=True)
 fields=[None]*6
 def entry(p,k,name,w):
  f=F(p);f.pack(side='left',padx=(0,10));L(f,name,9,dim,True).pack(anchor='w')
  field=(ttk.Combobox if k==5 else ttk.Entry)(f,width=w,font=('Segoe UI',10))
  field.pack();fields[k]=field
 def textbox(p,name):
  L(p,name,9,dim,True).pack(anchor='w',pady=(6,3))
  w=tk.Text(p,height=2,font=('Nirmala UI',12),wrap='word',padx=9,pady=6,fg=ink,bg='#0e0e10',insertbackground=teal,relief='flat',highlightthickness=1,highlightbackground=edge,highlightcolor=teal)
  w.pack(fill='x');return w
 subtools=strip(sub,0);edit=F(sub)
 line=textbox(edit,'Telugu dialogue')
 times=strip(edit);entry(times,0,'Start (s)',9);entry(times,1,'End (s)',9)
 extra=F(edit);entry(extra,2,'Mute from',10);entry(extra,3,'Mute to',10)
 first=strip(voice,0);entry(first,5,'Saved voice or seconds from this video',32)
 orig=textbox(voice,'Original words in the sample  •  enter these if automatic transcription fails')
 vtools=strip(voice)
 gt=strip(takes);select=strip(takes)
 pick=ttk.Combobox(select,state='readonly',width=14,font=('Segoe UI',11));pick.pack(side='left',padx=(0,10))
 volume=strip(takes)
 ef=F(volume);ef.pack(side='left',padx=(0,15))
 L(ef,'Emotion',9,dim,True).pack(anchor='w')
 feel=ttk.Combobox(ef,state='readonly',values=list(profiles),width=15,font=('Segoe UI',10));feel.pack();feel.current(0)
 sfm=F(volume);sfm.pack(side='left',padx=(0,20))
 intensity=tk.IntVar(value=65)
 slabel=L(sfm,'Intensity',9,dim,True);slabel.pack(anchor='w')
 def showlevel(*_):slabel.config(text=f'Intensity    {intensity.get()}%')
 intensity.trace_add('write',showlevel)
 scale=tk.Scale(sfm,from_=0,to=100,orient='horizontal',variable=intensity,showvalue=False,length=174,highlightthickness=0,bg=white,troughcolor='#65320d',activebackground=teal,sliderrelief='flat',bd=1)
 scale.pack(pady=4)
 entry(volume,4,'Voice level',8)
 cue=L(volume,'',9,dim,wraplength=172)
 cue.pack(side='left',padx=10)
 def display_cue(*args):cue.config(text=acting.hint(state['engine'],feel.get(),intensity.get()))
 intensity.trace_add('write',display_cue)

 display_cue()
 back=button(footer,'Back',lambda:navigate(state['page']-1),False,None)
 nxt=button(footer,'Next',lambda:navigate(state['page']+1),True,None)
 note=L(footer,'',9,dim,textvariable=msg,wraplength=410)
 def floating(event):
  if event.widget!=root or not state['busy'] or not plus.cfg['mini'] or state.get('mini'):return
  def showmini():
   if not state['busy'] or root.state()!='iconic' or state.get('mini'):return
   m=state['mini']=tk.Toplevel(root);m.title('QuickDub progress');m.attributes('-topmost',True);m.config(bg=nav)
   m.geometry(f"425x115+{max(0,root.winfo_screenwidth()-455)}+{max(0,root.winfo_screenheight()-225)}")
   tk.Label(m,textvariable=msg,bg=nav,fg='white',wraplength=401).pack(pady=8)
   tk.Button(m,text='Restore',command=root.deiconify,bg=teal,fg='white',relief='flat').pack(side='left',padx=20)
   tk.Button(m,text='Cancel',command=cancel_generation,bg='#a42839',fg='white',relief='flat').pack(side='right',padx=20)
   m.protocol('WM_DELETE_WINDOW',root.deiconify)
  root.after(80,showmini)
 root.bind('<Unmap>',floating,add='+')
 root.bind('<Map>',lambda e:state.pop('mini').destroy() if e.widget==root and state.get('mini') else None,add='+')
 def cancel_generation():
  stop=state.get('cancel')
  if stop is None:return
  stop.set()
  cancel_button.config(state='disabled',text='Cancelling...')
  msg.set('Cancelling current task…')
 cancel_button=tk.Button(footer,text='Cancel dubbing',command=cancel_generation,bg='#a42839',fg='white',font=('Segoe UI',10,'bold'),padx=12,pady=8,relief='flat')
 def report(n,total):
  guard()
  q.put(('count',(n,total)))
 def meter():
  if state.get('meter') and state.get('cancel') and not state['cancel'].is_set():
   n,total=state['meter']
   elapsed=time.monotonic()-state['start']
   remain=elapsed*(total-n)/n if n else None
   eta=('Estimating...' if not n else ('Finishing...' if n==total else 'About '+monitor.clock(remain)+' left'))
   if n and remain is not None and n<total and remain<1:eta='Finishing current line...'
   msg.set(f"{state['task']}   {n}/{total}   {int(n*100/total)}%    {eta}")
  root.after(500,meter)
 meter()
 def busy(v):
  if v:audition.stop()
  state['busy']=v
  mbox.config(state='disabled' if v else 'readonly')
  enginebox.config(state='disabled' if v else 'readonly');modebox.config(state='disabled' if v else 'readonly')
  if not v:
   if state.get('mini'):state.pop('mini').destroy()
   if state.get('review'):
    state.pop('review').close()
   state.pop('cancel',None)
   cancel_button.pack_forget()
  if v:progress.config(mode='indeterminate');progress.pack(side='bottom',fill='x',before=footer);progress.start(12)
  else:state.pop('meter',None);progress.stop();progress.pack_forget()
  feel.configure(state='disabled' if v else 'readonly');scale.configure(state='disabled' if v else 'normal')
  for b in buttons:b.configure(state='disabled' if v else 'normal')
  for w in fields+[orig,line]:w.configure(state='disabled' if v else 'normal')
  pick.configure(state='disabled' if v else 'readonly')
  table.configure(selectmode='none' if v and not state.get('review') else 'extended')
  if v and state.get('review'):sync_listen()
 def worker(status,fn,done):
  stop=state.setdefault('cancel',threading.Event())
  cancel_button.config(state='normal',text='Cancel')
  cancel_button.pack(side='right',before=note,padx=5)
  state.update(start=time.monotonic(),task='Dubbing' if 'Starting' in status else 'Mixing');busy(True);msg.set(status)
  def go():
   try:
    localtask.event=stop
    value=fn();guard();q.put((done,value))
   except Exception as e:q.put((None,str(e)))
  threading.Thread(target=go,daemon=True).start()
 def poll():
  try:
   fn,x=q.get_nowait()
   if fn=='count':
    state['meter']=x
    progress.stop();progress.config(mode='determinate',maximum=x[1],value=x[0])
   elif fn=='msg':msg.set(x)
   elif fn=='live':
    if state.get('review'):
     idx,status=x
     r=rows()[idx]
     table.set(str(idx),'count','...' if status=='Generating' else str(r['pick']+1)+'/'+str(len(r['takes'])))
     if state['i']==idx and status=='Completed':sync_listen()
   else:
    aborted=state.get('cancel') and state['cancel'].is_set()
    busy(False)
    if aborted:
     if 'p' in state:refresh(state['i'])
     msg.set('Cancelled. Finished takes kept.')
    elif fn:fn(x)
    else:
     if 'p' in state:refresh(state['i'])
     msg.set('Please check this step.');mb.showerror('QuickDub',x)
  except queue.Empty:pass
  except Exception as e:mb.showerror('QuickDub',str(e))
  root.after(1 if not q.empty() else 90,poll)
 def history_move(backward):
  if state['busy'] or not state.get('page') or 'p' not in state:return
  if editor_values()!=state.get('shown'):commit()
  src,dst=('past','future') if backward else ('future','past')
  if not state[src]:msg.set('No more changes in this direction.');return
  snap,idx=state[src][-1]
  restored=json.loads(snap)
  persist(restored,state['path'])
  state[src].pop()
  state[dst].append((state['snapshot'],state['i']))
  state.update(p=restored,snapshot=snap)
  player.stop();audition.stop();state.pop('out',None)
  if not rows():state['page']=1
  elif state['page']==4 and any(not x['takes'] for x in rows()):state['page']=3
  refresh(min(idx or 0,len(rows())-1) if rows() else None,restore=True)
  msg.set(('Undo' if backward else 'Redo')+f"   |   {len(state['past'])} undo, {len(state['future'])} redo available")
 def history_key(e,backward):
  if getattr(root,'active_page',None) or e.widget.winfo_toplevel()!=root or not state.get('page'):return
  try:history_move(backward)
  except Exception as exc:mb.showerror('QuickDub',str(exc))
  return 'break'
 def editor_values():
  return tuple(x.get() for x in fields)+(line.get('1.0','end-1c'),orig.get('1.0','end-1c'),feel.get(),intensity.get(),pick.current())
 def checkpoint(e=None):
  timer=state.pop('typing_timer',None)
  if timer:root.after_cancel(timer)
  def flush():
   state.pop('typing_timer',None)
   if state['busy'] or not state.get('page') or state['i'] is None or (plus.cfg['roman'] and root.focus_get()==line):return
   if editor_values()!=state.get('shown'):
    try:commit()
    except ValueError:pass
  state['typing_timer']=root.after(700,flush)
 def studio_tools():
  commit()
  if not rows():raise ValueError('Import subtitles or find speech first.')
  player.stop();p=state['p'];i=state['i'];r=rows()[i];source=stem(p)
  def panel(title_,size='710x535'):
   w=pm.Page(root,title_)
   f=F(w,white,padx=18,pady=14);f.pack(fill='both',expand=True)
   return w,f
  def btn(parent,text,fn,primary=False):
   def invoke():
    try:fn()
    except Exception as e:mb.showerror('Studio tools',str(e),parent=parent.winfo_toplevel())
   b=tk.Button(parent,text=text,command=invoke,bg=teal if primary else '#2a2a2e',fg='white' if primary else ink,relief='flat',padx=10,pady=7,font=('Segoe UI',10,'bold'),cursor='hand2')
   b.pack(side='left',padx=(0,6));return b
  def listen(data):audition.listen(data)
  def assign(x,v):
   if x['ref']!=v['name']:x.update(ref=v['name'],original=v['words'],takes=[],pick=0)
  def detect_people():
   n=simpledialog.askinteger('Speakers','How many speakers? Use 0 to estimate.',initialvalue=0,minvalue=0,maxvalue=30,parent=w)
   if n is None:return
   if all(x.get('speaker') for x in rows()):raise ValueError('All lines already have speaker names. Use Rename to change a name.')
   w.destroy()
   def ready(groups):
    for j,name in groups.items():
     if not rows()[j].get('speaker'):rows()[j]['speaker']=name
    refresh(i);msg.set('Estimated speaker groups. Check short lines and rename speakers.')
   worker('Grouping voices ...',lambda:stools.group(source,rows(),n),ready)
  def rename(single):
   old=r.get('speaker','')
   name=simpledialog.askstring('Speaker','New speaker name',initialvalue=old,parent=w)
   if not name or not name.strip() or name.strip()==old:return
   name=name.strip()
   if name in p.get('locks',{}):raise ValueError('Unlock the destination speaker before reassigning.')
   for x in rows():
    if x is r or (old and not single and x.get('speaker')==old):x.update(speaker=name,auto_group=False)
   if old in p.get('locks',{}) and not single:
    p['locks'][name]=p['locks'].pop(old)
    if old in p.get('voice_hashes',{}):p['voice_hashes'][name]=p['voice_hashes'].pop(old)
   w.destroy();refresh(i)
  def extract_all():
   w.destroy()
   def ready(result):
    bankupdate();msg.set(f'{len(result)} samples saved. Review transcripts in Voices before generation.')
   worker('Extracting reference clips and transcribing ...',lambda:stools.extract(source,rows(),bank,transcribe_local),ready)
  def quick_audition():
   if not r['text']:raise ValueError('Enter dialogue first.')
   sample=r.copy();sample.pop('spoken_text',None);sample.pop('spoken_for',None);sample['text']=' '.join(r['text'].split()[:5]);sample['end']=sample['start']+min(3.5,max(1.2,r['end']-r['start']))
   w.destroy()
   def work():
    sample.update(_engine=state['engine'],sv_mode=state['sv_mode'])
    if sample['_engine']=='OmniVoice':ensure()
    path=Path(make(p,sample))
    try:
     sample.update(takes=[str(path)],pick=0)
     audio=fit(sample,p)
     buf=io.BytesIO();sf.write(buf,audio,48000,format='WAV');return buf.getvalue()
    finally:path.unlink(missing_ok=True)
   def ready(data):msg.set('Sample only. No take added.');listen(data)
   worker('Generating a short Telugu sample ...',work,ready)
  def timeline():
   w.destroy();win,b=panel('Dialogue timing','760x410')
   length=sf.info(source).duration
   a=max(0,r['start']-1.5);z=min(length,r['end']+1.5)
   x=stools.read(source,a,z)
   L(b,'Drag either edge to trim. Listen before saving the new timing.',10,dim).pack(anchor='w')
   c=tk.Canvas(b,width=710,height=164,bg=nav,highlightthickness=0);c.pack(pady=12)
   lab=L(b,'',11,ink,True);lab.pack(anchor='w')
   bounds=[r['start'],r['end']];idx=[0]
   def px(v):return 5+700*(v-a)/(z-a)
   heights=[float(np.max(abs(y))) if len(y) else 0 for y in np.array_split(x,350)]
   def draw():
    c.delete('all');l,h=map(px,bounds)
    c.create_rectangle(l,0,h,164,fill='#402716',outline='')
    for j,v in enumerate(heights):
     xx=5+2*j;hh=max(1,v*70/max(max(heights),.001))
     c.create_line(xx,82-hh,xx,82+hh,fill=mint if l<=xx<=h else '#806148')
    for xx in [l,h]:c.create_line(xx,0,xx,164,fill='#ffa041',width=4)
    lab.config(text=f'{bounds[0]:.3f} s      —      {bounds[1]:.3f} s        {bounds[1]-bounds[0]:.2f} seconds')
   def drag(e):
    j=idx[0];t=round(a+(e.x-5)/700*(z-a),3)
    bounds[j]=max(a,min(t,bounds[1]-.25)) if not j else min(z,max(t,bounds[0]+.25))
    draw()
   def start(e):idx[0]=min([0,1],key=lambda j:abs(px(bounds[j])-e.x));drag(e)
   c.bind('<Button-1>',start);c.bind('<B1-Motion>',drag);draw()
   def apply():
    if any(t is not r and t['start']<bounds[1] and t['end']>bounds[0] for t in rows()) and not mb.askyesno('Overlap','Overlap another dialogue?',parent=win):return
    r.update(start=bounds[0],end=bounds[1],mute=bounds[:]);win.destroy();refresh(i)
   bar=strip(b,12);btn(bar,'Listen',lambda:listen(stools.wav(stools.read(source,*bounds))));btn(bar,'Save timing',apply,True)
  def mixer():
   w.destroy();win,b=panel('Mix levels','520x340')
   values={}
   for key,name in [('music','Background and effects'),('dialogue','Dubbed voices')]:
    L(b,name,11,ink,True).pack(anchor='w')
    scale_=tk.Scale(b,from_=0,to=150,orient='horizontal',length=445,bg=white,fg=ink,highlightthickness=0)
    scale_.set(p.get(key,100));scale_.pack();values[key]=scale_
   def apply():
    player.stop();p.update({k:v.get() for k,v in values.items()});save();win.destroy();msg.set('Mix saved. Replay the preview to hear changes.')
   btn(strip(b),'Save levels (%)',apply,True)
  def library(matches=None):
   if matches is None:w.destroy()
   win,b=panel('Voice matches' if matches else 'Emotion library')
   L(b,'Select multiple clips with Ctrl. Their spoken words are combined in list order.',10,dim).pack(anchor='w',pady=6)
   items=matches if matches else [(None,v) for v in voices().values()]
   box=tk.Listbox(b,selectmode='extended',exportselection=False,height=10,font=('Segoe UI',11))
   box.pack(fill='both',expand=True)
   for score,v in items:box.insert('end',(f'{score:.3f}    ' if score is not None else '')+v['name']+'    '+v.get('speaker','')+'   '+v.get('emotion',''))
   if items:box.selection_set(0)
   line_=strip(b);tag=ttk.Entry(line_,width=22);tag.insert(0,r.get('speaker',''));tag.pack(side='left',padx=4)
   emo=ttk.Combobox(line_,values=list(profiles)+['Crying','Whisper','Shouting'],state='readonly');emo.set(r.get('emotion','Natural'));emo.pack(side='left')
   def chosen():
    if not box.curselection():raise ValueError('Select samples first. Use Extract or VoiceStudio library to add voices.')
    return [items[j][1] for j in box.curselection()]
   def combined():
    return stools.join([stools.read(bank/v['file']) for v in chosen()])
   def store():
    name=tag.get().strip()
    if not name:raise ValueError('Enter a speaker name.')
    words=' '.join(v['words'] for v in chosen()) if all(v['words'] for v in chosen()) else ''
    words=simpledialog.askstring('Reference words','Confirm the original words in sample order',initialvalue=words,parent=win)
    if words is None:return
    v=stools.store(bank,combined(),name+' / '+emo.get(),words,name,emo.get())
    bankupdate();items.append((None,v));box.insert('end',v['name']);box.selection_clear(0,'end');box.selection_set('end');box.see('end')
   def use():
    if r.get('speaker') in p.get('locks',{}):raise ValueError('Unlock voice first.')
    if len(chosen())!=1:raise ValueError('Save combined samples first.')
    assign(r,chosen()[0]);win.destroy();refresh(i)
   def preview_voice():
    try:files=[bank/v['file'] for v in chosen()]
    except Exception as e:mb.showerror('Voice preview',str(e),parent=win);return
    audition.listen(lambda:stools.join([stools.read(f) for f in files]))
   audition.bind(box,'<<ListboxSelect>>',preview_voice)
   bar=strip(b);btn(bar,'Listen',preview_voice);btn(bar,'Save as reference',store);btn(bar,'Use for line',use,True)
  def route():
   known={(v.get('speaker'),v.get('emotion')):v for v in sorted(voices().values(),key=lambda v:(bank/v['file']).stat().st_mtime) if v.get('speaker')}
   edits=[]
   for x in rows():
    who=x.get('speaker')
    if not who or who in p.get('locks',{}):continue
    e=x.get('emotion','Natural')
    v=known.get((who,e)) or known.get((who,{'Sad':'Crying','Angry':'Shouting','Tender':'Whisper'}.get(e))) or known.get((who,'Natural'))
    if v and x['ref']!=v['name']:edits.append((x,v))
   if not edits:raise ValueError('No new matches. Check speaker names, emotion samples and locks.')
   if mb.askyesno('Emotion library',f'Apply matching references to {len(edits)} lines? Those lines need new takes. Locked speakers are skipped.',parent=w):
    for x,v in edits:assign(x,v)
    w.destroy();refresh(i)
  def match():
   w.destroy()
   def work():
    import voice_library as vl
    origin=stools.embedding(stools.clip(source,r));results=[]
    for item in vl.catalog(base):
     try:vl.cache(item,run,bank)
     except ValueError:continue
    for v in voices().values():
     try:results.append((float(origin@stools.embedding(stools.read(bank/v['file']))),v))
     except (OSError,ValueError):pass
    if not results:raise ValueError('No usable saved samples.')
    return sorted(results,key=lambda pair:-pair[0])
   def ready(scores):
    bankupdate();library(scores)
   worker('Comparing speaker recordings ...',work,ready)
  def review(all_):
   todo=[(j,x) for j,x in enumerate(rows()) if x['takes'] and (all_ or j==i)]
   if not todo:raise ValueError('Generate a take first.')
   w.destroy()
   def work():
    results=[]
    for k,(j,x) in enumerate(todo):
     guard()
     q.put(('msg',f'Checking take {k+1} / {len(todo)}'))
     try:
      sim,ratio,heard=stools.check(stools.read(x['takes'][x['pick']]),x['text'],stools.read(ref(p,x)))
      flags=('Voice? ' if sim is None or sim<.32 else '')+('Words?' if ratio<.90 else '')
      results.append((j,f'{j+1}   {flags or "OK"}   Voice {sim if sim is None else round(sim,2)}    Text {ratio:.0%}    {heard}'))
     except Exception as e:results.append((j,f'{j+1}   Check unavailable   {e}'))
    return results
   def ready(results):
    win,b=panel('Take review')
    L(b,'Approximate checks. Short lines and accents can trigger false warnings.',10,dim).pack(anchor='w')
    box=tk.Listbox(b,font=('Nirmala UI',11));box.pack(fill='both',expand=True)
    for _,txt in results:box.insert('end',txt)
    def jump():
     if not box.curselection():return
     j=results[box.curselection()[0]][0];win.destroy();refresh(j)
    def replay():
     if box.curselection():
      target=rows()[results[box.curselection()[0]][0]]
      listen(stools.wav(resample_poly(fit(target,p),1,3)))
    bar=strip(b);btn(bar,'Play take',replay);btn(bar,'Go to selected line',jump,True);msg.set('Review complete.')
   worker('Checking voice and Telugu words ...',work,ready)
  w,b=panel('Studio tools','720x550')
  px=dpi_px
  paper='#0e0e10';night='#f5f3f0';purple='#ff8b28'
  w.config(bg=paper);b.config(bg=paper,padx=px(24),pady=px(16))
  tight=root.winfo_height()<px(700)
  def text(parent,value,size=10,color=ink,bold=False,**opt):
   return tk.Label(parent,text=value,bg=parent['bg'],fg=color,bd=0,padx=0,pady=0,font=('Segoe UI',size,'bold' if bold else 'normal'),**opt)
  def run_tool(fn):
   try:fn()
   except Exception as error:mb.showerror('Studio tools',str(error),parent=root)
  def action(parent,value,fn,primary=False):
   bg=purple if primary else '#3c3b3f'
   ctl=tk.Button(parent,text=value,command=lambda:run_tool(fn),font=('Segoe UI',10,'bold'),fg='white',bg=bg,relief='flat',bd=0,padx=px(13),pady=px(7),cursor='hand2',activebackground='#ff8b28',activeforeground='white')
   ctl.bind('<Enter>',lambda e:ctl.config(bg='#ff8b28' if primary else '#3c3b3f'))
   ctl.bind('<Leave>',lambda e:ctl.config(bg=bg))
   return ctl
  hero=F(b,'#19191c',padx=px(20),pady=px(12 if tight else 18));hero.pack(fill='x')
  left=F(hero);left.pack(side='left',fill='both',expand=True)
  start,end=r['start'],r['end']
  def stamp(t):return f'{int(t)//60:02}:{t%60:05.2f}'
  text(left,f'LINE  {i+1:02}  /  {len(rows()):02}      ·      {stamp(start)}   –   {stamp(end)}',9,'#b1ada9',True).pack(anchor='w')
  linebox=F(left);linebox.pack(fill='x',pady=(px(5),0))
  text(linebox,(r.get('speaker') or 'Unassigned')[:22],14,'white',True).pack(side='left')
  text(linebox,'   /   ',13,'#806148').pack(side='left')
  phrase=' '.join(r['text'].split())
  title=tk.Label(linebox,text=phrase,fg='#f5f3f0',font=('Nirmala UI',13),bg=hero['bg'],anchor='w',bd=0)
  title.pack(side='left',fill='x',expand=True)
  def fitline(event):
   import tkinter.font as font
   ft=font.Font(font=title['font']);v=phrase
   while v and ft.measure(v+'…')>event.width-6:v=v[:-1]
   title.config(text=v+'…' if v!=phrase else v)
  title.bind('<Configure>',fitline)
  if not tight:text(left,(r.get('emotion') or 'Natural')+f'     ·     {end-start:.2f} s     ·     '+str(len(r.get('takes',[])))+(' take' if len(r.get('takes',[]))==1 else ' takes'),10,'#b1ada9').pack(anchor='w',pady=(px(5),0))
  right=F(hero);right.pack(side='right')
  def original():audition.listen(stools.wav(stools.clip(source,r)))
  action(right,' Play original',original,True).pack(side='left')
  action(right,'■   Stop',audition.stop).pack(side='left',padx=(px(7),0))
  try:
   audio=stools.read(source,start,min(start+60,end))
   peaks=[np.max(np.abs(part)) for part in np.array_split(audio,92)] if len(audio)>=92 else []
   if peaks and root.winfo_width()>=px(1040):
    wave=tk.Canvas(hero,width=px(206),height=px(52),bg=hero['bg'],highlightthickness=0)
    wave.pack(side='right',padx=px(22))
    for j,peak in enumerate(peaks):
     h=px(1+22*(peak/max(.00001,max(peaks)))**.64)
     wave.create_line(px(j*2.22+1),px(26)-h,px(j*2.22+1),px(26)+h,width=px(1.4),fill='#ffa041' if j<50 else '#ffa041')
  except (OSError,RuntimeError,ValueError):pass
  w.bind('<Destroy>',lambda e:audition.stop() if e.widget==w else None,add='+')
  groups=[
   ('Speaker groups', [('Detect speakers',detect_people),('Rename group',lambda:rename(False)),('Change line speaker',lambda:rename(True))]),
   ('Voice samples', [('Extract by speaker',extract_all),('Find closest voices',match),('Emotion library',library)]),
   ('Performance',[('Apply emotion samples',route),('Quick audition',quick_audition)]),
   ('Timing and sound',[('Waveform',timeline),('Mix levels',mixer)]),
   ('Quality checks',[('Check this take',lambda:review(False)),('Check all takes',lambda:review(True))])
  ]
  colors=[('#402716','#ffb76e'),('#183b40','#ffb76e'),('#452f2a','#ffbf91'),('#203553','#ffa041'),('#173a34','#86dfbd')]
  icons=['\ue716','\ue720','\ue768','\ue9e9','\ue73e']
  names=['Speakers','Voice samples','Performance','Timing & sound','Quality checks']
  board=F(b,paper);board.pack(fill='both',expand=True,pady=(px(14),0))
  for col in range(6):board.columnconfigure(col,weight=1,uniform='grid')
  for y,weight in enumerate((4,3)):board.rowconfigure(y,weight=weight)
  for k,(_,items) in enumerate(groups):
   soft,accent=colors[k]
   card=F(board,white,highlightbackground='#2a2a2e',highlightthickness=1,padx=px(15),pady=px(6 if tight else 10))
   card.grid(row=int(k>=2),column=k*3 if k<2 else (k-2)*2,columnspan=3 if k<2 else 2,sticky='nsew',padx=(0 if k in (0,2) else px(6),0 if k in (1,4) else px(6)),pady=(0 if k<2 else px(12),0))
   head=F(card);head.pack(fill='x',pady=(0,px(4)))
   tk.Label(head,text=icons[k],bg=soft,fg=accent,font=('Segoe MDL2 Assets',13),padx=px(7),pady=px(6)).pack(side='left')
   text(head,names[k],12,night,True).pack(side='left',padx=px(10))
   for label_,fn in items:
    F(card,'#f5f3f0',height=1).pack(fill='x')
    cell=F(card,white,cursor='hand2');cell.pack(fill='both',expand=True)
    arrow=text(cell,'›',15,'#b1ada9');arrow.pack(side='right',padx=px(7))
    opt=tk.Button(cell,text=label_,command=lambda fn=fn:run_tool(fn),anchor='w',font=('Segoe UI',10),relief='flat',bd=0,fg='#f5f3f0',bg=white,cursor='hand2',activebackground=soft,activeforeground=accent,padx=px(6),pady=0)
    opt.pack(side='left',fill='both',expand=True)
    def shade(on,c=cell,btn_=opt,arr=arrow,tint=soft,fg=accent):
     c.config(bg=tint if on else white);btn_.config(bg=c['bg'],fg=fg if on else '#f5f3f0');arr.config(bg=c['bg'],fg=fg if on else '#b1ada9')
    for widget in (cell,opt,arrow):
     widget.bind('<Enter>',lambda e,h=shade:h(True))
     widget.bind('<Leave>',lambda e,h=shade:h(False))
    arrow.bind('<Button-1>',lambda e,b_=opt:b_.invoke())
 def save(previous=None):
  snap=json.dumps(state['p'],ensure_ascii=False,sort_keys=True)
  if snap!=state.get('snapshot'):
   if state.get('snapshot') is not None:
    state['past'].append((state['snapshot'],state['i'] if previous is None else previous));state['past']=state['past'][-100:]
   state.update(snapshot=snap,future=[])
  persist(state['p'],state['path'])
 def display(i):
  state['i']=i
  r=rows()[i] if i!=None else dict(start=0,end=3,mute=[0,3],gain=.16,ref='0-3',text='',original='',takes=[],pick=0)
  lockbtn.configure(text='Unlock voice' if r.get('speaker') in state.get('p',{}).get('locks',{}) else 'Lock voice')
  mbox.set(r.get('mithi_voice','Satvik'))
  feel.set(r.get('emotion','Natural'));intensity.set(r.get('strength',65))
  for field,val in zip(fields,[r['start'],r['end'],*r['mute'],r['gain'],r['ref']]):
   field.delete(0,'end');field.insert(0,val)
  for box,key in [(orig,'original'),(line,'text')]:
   box.delete('1.0','end');box.insert('1.0',r[key])
  pick['values']=[str(j+1)+' / '+('Mithi' if Path(path).name.startswith('mithi_') else vr.provenance(path)) for j,path in enumerate(r['takes'])]
  pick.set('')
  if r['takes']:pick.current(r['pick'])
  state['shown']=editor_values()
 def rows():return state['p']['rows']
 def rowvalues(j,r):
  return (j+1,f"{r['start']:.2f} – {r['end']:.2f}",((r.get('speaker')+' / ') if r.get('speaker') else '')+r['ref'],str(r['pick']+1)+'/'+str(len(r['takes'])) if r['takes'] else '-',label(r),r['text'],r.get('source_text') or '—',r.get('speaker') or 'Unassigned')
 def selected():
  return sorted(map(int,table.selection())) or ([state['i']] if state.get('i') is not None else [])
 def refresh(i,restore=False):
  previous=state.get("i")
  table.delete(*table.get_children())
  for j,r in enumerate(rows()):
   table.insert('','end',iid=str(j),tags=('stripe' if j%2 else 'plain',),values=rowvalues(j,r))
  if i!=None:table.selection_set(str(i));table.focus(str(i));table.see(str(i))
  display(i)
  if not restore:save(previous)
  layout()
 def load(p,path):
  if not Path(p['video']).exists() and Path(p['video']).name=='final11.mp4':p['video']=str(base/'acting/full/final11.mp4')
  state.pop('out',None)
  if not Path(p['video']).is_file() or not stem(p).is_file():raise ValueError('Source video or separated audio is missing. Import the original video again.')
  for entry_ in p['rows']:
   entry_.setdefault('emotion','Natural');entry_.setdefault('strength',65)
  state.update(p=p,path=organize(p,path),past=[],future=[],snapshot=None);title.config(text=Path(p['video']).name)
  state['page']=1;refresh(0 if rows() else None)
 def commit():
  i=state['i']
  if i==None or editor_values()==state.get('shown'):return
  r=rows()[i]
  a,b,c,d,g=[float(x.get()) for x in fields[:5]]
  dur=sf.info(stem(state['p'])).duration+.035
  if not (0<=a<b<=dur and 0<=c<d<=dur and .01<=g<=.45):raise ValueError('Check seconds and level (0.01 to 0.45).')
  prev=f"{r['start']}-{r['end']}"
  if [r['start'],r['end']]==r['mute']==[c,d] and [a,b]!=[c,d]:
   c,d=a,b
   for w,v in zip(fields[2:4],(a,b)):w.delete(0,'end');w.insert(0,v)
   if r.get('speaker') not in state['p'].get('locks',{}) and fields[5].get()==prev:fields[5].set(f'{a}-{b}')
  vals=dict(text=line.get('1.0','end').strip(),original=orig.get('1.0','end').strip(),ref=fields[5].get().strip())
  if plus.cfg['roman'] and vals['text']!=r['text']:
   vals['text']=plus.telugu(vals['text']);line.delete('1.0','end');line.insert('1.0',vals['text'])
  lock=state['p'].get('locks',{}).get(r.get('speaker'))
  if lock and vals['ref']!=lock['ref']:
   fields[5].set(r['ref']);orig.delete('1.0','end');orig.insert('1.0',r['original'])
   raise ValueError('Unlock this speaker before changing voice.')
  if vals['text']!=r['text']:r.pop('spoken_text',None);r.pop('spoken_for',None)
  if any(r[k]!=v for k,v in vals.items()):r.update(takes=[],pick=0)
  elif pick.current()>=0:r['pick']=pick.current()
  r.update(emotion=feel.get(),strength=intensity.get())
  if lock and vals['original']!=lock['original']:
   lock['original']=vals['original']
   for other in rows():
    if other.get('speaker')==r['speaker']:other['original']=vals['original']
  r.update(vals,start=a,end=b,mute=[c,d],gain=g)
  if not r['takes']:pick.set('');pick['values']=()
  state['shown']=editor_values()
  save()
  table.item(str(i),values=rowvalues(i,r))
 def change(e):
  if not table.selection():return
  if state['busy']:
   if state.get('review') and int(table.selection()[0])!=state['i']:
    audition.stop();sync_listen()
   return
  i=int(table.focus() if table.focus() in table.selection() else table.selection()[0])
  if i==state['i']:return
  audition.stop()
  try:commit();display(i)
  except Exception as err:
   if state['i']!=None:table.selection_set(str(state['i']))
   mb.showerror('Check line',str(err))
 table.bind('<<TreeviewSelect>>',change)
 def bankupdate():
  samples.update({k:v['words'] for k,v in voices().items()})
  fields[5]['values']=list(samples)
 def browsevoices(initial='Templates'):
  import voice_page
  commit()
  ids=selected() if state.get('p') and rows() and state['i'] is not None else []
  def onassign():
   resetmode()
  return voice_page.open_library(root,sys.modules[__name__],state,audition,ids,bankupdate,refresh,msg,(paper,white,teal,ink,dim,edge),onassign,change_engine,initial)
 def storevoice(external):
  commit()
  r=rows()[state['i']]
  if r.get('speaker') in state['p'].get('locks',{}):raise ValueError('Unlock voice first.')
  if external:
   file=fd.askopenfilename(filetypes=[('Voice clips','*.wav *.mp3 *.m4a *.flac *.ogg')])
   if not file:return
   raw=run('-i',file,'-t','15','-ar',24000,'-ac',1,'-f','f32le','-')
   if len(raw)<96000:raise ValueError('Use at least one second.')
   buf=io.BytesIO();sf.write(buf,np.frombuffer(raw,dtype='f'),24000,format='WAV')
   data=buf.getvalue()
   words=simpledialog.askstring('Voice sample','Exact words in the first 15 seconds, or leave blank') or ''
  else:data=ref(state['p'],r);words=r['original']
  name=simpledialog.askstring('Save voice','Character name (use the same spelling in SRT)',initialvalue=r.get('speaker',''))
  if not name or not name.strip():return
  name=name.strip()
  if name in samples or name[0].isdigit():raise ValueError('Choose a new name starting with a letter.')
  uid=uuid.uuid4().hex
  (bank/(uid+'.wav')).write_bytes(data)
  (bank/(uid+'.json')).write_text(json.dumps(dict(name=name,file=uid+'.wav',words=words),ensure_ascii=False),encoding='utf8')
  bankupdate()
  if external:r.update(takes=[],pick=0)
  r.update(ref=name,original=words);refresh(state['i'])
  msg.set('Voice saved. Select it in any new project using the voice dropdown.')
 def lockvoice():
  commit();p=state['p'];r=rows()[state['i']];tag=r.get('speaker')
  if not tag:raise ValueError('Import an SRT with speaker names like [Eren] to lock voices.')
  locks=p.setdefault('locks',{})
  if tag in locks:
   del locks[tag];p.get("voice_hashes",{}).pop(tag,None);refresh(state['i']);msg.set('Voice unlocked for '+tag);return
  ref(p,r)
  group=[x for x in rows() if x.get('speaker')==tag]
  if not mb.askyesno('Lock voice',f"Use this sample for all {len(group)} lines by {tag}? Lines with changed samples will need new takes."):return
  p.setdefault('voice_hashes',{})[tag]=hashlib.sha256(ref(p,r)).hexdigest()
  locks[tag]=dict(ref=r['ref'],original=r['original'])
  for x in group:
   if x['ref']!=r['ref']:x.update(takes=[],pick=0)
   x.update(locks[tag])
  refresh(state['i']);msg.set('Voice locked for '+tag)
 def applyvoice():
  commit();r=rows()[state['i']];tag=r.get('speaker')
  group=[x for x in rows() if tag and x.get('speaker')==tag] if tag else rows()
  if any(x.get('speaker') in state['p'].get('locks',{}) and x['ref']!=r['ref'] for x in group):raise ValueError('Unlock voice first.')
  if not mb.askyesno('Assign voice',f"Use {r['ref']} for {len(group)} lines ({tag or 'ALL speakers'})? Different references clear existing take selections."):return
  for x in group:
   if (x['ref'],x['original'])!=(r['ref'],r['original']):x.update(ref=r['ref'],original=r['original'],takes=[],pick=0)
  refresh(state['i'])
 def findspeech():
  if rows() and not mb.askyesno('Find speech','Replace the current rows with estimated dialogue times?'):return
  def ready(result):
   if not result:msg.set('No clear speech found. Add lines manually.');return
   rows()[:]=result;refresh(0);msg.set('Estimated timings only. Remove music and breath rows, check speakers and enter Telugu text.')
  worker('Finding pauses in the isolated vocals ...',lambda:detect(state['p']),ready)
 def preset(e):
  key=fields[5].get();orig.delete('1.0','end');orig.insert('1.0',samples[key])
 fields[5].bind('<<ComboboxSelected>>',preset)
 def save_audio():
  if state['i'] is None:raise ValueError('Select a dialogue first.')
  if not state['busy']:commit()
  i=state['i'];p=state['p'];r=rows()[i].copy();r['takes']=list(r['takes'])
  if not r['takes']:raise ValueError('Generate a take for this line first.')
  if 0<=pick.current()<len(r['takes']):r['pick']=pick.current()
  speaker=re.sub(r'[^\w .-]','_',r.get('speaker') or 'Dialogue')[:40].strip(' .') or 'Dialogue'
  name=f"{i+1:03}_{speaker}_Take_{r['pick']+1}.wav"
  dest=folder(p,'Exports')/'Audio';dest.mkdir(exist_ok=True)
  choice=fd.asksaveasfilename(parent=root,title='Save dubbed dialogue',initialdir=str(dest),initialfile=name,defaultextension='.wav',filetypes=[('WAV audio','*.wav')],confirmoverwrite=True)
  if not choice:return
  out=Path(choice).resolve()
  if out.suffix.lower()!='.wav':raise ValueError('Choose a .wav file.')
  if any(out==Path(t).resolve() for row in p['rows'] for t in row['takes']) or out==Path(p['video']).resolve() or out.is_relative_to(bank.resolve()) or out.is_relative_to(stem(p).resolve().parent):raise ValueError('Save to a new file outside the source recordings.')
  try:audio,rate=fit(r,p),48000
  except ValueError as err:
   if not str(err).startswith('Line too long'):raise
   if not mb.askyesno('Take too long','This take exceeds the line timing. Save the original generated take without timing adjustments?',parent=root):return
   audio,rate=sf.read(r['takes'][r['pick']])
  tmp=out.with_name('qd_'+uuid.uuid4().hex+'.tmp')
  try:
   sf.write(tmp,audio,rate,format='WAV',subtype='PCM_16')
   tmp.replace(out)
  finally:tmp.unlink(missing_ok=True)
  msg.set('Saved audio: '+str(out))
 def clean_retry():
  commit()
  i=state['i']
  if i is None or state['engine']!='OmniVoice':raise ValueError('Select an OmniVoice line first.')
  p=state['p'];r=rows()[i]
  if not r['text'].strip():raise ValueError('Enter the Telugu line first.')
  lock=p.get('locks',{}).get(r.get('speaker'))
  audio=ref(p,r)
  audition.listen(audio)
  words=simpledialog.askstring('Retry • '+str(r['ref']), 'Listen to the voice sample. Confirm its exact spoken words, in its own language.\nUse one clean speaker. Cancel to change the sample in Voices.\n\nTelugu to generate: '+r['text'],initialvalue=r.get('original') or '',parent=root)
  if words is None:return
  if not words.strip():raise ValueError('Enter the words spoken in the voice sample.')
  if lock and words.strip()!=lock.get('original'):raise ValueError('Update the locked sample transcript in Voices first.')
  candidate=dict(r,_engine='OmniVoice',original=words.strip(),_natural_retry=True)
  stop=threading.Event();state['cancel']=stop
  def work():
   interruptible(stop,ensure)
   if ref(p,candidate)!=audio:raise ValueError('Voice sample changed. Retry.')
   return make(p,candidate,stop)
  def done(path):
   r['takes'].append(path);r['pick']=len(r['takes'])-1
   r['original']=candidate['original']
   refresh(i)
   msg.set('New take • playing raw audio. Compare with Play take for timing and effects.')
   play(raw=True)
  worker('Retrying OmniVoice at natural speed ...',work,done)
 def play(sample=False,raw=False):
  if not state['busy']:commit()
  if state['i'] is None:return
  p=state['p'];r=rows()[state['i']].copy()
  if sample:
   audition.listen(ref(p,r));return
  r['takes']=list(r['takes'])
  if not r['takes']:raise ValueError('Generate a take first')
  if 0<=pick.current()<len(r['takes']):r['pick']=pick.current()
  def preview_bytes():
   try:
    if raw:data,rate=sf.read(r['takes'][r['pick']])
    else:data,rate=fit(r,p),48000
   except ValueError as exc:
    if not str(exc).startswith('Line too long'):raise
    data,rate=sf.read(r['takes'][r['pick']])
   # Keep the output device open through the final spoken samples.
   tail=np.zeros((round(rate*.65),)+data.shape[1:],dtype=data.dtype)
   buf=io.BytesIO()
   sf.write(buf,np.concatenate((data,tail)),rate,format='WAV',subtype='PCM_16')
   return buf.getvalue()
  audition.listen(preview_bytes)
 pick.bind('<<ComboboxSelected>>',lambda e:None if state['busy'] else commit())
 def changed(e=None):
  if state['busy'] or state['i']==None:return
  try:
   display_cue();commit();msg.set('Play take changes the mix. Generate selected for a new performance.')
  except Exception as ex:mb.showerror('QuickDub',str(ex))
 feel.bind('<<ComboboxSelected>>',changed);scale.bind('<ButtonRelease-1>',changed);scale.bind('<KeyRelease>',changed)
 def watchline():
  commit();r=rows()[state['i']]
  out=folder(state['p'],'Previews')/('Preview_'+uuid.uuid4().hex[:8]+'.mp4')
  worker('Mixing this line with video ...',lambda:preview(state['p'],r,out),lambda f:(msg.set('Preview saved in Previews.'),os.startfile(f)))
 def direction():
  commit();r=rows()[state['i']]
  win=pm.Page(root,'Voice direction')
  body=F(win,white);body.pack(padx=24,pady=20)
  L(body,r['text'],12,teal,wraplength=455).pack(anchor='w',pady=7)
  try:info=studio.analyse(stem(state['p']),r)[2];ok=True
  except ValueError as e:info=str(e);ok=False
  L(body,info,10,dim).pack(anchor='w')
  L(body,'Follow original pitch and energy (%)',10,ink,True).pack(anchor='w',pady=(12,0))
  follow=tk.Scale(body,from_=0,to=100,length=420,orient='horizontal',bg=white,fg=ink,highlightthickness=0)
  follow.set(r.get('match',0) if ok else 0);follow.pack()
  if not ok:follow.configure(state='disabled')
  L(body,'Ending volume (dB)     Softer to stronger',10,ink,True).pack(anchor='w',pady=(10,0))
  end=tk.Scale(body,from_=-10,to=5,length=420,orient='horizontal',bg=white,fg=ink,highlightthickness=0)
  end.set(r.get('ending',0));end.pack()
  clean=tk.BooleanVar(value=r.get('master',True))
  tk.Checkbutton(body,text='Reduce harsh S sounds and compress peaks',variable=clean,bg=white,fg=ink,selectcolor=paper).pack(anchor='w',pady=8)
  L(body,'Applies to existing takes. No new generation required.',10,dim).pack(anchor='w')
  def apply(group):
   targets=[r]
   if group:
    if not r.get('speaker'):mb.showinfo('Direction','Add a speaker tag first.',parent=win);return
    targets=[x for x in rows() if x.get('speaker')==r['speaker']]
   for x in targets:x.update(match=follow.get(),ending=end.get(),master=clean.get())
   save();win.destroy();msg.set('Direction saved. Preview to listen.')
  bar=strip(body,10)
  for name,group in [('Save line',False),('Apply to speaker',True)]:
   tk.Button(bar,text=name,command=lambda g=group:apply(g),bg=teal,fg='white',relief='flat',padx=12,pady=8).pack(side='left',padx=4)
 def sync_listen():
  if not table.selection():return
  i=int(table.focus() if table.focus() in table.selection() else table.selection()[0])
  for widget in fields+[orig,line]:widget.configure(state='normal')
  try:display(i)
  finally:
   for widget in fields+[orig,line]:widget.configure(state='disabled')
  ready=bool(rows()[i]['takes'])
  pick.configure(state='readonly' if ready else 'disabled')
  for b,mode in listen_buttons.items():b.configure(state='normal' if ready or mode=='A' else 'disabled')
 def generate(allrows):
  commit()
  todo=plus.batch(rows(),selected(),allrows)
  if not todo and allrows and rows() and mb.askyesno('Generate all clips','All lines already have takes. Add a new take for every line?'):todo=list(rows())
  if not todo:msg.set('No clips to generate.');return
  if allrows and todo and any(not r['takes'] for r in todo):
   if len(todo)<len(rows()):
    answer=mb.askyesnocancel('Generate all clips','Yes = add a take to every line. No = only fill missing lines. Cancel = go back.')
    if answer is None:return
    if answer:todo=list(rows())
   elif not mb.askyesno('Generate all clips',f'Generate all {len(todo)} lines?'):return
  native=state['engine']=='Mithi' or state['engine']=='Svara' and state['sv_mode']!='Clone'
  if native and any(state['p'].get('locks',{}).get(r.get('speaker')) for r in todo):raise ValueError('Select Clone for locked characters.')
  if not native and todo and is_scene(state['p']):
   known=json.loads(Path('Eren_Mikasa_Ready.json').read_text(encoding='utf8'))['rows']
   for r in todo:
    if r['original'] or r['ref'] in samples or r.get('speaker') in state['p'].get('locks',{}):continue
    match=next((t for t in known if t['speaker']==r.get('speaker') and abs(t['start']-r['start'])<.05),None)
    if match and r['ref']==f"{r['start']}-{r['end']}":r.update(ref=match['ref'],original=match['original'])
   refresh(state['i'])
  if any(not r['text'].strip() for r in todo):raise ValueError('Enter Telugu dialogue for each line.')
  chosen={id(r) for r in todo}
  if todo and not native:
    duration=sf.info(stem(state['p'])).duration
    for i,r in enumerate(rows()):
     if id(r) not in chosen:continue
     if r['ref'] in samples or r['ref'] in voices():continue
     try:
      spans=[tuple(map(float,pair.split('-'))) for pair in r['ref'].split(',')]
      if not all(0<=a<b<=duration+.03 for a,b in spans) or not .99<=sum(b-a for a,b in spans)<=15.01:raise ValueError()
     except Exception:
      state['page']=2;refresh(i)
      raise ValueError(f'Check the sample for line {i+1}. Select a saved voice or enter a range of 1 to 15 seconds.')
  stop=threading.Event()
  from inline_audio import Review
  state['review']=Review(root,state['p'],state['i'],stem,fit,preview,folder,table,msg,pick)
  indices={id(r):i for i,r in enumerate(rows())}
  state['cancel']=stop
  cancel_button.config(state='normal',text='Cancel dubbing')
  cancel_button.pack(side='right',before=note,padx=5)
  def work():
   try:return batch()
   except Cancelled:return 'cancelled'
  def batch():
   report(0,len(todo))
   if state['engine']=='OmniVoice':interruptible(stop,ensure)
   elif state['engine']=='Mithi':mt.ready()
   else:vr.preflight()
   for j,r in enumerate(todo):
    if stop.is_set():raise Cancelled()
    q.put(('live',(indices[id(r)],'Generating')))
    candidate=dict(r,_engine=state['engine'],sv_mode=state['sv_mode'])
    try:take=make(state['p'],candidate,stop)
    except ValueError as e:
     if 'Sample transcript missing' not in str(e):raise
     return next(z for z,x in enumerate(rows()) if x is r)
    if stop.is_set():
     Path(take).unlink(missing_ok=True)
     raise Cancelled()
    r['original']=candidate['original']
    r['takes'].append(take)
    if r['original']:
     for x in rows():
      if x['ref']==r['ref'] and not x['original']:x['original']=r['original']
    r['pick']=len(r['takes'])-1
    save();q.put(('live',(indices[id(r)],'Completed')));report(j+1,len(todo))
  def done(_):
   if _=='cancelled':
    refresh(state['i'])
    msg.set('Cancelled. Finished takes saved. Use Generate all clips to resume.')
    return
   if isinstance(_,int):
    state['page']=2;refresh(_);orig.focus_set()
    msg.set('Check the highlighted sample and its original words.')
    mb.showwarning('Voice sample • line '+str(_+1),'No clear transcript. Click Hear sample, then enter the exact spoken words in the original language. Or choose a longer clean sample from the same speaker. Your Telugu dialogue stays on the Subtitles screen.')
    return
   refresh(state['i']);msg.set('100% complete. Review your takes.')
  worker('Starting '+state['engine']+' ...',work,done)
 def reuse():
  i=state['i']
  if not i:raise ValueError('Select a line below the first one.')
  r=rows()[i-1];fields[5].set(r['ref']);orig.delete('1.0','end');orig.insert('1.0',r['original']);commit();display(i)
 def hearline():
  commit();r=rows()[state['i']]
  with sf.SoundFile(stem(state['p'])) as f:
   f.seek(round(r['mute'][0]*f.samplerate));a=f.read(round(min(20,r['mute'][1]-r['mute'][0])*f.samplerate))
   buf=io.BytesIO();sf.write(buf,a,f.samplerate,format='WAV')
  audition.listen(buf.getvalue())
 def add():
  commit();a=rows()[-1]['end'] if rows() else 0;b=round(min(a+3,sf.info(stem(state['p'])).duration),3)
  if a>=b:a=max(0,b-3)
  rows().append(dict(start=a,end=b,mute=[a,b],gain=.16,ref=f'{a}-{b}',text='',original='',takes=[],pick=0));refresh(len(rows())-1)
 def remove():
  if state['busy'] or not state.get('page'):return
  commit();ids=selected()
  if ids and mb.askyesno('Remove lines',f'Remove {len(ids)} selected line(s)? Undo can restore them.'):
   for j in reversed(ids):rows().pop(j)
   if not rows():state['page']=1
   refresh(min(ids[0],len(rows())-1) if rows() else None)
 table.bind('<Delete>',lambda e:remove() if state.get('page')==1 else None)
 table.bind('<Control-a>',lambda e:table.selection_set(table.get_children()) if not state['busy'] else None)
 def bulk():
  commit();ids=selected()
  if not ids:raise ValueError('Choose one or more lines using Ctrl or Shift.')
  p=state['p'];page=pm.Page(root,'Edit selected lines')
  b=F(page,white,padx=24,pady=14);b.pack(fill='both',expand=True)
  L(b,f'{len(ids)} lines selected',15,ink,True).pack(anchor='w')
  L(b,'Use Ctrl or Shift in the table to group lines. Leave a field blank to keep its value.',10,dim).pack(anchor='w',pady=8)
  def field(title,choices):
   h=strip(b,4);L(h,title,10,ink,True,width=21).pack(side='left')
   v=ttk.Combobox(h,width=33,values=choices);v.pack(side='left');return v
  who=field('Speaker',sorted({x['speaker'] for x in rows() if x.get('speaker')}))
  voice=field('Library voice',sorted(voices()))
  mood=field('Emotion',list(profiles));spd=field('Playback speed',[.75,.85,1,1.1,1.25,1.5,1.75,2])
  def apply():
   try:
    name=who.get().strip();v=voice.get().strip();em=mood.get().strip();rate=spd.get().strip()
    if rate and not .45<=float(rate)<=3:raise ValueError('Speed must be 0.45 to 3.')
    if em and em not in profiles:raise ValueError('Select an emotion from the list.')
    if v and (not name or v not in voices() or name in p.get('locks',{})):raise ValueError('Choose a valid library voice and an unlocked speaker.')
    if name:
     if not mb.askyesno('Assign speaker','Apply this speaker and sample? Lines with changed voice references need new takes.',parent=root):return
     plus.assign(p,ids,name,dict(ref=v,original=voices()[v]['words']) if v else None)
    for j in ids:
     if em:rows()[j].update(emotion=em,strength=plus.cfg['strength'])
     if rate:rows()[j]['speed']=float(rate)
    page.destroy();refresh(ids[0]);table.selection_set([str(j) for j in ids])
   except ValueError as e:mb.showerror('Selection',str(e),parent=root)
  tk.Button(b,text='Apply to selection',command=apply,relief='flat',bg=teal,fg='white',padx=14,pady=8).pack(anchor='w',pady=10)
 def simultaneous():
  commit();idx=state['i']
  if idx is None:raise ValueError('Select a line first.')
  r=rows()[idx];name=simpledialog.askstring('Overlapping dialogue','Second speaker name',parent=root)
  if not name or not name.strip():return
  name=name.strip()
  if name==r.get('speaker'):raise ValueError('Use a different speaker for the second line.')
  item=dict(start=r['start'],end=r['end'],mute=list(r['mute']),ref=f"{r['start']}-{r['end']}",original='',text='',gain=.16,takes=[],pick=0,emotion='Natural',strength=plus.cfg['strength'])
  rows().insert(idx+1,item)
  try:plus.assign(state['p'],[idx+1],name)
  except Exception:rows().pop(idx+1);raise
  refresh(idx+1);line.focus_set();msg.set('Type the second dialogue. Choose a clean voice sample in Voices.')
 def detect_emotions():
  commit();ids=selected()
  if not ids:return
  if len(ids)==1 and len(rows())>1:
   ans=mb.askyesnocancel('Scan acting','Yes = scan every line. No = current line only. Review suggestions before applying.')
   if ans is None:return
   if ans:ids=list(range(len(rows())))
  project=state['p'];snapshot=[dict(r) for r in rows()];engine=state['engine']
  def work():
   return acting.scan(stem(project),snapshot,ids,profiles,plus.emotion,report,guard)
  def done(result):
   win=tk.Toplevel(root);win.title('Original acting / tag review')
   win.configure(bg=paper);win.transient(root);win.grab_set()
   win.geometry(f'{min(900,root.winfo_screenwidth()-60)}x{min(520,root.winfo_screenheight()-100)}')
   heading=F(win,padx=14,pady=12);heading.pack(fill='x')
   neutral=sum(acting.plan(snapshot[i])[2]=='neutral' for i,_,_ in result)
   native=len(result)-neutral
   L(heading,f'{len(result)} lines  •  {native} expressive / {neutral} neutral Svara tags',13,ink,True).pack(anchor='w')
   note='These are synthesis directions, not a diagnosis of emotion. Neutral is appropriate for some deliveries.'
   if engine!='Svara':note+=' Svara tags apply only to Svara.'
   L(heading,note,9,dim,wraplength=750).pack(anchor='w',pady=(4,0))
   body=F(win,padx=12);body.pack(fill='both',expand=True)
   cols=('line','current','tag','suggested','next','reason')
   tree=ttk.Treeview(body,columns=cols,show='headings',selectmode='extended')
   for col,name,width in [('line','Line',45),('current','Current',94),('tag','Svara tag',82),('suggested','Suggestion',116),('next','New tag',82),('reason','Audio cue / review',270)]:
    tree.heading(col,text=name);tree.column(col,width=width,minwidth=40,stretch=col=='reason')
   scroll=ttk.Scrollbar(body,orient='vertical',command=tree.yview)
   tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(side='left',fill='both',expand=True)
   options={}
   default=[]
   for i,cue,quality in result:
    r=snapshot[i];old=acting.plan(r)[2]
    if cue:
     name,power,match,reason=cue
     tag=acting.plan(dict(emotion=name,strength=power))[2]
     options[str(i)]=(name,power,match)
     if str(r.get('emotion') or 'Natural').lower() in ('natural','neutral'):default.append(str(i))
     desc=f'{name} {power}%'
    else:desc='Keep current';tag=old;reason=quality if quality!='Clear voiced audio' else 'No strong suggestion'
    tree.insert('','end',iid=str(i),values=(i+1,r.get('emotion','Natural'),old,desc,tag,reason))
   if default:tree.selection_set(default)
   bottom=F(win,padx=14,pady=12);bottom.pack(fill='x')
   L(bottom,'Select rows to apply. Original text, references and recorded takes stay intact.',9,dim,wraplength=650).pack(anchor='w')
   controls=F(bottom);controls.pack(fill='x',pady=(8,0))
   def choose_defaults():tree.selection_set(default)
   def apply():
    picked=[(int(i),options[i]) for i in tree.selection() if i in options]
    if not picked:mb.showinfo('Acting suggestions','Select at least one suggested line.',parent=win);return
    if not mb.askyesno('Apply direction',f'Apply {len(picked)} directions? Existing takes are kept. Generate new takes to hear the changed synthesis.',parent=win):return
    for i,(name,power,match) in picked:
     r=rows()[i];r.update(emotion=name,strength=power)
     # Respect any previously chosen positive contour-matching amount.
     if not r.get('match'):r['match']=match
    state.pop('out',None);win.destroy();refresh(picked[0][0]);table.selection_set([str(i) for i,_ in picked])
    msg.set(f'{len(picked)} acting directions applied. Generate selected for new takes.')
   tk.Button(controls,text='Select Natural suggestions',command=choose_defaults).pack(side='left')
   tk.Button(controls,text='Close',command=win.destroy).pack(side='right')
   tk.Button(controls,text='Apply selected suggestions',command=apply,bg=teal,fg='#211307',relief='flat',padx=10,pady=5).pack(side='right',padx=8)
  worker('Analysing original performance…',work,done)
 def convert():
  v=line.get('1.0','end-1c')
  line.delete('1.0','end');line.insert('1.0',plus.telugu(v));commit()
 def partial():
  commit();ids=selected()
  clips=[rows()[j] for j in (ids if len(ids)>1 else range(len(rows()))) if rows()[j]['takes']]
  if not clips:raise ValueError('No generated takes in this selection.')
  p=state['p'];audition.stop();player.stop()
  a=max(0,min(min(plus.timing(r)[0],r['mute'][0]) for r in clips)-.3)
  b=min(sf.info(stem(p)).duration,max(max(plus.timing(r)[1],r['mute'][1]) for r in clips)+.4)
  out=folder(p,'Previews')/('Selection_'+uuid.uuid4().hex[:8]+'.mp4')
  def work():
   try:render(dict(p,rows=clips),out,(a,b),report=report)
   except Exception:out.unlink(missing_ok=True);raise
   return out
  def done(path):
   msg.set(f'Previewed {len(clips)} dubbed lines. Gaps retain original sound.');os.startfile(path)
  worker('Preparing selected preview…',work,done)
 def new():
  commit()
  v=fd.askopenfilename(filetypes=[('Videos','*.mp4 *.mov *.mkv *.webm *.avi *.m4v')])
  if not v:return
  def work():
   p=prepare(v)
   q.put(('msg','Checking the video for embedded subtitles…'))
   return p,subtitle_info(v)
  def ready(value):
   p,info=value
   load(p,home/('Project_'+p['job']+'.json'))
   state['embedded_info']=info
   count=sum(t['text'] for t in info[1])
   if count:msg.set(f'Video ready. {count} embedded text subtitle track(s) found. Choose Auto Telugu SRT or Original SRT.')
   elif info[2]:msg.set('Video ready. Subtitle inspection failed; manual import or Whisper is available.')
   elif info[1]:msg.set('Video ready. Image-only subtitle tracks found; Whisper is available.')
   else:msg.set('Video ready. No embedded subtitles; Auto Telugu SRT uses Whisper.')
  worker('Separating voices and background ...',work,ready)
 def project(p=None):
  commit();p=p or fd.askopenfilename(initialdir=projects,filetypes=[('Local QuickDub project','*.json')])
  if p and Path(p).name=='Project.json' and pm.info(Path(p).parent).get('status')=='Trash':
   raise ValueError('Restore this project from Manage projects > Trash first.')
  if p and Path(p).name=='Eren_Mikasa_Ready.json':return recover()
  if p and Path(p).name!='Ravana.json':
   obj=json.loads(Path(p).read_text(encoding='utf8'))
   for r in obj['rows']:
    r['takes']=[str(Path(p).parent/t) for t in r['takes']]
   load(obj,p)
  elif p:demo()
 def recover():
  commit()
  p=json.loads(Path('Eren_Mikasa_Ready.json').read_text(encoding='utf8'))
  p['video']=str(base/'clipswork/source.mp4')
  if not stem(p).exists():p['job']='3da7f5df'
  load(p,home/('Recovered_'+uuid.uuid4().hex[:8]+'.json'))
  navigate(3)
  msg.set('26 lines ready. Play the first take or generate missing lines.')
 def demo():
  commit()
  load(json.loads(Path('Ravana.json').read_text(encoding='utf8')),home/('Demo_'+uuid.uuid4().hex[:6]+'.json'))
 def character_panel(auto=False):
  if not rows():raise ValueError('Add or generate subtitles first.')
  import characters
  commit();p=state['p'];source=stem(p)
  def save_groups():
   refresh(state['i'])
  def show_groups():
   bankupdate()
   characters.Panel(root,p,source,save_groups,detect_groups,voices(),folder(p,'Subtitles'))
  def detect_groups():
   if not any(not r.get('speaker') or r.get('auto_group') for r in rows()):
    mb.showinfo('Characters','All lines are named. Use Rename group or Move to correct them.');show_groups();return
   n=simpledialog.askinteger('Detect speakers','Number of voices in unassigned and auto-grouped lines.\nEnter 0 to estimate. Manually named lines stay unchanged.',initialvalue=0,minvalue=0,maxvalue=len(rows()),parent=root)
   if n is None:show_groups();return
   def ready(groups):
    for i,r in enumerate(rows()):
     if (r.get('auto_group') or not r.get('speaker')) and r.get('speaker') not in p.get('locks',{}):
      r.update(speaker=groups.get(i,''),auto_group=i in groups)
    save_groups();msg.set('Check speaker groups and rename each character.');show_groups()
   worker('Detecting speakers from original vocals ...',lambda:characters.detect(source,rows(),n,report),ready)
   state['task']='Detecting speakers'
  if auto:detect_groups()
  else:show_groups()
 def attach_original(path):
  from dialogue_editor import align_original
  mapping,skipped=align_original(rows(),path)
  if not mapping:
   mb.showinfo('Original dialogue','No clear matches. Check the subtitle timestamps. No dialogue changed.');return
  existing=sum(bool(rows()[i].get('source_text')) for i in mapping)
  if existing and not mb.askokcancel('Original dialogue',f'Update {len(mapping)} lines including {existing} existing originals? Telugu text and takes stay unchanged.'):return
  for i,text in mapping.items():rows()[i]['source_text']=text
  refresh(state['i'] if state['i'] is not None else 0)
  msg.set(f'Original dialogue added to {len(mapping)} of {len(rows())} lines. Skipped {skipped} cues.')
 def import_original():
  commit()
  name=fd.askopenfilename(title='Import original dialogue',filetypes=[('Original dialogue','*.srt *.vtt *.txt')])
  if name:attach_original(name)
 def auto_subtitles(translate=True,typed=False):
  if typed:return subtitle_worker(True,True)
  commit()
  p=state['p']
  def choose(info):
   state['embedded_info']=info
   _,tracks,error=info
   text_tracks=[t for t in tracks if t['text']]
   if error:
    if mb.askyesno('Embedded subtitles','Could not inspect subtitle tracks. Use Whisper instead?\n\n'+error[:500]):
     subtitle_worker(translate)
    return
   if not text_tracks:
    if tracks and not mb.askyesno('Image subtitles','This video contains only image-based or unsupported subtitles. They cannot be extracted as text without OCR. Use Whisper instead?'):return
    subtitle_worker(translate)
    return
   class TrackDialog(simpledialog.Dialog):
    def body(self,master):
     tk.Label(master,text='Use an embedded text track to keep its timing and skip Whisper.',anchor='w',justify='left').pack(fill='x',padx=8,pady=6)
     frame=tk.Frame(master);frame.pack(fill='both',expand=True,padx=8)
     self.items=tk.Listbox(frame,height=min(12,len(text_tracks)+1),width=76,exportselection=False)
     scroll=ttk.Scrollbar(frame,orient='vertical',command=self.items.yview)
     self.items.config(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.items.pack(side='left',fill='both',expand=True)
     self.items.insert('end','Whisper / recognize speech instead')
     for t in text_tracks:self.items.insert('end',embedded.label(t))
     i=embedded.preferred(text_tracks,translate)+1
     self.items.selection_set(i);self.items.activate(i);self.items.see(i)
     self.items.bind('<Double-Button-1>',lambda event:self.ok())
     if len(tracks)>len(text_tracks):
      tk.Label(master,text=f'{len(tracks)-len(text_tracks)} image/unsupported track(s) not listed. No OCR is performed.',anchor='w').pack(fill='x',padx=8,pady=6)
     return self.items
    def validate(self):
     return bool(self.items.curselection())
    def apply(self):
     self.result=int(self.items.curselection()[0])
   picked=TrackDialog(root,'Choose subtitle source').result
   if picked is None:return
   if picked==0:return subtitle_worker(translate)
   track=text_tracks[picked-1];lang=embedded.language(track)
   if translate and lang=='unknown':
    kind=simpledialog.askinteger('Subtitle language','This track has no known language.\n1 = English (translate to Telugu)\n2 = Telugu (direct use)\n0 = Other (import original text only)',initialvalue=1,minvalue=0,maxvalue=2,parent=root)
    if kind is None:return
    lang={0:'other',1:'en',2:'te'}[kind]
   if translate and lang=='other':
    if not mb.askyesno('Original language','The current text translator uses English input. Import this track as original dialogue only? Choose an English or Telugu track for automatic Telugu dubbing.'):return
    return subtitle_worker(False,track=track,track_language=lang)
   subtitle_worker(translate,track=track,track_language=lang)
  path=Path(p['video']).resolve();st=path.stat()
  key=(str(path),st.st_size,st.st_mtime_ns)
  previous=state.get('embedded_info')
  if previous and previous[0]==key and not previous[2]:choose(previous)
  else:worker('Checking embedded subtitle tracks…',lambda:subtitle_info(path),choose)

 def subtitle_worker(translate=True,typed=False,track=None,track_language=None):
  ids=selected() if typed else []
  commit()
  direct=track is not None and (not translate or track_language=='te')
  runtime=Path(sys.executable).with_name('python.exe')
  if not direct and not runtime.is_file():raise ValueError('QuickDub Python is missing. Check the VoiceStudio installation.')
  # Original subtitle-only rows can also be translated without running ASR.
  inputs=[dict(start=rows()[i]['start'],end=rows()[i]['end'],source=rows()[i]['text'] or rows()[i].get('source_text','')) for i in ids]
  if typed and (not inputs or any(not t['source'].strip() for t in inputs)):raise ValueError('Select lines with English dialogue or imported original English text first.')
  if typed and not mb.askyesno('Translate selected lines',f'Translate {len(ids)} English lines to Telugu and clear their old takes?'):return
  language=''
  model=plus.cfg['asr']
  llm=''
  notes=''
  if translate and not direct:
   import telugu_dialogue
   choices=telugu_dialogue.models()
   if choices:
    pickmodel=simpledialog.askinteger('Telugu dialogue','0   Offline draft with phrase cleanup\n'+'\n'.join(str(i+1)+'   '+n for i,n in enumerate(choices))+'\nChoose a local model for scene-aware dialogue.',minvalue=0,maxvalue=len(choices),initialvalue=1,parent=root)
    if pickmodel is None:return
    if pickmodel:
     llm=choices[pickmodel-1]
     notes=simpledialog.askstring('Voice and style','Character names, relationships and tone',initialvalue='Natural spoken Telugu, cinematic but faithful. Keep names consistent.',parent=root)
     if notes is None:return
   elif not mb.askokcancel('Offline Telugu draft','No local Ollama chat model detected. Use offline translation with phrase cleanup? Review names and dialogue before dubbing. For scene-aware translation, start Ollama with a local multilingual model.'):return
  p=state['p'];source=stem(p);dest=folder(p,'Subtitles')
  if plus.cfg['strict']:notes+=' Preserve coarse language, adult dialogue, slang and swearing faithfully, without adding content or censoring.'
  def work():
   import tempfile
   request_inputs=inputs
   if track is not None:
    q.put(('msg','Extracting embedded subtitle text — no Whisper…'))
    request_inputs=embedded.extract(ff,p['video'],track,sf.info(source).duration,subtitle_capture)
   if direct:
    result=[dict(r,text=r['source']) for r in request_inputs] if translate else request_inputs
   else:
    with tempfile.TemporaryDirectory() as tmp:
     req=Path(tmp)/'request.json';out=Path(tmp)/'result.json'
     device=plus.cfg['device']
     for retry in range(2):
      guard()
      req.write_text(json.dumps(dict(typed=request_inputs,language=language.strip(),model=model,translate=translate,llm=llm,notes=notes,device=device)),encoding='utf8')
      log=dest/'SubtitleWorker.log'
      with log.open('a' if retry else 'w',encoding='utf8') as f:
       with sp.Popen([str(runtime),'-X','utf8','-u',str(home/'personal_srt.py'),str(source),str(req),str(out)],stdout=sp.PIPE,stderr=f,text=True,encoding='utf8',errors='replace',creationflags=sp.CREATE_NO_WINDOW) as proc:
        watch(proc)
        for status in proc.stdout:
         f.write(status);f.flush()
         if status.startswith('QD:'):q.put(('msg',status[3:].strip()))
        proc.wait()
      guard()
      if not proc.returncode or retry or typed or device=='CPU':break
      detail=log.read_text(encoding='utf8',errors='replace').lower()
      if not any(k in detail for k in ('cudnn','cublas','cuda',' / gpu')) or 'loading offline telugu' in detail:break
      device='CPU'
      q.put(('msg','Graphics runtime unavailable. Retrying subtitles on CPU…'))
     if proc.returncode:raise ValueError('Subtitle worker failed. See '+str(log)+'\n'+log.read_text(encoding='utf8',errors='replace')[-1200:])
     result=json.loads(out.read_text(encoding='utf8'))
    if request_inputs:result=embedded.merge_translation(request_inputs,result)
   if translate and plus.cfg['auto']:
    for k,r in enumerate(result):
     guard();q.put(('msg',f'Detecting emotion  {k+1} / {len(result)}'))
     plus.applyfeel(r,*plus.emotion(source,r))
   return result
  def ready(result):
   if typed:
    if len(result)!=len(ids):raise ValueError('Translation incomplete.')
    for i,t in zip(ids,result):
     r=rows()[i]
     if not r.get('source_text'):r['source_text']=t['source']
     r.pop('spoken_text',None);r.pop('spoken_for',None);r.update(text=t['text'],takes=[],pick=0)
     if 'emotion' in t and r.get('emotion','Natural')=='Natural':plus.applyfeel(r,t['emotion'],t.get('emotion_estimate',0))
    refresh(ids[0]);table.selection_set(list(map(str,ids)));msg.set('Translated selected lines.');return
   def write(name,key,tagged=False):
    path=dest/name
    if path.exists():path=dest/(path.stem+'_'+uuid.uuid4().hex[:6]+'.srt')
    path.write_text(embedded.format_srt(result,key,tagged,profiles),encoding='utf-8-sig')
    return path
   limit=sf.info(stem(p)).duration
   for r in result:r['end']=min(round(limit,3),r['end'])
   result=[r for r in result if 0<=r['start']<r['end']]
   if not result:raise ValueError('No timed speech within video.')
   prefix='Embedded_'+str(track['index']) if track is not None else 'Auto'
   original_path=write(prefix+'_Original.srt','source')
   if translate:
    write(prefix+'_Telugu.srt','text',True)
    if rows() and not mb.askyesno('Subtitles saved','Replace existing dialogue and takes in this project? Choose No to keep your edits and only save the SRT files.'):
     msg.set('SRT files saved in '+str(dest));return
    state.pop('out',None)
    rows()[:]=[embedded.project_row(r,True) for r in result]
    refresh(0)
   elif rows():
    attach_original(original_path)
   else:
    state.pop('out',None)
    rows()[:]=[embedded.project_row(r,False) for r in result]
    refresh(0)
   if track is not None:
    msg.set(f'{len(result)} embedded cues imported/saved — no Whisper. Review signs, speakers and text.')
   else:msg.set('SRT files saved in '+str(dest)+' — review timing and translation.')
   if translate:
    if mb.askyesno('Telugu SRT saved','Detect speakers from the original voices now? You can also use Characters later. After review, Save QuickDub SRT exports your names and emotion tags.'):character_panel(True)
   elif not rows():mb.showinfo('Original SRT','Saved to '+str(original_path))
  if track is not None:
   status='Embedded subtitles | '+('Direct Telugu import' if direct and translate else 'Extracting original text' if direct else 'Translating extracted text locally (no Whisper)')
  elif typed:status='Translating selected text locally…'
  else:status='Auto SRT | Recognizing speech locally'+(' and translating to Telugu...' if translate else '...')
  worker(status,work,ready)
 def save_quickdub_srt():
  commit()
  if not any(r.get('text','').strip() for r in rows()):raise ValueError('Add Telugu dialogue before exporting.')
  dest=folder(state['p'],'Subtitles')
  name=fd.asksaveasfilename(title='Save QuickDub SRT',initialdir=dest,initialfile='QuickDub_Telugu.srt',defaultextension='.srt',filetypes=[('QuickDub SRT','*.srt')])
  if not name:return
  Path(name).write_text(embedded.format_srt(rows(),tagged=True,profiles=profiles),encoding='utf-8-sig')
  msg.set('QuickDub SRT saved. Speaker, emotion, intensity and timestamps included.')
 def srt(original=False):
  commit()
  name=fd.askopenfilename(title='Import original SRT' if original else 'Import dubbed Telugu SRT',initialdir=main/'Subtitles',filetypes=[('Original subtitles' if original else 'Dubbed subtitles','*.srt')])
  if not name:return
  result=[]
  source_srt=Path(name).resolve()
  for block in re.split(r'\n\s*\n',Path(name).read_text(encoding='utf-8-sig').strip()):
   m=re.search(r'(\d+):(\d+):(\d+)[,.](\d{3})\s*-->\s*(\d+):(\d+):(\d+)[,.](\d{3})[^\n]*\n(.+)',block,re.S)
   if not m:raise ValueError('Check SRT near '+block[:70])
   a,b=[round(sum(float(m.group(j+k))*w for k,w in enumerate([3600,60,1,.001])),3) for j in (1,5)]
   result.append(dict(start=a,end=b,mute=[a,b],gain=.16,ref=f'{a}-{b}',original='',text=m.group(9).replace('\n',' '),takes=[],pick=0))
   row=result[-1]
   tag=re.match(r'^\[([^\]]{1,60})\]\s*(.+)',row['text'])
   if tag:
    key=tag[1].strip();row['speaker']=key;row['text']=tag[2].strip()
    if key in samples:row.update(ref=key,original=samples[key])
  if any(not 0<=x['start']<x['end']<=sf.info(stem(state['p'])).duration+.035 for x in result):raise ValueError('Subtitle times exceed this video. Check the SRT.')
  for r in result:
   if r.get('speaker') and r['ref'] not in samples and r['end']-r['start']<1:
    options=[x for x in result if x.get('speaker')==r['speaker'] and 1<=x['end']-x['start']<=10]
    if options:r['ref']=max(options,key=lambda x:x['end']-x['start'])['ref']
  for row in result:
   cue=re.match(r'^<([A-Za-z]+)(?:[ :](\d{1,3}))?>\s*(.+)',row['text'],re.S)
   if cue:
    name=cue[1].title()
    if name not in profiles or int(cue[2] or 65)>100:raise ValueError('Unknown emotion or intensity: '+cue[0][:25])
    row.update(emotion=name,strength=int(cue[2] or 65),text=cue[3])
  if is_scene(state['p']):
   known=json.loads(Path('Eren_Mikasa_Ready.json').read_text(encoding='utf8'))['rows']
   for r in result:
    match=next((t for t in known if t['speaker']==r.get('speaker') and abs(t['start']-r['start'])<.05),None)
    if match and r['ref'] not in samples:r.update(ref=match['ref'],original=match['original'])
  if original:
   for r in result:r.update(source_text=r['text'],text='')
  else:
   matched={}
   for r in rows():
    if r.get('source_text'):matched.setdefault((round(r['start'],3),round(r['end'],3)),[]).append(r)
   for r in result:
    found=matched.get((r['start'],r['end']),[])
    if len(found)>1:found=[x for x in found if x.get('speaker') and x.get('speaker')==r.get('speaker')]
    if len(found)==1:r['source_text']=found[0]['source_text']
  if not rows() or mb.askyesno('Import dubbed SRT','Replace project lines and takes? Original dialogue is retained for matching timestamps only.'):
   for row in result:
    lock=state['p'].get('locks',{}).get(row.get('speaker'))
    if lock:row.update(lock)
   dest=folder(state['p'],'Subtitles')/source_srt.name
   if dest.resolve()!=source_srt:
    if dest.exists():dest=dest.with_name(dest.stem+'_'+uuid.uuid4().hex[:6]+dest.suffix)
    shutil.copy2(source_srt,dest)
   rows()[:]=result;refresh(0);msg.set('Original dialogue imported. Add Telugu dialogue next.' if original else 'Check the voice sample for every line before generating.')
 def fullpreview():
  commit();player.stop()
  def ready(path):
   player.load(state['p']['video'],path)
   msg.set('Full preview ready. Drag the slider to seek.')
  worker('Preparing full preview ...',lambda:render(state['p'],None,report=report),ready)
 def export():
  with_bgm=mb.askyesnocancel('Export audio','Include background music?\n\nYes  -  Dubbed voices with background music and scene sounds\nNo  -  Dubbed voices only, without music or scene sounds\nCancel  -  Return without exporting',parent=root)
  if with_bgm is None:return
  player.stop()
  commit()
  if any(not r['takes'] for r in rows()):raise ValueError('Click Generate all clips first.')
  out=folder(state['p'],'Exports')/(('Dub_BGM_' if with_bgm else 'Dub_Voices_')+time.strftime('%Y%m%d_%H%M%S')+'.mp4');out.parent.mkdir(exist_ok=True)
  def done(_):
   msg.set('MP4 saved.');state['out']=out;layout();os.startfile(out.parent)
  worker('Mixing and exporting MP4 ...',lambda:render(state['p'],out,report=report,with_bgm=with_bgm),done)
 samples={r['ref']:r['original'] for r in json.loads(Path('Ravana.json').read_text(encoding='utf8'))['rows']}
 import project_manager as pm
 def manage_projects():
  commit()
  def changed():
   if 'p' in state and pm.info(state['path'].parent).get('status','Active')!='Active':
    player.stop()
    for key in ('p','path','out','snapshot'):state.pop(key,None)
    state.update(i=None,past=[],future=[])
    table.delete(*table.get_children())
   layout()
  pm.Manager(root,projects,project,changed)
 def recent():
  for child in listing.winfo_children():child.destroy()
  files=[x for x in pm.catalog(projects) if x['status']=='Active']
  desk.rule(listing)
  for x in files[:5]:
   f=x['d']/'Project.json';total=x['total'];ready=x['ready']
   item=F(listing,paper,pady=dpi_px(9),padx=5);item.pack(fill='x')
   icon=L(item,'',image=desk.icon('video',desk.ORANGE,dpi_px(21)),pady=6)
   icon.pack(side='left',padx=(3,14))
   arrow=L(item,'',image=desk.icon('arrow',dim,dpi_px(17)));arrow.pack(side='right',padx=(10,5))
   L(item,f'{ready} / {total} ready',9,desk.ORANGE if ready==total and total else dim,False).pack(side='right',padx=12)
   if root.winfo_width()>dpi_px(1040):L(item,time.strftime('%d %b, %H:%M',time.localtime(x['date'])),9,dim).pack(side='right',padx=20)
   titletext=('★  ' if x['pin'] else '')+x['name']
   itemtitle=L(item,titletext,10,ink,True);itemtitle.pack(side='left',fill='x',expand=True)
   itemtitle.bind('<Configure>',lambda e,t=titletext:e.widget.config(text=desk.crop(t,desk.tkfont.Font(font=e.widget['font']),max(35,e.width-10))))
   def tint(bg,row=item):
    for el in [row,*row.winfo_children()]:el.config(bg=bg)
   def resume(_,path=f):
    if not state['busy']:
     try:project(str(path))
     except Exception as ex:mb.showerror('Open project',str(ex))
   for el in [item,*item.winfo_children()]:
    el.config(cursor='hand2')
    el.bind('<Enter>',lambda e,t=tint:t(white))
    el.bind('<Leave>',lambda e,t=tint:t(paper))
    el.bind('<Button-1>',resume)
   desk.rule(listing)
  if not files:
   L(listing,'Your projects will appear here after you import a video.',10,dim).pack(anchor='w',pady=18)

 def toggle():
  if extra.winfo_manager():extra.pack_forget()
  else:extra.pack(fill='x')
 toolrow=F(rail)
 def editor_generate(idx,stop,force=False):
  # Capture this line on the UI thread. Never consult the main table selection.
  project=state['p'];candidate=project['rows'][idx].copy()
  acting.editor_route(candidate,state['engine'],state['sv_mode'])
  candidate['takes']=list(candidate['takes'])
  if not candidate['text'].strip():raise ValueError('Enter a dialogue first.')
  def render_take():
   localtask.event=stop
   guard()
   lock=project.get('locks',{}).get(candidate.get('speaker'))
   if lock:
    if candidate['ref']!=lock['ref']:raise ValueError('Restore the locked voice reference first.')
    candidate['original']=lock.get('original') or candidate['original']
   native=candidate['_engine']=='Mithi' or candidate['_engine']=='Svara' and candidate['sv_mode']!='Clone'
   if lock and native:raise ValueError('Select Clone for a locked voice.')
   audio=b'' if native else ref(project,candidate)
   digest=hashlib.sha256(audio).hexdigest()
   if lock and project.get('voice_hashes',{}).get(candidate['speaker']) not in (None,digest):raise ValueError('Locked sample has changed.')
   def key():
    values=[acting.VERSION,'simple1',candidate.get('editor_voice'),candidate.get('mithi_voice'),acting.spoken(candidate),'te',candidate['_engine'],candidate['sv_mode'],candidate.get('emotion'),candidate.get('strength'),candidate['text'],candidate.get('speaker'),candidate['ref'],digest,candidate['original'],round(max(.7,candidate['end']-candidate['start']+.30),3)]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()
   if not force and candidate['takes'] and candidate.get('editor_key')==key():
    path=Path(candidate['takes'][candidate['pick']])
    if path.name==candidate.get('editor_take') and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==candidate.get('editor_digest'):
     return str(path),candidate['original'],key(),True,candidate['editor_digest']
   if candidate['_engine']=='OmniVoice':interruptible(stop,ensure)
   guard()
   candidate['_retake']=force
   take=make(project,candidate,stop)
   return take,candidate.get('original',''),key(),False,hashlib.sha256(Path(take).read_bytes()).hexdigest()
  return render_take
 def open_editor():
  if not rows() or state['i'] is None:raise ValueError('Select a dialogue first.')
  commit();player.stop();audition.stop()
  from dialogue_editor import editor
  def editor_refresh(idx,restore=False):
   if not rows():state['page']=1
   if not restore:state.pop('out',None)
   refresh(idx,restore)
  editor_generate.engine=state['engine']+(' / '+state['sv_mode'] if state['engine']=='Svara' else '')
  editor(root,state['p'],state['i'],stem(state['p']),ff,profiles,audition,fit,editor_refresh,editor_generate)
 def open_multitrack():
  if not rows() or state['i'] is None:raise ValueError('Select a line first.')
  commit();player.stop();audition.stop()
  multitrack.open_mix(root,state['p'],state['i'],sys.modules[__name__],audition,refresh,lockvoice)
 desk.action(toolrow,'Multitrack','tracks',lambda:shell.go('tracks'),dpi_px).pack(fill='x')
 editbtn=desk.action(toolrow,'Dialogue editor','cc',lambda:shell.go('editor'),dpi_px);editbtn.pack(fill='x')
 toolsbtn=desk.action(toolrow,'Studio tools','settings',lambda:shell.go('tools'),dpi_px);toolsbtn.pack(fill='x')
 shell.commands.update(editor=open_editor,tools=studio_tools)
 for widget in [root,line,orig,*fields,feel,pick,scale,table]:
  for key,is_undo in [('<Control-z>',True),('<Control-y>',False),('<Control-Shift-Z>',False)]:
   widget.bind(key,lambda e,b=is_undo:history_key(e,b))
 for widget in [line,orig,*fields]:
  for event in ('<KeyRelease>','<<Paste>>','<<Cut>>'):widget.bind(event,checkpoint,add='+')
 hist=strip(toolrow)
 button(hist,'Undo',lambda:history_move(True));button(hist,'Redo',lambda:history_move(False))
 def layout():
  select_type(False)
  idx=state['page']
  toolrow.pack_forget()
  if idx and (rows() or state.get('past') or state.get('future')):toolrow.pack(fill='x',padx=9,pady=2)
  stats.pack_forget()
  if idx and 'p' in state and root.winfo_height()>=dpi_px(718):
   n=len(rows());completed=sum(bool(x['takes']) for x in rows())
   stats.pack(side='bottom',fill='x',padx=16,pady=4)
   gauge.delete('all')
   gauge.create_rectangle(0,0,148*completed/max(1,n),5,fill='#ffa041',outline='')
   count.config(text=f'{completed} of {n} lines ready')
  if idx==0:recent()
  for f in body.winfo_children():f.pack_forget()
  for f in footer.winfo_children():f.pack_forget()
  for k,w in enumerate(tabs):
   col=desk.ORANGE if k==idx else ink if k<idx else dim
   w.configure(text='   '+steps[k],bg=desk.DEEP if k==idx else nav,fg=col,image=desk.icon(w.key,col,dpi_px(18)),cursor='hand2')
  if not getattr(root,'active_page',None):shell.paint('video' if idx else 'home')
  current=(pm.info(state['path'].parent).get('name') or Path(state['p']['video']).name) if 'p' in state else ''
  title.config(text=labels[idx]+('   /   '+current[:34] if current else ''),fg=ink)
  head.pack_forget();hint.pack_forget()
  if idx:
   head.config(text=labels[idx]);hint.config(text=hints[idx])
   head.pack(after=meta,fill='x',pady=(5,1));hint.pack(after=head,fill='x',pady=(0,9))
  if idx:back.pack(side='left',padx=(0,10))
  if idx<4 and 'p' in state:
   nxt.config(text='Next    →    '+steps[idx+1]);nxt.pack(side='right')
  note.pack(side='left',fill='x',expand=True)
  if idx in (1,2,3):
   pages[idx].pack(side='bottom',fill='x',pady=(10,0))
   if rows():
    if idx==1:edit.pack(fill='x')
    library.pack(fill='both',expand=True)
    table.configure(displaycolumns={1:('num','time','who','source','line'),2:('num','time','ref','line'),3:('num','time','who','count','feel','line')}[idx])
    if state['i']!=None:root.after_idle(lambda:table.see(str(state['i'])) if table.exists(str(state['i'])) else None)
   else:
    edit.pack_forget()
    empty.pack(fill='both',expand=True)
  else:
   pages[idx].pack(fill='both',expand=True)
   if idx==4:
    done=sum(bool(r['takes']) for r in rows())
    summary.config(text=f"{Path(state['p']['video']).name[:55]}\n{done} of {len(rows())} lines ready    /    Stereo • 48 kHz    /    MP4")
    result.config(text=('Last export    '+state['out'].name) if state.get('out') else 'Your original video stays unchanged.')
    if state.get('out'):export_play_btn.pack(side='left')
    else:export_play_btn.pack_forget()
 def navigate(k):
  if state['busy'] or k<0 or k>4:return
  try:
   commit()
   if k and 'p' not in state:raise ValueError('Choose a video first.')
   if k>=2 and not rows():raise ValueError('Import an SRT, find speech or add a line first.')

   if k==4 and any(not r['takes'] for r in rows()):raise ValueError('Generate all clips on the Takes screen first.')
   if k!=4:player.stop()
   state['page']=k
   msg.set(['Choose a new clip or resume your project.','Edits save when you switch lines or steps.','For a custom sample, enter seconds like 1-4,54-57.','The selected take is saved automatically.','Your MP4 will be saved in Exports.'][k])
   layout()
  except Exception as e:mb.showinfo('QuickDub',str(e))
 def close():
  if getattr(root,'active_page',None):root.active_page.back();return
  if state['busy']:msg.set('Wait for the current operation to finish.');return
  try:commit()
  except Exception:
   if not mb.askyesno('Exit','Discard invalid edit?'):return
  audition.close();player.stop();root.destroy()
 landing.configure(bg=paper,padx=0,pady=0,highlightthickness=0)
 welcome=F(landing);welcome.pack(fill='x',pady=(dpi_px(12),dpi_px(19)))
 hero=F(welcome);hero.pack(side='left')
 L(hero,'QuickDub Studio',20,ink,True).pack(anchor='w')
 L(hero,'Create voices and dub videos in Telugu.',10,dim).pack(anchor='w',pady=(3,0))
 art=desk.home_art(welcome,dpi_px);art.pack(side='right',fill='x',expand=True,padx=(10,0))
 cards=F(landing);cards.pack(fill='x')
 for j,(key,heading,desc,link) in enumerate([
  ('video','Import video','Start a dubbing project.','new'),
  ('wand','Voice design','Create a Telugu voice.','wand'),
  ('people','Voice library','Try presets or saved voices.','people')]):
  cards.grid_columnconfigure(j,weight=1,uniform='card')
  desk.card(cards,dpi_px,key,heading,desc,lambda x=link:shell.go(x)).grid(row=0,column=j,sticky='ew',padx=(0,dpi_px(11) if j<2 else 0))
 alt=strip(landing,12)
 L(alt,'Recent projects',12,ink,True).pack(side='left')
 import qd_cleanup
 desk.action(alt,'Trash','folder',lambda:None if state.get('busy') else qd_cleanup.show(root,projects,pm,state,recent),dpi_px).pack(side='right')
 desk.action(alt,'View all','folder',lambda:shell.go('folder'),dpi_px).pack(side='right')
 desk.action(alt,'Open file','upload',lambda:shell.go('browse'),dpi_px).pack(side='right')
 listing=F(landing);listing.pack(fill='both',expand=True)

 examples=F(landing);examples.pack(side='bottom',before=listing,fill='x',pady=(8,0))
 L(examples,'Demos    ',10,dim,True).pack(side='left')
 button(examples,'Ravana',demo);button(examples,'Eren + Mikasa',recover)
 empty=card(body)
 button(empty,'Generate Telugu SRT',auto_subtitles,True,None).pack(anchor='w',pady=6)
 L(empty,'How would you like to add dialogue?',15,ink,True).pack(anchor='w',pady=12)
 for a,b in [('Embedded subtitles','Auto Telugu SRT and Original SRT prefer text tracks already in the video; Whisper is the fallback.'),('Import SRT','Choose Original or Dubbed. Speaker tags like [Ravi] are supported.'),('Find speech','Estimate timings from pauses. Review them and enter your own text.'),('Add line','Enter one dialogue and its timing manually.')]:
  L(empty,a,11,teal,True).pack(anchor='w',pady=(6,0));L(empty,b,10,dim,wraplength=590).pack(anchor='w')
 button(subtools,'Characters',character_panel);button(subtools,'Auto Telugu SRT',auto_subtitles,True);button(subtools,'Original SRT',lambda:auto_subtitles(False));button(subtools,'Import SRT',lambda:select_type(True));button(subtools,'Find speech',findspeech);button(subtools,'+ Add line',add);button(subtools,'Save QuickDub SRT',save_quickdub_srt)
 import_choices=F(sub)
 def select_type(show):
  if show:
   subtools.pack_forget()
   siblings=sub.pack_slaves()
   if siblings:import_choices.pack(fill='x',before=siblings[0])
   else:import_choices.pack(fill='x')
  else:
   import_choices.pack_forget()
   if not subtools.winfo_manager():
    siblings=sub.pack_slaves()
    if siblings:subtools.pack(fill='x',before=siblings[0])
    else:subtools.pack(fill='x')
 def pick_file(original):
  select_type(False)
  if original and rows():import_original()
  else:srt(original)
 L(import_choices,'Which file are you importing?',10,ink,True).pack(side='left',padx=(0,15))
 button(import_choices,'Original',lambda:pick_file(True),True)
 button(import_choices,'Dubbed',lambda:pick_file(False),True)
 button(import_choices,'Cancel',lambda:select_type(False))
 button(times,'Hear line',hearline);button(times,'Advanced',toggle);button(times,'Delete',remove)
 edits=strip(edit,2)
 button(edits,'Edit selected',bulk);button(edits,'+ Overlap',simultaneous);button(edits,'Roman → తెలుగు',convert);button(edits,'Translate EN',lambda:auto_subtitles(True,True));button(edits,'Scan acting',detect_emotions);button(edits,'Dub selected',lambda:generate(False),True)

 button(first,'Voice library',browsevoices,True);button(first,'Hear sample',lambda:play(True));button(first,'Import voice',lambda:storevoice(True))
 button(vtools,'Characters',character_panel);button(vtools,'Apply to speaker',applyvoice,True);button(vtools,'Save voice',lambda:storevoice(False));button(vtools,'Reuse',reuse);lockbtn=button(vtools,'Lock voice',lockvoice)
 button(gt,'Generate selected',lambda:generate(False),True);button(gt,'Generate all clips',lambda:generate(True));original_btn=button(gt,'Hear original',hearline)
 dub_btn=button(select,'Play take',play);button(select,'Direction',direction);video_btn=button(select,'Preview video',watchline,True)
 audio_btn=button(gt,'Save audio',save_audio)
 button(gt,'Play raw',lambda:play(raw=True));button(gt,'Retry natural',clean_retry)
 button(select,'Preview ready',partial);button(select,'Edit selected',bulk)
 listen_buttons={audio_btn:'Save',original_btn:'A',dub_btn:'B',video_btn:'Video'}
 summary=L(final,'',11,dim);summary.pack(anchor='w',pady=10)
 result=L(final,'',10,teal);result.pack(anchor='w')
 outbar=strip(final,4)
 button(outbar,'Full preview',fullpreview,True)
 button(outbar,'Export MP4',export)
 button(outbar,'Open folder',lambda:os.startfile(folder(state['p'],'Exports')))
 export_play_btn=button(outbar,'Play export',lambda:os.startfile(state['out']),False,None)
 player=monitor.Monitor(final,ff,msg)
 root.protocol('WM_DELETE_WINDOW',close)
 root.after(250,recent)
 bankupdate();poll();layout();msg.set('Local processing with VoiceStudio.')
 if '--test' in sys.argv:
  root.withdraw()
  mb.showinfo=mb.showerror=lambda *a: (_ for _ in ()).throw(ValueError(str(a)))
  recover();root.update()
  assert state['page']==3 and len(rows())==26
  assert all(r['original'] and ref(state['p'],r) for r in rows())
  for r in rows():
   if r['takes']:fit(r)
  fd.askopenfilename=lambda **kw:main/'Subtitles'/'Eren_Mikasa_Emotions.srt'
  mb.askyesno=lambda *args:True
  navigate(1);srt();root.update()
  assert rows()[0]['emotion']=='Urgent' and rows()[0]['strength']==80
  assert all('<' not in r['text'] for r in rows())
  print('Recovery OK')
  demo();root.update()
  for k in [1,2,3,4,3,2,1,0]:navigate(k);root.update();assert state['page']==k
  fd.askopenfilename=lambda **kw:main/'Subtitles'/'Example.srt'
  mb.askyesno=lambda *args:True
  navigate(1);srt();root.update();assert len(rows())==3
  line.insert('end','!');navigate(2);root.update();assert rows()[0]['text'].endswith('!')
  fields[5].set('Ravana');preset(None);applyvoice();assert rows()[2]['ref']=='Ravana'
  navigate(3);busy(True);busy(False);root.update();print('All screens OK')
  root.destroy();return
 if '--cabin' in sys.argv:
  file=projects/'Cabin'/'Project.json'
  if not file.exists():file=home/'Cabin_Pro.json'
  load(json.loads(file.read_text(encoding='utf8')),file)
  navigate(3);refresh(len(rows())-2)
 root.mainloop()
if __name__=='__main__':app()
