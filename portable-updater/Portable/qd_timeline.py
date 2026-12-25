"""QuickDub non-destructive source trims and disk-backed project playback."""
import io, os, tempfile, subprocess as sp, threading, queue, wave, time
from pathlib import Path
import soundfile as sf
import numpy as np

def key(r):
    return Path(r['takes'][r['pick']]).name

def window(r):
    return r.get('audio_windows',{}).get(key(r)) if r.get('takes') else None

def set_window(r,value):
    if not r.get('takes'):return
    windows=dict(r.get('audio_windows',{}))
    if value is None: windows.pop(key(r),None)
    else: windows[key(r)]=list(value)
    r['audio_windows']=windows

def samples(r):
    path=r['takes'][r['pick']]
    w=window(r)
    if w is None:return sf.read(path)
    with sf.SoundFile(path) as f:
        a,b=[round(t*f.samplerate) for t in w]
        if not 0<=a<b<=len(f):raise ValueError('Trim exceeds recording. Reset trim first.')
        f.seek(a)
        return f.read(b-a),f.samplerate

def trim_dialog(parent,r,initial,audition,onapply):
    import tkinter as tk
    from tkinter import ttk
    y,sr=sf.read(r['takes'][r['pick']],always_2d=True,dtype='float32')
    y=y.mean(1); dur=len(y)/sr
    if not dur:raise ValueError('Empty recording.')
    w=tk.Toplevel(parent);w.title('Trim audio   /   Current take');w.transient(parent.winfo_toplevel())
    w.configure(bg='#19191c');w.minsize(630,255)
    a,b=initial or (0,dur)
    limits=[a,b] if 0<=a<b<=dur else [0,dur]
    selected=[0];gap=min(.04,dur);status=tk.StringVar()
    tk.Label(w,text='Drag the orange handles to keep the highlighted audio. The source file stays intact.',bg='#19191c',fg='#eee').pack(pady=9)
    c=tk.Canvas(w,bg='#101114',width=735,height=120,highlightthickness=0,cursor='sb_h_double_arrow')
    c.pack(fill='both',expand=True,padx=12)
    tk.Label(w,textvariable=status,bg='#19191c',fg='#ffb761',font=('Consolas',11)).pack(pady=5)
    def width():return max(2,c.winfo_width()-20)
    def draw(*_):
        c.delete('all');L=width();h=c.winfo_height()/2
        l,u=[10+t/dur*L for t in limits]
        c.create_rectangle(l,0,u,2*h,fill='#4d321d',outline='')
        n=min(len(y),L//2);pos=np.linspace(0,len(y),n+1,dtype=int)
        peaks=np.maximum.reduceat(abs(y),pos[:-1]);peaks/=max(.001,peaks.max())
        for i,v in enumerate(peaks):
            x=10+i*L/n;d=max(1,h*.87*v)
            c.create_line(x,h-d,x,h+d,fill='#ffac55' if l<=x<=u else '#646470')
        for x in (l,u):c.create_line(x,0,x,2*h,fill='#ff902e',width=4)
        status.set('In %.3f s     Out %.3f s     Keep %.3f s     Total %.3f s'%(limits[0],limits[1],limits[1]-limits[0],dur))
    def change(i,t):
        limits[i]=max(0,min(limits[1]-gap,t)) if i==0 else min(dur,max(limits[0]+gap,t))
        draw()
    def drag(e,first=False):
        t=(e.x-10)*dur/width()
        if first:selected[0]=int(t>sum(limits)/2)
        change(selected[0],t)
    def hear():
        audition.stop();buf=io.BytesIO()
        sf.write(buf,y[round(limits[0]*sr):round(limits[1]*sr)],sr,format='WAV')
        audition.listen(buf.getvalue())
    def close(apply=False):
        audition.stop();w.destroy()
        if apply:onapply(None if limits==[0,dur] else limits.copy())
    c.bind('<Configure>',draw);c.bind('<Button-1>',lambda e:drag(e,True));c.bind('<B1-Motion>',drag)
    bar=ttk.Frame(w);bar.pack(pady=8)
    for i,label in enumerate(('In','Out')):
        for dt in (-.01,.01):
            ttk.Button(bar,text=label+(' -10' if dt<0 else ' +10')+' ms',width=10,command=lambda i=i,d=dt:change(i,limits[i]+d)).pack(side='left')
    for name,fn in [('Listen',hear),('Reset',lambda:(limits.__setitem__(slice(None),[0,dur]),draw())),('Cancel',close),('Apply',lambda:close(True))]:
        ttk.Button(bar,text=name,width=8,command=fn).pack(side='left')
    w.protocol('WM_DELETE_WINDOW',close);w.bind('<Escape>',lambda e:close());w.grab_set()

def clips(rows,timing):
    return sorted([(timing(r)[0],timing(r)[1],r) for r in rows if r.get('takes')],key=lambda x:x[0])

def dub_audio(path,items,start,end,fit,p,cancel):
    sr=48000;n=round((end-start)*sr)
    with sf.SoundFile(path,'w+',sr,1,subtype='PCM_16') as f:
        f.seek(n-1);f.write(np.zeros(1))
        for a,b,row in items:
            if cancel.is_set():return
            if b<=start or a>=end:continue
            data=fit(row,p);i=round((a-start)*sr)
            data=data[max(0,-i):min(len(data),n-i,round((b-a)*sr))]
            if not len(data):continue
            i=max(0,i);f.seek(i);old=f.read(len(data));f.seek(i)
            f.write(np.clip(old+data,-.98,.98))

def unlink(path):
    if path:
        try:Path(path).unlink(missing_ok=True)
        except OSError:pass
