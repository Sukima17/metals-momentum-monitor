"""Do not let a partial or stale legacy snapshot masquerade as the official phase."""
import hashlib,json,sys
from pathlib import Path

def read(p):return json.loads(p.read_bytes())
def check(folder,dist=None):
    receipt=read(folder/'active.json');b=read(folder/'public-paper.json');h=read(folder/'history.json')
    assert receipt['status']=='eligible' and receipt['transition_pnl']==receipt['transition_fee']==0
    bound=folder/'boundary'
    assert (bound/'private-legacy.bin').stat().st_size>28
    for name in ('latest.json','paper-history.json','month-shadow-data.json'):
        assert hashlib.sha256((bound/name).read_bytes()).hexdigest()==receipt['sha256'][name]
    assert b['phase']==h['phase']=='delivery_month' and b['phase_date']==receipt['day']
    assert b['updated_at']==h['updated_at'] and b['initial_cash']==receipt['capital']['portfolio']
    assert len(b['positions'])==len(b['scope'])==13
    ids={a['id'] for a in b['scope']};assert ids=={p['asset_id'] for p in b['positions']}
    assert len(b['individual_forced']['accounts'])==20
    for a in b['individual_forced']['accounts']:
        assert a['initial_cash']==receipt['capital'][a['symbol'][:-1]]
    for q in [h['portfolio_book'],*h['individual_books'].values()]:
        fills=q['fills']
        if 'opening_inventory' in q:
            qty={r:x['qty'] for r,x in q['opening_inventory'].items()}
            for f in fills:qty[f['root']]=qty.get(f['root'],0)+f['change']
            assert {r:v for r,v in qty.items() if v}=={r:x['qty'] for r,x in q['positions'].items()}
            for r,x in q['positions'].items():
                if x.get('unmapped'):
                    assert x['month'] is None and x['qty']==q['opening_inventory'][r]['qty']
                    assert all(f['root']!=r for f in fills)
        assert q['curve'][0]['date']==receipt['day'] and q['curve'][0]['equity']==q['initial']
        assert len(set(f['id'] for f in fills))==len(fills)
        assert all(f['contract']!=f['root']+'0' and f['date']>receipt['day'] and f['date']>f['signal'] for f in fills)
    if dist:
        s=read(dist/'latest.json')
        assert s['paper_trading']==b and read(dist/'paper-history.json')==h
        assert set(a['id'] for a in s['assets'])=={a['asset_id'] for a in b['individual_forced']['accounts']}
        assert all(len(a.get('operation_view',{}).get('votes',{}))==4 for a in s['assets'] if a.get('status')!='missing')
if __name__=='__main__':check(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
