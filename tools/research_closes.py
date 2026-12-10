"""Build research data in a disposable checkout. No scan, portfolio, fill or order writer."""
import argparse, json, sys, math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import momentum_monitor as m
import cta_tracker as ct
from style_dashboard import read_script, build as style_build
from style_model_closes import build as style_models
from close_packet import for_freeze

def prepare(day):
    now=datetime.now(ct.SHANGHAI);cfg=m.load_config()
    dom=[a for a in cfg['assets'] if a['provider']=='sina']
    # Enable close-only technical input calculation for all research instruments; never call a paper engine.
    local={**cfg,'paper_asset_ids':[a['id'] for a in dom]}
    with ThreadPoolExecutor(6) as ex: rows=list(ex.map(lambda a:m.analyze_asset(a,local,now),dom))
    bad=[(a['symbol'],a.get('daily_date'),a.get('error')) for a in rows if a.get('daily_date')!=day]
    if bad:raise ValueError(f'Daily close unavailable: {bad}')
    source={'generated_at':now.isoformat(timespec='seconds'),'assets':rows}
    m.atomic_json(m.STATE_DIR/'research-inputs.json',source)
    # Do not save this close replay to latest.json or the trading cache.
    return source

def run(day):
    source=prepare(day);snapshot=ct.build()
    domestic=[a for a in snapshot['assets'] if a['basis']=='主连']
    assert len(domestic)==20 and all(a['last']==day and a['history'][-1]['net'] is not None for a in domestic)
    styles=style_build()
    models=style_models(latest=source,styles=styles)
    for asset in source['assets']:
        point=models.get(day,{}).get(asset['id'])
        if point and for_freeze(asset,day):
            point['source']='按15:00截止数据事后复算（仅研究，非事前冻结单）'
    from style_model_closes import OUTPUT, PREFIX, CACHE
    m.atomic_json(CACHE,models)
    OUTPUT.write_text(PREFIX+json.dumps(models,ensure_ascii=False,separators=(',',':'),allow_nan=False)+';\n',encoding='utf8')
    rows=styles['rows'][day]
    assert len(rows)==17 and all(math.isfinite(r['close']) and type(r['votes']) is int and r['id'] in models[day] for r in rows)
    print(f'{day} domestic CTA {len(domestic)}, style {len(rows)}, research close models {len(models[day])}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('day');run(p.parse_args().day)
