"""Audit every published page and resource, independently of the portfolio writer."""
import csv, hashlib, json, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from refresh_control import BASE,PAYLOADS,TZ
from site_health import audit
from tools.decision_receipt import coverage
from tools.publish_research import unpack,research,latest
from tools.verify_three import verify as three
from tools.verify_recovery_release import verify as recovery
from cta_tracker import market_registry,closed_through

def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):return json.loads(p.read_bytes())
class PageRefs(HTMLParser):
    def __init__(self):super().__init__();self.refs=set()
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k in ('src','href') and v and not urlsplit(v).scheme and not v.startswith('//'):
                path=unquote(urlsplit(v).path)
                if path:self.refs.add(path)

def resources(site):
    site=site.resolve();pages={};files={}
    for p in sorted(site.rglob('*')):
        if not p.is_file() or p.name in ('site-audit.json','.nojekyll','artifact.tar'):continue
        name=p.relative_to(site).as_posix();raw=p.read_bytes()
        if not raw:raise ValueError('空文件 '+name)
        files[name]=sha(raw)
        if p.suffix=='.json':json.loads(raw)
        if p.suffix=='.csv':
            if not next(csv.reader(raw.decode('utf-8-sig').splitlines()),[]):raise ValueError(name)
        if p.suffix!='.html':continue
        parser=PageRefs();parser.feed(raw.decode('utf-8-sig'));deps=set()
        for v in parser.refs:
            ref=(p.parent/v).resolve()
            if ref.is_dir():ref=ref/'index.html'
            if not ref.is_relative_to(site) or not ref.is_file():raise ValueError(name+' → '+v)
            deps.add(ref.relative_to(site).as_posix())
        pages[name]=sorted(deps)
    return pages,files

