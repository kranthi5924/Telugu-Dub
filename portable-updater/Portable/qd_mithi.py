from pathlib import Path
import os,tempfile,json,subprocess as sp,re
ROOT=Path(__file__).resolve().parents[1]/'MithiOffline'
VOICES=['Satvik','Anirban','Nakul','Vasant','Siddhant','Charvi','Ahana','Vaidehi','Malini','Jahnavi']
def ready():
 if not (ROOT/'python.exe').is_file() or not (ROOT/'model'/'worker.py').is_file():
  raise ValueError('Copy the extracted MithiOffline folder next to App in QuickDub.')
def speak(row,text,stop,cancelled):
 ready()
 if not re.search('[అ-హ]',text) or any(c.isalpha() and not '\u0c00'<=c<='\u0c7f' for c in text):
  raise ValueError('Use Telugu script for Mithi, including names in Pronunciation.')
 with tempfile.TemporaryDirectory() as d:
  req=Path(d)/'input.json';out=req.with_suffix('.wav')
  req.write_text(json.dumps(dict(text=text,voice=row.get('mithi_voice','Satvik').lower(),emotion=row.get('emotion'),strength=row.get('strength',65),seed=int.from_bytes(os.urandom(3),'little') if row.get('_retake') else 42)),'utf8')
  with open(Path(d)/'log','w+b') as log:
   with sp.Popen([str(ROOT/'python.exe'),'-X','utf8',str(ROOT/'model'/'worker.py'),str(req)],cwd=ROOT,creationflags=sp.CREATE_NO_WINDOW,stdout=log,stderr=log) as task:
    while task.poll() is None:
     if stop and stop.is_set():task.kill();raise cancelled()
     try:task.wait(.12)
     except sp.TimeoutExpired:pass
    if task.returncode or not out.exists():
     log.seek(0);raise ValueError('Mithi offline failed. '+log.read().decode('utf8','replace')[-700:])
  return out.read_bytes()
