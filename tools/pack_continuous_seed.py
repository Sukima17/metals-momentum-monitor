"""Pack only the already public market inputs from the reviewed 12/9 close artifact."""
from pathlib import Path
import gzip,hashlib,json,sys,tarfile
def pack(src,dst):
    assert hashlib.sha256(src.read_bytes()).hexdigest()=='4e4ea8bdbde77141468bdfea353a3111ff1bd00fbdf9e8761a9253d0e5b4cc11'
    with tarfile.open(src) as t:
        j=json.load(t.extractfile(next(f for f in t if f.name.removeprefix('./')=='latest.json')))
    assert j['generated_at']=='2026-12-09T20:25:52+08:00' and j['paper_trading']['phase']=='delivery_month'
    dst.write_bytes(gzip.compress(json.dumps({k:j[k] for k in ('generated_at','assets')},ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
if __name__=='__main__':pack(Path(sys.argv[1]),Path(sys.argv[2]))
