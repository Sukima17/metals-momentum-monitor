"""Read a verified close and replay only the pure signals/allocator, never the trading books."""
import os
from pathlib import Path
from overview_reader import read, need


def replay_tickets(market,cfg):
    """Only the original three directional votes; never a target, order, or freeze."""
    from close_packet import for_freeze
    from momentum_monitor import build_allocation_targets
    paper=market['paper_trading']
    if paper.get('phase')!='continuous_main':return {}
    byday={}
    for a in market['assets']:
        d=a.get('daily_date')
        if a['id'] not in cfg['paper_asset_ids'] or not d:continue
        pkt=for_freeze(a,d)
        if (pkt and pkt.get('signal') in ('long','short','watch_long','watch_short','neutral')
            and isinstance(pkt.get('trend_quality',{}).get('risk_adjusted_trend'),(int,float))):
            byday.setdefault(d,[]).append(pkt)
    return {x['asset']['id']:dict(date=d,source='close_replay',votes=x['votes'])
            for d,pkts in byday.items() for x in build_allocation_targets(pkts,{},cfg,cfg.get('paper_initial_capital',10_000_000))}


def verified_tickets(site, market, report, evidence, checkpoints):
    paper=market['paper_trading']
    day=paper['updated_at'][:10]
    if paper.get('phase')=='continuous_main':
        book=read(site/'paper-history.json')
        need(book.get('book_day')==paper.get('book_day')==day and book['positions']==paper['positions'],'主连账与页面不同步')
        tickets={}
        for row in paper['positions']:
            plan=row.get('frozen_plan') or {}
            v=plan.get('votes') or {}
            if plan.get('signal_date')==plan.get('indicator_date')==day and all(type(v.get(k)) is int and v[k] in (-1,0,1) for k in ('method','technical','trend')):
                tickets[row['asset_id']]=dict(date=day,votes=v,source='continuous_main')
        return tickets
    need(paper.get('phase')=='delivery_month' and any(a.get('daily_date')==day for a in market['assets']), '无同日分月阶段账本')
    need(Path(os.environ.get('MONTH_SHADOW_EVIDENCE','.')).resolve()==evidence.resolve(), '分月证据路径不符')
    import month_data as md, month_route as mr, month_signals as ms, momentum_monitor as mm
    need(md.ROOT.resolve()==evidence.resolve(),'分月数据源不符')
    book=read(site/'paper-history.json')
    need(book['updated_at']==paper['updated_at'] and book['positions']==paper['positions'],'账本快照不一致')
    seals=list((checkpoints/paper['phase_date']).glob('*/*/'+day+'.json'))
    need(len(seals)==1,'缺唯一的当日封存')
    ck=read(seals[0]); sealed=ck['world']['portfolio']['model']; public=book['portfolio_book']
    need(ck['sealed_at']==paper['updated_at'] and ck['date']==day and all(sealed[k]==public[k] for k in ('equity','pending','positions','fills')), '封存未与已发布账本对齐')
    scope=[x['symbol'][:-1] for x in paper['scope']]
    need(len(set(scope))==len(scope)==ck['coverage']['model']['ready']==ck['coverage']['model']['required'], '当日候选池未核齐')
    chains,sources=md.read_archive(evidence.parent/'archive',day)
    need(sources[day]==ck['source']==report['evidence'][day],'封存分月行情与研究来源不符')
    routes,_=mr.routes(chains,{}); src=ms.Source(day); packets=[]
    for root in scope:
        series=ms.Series()
        for d,rs in sorted(routes.items()):
            if root in rs:series.push(d,root,rs[root],chains[d][root],src)
        route=routes[day][root]; target=(route['plan'] or {}).get('to') or route['active']
        pkt,why=series.signal(day,root,True,target,chains[day][root],src)
        need(pkt and pkt['daily_date']==day and pkt['signal']==report['signals'][day][root]['model'],why or '正式收盘信号不符')
        packets.append(pkt)
    tickets={}
    for x in mm.build_allocation_targets(packets,{},md.CFG,sealed['equity']):
        a=x['asset']; root=a['symbol'][:-1]; v=x['votes']; order=sealed['pending'].get(root)
        # Stops/forced exits/roll-only plans can legitimately override a directional target.
        if order and order['signal']==day and not order.get('stop_exit') and '只移仓' not in order['reason']:
            need(order['lots']==x['target_lots'] and order['reason'].endswith(x['reason']), '重算目标与同日封存指令不符：'+root)
        need(all(type(v[k]) is int and v[k] in (-1,0,1) for k in ('method','technical','trend')), '正式票缺失')
        tickets[a['id']]=dict(date=day,votes=v)
    need(len(tickets)==len(scope),'组合原票未核齐')
    return tickets