def issue(site):
    cfg=read(ROOT/'config.json');receipt=read(site/'refresh-status.json');d=receipt['expected']
    for n in PAYLOADS:
        if sha((site/n).read_bytes())!=receipt['sha256'][n]:raise ValueError('发布文件与收盘回执不一致：'+n)
    m=read(site/'latest.json');h=read(site/'paper-history.json');v=read(site/'selective-forward.json')
    three(v,h);recovery(site)
    dec=coverage(m,h,read(site/'overview-close.json'),d,cfg)
    a=audit(site,d);mods=a['modules'];now=datetime.now(TZ)
    def add(name,policy,observations,wanted):
        missing=[k for k,x in observations.items() if not wanted(k,x)]
        mods[name]=dict(policy=policy,ready=len(observations)-len(missing),total=len(observations),
                        dates=sorted({str(x)[:10] for x in observations.values() if x}),missing=missing)
    ids=[x['id'] for x in cfg['assets']]
    for name,miss in [('操作总览页面凭据','overview_missing'),('交易机会：研究、实持与冻结单','opportunity_missing')]:
        add(name,'收盘交叉核验',{i:None if i in dec[miss] else d for i in ids},lambda k,x:x==d)
    add('三择优盘与账本核对','权益、持仓、计划一致；未启动不算已成交',
        {k:v['book_day'] for k in v['accounts']},lambda k,x:x==d)
    style=unpack(site/'style-observations.js')['rows'].get(d,[])
    stylekeys=list(json.loads((ROOT/'data/style-curve-seed.json').read_bytes())['assets'])
    rows={x['symbol']:x for x in style}
    add('风格：估值、月差、分位、模型分齐全','可用因子覆盖（样本/分月腿不足保留空白）',
        {k:d if all(isinstance(t:=rows.get(k,{}).get(f),(int,float)) and math.isfinite(t) for f in ('value','spread','rank','votes')) else None for k in stylekeys},lambda k,x:x==d)
    ct=unpack(site/'cta-data.js');cr=research(site/'cta-insights-data.js')
    if ct!=unpack(site/'cta-insights-data.js') or ct['built']!=cr['priceBuilt']:raise ValueError('CTA 行情与分析批次不同')
    reg={x['symbol']:x for x in market_registry()};assets={x['symbol']:x for x in ct['assets']}
    if set(assets)!=set(reg):raise ValueError('CTA 名单不一致')
    foreign={}
    for k,x in reg.items():
        if x['basis']=='主连':continue
        due=closed_through(x,now)
        while due.weekday()>4:due-=timedelta(days=1)
        actual=latest(assets[k]);rr=cr['assets'].get(k,{}).get('rows',{}).get(actual,{})
        foreign[k]={'latest':actual,'expected_weekday':due.isoformat(),'same_model_row':isinstance(rr.get('p'),(int,float))}
    add('海外 CTA','各市场收盘窗口；遇当地假日仅报待核，不补价',{k:x['latest'] for k,x in foreign.items()},
        lambda k,x:bool(x and x==foreign[k]['expected_weekday'] and foreign[k]['same_model_row']))
    from cta_weekly import LME,CFTC
    weekly=cr['weekly']['assets'];reports={}
    for k in [*LME,*CFTC]:
        valid=[x for x in weekly.get(k,[]) if x.get('available_from','9999')<=now.date().isoformat() and
               x.get('url','').startswith('https://') and isinstance(x.get('net'),(int,float)) and x['net']==x['long']-x['short']]
        reports[k]=max((x['date'] for x in valid),default='')
    add('官方基金周报','可用且有官方凭据的最近观测；超过两周提示（非日更）',reports,
        lambda k,x:bool(x and 0<=(now.date()-date.fromisoformat(x)).days<=14))
    for n,field in [('copper-option-close-marks.csv','exit'),('copper-option-disagreements.csv','exit'),('copper-warrant-attribution.csv','平仓日')]:
        with (site/n).open(encoding='utf-8-sig',newline='') as f: dates=[r[field] for r in csv.DictReader(f) if r.get(field)]
        if not dates:raise ValueError('历史研究无观测：'+n)
        add(n,'铜专题：历史样本末日，不是今日信号',{n:max(dates)},lambda k,x:date.fromisoformat(x)<=now.date())
    pages,files=resources(site)
    # Dynamic resources loaded after navigation are checked even without explicit HTML links.
    for n in ('overview-close.json','paper-history-legacy.json','phase-audit.json','selective-forward.json','performance-report.json'):
        if n not in files:raise ValueError('缺少页面动态数据 '+n)
    result=dict(version=1,release=os.environ.get('GITHUB_RUN_ID','local'),checked_at=now.isoformat(timespec='seconds'),expected=d,
                pages=pages,files=files,modules=mods,decision_pages=dec,foreign=foreign,weekly=reports,
                freeze=receipt.get('freeze_status'),next_session=h.get('next_session'),challengers=v['status'],archive=a['month_archive'])
    (site/'site-audit.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
    print(len(pages),'HTML;',len(files),'public files;',len(mods),'module checks;',dec)
    return result

def remote(name):
    with urlopen(Request(BASE+quote(name,safe='/')+'?release-audit='+str(time.time_ns()),headers={'Cache-Control':'no-cache'}),timeout=20) as r:return r.read()
def public():
    run=os.environ.get('GITHUB_RUN_ID')
    for i in range(8):
        try:
            v=json.loads(remote('site-audit.json'))
            if not run or str(v['release'])==run:break
        except (OSError,ValueError,KeyError):pass
        if i<7:time.sleep(5)
    else:raise ValueError('公网未收到该次整站清单')
    def verify_file(kv):
        n,h=kv
        for i in range(3):
            try:
                if sha(remote(n))==h:return
            except OSError:pass
            if i<2:time.sleep(2)
        raise ValueError('公网内容缺失或非该批次：'+n)
    with ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(verify_file,v['files'].items()))
    for k,m in v['modules'].items():
        if m['missing']:print('::warning::'+k+'：'+', '.join(m['missing']))
    print('公网逐文件通过',len(v['files']),'个，覆盖 HTML',len(v['pages']),'个；数据缺项独立列示。')
if __name__=='__main__':
    public() if sys.argv[1]=='public' else issue(Path(sys.argv[1]))
