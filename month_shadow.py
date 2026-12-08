"""Offline, deterministic month-account replay; no production book or network access."""
import argparse,csv,hashlib,json,math,os,sys
from datetime import date,datetime
from pathlib import Path
from month_data import ASSETS,CFG,HERE,ROOT,TZ,cleanbar,read_archive,retrieve,write_once
from month_route import routes,eligible
from month_signals import Source,Series,raw_atr
from month_books import book,step,freeze,trail,attribution,direction
from allocation_clock import session_next,freeze_timely
import momentum_monitor as m

def makeworld():
    return {k:{side:book(CFG['initial_paper_cash'] if k=='portfolio' else CFG['individual_paper_initial_cash'])
               for side in ('control','model')} for k in ['portfolio',*ASSETS]}
def usable_nav(b,side):
    return b['equity']+(b['jump']+b['extra'] if side=='control' else 0)
def plan(b,root,day,t,route,bars,src,acct,side,spec,reason,caps):
    active=route.get('active');next_route=route.get('plan') or {};dst=next_route.get('to') or active
    p=b['positions'].get(root);planned=b['pending'].get(root)
    if p and p.get('unmapped'):return  # keep frozen intent separate from unverifiable old leg
    if planned and planned.get('stop_exit'):return
    if p:
        atr=raw_atr(p['month'],day,bars,src)
        trail(b,root,bars,atr,2. if acct=='portfolio' else CFG['individual_stop_atr_multiple'])
    if acct!='portfolio' and b['cooldown'].get(root)==day:return
    # When the model is blocked, allow a verifiable risk-reducing exit or same-size transfer only.
    if route.get('exit_only') or (dst and not eligible(dst,day,caps)) or (p and not dst and not eligible(p['month'],day,caps)):
        if planned:b['pending'].pop(root,None)
        if p:freeze(b,root,day,p['month'],0,'内部持有期限：退出；不以主连代成交',stop_exit=True)
        return
    if not dst:return
    if t is None:
        if not p or dst==p['month']:return
        t=p['qty'];reason='只移仓，不改变原方向与手数'
    if t and (not cleanbar(bars.get(dst)) or not raw_atr(dst,day,bars,src)):return
    if not p and not t:
        if planned and not planned.get('stop_exit'):b['pending'].pop(root,None)
        return
    if p and p['qty']==t and p['month']==dst and not planned:return
    if next_route:reason=next_route['reason']+'；'+reason
    freeze(b,root,day,dst,t,reason,raw_atr(dst,day,bars,src),2 if acct=='portfolio' else CFG['individual_stop_atr_multiple'])
def commands(world,day,pools,rt,signals,src,specs,caps,prior_side=None):
    pool=[r for r in ASSETS if ASSETS[r]['id'] in CFG['paper_asset_ids']]
    coverage={}
    for side in ('control','model'):
        packets={r:v[side] for r,v in signals.items() if v.get(side)};b=world['portfolio'][side]
        ok=set(pool)<=packets.keys() and b['valid'] and usable_nav(b,side)>0
        coverage[side]=dict(ready=sum(r in packets for r in pool),required=len(pool),missing=[r for r in pool if r not in packets])
        targets={row['asset']['symbol'][:-1]:row for row in m.build_allocation_targets(
            [packets[r] for r in pool],{},CFG,usable_nav(b,side))} if ok else {}
        for r in pool:
            t=targets.get(r);plan(b,r,day,t['target_lots'] if t else None,rt.get(r,{}),pools.get(r,{}),
                src,'portfolio',side,specs[r],t['reason'] if t else '全候选池/估值未就绪',caps)
        for r in ASSETS:
            b=world[r][side];a=packets.get(r);prev=b['positions'].get(r) or {}
            t=None;why='指标未就绪'
            if a and b['valid'] and usable_nav(b,side)>0:
                d=m.forced_asset_direction(a,direction(prev.get('qty',0)) or (prior_side or {}).get(r,0))
                t=m.forced_asset_lots(a,usable_nav(b,side),d['direction'],CFG)['signed_lots'];why=d['reason']
            plan(b,r,day,t,rt.get(r,{}),pools.get(r,{}),src,r,side,specs[r],why,caps)
    return coverage
def opening_evidence(folder):
    out={}
    if folder:
        for p in sorted(folder.glob('*.csv')):
            for x in csv.DictReader(p.open(encoding='utf-8-sig')):
                key=(x['trade_date'],x['contract'],x['timestamp'])
                for k in ('bid','ask','bid_qty','ask_qty'):x[k]=float(x[k])
                if key in out and out[key]!=x:raise ValueError('Conflicting opening evidence '+str(key))
                out[key]=x
    grouped={}
    for (day,s,stamp),q in out.items():grouped.setdefault(day,{}).setdefault(stamp,{})[s]=q
    if folder:
        for p in sorted(folder.glob('*/*.json')):
            for x in json.loads(p.read_text(encoding='utf8'))['quotes']:
                group=grouped.setdefault(x['trade_date'],{}).setdefault(x['timestamp'],{})
                if x['contract'] in group and group[x['contract']]!=x:raise ValueError('opening evidence conflict')
                group[x['contract']]=x
    return grouped
