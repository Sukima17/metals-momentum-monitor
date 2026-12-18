"""Patch only confirmed same-day OI in the verified published site. No paper engine."""
import hashlib,json,os,sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import momentum_monitor as m
from refresh_control import PAYLOADS,TZ
from refresh_cadence import oi_day,oi_slot
from site_health import audit
from tools.interest_close import collect,observed
def apply_sample(a,rec):
    d=a['daily_date']
    if not m.valid_daily_oi(rec,d):raise ValueError('未确认的持仓数据')
    old=a.get('position_changes') or {}
    a['position_changes']=dict(rec)
    a['last_confirmed_oi_day']=d
    if 'continuous_proxy' in old:a['position_changes']['continuous_proxy']=old['continuous_proxy']
    a['capital_bucket']=m.capital_bucket(a['returns']['month'],rec['week'])
    diag=a['trend_diagnostics']
    diag.update(m.oi_diagnostic(diag['pband'],[b['date'] for b in a['daily_candles'][-6:]],rec))
    for row in a['technical_methods']['volume_position']:
        if row['name']==diag['positioning']['name']:row.update(diag['positioning'])
        if row['name']=='OI 5日变化':
            w=rec['week'];mode='加权合约' if rec['mode']=='weighted_contract' else '全合约汇总'
            row.update(value=f'{w:+.2f}%',signal='long' if w>.15 else 'short' if w<-.15 else 'neutral',
                       note=mode+' · '+d+' 已核实')
    a['operation_view']=m.build_operation_research_view(a)

def reuse_for_style(site,day,verified):
    from style_interest import read_script,save,dump,monthly_close
    from momentum_monitor import EASTMONEY_WEIGHTED_CODES
    path=site/'style-interest-data.js'
    if not path.is_file() or not (site/'style-observations.js').is_file():return
    if read_script(site/'style-observations.js')['date']!=day:return
    data=read_script(path)
    changed=False
    for symbol,rec in verified.items():
        item=data['assets'].get(symbol)
        if not item or item.get('code')!=EASTMONEY_WEIGHTED_CODES.get(symbol):continue
        rows=dict(item['rows'])
        if day in rows or len(rows)!=len(item['rows']):continue
        if rec['mode']=='aggregate_all_contracts':
            if monthly_close(rec,symbol,day)!=rec['total_hold']:continue
            item['monthlyDays']=sorted(set(item.get('monthlyDays',[]))|{day})[-800:]
        rows[day]=rec['total_hold']
        item.update(rows=sorted(rows.items())[-800:],retrieved=rec['observed_at'])
        changed=True
    if changed:save(path,'window.styleOpenInterest='+dump(data)+';\n')

def update(site,now):
    early=os.environ.get('EARLY_OI')=='1'
    day=now.date().isoformat() if early else oi_day(now)
    r=site/'refresh-status.json';doc=json.loads(r.read_bytes());f=site/'latest.json'
    if not day or doc['expected']!=day:raise ValueError('非同一交易日持仓时段')
    for n in PAYLOADS:
        if hashlib.sha256((site/n).read_bytes()).hexdigest()!=doc['sha256'][n]:raise ValueError('已发布回执不匹配 '+n)
    m.LATEST_PATH=f
    data=json.loads(f.read_bytes());n=0;failed=[]
    if os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('DAILY_OI_CLAIM')!=day:
        raise ValueError('无同日持仓更新授权')
    if early:
        from tools.early_oi import samples as verified,can_overlay,slot
        if not can_overlay(now,doc):raise ValueError('收盘或账户回执不完整，拒绝早批')
        samples=verified(data['assets'],day,now)
    else:
        samples=collect(site,data['assets'],day,archive=observed(day,now))
    added={}
    for a in data['assets']:
        if a.get('daily_date')!=day:failed.append(a['symbol']);continue
        if m.valid_daily_oi(a.get('position_changes'),day):continue
        rec=samples.get(a['symbol'])
        if not early and not rec:rec=m.daily_position_sample(a,day,now)
        if not m.valid_daily_oi(rec,day):failed.append(a['symbol']);continue
        apply_sample(a,rec);n+=1
        added[a['symbol']]=rec
        if a['symbol'] in samples:
            cache=m.STATE_DIR/'raw'/'daily-oi'/day
            cache.mkdir(parents=True,exist_ok=True)
            m.atomic_json(cache/(a['symbol']+'.json'),rec)
    if early:
        if not n:raise ValueError('早批无可核实新增数据，不发布')
        reuse_for_style(site,day,added)
    if n:
        for k in data['capital_flow_summary']:data['capital_flow_summary'][k]=[a['id'] for a in data['assets'] if a.get('capital_bucket')==k]
        m.atomic_json(f,data)
    doc.update(run=os.environ['GITHUB_RUN_ID'],intent='oi-only',oi_attempt_day=day,
               oi_attempt_slot='early-'+slot(now) if early else oi_slot(now),research=audit(site,day))
    doc['sha256']['latest.json']=hashlib.sha256(f.read_bytes()).hexdigest()
    m.atomic_json(r,doc)
    print('新增确认',n,'仍缺',failed,'未运行行情、策略或账本')
if __name__=='__main__':update(Path(sys.argv[1]),datetime.now(TZ))
