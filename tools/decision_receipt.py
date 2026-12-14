"""Cross-check what the two screens actually use; not a signal or account writer."""
from allocation_clock import session_next
def coverage(m,h,ov,day,cfg):
    p=m.get('paper_trading') or {}; ids=[x['id'] for x in cfg['assets']];pool=set(cfg['paper_asset_ids'])
    def index(rows,key):return {r.get(key):r for r in rows or []}
    assets=index(m.get('assets'),'id')
    good=[];trades=[];due=session_next(day)
    def leg(b,kind):
        rows=b.get('individual_forced',{}).get('accounts') if kind=='solo' else b.get('positions')
        return index(rows,'asset_id')
    def agrees(a,b):
        if not a or not b or type(a.get('signed_lots')) is not int:return False
        if any(a.get(k)!=b.get(k) for k in ('signed_lots','book_entry_price','stop_price','frozen_plan')):return False
        f=a.get('frozen_plan')
        if not f:return True
        return bool(type(f.get('target_lots')) is int and p.get('freeze_status')=='frozen' and f.get('signal_date')==day and
                    f.get('execution_date')==due and f.get('recorded_at')==p.get('frozen_at') and p.get('frozen_at'))
    for i in ids:
        a=assets.get(i) or {};r=ov.get('rows',{}).get(i) or {};bar=(a.get('daily_candles') or [{}])[-1]
        confirmed=a.get('daily_date')==day and bar.get('date')==day and bar.get('close')==a.get('daily_close') and bool(a.get('daily_close'))
        main=r.get('main') or {}
        if (confirmed and ov.get('snapshot')==m.get('generated_at') and r.get('date')==day and r.get('action')
                and main.get('date')==day and len(main.get('votes',[]))==4):good.append(i)
        solo=leg(p,'solo').get(i) or {}
        if (confirmed and p.get('book_day')==h.get('book_day')==day and solo.get('confirmed_date')==day and
                a.get('risk_levels',{}).get('source_date')==day and agrees(solo,leg(h,'solo').get(i)) and
                (i not in pool or agrees(leg(p,'combo').get(i),leg(h,'combo').get(i)))):trades.append(i)
    return dict(day=day,overview_ready=len(good),opportunity_ready=len(trades),total=len(ids),
                overview_missing=sorted(set(ids)-set(good)),opportunity_missing=sorted(set(ids)-set(trades)))
