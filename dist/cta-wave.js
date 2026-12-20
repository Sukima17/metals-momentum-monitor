const WaveDesk=(()=>{
const $=id=>document.getElementById(id),root=$('waves'),cache=new Map()
const {fmt,signed,action,cn}=CtaResearch
const px=x=>fmt(x,5),num=x=>fmt(x,Math.abs(x)>=1000?0:Math.abs(x)>=100?2:4)
const arrow=s=>s===1?'↑':s===-1?'↓':'—',dir=s=>s===1?'上行':s===-1?'下行':'待确认'
const delta=x=>Number.isFinite(x)?signed(x,2)+'%':'—',diff=(v,p)=>delta(100*(v/p-1))
const degree=['子浪','中浪','大浪'],phases={two:'2 / B 候选',test:'3 / C 待破位',three:'3 / C 候选',first:'1 / A 候选',swing:'摆动中'}
const resonance={align:'仅同向',wait:'待确认',up:'向上共振',down:'向下共振',split:'日周分歧'}
const names=['基准 · Base','上破 · Bull','下破 · Bear'],label=['区间内','先上破','先下破']
const cols=['#536a86','#007c70','#c0543c'],mk=['#96713b','#036dcc','#472c90'],hs=[5,10,20]
const routes=['全品种','多浪级预测','CTA 联合观察','路径核验','浪型与目标','浪型核验']
let tab=4,focus=1,scope='ALL',term=10,seq=0,ctx,idx,brief56
let resource
async function pack(){
  const embedded=$('cta-wave-pack')
  if(embedded)return JSON.parse(embedded.textContent)
  const request=await fetch('cta-wave-data.json?asof='+encodeURIComponent(window.CTA_SNAPSHOT.built),{cache:'no-cache'})
  if(!request.ok)throw Error('Wave dataset unavailable')
  return request.json()
}
function load(key){
  if(!cache.has(key))cache.set(key,(async()=>{
    resource??=pack()
    const bundle=await resource
    if(bundle.built!==window.CTA_SNAPSHOT.built)throw Error('Wave dataset is for another snapshot')
    const bin=atob(bundle.payload[key])
    const bytes=Uint8Array.from(bin,c=>c.charCodeAt(0))
    return await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json()
  })())
  return cache.get(key)
}
const name=s=>idx.markets[s].name
const title=a=>name(a.symbol)+' · '+a.exchange+' · '+a.symbol
const btn=(s,t)=>`<button class="wd-pick" data-select="${s}">${t}</button>`
const tag=(t,v=0)=>`<span class="wd-tag ${v>0?'wd-pos':v<0?'wd-neg':''}">${t}</span>`
const box=(s,extra='')=>`<section class="panel wd-box ${extra}">${s}</section>`
const row=(a,b='')=>`<div class="wd-row">${a}${b}</div>`
const stat=(t,x,s='')=>`<div><small>${t}</small><strong>${x}</strong><small>${s}</small></div>`
const note=(t)=>`<p class="wd-note2">${t}</p>`
const table=(heads,rows)=>`<div class="wd-scroll"><table><thead><tr>${heads.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
const seg=(opts,current,attr)=>`<div class="wd-seg">${opts.map((k,i)=>`<button data-${attr}="${i}" aria-pressed="${current===i}">${k}</button>`).join('')}</div>`
const status=z=>z?tag(arrow(z[0])+' '+phases[z[1]],z[0]):'—'
const state=g=>g?status([g.dir,g.phase]):'观察中'
const divTag=i=>i>0?'底背离':i<0?'顶背离':'—'
const marks=v=>['early','confirm','near'].map(k=>v?.[k]?tag(arrow(v[k]),v[k]):'—')
function info(a,day,model){
  const r=a.history.findLast(x=>x.date<=day),d=r?.date
  const b=idx.markets[a.symbol].rows[d]
  const t=PulseCalc.series(a,day,model,Number($('pBand').value))
  const v=CtaReversals.compute(t.rows).at(-1)
  return {a,r,d,b,v,m:model(r)}
}
function overview(items){
  const ok=items.filter(x=>x.b),count=i=>ok.filter(({b})=>b[0][2]?.[0]===i).length
  const splits=ok.filter(({b})=>b[0][1]&&b[0][2]&&b[0][1][0]!==b[0][2][0]).length
  return box(row('<h2>全品种浪级对照</h2>','<small>点击品种查看价格路径 · 各自交易日收盘</small>')+
    `<div class="wd-grid wd-metrics">${stat('大浪上行',count(1))}${stat('大浪下行',count(-1))}${stat('中浪与大浪反向',splits)}${stat('有日线背离',ok.filter(x=>x.b[2]).length)}</div>`+
    table(['品种 / 市场','收盘日','收盘','当前领先假设','大浪','中浪','子浪','日周关系','日线 RSI','CTA 净仓','单日变化'],items.map(({a,r,d,b,m})=>[btn(a.symbol,title(a)),d||'—',px(r?.close),briefLabel(brief56[a.symbol]?.[d]),...[2,1,0].map(j=>status(b?.[0][j])),resonance[b?.[1]]||'—',divTag(b?.[2]),delta(m.p),Number.isFinite(m.d)?signed(m.d,2)+' pp':'—']))+
    note('箭头表示当前这一段从已确认端点出发的方向。中浪上行、大浪下行时，反弹与大级别跌势可以同时成立。空缺表示可用端点不足。日周关系另按日线和已完成周线的局部计数判断。'))
}
function graph(kind,data,d0,i){
  const w=580,h=272,x0=78,x1=w-16,y0=25,y1=h-36
  let points=[],ticks=[],lines=[],prices=[],zones=[],dots=[],ref=[],caption='',sep,shade
  const q=d0.q,price=q.p
  if(kind==='paths'){
    const tail=data.prices.filter(x=>x[0]<=d0.day.d).slice(-26)
    const n=tail.length-1
    sep=n;caption='Conditional median · '+ctx.a.unit
    points=tail.map((x,j)=>[j,x[1]])
    lines.push([points,'#163a60',2.3])
    q.lines.forEach((a,j)=>{if(a)lines.push([[[n,price],...a.map((x,l)=>[n+l+1,x])],cols[j],2.5])})
    q.b.forEach((v,i)=>ref.push([v,cols[i+1]]))
    ticks=[[0,tail[0][0].slice(5)],[n,'Now'],...[5,10,20].map(m=>[n+m,'+'+m+'d'])]
    dots.push([n,price,'#123251',4])
    q.lines.forEach((a,j)=>{if(a)for(const k of hs)dots.push([n+k,a[k-1],cols[j],3])})
  }else{
    const g=d0.g[i],day=d0.day.d
    const ps=g?data.pivots[i].slice(0,g.n):[]
    let full=data.prices.filter(v=>v[0]<=day)
    const lead=ps.at(-2)?.[0]||ps.at(-1)?.[0]
    const minN=[56,100,182][i],maxN=[110,270,800][i]
    let n=lead?full.length-full.findIndex(z=>z[0]===lead)+8:minN
    const series=full.slice(-Math.min(maxN,Math.max(minN,n)))
    const loc=new Map(series.map(([d],j)=>[d,j])),first=series[0][0]
    points=series.map((v,j)=>[j,v[1]])
    caption='Close · '+ctx.a.unit
    lines.push([points,'#96b0c9',1.6])
    const mapPoints=p=>p.filter(([d])=>d>=first&&loc.has(d)).map(([d,c])=>[loc.get(d),c])
    if(i&&g&&d0.g[i-1]){
      const child=mapPoints(data.pivots[i-1].slice(0,d0.g[i-1].n))
      lines.push([child,mk[i-1],1.4])
      child.forEach(([j,c])=>dots.push([j,c,mk[i-1],2.6]))
    }
    const piv=mapPoints(ps)
    if(piv.length){
      lines.push([piv,mk[i],2.4])
      piv.forEach(([j,c])=>dots.push([j,c,mk[i],4]))
    }
    if(g&&loc.has(g.ext[0])){
      const e=[loc.get(g.ext[0]),g.ext[1]]
      lines.push([[...piv.slice(-1),e,points.at(-1)],mk[i],2.1,'5 4'])
      dots.push([...e,mk[i],4,true])
    }
    dots.push([...points.at(-1),'#163a60',3.5])
    if(piv.length>=2)shade=[piv.at(-2)[0],piv.at(-1)[0]]
    const seg=i&&g&&data.segments[i-1][g.n-2]
    if(seg&&seg[1]&&loc.has(seg[1])){
      const start=data.pivots[i-1].findIndex(x=>x[0]===seg[1])
      for(const [j,[d,v]] of data.pivots[i-1].slice(start+1,start+6).entries()){
        if(loc.has(d))zones.push([loc.get(d),v,j+1])
      }
    }
    ticks=[0,.33,.66,1].map(f=>{const j=Math.round(f*(series.length-1));return [j,series[j][0].slice(series.length>240?2:5)]})
  }
  const values=[...lines.flatMap(line=>line[0].map(p=>p[1])),...ref.map(v=>v[0])]
  const a=Math.min(...values),b=Math.max(...values),padding=Math.max((b-a)*.14,price*.001)
  const lo=a-padding,hi=b+padding
  const x=m=>x0+(x1-x0)*m/Math.max(1,ticks.at(-1)[0]),y=p=>y1-(p-lo)/(hi-lo)*(y1-y0)
  const line=(u,v,z,k,c,dash='')=>`<line x1="${u}" y1="${v}" x2="${z}" y2="${k}" stroke="${c}" stroke-dasharray="${dash}"/>`
  const txt=(u,v,t,anchor='start',c='#526f8d')=>`<text x="${u}" y="${v}" fill="${c}" text-anchor="${anchor}">${t}</text>`
  let s=txt(x0,15,caption,'start','#173958')
  const rect=(u,v)=>`<rect x="${x(u)}" y="${y0}" width="${x(v)-x(u)}" height="${y1-y0}" fill="#ebf5ff"/>`
  if(shade)s+=rect(...shade)
  if(sep!=null)s+=rect(sep,sep+20)+line(x(sep),y0,x(sep),y1,'#91a9bd','3 4')
  for(let j=0;j<5;j++){
    const v=lo+(hi-lo)*j/4
    s+=line(x0,y(v),x1,y(v),'#d5e3ef')+txt(x0-9,y(v)+4,num(v),'end')
  }
  ticks.forEach(([k,t],j)=>s+=txt(x(k),h-11,t,j===0?'start':j===ticks.length-1?'end':'middle'))
  ref.forEach(([v,c])=>s+=line(x(sep),y(v),x1,y(v),c,'3 5'))
  lines.forEach(([ps,c,w,d=''])=>s+=`<polyline stroke="${c}" fill="none" stroke-width="${w}" stroke-linejoin="round" stroke-dasharray="${d}" points="${ps.map(([j,v])=>x(j)+','+y(v)).join(' ')}"/>`)
  dots.forEach(([j,c,color,r,open])=>s+=`<circle cx="${x(j)}" cy="${y(c)}" r="${r}" fill="${open?'white':color}" stroke="${open?color:'white'}" stroke-width="${open?2:1}"><title>${kind==='paths'&&j>sep?'T+'+(j-sep):data.prices.filter(v=>v[0]<=d0.day.d).at(j-(kind==='paths'?sep+1:points.length))?.[0]} · ${px(c)}</title></circle>`)
  zones.forEach(([j,v,k])=>s+=txt(x(j),y(v)+((k%2===1)===(d0.g[i].dir===1)?17:-9),k,'middle','#805a12'))
  return `<svg class="wd-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="${caption}">${s}</svg>`
}

function nestedStory(data,z,k){
  const g=z.g[k],parent=z.g[k+1]
  if(!g)return '此级别没有合格端点，先看更小一级。'
  const pts=data.pivots[k].slice(0,g.n),last=pts.at(-1),prev=pts.at(-2)
  const seg=k>0?data.segments[k-1][g.n-2]:null
  let text=`${degree[k]}从 ${last[0].slice(5)} 的 <b>${px(last[1])}</b> 开始${dir(g.dir)}，该点到 ${last[2].slice(5)} 才确认。`
  if(seg&&prev){
    text+=`此前 ${prev[0].slice(5)} 至 ${last[0].slice(5)} 的一段含 ${seg[0]} 个${degree[k-1]}。`
    text+=seg[1]?`其中 ${seg[1].slice(5)} 起的最后五段符合推进浪端点规则。`:'最后五段未满足完整推进结构。'
  }
  if(parent&&parent.dir===-g.dir&&parent.ext[0]===last[0]&&parent.phase==='first'){
    const origin=data.pivots[k+1][parent.n-1]
    const frac=(z.q.p-last[1])/(origin[1]-last[1])
    text+=`<br><b>保留 2 / B 浪假设。</b>${degree[k+1]}从 ${origin[0]} 的 ${px(origin[1])} 开始${dir(parent.dir)}，目前回撤 ${fmt(frac*100,1)}%。${g.dir>0?'收回':'跌回'} ${px(origin[1])} 时，原第 1 浪假设失效。`
  }else if(parent){
    text+=`${degree[k+1]}仍${dir(parent.dir)}，${g.dir===parent.dir?'两级同向。':'两级方向相反，局部转折不能确认大级别反转。'}`
  }
  return text
}
function detailFrame(z,w){
  function frame(t,f){
    if(!f)return []
    return f.cs.map(([key,s,yes,no,guard,hit,bad],i)=>[i?'备选':t,`${f.d}<small>可用 ${f.a}</small>`,({BOX:'区间',EXT:'延伸'})[key]||key,dir(s),px(yes),px(no),px(guard),bad?'失效 '+bad:hit?'触发 '+hit:'等待收盘',divTag(f.v)])
  }
  return `<details class="wd-more"><summary>日周主浪型与备选浪型 · 确认价、失效价及动能背离</summary>`+table(['局部计数','收盘日','编号','方向','确认价','失效价','另一失效界','状态','RSI 背离'],[...frame('日线主案',z.day),...frame('周线主案',w)])+
  note('本表保留原有的局部日周计数。已触发是历史记录。主案和备选有各自的失效条件，不能直接外推到上一级。未形成计数时改看区间，不足两个收盘则留空。')+'</details>'
}
function implications(data,z){
  const g=z.g[1],parent=z.g[2]
  if(!g||!parent)return ''
  const current=data.pivots[1][g.n-1],origin=data.pivots[2][parent.n-1]
  if(parent.dir===-g.dir&&parent.ext[0]===current[0]&&parent.phase==='first'){
    const up=g.dir===1
    const step=up?g.hi:g.lo,turn=up?g.lo:g.hi
    const validate=up?parent.hi:parent.lo,cont=up?parent.lo:parent.hi
    const high=up?'高':'低',low=up?'低':'高'
    const ratio=(g.ext[1]-current[1])/(origin[1]-current[1])
    return note(`<b>怎样区分反弹与反转</b>　从 ${px(current[1])} 出发的${up?'反弹':'回调'}最多回撤前段的 ${fmt(100*ratio,1)}%。${up?'涨到':'跌到'} ${px(step)} 只延伸中浪，${up?'上到':'下到'} ${px(validate)} 才能确认大浪${low}点。反方向若先到 ${px(turn)}，锁定中浪${high}点。随后再${up?'下破至':'上破至'} ${px(cont)}，才增强${up?'向下':'向上'} 3 / C 的解释。沿途若刷新极值，转折价要重算。`)
  }
  const change=g.dir===1?'跌至 '+px(g.lo)+' 锁定中浪高点':'升至 '+px(g.hi)+' 锁定中浪低点'
  return note(`<b>怎样区分局部与整体</b>　${change}。大浪仍在${dir(parent.dir)}，需要${parent.dir===1?'跌至 '+px(parent.lo)+' 锁定高点':'升至 '+px(parent.hi)+' 锁定低点'}。${g.dir===parent.dir?'两级同向，局部转折后仍需观察更大一级的边界。':'中浪和大浪分歧，先看哪一侧的收盘条件得到满足。'}以上条件随运行极值更新。`)
}
function quickTest(data,day){
  const rows=data.test.filter(t=>t[1]<=day&&t[2]===10)
  if(!rows.length)return '暂无本品种已到期的 10 日历史样本。'
  const rate=k=>fmt(100*rows.filter(t=>(t[4]-t[3])*(t[k]-t[3])>0).length/rows.length,1)+'%'
  return `本品种 10 日回放 ${rows.length} 次，方向命中 ${rate(6)}，对照 ${rate(8)}。`
}
function forecast(x,data){
  const z=data.rows[x.d],g=z.g[focus],q=z.q,p=q.p,b=q.b
  const w=data.weekly[z.w],left=nestedStory(data,z,focus),mid=z.g[1]
  const heads=['Minor','Intermediate','Major']
  const desc=`${mid?'冻结当天中浪的上下界':'中浪尚未形成，临时使用两倍日波动上下界'}，按未来 <b>5 个收盘</b> 首先触及哪一侧分组。各线为该组后续每日价格中位数，沿用同一组直到第 20 日。`
  const leg=(c,t)=>`<span><i style="background:${c}"></i>${t}</span>`
  const a=box(row('<h3>Nested waves <small>· 浪级拆解</small></h3>',seg(degree,focus,'focus'))+
    graph('wave',data,z,focus)+`<div class="wd-legend">${leg(mk[focus],heads[focus])}${focus?leg(mk[focus-1],heads[focus-1]):''}${leg('#97b0c9','Close')}<span>◯ Provisional</span></div>`+note(left))
  const right=box(row('<h3>Conditional paths <small>· 三条价格路径</small></h3>',tag('80 个样本 · '+q.n+' 个市场'))+
    graph('paths',data,z,focus)+`<div class="wd-legend">${names.map((n,i)=>leg(cols[i],n.split(' · ')[1]+' '+q.t[0][4][i]+'/80')).join('')}</div>`+
    note(desc+`先上破 ${px(b[0])} 有 ${q.t[0][4][1]} 例，先下破 ${px(b[1])} 有 ${q.t[0][4][2]} 例。<b>样本占比不能当作胜率。</b><br>${quickTest(data,x.d)}`))
  let pathrows=names.map((t,j)=>{
    const a=q.lines[j],rule=['均未触及','先收 ≥ '+px(b[0]),'先收 ≤ '+px(b[1])][j]
    return [`<b style="color:${cols[j]}">${t}</b>`,rule,q.t[0][4][j]+' / 80',...hs.map(h=>a?num(a[h-1])+' <small>'+diff(a[h-1],p)+'</small>':'样本不足')]
  })
  pathrows.push(['全部样本','不分路径','80 / 80',...q.t.map(t=>`<b>${num(t[1])}</b><small>${num(t[0])} – ${num(t[2])}</small>`)])
  const tabs=box(row('<h3>情景收盘参考</h3>','<small>按首触分组 · 全样本下方为 P10 – P90</small>')+
    table(['路径','前 5 日条件','历史例数','第 5 日','第 10 日','第 20 日'],pathrows)+
    note('基准路径指前五日留在区间内。上下破指首先触及该边界，触发后仍可能折返。虚线为冻结的价格边界，蓝底为未来区间。每组至少 8 例才绘线。区间只描述历史相似样本的分布。')+
    `<details class="wd-more"><summary>各期限首先触及哪条线 · 相似样本与对照</summary>`+table(['期限','区间内','先上破','先下破','对照区间内','对照先上破','对照先下破'],q.t.map((r,i)=>[hs[i]+' 日',...[...r[4],...r[5]].map(v=>v+' / 80')]))+note('这里分别统计截至第 5、10、20 个收盘的首触次数。上图的三条线始终按前 5 日划组。对照在选样本时不使用波段特征。')+'</details>')
  const rows=[2,1,0].map(i=>{
    const t=z.g[i]
    if(!t)return [degree[i],'样本不足',...Array(6).fill('—')]
    const anchor=data.pivots[i][t.n-1],seg=i?data.segments[i-1][t.n-2]:null
    return [degree[i],state(t),px(anchor[1])+`<small>${anchor[0]}</small>`,anchor[2],px(t.ext[1])+`<small>${t.ext[0]} · 未锁定</small>`,px(t.hi)+'<small>'+(t.dir>0?'上行延伸':'低点确认')+'</small>',px(t.lo)+'<small>'+(t.dir>0?'高点确认':'下行延伸')+'</small>',seg?`${seg[0]} 段`+(seg[1]?'<small>尾部五浪候选</small>':''):'—']
  })
  const struct=box(row('<h3>各级转折条件</h3>',tag('日周 · '+resonance[x.b[1]]))+
    table(['级别','运行中','已锁定起点','确认日','运行极值','上方收盘 ≥','下方收盘 ≤','上段分解'],rows)+
    implications(data,z)+
    note(`实心点是已确认端点，空心点和虚线会随新收盘移动。左图浅蓝底代表最近完整一段。${g?'当前所选'+degree[focus]+'的反向确认幅度为 '+fmt(g.cut,2)+'%（对数变动）。':''}切换浪级只改变左图，右图与核验始终固定中浪边界。`)+detailFrame(z,w))
  return `<div class="wd-grid wd-metrics">${stat('最新收盘 · '+x.d,px(p),x.a.unit)}${stat('上方观察 ≥',px(b[0]),diff(b[0],p)+(mid?.dir===1?' · 反弹延伸':mid?' · 确认低点':''))}${stat('下方观察 ≤',px(b[1]),diff(b[1],p)+(mid?.dir===1?' · 确认高点':mid?' · 下行延伸':''))}${stat('CTA 净仓 · '+({ 'Price model':'价格模型','Report anchor':'报告锚定','Weekly adjusted':'周报调整'}[x.m.basis]||'待补'),delta(x.m.p),Number.isFinite(x.m.d)?'日变动 '+signed(x.m.d,2)+' pp':'暂无可比仓位')}</div>`+
    `<div class="wd-pair">${a}${right}</div>`+struct+tabs
}
function confluence(x,data,items){
  const {m,r,v}=x,z=data.rows[x.d],b=z.q.b
  const act=t=>t?`${cn[action(m.p,t[1])]}至 ${delta(t[1])}`:'未给出阈值'
  const side=[m.u,m.l].map((t,j)=>{
    const gap=t?(t[0]-b[j])*(j?-1:1):null
    return [j?'向下':'向上',px(b[j]),t?px(t[0]):'—',act(t),gap==null?'—':t[2]?'平收已满足':gap===0?'同价':gap>0?'波段在先':'仓位在先',t?fmt(Math.abs(gap)/r.close*100,3)+'%':'—']
  })
  const cur=z.g[1]?.dir
  let read=cur&&Number.isFinite(m.p)?'中浪'+dir(cur)+'，估算净仓'+(m.p>0?'偏多':m.p<0?'偏空':'中性')+'。':''
  if(cur&&Number.isFinite(m.d))read+=cur*m.d>0?'当天仓位变化与中浪同向。':cur*m.d<0?'当天仓位变化与中浪相反。':'当日仓位持平。'
  const badges=marks(v)
  return box(row(`<h2>${title(x.a)} · 收盘条件对照</h2>`,`<small>${x.d} · ${px(r.close)} ${x.a.unit}</small>`)+
    `<div class="wd-grid wd-metrics">${stat('CTA 净仓',delta(m.p),Number.isFinite(m.d)?signed(m.d,2)+' pp':'—')}${['一级 · 早期预警','二级 · P2 确认','三级 · 翻向预报'].map((l,j)=>stat(l,badges[j],v?.since?.[['early','confirm','near'][j]]?'自 '+v.since[['early','confirm','near'][j]]:v?.x?.missing?'数据不足':v?.x?.review?'需复核':'未触发')).join('')}</div>`+
    table(['方向',z.g[1]?'中浪边界':'波动参考','CTA 关键收盘','到达 CTA 价后的动作','从现价出发','价差 / 收盘'],side)+
    note(read+'这里比较同一收盘截面上的门槛距离，假设价格沿一侧移动。实际跳空可同时越线，次日模型也会重算。CTA 门槛只对应下一次收盘，不能把 20 日路径直接当作资金流。')+
    `<a href="#warnings">查看原三级预警 →</a>`)+
    box(row('<h3>全品种联合观察</h3>',`<small>中性区间 ±${$('pBand').value} · 箭头指向预警方向</small>`)+table(['品种','收盘日','中浪','CTA 净仓','日变动 pp','一级','二级','三级','已翻向','状态'],items.map(({a,b,v,r,d,m})=>[btn(a.symbol,title(a)),d||'—',status(b?.[0][1]),delta(m.p),signed(m.d,2),...marks(v),arrow(v?.actual),!r||v?.x.missing?'数据不足':v.x.review?'需复核':v.actual?'已翻向':b?.[0][1]&&m.d?b[0][1][0]*m.d>0?'变动同向':'变动反向':'—']))+note('波段和仓位均依赖价格，方向相同并不构成独立验证。变动同向仅比较中浪方向与当日净仓变化，原三级预警没有加入波浪信号。'))
}

function audit(report,x,items,day){
  const allowed=new Set(items.map(x=>x.a.symbol))
  const match=k=>allowed.has(k)&&(scope==='ALL'||scope===k)
  const filter=t=>t.filter(a=>match(a[0])&&a[2]<=day)
  const test=filter(report.test),live=filter(report.marks)
  const saved=report.saved.filter(a=>match(a[0])&&a[1]<=day)
  function values(arr){
    const n=arr.length
    if(!n)return ['0',...Array(7).fill('—')]
    const mean=f=>arr.reduce((s,r)=>s+f(r),0)/n
    const rate=f=>fmt(100*mean(f),2)+'%'
    const acc=k=>rate(a=>(a[5]-a[4])*(a[k]-a[4])>0)
    return [n,`<b>${acc(7)}</b>`,acc(9),rate(a=>a[10]===a[11]),rate(a=>a[10]===a[12]),rate(a=>a[5]>=a[6]&&a[5]<=a[8]),rate(a=>Math.abs(a[5]-a[7])/a[4]),rate(a=>Math.abs(a[5]-a[9])/a[4])]
  }
  const headers=['样本数','方向命中','对照方向','首触命中','对照首触','区间覆盖','价格误差','对照误差']
  const result=rs=>table(['交易日',...headers],hs.map(h=>['T + '+h,...values(rs.filter(a=>a[3]===h))]))
  const r=idx.train.filter(a=>a[0]<=Number(day.slice(0,4))).at(-1)
  const key=scope==='ALL'?'筛选内全部市场':title(x.a)
  const pooled=hs.map(h=>test.filter(a=>a[3]===h))
  const wins=pooled.filter(t=>t.length&&t.reduce((sum,a)=>sum+Number((a[5]-a[4])*(a[7]-a[4])>0)-Number((a[5]-a[4])*(a[9]-a[4])>0),0)>0).length
  const end=report.differences.filter(a=>match(a[0])&&a[1]<=day).length
  return box(row('<h2>逐年向前检验 · 历史回放</h2>',seg(['筛选内全部',name(x.a.symbol)+' · '+x.a.exchange],scope==='ALL'?0:1,'scope'))+
    `<p class="wd-sub">${key} · 2022 年起至 ${day} 已到期样本 · 每市场每 20 个收盘取一次</p>`+
    result(test)+note(`加入波段特征后，方向命中率在 ${pooled.filter(a=>a.length).length} 个可比期限中有 ${wins} 个超过对照。对照只按 5 日和 20 日动量、20 日波动率选邻居，沿用同一组中浪门槛。两者均不含 CTA 仓位输入。`)+
    `<details class="wd-more"><summary>展开逐年表现与训练样本</summary>`+table(['年度','训练数','最晚标签日','期限',...headers],idx.train.filter(a=>a[0]<=Number(day.slice(0,4))).flatMap(([y,n,e])=>hs.map(h=>[y,n,e,h,...values(test.filter(v=>+v[1].slice(0,4)===y&&v[3]===h))])))+'</details>')+
    box(row('<h2>上线后前瞻记录</h2>',tag('独立于历史回放'))+
    `<div class="wd-grid wd-metrics">${stat('已冻结市场日',saved.length,'含首次基准 '+saved.filter(x=>x[3]).length+' 条')}${hs.map(h=>stat('T + '+h+' 已到期',live.filter(a=>a[3]===h).length,'未核验 '+(saved.length-live.filter(a=>a[3]===h).length))).join('')}</div>`+
    (live.length?result(live):note('所选范围尚无已到期的上线记录，暂不计算胜率。历史回放不计入前瞻效果。'))+
    `<details class="wd-more"><summary>最近冻结记录 · 按收盘日筛选</summary>`+
    table(['市场','收盘日','记录时间（UTC）','起点','收盘','上界','下界','5 日中位','10 日中位','20 日中位'],saved.slice().sort((a,b)=>b[1].localeCompare(a[1])).slice(0,66).map(a=>[a[0],a[1],a[2].slice(0,19).replace('T',' '),a[3]?'基准':'新增',...a.slice(4).map(num)]))+'</details>'+
    note(`线上刷新时只冻结各市场的最新预测，不补造错过的预测日。按首次记录的后续收盘核验，间隔异常时保留为未核验。当前可见的行情修订或补录有 ${end} 条。`))+
    box(row('<h3>逐市场历史结果</h3>',seg(['5 日','10 日','20 日'],hs.indexOf(term),'term'))+
    table(['品种',...headers],items.map(({a})=>[btn(a.symbol,title(a)),...values(report.test.filter(t=>t[0]===a.symbol&&t[3]===term&&t[2]<=day))]))+
    note('此表列出上方板块和交易所筛选内的全部市场。方向按全样本中位价与起点之差判断，持平计未中。首触按各期限内“区间内、先上破、先下破”的众数判断，同票依上述次序选取。区间覆盖指实际收盘落在 P10 至 P90 之间。价格误差为绝对误差除以起点价格的均值。'))
}
const rules=`<details id="waveRules" class="panel wd-more"><summary>方法与局限 · 怎样读这份预测</summary><div class="wd-rule">
<div><b>01　确认与时间</b><p>只用收盘。先积累 20 个收益，再取最近至多 60 个日对数收益绝对值的中位数 × 1.4826，最低 0.5%。子、中、大浪依次乘 1.5、6、12。阈值随运行极值更新，确认方向反转时锁定旧极值。父级端点必须已在下一级确认。极值日画点，确认日才允许使用。</p></div>
<div><b>02　浪型只是假设</b><p>同一级别的上下端点先后扩出前一区间时，暂记 1 / A。反向一段未越起点时保留 2 / B，后续越过首段极值才支持 3 / C。父级仍在 1 / A 而中级已确认其极值时，可提前观察 2 / B。五浪只检验连续端点的回撤、不重叠、延伸及第三段非最短等约束，未覆盖全部复杂调整。</p></div>
<div><b>03　日周关系和背离</b><p>保留局部日线 20 日波动 × 1.5 与周线 8 周波动 × 1.15，周线到下一周首个交易日才可见。最近端点确认后 10 根内、未失效、日周同向且末段均为 2、4、5 或 C 时记共振。RSI(14) 在相邻同侧转折处与价格反向记背离。日周编号与上面的三档日线波幅独立。</p></div>
<div><b>04　条件曲线</b><p>从 2017 年起每市场每 20 个收盘取样。每年仅纳入此前已走完 20 日的样本。以标准化动量、波动及三级方向、幅度、回撤、已确认时长做欧氏距离，取最近 80 例，按本期波动重缩历史累计对数收益。折线是各时点中位数，可能没有任何一条真实路径恰好如此。</p></div>
<div><b>05　核验和偏差</b><p>按各市场有效收盘数计时。5、10、20 日若跨超过 18、27、43 个自然日则暂不计。检验来自当前可得历史，包含换月、数据修订及跨市场相关性，不能等同当时实盘。价格预测不使用周报、Kpler 或预警。尚无扣除交易成本的收益验证。</p></div>
<div><b>06　图例与来源</b><p>Close 为收盘，Minor / Intermediate / Major 表示子、中、大浪，Provisional 是运行极值，Now 为当日。Base、Bull、Bear 依次为区间内、先上破和先下破。历史行情来自CTA 暖机行情与当前已发布的收盘快照。pp 为仓位百分点。随 CTA 收盘快照更新，由代码自动计算，未连接模拟盘。</p></div>
</div></details>`
let choice=null,subset=0,hold=1
const cn56=['二浪结束，三浪续推','B 浪延伸','五浪后趋势反转','区间整理']
const short56=['三浪续推','B 浪延伸','趋势反转','区间整理']
const en56=['Wave III','Wave B','Reversal','Range']
const clue=[
 ['突破前同向极值','末端有五段推进','最大回撤 23.6%–78.6%','自回撤峰退回至少 1σ','子浪重回原方向'],
 ['小级别确认极值','最大回撤在 0–61.8% 内','子浪延续回撤','中浪延续回撤','极值后至少两次子浪转折'],
 ['末端有五段推进','次低抬升或次高下移','中浪延续回撤','最大回撤达到 38.2%','五日反向变动达到 2σ'],
 ['五日变动小于 1σ','二十日变动小于 2σ','极值后至少两次子浪转折','子浪和中浪分歧','十日振幅小于 3σ']]
const rf56=['23.6%','38.2%','50%','61.8%','78.6%','1.000×','1.618×']
const copper=['CU0','CAD','HG']
const codeDir=(j,c)=>j===3?0:j===0?-c:c
const sign56=s=>s>0?'≥ ':s<0?'≤ ':''
const briefLabel=b=>!b?'等待结构':b[0].length?b[0].map(j=>arrow(codeDir(j,b[2]))+' '+short56[j]).join(' / '):'暂无领先'
const rate56=(n,k)=>k?fmt(100*n/k,1)+'%':'—'
const time56=q=>q?.length?`${q[0]}–${q[2]} 日`:'样本不足'
const subtxt=t=>`<small>${t}</small>`
function levelsChart(z,data,x,j){
  const base=data.prices.filter(p=>p[0]<=x.d)
  const oi=base.findIndex(p=>p[0]===z.o[0])
  const series=base.slice(Math.max(0,Math.min(oi-3,base.length-50)))
  const p=x.r.close,[trigger,fail,goal]=z.pr[j]
  const values=series.map(r=>r[1]),match=[trigger,fail,goal],enabled=z.active[j]
  const W=730,H=316,x0=86,xe=477,top=29,yb=278
  const refs=[[z.o[1],'100%',0],...[...z.lad].map((a,i)=>[a,rf56[i],0]),[z.e[1],'0%',0]]
  if(j===0&&enabled&&goal)refs.push([goal,'1.0x',1])
  if(j===3)refs.push([trigger,'Low',1],[fail,'High',1])
  if(enabled&&j<3){
    for(let i of [0,1,2]){
      const val=match[i]
      const near=refs.find(v=>Math.abs(v[0]-val)<(Math.abs(z.o[1]-z.e[1])*.004))
      if(near)near.splice(0,3,val,['Trigger','Invalid','Target'][i],[1,2,3][i])
      else refs.push([val,['Trigger','Invalid','Target'][i],[1,2,3][i]])
    }
  }
  const min=Math.min(...values,...refs.map(v=>v[0])),max=Math.max(...values,...refs.map(v=>v[0])),pad=(max-min)*.085
  const y=v=>yb-(yb-top)*(v-min+pad)/(max-min+2*pad)
  const dx=i=>x0+(xe-x0)*i/Math.max(1,values.length-1)
  const text=(a,b,t,c='#4e6984',anchor='start',weight=450)=>`<text x="${a}" y="${b}" fill="${c}" font-weight="${weight}" text-anchor="${anchor}">${t}</text>`
  const ln=(x1,y1,x2,y2,c,dash='',wt=1)=>`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-dasharray="${dash}" stroke-width="${wt}"/>`
  const line=values.map((v,k)=>[dx(k),y(v)].join(',')).join(' ')
  let svg=text(x0,16,`${x.a.name} · ${x.a.exchange} · ${x.a.unit}`,'#173958','start',650)+text(W-10,16,'Close levels','#536c88','end')
  const ey=dx(series.findIndex(t=>t[0]===z.e[0]))
  svg+=`<rect x="${ey}" y="${top}" width="${xe-ey}" height="${yb-top}" fill="#eef6ff"/>`
  for(let i=0;i<5;i++){
    const v=min+(max-min)*i/4
    svg+=ln(x0,y(v),xe,y(v),'#dfebf5')+text(x0-10,y(v)+4,num(v),'#4e6984','end')
  }
  const colors=['#6381a0','#006ed3','#b64a33','#007a65']
  const sorted=refs.sort((a,b)=>b[0]-a[0]),gp=20
  let last=top-gp
  for(const [k,[price,lab,clr]] of sorted.entries()){
    const cy=y(price),ny=Math.min(yb-(sorted.length-1-k)*gp,Math.max(last+gp,cy)),c=colors[clr]
    last=ny
    svg+=ln(clr?x0:ey,cy,xe+11,cy,c,clr?'5 4':'2 6',clr?1.5:.8)+ln(xe+11,cy,xe+33,ny,c)+text(xe+40,ny+4,lab,c,'start',clr?700:500)+text(W-10,ny+4,px(price),c,'end',clr?700:500)
  }
  svg+=`<polyline stroke="#164d83" stroke-linejoin="round" stroke-width="2.2" fill="none" points="${line}"/>`
  for(const [period,nm,col] of [[z.o,'Origin','#37577e'],[z.e,'Extreme','#0072c7'],[z.peak,'Pullback','#94630d'],[[x.d,p],'Close','#062d57']]){
    const i=series.findIndex(t=>t[0]===period[0])
    svg+=`<circle cx="${dx(i)}" cy="${y(period[1])}" fill="${col}" stroke="white" stroke-width="1.6" r="5"><title>${nm} · ${period[0]} · ${px(period[1])}</title></circle>`
  }
  for(const q of [0,.5,1]){
    const i=Math.round(q*(series.length-1))
    svg+=text(dx(i),H-11,series[i][0].slice(2),'#4e6984',q===0?'start':q===1?'end':'middle')
  }
  return `<svg class="wd-svg target-map" viewBox="0 0 ${W} ${H}" role="img" aria-label="Closing prices, retracement levels and active trigger">${svg}</svg>`
}
function leadingPanel(z,j){
  const a=z.analog[j]
  const cat=z.top.length===1?'独立领先':z.top.length?'并列观察':'暂无领先'
  return box(row('<h3>候选浪型 <small>· 点击查看条件</small></h3>',tag(cat))+
    `<div class="rank56">${[0,1,2,3].sort((a,b)=>Number(z.active[b])-Number(z.active[a])||z.sc[b]-z.sc[a]||a-b).map(i=>{
      const delta=z.reset?'换段':z.delta?.[i]==null?'—':z.delta[i]===0?'持平':signed(z.delta[i],0)+' 项'
      return `<button data-hyp="${i}" aria-pressed="${i===j}"><span>${cn56[i]} ${z.top.includes(i)?'<em>领先</em>':''}<small>${en56[i]} · ${z.active[i]?dir56(i,z.c):'暂不计入'}</small></span><span class="meter56">${Array.from({length:5},(_,a)=>`<i class="${a<z.sc[i]?'met':''}"></i>`).join('')}</span><b>${z.sc[i]}/5</b><small>${delta}</small></button>`
    }).join('')}</div>`+
    `<div class="clues56">${clue[j].map((v,i)=>`<span class="${z.bits[j]&(1<<i)?'yes':''}">${z.bits[j]&(1<<i)?'✓':'○'} ${v}</span>`).join('')}</div>`+
    `<p class="short56">每项符合记 1 分。至少 3 分才能领先，允许并列。右列为较前一收盘变化。<b>得分不代表胜率。</b></p>`+
    (z.active[j]?note(`可比历史中，<b>${a[1]} / ${a[0]}</b> 先确认，<b>${a[3]} / ${a[0]}</b> 达标。`+(j===3?'需持续 20 日留在区间内。':a[4].length?`达标样本的中位用时为 ${a[4][1]} 个交易日。`:'达标不足 8 例，暂不推算时间。')):''))
}
function dir56(j,c){return j===3?'观察上下界':codeDir(j,c)>0?'向上确认':'向下确认'}
function casesTable(z,x,j){
  return box(row('<h3>四种假设的收盘条件</h3>',subtxt('价格按市场步长取整 · 同一组条件冻结 20 日检验'))+
    table(['假设','确认条件','失效条件','首目标 / 维持条件','历史确认','历史达标','达标用时中间 50%'],cn56.map((n,i)=>{
      const [yes,no,tgt]=z.pr[i],s=codeDir(i,z.c),a=z.analog[i]
      const band=px(yes)+' – '+px(no)
      const warn=i===0?'回撤不足 10% 或目标越界':i===1?'常规回撤目标已用尽':'暂无可用目标'
      return [`<button class="wd-pick" data-hyp="${i}">${i===j?'● ':''}${n}</button>`,...(z.active[i]?[i===3?'连续 5 日区间内':sign56(s)+px(yes),i===3?'触及任一边界':sign56(-s)+px(no),i===3?band+subtxt('保持 20 日'):px(tgt)+subtxt(diff(tgt,x.r.close)),a[1]+' / '+a[0],a[3]+' / '+a[0],i===3?'固定 20 日':time56(a[4])]:[warn,'—','—','—','—','—'])]
    }))+note(`从 ${z.coverage} 个市场共选 80 个历史相似样本，各自按当时规则检验。分母只含当时可检验该假设的样本。先触失效界即停止跟踪，目标必须在确认当日或其后达到。B 浪延伸只检验回撤继续，不能据此断定之后一定出现 C 浪。`))
}
function timeBars(z,j){
  const a=z.analog[j],dur=z.duration
  const bars=[[`Trigger`,a[2],`${a[1]}/${a[0]}`],[`Target`,j===3?[20,20,20]:a[4],`${a[3]}/${a[0]}`],[`Turn`,z.mid?dur[2]:[],z.mid?`${dur[1]}/${dur[0]}`:'N/A']]
  const timeScale=t=>116+(t-1)*355/19
  const ticks=[1,5,10,15,20]
  let s=ticks.map(t=>`<line x1="${timeScale(t)}" x2="${timeScale(t)}" y1="10" y2="146" stroke="#dbe8f2"/><text x="${timeScale(t)}" y="168" text-anchor="middle">+${t}d</text>`).join('')
  for(const [i,[l,q,n]] of bars.entries()){
    const y=33+44*i,color=['#0c75d0','#007e6a','#885d9f'][i]
    s+=`<text x="2" y="${y+5}">${l}</text><text x="562" y="${y+5}" text-anchor="end">${n}</text>`
    if(q.length)s+=`<line x1="${timeScale(q[0])}" x2="${timeScale(q[2])}" y1="${y}" y2="${y}" stroke="${color}" stroke-width="9" opacity=".35" stroke-linecap="round"/><circle cx="${timeScale(q[1])}" cy="${y}" r="5.5" fill="${color}"/><text x="${timeScale(q[1])}" y="${y-11}" text-anchor="middle">${q[1]}d</text>`
    else s+=`<text x="118" y="${y+5}">${i===2&&!z.mid?'Not in pullback':'Insufficient events'}</text>`
  }
  return `<svg viewBox="0 0 570 180" class="wd-svg time56" role="img" aria-label="Trading sessions to trigger, target and intermediate turn">${s}</svg>`
}
function levelDetails(z,x,j){
  const a=z.analog[j],du=z.duration,dir=z.c>0?'反弹':'回落'
  return `<div class="wd-pair">`+box(row('<h3>回撤与延伸参考</h3>',subtxt('收盘 '+px(x.r.close)+' '+x.a.unit))+
    table(['比例','参考价','相对收盘','状态'],[...z.lad,...z.ext].map((n,i)=>[rf56[i],px(n),n?diff(n,x.r.close):'—',i<5?(z.c*(z.peak[1]-n)>=0?'区间内已到过':'尚未触及'):z.active[0]&&n?'三浪确认后参考':'暂不适用']))+
    note(`回撤从 ${px(z.e[1])} 向 ${px(z.o[1])} 测量，方向取整到首个满足条件的报价。延伸按 ${px(z.peak[1])} 顺原趋势投射前段长度的 1 或 1.618 倍。峰值变动会改变投射价，远端价位没有到期承诺。`))+
    box(row('<h3>时间窗口 <small>· '+short56[j]+'</small></h3>',subtxt('未来 20 个交易日'))+
    (z.active[j]?timeBars(z,j):note('所选结构暂不具备检验条件。'))+
    note((z.active[j]?`前两行分别为确认和首目标${j===3?'（固定 5 日和 20 日）':''}。`:'')+`圆点为出现事件的样本中位日，横线为中间 50% 的用时，右侧为发生数与可检验数。少于 8 次时不估计分位。`)+
    note(!z.mid?`中浪尚未进入相对原方向的${dir}，暂不估算${dir}结束时间。`:`距极值已经过 ${z.age} 个收盘。${du[0]} 个中浪同样在${dir}的相似样本中，${du[1]} 个在 20 日内确认中浪转折。`+(du[2].length?`这些样本从观察日再等 ${time56(du[2])}，从各自极值起合计 ${time56(du[3])}。`:'')+'这项统计以确认日为准，未转折样本未计入用时。'))+'</div>'
}
function casePage(base,z,x,items){
  if(!z)return box('<h3>暂不计数</h3>'+note('这一天缺少有效的参考段，或回撤已越过起点。先看多浪级预测中的局部转折。'))
  const j=choice??z.top[0]??z.sc.map((v,i)=>i).filter(i=>z.active[i]).sort((a,b)=>z.sc[b]-z.sc[a])[0],p=x.r.close
  const [yes,no,tgt]=z.pr[j],s=codeDir(j,z.c),a=z.analog[j]
  const term=z.c>0?'反弹':'回调'
  const date=t=>t.slice(2).replaceAll('-','/')
  const battle=z.top.length===0?'各假设证据不足':z.top.map(i=>short56[i]).join('、')+(z.top.length>1?'并列':'领先')
  const metrics=z.active[j]?`<div class="wd-grid wd-metrics">${stat(x.d+' · '+x.a.exchange,px(p),`${x.a.unit} · ${name(x.a.symbol)}`)}${stat(j===3?'箱体下界':'确认收盘 '+sign56(s),px(yes),diff(yes,p))}${stat(j===3?'箱体上界':'失效收盘 '+sign56(-s),px(no),diff(no,p))}${stat(j===3?'维持目标':'首目标',j===3?'20 个交易日':px(tgt),a[3]+' / '+a[0]+' 个相似样本达标')}</div>`:note('这条路径暂时没有完整可检验的目标。请选择其他候选。')
  const arc=`${date(z.o[0])} 的 ${px(z.o[1])} → ${date(z.e[0])} 的 ${px(z.e[1])}`
  const touched=z.max>0?`其后${term}最多达到 ${fmt(z.max*100,1)}%，当前为 ${fmt(z.r*100,1)}%。`:'当前仍在刷新原方向极值。'
  const safety=z.five?`从 ${z.five} 起的局部五段符合推进约束，大级别是否反转仍待确认。`:'在这一段末端没有识别到已确认的完整五子浪。'
  let chart=box(row(`<h3>Price map <small>· ${title(x.a)}</small></h3>`,tag((z.level===2?'大浪':'中浪')+' · '+(z.full?'已锁定两端':'极值可更新')))+levelsChart(z,base,x,j)+
    note(`<b>${arc}</b>。${touched}${safety}`)+`<p class="short56">蓝色为确认价，砖红色为失效价，绿色为首目标。浅蓝区从极值日开始。区间假设以两侧蓝线为界。</p>`)
  const hist=base.test.filter(t=>t[1]<=x.d&&t[2]===10)
  const links=items.filter(q=>copper.includes(q.a.symbol))
  const metals=copper.includes(x.a.symbol)&&links.length>1?`<div class="copper56">${links.map(({a,d})=>`<button data-select="${a.symbol}" class="${a.symbol===x.a.symbol?'current':''}"><strong>${a.exchange} · ${a.symbol}</strong> ${briefLabel(brief56[a.symbol]?.[d])}<small>${d||'—'}</small></button>`).join('')}</div>`:''
  const cue=j===3?`接下来连续五日收盘须留在区间内，触及任一边界即失效。`:j===0?'观察回撤是否结束并重新突破原极值。突破只支持原方向延续，不能区分第三浪和 C 浪。':j===1?'观察回撤能否越过此前的极点。第二浪和 B 浪在这一阶段可能走出相同的价格路径。':'深度回撤只表明反转条件增强，仍要看后续能否收复原趋势起点。'
  return `<div id="case56">`+row(`<h2>${battle} <small> · ${title(x.a)} · ${short56[j]}情景</small></h2>`,`<small>当日冻结 · 未来 20 个交易日内核验</small>`)+metrics+`<div class="pair56">${chart}${leadingPanel(z,j)}</div>`+
    box(row(`<h3>${cn56[j]}</h3>`,`<button class="wd-pick" data-tabwd="5">查看历史核验 →</button>`)+
      note(cue+(z.active[j]?`在 ${a[0]} 个相似样本中，${a[1]} 个先确认，${a[3]} 个达到首目标。`:'当前未具备该假设所需的价格条件。')+'各路径可能先后成立，结构分不能相加为概率。')+metals)+
    casesTable(z,x,j)+levelDetails(z,x,j)+method56+'</div>'
}
const method56=`<details class="wd-more panel" id="rules56"><summary>浪型与目标如何计算 · 展开假设、时间窗口和回测规则</summary>
<div class="wd-rule">
<div><b>01　参考段</b><p>沿用原先三档日线波动识别的端点。优先采用最近的大浪起点至运行极值。若当前处于上一段突破后的 2 / B 调整，则沿用该突破段。大浪极值超过 126 个收盘、或曾穿越起点时退回中浪。回撤到达或越过参考段起点时不再沿用该假设。上方日期筛选使用当时可知数据。</p></div>
<div><b>02　结构分与收盘线</b><p>右侧列出每种假设的五项条件，等权打分。σ 为近 20 个日对数收益的均方根，最低 0.25%。三浪续推要求曾回撤至少 10%，再越过原极值一个报价步长。B 浪确认需越过前期回撤峰并至少收复 23.6%，首目标为下一个回撤位。趋势反转至少收复 61.8% 并突破回撤峰，同价时再取下一档，首目标为原起点或 127.2%。区间采用起算价上下 1.5σ。</p></div>
<div><b>03　时间和样本</b><p>每市场从 2017 年起每 20 个收盘取样。预测年度开始前，样本必须已走完后续 20 日。将上涨与下跌镜像对齐，按回撤深度、原段相对幅度、极值年龄、子中浪方向、五日动量和四个结构分的欧氏距离取 80 例。除掉相应假设不适用的案例。个别时间统计仅覆盖 20 日内发生的事件，长周期样本被截断。</p></div>
<div><b>04　同日起点比较</b><p>每 20 个收盘取一次，按各市场实际收盘序列核验。只有可检验、至少 3 分且唯一领先的方向假设才报方向。区间、并列、证据不足视为不报方向。方向用期末相对于起点价格，持平记未中。旧模型取原三档波段相似样本中位方向。对照仅用动量和波动。首目标允许确认日跳过门槛同时达到，先失效则停止。</p></div>
<div><b>05　比例的增量</b><p>冻结起算日参考段，比较每一比例与上下各偏移原段长度 3% 的两个价位。回撤位要求此前未达到较浅的对照位，延伸位须有可检验的续推结构。原假设先失效即停止。前 15 个收盘中首次触及，五个收盘后相对触及收盘向来路移动才算回转。全样本回转率的分母包括未触及事件，避免高门槛只取少数触及样本。</p></div>
<div><b>06　适用范围</b><p>按本地价档取整，不代表可委托报价。回放使用当前可得行情，换月、行情修订和样本相关性都会影响结果。规则设计已参考历史表现，仍需前瞻验证。未使用 CTA 仓位打分，未计算交易收益。旧路径核验和新版浪型核验分别统计。</p></div>
</div></details>`
const compare56=rows=>{
  const y=rows.filter(v=>v[5]),n=y.length
  const rate=i=>rate56(y.filter(v=>v[i]===v[6]&&v[6]!==0).length,n)
  return [rows.length,n,rate56(n,rows.length),`<b>${rate(5)}</b>`,rate(7),rate(8)]
}
const delta56=(a,b,n)=>n?signed(100*(a-b)/n,2)+' pp':'—'
function testPage(rep,x,items,day){
  const sel=new Set(items.map(v=>v.a.symbol))
  const permitted=k=>sel.has(k)&&(subset===0||subset===1&&k===x.a.symbol||subset===2&&copper.includes(k))
  const visible=rep.test.filter(t=>sel.has(t[0])&&t[2]<=day)
  const t=visible.filter(v=>permitted(v[0])),fib=rep.fib.filter(v=>permitted(v[0])&&v[2]<=day)
  const headline=['可检验','报方向','覆盖率','首位方向','旧模型','动量对照']
  const set=t.filter(v=>v[3]===hs[hold]),signal=set.filter(v=>v[5])
  const hits=i=>signal.filter(v=>v[i]===v[6]&&v[6]!==0).length
  const group=sel.has('CU0')||sel.has('CAD')||sel.has('HG')
  if(!group&&subset===2){subset=0;return testPage(rep,x,items,day)}
  const dist=box(row('<h2>历史回放 · 浪型能否改善方向判断</h2>',seg(['筛选内全部',name(x.a.symbol)+' · '+x.a.exchange,...(group?['铜市场']:[])],subset,'subset'))+
    `<p class="wd-sub">2022 年起至 ${day} 已到期样本。旧模型和对照只在同一批报方向的记录上计算。</p>`+
    table(['期限',...headline],hs.map(h=>['T + '+h,...compare56(t.filter(v=>v[3]===h))]))+
    note(signal.length?`${hs[hold]} 日共报方向 ${signal.length} 次，命中 ${hits(5)} 次。比旧模型 ${delta56(hits(5),hits(7),signal.length)}，比动量对照 ${delta56(hits(5),hits(8),signal.length)}。并列与区间不预测涨跌，覆盖率须与命中率同时看。`:'当前范围暂无到期的方向样本。')+
    `<details class="wd-more"><summary>按起算年份展开 · ${hs[hold]} 日</summary>`+table(['年度',...headline],[...new Set(set.map(v=>v[1].slice(0,4)))].sort().map(y=>[y,...compare56(set.filter(v=>v[1].startsWith(y)))]))+'</details>')
  const cases=box(row('<h3>各假设独立核验</h3>',seg(['5 日','10 日','20 日'],hold,'length56'))+
    table(['假设','得分组','可检验','先确认','首目标达标','达标率','失效收盘','待确认或未达标'],cn56.flatMap((label,j)=>[true,false].map(g=>{
      const r=set.filter(v=>v[9][j]&&(v[10][j]>=3)===g).map(t=>t[9][j])
      const count=i=>r.filter(v=>v[i]>0).length
      return [label,g?'≥ 3 分':'< 3 分',r.length,count(0),count(1),rate56(count(1),r.length),count(2),r.length-count(1)-count(2)]
    })))+note('同一天可有多个假设，先确认后仍可能失效。达标、失效和未决互斥。区间在第 5 日确认，持续到所选期末才达标。各组难度和价格距离不同，不能单看达标率排名。'))
  const ratios=box(row('<h3>回撤与延伸比例是否特殊</h3>',subtxt('固定 20 日核验 · 相邻对照 ±0.03'))+
    table(['比例','符合条件','触及','触及后回转','回转 / 触及','回转 / 全部','邻近对照 / 全部','差额'],rf56.map((key,i)=>{
      const t=fib.filter(v=>v[3]===i),n=t.length,c=j=>t.filter(v=>v[j]).length,h=c(4),a=c(5),other=(c(7)+c(9))/2
      return [key,n,h,a,rate56(a,h),rate56(a,n),rate56(other,n),delta56(a,other,n)]
    }))+note('前 15 日内触及，五日后收盘向来路移动才算回转。例如 38.2% 与 35.2%、41.2% 比较。差额以全部符合条件的起点为分母。触及样本少时，回转占比很容易大幅波动。'))
  const all=box(row('<h3>逐市场 · 同样本方向对照</h3>',seg(['5 日','10 日','20 日'],hold,'length56'))+
    table(['市场',...headline],items.map(({a})=>[btn(a.symbol,title(a)),...compare56(visible.filter(v=>v[0]===a.symbol&&v[3]===hs[hold]))]))+note('这里始终列出上方板块和交易所筛选内的全部市场。点击品种查看最新结构。'))
  const signed=rep.marks.filter(v=>permitted(v[0])&&v[2]<=day)
  return '<div id="test56">'+dist+cases+ratios+box(row('<h3>上线后冻结预测 · 独立于回放</h3>',tag('按实际刷新日记录'))+
    (signed.length?table(['市场','起算日','到期日','期限',...short56],signed.slice(-60).map(v=>[...v.slice(0,4),...v[4].map(o=>!o?'—':o[1]?'达标':o[2]?'失效':o[0]?'确认未达标':'未决')])):note('截至所选收盘日没有已到期的上线后预测。初次基准和后续刷新记录单独存档，历史回放不计入前瞻表现。')))+all+method56+'</div>'
}

async function draw(u,day,selected,model,pick){
  const serial=++seq
  root.innerHTML='<div id="wd-body"><p>正在读取波浪数据…</p></div>'+rules
  if(location.hash==='#waveRules')$('waveRules').open=true
  try{
    idx=await load('index')
    brief56=await load('brief56')
    if(serial!==seq)return
    const items=u.map(a=>info(a,day,model))
    if(!items.length){$('wd-body').innerHTML=box('当前筛选无匹配市场。');return}
    const x=items.find(v=>v.a.symbol===selected)||items[0],key=x.a.symbol
    ctx=x
    if(scope!=='ALL')scope=key
    const refresh=()=>draw(u,day,key,model,pick)
    const menu=row('<div class="wd-seg wd-navigation">'+[0,4,1,2,5,3].map(j=>`<button data-tabwd="${j}" aria-pressed="${tab===j}">${routes[j]}</button>`).join('')+'</div>',tab===0?'':`<label class="wd-select">品种 <select id="wd-market">${items.map(t=>`<option value="${t.a.symbol}" ${t===x?'selected':''}>${title(t.a)}</option>`).join('')}</select></label>`)
    let content
    if(tab===0)content=overview(items)
    else if(tab===5){
      const result=await load('back56')
      if(serial!==seq)return
      content=testPage(result,x,items,day)
    }else if(tab===4){
      const [base,counts]=await Promise.all([load(key),load('p5-'+key)])
      if(serial!==seq)return
      content=casePage(base,counts[x.d],x,items)
    }else if(tab===3){
      const tests=await load('audit')
      if(serial!==seq)return
      content=audit(tests,x,items,day)
    }else if(!x.b)content=box('该日期前没有可用收盘，请选择其他品种或日期。')
    else{
      const data=await load(key)
      if(serial!==seq)return
      content=tab===1?forecast(x,data):confluence(x,data,items)
    }
    $('wd-body').innerHTML='<div id="wd-top">'+menu+'</div>'+content
    if($('wd-market'))$('wd-market').onchange=e=>{choice=null;pick(e.target.value)}
    root.onclick=e=>{
      const el=e.target.closest('button')
      if(!el)return
      const d=el.dataset,y=scrollY
      if(d.tabwd!=null){tab=Number(d.tabwd);choice=null}
      else if(d.hyp!=null)choice=Number(d.hyp)
      else if(d.subset!=null)subset=Number(d.subset)
      else if(d.length56!=null)hold=Number(d.length56)
      else if(d.focus!=null)focus=Number(d.focus)
      else if(d.scope!=null)scope=Number(d.scope)?key:'ALL'
      else if(d.term!=null)term=hs[Number(d.term)]
      else if(d.select){
        choice=null
        if(tab===0||tab===5)tab=4
        else if(tab===3)tab=1
        pick(d.select);requestAnimationFrame(()=>$('wd-top')?.scrollIntoView({block:'start'}));return
      }else return
      refresh().then(()=>window.scrollTo(0,y))
    }
    if(location.hash==='#waveRules'&&!root.hidden)$('waveRules').scrollIntoView()
  }catch(e){resource=null;cache.clear();if(serial===seq)$('wd-body').innerHTML=box('波浪数据暂不可用或与行情版本不一致。请刷新本页后重试。其他 CTA 视图可正常使用。');console.error(e)}
}
return {draw}
})();
