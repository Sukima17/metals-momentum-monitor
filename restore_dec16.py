"""One authorized, append-only reconciliation of the two challenger wallets.
The original 16 Dec vault and all of its actual next-session orders stay intact.
"""
import math
import tempfile
from datetime import datetime
from pathlib import Path

import continuous_official as c
import dual_forward as dual
from refresh_control import account_receipt

DAY='2026-12-16'
PREV='2026-12-15'
NEXT='2026-12-17'
ORIGINAL='e555782eda3e28228b9b8bab7a14f7bfdb2a8a353f368559d1fab0d2544f852a'
HISTORY='ea4b821f6aef00a050b3e5a4611d79878ebabb9834be5ae28a171311ce02bfb5'
PARENT='305523d21fdb8286aa19966a77f413d1e979a9412cf04b251245f8ff9c254cc7'
PRICES='be912acd0b63f6db1cedeb137430eca65e9eaf3862dd3f09023b953400fd0faf'
EXPECTED={
    dual.HOME:(9905517.5816,9667163.4956,{'CU0':(-12,-9),'AL0':(-51,-64),'ZN0':(-54,-40),'LC0':(-23,-54),'PT0':(-8,-5)}),
    dual.FOUR:(9931070.74,9861070.66,{'AL0':(-81,-80),'ZN0':(-72,-71)}),
}
check=c.check


def replay(family,port,parent,assets,stamp,tmp,cfg):
    check(family['day']==PREV and parent['day']==PREV and parent['state_sha']==PARENT and
          parent['frozen_at']=='2026-12-15T17:06:19+08:00','未找到批准的 15 日原冻结批次')
    check(c.mark_prices(assets)==PRICES and c.validate_bars({'assets':assets},DAY,cfg,False),'16 日估值不一致')
    pool={a['symbol'] for a in cfg['assets'] if a['id'] in cfg['paper_asset_ids']}
    books={};pubs={}
    for k,(start,end,changes) in EXPECTED.items():
        prior=family['books'][k]
        check(c.same(prior['equity'],start) and set(prior['pending_targets'])==pool and len(pool)==13,
              '冻结目标缺失或起点不一致')
        b,pub=dual.apply_child(c.m,k,prior,assets,datetime.fromisoformat(stamp),
            dict(cfg,_continuous_official=True,_no_new_targets=True),tmp,DAY,parent,None)
        fills=[e for e in b['change_history'] if e['execution_date']==DAY]
        check(len(fills)==len(changes) and {e['symbol']:(e['from_lots'],e['to_lots']) for e in fills}==changes
              and len({e['plan_id'] for e in fills})==len(changes)
              and math.isclose(b['equity'],end,rel_tol=0,abs_tol=.0001)
              and pub['daily_history'][-1]['date']==DAY and not b['pending_targets'] and not pub['frozen_at']
              and all(not r.get('frozen_plan') for r in pub['positions']),'逐笔、权益或无单校验失败')
        for row in pub['positions']:
            row.update(trial_target_lots=None,trial_margin_pct=None,trial_reason='恢复盯市，未冻结下期指令')
        books[k]=b;pubs[k]=pub
    stats=dual.summary(family['boundary'],port,books,DAY,family['stats'],cfg)
    return dict(day=DAY,books=books,boundary=family['boundary'],stats=stats),pubs


def verify(paper,hist,cfg):
    rec=account_receipt(paper,DAY,set(cfg['paper_asset_ids']),{a['id'] for a in cfg['assets']},hist)
    check((rec['marked'],rec['frozen'],rec['targets'])==(23,33,59) and
          all(rec['groups'][k]['frozen']==0 for k in EXPECTED),'非批准的 23 账户 / 33 项目标组合')
    for key,(_,end,changes) in EXPECTED.items():
        b=hist['selective_challengers'][key]
        check(b==paper['selective_challengers'][key] and c.same(b['equity'],end)
              and len([e for e in b['position_changes'] if e['execution_date']==DAY])==len(changes)
              and not b['frozen_at'] and all(not p.get('frozen_plan') for p in b['positions']),'新盘核对失败')
    print('Verified 23/23 marks, 7 fills from Dec 15; 33 original/solo targets, no child orders for Dec 17.')


def recover(root,site):
    cfg=c.read(c.ROOT/'config.json')
    head=c.validate_head(root)
    check(head['day']==DAY and head['stage']=='frozen','错误的恢复日期或封存状态')
    paper=c.read(root/'paper.json');hist=c.read(root/'history.json')
    if head.get('revision_of')==ORIGINAL:
        verify(paper,hist,cfg)
        return
    check(head['state_sha']==ORIGINAL and head['previous_state_sha']==PARENT and
          head['history_sha']==HISTORY and head['valuation_sha']==PRICES
          and head['frozen_at']=='2026-12-16T17:13:57+08:00','原始账本与批准批次不匹配')
    check(all(o.get('challengers_pending')=="'execution_date'" and not o.get('selective_challengers')
              for o in (paper,hist)),'本次更正只处理指定断点')
    assets=[dict(a,price=a['daily_close'],bar_time=DAY+' 15:00:00') for a in c.read(site/'latest.json')['assets']]
    before=c.day_state(root,PREV)
    parent=c.read(before)
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        c.vault('open',before.with_suffix('.bin'),tmp/'prior.json',parent['stamp'])
        c.vault('open',c.day_state(root,DAY).with_suffix('.bin'),tmp/'state.json',head['stamp'])
        family=c.read(tmp/'prior.json')['selective_challengers_v1']
        state=c.read(tmp/'state.json')
        port,_=c.schema(state,cfg)
        restored,pubs=replay(family,port,parent,assets,head['stamp'],tmp,cfg)
        state['selective_challengers_v1']=restored
        c.check_orders(state,cfg,DAY,NEXT)
        c.authorize(head,*c.schema(state,cfg),NEXT,cfg)
        for obj in (paper,hist):
            del obj['challengers_pending']
            obj.update(selective_challengers=pubs,forward_segments=restored['stats'])
        verify(paper,hist,cfg)
        check(c.economics(hist)==c.economics(c.read(root/'history.json')),'原盘或逐品种盘发生变化')
        out=root/'corrections'/(DAY+'.bin')
        out.parent.mkdir(exist_ok=True)
        check(not out.exists(),'禁止重复更正')
        c.unique_file(tmp/'merged.json',state)
        c.vault('seal',tmp/'merged.json',out,head['stamp'])
        c.vault('open',out,tmp/'roundtrip.json',head['stamp'])
        check(c.read(tmp/'roundtrip.json')==state,'更正后校验不一致')
    c.m.atomic_json(root/'paper.json',paper)
    c.m.atomic_json(root/'history.json',hist)
    receipt=dict(head,revision_of=ORIGINAL,reason='restore_verified_children_no_freeze',
                 corrected_at=datetime.now(c.TZ).isoformat(timespec='seconds'),
                 state_sha=c.sha(out),history_sha=c.sha(root/'history.json'),paper_sha=c.sha(root/'paper.json'))
    c.unique_file(out.with_suffix('.json'),receipt)
    c.m.atomic_json(root/'head.json',receipt)
    c.validate_head(root)


if __name__=='__main__':
    import sys
    data,site=map(Path,sys.argv[1:])
    recover(data/'continuous',site)
    # Re-entry is a validation only; the second call must keep the same checkpoint.
    seal=c.sha(data/'continuous/head.json')
    recover(data/'continuous',site)
    check(seal==c.sha(data/'continuous/head.json'),'更正不幂等')
    c.refresh(data,site,datetime.now(c.TZ),read_only=True)
