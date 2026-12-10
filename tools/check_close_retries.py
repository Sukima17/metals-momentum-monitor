"""Independent, read-only alarm for absent GitHub schedule events (Shanghai time)."""
import argparse,json,subprocess,sys
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from refresh_control import trading,CLOSE_SLOTS
TZ=ZoneInfo('Asia/Shanghai')
REPO='Sukima17/metals-momentum-monitor'
def classify(now,runs):
    if not trading(now.date()):return [],[]
    late=[];seen=[]
    for cron in sorted(CLOSE_SLOTS,key=lambda c:tuple(map(int,(c.split()[1],c.split()[0])))):
        minute,hour=map(int,cron.split()[:2]);due=now.replace(hour=hour+8,minute=minute,second=0,microsecond=0)
        if now<due+timedelta(minutes=30):continue
        label=due.strftime('%H:%M')
        candidates=[r for r in runs if r['event']=='schedule' and r['display_title']==f'定时刷新 [{cron}]'
                    and due-timedelta(minutes=1)<=datetime.fromisoformat(r['created_at'])<=now]
        started=any(r['status'] in ('completed','in_progress') and r.get('run_started_at') for r in candidates)
        (seen if started else late).append(label)
    return late,seen
def main():
    p=argparse.ArgumentParser();p.add_argument('--now');a=p.parse_args()
    now=datetime.fromisoformat(a.now).astimezone(TZ) if a.now else datetime.now(TZ)
    if not trading(now.date()):print('非国内交易日');return 0
    url=f'repos/{REPO}/actions/workflows/pages.yml/runs?event=schedule&per_page=100&created='+now.date().isoformat()
    runs=json.loads(subprocess.check_output(['gh','api',url]))['workflow_runs']
    absent,ok=classify(now,runs)
    print(now.isoformat(timespec='minutes'),'超过30分钟仍无启动记录：',','.join(absent) or '无','；已启动：',','.join(ok) or '无')
    return 2 if absent else 0
if __name__=='__main__':sys.exit(main())
