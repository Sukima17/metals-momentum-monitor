"""Build only the wave research view from an already validated CTA close."""
import argparse
import base64
import gzip
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import json
import shutil
from hashlib import sha256
import sys

from engine import H, K, VERSION, assemble, nearest, np, read, score, serial, sha, snapshot, valid
from hypotheses import VERSION56, outcome, structure_records, train_summary

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cta_preview

UI = {'cta.html', 'cta.js', 'cta-wave.css', 'cta-wave.js'}
OUT = {'cta-wave-history.json', 'cta-wave-data.json', 'cta-preview.html'}
PREVIOUS = {
    'cta.html':'4ac3eceb3ef94f8a637d12765c6172e4865a03c3ff78405756e1e4d3ab900c4c',
    'cta.js':'e4beef91dd3959469464d9d151d5df3d1843e476edaf8eeb6f5e13b406ce777b',
}
def require(ok,msg):
    if not ok:raise ValueError(msg)

def public_closes():
    seed=json.loads(read(ROOT/'data/cta-warmup.json'))
    calendar={k:s.split(',') for k,s in (v.split(' ') for v in read(HERE/'session-days.txt').splitlines())}
    warm={k:list(zip(calendar[k],cl,strict=True)) for k,cl in seed.items()}
    return dict(names=json.loads(read(HERE/'markets.json')),warm=warm)

def scenario_data(markets,research):
    train=[];todo=defaultdict(list);back=[];fib=[];cases={};brief={}
    for k,market in markets.items():
        pool,q,tests,controls=structure_records(k,market,research['assets'][k]['tick'])
        train.extend(pool);fib.extend(controls);cases[k]={};brief[k]={}
        old={(d,h):(int(np.sign(med-p)),int(np.sign(ctrl-p))) for d,end,h,p,a,lo,med,hi,ctrl,*_ in market['test']}
        for _,d,end,h,j,s,actual,seq,sc,*_ in tests:
            back.append([k,d,end,h,j,s,actual,*old[d,h],seq,sc])
        for row in q:todo[int(row[1][:4])].append(row)
    training=[]
    for year,requests in sorted(todo.items()):
        past=[r for r in train if r[2]<str(year)]
        require(len(past)>=K,'Insufficient completed prior-year events')
        bank=np.array([r[3] for r in past])
        training.append([year,len(past),max(r[2] for r in past)])
        for k,d,z,f in requests:
            peers=[past[i] for i in nearest(bank,np.array(f),len(f))]
            z['analog'],z['duration']=train_summary(peers,z)
            z['coverage']=len({p[0] for p in peers})
            cases[k][d]=z
            brief[k][d]=[z['top'],max(a for a,b in zip(z['sc'],z['active']) if b),z['c'],z['level']]
    return cases,brief,dict(test=back,fib=fib,train=training,marks=[])

def roll(log,series,daily,cases,at):
    """One prediction per observed market close. Never backfill skipped forecast dates."""
    saved=[];marks=[];levels=[];revisions=[]
    require(log['version']==[VERSION,VERSION56],'New parameters require a distinct forward archive')
    for k,(day,q,_) in daily.items():
        rec=log['markets'].setdefault(k,dict(prices={},calls={},results={}))
        prices=rec['prices'];latest=max(prices,default='')
        require(day>=latest,'Refusing to rewind '+k)
        for d,v in series[k]:
            if d<min(prices,default=day):continue
            if d<=latest:
                if prices.get(d)!=v:revisions.append([k,d,prices.get(d),v])
            else:prices[d]=v
        if day not in rec['calls']:
            z=cases[k].get(day)
            record=None if z is None else {j:z[j] for j in ('c','pr','active','sc','top','o','e')}
            rec['calls'][day]=dict(at=at,p=q['p'],b=q['b'],t=q['t'],structure=record)
        closes=sorted(prices.items());pos={d:i for i,(d,v) in enumerate(closes)}
        for d,item in rec['calls'].items():
            require(item['p']==prices[d], 'Forward start quote mismatch')
            saved.append([k,d,item['at'],d==closes[0][0],item['p'],*item['b'],*[z[1] for z in item['t']]])
            for h in H:
                key=d+'-'+str(h)
                if key not in rec['results']:
                    fut=closes[pos[d]+1:pos[d]+h+1]
                    if not valid(fut,d,h):continue
                    cond=item['structure']
                    result=None if not cond else [outcome(j,cond,[v for _,v in fut]) for j in range(4)]
                    rec['results'][key]=[score(item,fut,h),result]
                path,ev=rec['results'][key]
                marks.append([k,d,*path])
                if ev:levels.append([k,d,path[0],h,ev])
    return dict(saved=saved,marks=marks,differences=revisions),levels

