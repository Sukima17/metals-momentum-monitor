"""Overlay an existing complete Pages artifact. The allowlist must never contain account payloads."""
import hashlib,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from overview_reader import build,read
UI={'index.html','reader.css','overview-ui.js'}
def digest(site):
    return {p.relative_to(site).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in site.rglob('*') if p.is_file() and p.relative_to(site).as_posix() not in UI|{'overview-close.json'}}
def publish(site,evidence=None,report=None,checkpoints=None):
    assert (site/'paper-history.json').is_file() and site.resolve()!=(ROOT/'dist').resolve()
    before=digest(site)
    for name in UI:shutil.copyfile(ROOT/'dist'/name,site/name)
    build(site,evidence or ROOT/'.month-report/evidence',report or ROOT/'.month-report/report.json',ROOT/'state/raw',checkpoints)
    j=read(site/'latest.json');obs=read(site/'overview-close.json')
    assert j['generated_at']==obs['snapshot'] and set(obs['rows'])=={a['id'] for a in j['assets']}
    assert any(r.get('action') and r.get('main') for r in obs['rows'].values()), 'No confirmed research results'
    # Do not claim a successful release with an empty or partly broken panel on the reference snapshot.
    day=j['paper_trading']['updated_at'][:10]
    for a in j['assets']:
        if a['daily_date']!=day or a.get('status')=='missing':continue
        row=obs['rows'][a['id']]
        assert len(row.get('main',{}).get('votes',[]))==4, a['id']+' missing four observer votes'
        if any(x['id']==a['id'] for x in j['paper_trading']['scope']):
            assert row.get('official',{}).get('date')==day, a['id']+' missing sealed original direction'
    assert before==digest(site)
    print(f'Protected {len(before)} non-presentation files byte-for-byte. Snapshot {j["generated_at"]}.')
    for f in ('latest.json','paper-history.json','paper-history-legacy.json','phase-audit.json'):
        if f in before:print(f,before[f])
if __name__=='__main__':publish(Path(sys.argv[1]))
