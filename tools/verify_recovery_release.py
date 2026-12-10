"""Guard the approved historical record. This check must never run an account."""
import hashlib, json, sys
from decimal import Decimal as D
from pathlib import Path

EXPECTED='4396e0c17023d8133528c227271352a1c15b44b3559a30ff68ec52f2e4b3471a'

def verify(site):
    page=site/'recovery'/'continuous-20261209'
    audit=(page/'audit.json').read_bytes()
    if hashlib.sha256(audit.replace(b'\r\n',b'\n')).hexdigest()!=EXPECTED:
        raise ValueError('approved recovery audit differs')
    doc=json.loads(audit)
    rows=doc['portfolio']; solo=doc['individual']; t=doc['totals']
    assert len(rows)==13 and len({r['plan_id'] for r in rows})==13 and len(solo)==20
    assert sum(bool(r['delta']) for r in rows)==6 and sum(bool(r['delta']) for r in solo)==11
    assert D(t['end_equity'])==D(t['start_equity'])+sum(D(r['net']) for r in rows)==D('12327296.488600005')
    assert all(doc['unverified'][k] is None for k in ('target','fills','equity'))
    assert 'recovery/continuous-20261209/' in (site/'index.html').read_text(encoding='utf8')
    html=(page/'index.html').read_text(encoding='utf8')
    assert 'href="audit.json"' in html and '12,327,296.49' in html

if __name__=='__main__':verify(Path(sys.argv[1]))
