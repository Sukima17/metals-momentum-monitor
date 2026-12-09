/* Presentation only: neither research verdict nor observation writes to the official book. */
const OperationReview=(()=>{
  const $=s=>document.querySelector(s), esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let mode=new URLSearchParams(location.search).get('view')?.toUpperCase()==='C'?'C':'A', market,stamp=null,reading=null,serial=0;
  const lots=n=>Number.isInteger(n)?n===0?'0 手（空仓）':(n>0?'多 ':'空 ')+Math.abs(n)+' 手':'待核';
  const dir=s=>s===1?'做多':s===-1?'做空':s===0?'观望':'待核';
  const cell=(k,v,t)=>'<div class="rd-cell"><span>'+esc(k)+'</span><b>'+esc(v)+'</b>'+(t?'<small>'+esc(t)+'</small>':'')+'</div>';
  function row(a,r,lane,opened){
    const p=market.paper_trading?.positions?.find(x=>x.asset_id===a.id),scope=market.paper_trading?.scope,inside=Array.isArray(scope)?scope.some(x=>x.id===a.id):null;
    const q=p?.signed_lots,hold=inside===false?'池外':!Number.isInteger(q)?'待核':q===0?'空仓':q>0?'持多':'持空',f=p?.frozen_plan;
    const action=r.action||'待核',w=a.move_watch||{},v=a.operation_view||{},ob=r[lane],same=['daily_four_factor','four_factor_fib_atr'].includes(r.key);
    const reason=ob?ob.reasons.join('；'):lane==='month'?r.month_error||r.error||'缺同日分月数据':r.error||'缺同日研究数据';
    const box='<div class="rd-fixed" data-fixed="'+esc(a.id)+'"><span>固定多周期趋势 <i>仅观察</i></span><b>'+(ob?esc((ob.side===1?'偏多':ob.side===-1?'偏空':'观望')+' '+(ob.score>0?'+':'')+ob.score.toFixed(1)+' · 适配'+(ob.passed?'通过':'未过')):'待核')+'</b><small>'+esc(reason)+'</small></div>';
    const compare=mode==='C'?'<div class="rd-comp"><span>研究方法：<b>'+esc(r.method||(r.action?'无合格方法':'待核'))+'</b></span><span>组合实持：<b>'+esc(inside===false?'池外':lots(q))+'</b>'+esc(q?' · '+(p?.contract||'月份待核'):'')+'</span><span>下期冻结：<b>'+esc(inside===false?'不适用':!p?'账本待核':!Number.isInteger(f?.target_lots)?'未冻结':lots(f.target_lots))+'</b>'+esc(f?.execution_date?' · '+f.execution_date:'')+'</span></div>':'';
    const context=[['异动观察','蓄势：'+(w.setup?.state||'待核')+' / 当日：'+(w.move?.state||'待核')],['PPO 动能',v.risk_checks?.momentum?.label],['资金结构',v.capital_reference],['近月月差',v.calendar_reference]];
    const hd='<div class="rd-head"><a href="'+esc(ResearchLinks.url(a.id))+'">'+esc(a.name)+'</a><small>'+esc(a.symbol)+'</small><b class="rd-verdict '+(action.includes('多')?'up':action.includes('空')?'down':'')+'">'+esc(action)+'</b><span class="rd-hold">择优组合：'+esc(hold)+(p?.carry_unmapped?' · 月份待核':'')+'</span></div>';
    const cells=cell('适配方法',r.method?dir(r.side):r.action?'无合格方法':'待核',r.method||'不以其他框替代')+cell('四因子触发',r.factor||'待核',same?'同源 · 不重复确认':r.lc!=null?'多 '+r.lc+'/4 · 空 '+r.sc+'/4':'')+cell('风险趋势',r.quality||'待核',r.key==='tsmom_ensemble'?'部分同源':'')+cell('波动仓位',r.vol||'待核','');
    const c=a.strategy_selection?.candidates?.find(x=>x.key===r.key),fit=c?'适配记录：'+c.trades+' 笔，Sharpe '+Number(c.sharpe).toFixed(2)+'，扣费收益 '+Number(c.net_return_pct).toFixed(2)+'%。':'';
    return '<article class="rd-row" data-asset="'+esc(a.id)+'"><div class="rd-line">'+hd+'<div class="rd-cells">'+cells+'</div>'+box+'</div>'+compare+'<div class="rd-strip">'+context.map(([k,t])=>'<span><b>'+k+'</b>'+esc(t||'待核')+'</span>').join('')+'</div><details class="rd-more"'+(opened?' open':'')+'><summary>判断依据</summary><p><b>'+esc(action)+'：</b>'+esc(r.reason||r.error||'等待同日研究数据')+'。研究结论不是订单。</p><p>'+esc(fit)+' 当日原方法排名首选：'+esc(a.strategy_selection?.selected?.name||'无')+'；研究排除20日风险调整趋势后：'+esc(r.method||'—')+'。Q = '+esc(Number.isFinite(r.q)?r.q.toFixed(2):'—')+'。'+esc(a.volatility_control?.note||'')+'</p><p>观察源：'+(lane==='main'?'主连（可能含换月价差）':'分月衔接')+'；只观察，不参与投票、调仓或交易。 <a href="'+esc(ResearchLinks.url(a.id))+'">品种研究 →</a></p></details></article>';
  }
  function draw(){
    const all=market.assets||[],opts=$('#rdAsset'),saved=opts.value;
    const optionHTML='<option value="">全部品种</option>'+all.map(a=>'<option value="'+esc(a.id)+'">'+esc(a.name)+'</option>').join('');
    if(opts.innerHTML!==optionHTML){opts.innerHTML=optionHTML;opts.value=saved}
    const open=new Set([...document.querySelectorAll('.rd-row:has(details[open])')].map(x=>x.dataset.asset));
    const get=a=>{const r=reading?.rows?.[a.id];return r&&r.date===a.daily_date?r:{error:'缺同批次确认收盘研究数据'}};
    const visible=all.filter(a=>(!opts.value||opts.value===a.id)&&($('#rdAction').value==='全部'||$('#rdAction').value===(get(a).action||'待核')));
    $('#operationDate').textContent='确认收盘 '+[...new Set(all.map(a=>a.daily_date||'待核'))].join(' / ');
    $('#operationCount').textContent=visible.length+' / '+all.length+' 个品种 · 固定趋势仅观察，不计票';
    $('#operationRows').innerHTML=visible.map(a=>row(a,get(a),$('#rdLane').value,open.has(a.id))).join('')||'没有匹配品种。';
    for(const el of [opts,$('#rdAction'),$('#rdLane')])el.onchange=draw;
    document.querySelectorAll('[data-operation-view]').forEach(b=>{b.setAttribute('aria-pressed',String(mode===b.dataset.operationView));b.onclick=()=>{mode=b.dataset.operationView;const u=new URL(location.href);if(mode==='C')u.searchParams.set('view','C');else u.searchParams.delete('view');u.hash='operation';history.replaceState(null,'',u);draw()}});
  }
  async function render(data){
    market=data;const key=data.generated_at;if(!key||stamp===key){draw();return}
    stamp=key;reading=null;const id=++serial;draw();
    try{const res=await fetch('overview-close.json?t='+encodeURIComponent(key),{cache:'no-store'});if(!res.ok)throw Error('研究包未就绪');
      const blob=await res.json();if(blob.snapshot!==key)throw Error('快照批次不一致');if(serial===id)reading=blob;
    }catch(e){if(serial===id)stamp=null}
    if(serial===id)draw();
  }
  return {render};
})();
