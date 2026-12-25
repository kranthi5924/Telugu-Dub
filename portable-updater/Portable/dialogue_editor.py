import qd_timeline as tl, tempfile, copy, winsound
import qdplus as plus
import tkinter as tk
from tkinter import ttk,messagebox as mb,simpledialog
from pathlib import Path
import subprocess as sp, threading,queue,time,io,os
from PIL import Image,ImageTk
import soundfile as sf,numpy as np
import studio,soundtools as st,project_manager as pm

def suggest(path,row):
 try:
  a,b= row['start'],row['end']
  if b-a<.32:return None
  x=st.read(path,a,min(b,a+18))
  if len(x)<5120 or np.std(x)<.001:return None
  _,pitch,note=studio.analyse(path,dict(row,end=min(b,a+18)))
  if 'unclear' in note:return None
  db=20*np.log10(np.sqrt(np.mean(x[:len(x)//320*320].reshape(-1,320)**2,axis=1))+1e-7)
  level=np.percentile(db,85);spread=np.ptp(np.percentile(pitch,[10,90]))
  if level>-14 and spread>3:return 'Urgent'
  if level>-10:return 'Commanding'
  if spread>4.4:return 'Surprised' if pitch[-1]>pitch[0] else 'Worried'
  if level<-29:return 'Tender'
  return 'Calm' if spread<1.45 else 'Natural'
 except (OSError,ValueError,RuntimeError):return None

from tkinter import filedialog
import re,html

def align_original(rows,path):
 data=Path(path).read_bytes()
 text=data.decode('utf-16' if data[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig').replace('\r','')
 if Path(path).suffix.lower()=='.txt':
  lines=[v.strip() for v in text.splitlines() if v.strip()]
  if len(lines)!=len(rows):raise ValueError(f'Expected {len(rows)} non-empty lines in project order. Found {len(lines)}.')
  return dict(enumerate(lines)),0
 stamp=r'(?:(\d+):)?(\d{2}):(\d{2})[,.](\d{3})'
 def seconds(h,m,s,ms):return int(h or 0)*3600+int(m)*60+int(s)+int(ms)/1000
 matches={};skipped=0
 order=sorted(range(len(rows)),key=lambda i:rows[i]['start'])
 for block in re.split(r'\n[ \t]*\n+',text.strip()):
  if block.startswith(('WEBVTT','NOTE','STYLE','REGION')):continue
  m=re.search(stamp+r'[ \t]*-->[ \t]*'+stamp+r'[^\n]*\n(.+)',block,re.S)
  if not m:raise ValueError('Invalid subtitle near '+block[:55])
  a=seconds(*m.groups()[:4]);b=seconds(*m.groups()[4:8])
  value=html.unescape(re.sub(r'</?(?:i|b|u|font|c|v)(?:[ .][^>]*)?>','',m[9],flags=re.I)).strip()
  if b<=a or not value or '-->' in value:raise ValueError('Check cue near '+block[:55])
  tag=re.match(r'^\[([^\]]+)\]\s*(.+)',value,re.S)
  scores=[]
  for i in order:
   row=rows[i];x,y=row['start'],row['end']
   if x>=b:break
   overlap=min(y,b)-max(a,x)
   if overlap<=0 or overlap<.5*min(y-x,b-a):continue
   same=bool(tag and tag[1].strip().casefold()==(row.get('speaker') or '').casefold())
   scores.append((same,overlap/(max(y,b)-min(a,x)),i))
  scores.sort(reverse=True)
  if not scores or (len(scores)>1 and scores[0][0]==scores[1][0] and scores[0][1]-scores[1][1]<.08):
   skipped+=1;continue
  same,_,i=scores[0]
  matches.setdefault(i,[]).append((a,tag[2] if same else value))
 return {i:'\n'.join(v for _,v in sorted(parts)) for i,parts in matches.items()},skipped

def editor(root,p,index,source,ff,profiles,audition,fit,refresh,generate=None):
 rows=p['rows'];duration=sf.info(source).duration
 if not rows or index is None:raise ValueError('Select a dialogue first.')
 bg,surface,accent,ink,muted,raised=plus.colors.get(plus.cfg['theme'],plus.colors['Midnight'])
 if plus.cfg['theme']=='Midnight':bg,surface,accent,raised='#0e0e10','#19191c','#ff8b28','#2a2a2e'
 mint='#ffa041'
 page=pm.Page(root,'Dialogue editor')
 page.config(bg=bg)
 top=page.winfo_children()[0]
 back,title,brand=top.winfo_children()[:3]
 top.config(bg=surface,padx=14,pady=8)
 back.config(bg=raised,text='‹   Back',pady=5,padx=12)
 title.config(bg=surface,font=('Segoe UI',13,'bold'))
 brand.config(bg=surface,text='QUICKDUB    /    STUDIO',fg=muted,font=('Segoe UI',9,'bold'))
 brand.pack_forget()
 head=tk.Label(top,bg=surface,fg=mint,font=('Consolas',11,'bold'));head.pack(side='left',padx=10)
 info=tk.StringVar();timing=tk.StringVar();emotion=tk.StringVar()
 def frame(par,color=surface):return tk.Frame(par,bg=color)
 def label(par,t,size=10,c=ink,bold=False,**kw):
  return tk.Label(par,text=t,bg=par['bg'],fg=c,font=('Segoe UI',size,'bold' if bold else 'normal'),anchor='w',**kw)
 def button(par,t,cmd,main=False):
  def fire():
   try:cmd()
   except Exception as exc:mb.showerror('Dialogue editor',str(exc),parent=root)
  base=accent if main else raised
  b=tk.Button(par,text=t,command=fire,bg=base,activebackground='#3c3b3f',activeforeground='white',fg='#211307' if main and accent=='#ff8b28' else ink,disabledforeground='#82869a',font=('Segoe UI',10 if main else 9,'bold'),relief='flat',bd=0,cursor='hand2',padx=13 if main else 10,pady=7 if main else 5)
  b.bind('<Enter>',lambda e:b.config(bg='#ffac56' if main else '#3c3b3f') if b['state']!='disabled' else None)
  b.bind('<Leave>',lambda e:b.config(bg=base))
  return b
 toolbar=frame(page,bg);toolbar.pack(side='bottom',fill='x',padx=12,pady=9)
 button(toolbar,'‹   Previous',lambda:move(-1)).pack(side='left')
 button(toolbar,'Next   ›',lambda:move(1)).pack(side='left',padx=3)
 button(toolbar,'Save line',lambda:save()).pack(side='right')
 reset_btn=button(toolbar,'Reset edits',lambda:load(index))
 notice=label(toolbar,'',9,muted,textvariable=info,width=1);notice.pack(side='left',padx=12,fill='x',expand=True)
 import performance as acting, qd_mithi as mithi
 voice=tk.StringVar()
 global_voice='Main voice / '+getattr(generate,'engine','Dub')
 def selected_voice():return '' if voice.get()==global_voice else voice.get()
 def selected_emotion():return 'Natural' if emotion.get()=='Normal' else emotion.get()
 def dub_title():return 'Dub & listen'
 advanced=[False]
 power=tk.IntVar(value=65);follow=tk.IntVar(value=0);spoken=tk.StringVar()
 speed=tk.StringVar();shift=tk.DoubleVar(value=0)
 running=None
 locked=[]
 status=frame(page)
 live=tk.StringVar()
 label(status,'',10,mint,True,textvariable=live).pack(side='left',padx=12,pady=6)
 meter=ttk.Progressbar(status,mode='indeterminate',length=160)
 meter.pack(side='right',padx=12)
 def lock_inputs(widget):
  for child in widget.winfo_children():
   if child in (action,) or (isinstance(child,tk.Button) and child['text']=='Stop'):continue
   if isinstance(child,(tk.Text,tk.Button,tk.Scale,ttk.Combobox)):
    locked.append((child,child.cget('state')));child.configure(state='disabled')
   else:lock_inputs(child)
 def cancel():
  if running:
   running.set();live.set('Cancelling...');action.configure(state='disabled')
 def finish():
  nonlocal running
  running=None
  meter.stop();status.pack_forget()
  for widget,old in locked:widget.configure(state=old)
  locked.clear()
  action.configure(text=dub_title(),bg=accent,command=lambda:guarded_dub(),state='normal')
 def guarded_dub():
  try:dub_now()
  except Exception as exc:mb.showerror('Generate dub',str(exc),parent=root)
 def dub_now(force=False):
  nonlocal running,drag
  if running:return
  if selected_voice().startswith('Mithi / '):mithi.ready()
  if not advanced[0] or selected_voice() or selected_emotion()=='Natural':follow.set(0)
  if selected_emotion()=='Natural':power.set(0)
  if not save():return
  stop();drag=None
  event=threading.Event()
  try:work=generate(index,event,force)
  except Exception as exc:mb.showerror('Generate dub',str(exc),parent=root);return
  running=event
  result=queue.Queue()
  row=rows[index];began=time.monotonic()
  lock_inputs(page)
  action.configure(text='Cancel dub',bg='#af3859',command=cancel)
  status.pack(side='bottom',before=track,fill='x',padx=18)
  meter.start(14);info.set('')
  def run():
   try:result.put((work(),None))
   except Exception as exc:result.put((None,exc))
  def check():
   nonlocal position
   try:value,error=result.get_nowait()
   except queue.Empty:
    if not event.is_set():live.set(f'{voice.get()}   /   Line {index+1}   /   Take {len(row["takes"])+1}      {int(time.monotonic()-began)}s')
    page.after(100,check);return
   finish()
   if event.is_set():
    info.set('Cancelled');return
   if error is not None:
    info.set('Generation failed');mb.showerror('Generate dub',str(error),parent=root);return
   take,words,key,reused,digest=value
   if not reused:
    row['takes'].append(take)
    row.setdefault('editor_delivery_takes',{})[Path(take).name]=voice.get()
    row.update(pick=len(row['takes'])-1,original=words,editor_key=key,editor_take=Path(take).name,editor_digest=digest)
   trim[0]=tl.window(row)
   dub.config(state='normal')
   try:
    if not reused:refresh(index)
    draw()
    position=bounds[0]+shift.get()
    start(True)
    info.set('Reused take' if reused else f'Take {len(row["takes"])} ready')
   except Exception as exc:mb.showerror('Check take',str(exc),parent=root)
  threading.Thread(target=run,daemon=True).start()
  check()
 if generate:
  action=button(toolbar,dub_title(),dub_now,True)
  action.pack(side='right',before=toolbar.winfo_children()[2],padx=(6,0))
 remove_btn=button(top,'Remove line',lambda:remove_line())
 add_btn=button(top,'+ Add line',lambda:add_line())
 mode_btn=button(top,'More tools  +',lambda:toggle_tools());mode_btn.pack(side='right')
 if generate:retry_btn=button(toolbar,'New take',lambda:dub_now(True))
 form=frame(page)
 fields={}
 for name,width in [('Start (s)',8),('End (s)',8),('Speaker',16)]:
  label(form,name,9,muted).pack(side='left',padx=6)
  var=tk.StringVar();fields[name]=var
  if name=='Speaker':
   chooser=ttk.Combobox(form,width=width,textvariable=var);chooser.pack(side='left')
  else:tk.Entry(form,width=width,textvariable=var,bg=bg,fg=ink,insertbackground=ink,relief='flat',font=('Consolas',11)).pack(side='left',ipady=5)
 button(form,'Insert line',lambda:insert_line(),True).pack(side='left',padx=8)
 button(form,'Cancel',lambda:hide_form()).pack(side='left')
 def hide_form():
  form.pack_forget()
  if not toolbar.winfo_manager():toolbar.pack(side='bottom',fill='x',padx=12,pady=9,before=track)
 def add_line():
  if running or form.winfo_manager() or not confirm():return
  stop()
  if changed():load(index)
  r=rows[index];a=r['end'];b=min(duration,a+2.5)
  if index+1<len(rows) and rows[index+1]['start']-a>=.15:b=min(b,rows[index+1]['start'])
  if b-a<.15:a=max(0,b-2.5)
  fields['Start (s)'].set(f'{a:.3f}');fields['End (s)'].set(f'{b:.3f}')
  chooser.configure(values=sorted({x['speaker'] for x in rows if x.get('speaker')}))
  fields['Speaker'].set(r.get('speaker') or '')
  toolbar.pack_forget();form.pack(side='bottom',fill='x',padx=12,pady=9,before=track)
 def insert_line():
  if running:return
  a,b=[round(float(fields[k].get()),3) for k in ('Start (s)','End (s)')]
  if not 0<=a<b<=duration+.0005 or b-a<.1499:raise ValueError('Choose at least 0.15 seconds within the video.')
  name=fields['Speaker'].get().strip()
  if any(c in name for c in '[]'):raise ValueError('Enter a speaker name without brackets.')
  if changed() and not confirm():return
  if any(r['start']<b and a<r['end'] for r in rows) and not mb.askyesno('Overlap','This line overlaps another dialogue. Keep both?',parent=root):return
  sample=p.get('locks',{}).get(name) or next((r for r in [rows[index]]+rows if name and r.get('speaker')==name and r.get('ref')),None)
  item=dict(start=a,end=b,mute=[a,b],text='',speaker=name,auto_group=False,ref=f'{a}-{b}',original='',gain=.16,takes=[],pick=0,emotion='Natural',strength=plus.cfg['strength'])
  if sample:item.update(ref=sample['ref'],original=sample.get('original',''))
  j=next((k for k,r in enumerate(rows) if r['start']>a),len(rows))
  rows.insert(j,item);hide_form();refresh(j);load(j);box.focus_set();info.set('Type dialogue')
 def remove_line():
  if running:return
  if not mb.askyesno('Remove line',f'Remove line {index+1} and its take links? Unsaved edits on this line will be lost. Undo is available in Subtitles.',parent=root):return
  stop();hide_form();rows.pop(index)
  if not rows:page.destroy();refresh(None);return
  j=min(index,len(rows)-1);refresh(j);load(j);info.set('Line removed')
 track=frame(page);track.pack(side='bottom',fill='x',padx=10)
 bar=frame(track);bar.pack(fill='x',padx=12,pady=4)
 label(bar,'Timeline',10,ink,True).pack(side='left')
 label(bar,'●  Original',9,'#ffb76e',True).pack(side='left',padx=(18,12))
 label(bar,'●  Dub',9,mint,True).pack(side='left')
 label(bar,'Top: line timing   /   Lower: dub sync',9,muted).pack(side='left',padx=18)
 label(bar,'',10,ink,True,textvariable=timing).pack(side='right')
 cv=tk.Canvas(track,bg='#0e0e10',height=126,highlightthickness=0);cv.pack(fill='x',padx=10)
 main=frame(page,bg);main.pack(fill='both',expand=True,padx=10,pady=9)
 side=frame(main);side.pack(side='right',fill='y',padx=(9,0))
 left=frame(main);left.pack(fill='both',expand=True)
 controls=frame(left);controls.pack(side='bottom',fill='x',padx=10,pady=6)
 transport=frame(track);transport.pack(fill='x',padx=10,pady=2)
 posvar=tk.DoubleVar(value=0)
 button(transport,'▶ Full original',lambda:whole(False)).pack(side='left')
 button(transport,'▶ Dubbed so far',lambda:whole(True)).pack(side='left',padx=3)
 button(transport,'Stop',lambda:stop()).pack(side='left')
 seek=tk.Scale(transport,variable=posvar,from_=0,to=duration,resolution=.01,orient='horizontal',showvalue=False,highlightthickness=0,bg=surface,troughcolor=raised,sliderlength=14,width=9,bd=0)
 seek.pack(side='left',fill='x',expand=True,padx=6)
 seek.bind('<ButtonPress-1>',lambda e:stop())
 seek.bind('<ButtonRelease-1>',lambda e:seek_frame())
 button(transport,'From here',lambda:whole(last_mode[0],posvar.get())).pack(side='left')
 trim_btn=button(transport,'Trim audio',lambda:trim_audio())
 move_btn=button(transport,'Move line',lambda:move_to())
 play=button(controls,'▶ Original line',lambda:start(False));play.pack(side='left')
 dub=button(controls,'▶ Dubbed line',lambda:start(True));dub.pack(side='left',padx=4)
 button(controls,'■   Stop',lambda:stop(True)).pack(side='left')
 take=label(controls,'',9,mint,True);take.pack(side='left',padx=10)
 def convert():
  value=plus.telugu(box.get('1.0','end-1c'));box.delete('1.0','end');box.insert('1.0',value)
 clock=label(controls,'',10,muted);clock.pack(side='right')
 originals=frame(left,'#0e0e10');originals.pack(side='bottom',fill='x',padx=10)
 def show_source():
  original_box.configure(state='normal');original_box.delete('1.0','end')
  original_box.insert('1.0',rows[index].get('source_text') or 'No original dialogue for this line.')
  original_box.configure(state='disabled');original_box.yview_moveto(0)
 def import_original():
  path=filedialog.askopenfilename(parent=root,title='Import original dialogue',filetypes=[('Original dialogue','*.srt *.vtt *.txt')])
  if not path:return
  mapping,skipped=align_original(rows,path)
  if not mapping:raise ValueError('No clear time matches. Check timestamps or use a TXT file in project order.')
  existing=sum(bool(rows[i].get('source_text')) for i in mapping)
  mode='line order' if path.lower().endswith('.txt') else 'time'
  if not mb.askokcancel('Import original dialogue',f'Matched {len(mapping)} of {len(rows)} lines by {mode}. Skipped {skipped} cues.\nReplace {existing} existing original lines?\nTelugu dialogue, timing and takes stay unchanged.',parent=root):return
  stop()
  for i,value in mapping.items():rows[i]['source_text']=value
  refresh(index);show_source();info.set(f'{len(mapping)} originals imported')
 button(originals,'Import Original',import_original).pack(side='right',padx=8,pady=4)
 label(originals,'ORIGINAL',9,mint,True).pack(side='left',padx=8)
 original_box=tk.Text(originals,width=8,height=2,font=('Nirmala UI',10),wrap='word',bg='#0e0e10',fg=ink,bd=0,pady=3)
 scroll=ttk.Scrollbar(originals,command=original_box.yview)
 def scroll_state(first,last):
  if float(first)<=0 and float(last)>=1:
   if scroll.winfo_manager():scroll.pack_forget()
  elif not scroll.winfo_manager():scroll.pack(side='right',fill='y',before=original_box)
  scroll.set(first,last)
 original_box.config(yscrollcommand=scroll_state)
 original_box.pack(side='left',fill='x',expand=True)
 screen=tk.Canvas(left,bg='#07090f',highlightthickness=0,width=20,height=20);screen.pack(fill='both',expand=True)
 ident=frame(side);ident.pack(fill='x',padx=14,pady=(9,6))
 speaker=label(ident,'',13,ink,True);speaker.pack(side='left')
 label(ident,'SPEAKER',8,muted,True).pack(side='right')
 frame(side,raised).pack(fill='x',ipady=0,padx=14)
 entrybar=frame(side);entrybar.pack(fill='x',padx=14,pady=6)
 label(entrybar,'1   Telugu dialogue',10,ink,True).pack(side='left')
 convert_btn=button(entrybar,'Convert to Telugu',convert);convert_btn.config(pady=2,fg='#ffb76e');convert_btn.pack(side='right')
 box=tk.Text(side,width=32,height=2,font=('Nirmala UI',12),wrap='word',bg=bg,fg=ink,insertbackground=mint,bd=0,padx=10,pady=6,highlightthickness=1,highlightbackground=raised,highlightcolor=accent,undo=True)
 voicebar=frame(side);voicebar.pack(side='bottom',fill='x',padx=14,pady=9)
 label(voicebar,'3   Voice for this line',10,ink,True).pack(anchor='w')
 choice=ttk.Combobox(voicebar,textvariable=voice,state='readonly',values=[global_voice]+['Mithi / '+v for v in mithi.VOICES]+['Svara / Telugu (Male)','Svara / Telugu (Female)'])
 choice.pack(fill='x',pady=4)
 voice_note=label(voicebar,'',9,muted,wraplength=310,justify='left');voice_note.pack(anchor='w')
 def note_voice(*_):
  native=selected_voice() or global_voice.endswith('Mithi') or 'Telugu (' in global_voice
  voice_note.config(text='Telugu preset • no original voice sample' if native else 'Uses a voice sample. Choose Mithi for Telugu without the original accent reference.')
 voice.trace_add('write',note_voice)
 hint=frame(side);hint.pack(side='bottom',fill='x',padx=14,pady=8)
 suggestion=label(hint,'',9,mint,wraplength=205);suggestion.pack(side='left')
 def accept_suggestion():
  if guess:
   name,k,match,_=guess
   emotion.set(name);power.set(k)
   follow.set(0)
 apply=button(hint,'Apply',accept_suggestion);apply.config(pady=3);apply.pack(side='right')
 pace=frame(side);pace.pack(side='bottom',fill='x',padx=14,pady=(6,0))
 pace.columnconfigure(0,weight=1)
 for col,title_ in enumerate(('2   Emotion','Speed ×','Intensity %')):
  label(pace,title_,9,muted,True).grid(row=0,column=col,sticky='w',pady=3)
 combo=ttk.Combobox(pace,textvariable=emotion,values=['Normal']+[v for v in profiles if v not in ('Natural','Normal')],state='readonly',width=12)
 combo.grid(row=1,column=0,sticky='ew',padx=(0,9))
 ttk.Combobox(pace,width=6,textvariable=speed,values=(.65,.75,.85,1.,1.1,1.2,1.35,1.5,1.75,2.,2.5),state='readonly').grid(row=1,column=1)
 strength_ctl=ttk.Combobox(pace,width=5,textvariable=power,values=list(range(0,101,5)),state='readonly')
 strength_ctl.grid(row=1,column=2,padx=(6,0))
 label(pace,'Follow original pitch + energy %',9,muted).grid(row=3,column=0,columnspan=2,sticky='w')
 ttk.Combobox(pace,width=5,textvariable=follow,values=(0,15,30,45,60,75,90,100),state='readonly').grid(row=3,column=2,padx=(6,0))
 cue=label(pace,'',9,mint)
 cue.grid(row=2,column=0,columnspan=3,sticky='w',pady=(3,0))
 def cue_label(*args):
  normal=selected_emotion()=='Natural'
  if normal:strength_ctl.grid_remove()
  else:strength_ctl.grid()
  for lbl in pace.winfo_children():
   if isinstance(lbl,tk.Label) and lbl.cget('text')=='Intensity %':
    if normal:lbl.grid_remove()
    else:lbl.grid()
  k=power.get()
  cue.config(text='Normal • conversational Telugu' if normal else ('No effect at 0%' if not k else ('Light' if k<40 else 'Medium' if k<75 else 'Strong')+' • '+emotion.get()))
 def choose_emotion(event):
  follow.set(0)
  if selected_emotion()=='Natural':power.set(0);speed.set('1.0')
  elif power.get()==0:power.set(60)
  info.set('Dub & listen to hear this change')
 combo.bind('<<ComboboxSelected>>',choose_emotion)
 choice.bind('<<ComboboxSelected>>',lambda e:(follow.set(0),info.set('Dub & listen to hear the new voice')))
 power.trace_add('write',cue_label)
 emotion.trace_add('write',cue_label)
 pron=frame(side);pron.pack(fill='x',padx=14,pady=(3,3))
 def edit_spoken():
  current=spoken.get().strip() or box.get('1.0','end-1c').strip()
  val=simpledialog.askstring('Spoken Telugu','Optional pronunciation override. Use Telugu spelling and punctuation for names, pauses and difficult sounds. The displayed subtitle stays unchanged. Clear the field to use the subtitle.',initialvalue=current,parent=root)
  if val is not None:
   value=val.strip()
   if value and not any('\u0c00'<=c<='\u0c7f' for c in value):raise ValueError('Enter the pronunciation in Telugu script.')
   spoken.set(value if value!=box.get('1.0','end-1c').strip() else '')
 button(pron,'Pronunciation',edit_spoken).pack(side='left')
 def spoken_status(*_):pron_status.config(text='Override active' if spoken.get().strip() else 'Use subtitle')
 pron_status=label(pron,'',9,mint);pron_status.pack(side='right')
 spoken.trace_add('write',spoken_status);spoken_status()
 box.pack(fill='both',expand=True,padx=14)
 shiftline=frame(track);shiftline.pack(fill='x',padx=12,pady=4)
 label(shiftline,'Audio sync',9,ink,True).pack(side='left')
 offset=label(shiftline,'',9,mint,True,width=10);offset.pack(side='left',padx=10)
 slider=tk.Scale(shiftline,variable=shift,from_=-2,to=2,resolution=.01,orient='horizontal',bg=mint,fg=ink,troughcolor=bg,activebackground=mint,highlightthickness=0,bd=0,width=7,sliderlength=16,showvalue=False,command=lambda v:draw())
 slider.pack(side='left',fill='x',expand=True,padx=10)
 button(shiftline,'Reset sync',lambda:(shift.set(0),draw())).pack(side='right')
 lo=hi=0;bounds=[];audio=np.array([]);proc=None;timer=None;drag=None;position=0;guess=None;image=None;job=0;preview=None
 trim=[None];last_mode=[False];full=[None,None];
 def trim_audio():
  stop()
  if not rows[index].get('takes'):raise ValueError('Generate a dubbed take first.')
  def update(value):
   trim[0]=value;draw();info.set('Line B to preview, Save line to keep')
  tl.trim_dialog(page,rows[index],trim[0],audition,update)
 def move_to():
  stop();a,b=bounds;length=b-a
  dest=simpledialog.askfloat('Move line','New start in seconds (duration stays fixed)',initialvalue=round(a,3),minvalue=max(0,-shift.get()),maxvalue=duration-length-max(0,shift.get()),parent=page)
  if dest is not None:relocate(dest)
 def relocate(dest):
  nonlocal lo,hi,audio,position
  stop();a,b=bounds;length=b-a
  dest=max(0,-shift.get(),min(dest,duration-length-max(0,shift.get())))
  bounds[:]=[dest,dest+length];position=dest
  lo=max(0,dest-2);hi=min(duration,dest+length+2)
  audio=st.read(source,lo,hi)
  slider.config(from_=max(-2,-dest),to=min(2,max(0,duration-bounds[1])))
  draw();start(False,True);analyse()
 for d in (-.05,.05):
  button(shiftline,('Line -50 ms' if d<0 else 'Line +50 ms'),lambda d=d:relocate(bounds[0]+d)).pack(side='right',padx=2)
 def seek_frame():
  nonlocal position
  position=min(max(0,duration-.045),max(0,posvar.get()));cursor();start(False,True)
 def stop(reset=False):
  nonlocal proc,timer,position,job
  job+=1
  if full[0] is not None:
   full[0].set();winsound.PlaySound(None,0);tl.unlink(full[1]);full[:]=[None,None]
  if timer is not None:page.after_cancel(timer);timer=None
  if proc is not None:
   if proc.poll() is None:proc.kill()
   proc=None
  audition.stop()
  if reset:position=bounds[0];start(False,True)
 def paint(*_):
  if image is None:return
  w,h=max(2,screen.winfo_width()),max(2,screen.winfo_height())
  factor=min(w/image.width,h/image.height);im=image.resize((max(1,int(image.width*factor)),max(1,int(image.height*factor))),Image.Resampling.BILINEAR)
  screen.picture=ImageTk.PhotoImage(im);screen.delete('all')
  screen.create_image(w/2,h/2,image=screen.picture)
 preview_cache={}
 def whole(dubbed,begin=0):
  nonlocal timer
  if running:return
  stop()
  if dubbed and changed() and not save():return
  items=tl.clips(copy.deepcopy(rows),plus.timing) if dubbed else []
  if dubbed and not items:raise ValueError('No generated takes yet.')
  end=min(duration,max(t[1] for t in items)) if dubbed else duration
  if begin>=end-.01:raise ValueError('Move the playhead before the end of playback.')
  last_mode[0]=dubbed
  token=job;cancelled=threading.Event();full[0]=cancelled
  fd_,name=tempfile.mkstemp(suffix='.wav');os.close(fd_)
  result=queue.Queue();info.set('Preparing dubbed voices...' if dubbed else 'Preparing original audio...')
  def prepare():
   try:
    if dubbed:tl.dub_audio(name,items,begin,end,fit,p,cancelled)
    else:
     with sp.Popen([ff,'-nostdin','-v','error','-y','-ss',str(begin),'-i',str(p['video']),'-t',str(end-begin),'-vn','-ac','2','-ar','48000','-c:a','pcm_s16le',name],creationflags=sp.CREATE_NO_WINDOW) as task:
      while task.poll() is None:
       if cancelled.wait(.08):task.kill();return
      if task.returncode:raise ValueError('Cannot read original audio.')
    result.put(None)
   except Exception as exc:result.put(str(exc))
   finally:
    if cancelled.is_set():tl.unlink(name)
  def ready():
   nonlocal timer
   if job!=token:return
   if result.empty():timer=page.after(70,ready);return
   error=result.get()
   if error:stop();info.set(error);return
   info.set(('Dubbed' if dubbed else 'Original')+'  /  '+str(round(end,2))+' s')
   try:start(span=(begin,end,name))
   except Exception as exc:stop();info.set(str(exc))
  full[1]=name;threading.Thread(target=prepare,daemon=True).start();ready()
 def start(dubbed=False,still=False,span=None):
  nonlocal proc,timer,position
  if span is None:stop()
  a,b=bounds
  if span:a,b,filename=span;position=a
  if dubbed:
   a+=shift.get();b+=shift.get()
   if a<0 or b>duration+.001:raise ValueError('Dub outside video. Reduce the shift.')
   position=a
  if not still and not span and (position<a or position>=b-.06 or abs(position-b)<.1):position=a
  pos=position;length=max(.04,b-pos);token=job
  video=Path(p['video'])
  if not video.is_file():stop();info.set('Source video unavailable');return
  row=dict(rows[index],start=bounds[0],end=bounds[1],emotion=selected_emotion(),strength=power.get(),match=follow.get(),editor_voice=selected_voice(),speed=float(speed.get()))
  if dubbed and (selected_voice()!=rows[index].get('editor_voice','') or selected_emotion()!=rows[index].get('emotion','Natural') or power.get()!=rows[index].get('strength',65) or spoken.get().strip()!=acting.override(rows[index])):
   info.set('Preview uses the saved voice. Generate to re-record.')
  if dubbed and box.get('1.0','end-1c').strip()!=row['text']:raise ValueError('Save the new dialogue and generate a take first.')
  data=None
  if not still and span is None:
   if dubbed:
    tl.set_window(row,trim[0])
    take_path=Path(row['takes'][row['pick']])
    key=(str(take_path),take_path.stat().st_mtime_ns,repr(row),repr(plus.cfg))
    if key not in preview_cache:
     preview_cache.clear();preview_cache[key]=fit(row,p)
    y=preview_cache[key]
    if len(y)<round((b-a)*48000):y=np.pad(y,(0,round((b-a)*48000)-len(y)))
    buf=io.BytesIO();sf.write(buf,y[round((pos-a)*48000):round((b-a)*48000)],48000,format='WAV');data=buf.getvalue()
   else:data=st.wav(st.read(source,pos,b))
  q=queue.Queue(5)
  args=[ff,'-v','error','-ss',str(pos),'-i',str(video),'-an','-vf','fps=24,scale=768:432:force_original_aspect_ratio=decrease,pad=768:432:(ow-iw)/2:(oh-ih)/2','-frames:v',str(1 if still else max(1,int(np.ceil(length*24)))),'-pix_fmt','rgb24','-f','rawvideo','-']
  proc=child=sp.Popen(args,stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
  size=768*432*3
  def decode():
   try:
    while token==job:
     raw=child.stdout.read(size)
     while token==job:
      try:q.put(raw,timeout=.1);break
      except queue.Full:pass
     if len(raw)!=size:break
   finally:child.stdout.close();child.wait()
  threading.Thread(target=decode,daemon=True).start()
  begun=None;count=0
  def tick():
   nonlocal begun,count,timer,position,image
   timer=None
   if token!=job:return
   now=time.monotonic()
   if begun is not None:
    position=min(b,pos+now-begun);cursor()
    if position>=b:
     stop()
     return
   target=0 if begun is None else int((now-begun)*24)
   while count<=target and not q.empty():
    raw=q.get()
    if len(raw)!=size:
     if not count:stop();info.set('Could not decode this frame.');return
     count=10**9;break
    image=Image.frombytes('RGB',(768,432),raw);count+=1
    if count>target or q.empty():paint()
    if still:return
    if begun is None:
     try:
      if span:winsound.PlaySound(filename,winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
      else:audition.listen(data)
     except Exception as exc:stop();info.set(str(exc));return
     begun=time.monotonic()
   timer=page.after(15,tick)
  tick()
 def x(t):return (t-lo)/(hi-lo)*max(1,cv.winfo_width()-1)
 def cursor():
  posvar.set(position)
  cv.delete('pos');t=x(position);cv.create_line(t,0,t,126,fill='#fff',width=2,tags='pos')
  clock.config(text=f'{int(position//60):02}:{position%60:05.2f}',font=('Consolas',11,'bold'),fg=ink)
 def draw(*_):
  if not audio.size:return
  offset.config(text=f'{shift.get():+.2f} s')
  r=rows[index]
  take.config(text=f"Take {r['pick']+1} / {len(r['takes'])}" if r.get('takes') else 'No take')
  if trim[0]:take.config(text='Trim %.2f – %.2f s'%tuple(trim[0]))
  cv.delete('all');width=max(2,cv.winfo_width());a,b=bounds
  cv.create_rectangle(x(a),24,x(b),88,fill='#402716',outline='')
  for t in np.linspace(lo,hi,9)[1:-1]:
   cv.create_text(x(t),12,text=f'{t:.2f}',fill=muted,font=('Segoe UI',8))
  n=min(width//3+1,len(audio));bins=np.linspace(0,len(audio),n+1,dtype=int)
  peaks=np.maximum.reduceat(abs(audio),bins[:-1]);peaks=peaks/max(.001,peaks.max())
  for j,v in enumerate(peaks):
   u=j*width/n;h=max(1,28*v**.72)
   cv.create_line(u,56-h,u,56+h,width=2,fill='#ffa041' if x(a)<=u<=x(b) else '#806148')
  for u in (x(a),x(b)):
   cv.create_line(u,24,u,88,fill=mint,width=3);cv.create_rectangle(u-3,45,u+3,67,fill=mint,outline='')
  cv.create_rectangle(0,92,width,124,fill='#202023',outline='')
  if r.get('takes'):
   x1=x(a+shift.get());x2=x(b+shift.get())
   cv.create_rectangle(x1,93,x2,123,fill='#402716',outline=mint)
   if x2-x1>80:cv.create_text((x1+x2)/2,108,text=f"Take {r['pick']+1}   ·   {shift.get():+.2f} s",font=('Segoe UI',9,'bold'),fill='#ffb76e')
  else:cv.create_text(width/2,108,text='Generate a dub to adjust sync',fill=muted)
  timing.set(f'{a:.2f} – {b:.2f} s    /    {b-a:.2f} s');cursor()
 def where(e):return min(hi,max(lo,lo+e.x/max(1,cv.winfo_width()-1)*(hi-lo)))
 def press(e):
  nonlocal drag
  if running:return
  stop();a,b=bounds
  if e.y>=92 and rows[index].get('takes') and x(a+shift.get())<=e.x<=x(b+shift.get()):
   drag=(4,where(e),shift.get(),0);return
  k=min(range(2),key=lambda j:abs(x(bounds[j])-e.x))
  drag=(k if abs(x(bounds[k])-e.x)<10 else 2 if a<where(e)<b else 3,where(e),a,b)
 def motion(e):
  nonlocal position
  if not drag:return
  k,t,a,b=drag;v=where(e);gap=min(.15,b-a)
  if k==4:
   shift.set(round(max(-bounds[0],-2,min(2,duration-bounds[1],a+v-t)),2));draw();return
  if k==0:bounds[0]=min(b-gap,v)
  elif k==1:bounds[1]=max(a+gap,v)
  elif k==2:
   delta=min(hi-b,max(lo-a,v-t));bounds[:]=[a+delta,b+delta]
  position=v;draw()
 def release(e):
  nonlocal drag,position
  if not drag:return
  if abs(where(e)-drag[1])>.001:motion(e)
  else:position=where(e)
  if drag[0] in (0,1,2) and abs(where(e)-drag[1])>.001:position=bounds[0]
  drag=None;draw();start(False,True);analyse()
 def toggle_tools():
  if running:return
  if form.winfo_manager():hide_form()
  advanced[0]=not advanced[0]
  mode_btn.config(text='Simple view' if advanced[0] else 'More tools  +')
  for widget in (bar,cv,shiftline,pron,hint,originals,convert_btn,reset_btn,add_btn,remove_btn,trim_btn,move_btn):
   widget.pack_forget()
  if generate:retry_btn.pack_forget()
  for widget in pace.grid_slaves():
   if int(widget.grid_info()['row'])==3 or int(widget.grid_info()['column'])==1:widget.grid_remove()
  if advanced[0]:
   for widget in pace.winfo_children():widget.grid()
   cue_label()
   for widget in (remove_btn,add_btn):widget.pack(side='right',padx=2)
   reset_btn.pack(side='right',padx=3)
   if generate:retry_btn.pack(side='right',padx=3)
   originals.pack(side='bottom',fill='x',padx=10,before=screen)
   convert_btn.pack(side='right')
   pron.pack(fill='x',padx=14,before=box)
   hint.pack(side='bottom',fill='x',padx=14,before=pace)
   bar.pack(fill='x',before=transport,padx=12)
   cv.pack(fill='x',padx=10,before=transport)
   shiftline.pack(fill='x',padx=12,pady=3)
   for widget in (trim_btn,move_btn):widget.pack(side='left',padx=2)
   analyse()
  page.after_idle(draw)
 def analyse():
  nonlocal guess
  if not advanced[0]:return
  r=dict(rows[index],start=bounds[0],end=bounds[1],text=box.get('1.0','end-1c'))
  try:
   # The full Scan acting review also computes relative speaker baselines.
   overlap=any(j!=index and min(r['end'],q['end'])-max(r['start'],q['start'])>.18 for j,q in enumerate(rows))
   guess=None if overlap else acting.recommend(source,r,profiles,plus.emotion)
  except (OSError,ValueError,RuntimeError):guess=None
  suggestion.config(text=f'Suggested: {guess[0]} {guess[1]}%' if guess else 'No strong acting suggestion')
  apply.config(state='normal' if guess else 'disabled')
 def load(i):
  nonlocal index,position,lo,hi,audio,bounds,image
  stop();index=i;show_source();r=rows[i];a,b=r['start'],r['end'];bounds=[a,b];position=a
  lo=max(0,a-2);hi=min(duration,b+2)
  audio=st.read(source,lo,hi);box.delete('1.0','end');box.insert('1.0',r['text'])
  trim[0]=tl.window(r)
  speed.set(str(plus.speed(r)));shift.set(r.get('offset',0))
  slider.config(from_=max(-2,-a),to=min(2,max(0,duration-b)))
  shift.set(r.get('offset',0))
  power.set(r.get('strength',65));follow.set(r.get('match',0));spoken.set(acting.override(r))
  voice.set(r.get('editor_voice') or global_voice)
  emotion.set('Normal' if r.get('emotion','Natural')=='Natural' else r['emotion']);speaker.config(text=(r.get('speaker') or 'Unassigned')[:26]);head.config(text=f'LINE   {i+1:02}   /   {len(rows):02}')
  dub.config(state='normal' if r.get('takes') else 'disabled')
  info.set('');image=None;screen.delete('all');draw();start(False,True);analyse()
 def changed():
  r=rows[index]
  return (trim[0]!=tl.window(r) or spoken.get().strip()!=acting.override(r) or follow.get()!=r.get("match",0) or power.get()!=r.get("strength",65) or float(speed.get())!=plus.speed(r) or abs(shift.get()-r.get('offset',0))>.001 or bounds!=[r['start'],r['end']] or box.get('1.0','end-1c').strip()!=r['text'] or selected_voice()!=r.get('editor_voice','') or selected_emotion()!=r.get('emotion','Natural'))
 def save():
  if selected_voice() and rows[index].get('speaker') in p.get('locks',{} ) and selected_voice()!=rows[index].get('editor_voice',''):
   raise ValueError('Unlock this speaker in Voices before changing the voice.')
  if not changed():info.set('No changes');return True
  r=rows[index];txt=box.get('1.0','end-1c').strip()
  if plus.cfg['roman'] and txt!=r['text']:txt=plus.telugu(txt);box.delete('1.0','end');box.insert('1.0',txt)
  if not txt:info.set('Enter dialogue first');return False
  a,b=[round(t,4) for t in bounds]
  if not 0<=a<b<=duration+.001:info.set('Invalid timing');return False
  if a+shift.get()<0 or b+shift.get()>duration+.001:info.set('Reduce dub shift');return False
  if txt!=r['text'] and r['takes']:
   if not mb.askyesno('Replace dialogue','Changing the text clears this line’s take selection and take list. Continue?',parent=root):return False
   r.update(takes=[],pick=0);dub.config(state='disabled');draw();dub.config(state='disabled')
  if not r.get('takes'):trim[0]=None
  tl.set_window(r,trim[0])
  val=spoken.get().strip()
  # Never retain obsolete pronunciation if subtitle changed without an explicit new override.
  if txt!=r['text'] and val==acting.override(r):val='';spoken.set('')
  if val:r.update(spoken_text=val,spoken_for=txt)
  else:r.pop('spoken_text',None);r.pop('spoken_for',None)
  old=[r['start'],r['end']]
  if old==r.get('mute'):r['mute']=[a,b]
  if r.get('speaker') not in p.get('locks',{}) and r.get('ref')==f'{old[0]}-{old[1]}':r['ref']=f'{a}-{b}'
  bounds[:]=[a,b];r.update(start=a,end=b,text=txt,emotion=selected_emotion(),strength=power.get(),match=follow.get(),editor_voice=selected_voice(),speed=float(speed.get()),offset=shift.get())
  refresh(index);info.set('Saved');return True
 def confirm():
  if not changed():return True
  choice=mb.askyesnocancel('Dialogue editor','Save changes to this line?',parent=root)
  return choice is not None and (not choice or save())
 def move(step):
  j=index+step
  if 0<=j<len(rows) and confirm():load(j)
 def close():
  if form.winfo_manager():hide_form();return
  if running:
   info.set('Cancel dub first');return
  if confirm():stop();page.destroy();refresh(index,True)
 page.back=close
 page.winfo_children()[0].winfo_children()[0].config(command=close)
 screen.bind('<Configure>',paint);cv.bind('<Configure>',draw)
 cv.bind('<Button-1>',press);cv.bind('<B1-Motion>',motion);cv.bind('<ButtonRelease-1>',release)
 advanced[0]=True;toggle_tools()
 try:load(index)
 except Exception:stop();page.destroy();raise


