"""Cross-check the public comparison against the signed history projection (no writes)."""
import json, math, sys
from pathlib import Path
def verify(m,h):
    assert m['version']==1 and m['limit_pct']==20 and m['book_day']==h['book_day']==h['daily_history'][-1]['date']
    keys=('original','overview_method_v1','overview_four_v1')
    assert set(m['accounts'])==set(keys)
    e=h['daily_history'][-1]['equity']; assert math.isclose(m['legacy_return_pct'],100*(e/h['initial_cash']-1))
    assert m['accounts']['original']['current_equity']==e
    assert len(h['individual_forced']['accounts'])==20
    for k in keys:
        row=m['accounts'][k];assert row['principal']==10_000_000
        book=h if k=='original' else h.get('selective_challengers',{}).get(k)
        if book:
            assert row['positions']==[dict(symbol=a['symbol'],lots=a['signed_lots']) for a in book['positions'] if a['signed_lots']]
            assert row['plans']==[dict(symbol=a['symbol'],target=a['frozen_plan']['target_lots'],due=a['frozen_plan']['execution_date']) for a in book['positions'] if a.get('frozen_plan')]
        elif m['status']=='awaiting_common_close':
            assert row['current_equity']==row['principal'] and not row['positions'] and not row['plans']
        q=row['metrics']
        if m['common_start']:
            assert q['opening_equity']>0 and math.isclose(q['return_pct'],100*(q['ending_equity']/q['opening_equity']-1))
            assert q['max_drawdown_pct']>=0 and q['turnover_x']>=0
        else:assert q is None
    if h['book_day']=='2026-12-11':
        assert round(e,2)==12_483_726.49 and h['frozen_at']=='2026-12-11T17:46:59+08:00'
        assert m['common_start'] is None and m['earliest_execution_day']=='2026-12-15'
        assert len(m['accounts']['original']['plans'])==13 and {o['due'] for o in m['accounts']['original']['plans']}=={'2026-12-14'}
if __name__=='__main__':
    site=Path(sys.argv[1]);read=lambda n:json.loads((site/n).read_bytes())
    verify(read('selective-forward.json'),read('paper-history.json'))
