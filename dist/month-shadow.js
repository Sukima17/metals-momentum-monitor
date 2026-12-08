const el=id=>document.getElementById(id),esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=v=>Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:3}):'—';
const lots=x=>x>0?'多 '+x+' 手':x<0?'空 '+(-x)+' 手':x===0?'空仓':'—';
const tbl=(cols,rows,empty)=>rows.length?'<table><thead><tr>'+cols.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table>':'<p>'+esc(empty)+'</p>';
const cards=items=>items.map(([k,v])=>'<span><small>'+esc(k)+'</small><b>'+esc(v)+'</b></span>').join('');
let data;
function draw(){
 const mode=el('mode').value,acct=el('account').value,side=el('side').value,strict=mode==='strict',result=data.results[mode][acct],b=result.books[side],a=result.attribution,rs=acct==='portfolio'?data.pool:[acct];
 el('status').textContent=data.asof+' 收盘 · '+result.status+' · '+(strict?'严格账最近冻结 '+(data.seals.at(-1)?.[1]||'尚无'):'历史参考窗口 '+data.start+' 至 '+data.asof);
 el('notice').textContent=strict?'必须先有事前冻结记录；每条腿须有同一开盘时刻、足量的买卖报价。未取得证据不记成交，不用收盘价补开盘。':'仅供分析：使用两个具体月份各自的日开盘价，无法证明两腿同时可成交或有足够深度。';
 el('metrics').innerHTML=cards([['初始资金',fmt(b.initial)],['账本权益（元）',b.valid?fmt(b.equity):'估值待核'],['扣费后净盈亏（元）',!b.valid?'估值待核':b.fills.length?fmt(b.equity-b.initial):'尚无成交'],['成交腿数',b.fills.length],['完成的双腿移仓',b.rolls.length],['其中：移仓手续费（元）',fmt(b.roll_fees)],['其中：移仓滑点（元）',fmt(b.roll_slip)]]);
 el('positions').innerHTML=tbl(['品种','实持月 / 手','当前收盘止损','下期目标月 / 手','信号日 → 应执行日','状态 / 原因'],rs.map(r=>{
 const p=b.positions[r],o=b.pending[r],wait=b.waits.filter(x=>x.root===r&&o&&x.signal===o.signal).at(-1);
 const state=wait?wait.status:p&&o?.lots&&p.month!==o.month?'待移仓（已冻结）':'已冻结，未成交';
 return [data.roots[r],p?p.month+' / '+lots(p.qty):'空仓',fmt(p?.stop),o?(o.month||'—')+' / '+lots(o.lots):'—',o?o.signal+' → '+o.due:'—',o?state+' · '+o.reason:data.issues[r]]}),'无持仓');
 el('rolls').innerHTML=tbl(['日期','冻结日','旧 → 新','旧手 → 新手','平旧 / 开新成交价','两腿手续费','两腿滑点','原因'],b.rolls.slice().reverse().map(r=>[r.date,r.signal,r.old+' → '+r.new,lots(r.old_lots)+' → '+lots(r.new_lots),fmt(r.old_fill)+' / '+fmt(r.new_fill),fmt(r.fee),fmt(r.slippage),r.reason]),'无已完成的双腿移仓；计划与等待状态见上表。');
 el('waits').innerHTML=tbl(['日期','状态','旧 → 新','目标','原因'],b.waits.slice().reverse().map(r=>[r.date,r.status,(r.old||'空仓')+' → '+(r.new||'空仓'),lots(r.target),r.reason]),'无历史等待记录');
 el('bridge').innerHTML=cards([['剔除拼接跳空',fmt(a?.remove_jump)],['增量移仓摩擦',fmt(a?.roll_friction)],['信号、止损与连带仓位变化',fmt(a?.signal_stop)],['三项合计',fmt(a?.difference)]]);
 el('fills').innerHTML=tbl(['交易日','信号日','月份','操作','变动手数','原始参考价','模拟成交价','手续费','滑点','原因'],b.fills.slice().reverse().map(r=>[r.date,r.signal,r.contract,r.action,r.change,fmt(r.ref),fmt(r.fill),fmt(r.fee),fmt(r.slippage),r.reason]),'尚无可展示成交');
 el('stops').innerHTML=tbl(['日期','分月','确认收盘','当时止损线'],b.stops.slice().reverse().map(r=>[r.date,r.contract,fmt(r.close),fmt(r.line)]),'暂无');
 let c=data.coverage[mode][side];el('cov').textContent='组合收盘输入 '+c.ready+'/'+c.required+'；所缺：'+(c.missing.join('、')||'无')+'。总计 '+data.source_days+' 个日期。所选账户各品种实际截面天数：'+rs.map(r=>data.roots[r]+' '+(data.coverage_days[r]||0)).join('，')+'。早于覆盖的持仓月份不倒填。';
 el('routes').innerHTML=tbl(['切换参考日','决定日','品种','旧月 → 新月','原因'],data.routes.filter(r=>rs.includes(r.root)).slice().reverse().map(r=>[r.date,r.signal,r.root,(r.old||'—')+' → '+r.new,r.reason]),'缺少可核验的历史映射');
}
fetch('month-shadow-data.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(d=>{data=d;el('account').innerHTML='<option value="portfolio">1,000 万择优组合</option>'+Object.entries(d.roots).map(([r,n])=>'<option value="'+esc(r)+'">'+esc(n)+' · 100 万独立盘</option>').join('');['account','mode','side'].forEach(id=>el(id).onchange=draw);draw()}).catch(()=>{el('status').textContent='分月对照数据尚未生成或无法读取。请从本地预览服务打开。'});
