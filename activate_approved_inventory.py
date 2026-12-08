"""One approved migration, never run on a changed/later book. Persistent writes are committed together by CI."""
import argparse,shutil,tempfile
from datetime import datetime
from pathlib import Path
from allocation_clock import session_next,freeze_timely
from month_data import ASSETS,TZ
from repair_handoff import build,digest
from tools.verify_official import read,check

DAY='2026-12-08'
PARENT='ce5ee2dd185eb50993eb6c24e71adfdb408c93377f0745c45e991266a5c3b43c'
def activate(src,now):
    src=src.resolve();receipt=read(src/'active.json')
    if receipt['day']!=DAY:return  # never apply this authorization to another handoff
    corr=src/'inventory-correction.json'
    if corr.exists():
        if read(corr)['checkpoint_sha256']!=PARENT:raise ValueError('unexpected prior correction')
        check(src);return
    seals=list((src/'checkpoints').glob('*/*/*/*.json'))
    if len(seals)!=1 or digest(seals[0])!=PARENT or not freeze_timely(DAY,session_next(DAY),now,list(ASSETS.values())):
        raise ValueError('approved checkpoint changed or opening passed; reconcile, do not overwrite')
    relative=seals[0].relative_to(src)
    with tempfile.TemporaryDirectory() as t:
        stage=Path(t)/'rebuild';record=build(src,stage);new=stage/'official'
        if (record['entry_count'],record['fills_added'],record['cash_delta'])!=(24,0,0):raise ValueError('unexpected approved totals')
        archive=src/'superseded'/PARENT;archive.mkdir(parents=True,exist_ok=False)
        for f in (relative,Path('history.json'),Path('public-paper.json')):
            shutil.copyfile(src/f,archive/('checkpoint.json' if f==relative else f.name))
            shutil.copyfile(new/f,src/f)
        shutil.copyfile(new/corr.name,corr);check(src)
    print('Activated approved opening inventory: 6 portfolio plus 18 independent positions; no new fills.')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('official',type=Path);a=ap.parse_args()
    activate(a.official,datetime.now(TZ))
