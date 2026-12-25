import sys,os,shutil,tempfile,subprocess,json,traceback,uuid
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from build_manifest import checksum
def verify(folder,manifest):
    for k,v in manifest.items():
        f=folder/k
        if not f.resolve().is_relative_to(folder.resolve()) or not f.is_file() or checksum(f)!=v:
            raise ValueError('Missing or damaged file '+k+'. Extract the complete ZIP again.')
def probe(stage):
    runtime=stage/'MithiOffline'
    py=str(runtime/'python.exe')
    with tempfile.TemporaryDirectory() as t:
        req=Path(t)/'sample.json'
        for args in [[py,'-B','-X','utf8',str(stage/'App'/'server.py'),'--test','--speech',str(t)]]:
            r=subprocess.run(args,cwd=runtime,capture_output=True,timeout=600)
            if r.returncode:raise RuntimeError('Local test failed. '+r.stderr.decode('utf8','replace')[-850:])
        import wave,array
        with wave.open(str(req.with_suffix('.wav')),'rb') as wav:
            if wav.getsampwidth()!=2 or wav.getframerate()!=24000 or wav.getnframes()<2400:raise ValueError('Invalid test audio.')
            pcm=array.array('h',wav.readframes(wav.getnframes()))
            if max(map(abs,pcm))<100:raise ValueError('Silent test audio.')
def install(target,check=probe):
    target=target.absolute()
    if target.is_symlink() or target.resolve()!=target or target.is_relative_to(here) or here.is_relative_to(target):raise ValueError('Use a separate local installation folder.')
    if target.exists() and not (target/'QuickDubFresh.id').is_file():raise ValueError('This folder is occupied. No files changed.')
    target.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(target.parent).free<2*1024**3:raise ValueError('Allow 2 GB free after extraction.')
    with tempfile.TemporaryDirectory(prefix='QD_',dir=target.parent) as t:
        stage=Path(t)/'new'
        stage.mkdir()
        print('1/3  Copying offline engine and editor...',flush=True)
        for n in ['MithiOffline','App']:
            shutil.copytree(here/n,stage/n,ignore=shutil.ignore_patterns('__pycache__','*.whl'))
        shutil.copyfile(here/'Start_QuickDub.cmd',stage/'Start_QuickDub.cmd')
        print('2/3  Checking file integrity...',flush=True)
        verify(stage/'MithiOffline',json.loads((here/'Runtime.json').read_text('utf8')))
        verify(stage,json.loads((here/'App.json').read_text('utf8')))
        print('3/3  Testing the local editor and Telugu speech. Allow several minutes...',flush=True)
        check(stage)
        (stage/'QuickDubFresh.id').write_text('QuickDub Fresh 1','utf8')
        backup=None
        if target.exists():
            if (target/'QuickDubFresh.id').read_text('utf8')!='QuickDub Fresh 1':raise ValueError('Unexpected existing folder.')
            backup=target.with_name(target.name+'-backup-'+uuid.uuid4().hex[:8])
            target.rename(backup)
        try:stage.rename(target)
        except BaseException:
            if backup:backup.rename(target)
            raise
        return backup
def main():
    import ctypes as c
    def msg(text,style=64):return c.windll.user32.MessageBoxW(None,text,'QuickDub Fresh | Telugu',style|65536)
    dest=Path(os.environ['LOCALAPPDATA'])/'QuickDubFresh'
    if msg('Install QuickDub Fresh with Mithi Offline?\n\n'+str(dest)+'\n\nClose any previous QuickDub Fresh session. Your projects stay in a separate data folder. This edition uses your local browser. It does not replace QuickDub Pro.',65)!=1:return
    old=install(dest)
    launcher=dest/'Start_QuickDub.cmd'
    try:
        programs=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs'
        if programs.is_dir():
            (programs/'QuickDub Fresh.cmd').write_text('@echo off\ncall "%LOCALAPPDATA%\\QuickDubFresh\\Start_QuickDub.cmd"\n',encoding='ascii',newline='\r\n')
    except OSError:pass
    if msg('Installed. Telugu audio test passed.\n\n'+str(launcher)+('\nBackup: '+str(old) if old else '')+'\n\nOpen the editor now?',36)==6:os.startfile(str(launcher))
if __name__=='__main__':
    try:main()
    except Exception:
        error=traceback.format_exc()
        print(error)
        (here/'QuickDub-Setup.log').write_text(error,'utf8')
        sys.exit(1)
