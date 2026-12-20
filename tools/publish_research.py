"""Overlay ONLY the two research pages on the last actually deployed Pages artifact."""
import argparse,hashlib,json,math,shutil,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cta_tracker as ct
ROOT=Path(__file__).resolve().parents[1];DIST=ROOT/'dist'
CTA=('cta.html','cta.js','cta-wave.css','cta-wave.js','cta-data.js','cta-insights-data.js','cta-preview.html','cta-paths.js','cta-map.js','cta-lab.css','cta-pulse-calc.js','cta-pulse.js','cta-pulse.css','cta-reversals.js','cta-reversal-review.html')
STYLE=('style-switching.html','style-board.js','style-observations.js','style-model-closes.js','style-interest.js','style-interest-data.js','style-interest.css','style-tabs.css','style-tabs.js')
def unpack(file):
    text=file.read_text(encoding='utf8');return json.JSONDecoder().raw_decode(text[text.index('{'):])[0]
def research(f):
    text=f.read_text(encoding='utf8').split('window.CTA_RESEARCH',1)[1]
    return json.JSONDecoder().raw_decode(text[text.index('{'):])[0]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)
def latest(a):
    return max((x['date'] for x in a['history'] if isinstance(x.get('net'),(float,int)) and x.get('close',0)>0),default='')
def publish(site,day):
    allowed=set(CTA+(STYLE if day else ()))
    def fixed():return {p.relative_to(site).as_posix():digest(p) for p in site.rglob('*') if p.is_file() and p.relative_to(site).as_posix() not in allowed}
    locked=fixed();before=unpack(site/'cta-data.js')
    if not day:
        # Foreign close only. Keep the domestic history exactly as published.
        shutil.copyfile(site/'cta-data.js',DIST/'cta-data.js')
        weekly=research(site/'cta-insights-data.js')['weekly']
        (ROOT/'data/cta-weekly.json').write_text(json.dumps(weekly,ensure_ascii=False),encoding='utf8')
        old={a['symbol']:a for a in before['assets']}
        out=ct.build()
        out['assets']=[old[a['symbol']] if a['basis']=='主连' else a for a in out['assets']]
        (DIST/'cta-data.js').write_text('window.CTA_SNAPSHOT = '+json.dumps(out,separators=(',',':'),ensure_ascii=False,allow_nan=False)+';\n',encoding='utf8')
        subprocess.run([sys.executable,'cta_preview.py','--offline'],cwd=ROOT,check=True)
    new=unpack(DIST/'cta-data.js'); enriched=research(DIST/'cta-insights-data.js')
    check(new==unpack(DIST/'cta-insights-data.js') and new['built']==enriched['priceBuilt'],'CTA data batches differ')
    assets={a['symbol']:a for a in new['assets']}
    check(set(assets)=={a['symbol'] for a in before['assets']} and len(assets)==33,'CTA universe mismatch')
    for a in before['assets']:
        b=assets[a['symbol']];check(latest(b)>=latest(a),'Refusing older history: '+a['symbol'])
        if not day and a['basis']=='主连':check(a==b,'Overseas job changed domestic data')
    if day:
        from cta_preview import portable_page
        portable_page()
        dom=[a for a in assets.values() if a['basis']=='主连']
        check(len(dom)==20 and all(latest(a)==day and math.isfinite(enriched['assets'][a['symbol']]['rows'][day]['p']) for a in dom),'Incomplete domestic CTA estimates')
        if (site/'style-interest-data.js').is_file():
            shutil.copyfile(site/'style-interest-data.js', DIST/'style-interest-data.js')
        subprocess.run([sys.executable,'style_interest.py'],cwd=ROOT,check=True)
        obs=unpack(DIST/'style-observations.js'); model=unpack(DIST/'style-model-closes.js')
        prior=unpack(site/'style-observations.js')
        check(obs['date']>=prior['date'] and set(prior['rows'])<=set(obs['rows']),'Would rewind style page')
        rows=obs['rows'][day];check(len(rows)==17 and len({r['id'] for r in rows})==17 and all(isinstance(r['votes'],int) and r['close']>0 and model[day][r['id']]['close']==r['close']==next(x['close'] for x in assets[r['symbol']]['history'] if x['date']==day) for r in rows),'Incomplete or inconsistent style observations')
    for n in allowed:shutil.copyfile(DIST/n,site/n)
    check(fixed()==locked,'Files outside research changed')
    for n in ('latest.json','paper-history.json','month-shadow-data.json','refresh-status.json'):print(n,locked[n])
    print('Research overlay:',len(allowed),'allowed files;',len(locked),'other files unchanged')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('site',type=Path);p.add_argument('--day');a=p.parse_args();publish(a.site.resolve(),a.day)
