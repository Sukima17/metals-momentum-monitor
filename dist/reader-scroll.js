'use strict';
document.querySelectorAll('button[data-expand]').forEach(b=>{
  const el=document.getElementById(b.dataset.expand);
  b.onclick=()=>{const on=el.classList.toggle('reader-expanded');
    b.textContent=on?'收起全表':'展开全表';b.setAttribute('aria-expanded',String(on)); if(!on)el.scrollTop=0;};
});
function showAccountHistory(data){
  const sel=document.getElementById('rdAccount'),accounts=data.paper_trading?.individual_forced?.accounts||[],rows=data.assets||[];
  if(!sel)return;
  const prev=sel.value;sel.replaceChildren(...rows.map(a=>new Option(a.name,a.id)));
  if(rows.some(a=>a.id===prev))sel.value=prev;
  const curr=()=>{const a=rows.find(a=>a.id===sel.value),acc=accounts.find(x=>x.asset_id===sel.value),h=acc?.history||[];
    const link=document.getElementById('rdAccountLink');link.href=ResearchLinks.url(sel.value).split('#')[0]+'#assetPaperPanel';
    document.getElementById('rdSoloCount').textContent=h.length+' 条确认记录 · 表内上下滑动';
    const fmt=(x,k=0)=>Number.isFinite(x)?x.toLocaleString('zh-CN',{minimumFractionDigits:k,maximumFractionDigits:k}):'—',cash=x=>Number.isFinite(x)?'¥'+fmt(x):'—',pct=x=>Number.isFinite(x)?(x>0?'+':'')+fmt(x,2)+'%':'—';
    const body=document.getElementById('rdHistory');body.replaceChildren();
    for(const v of [...h].reverse()){const tr=body.insertRow(),side=v.side===0?'空仓':[-1,1].includes(v.side)&&Number.isInteger(v.lots)?(v.side>0?'多 ':'空 ')+v.lots+' 手':'待核';
      [v.date,side,fmt(v.mark_price,a?.decimals??2),cash(v.daily_pnl),pct(v.daily_return_pct),cash(v.cumulative_pnl),pct(v.cumulative_return_pct),
       ({initial_open:'初始开仓',daily_mark:'每日盯市',hard_stop_exit:'收盘确认后开盘退出'})[v.event]||v.event||'待核'].forEach((x,i)=>{const td=tr.insertCell();td.textContent=x;if([3,5].includes(i)){const n=i===3?v.daily_pnl:v.cumulative_pnl;if(Number.isFinite(n)&&n!==0)td.className=n>0?'positive':'negative'}});
    }
    if(!h.length){const td=body.insertRow().insertCell();td.colSpan=8;td.textContent='暂无可核验的确认日记录';}
    document.getElementById('homeSoloScroll').scrollTop=0;
  };sel.onchange=curr;curr();
}
