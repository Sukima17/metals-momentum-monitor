// Isolated report: one verified static packet, never a quote overlay or order input.
(() => {
'use strict';
let data, loading=false, checked=0;
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const Risk = (() => {
 const sum = xs => xs.reduce((a,x)=>a+x,0);
 const mean = xs => sum(xs)/xs.length;
 function cov(a,b){
   const x=mean(a),y=mean(b);
   return sum(a.map((z,i)=>(z-x)*(b[i]-y)))/(a.length-1);
 }
 const variance = a=>cov(a,a);
 const vol = a=>Math.sqrt(252*variance(a));
 function corr(a,b){
   const d=Math.sqrt(variance(a)*variance(b));
   return d>0 ? cov(a,b)/d : null;
 }
 const shared=['CU0','AL0','ZN0'];
 function calculate(data,scope,shock){
   const dates=Object.values(data.series)[0]?.bars.map(x=>x[0]) || [];
   const returns={};
   for(const [key,{bars}] of Object.entries(data.series)){
     if(bars.length!==61||dates.at(-1)!==data.day||bars.some(([d,p],i)=>d!==dates[i]||!(p>0)||(i&&d<=dates[i-1])))
       throw Error('日线起止日或价格缺失：'+key);
     returns[key]=bars.slice(1).map(([,p],i)=>p/bars[i][1]-1);
   }
   const books=data.books.map((book,k)=>{
     const rows=book.pos.map(p=>{
       const w=p.n*p.m*p.p/book.eq;
       const hit=scope==='all'||shared.includes(p.s);
       const loss=hit?Math.abs(w)*book.eq*shock/100:0;
       return {...p,w,loss,name:data.series[p.s].name,returns:returns[p.s].map(r=>w*r)};
     });
     const basket=dates.slice(1).map((_,t)=>sum(rows.map(a=>a.returns[t])));
     const v=variance(basket);
     rows.forEach(a=>a.share=v>0?cov(a.returns,basket)/v:null);
     rows.sort((a,b)=>b.share-a.share);
     const gross=sum(rows.map(p=>Math.abs(p.w)));
     const group=rows.filter(a=>shared.includes(a.s));
     const loss=sum(rows.map(p=>p.loss));
     const buffer=data.common&&book.peak>0?book.eq-.8*book.peak:null;
     return {...book,k,rows,gross,basket,loss,buffer,mg:sum(rows.map(p=>p.g))/book.eq,
        shorts:rows.filter(a=>a.n<0).length,
        group:gross?sum(group.map(p=>Math.abs(p.w)))/gross:null,
        risk:v>0?sum(group.map(p=>p.share)):null,
        vol:vol(basket),independent:Math.sqrt(sum(rows.map(p=>vol(p.returns)**2))),
        pairs:rows.flatMap((a,i)=>rows.slice(i+1).map(b=>[a.name+' / '+b.name,corr(a.returns,b.returns)]))
          .sort((a,b)=>b[1]-a[1])};
   });
   const links=[[0,1],[0,2],[1,2]].map(([i,j])=>[i,j,corr(books[i].basket,books[j].basket)]);
   return {books,dates,links};
 }
 return {calculate};
})();
const names=['原择优盘','总览适配盘','四法共识盘'];
const n=(x,d=2)=>x.toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const pc=x=>x==null?'待核':n(100*x)+'%';
const cash=x=>n(x/10000)+' 万';
const bar=x=>'<div class="meter"><i style="width:'+Math.min(100,100*Math.abs(x||0))+'%"></i></div>';
const line=(k,v)=>'<div><dt>'+k+'</dt><dd>'+v+'</dd></div>';
const metric=(k,v)=>'<div><small>'+k+'</small><b>'+v+'</b></div>';
const el=id=>document.getElementById(id);
const put=(id,html)=>el(id).innerHTML=html;
const btn=(key,value,label,on)=>'<button data-key="'+key+'" data-val="'+value+'" aria-pressed="'+on+'">'+label+'</button>';
const steps=[
 ['全仓逆向 1%','all',1,0,'所有持仓按各自不利方向变动。比较权益损失比例，而非只比金额。'],
 ['只冲击铜铝锌 3%','shared',3,2,'其余品种价格不变。对照三个盘有多少持仓集中在相同的金属上。'],
 ['全仓逆向 5%','all',5,1,'不假设止损能按指定价格成交。查看压力后的回撤空间。']
];
let state={scope:'all',shock:3,book:0,step:-1};
function card(b){
 const biggest=b.rows[0],stress=b.loss/b.eq;
 const head=b.buffer==null?'共同起算待确认':(b.buffer<=0?'已触及':cash(b.buffer));
 const post=b.buffer==null?'待同日盯市':(b.buffer>b.loss?'余 '+cash(b.buffer-b.loss):'触线 · 超出 '+cash(b.loss-b.buffer));
 return '<article><div class="row"><h3>'+names[b.k]+'</h3><span class="flag">'+(b.rows.length-b.shorts)+' 多 · '+b.shorts+' 空</span></div>'+
 '<small>'+b.asof+(b.init?' 起始仓 · 含补录':' 收盘实持')+'　权益 '+cash(b.eq)+'</small>'+
 '<div class="metrics">'+metric('估算年化波动','<span class="value">'+pc(b.vol)+'</span>')+
 metric('假设品种零相关',pc(b.independent))+metric('名义敞口 / 权益',pc(b.gross))+metric('保证金占用',pc(b.mg))+'</div>'+
 '<div class="row"><span>铜铝锌 / 总敞口</span><b>'+pc(b.group)+'</b></div>'+bar(b.group)+
 '<div class="loss"><small>'+(state.scope==='all'?'全仓':'仅铜铝锌')+'逆向 '+state.shock+'% · 估算损失</small><div class="row"><b>'+cash(b.loss)+'元</b><b>'+pc(stress)+'</b></div></div>'+
 '<div class="highlight">'+(biggest?'最大风险贡献　<b>'+biggest.name+' '+pc(biggest.share)+'</b>':'空仓')+'</div>'+
 '<dl>'+line('距 20% 回撤线',head)+line('压力后空间',post)+(b.breach?line('首次触线',b.breach):'')+'</dl></article>';
}
function render(){
 const {scope,shock,step,book}=state;
 const {books,dates,links}=Risk.calculate(data,scope,shock);
 const b=books[book];
 data.due=DecisionDates.expected();
 put('fresh','<div class="note"><b>'+(!data.common?'尚未同日盯市':data.day===data.due?'最新确认收盘':'不是最新收盘')+'　</b>应核 '+(data.due||'交易日待核')+'，持仓基准日 '+data.day+'。'+
 (data.common?'三盘共同起算日 '+data.common+'。':'原盘按上次收盘，两新盘按登记起始仓。暂不计算三盘共同起点的回撤空间。')+'</div>');
 put('scope','<b>压力情景</b>'+btn('scope','all','全部持仓',scope==='all')+btn('scope','shared','仅铜铝锌',scope==='shared'));
 put('shock','<span>逆向幅度</span>'+[1,3,5].map(j=>btn('shock',j,j+'%',shock===j)).join(''));
 put('walk','<div class="buttons"><span class="soft">示例</span>'+steps.map((s,i)=>btn('step',i,s[0],step===i)).join('')+'</div><small>'+(step<0?'自由试算 · 仅改变假设损失，不改变持仓。':steps[step][4])+'</small>');
 put('cards',books.map(card).join(''));
 const best=links.filter(x=>x[2]!=null).sort((a,b)=>b[2]-a[2])[0];
 put('links','<div class="pairs">'+links.map(([i,j,x])=>'<div class="row"><span>'+names[i]+' / '+names[j]+'</span><b>'+(x==null?'—':n(x,3))+'</b></div>').join('')+'</div>'+
 '<p>'+(best?'相关性最高：'+names[best[0]]+'与'+names[best[1]]+'。':'')+'按各盘快照仓位，用 60 个共同交易日收益率估算，不是账户实际净值的相关性。</p>');
 put('books',names.map((nm,i)=>btn('book',i,nm,i===book)).join(''));
 put('breakdown','<div class="scroller"><table><thead><tr><th>品种</th><th>持仓</th><th>参考价</th><th>名义敞口 / 权益</th><th>年化波动贡献</th><th>风险贡献占比</th><th>情景损失（元）</th></tr></thead><tbody>'+
 b.rows.map(x=>'<tr><td>'+x.name+'</td><td>'+(x.n>0?'多 ':'空 ')+Math.abs(x.n)+' 手</td><td>'+n(x.p,x.p%1?2:0)+'</td><td>'+pc(Math.abs(x.w))+'</td><td>'+(x.share==null?'—':n(x.share*b.vol*100)+' 个百分点')+'</td><td>'+pc(x.share)+bar(x.share)+'</td><td>'+n(x.loss,0)+'</td></tr>').join('')+
 '</tbody></table></div><div class="row"><b>铜铝锌合计贡献 '+pc(b.risk)+' 的组合风险</b><span class="soft">持仓联动最高：'+(b.pairs[0]&&b.pairs[0][1]!=null?b.pairs[0][0]+'　'+n(b.pairs[0][1],3):'—')+'</span></div>');
 put('explain',(dates.length?'<p>样本：'+dates[0]+' 至 '+dates.at(-1)+'，61 个共同主连收盘价，计算 60 个简单收益率。':'<p>当前三盘均空仓，相关性不适用。')+'主连换月可能引入跳价。每个品种的权重为带方向手数 × 乘数 × 参考价 ÷ 账户权益；起始仓按登记价，已盯市仓按收盘价。绝对值加总是总名义敞口，不是保证金。</p>'+
 '<p>估算波动：持仓权重固定，先逐日汇总各腿加权收益，再取样本标准差 × √252。零相关对照只保留各腿自身的方差。单品种风险占比 = 该腿加权收益与组合收益的协方差 ÷ 组合方差，可能为负，表示对冲贡献。铜铝锌为固定观察组，未持有的品种不计风险。<a href="https://palomar.home.ece.ust.hk/MAFS6010R_lectures/slides_risk_parity_portfolio.html" target="_blank" rel="noreferrer">风险分解方法</a></p>'+
 '<p>压力损失：多头下跌、空头上涨，其余品种不变，不另计假设成交的费用、滑点或强平。压力只是静态试算，不是最大可能亏损。回撤空间 = 快照权益 − 共同起算后该盘权益峰值 × 80%。已触线的历史不会因后续回升而清除。</p>');
 put('footer','收盘回执 '+data.run+' · 行情快照 '+data.stamp.replace('T',' ').slice(0,19)+'（北京时间） · 切换情景不产生订单。');
}
document.addEventListener('click',e=>{
 const t=e.target.closest('button[data-key]');
 if(!t||!data)return;
 const {key,val}=t.dataset;
 if(key==='step'){
    const [,scope,shock,book]=steps[+val];
    state={scope,shock,book,step:+val};
 }else state={...state,[key]:key==='scope'?val:+val,step:-1};
 render();
 document.querySelector('button[data-key="'+key+'"][data-val="'+val+'"]')?.focus({preventScroll:true});
});

async function refresh(){
 if(loading)return;
 loading=true;
 el('reload').disabled=true;
 try{
   const res=await fetch('site-audit.json?risk='+Date.now(),{cache:'no-store'});
   if(!res.ok)throw Error('整站回执不可用');
   const packet=(await res.json()).portfolio_risk;
   if(!packet || packet.error)throw Error(packet?.error||'尚未收到组合风险数据');
   if(data && packet.stamp<data.stamp)throw Error('收到较旧的发布批次');
   for(const a of Object.values(packet.series))a.name=esc(a.name);
   for(const k of ['day','stamp','run','common'])if(packet[k])packet[k]=esc(packet[k]);
   for(const b of packet.books){
     b.asof=esc(b.asof);
     if(b.breach)b.breach=esc(b.breach);
   }
   data=packet;
   render();
   el('results').hidden=false;
   checked=Date.now();
 }catch(err){
   data=null;
   el('results').hidden=true;
   el('fresh').textContent='组合风险待核，暂不显示估算：'+err.message+'。请稍后重试。';
 }finally{
   el('reload').disabled=false;
   loading=false;
 }
}
function checkAge(){
 if(!document.hidden && (Date.now()-checked>=300000 || data?.due!==DecisionDates.expected()))refresh();
}
el('reload').addEventListener('click',refresh);
document.addEventListener('visibilitychange',checkAge);
window.addEventListener('pageshow',e=>{if(e.persisted)refresh()});
setInterval(checkAge,60000);
refresh();
})();