def encode(v):
    return base64.b64encode(gzip.compress(serial(v).encode(),compresslevel=6,mtime=0)).decode('ascii')

def render(site,initial=False,overlay=False):
    def locked():
        return {p.relative_to(site).as_posix():sha(p) for p in site.rglob('*')
                if p.is_file() and p.relative_to(site).as_posix() not in UI|OUT}
    fixed=locked()
    dist=ROOT/'dist'
    if overlay:
        def code(path):return sha256(read(path).encode('utf8')).hexdigest()
        for name in UI:
            if name in PREVIOUS or (site/name).exists():
                require(code(site/name) in {PREVIOUS.get(name),code(dist/name)},'Unexpected CTA UI changes in '+name)
        for name in ('cta-pulse-calc.js','cta-reversals.js'):
            require(code(site/name)==code(dist/name),'Alert change in '+name)
        for name in UI:shutil.copyfile(dist/name,site/name)
    raw,research=snapshot(site/'cta-insights-data.js')
    price_file=read(site/'cta-data.js')
    require(raw==json.JSONDecoder().raw_decode(price_file[price_file.index('{'):])[0],'Mismatched CTA batch')
    file=site/'cta-wave-history.json'
    if file.exists():
        log=json.loads(read(file))
        require(set(log['markets'])=={a['symbol'] for a in raw['assets']},'Forward market set changed')
    else:
        require(initial,'No previous wave ledger; refusing silent reset')
        log=dict(markets={},archive={},version=[VERSION,VERSION56])
    markets,brief,series,daily,audits,_,tests,_=assemble(raw,research,public_closes(),log['archive'])
    for a in raw['assets']:
        log['archive'].setdefault(a['symbol'],{}).update({x['date']:x['close'] for x in a['history']})
    cases,summaries,report=scenario_data(markets,research)
    at=datetime.now(timezone.utc).isoformat(timespec='seconds')
    forward,report['marks']=roll(log,series,daily,cases,at)
    data={'index':encode(dict(built=raw['built'],markets=brief,train=audits,k=K,version=VERSION)),
          'brief56':encode(summaries),'audit':encode(dict(test=tests,**forward)),'back56':encode(report)}
    for k,x in markets.items():
        require(len(x['rows'])==len(brief[k]['rows']), 'Incomplete history')
        require(max(x['rows'])==daily[k][0], 'Stale market '+k)
        data[k]=encode(x);data['p5-'+k]=encode(cases[k])
    blob=serial(dict(built=raw['built'],payload=data))
    file.write_text(serial(log),'utf8')
    (site/'cta-wave-data.json').write_text(blob,'utf8')
    before=cta_preview.DIST
    try:
        cta_preview.DIST=site
        cta_preview.portable_page()
    finally:
        cta_preview.DIST=before
    portable=site/'cta-preview.html'
    text=read(portable)
    require(text.count('</main>')==1 and 'const WaveDesk=' in text,'Unexpected CTA template')
    portable.write_text(text.replace('</main>','</main><script id="cta-wave-pack" type="application/json">'+blob+'</script>'),'utf8')
    require(locked()==fixed,'Unexpected change outside CTA wave view')
    print('Verified',len(fixed),'protected files.',raw['built'],len(daily),'markets,',len(forward['saved']),'forecasts,',len(report['marks']),'settled horizons.')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('site',type=Path)
    ap.add_argument('--overlay',action='store_true')
    ap.add_argument('--initial',action='store_true')
    a=ap.parse_args()
    render(a.site.resolve(),a.initial,a.overlay)
