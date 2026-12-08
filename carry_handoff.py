"""Accounting opening inventory, not an order. Never infer a delivery month from a target."""
from copy import deepcopy
import math,re
from datetime import datetime
from month_data import ASSETS,TZ

def finite(x):return isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x)
def stated_month(row,acct,day,qty,mark,stamp):
    # Only an account position statement INCLUDED in the authenticated boundary is admissible.
    # A chain, quote, current dominant, price coincidence or forward order is not position evidence.
    e=row.get('contract_evidence') or {};s=row.get('contract');root=row['symbol'][:-1]
    if not s or not re.fullmatch(re.escape(root)+r'\d{2}(0[1-9]|1[012])',s):return None
    if (e.get('type'),e.get('account'),e.get('contract'),e.get('date'),e.get('signed_lots'))!=(
            'account_position_statement',acct,s,day,qty):return None
    if not e.get('document_id') or not finite(e.get('raw_mark')) or abs(e['raw_mark']-mark)>=.001:return None
    try:
        t=datetime.fromisoformat(e['recorded_at'])
        if t.tzinfo is None or not t<=datetime.fromisoformat(stamp):return None
    except (TypeError,KeyError,ValueError):return None
    return s

def inventory(snap,old,receipt):
    day=receipt['day'];stamp=receipt['source_time']
    if receipt['status']!='eligible' or old['updated_at']!=stamp or snap['generated_at']!=stamp:raise ValueError('wrong handoff close')
    singles={r['symbol'][:-1]:r for r in old['individual_forced']['accounts']};assets={r['symbol']:r for r in snap['assets']}
    if set(singles)!=set(ASSETS) or len(singles)!=len(old['individual_forced']['accounts']):raise ValueError('missing/duplicate accounts')
    out={}
    for k,rows in [('portfolio',old['positions']),*((r,[a]) for r,a in singles.items())]:
        eq=old['strategies'][0]['equity'] if k=='portfolio' else rows[0]['equity']
        if abs(eq-receipt['capital'][k])>=.01:raise ValueError('opening NAV mismatch '+k)
        out[k]={}
        for x in rows:
            q=x['signed_lots'];r=x['symbol'][:-1];a=assets[x['symbol']]
            if type(q)!=int or (not q and x.get('lots') not in (None,0)):raise ValueError('invalid lots '+r)
            if not q:continue
            if k=='portfolio':
                m=x['current_price'];field='daily_close';entry=x.get('book_entry_price')
                if str(x['bar_time'])[:19]!=day+' 15:00:00':raise ValueError('wrong portfolio mark date')
            else:
                m=x['mark_price'];field='daily_settle';entry=x.get('entry_price');h=x['history'][-1]
                if h['date']!=day or h['mark_price']!=m or h['side']*h['lots']!=q:raise ValueError('individual confirmed mark mismatch')
            if not finite(m) or m<=0 or a['daily_date'][:10]!=day or not finite(a.get(field)) or abs(m-a[field])>=.001:
                raise ValueError('unverified original carrying mark '+k+'/'+r)
            contract=stated_month(x,k,day,q,m,stamp)
            out[k][r]=dict(qty=q,month=contract,mark=m,entry=entry,entry_time=x.get('entry_time'),stop=x.get('stop_price'),
                basis_field=field,carry_date=day,symbol=x['symbol'],source_hash=receipt['sha256']['paper-history.json'])
    return out

def attach(b,items,day,capital):
    # Existing cash and signed inventory form one opening balance sheet. No historical
    # invoices, phantom fills, additional floating PnL or new order dates at inception.
    if (b['last_day']!=day or len(b['curve'])!=1 or b['curve'][0]['date']!=day or
        any(b[k] for k in ('fills','rolls','stops','waits')) or not b['valid'] or
        any(abs(n-capital)>=.01 for n in (b['initial'],b['equity'],b['curve'][0]['equity']))):
        raise ValueError('not a pristine boundary: later activity requires a separate reconciliation')
    positions={r:{'month':x['month'],'qty':x['qty'],'mark':x['mark'],'stop':x['stop'],'unmapped':x['month'] is None} for r,x in items.items()}
    if 'opening_inventory' in b:
        if b['opening_inventory']!=items or b['positions']!=positions:raise ValueError('conflicting handoff')
        return
    if b['positions'] or b['reference_marks']:raise ValueError('existing inventory must not be overwritten')
    b['opening_inventory']=deepcopy(items);b['positions']=positions
    b['reference_marks']={r:x['mark'] for r,x in items.items()}

def close_marks(snap,day):
    # Only a contemporaneous, confirmed close can mark a provisional old-series exposure.
    try:
        stamp=datetime.fromisoformat(snap['generated_at'])
        if stamp.tzinfo is None:return {}
        local=stamp.astimezone(TZ)
        if local.date().isoformat()!=day or not ('15:05'<=local.strftime('%H:%M')<'21:00'):return {}
    except (KeyError,ValueError,TypeError):return {}
    return {r['symbol'][:-1]:{k:r.get(k) for k in ('symbol','daily_close','daily_settle')}|
            {'day':day,'source_time':snap['generated_at']} for r in snap['assets'] if r.get('daily_date','')[:10]==day}
