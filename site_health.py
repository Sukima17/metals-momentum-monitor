"""Read-only per-module release audit. Use source observation dates, not page build time."""
import json,math
from pathlib import Path
from tools.publish_research import unpack,research,latest

def account_modules(receipt,ids,pool):
    labels={'original':'原盘','overview_method_v1':'总览适配盘','overview_four_v1':'四法共识盘','solo':'逐品种'}
    marks=[];plans=[];combos=[]
    for k,name in labels.items():
        group=receipt['groups'][k]
        if k=='solo':
            marks.extend(name+'/'+i for i in group['missing_marks'])
        elif group['marked']!=1:
            marks.append(name);combos.append(name)
        plans.extend(name+'/'+i for i in group['missing'])
    def metric(total,missing):
        return dict(policy='正式账本',ready=total-len(missing),total=total,missing=missing,
                    dates=[receipt['day']] if len(missing)<total else [])
    return {'择优组合＋逐品种账户':metric(len(ids)+3,marks),
            '三择优盘与账本核对':metric(3,combos),
            '下期目标逐项冻结':metric(len(ids)+3*len(pool),plans)}

def audit(site,expected):
    read=lambda n:json.loads((site/n).read_bytes())
    m=read('latest.json'); ov=read('overview-close.json'); perf=read('performance-report.json')
    cfg=json.loads(Path(__file__).with_name('config.json').read_bytes())
    ids=[a['id'] for a in cfg['assets']];pool=cfg['paper_asset_ids'];a={x['id']:x for x in m['assets']}
    rows=ov['rows'];mods={};day=lambda v:str(v or '')[:10]
    def add(name,keys,dates,*,policy='收盘',later=False):
        dates={k:day(dates.get(k)) for k in keys}
        bad=[k for k,v in dates.items() if not v or (v<expected if later else v!=expected)]
        mods[name]=dict(policy=policy,ready=len(keys)-len(bad),total=len(keys),missing=bad,
                        dates=sorted(set(dates.values())-{''}))
    def per(fn):return {i:fn(x) for i,x in a.items()}
    add('确认日K与品种研究',ids,per(lambda x:(x.get('daily_candles') or [{}])[-1].get('date') if x.get('daily_close') and x.get('daily_date')==(x.get('daily_candles') or [{}])[-1].get('date') else None))
    add('操作总览与主连四法',ids,{i:r.get('date') for i,r in rows.items() if r.get('action') and len((r.get('main') or {}).get('votes',[]))==4 and ov['snapshot']==m['generated_at']})
    add('择优规则三票（非成交）',pool,{i:(r.get('official') or r.get('rule_replay') or {}).get('date') for i,r in rows.items()})
    add('风险调整趋势排名',ids,{r['id']:a[r['id']]['daily_date'] for r in m['trend_ranking']['rows'] if r['id'] in a and r.get('status')=='ok'})
    add('日线策略回测',ids,{r['id']:min((day(s.get('sample_end')) for s in r['strategies'] if s.get('frequency')=='daily' and s.get('status')=='ok'),default='') for r in perf['per_asset']})
    add('技术矩阵与止损参考',ids,per(lambda x:(x.get('risk_levels') or {}).get('source_date') if x.get('technical_methods') and (x.get('timeframes',{}).get('day') or {}).get('confirmed') else None))
    sig=m.get('signal_changes') or {}
    add('信号变化扫描',['扫描'],{'扫描':sig.get('updated_at') if isinstance(sig.get('recent_events'),list) else None},policy='最近扫描',later=True)
    from momentum_monitor import valid_daily_oi
    add('品种总持仓',ids,per(lambda x:expected if valid_daily_oi(x.get('position_changes'),expected) else None),policy='来源覆盖')
    add('近月月差',ids,per(lambda x:(x.get('calendar_spread') or {}).get('as_of') if (x.get('calendar_spread') or {}).get('status')=='ok' else None),policy='来源覆盖',later=True)
    add('异动观察·收盘准备',ids,per(lambda x:(x.get('move_watch') or {}).get('setup_date')),policy='来源覆盖')
    breadth=m.get('market_breadth') or {}
    from market_universe import UNIVERSE
    members={m['symbol']:m['quote_time'] for c in (breadth.get('categories') or {}).values() for m in c['members']}
    add('全市场报价',[s for s,*_ in UNIVERSE],members,policy='行情源实际覆盖',later=True)
    add('盘中报价',ids,per(lambda x:x.get('bar_time') if x.get('price') else None),policy='最近行情',later=True)
    c=unpack(site/'cta-data.js');cr=research(site/'cta-insights-data.js')
    dom=[x for x in c['assets'] if x['basis']=='主连'];over=[x for x in c['assets'] if x['basis']!='主连']
    roots=[x['symbol'] for x in cfg['assets']]
    add('国内 CTA',roots,{x['symbol']:expected for x in dom if latest(x)>=expected
        and any(y['date']==expected and isinstance(y.get('net'),(int,float)) and y.get('close',0)>0 for y in x['history'])
        and isinstance(p:=cr['assets'].get(x['symbol'],{}).get('rows',{}).get(expected,{}).get('p'),(int,float)) and math.isfinite(p)
        and c['built']==cr['priceBuilt']})
    o=unpack(site/'style-observations.js');s=unpack(site/'style-model-closes.js');style=o['rows'].get(expected,[])
    symbols=json.loads((Path(__file__).parent/'data/style-curve-seed.json').read_bytes())['assets']
    styleids=[x['id'] for x in cfg['assets'] if x['symbol'] in symbols]
    add('国内风格切换',styleids,{x['id']:expected for x in style if type(x.get('votes')) is int and x.get('close',0)>0 and s.get(expected,{}).get(x['id'],{}).get('close')==x['close']})
    h=read('paper-history.json');ac=h.get('individual_forced',{}).get('accounts',[])
    if expected>='2026-12-15':
        from refresh_control import account_receipt
        mods.update(account_modules(account_receipt(m['paper_trading'],expected,set(pool),set(ids),h),ids,pool))
    else:
        add('择优组合＋逐品种账户',['择优组合',*ids],{'择优组合':h.get('book_day'),**{x['asset_id']:x.get('confirmed_date') for x in ac}},policy='正式账本')
    return dict(expected=expected,snapshot=m['generated_at'],modules=mods,market_quotes=f"{breadth.get('valid',0)}/{breadth.get('universe',0)}",
                foreign={x['symbol']:latest(x) for x in over},month_archive=read('month-shadow-data.json').get('asof'),
                frozen=sum((r.get('official') or {}).get('date')==expected for r in rows.values()),
                style_full=sum(all(isinstance(x.get(k),(int,float)) and math.isfinite(x[k]) for k in ('value','rank','spread','votes')) for x in style),
                research_complete=all(v['ready']==v['total'] for v in mods.values() if v['policy']=='收盘'),
                source_gaps={k:v['missing'] for k,v in mods.items() if v['missing'] and v['policy'] not in ('正式账本','行情源实际覆盖')})
