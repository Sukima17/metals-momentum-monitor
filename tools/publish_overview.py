"""Overlay an existing complete Pages artifact. The allowlist must never contain account payloads."""
import hashlib,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from overview_reader import build,read
UI={'index.html','app.js','asset.html','asset.js','reader.css','reader-scroll.js','overview-ui.js'}
def digest(site):
    return {p.relative_to(site).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in site.rglob('*') if p.is_file() and p.relative_to(site).as_posix() not in UI|{'overview-close.json'}}
def publish(site):
    assert (site/'paper-history.json').is_file() and site.resolve()!=(ROOT/'dist').resolve()
    before=digest(site)
    for name in UI:shutil.copyfile(ROOT/'dist'/name,site/name)
    build(site,ROOT/'.month-report/evidence',ROOT/'.month-report/report.json',ROOT/'state/raw')
    j=read(site/'latest.json');obs=read(site/'overview-close.json')
    assert j['generated_at']==obs['snapshot'] and set(obs['rows'])=={a['id'] for a in j['assets']}
    assert any(r.get('action') and r.get('main') for r in obs['rows'].values()), 'No confirmed research results'
    assert before==digest(site)
    print(f'Protected {len(before)} non-presentation files byte-for-byte. Snapshot {j["generated_at"]}.')
    for f in ('latest.json','paper-history.json','paper-history-legacy.json','phase-audit.json'):
        if f in before:print(f,before[f])
if __name__=='__main__':publish(Path(sys.argv[1]))
