"""Cross-check the public comparison against the signed history projection (no writes)."""
import json, math, sys
from pathlib import Path
def verify_initial(manifest,history):
    pending=manifest.get('registration');initial=manifest.get('initial_period')
    if not pending and not initial:
        assert not history.get('forward_segments',{}).get('boundary',{}).get('initial_period')
        return
    assert not (pending and initial)
    models=('overview_method_v1','overview_four_v1')
    if pending:
        assert manifest['book_day']==pending['signal_day']=='2026-12-14' and manifest['status']=='awaiting_common_close'
        assert pending['trading_day']=='2026-12-15' and not history['frozen_at']
        assert set(pending['accounts'])==set(models)
    else:
        assert history['forward_segments']['boundary']['initial_period']==initial
        assert manifest['common_start']=='2026-12-15' and set(initial)==set(models)
    for model,expected,night_cost in zip(models,({'CU0':-12,'AL0':-51,'ZN0':-54,'LC0':-23,'PT0':-8},
                                                 {'CU0':-16,'AL0':-81,'ZN0':-72}),(5199.816,7404.26)):
        entries=list(pending['accounts'][model].values()) if pending else initial[model]['entries']
        assert len(entries)==len(expected)==len({row['plan_id'] for row in entries})
        assert {row['symbol']:row['target_lots' if pending else 'to_lots'] for row in entries}==expected
        for row in entries:
            assert row['signal_date']=='2026-12-14' and row['execution_date']=='2026-12-15'
            symbol=row['symbol'];ref={'CU0':90910,'AL0':18740,'ZN0':23050}.get(symbol)
            if ref:
                assert row['fill_basis']=='retrospective_open' and row['price']==ref
            else:
                assert row['fill_basis']=='initial_day_open'
                assert row['price']=={'LC0':84940,'PT0':315.80}[symbol]
            assert row['registered_at']>=row['table_at']>row['reference_at'] and 'recorded_at' not in row
        assert math.isclose(sum(row['costs_cny'] for row in entries if row['fill_basis']=='retrospective_open'),night_cost)
        if pending:
            balance=pending['balances'][model]
            assert balance['positions']==expected and len(balance['change_history'])==len(expected)
            assert math.isclose(balance['equity'],10_000_000-sum(r['costs_cny'] for r in entries),rel_tol=0,abs_tol=.001)
            continue
        segment=initial[model];metrics=manifest['accounts'][model]['metrics']
        assert segment['ending_equity']==metrics['opening_equity']
        assert math.isclose(segment['costs'],segment['commission']+segment['slippage'])
        assert math.isclose(segment['pnl'],segment['ending_equity']-10_000_000)
        wallet=history['selective_challengers'][model]
        if wallet['daily_history'][0]['date']=='2026-12-15':
            assert wallet['daily_history'][0]['equity']==segment['ending_equity']
            assert math.isclose(wallet['daily_history'][0]['costs'],segment['costs'])
            assert len([row for row in wallet['position_changes'] if row.get('initial_balance')])==len(expected)
        if history['book_day']=='2026-12-15':
            assert metrics['turnover_x']==metrics['pnl']==metrics['max_drawdown_pct']==0
            assert metrics['first_fill'] is None

def verify(m,h):
    assert m['version']==1 and m['limit_pct']==20 and m['book_day']==h['book_day']==h['daily_history'][-1]['date']
    keys=('original','overview_method_v1','overview_four_v1')
    assert set(m['accounts'])==set(keys)
    e=h['daily_history'][-1]['equity']; assert math.isclose(m['legacy_return_pct'],100*(e/h['initial_cash']-1))
    assert m['accounts']['original']['current_equity']==e
    assert len(h['individual_forced']['accounts'])==20
    verify_initial(m,h)
    for k in keys:
        row=m['accounts'][k];assert row['principal']==10_000_000
        book=h if k=='original' else h.get('selective_challengers',{}).get(k)
        if book:
            assert row['positions']==[dict(symbol=a['symbol'],lots=a['signed_lots']) for a in book['positions'] if a['signed_lots']]
            assert row['plans']==[dict(symbol=a['symbol'],target=a['frozen_plan']['target_lots'],due=a['frozen_plan']['execution_date']) for a in book['positions'] if a.get('frozen_plan')]
        elif m.get('registration'):
            w=m['registration']['balances'][k]
            assert row['as_of']=='2026-12-15' and row['current_equity']==w['equity'] and not row['plans']
            assert {r['symbol']:r['lots'] for r in row['positions']}==w['positions']
            assert m['earliest_execution_day']=='2026-12-16'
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
