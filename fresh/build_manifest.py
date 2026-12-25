import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parent/'MithiOffline'
def checksum(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()
if __name__=='__main__':
    paths=[p for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.whl']
    assert (root/'python.exe') in paths and (root/'model/worker.py') in paths
    (root.parent/'Runtime.json').write_text(json.dumps({p.relative_to(root).as_posix():checksum(p) for p in paths},indent=1),'utf8')
