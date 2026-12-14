"""Independent check; optional, bounded repair can dispatch ONLY read-only research."""
import argparse,json,subprocess,sys
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from refresh_control import trading,CLOSE_SLOTS,live_status
TZ=ZoneInfo('Asia/Shanghai')
REPO='Sukima17/metals-momentum-monitor'
def classify(now,runs):
    if not trading(now.date()):return [],[]
    late=[];seen=[]
    for cron in sorted(CLOSE_SLOTS,key=lambda c:tuple(map(int,(c.split()[1],c.split()[0])))):
        minute,hour=map(int,cron.split()[:2]);due=now.replace(hour=hour+8,minute=minute,second=0,microsecond=0)
        if now<due+timedelta(minutes=14 if cron=='6 7 * * 1-5' else 30):continue
        label=due.strftime('%H:%M')
        candidates=[r for r in runs if r['event']=='schedule' and r['display_title']==f'定时刷新 [{cron}]'
                    and due-timedelta(minutes=1)<=datetime.fromisoformat(r['created_at'])<=now]
        started=any(r['status'] in ('completed','in_progress') and r.get('run_started_at') for r in candidates)
        (seen if started else late).append(label)
    return late,seen
def repair_decision(now,doc,runs):
    if not trading(now.date()) or not '15:20'<=now.strftime('%H:%M')<'21:00':return 'outside'
    if not doc:return 'unverified'
    h=doc.get('research') or {}; day=now.date().isoformat()
    if doc.get('expected')==day and h.get('expected')==day and h.get('research_complete') is True:
        gaps=set(h.get('source_gaps') or {})
        if not gaps:return 'fresh'
        if gaps=={'品种总持仓'} and (now.strftime('%H:%M')<'18:23' or doc.get('oi_attempt_day')==day):
            return 'daily-oi-window-or-already-attempted'
    if any(r.get('status')!='completed' for r in runs):return 'running'
    manual=[datetime.fromisoformat(r['created_at']) for r in runs if r['event']=='workflow_dispatch' and r.get('display_title')=='只读研究补刷' and datetime.fromisoformat(r['created_at']).astimezone(TZ).date()==now.date()]
    if len(manual)>=2:return 'limit'
    if manual and now-max(manual)<timedelta(minutes=55):return 'backoff'
    return 'dispatch'

def main():
    p=argparse.ArgumentParser();p.add_argument('--now');p.add_argument('--repair-research',action='store_true');a=p.parse_args()
    if a.now and a.repair_research:p.error('不得用历史时点发起当前任务')
    now=datetime.fromisoformat(a.now).astimezone(TZ) if a.now else datetime.now(TZ)
    if not trading(now.date()):print('非国内交易日');return 0
    url=f'repos/{REPO}/actions/workflows/pages.yml/runs?per_page=100&created='+now.date().isoformat()
    runs=json.loads(subprocess.check_output(['gh','api',url]))['workflow_runs']
    absent,ok=classify(now,runs)
    print(now.isoformat(timespec='minutes'),'超过30分钟仍无启动记录：',','.join(absent) or '无','；已启动：',','.join(ok) or '无')
    if a.repair_research and now.strftime('%H:%M')>='15:20':
        doc=live_status(); action=repair_decision(now,doc,runs);h=doc.get('research') or {}
        print('整站研究核验：',action,'收盘',doc.get('market_day'),'账本',doc.get('book_day'),'研究缺项',h.get('source_gaps'),'独立账本状态',doc.get('missing'))
        if action=='dispatch':
            subprocess.run(['gh','workflow','run','pages.yml','--repo',REPO,'--ref','main','-f','task=research-only'],check=True)
        if action in ('unverified','limit') or (doc.get('book_day')!=now.date().isoformat() and action=='fresh'):return 2
    return 2 if absent else 0
if __name__=='__main__':sys.exit(main())
