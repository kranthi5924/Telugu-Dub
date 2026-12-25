"""QuickDub Cumulative update: version checked, transactional, reversible Windows patch."""
from pathlib import Path
import sys,datetime,uuid,hashlib,shutil,os,json
here=Path(__file__).resolve().parent

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

def put(src,dst,h):
    if h is None:
        dst.unlink(missing_ok=True)
        return
    part=dst.with_name(dst.name+'.'+uuid.uuid4().hex+'.part')
    try:
        shutil.copyfile(src,part)
        if digest(part)!=h:raise ValueError('Copy verification failed for '+dst.name)
        os.replace(part,dst)
    finally:
        part.unlink(missing_ok=True)

def apply(root,restore=False,preview=False):
    root=root.resolve(strict=True)
    app=root/'App'
    if app.resolve()!=app or here==root or not (app/'wizard.py').is_file():
        raise ValueError('Choose a QuickDub folder containing App; extract this update separately.')
    if (root/'QuickDub.install').is_file() or not (root/'Start_Dubbing.cmd').is_file():
        raise ValueError('Choose the supported portable QuickDub Saffron folder.')
    files=json.loads((here/'Portable.json').read_text('utf8'))
    backup_dir=root/'Backups'
    if backup_dir.resolve()!=backup_dir:raise ValueError('Please use a local Backups directory.')
    source=here/'Portable'
    receipt=None
    if restore:
        choices=sorted((p for p in backup_dir.glob('EditorSuite_*') if (p/'complete.json').is_file()),reverse=True)
        if not choices:raise ValueError('No completed Cumulative update to restore.')
        receipt=json.loads((choices[0]/'complete.json').read_text('utf8'))
        if receipt.get('version')!='editor-suite-1' or not isinstance(receipt.get('files'),dict):
            raise ValueError('Invalid All Updates backup receipt.')
        source=choices[0]/'App'
    tasks=[]
    for n,pair in files.items():
        if Path(n).name!=n or not n.endswith('.py'):raise ValueError('Invalid file list.')
        dst=app/n
        if dst.resolve()!=dst:raise ValueError('Unexpected file link in App.')
        current=digest(dst)
        if restore:
            saved=receipt['files'].get(n)
            if saved is None:
                continue
            old,new=saved['after'],saved['before']
            if old!=pair['new'] or new not in pair['accepted']:
                raise ValueError('Backup does not match this All Updates version.')
            if current==new:continue
            if current!=old:raise ValueError('Version mismatch in '+n+'. No changes made.')
        else:
            if current is None and pair['optional']:continue
            old,new=current,pair['new']
            if current not in pair['accepted']:
                raise ValueError('Version mismatch in '+n+'. Requires the supported QuickDub Saffron, Delivery, Acting, Embedded, Svara Telugu, LipSync or VoiceFix build. No changes made.')
            if current==new:continue
        src=source/n
        if new is not None and digest(src)!=new:
            raise ValueError('Missing or damaged update/backup file '+n+'. No changes made.')
        tasks.append((src,dst,old,new))
    if preview:return len(tasks)
    if not tasks:
        print('Already restored.' if restore else 'Cumulative update is already installed.')
        return False
    backup=backup_dir/(('BeforeEditorSuiteRestore_' if restore else 'EditorSuite_')+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'_'+uuid.uuid4().hex[:5])
    (backup/'App').mkdir(parents=True)
    changed=[]
    print('Backup folder:',backup)
    try:
        for src,dst,old,new in tasks:
            if old is not None:put(dst,backup/'App'/dst.name,old)
        for src,dst,old,new in tasks:
            if digest(dst)!=old:raise ValueError('App changed during update. Close QuickDub and retry.')
            put(src,dst,new)
            changed.append((dst,old))
        data={'version':'editor-suite-1','files':{dst.name:{'before':old,'after':new} for _,dst,old,new in tasks}}
        tmp=backup/'receipt.tmp'
        tmp.write_text(json.dumps(data,indent=2),encoding='utf8')
        os.replace(tmp,backup/'complete.json')
    except BaseException:
        for dst,old in reversed(changed):put(backup/'App'/dst.name,dst,old)
        raise
    print('Previous code restored.' if restore else 'Cumulative update installed. Start QuickDub as usual.')
    return True

