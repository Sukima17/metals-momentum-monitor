// Read-only presentation of the three independently scored alerts.
// Keep PulseCalc.series and the selected Tracker estimate authoritative.
const CtaReversals=(()=>{
  'use strict';
  const fields=['early','confirm','near','actual'];
  function compute(rows){
    let watch=null;
    const out=[];
    for(const [i,x] of rows.entries()){
      const previous=x.prev&&out[i-1];
      if(!previous||x.review||x.netTurn||x.missing)watch=null;
      if(x.missing){
        out.push({x,early:0,confirm:0,near:0,actual:0,starts:[],since:{}});
        continue;
      }
      const net=x.m.p,side=-x.old;
      const fading=x.old&&x.swing!=null&&x.old*x.swing<=-10;
      const early=x.old&&!x.review&&!x.prev?.check&&(x.severity>=1||fading)?side:0;
      // L2 is exactly the original, unmodified two-close P2 signal.
      const confirm=x.severity>=2&&!x.review?side:0;
      if(early&&early*net<0)watch={side:early,i,date:x.date};
      if(watch&&(i-watch.i>=5||watch.side*net>=0||early&&watch.side!==early||!Number.isFinite(net)))watch=null;
      // Use price-only velocity. A jump to a new report cannot supply velocity.
      const speed=x.seq>=4?(x.raw-rows[i-3].raw)/3:null;
      const clean=x.seq>=4&&rows.slice(i-3,i+1).every(r=>!r.check&&r.m.anchor===x.m.anchor);
      const eta=speed&&speed*net<0?Math.abs(net/speed):null;
      const near=clean&&!x.netTurn&&watch&&eta!=null&&eta<=5?watch.side:0;
      const actual=x.netTurn?Math.sign(net):0;
      const item={x,early,confirm,near,actual,since:{},starts:[],speed,eta:near?eta:null,source:near?watch.date:null};
      for(const key of fields){
        if(!item[key])continue;
        if(key!=='actual'&&previous?.[key]===item[key])item.since[key]=previous.since[key];
        else{item.since[key]=x.date;item.starts.push(key)}
      }
      out.push(item);
    }
    return out;
  }

  const labels=['一级 · 早期预警','二级 · 反转确认','三级 · 翻向预报','净仓已变号'];
  const en=['Early warning','P2 confirmation','Flip watch','Observed flip'];
  const colors=['#aa600c','#046dc4','#8345b7','#007665'];
  const direction=v=>v>0?'↑ 向上':'↓ 向下';
  const tag=(i,s)=>'<span class="rv-badge rv-'+i+'">'+s+'</span>';
  const text=x=>String(x).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  const priority=v=>v.x.missing?-1:v.x.review?6:v.actual?5:v.near?4:v.confirm?3:v.early?2:0;
  const $=id=>document.getElementById(id);
  const stamp=(v,key,i)=>!v[key]?'<span class="rv-quiet">—</span>':
    tag(i,i===3?(v.actual>0?'↑ 翻多':'↓ 翻空'):direction(v[key]))+
    '<small>'+(i===3?(v.x.m.anchor!==v.x.prev.m.anchor?'报告切换日':'本次收盘'):v.starts.includes(key)?'本次新增':'自 '+v.since[key].slice(5))+'</small>';
  const display=(a)=>CtaLabels.word(a.name)+' · '+a.exchange+' · '+a.symbol;
  const name=(a)=>'<button data-trace="'+a.symbol+'">'+CtaLabels.stack(a.name)+'</button><small>'+a.exchange+' · '+a.symbol+'</small>';
  const num=(v,n=2)=>Number.isFinite(v)?CtaResearch.fmt(v,n):'—';
  const sign=(v,n=2)=>Number.isFinite(v)?CtaResearch.signed(v,n):'—';
  const etaText=v=>v.eta<.01?'&lt;0.01':num(v.eta);
  const netCell=v=>Number.isFinite(v)?'<b class="'+CtaResearch.tone(v)+'">'+sign(v)+'%</b>':'—';
  const reason=v=>{
    const {x}=v;
    if(x.missing)return '暂无收盘';
    if(x.review)return tag(0,'先核价');
    if(x.event==='Cooling'&&x.s===0&&x.prev?.s===0)return '短期连续中性';
    if(x.event&&x.event!=='Cooling')return CtaLabels.word(x.event);
    if(v.early)return '五期减速 '+num(Math.abs(x.swing),1)+' 分';
    if(v.near)return '近期信号仍有效';
    return v.actual?'净仓位跨零':'—';
  };

  let focus='',filter='all',windowSize=40;
  function show(ctx,ui,back){
    const {day,markets,level}=ctx,{grid,dateLabel,horizons,val}=ui;
    const groups=markets.map(m=>{
      const history=m.reversals;
      return {a:m.a,history,v:history.at(-1)||{x:{a:m.a,missing:true},starts:[]}};
    }).sort((a,b)=>priority(b.v)-priority(a.v)||b.v.starts.length-a.v.starts.length);
    const list=groups.filter(g=>!g.v.x.missing);
    const latest=()=>groups.filter(g=>filter==='all'||(filter==='new'?g.v.starts.length:filter==='review'?g.v.x.review:g.v[filter]));
    const intro=['原趋势减速或首次逆向','原 P2 连续两次收盘确认','估计五个收盘内过零','事实记录，单列统计'];
    $('pTitle').textContent='三级反转预警 · Reversal Watch';
    $('pMeta').textContent=day+'　·　'+list.length+' 个有效市场　·　'+list.filter(g=>g.v.x.date!==day).length+' 个沿用较早收盘';
    $('pLead').innerHTML='<div class="rv-cards">'+fields.map((key,i)=>{
      const active=list.filter(g=>g.v[key]);
      const up=active.filter(g=>g.v[key]>0).length,fresh=active.filter(g=>g.v.starts.includes(key)).length;
      return '<button type="button" data-grade="'+key+'" aria-pressed="'+(key===filter)+'" style="--rv:'+colors[i]+'"><span>'+labels[i]+'</span><small lang="en">'+en[i]+'</small>'+
        '<strong>'+active.length+' <em>个市场</em></strong><span class="rv-count">↑ '+up+'　↓ '+(active.length-up)+(i!==3?'　新增 '+fresh:'')+'</span><small>'+intro[i]+'</small></button>';
    }).join('')+'</div>';
    const head=['Market','Close date','Close','Net',...en,'Est. to zero','Driver','Upper close','Lower close'];
    const body=latest().map(({a,v})=>{
      const x=v.x;
      if(x.missing)return [name(a),'暂无数据',...Array(head.length-2).fill('—')];
      return [name(a),dateLabel(x,day),num(x.r.close,5)+'<small>'+CtaLabels.word(a.unit)+'</small>',netCell(x.m.p)+'<small>'+CtaLabels.word(x.m.basis)+'</small>',
        ...fields.map((key,i)=>stamp(v,key,i)),v.near?'<b>'+etaText(v)+' 期</b><small>'+sign(v.speed)+' pp/期</small>':'—',
        reason(v),level(x.m.u,x.m,true),level(x.m.l,x.m,false)];
    });
    const filters=[['all','全部市场'],['new','只看新增'],['review','先核价']];
    const affected=list.filter(g=>g.v.x.review).length;
    const trail=groups.flatMap(g=>g.history.slice(-20).filter(v=>v.starts.length||v.x.check))
      .sort((a,b)=>b.x.date.localeCompare(a.x.date)||priority(b)-priority(a));
    const events=trail.map(v=>[name(v.x.a),'<button data-replay="'+v.x.date+'" data-symbol="'+v.x.a.symbol+'">'+v.x.date+' ↗</button>',
      ...fields.map((key,i)=>v.starts.includes(key)?stamp(v,key,i):'—'),reason(v),horizons(v.x),val(v.x.raw),netCell(v.x.m.p)]);
    const newest=$('day').options[0]?.value;
    const reviewLink=location.protocol==='file:'?'https://sukima17.github.io/metals-momentum-monitor/cta-reversal-review.html':'cta-reversal-review.html';
    $('pContent').innerHTML='<div class="rv-tools">'+filters.map(([k,t])=>'<button data-grade="'+k+'" aria-pressed="'+(filter===k)+'">'+t+(k==='review'?' '+affected:'')+'</button>').join('')+
      '<span id="rvFilterState" role="status">'+(fields.includes(filter)?labels[fields.indexOf(filter)]+' · ':'')+body.length+' / '+groups.length+' 个市场</span>'+
      (day!==newest?'<button data-replay="'+newest+'">回到最新收盘</button>':'')+
      '<a class="read-link" href="'+reviewLink+'" target="_blank" rel="noopener">历史回测 · 5 / 10 / 20 日 ↗</a></div>'+
      '<p class="p-copy">点击上方卡片单独筛选，再点一次恢复全部。各级独立显示，可以同时出现。箭头表示预警方向。“净仓已变号”只记录最近一次收盘的变号。点击品种查看历史。</p>'+
      '<div id="rvTable">'+(body.length?grid(head,body,'rv-current'):'<div class="p-empty">当前筛选下没有符合条件的市场。</div>')+'</div>'+
      '<p class="p-copy">“新增”指各市场最近收盘首次触发，日期标橙的市场沿用较早收盘。上、下方触发价来自仓位追踪，描述下一收盘的调仓条件。过零估时按最近三期速度外推，单位为交易日，不代表概率。</p>'+
      '<section id="rvDetail" class="lab-box"><div class="lab-top"><h3>预警时间线 · Signal timeline</h3><div class="lab-tools">'+
      '<label>品种 · Market<select id="rvMarket">'+list.map(g=>'<option value="'+g.a.symbol+'">'+display(g.a)+'</option>').join('')+'</select></label>'+
      '<label>回看期数 · Closes<select id="rvWindow"><option>20</option><option>40</option><option>80</option><option value="99999">全部</option></select></label></div></div>'+
      '<div id="rvTimeline"></div></section>'+
      '<div class="lab-top rv-recent"><h3>最近 20 期新增记录 · Recent alerts</h3><span class="lab-meta">'+trail.length+' 条 · 点击日期回看</span></div>'+
      '<div id="rvRecent">'+(events.length?grid(['Market','Replay date',...en,'Driver','S / M / L','Trend','Net'],events):'<div class="p-empty">近 20 期没有新增记录。</div>')+'</div>';
    $('pExplanation').innerHTML='<p class="p-copy">不同等级分别按方向连续计数，持续期内只记首次触发。出现大幅波动时先核对换月和价格。报告切换也可能令模型净仓变号。历史回测使用截至 2026 年 12 月 16 日的固定样本，独立于本页筛选和后续行情。</p>';
    $('pContent').querySelectorAll('button[data-replay]').forEach(b=>b.addEventListener('click',()=>{if(b.dataset.symbol)focus=b.dataset.symbol;filter='all'}));
    for(const b of $('pulse').querySelectorAll('[data-grade]'))b.onclick=()=>{
      filter=b.dataset.grade===filter?'all':b.dataset.grade;back();
    };
    $('rvDetail').hidden=!list.length;
    if(!list.length)return;
    const drawDetail=()=>{
      const m=list.find(g=>g.a.symbol===focus)||list.find(g=>g.v.near)||list[0];
      focus=m.a.symbol;
      $('rvMarket').value=focus;$('rvWindow').value=String(windowSize);
      timeline(m,ui);
    };
    $('rvMarket').onchange=e=>{focus=e.target.value;drawDetail()};
    $('rvWindow').onchange=e=>{windowSize=Number(e.target.value);drawDetail()};
    $('pContent').querySelectorAll('[data-trace]').forEach(b=>b.onclick=()=>{
      if(!list.some(m=>m.a.symbol===b.dataset.trace))return;
      focus=b.dataset.trace;drawDetail();$('rvDetail').scrollIntoView({block:'nearest'});
    });
    drawDetail();
  }

  function timeline(m,{jump}){
    const a=m.a,rows=m.history.slice(-windowSize),n=rows.length;
    const valid=rows.filter(v=>!v.x.missing);
    if(!valid.length){$('rvTimeline').textContent='该窗口中无有效收盘。';return}
    const size=Math.max(365,Math.min(1080,$('rvTimeline').clientWidth||1080));
    const span=size-132,xs=i=>86+(n===1?0.5:i/(n-1))*span;
    const prices=valid.map(v=>v.x.r.close),low=Math.min(...prices),high=Math.max(...prices);
    const y1=v=>high===low?61:100-74*(v.x.r.close-low)/(high-low),y2=v=>189-v.x.m.p*.52;
    const label=(x,y,s,align='end')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+align+'" fill="#476984" font-size="12">'+text(s)+'</text>';
    const path=(fn,color)=>{
      let d='';
      rows.forEach((v,i)=>{
        if(v.x.missing)return;
        d+=(i&&v.x.prev?'L':'M')+xs(i).toFixed(2)+' '+fn(v).toFixed(2);
      });
      return '<path fill="none" stroke="'+color+'" stroke-width="2.1" vector-effect="non-scaling-stroke" d="'+d+'"/>';
    };
    let svg='<svg viewBox="0 0 '+size+' 306" role="img" aria-label="收盘价、模型净仓与各级预警时间线">'+label(86,15,'Close · 收盘价 ('+CtaLabels.word(a.unit)+')','start')+label(86,126,'CTA net · 净仓位 (%)','start');
    for(const [y,s] of [[26,num(high,4)],[100,num(low,4)],[137,'+100'],[189,'0'],[241,'−100']]){
      svg+='<path stroke="'+(y===189?'#83a8c9':'#d7e6f2')+'" d="M86 '+y+'H'+(size-46)+'"/>'+label(78,y+4,s);
    }
    svg+=path(y1,'#153f63')+path(y2,'#0879cd');
    const stride=Math.ceil(n/(size<530?2:size<790?4:6));
    rows.forEach((v,i)=>{
      if(i===n-1||i%stride===0&&i<n-1-stride*.5)svg+=label(xs(i),297,size<530?v.x.date.slice(5):v.x.date,'middle');
      if(v.x.missing)return;
      v.starts.forEach((key,j)=>{
        const k=fields.indexOf(key),dx=xs(i)+(j-(v.starts.length-1)/2)*8;
        svg+='<path fill="'+colors[k]+'" d="M-5 4L0 -5L5 4Z" transform="translate('+dx+' 263) rotate('+(v[key]>0?0:180)+')"><title>'+v.x.date+' '+labels[k]+' '+direction(v[key])+'</title></path>';
      });
    });
    $('rvTimeline').innerHTML='<div class="rv-plot" tabindex="0" role="group" aria-label="用左右方向键查看收盘与预警">'+svg+
      '<g id="rvCursor"></g></svg></div><div class="rv-legend">'+fields.map((key,i)=>{
        const v=rows.findLast(z=>z.starts.includes(key));
        return '<span style="color:'+colors[i]+'">■ '+labels[i]+'　'+(v?v.x.date.slice(5)+(v[key]>0?' ↑':' ↓'):'—')+'</span>';
      }).join('')+'<span>窗口内最近一次新增　▲ 向上　▼ 向下</span></div><div class="p-guide" id="rvRead"></div>'+
      '<div class="lab-row"><span>移动鼠标、触碰曲线或使用左右方向键读数。竖线只显示当时的信号。</span><button id="rvJump">查看该品种的趋势拆分 →</button></div>';
    const plot=$('rvTimeline').querySelector('.rv-plot');
    $('rvJump').onclick=()=>jump(a.symbol);
    let index=n-1;
    function read(i){
      index=Math.min(n-1,Math.max(0,i));
      const v=rows[index],x=v.x,X=xs(index);
      $('rvCursor').innerHTML='<path d="M'+X+' 23V274" stroke="#376b96" stroke-dasharray="4 3"/>'+(x.missing?'':[y1(v),y2(v)].map(y=>'<circle cx="'+X+'" cy="'+y+'" r="4.5" fill="#123e69" stroke="#fff"/>').join(''));
      const message=fields.filter(k=>v[k]).map(k=>labels[fields.indexOf(k)]+' '+direction(v[k])+(v.starts.includes(k)?'（新增）':'')).join('　');
      $('rvRead').innerHTML='<b>'+x.date+' · '+display(a)+'</b>'+(x.missing?'无有效收盘。':
        '<span>收盘 '+num(x.r.close,5)+' '+CtaLabels.word(a.unit)+'　净仓 '+netCell(x.m.p)+'　短 / 中 / 长 '+x.h.map(z=>sign(z,1)).join(' / ')+'</span>'+
        '<span>'+(x.review?'先核对行情。':'')+(message||'无有效预警或变号')+(v.near?'。最近观察日 '+v.source+'，近三期平均每期变化 '+sign(v.speed)+' 个百分点，匀速过零约 '+etaText(v)+' 期。':'')+
        (x.m.anchor?' 报告锚定日 '+x.m.anchor+'。':'')+'</span>');
    }
    plot.onpointermove=plot.onpointerdown=e=>{
      const r=plot.firstElementChild.getBoundingClientRect();
      read(Math.round(((e.clientX-r.left)*size/r.width-86)*(n-1)/span));
    };
    plot.onkeydown=e=>{
      if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){
        e.preventDefault();read(({ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:n-1})[e.key]);
      }
    };
    read(n-1);
  }
  return {compute,show};
})();