def run(args):
    cfg=CFG;asof=args.asof;chains,sources=read_archive(args.archive,asof)
    if not chains:raise ValueError('no input')
    caps=json.loads(args.caps.read_text(encoding='utf8')) if args.caps else {}
    rt,events=routes(chains,caps);end=max(chains);pp=[r for r in ASSETS if ASSETS[r]['id'] in cfg['paper_asset_ids']]
    if args.fetch:
        syms={s for d,rs in rt.items() if d>=args.fetch_from for v in rs.values() for s in [v['active'],(v['plan'] or {}).get('to')] if s}
        retrieve([(s,tf,args.vintage) for s in sorted(syms) for tf in ('daily','60')])
    src=Source(args.vintage);quotes=opening_evidence(args.quotes or ROOT/'opening')
    specs={r:dict(a,fee=cfg['commission_per_side_bps']/10000,slip=cfg['slippage_ticks_per_side']) for r,a in ASSETS.items()}
    worlds={mode:makeworld() for mode in ('strict','indicative')}
    series={r:Series() for r in ASSETS};coverage={};issues={};lookup={};seals=[]
    policy=hashlib.sha256(json.dumps([CFG,caps,'shadow-roll-v3-opening-evidence'],sort_keys=True).encode()).hexdigest()[:16]
    vault=ROOT/'frozen'/args.start/policy
    phase=None
    if getattr(args,'phase_sources',None):
        from paper_transition import verified
        phase=verified(args.phase_sources,args.start)
        if phase['status']!='eligible': raise ValueError('封存交接未就绪：'+'；'.join(phase['issues']))
        key=hashlib.sha256(json.dumps(phase,sort_keys=True).encode()).hexdigest()
        root_phase=Path(os.environ.get('PAPER_PHASE_STORE',HERE/'state'/'paper-phases'))/args.start
        receipt=root_phase/'handoff.json'
        if receipt.exists() and json.loads(receipt.read_text(encoding='utf8'))!={'key':key,'policy':policy,'phase':phase}:
            raise ValueError('此切换日已有其他凭据，不得改写承接权益')
        vault=root_phase/key/policy
        # No old position, order or fill is assigned to a new month. Only take verified equity.
        for acct,pair in worlds['strict'].items():
            for side in pair:pair[side]=book(phase['capital'][acct])
        if not (vault/(args.start+'.json')).exists():
            if not args.seal or end!=args.start or not session_next(end) or not freeze_timely(end,session_next(end),datetime.now(TZ),list(ASSETS.values())):
                raise ValueError('不得事后补建交接冻结单；另选可事前封存的共同收盘')
    # Include an entirely missing session; absence cannot magically mark an open position flat.
    day=min(chains)
    while day and day<=end:
        pools=chains.get(day,{});route=rt.get(day,{});signals={}
        seal_file=vault/(day+'.json')
        sealed=seal_file.exists()
        due=session_next(day);now=datetime.now(TZ)
        can_seal=args.seal and not sealed and day==end and day==now.date().isoformat() and due and freeze_timely(day,due,now,list(ASSETS.values()))
        if day>=args.start:
            for mode,world in worlds.items():
                if mode=='strict' and sealed:continue  # historical decisions and fills are immutable
                for pair in world.values():
                    for b in pair.values():step(b,day,pools,specs,quotes.get(day),mode=='strict',mode!='strict' or can_seal,caps,
                        (getattr(args,'carry_marks',None) or {}).get(day))
        for r in ASSETS:
            if r not in route:
                if day>=args.start:issues[r]='无当日完整分月截面；不倒填'
                continue
            row=route[r];s=series[r];sym=s.push(day,r,row,pools[r],src)
            if day<args.start:continue
            dst=(row['plan'] or {}).get('to') or sym;results={};reasons=[]
            if sym and dst and cleanbar(pools[r].get(dst)):
                for mode in ('control','model'):
                    val,why=s.signal(day,r,mode=='model',dst,pools[r],src);results[mode]=val
                    if why:reasons.append(why)
            else:reasons=['当日或目标月日K待核']
            issues[r]='；'.join(dict.fromkeys(reasons)) if reasons else '已确认'
            signals[r]=results
        if day>=args.start:
            coverage['indicative']=commands(worlds['indicative'],day,pools,route,signals,src,specs,caps)
            if sealed:
                saved=json.loads(seal_file.read_text(encoding='utf8'))
                if saved['policy']!=policy or saved['date']!=day:raise ValueError('incompatible forward checkpoint')
                if phase and any('opening_inventory' not in b for pair in saved['world'].values() for b in pair.values()):
                    raise ValueError('opening inventory not reconciled; migrate authenticated boundary before executing')
                worlds['strict']=saved['world'];coverage['strict']=saved['coverage'];seals.append([day,saved['sealed_at']])
            elif can_seal:
                coverage['strict']=commands(worlds['strict'],day,pools,route,signals,src,specs,caps,
                                           phase['previous_side'] if phase and day==args.start else None)
                if (getattr(args,'require_complete',False) or (phase and day==args.start)) and (len(pools)!=len(ASSETS) or any(
                        not signals.get(r,{}).get(s) for r in ASSETS for s in ('model','control'))):
                    raise ValueError('收盘证据不全：保留昨日封存，等待下一次重试')
                stamp=datetime.now(TZ)
                if not freeze_timely(day,due,stamp,list(ASSETS.values())):raise ValueError('freeze window closed during calculation')
                if phase and day==args.start:
                    from carry_handoff import inventory,attach
                    acct_rows=inventory(json.loads((args.phase_sources/'latest.json').read_bytes()),
                        json.loads((args.phase_sources/'paper-history.json').read_bytes()),phase)
                    for acct,pair in worlds['strict'].items():
                        for b in pair.values():attach(b,acct_rows[acct],day,phase['capital'][acct])
                    expected={'key':key,'policy':policy,'phase':phase}
                    write_once(receipt,expected)
                    if json.loads(receipt.read_text(encoding='utf8'))!=expected:raise ValueError('交接并发冲突，停止')
                write_once(seal_file,dict(date=day,due=due,policy=policy,sealed_at=stamp.isoformat(),world=worlds['strict'],coverage=coverage['strict'],source=sources.get(day),**({'phase':phase} if phase else {})))
                saved=json.loads(seal_file.read_text(encoding='utf8'));worlds['strict']=saved['world'];coverage['strict']=saved['coverage']
                seals.append([day,saved['sealed_at']])
            else:coverage['strict']={k:{**v,'note':'无该日事前冻结，不倒补'} for k,v in coverage['indicative'].items()}
            lookup[day]={r:{k:(v['signal'] if v else None) for k,v in vals.items()} for r,vals in signals.items()}
        day=session_next(day)
    results={}
    for mode,world in worlds.items():
        results[mode]={}
        for acct,pair in world.items():
            c,b=pair['control'],pair['model'];result=attribution(c,b)
            # A zero history with no executions is not evidence of zero risk or a validated return.
            no_data=not b['fills'] and not c['fills']
            results[mode][acct]=dict(books=pair,attribution=result if not no_data else None,
                                      status='尚无可核验成交' if no_data else '估值待核' if result is None else '已按该口径记账')
    if phase and (not seals or seals[0][0]!=args.start):raise ValueError('交接起点未封存')
    official_atr={p['month']:raw_atr(p['month'],end,chains.get(end,{}).get(r,{}),src)
                  for pair in worlds['strict'].values() for r,p in pair['model']['positions'].items() if p['month']} if phase else {}
    return dict(asof=end,start=args.start,vintage=args.vintage,**({'phase':phase,'held_month_atr':official_atr} if phase else {}),roots={r:a['name'] for r,a in ASSETS.items()},
        pool=pp,coverage=coverage,issues=issues,routes=events,latest_routes=rt[end],results=results,
        signals=lookup,evidence=sources,source_days=len(chains),coverage_days={r:sum(r in rows for rows in chains.values()) for r in ASSETS},
        open_quote_records=sum(len(group) for slots in quotes.values() for group in slots.values()),seals=seals,policy=policy)