import subprocess,tempfile
sys.path.insert(0,str(here))
from build_manifest import checksum

def runtime_root():return here if (here/"Runtime.json").is_file() else here.parent
def verify_runtime(path):
    manifest=json.loads((runtime_root()/'Runtime.json').read_text('utf8'))
    for key,expected in manifest.items():
        src=path/key
        if not src.resolve().is_relative_to(path.resolve()) or not src.is_file() or checksum(src)!=expected:
            raise ValueError('Invalid Mithi component: '+key+'. Re-extract the full ZIP.')

def check_voice(path):
    with tempfile.TemporaryDirectory() as tmp:
        req=Path(tmp)/'sample.json'
        shutil.copyfile(runtime_root()/'MithiOffline'/'sample.json',req)
        print('Testing Telugu speech locally. Allow several minutes on CPU.',flush=True)
        subprocess.run([str(path/'python.exe'),'-B','-X','utf8',str(path/'model'/'worker.py'),str(req)],cwd=path,timeout=600,check=True)
        wav=req.with_suffix('.wav')
        if not wav.is_file() or wav.stat().st_size<4096 or wav.read_bytes()[:4]!=b'RIFF':
            raise ValueError('No valid Mithi test WAV.')
        print('Mithi generated a Telugu test WAV.')

def setup(root,with_voice=True):
    root=root.resolve(strict=True)
    if not with_voice:return apply(root)
    if not (root/'App/wizard.py').is_file() or not (root/'Start_Dubbing.cmd').is_file() or (root/'QuickDub.install').exists():
        raise ValueError('Choose a supported portable folder.')
    dest=root/'MithiOffline'
    if dest.resolve()!=dest or here.is_relative_to(root) or root.is_relative_to(here):
        raise ValueError('Extract separately, outside QuickDub. Use a local installation.')
    if dest.exists():
        print('Preserving current MithiOffline installation.')
        check_voice(dest)
        return apply(root)
    src=runtime_root()/'MithiOffline'
    if shutil.disk_usage(root).free < 2*1024**3:raise ValueError('Allow 2 GB of available space.')
    with tempfile.TemporaryDirectory(dir=root,prefix='QD_stage_') as temp:
        stage=Path(temp)/'MithiOffline'
        print('Copying and verifying MithiOffline...',flush=True)
        shutil.copytree(src,stage,ignore=shutil.ignore_patterns('__pycache__','*.whl'))
        verify_runtime(stage)
        check_voice(stage)
        if dest.exists():raise ValueError('Mithi folder appeared during installation.')
        stage.rename(dest)
        try:return apply(root)
        except BaseException:
            dest.rename(stage)
            raise

def main():
    print('QuickDub • Portable Saffron • cumulative updater')
    answer=input('Paste the existing folder containing App and Start_Dubbing.cmd: ').strip().strip('"')
    if not answer:raise ValueError('No folder selected.')
    root=Path(answer)
    if '--restore' in sys.argv:
        apply(root,True)
        print('Project data and the separate MithiOffline runtime are retained.')
    else:
        choice=input('1 = Update + Mithi offline (default), 2 = App update only, Q = cancel: ').strip()
        if choice not in ('','1','2'):return
        setup(root,choice!='2')
        print('Update complete. Start QuickDub with Start_Dubbing.cmd.')

