"""QuickDub suite. Keep managed Pro, Fresh and Portable separate."""
import sys,os,subprocess,tempfile,hashlib,traceback,shutil,urllib.request,ctypes
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import fresh_install
NAME='QuickDub_Setup_v1.5.0.exe'
URL='https://github.com/kranthi5924/Telugu-Dub/releases/download/v1.5.0/'+NAME
SIZE=21200384
SHA='24464af57fcbe3c108d163d22e2e4200e06d9ef9e9b5042436430a97395ffec8'
def msg(body,flags=64):
    return ctypes.windll.user32.MessageBoxW(None,str(body),'QuickDub Suite | Windows x64',flags|65536)
def validate(path):
    if path.stat().st_size!=SIZE or fresh_install.checksum(path)!=SHA:
        raise ValueError('Pro installer verification failed. Remove the damaged copy and download the original release again. Nothing was run.')
def acquire(target):
    local=here/NAME
    if local.is_file():
        print('Checking local Pro installer...',flush=True)
        shutil.copyfile(local,target)
    else:
        print('Downloading QuickDub Pro v1.5.0 from GitHub...',flush=True)
        request=urllib.request.Request(URL,headers={'User-Agent':'QuickDub-Suite/1.0'})
        with urllib.request.urlopen(request,timeout=90) as stream, target.open('xb') as out:
            if not stream.geturl().startswith('https://'):raise ValueError('Unexpected download protocol.')
            while True:
                block=stream.read(256*1024)
                if not block:break
                if out.tell()+len(block)>SIZE:raise ValueError('Unexpected Pro installer size.')
                out.write(block)
    validate(target)
def pro():
    base=Path(os.environ['LOCALAPPDATA'])
    root=base/'QuickDubPro'
    if (root/'QuickDub.install').exists():
        if msg('An existing managed Pro installation was found.\n\nYes = keep it unchanged and skip the Pro installer.\nNo = review the v1.5.0 setup for repair. Do not downgrade a newer installation.',36)==6:
            return 'Existing Pro installation left unchanged.'
    with tempfile.TemporaryDirectory(prefix='QDPro_') as tmp:
        exe=Path(tmp)/NAME
        acquire(exe)
        if msg('QuickDub Pro v1.5.0 matches the published SHA-256. The EXE is unsigned.\n\nOpen the original installer? Review its model licenses and choose CPU or NVIDIA. Setup requires internet and at least 25 GB free.',36)!=6:
            return 'Pro setup skipped.'
        result=subprocess.run([str(exe)],cwd=tmp)
        if result.returncode:raise RuntimeError('Pro setup exited with code '+str(result.returncode)+'. Check setup.log in QuickDubPro.')
        return 'Pro installer finished. Open Pro > Video > Set up models.' if (root/'QuickDub.install').is_file() else 'Pro installer closed. Installation could not be confirmed. Check the Start menu.'
def main():
    if '--portable' in sys.argv:
        args=['--wizard']+(['--restore'] if '--restore' in sys.argv else [])
        return subprocess.call([sys.executable,'-B','-X','utf8',str(here/'PortableUpdate'/'install.py'),*args])
    print('QuickDub Suite | Keep this window open until setup finishes.',flush=True)
    answer=msg('Close QuickDub first. Keep your current installation.\n\nYes    QuickDub Pro + Fresh (two separate apps)\nNo     Fresh with Mithi Offline only\nCancel    Exit\n\nPro downloads its official setup from GitHub. Fresh includes 10 offline voices. Allow 30 GB free for both.',35) if '--pro' not in sys.argv else 6
    if answer not in (6,7):return 0
    results=[]
    if '--pro' not in sys.argv:
        try:
            dest=Path(os.environ['LOCALAPPDATA'])/'QuickDubFresh'
            backup=fresh_install.install(dest)
            launcher=dest/'Start_QuickDub.cmd'
            results.append('Fresh installed. Telugu WAV check passed.\n'+str(launcher))
            if backup:results.append('Previous Fresh files: '+str(backup))
            programs=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs'
            if programs.is_dir():
                try:(programs/'QuickDub Fresh.cmd').write_text('@echo off\ncall "%LOCALAPPDATA%\\QuickDubFresh\\Start_QuickDub.cmd"\n',encoding='ascii',newline='\r\n')
                except OSError:results.append('Use the launcher above. Start menu shortcut unavailable.')
        except Exception as exc:
            report('Fresh',exc)
            results.append('Fresh incomplete. See QuickDub-Setup.log.')
            if answer==6 and msg('Continue with the separate Pro installer?',36)!=6:return 1
    if answer==6:
        try:results.append(pro())
        except Exception as exc:
            report('Pro',exc)
            results.append('Pro incomplete. Place the original '+NAME+' next to Setup.exe and run Pro_Only.cmd to retry.')
    msg('\n\n'.join(results),48 if any('incomplete' in x for x in results) else 64)
    return int(any('incomplete' in x for x in results))
def report(stage,exc):
    detail=traceback.format_exc()
    print(detail,flush=True)
    try:
        with (here/'QuickDub-Setup.log').open('a',encoding='utf8') as f:f.write(stage+'\n'+detail+'\n')
    except OSError:pass
    msg(stage+' stopped.\n\n'+str(exc)[:850],16)
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:report('Setup',exc);sys.exit(1)