def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True,type=Path);p.add_argument('--asof',required=True)
    p.add_argument('--vintage',required=True);p.add_argument('--start',required=True);p.add_argument('--quotes',type=Path)
    p.add_argument('--caps',type=Path);p.add_argument('--seal',action='store_true');p.add_argument('--fetch',action='store_true');p.add_argument('--fetch-from',default='9999')
    p.add_argument('--require-complete',action='store_true',help='Retry incomplete close inputs before sealing')
    p.add_argument('--phase-sources',type=Path,help='Isolated rebased account preview: immutable boundary snapshot, history and shadow report directory')
    args=p.parse_args()
    if args.fetch and args.vintage!=datetime.now(TZ).date().isoformat():raise ValueError('Cannot backdate a new data download')
    if args.start>args.asof:raise ValueError('invalid window')
    result=run(args);target=(HERE/'state'/'paper-phases'/args.start/'report.json') if args.phase_sources else HERE/'dist'/'month-shadow-data.json'
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8');os.replace(tmp,target)
    print(result['asof'],result['source_days'],result['coverage']['strict'],flush=True)
    for mode,rows in result['results'].items():
        print(mode,[(r,len(a['books']['model']['fills']),len(a['books']['model']['rolls'])) for r,a in rows.items()])
if __name__=='__main__':main()
