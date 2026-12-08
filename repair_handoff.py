"""Prepare a new, local accounting checkpoint from the sealed originals. Never pushes or edits the source."""
import argparse,hashlib,html,json,shutil,tempfile
from datetime import datetime
from pathlib import Path
from carry_handoff import inventory,attach
from month_data import ASSETS,TZ
from paper_transition import verified
from official_paper import project,read,publish
from paper_statement import export
from tools.verify_official import check

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,v):p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
def build(src,out):
    src=src.resolve();out=out.resolve()
    if out.exists() or src in out.parents or out in src.parents:raise ValueError('choose a NEW separate output directory')
    check(src);receipt=read(src/'active.json');boundary=src/'boundary';d=receipt['day']
    if verified(boundary,d)!=receipt:raise ValueError('boundary digest / review mismatch')
    old=read(boundary/'paper-history.json');snap=read(boundary/'latest.json');h=read(src/'history.json')
    seals=list((src/'checkpoints').glob('*/*/*/*.json'))
    if len(seals)!=1:raise ValueError('later seals exist; refusing automatic restatement')
    original=seals[0];s=read(original);stamp=s['sealed_at']
    if (s['date']!=d or h['updated_at']!=stamp or h['transition']!=receipt or s['phase']!=receipt or
            old['position_changes']!=h['position_changes']):raise ValueError('not the pristine funded opening')
    items=inventory(snap,old,receipt);audit=[];now=datetime.now(TZ).isoformat()
    if set(s['world'])!=set(items):raise ValueError('account coverage mismatch')
    for acct,pair in s['world'].items():
        model=pair['model']
        if model!=(h['portfolio_book'] if acct=='portfolio' else h['individual_books'][acct]):raise ValueError('checkpoint/statement mismatch')
        if set(pair)!={'model','control'}:raise ValueError('account variant mismatch')
        for b in pair.values():attach(b,items[acct],d,receipt['capital'][acct])
        for r in ([x['symbol'][:-1] for x in old['scope']] if acct=='portfolio' else [acct]):
            x=items[acct].get(r,{});order=model['pending'].get(r) or {}
            audit.append(dict(account=acct,root=r,name=ASSETS[r]['name'],qty=x.get('qty',0),month=x.get('month'),
               status=('月份待核' if x and not x['month'] else '已核实月' if x else '原账空仓'),mark=x.get('mark'),
               basis=x.get('basis_field'),stop=x.get('stop'),target=order.get('lots'),target_month=order.get('month'),due=order.get('due')))
    correction=dict(recorded_at=now,asof=d,original_sealed_at=stamp,checkpoint_sha256=digest(original),
        source_sha256=receipt['sha256'],entry_count=sum(map(len,items.values())),cash_delta=0,fee=0,slippage=0,fills_added=0)
    s['inventory_correction']=correction
    report=dict(phase=receipt,seals=[[d,stamp]],pool=[x['symbol'][:-1] for x in old['scope']],
                results={'strict':{a:{'books':pair} for a,pair in s['world'].items()}})
    p,new=project(report,snap,old)
    for acct,rows in [('portfolio',p['positions'])]+[(a['symbol'][:-1],[a]) for a in p['individual_forced']['accounts']]:
        if {x['symbol'][:-1]:x['signed_lots'] for x in rows if x['signed_lots']}!={r:x['qty'] for r,x in items[acct].items()}:
            raise ValueError('exposure lost between checkpoint and statement')
    if new['position_changes']!=old['position_changes']:raise ValueError('handoff is not a fill')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp)/'stage';dest=stage/'official';dist=stage/'dist'
        shutil.copytree(src,dest);dist.mkdir()
        put(dest/original.relative_to(src),s);put(dest/'inventory-correction.json',correction)
        put(dest/'public-paper.json',p);put(dest/'history.json',new)
        shutil.copyfile(boundary/'latest.json',dist/'latest.json');publish(stage,dist);check(dest,dist);export(dist,{})
        checked=read(dist/'latest.json')['paper_trading']
        if (checked['daily_history']!=old['daily_history'] or any(
                checked['individual_forced']['accounts'][i]['history']!=x['history'] for i,x in enumerate(old['individual_forced']['accounts']))):
            raise ValueError('historical daily statement changed')
        put(stage/'audit.json',dict(correction=correction,accounts=audit,capital=receipt['capital']))
        e=html.escape
        def lots(q):return '无冻结目标' if q is None else '空仓' if q==0 else ('多' if q>0 else '空')+str(abs(q))+'手'
        def table(rows):
            tr=[]
            for x in rows:
                target=(x['target_month']+' · ' if x['target_month'] else '')+lots(x['target'])
                values=[x['name'],lots(x['qty']),x['status'],str(x['mark'] or '—'),
                        {'daily_settle':'原账结算估值','daily_close':'原账收盘'}.get(x['basis'],'—'),target,x['due'] or '—']
                tr.append('<tr>'+''.join('<td>'+e(v)+'</td>' for v in values)+'</tr>')
            return '<div><table><tr>'+''.join('<th>'+v+'</th>' for v in ['品种','承接持仓','原交割月','承接基准价','口径','原冻结目标（未成交）','应执行交易日'])+'</tr>'+''.join(tr)+'</table></div>'
        doc='<!doctype html><html lang="zh"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>交接修正核对</title><style>body{font:16px/1.6 system-ui;color:#12344d;max-width:1000px;margin:auto;padding:20px}h2{margin-top:26px}div{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}td,th{padding:7px 10px;border-bottom:1px solid #d3e7f6;text-align:left}th{background:#ebf6ff}</style><h1>旧仓交接核对 · 本地审阅</h1>'
        doc+=f'<p>账本日 {d}；修正记录于 {e(now)}。择优组合权益 ¥{receipt["capital"]["portfolio"]:,.2f}。交接盈亏、费用、滑点均为 0；没有新增交易。原账月份没有证据时，不填目标月。</p>'
        doc+='<h2>1,000 万择优组合</h2>'+table([x for x in audit if x['account']=='portfolio'])
        doc+='<h2>20 个逐品种盘（分别核算）</h2>'+table([x for x in audit if x['account']!='portfolio'])
        doc+='<p>切换当日，与原先零仓方案的权益差为 0；区别在于敞口。往后缺分月证据时，按旧口径的估值只列暂估，缺价记待核，不代替正式分月盈亏，不重复开仓。当前不能据此报告下一交易日的实际损益差。</p></html>'
        (stage/'交接核对.html').write_text(doc,encoding='utf8')
        stage.rename(out)
    return correction
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('source',type=Path);a.add_argument('output',type=Path);args=a.parse_args()
    print(json.dumps(build(args.source,args.output),ensure_ascii=False))