def pick_folder():
    import ctypes as c
    from ctypes import wintypes as w
    class Browse(c.Structure):
        _fields_=[('owner',w.HWND),('root',c.c_void_p),('display',w.LPWSTR),('title',w.LPCWSTR),
                  ('flags',w.UINT),('callback',c.c_void_p),('param',w.LPARAM),('image',c.c_int)]
    shell=c.windll.shell32
    ole=c.windll.ole32
    shell.SHBrowseForFolderW.argtypes=[c.POINTER(Browse)]
    shell.SHBrowseForFolderW.restype=c.c_void_p
    shell.SHGetPathFromIDListW.argtypes=[c.c_void_p,w.LPWSTR]
    ole.CoTaskMemFree.argtypes=[c.c_void_p]
    init=ole.CoInitializeEx(None,2)
    pid=None
    try:
        buf=c.create_unicode_buffer(260)
        name=c.create_unicode_buffer(260)
        b=Browse()
        b.display=c.cast(name,w.LPWSTR)
        b.title='Choose the existing QuickDub Portable folder containing App and Start_Dubbing.cmd'
        b.flags=0x51
        pid=shell.SHBrowseForFolderW(c.byref(b))
        if not pid:return None
        if not shell.SHGetPathFromIDListW(pid,buf):raise ValueError('Select a local folder.')
        return Path(buf.value)
    finally:
        if pid:ole.CoTaskMemFree(pid)
        if init>=0:ole.CoUninitialize()

def message(body,flags=64):
    import ctypes as c
    box=c.windll.user32.MessageBoxW
    box.argtypes=[c.c_void_p,c.c_wchar_p,c.c_wchar_p,c.c_uint]
    return box(None,body,'QuickDub | Portable Setup',flags|0x10000)

def preflight(root):
    count=apply(root,preview=True)
    for name in ('qdplus','saffron','project_manager','voice_route','soundtools','studio','delivery','inline_audio','monitor','multitrack'):
        if not any((root/'App'/n).exists() for n in (name+'.py',name+'.pyc',name+'.pyd',name)):
            raise ValueError('Missing QuickDub base module '+name+'. Choose the complete portable installation.')
    for path in (here/'Portable').glob('*.py'):
        compile(path.read_bytes(),str(path),'exec')
    return count

def wizard():
    print('QuickDub Portable Setup | Windows x64',flush=True)
    print('Keep this window open while setup checks your files.',flush=True)
    restore='--restore' in sys.argv
    if message('Close QuickDub and any rendering jobs first.\n\nChoose your existing Portable Saffron folder on the next screen.\n\n'+('Restore the last application backup? Mithi and projects stay in place.' if restore else 'This updates your editor, subtitles, dubbing and playback tools. Your projects and saved voices stay in place.'),65)!=1:return
    root=pick_folder()
    if not root:return
    root=root.resolve(strict=True)
    if restore:
        apply(root,True)
        message('Restore complete. Start QuickDub normally.')
        return
    count=preflight(root)
    opt=message(f'{root}\n\n{count} app files to update. Include the Mithi Offline voice check?\n\nYes    Install or check Mithi and update the app\nNo     Only update app files\nCancel    Leave everything unchanged\n\nThe CPU speech test may take several minutes.',35)
    if opt not in (6,7):return
    setup(root,opt==6)
    if apply(root,preview=True)!=0:raise RuntimeError('File check failed after installation.')
    message('App files verified. '+('Mithi generated a test WAV.' if opt==6 else 'Mithi test skipped.')+'\n\nOpen Start_Dubbing.cmd, then Dialogue editor.\nUse Portable_Restore.cmd in this setup folder to roll back app changes.')

if __name__=='__main__':
    try:
        if '--wizard' in sys.argv:wizard()
        else:main()
    except Exception as exc:
        import traceback
        detail=traceback.format_exc()
        print(detail,flush=True)
        try:(here/'QuickDub-Setup.log').write_text(detail,encoding='utf8')
        except OSError:pass
        if '--wizard' in sys.argv:message('Setup stopped.\n\n'+str(exc)[:800],16)
        sys.exit(1)
