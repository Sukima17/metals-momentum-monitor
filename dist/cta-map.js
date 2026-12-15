const CtaMap=(()=>{
  "use strict";
  const groups=[
    ["Bullish alignment","多头共振","#b2374a","#ffedef"],
    ["Bearish alignment","空头共振","#05785e","#e1f6ef"],
    ["Short-term recovery","短期修复","#995c11","#fff4de"],
    ["Short-term weakness","短期转弱","#385eb0","#edf2ff"],
    ["On axis","临界","#526a87","#eef3f6"]
  ];
  function quadrant([s,,l]){
    if(s===0||l===0)return 4;
    return s>0?(l>0?0:2):(l<0?1:3);
  }
  let resize=()=>{},observer;
  function draw(markets,selected,atDate,model,day,pick){
    const {$,fmt,signed,table}=CtaResearch,host=$("alignmentPlot"),select=$("mapMarket"),trails=$("mapTrails");
    const list=markets.flatMap(a=>{
      const row=atDate(a),h=row?.research?.h;
      if(!h||!h.every(Number.isFinite))return [];
      const prior=CtaContributions.flags(a,row).prior;
      return [{a,h,prior,net:model(row).p,row,q:quadrant(h)}];
    });
    $("mapBody").hidden=!list.length;select.disabled=trails.disabled=!list.length;
    select.replaceChildren(...list.map(({a})=>new Option(a.name+" · "+a.exchange+" · "+a.symbol,a.symbol)));
    const older=list.filter(v=>v.row.date!==day).length;
    $("mapScope").textContent=list.length?"按当前筛选显示 "+list.length+" 个市场"+(older?"，其中 "+older+" 个沿用较早的确认收盘。":"，收盘日 "+day+"。"):"当前筛选下没有足够的期限数据。";
    if(!list.length){resize=()=>{};return}
    const active=list.find(v=>v.a===selected)||list[0];
    select.value=active.a.symbol;
    select.onchange=()=>pick(select.value);
    let current=active;
    function details(v){
      const {a,h,prior,row,net,q}=v;
      const state=groups[q],previous=prior?quadrant(prior):null;
      const direction=h[1]===0?"中期中性":h[1]>0?"中期偏多":"中期偏空";
      const delta=prior?("上次收盘 "+row.prior+" 为"+groups[previous][1]+"，本次"+(previous===q?"仍为":"转为")+state[1]+"。"):"缺少可比前收盘，本次为"+state[1]+"。";
      $("mapInfo").innerHTML='<div class="lab-row" lang="en"><h3>'+a.name+' · '+a.exchange+'</h3><b>'+row.date+'　Net '+signed(net,2)+'%</b></div>'+
        table(["Score","Previous","Current","Change"],["Short","Medium","Long"].map((n,i)=>[n,prior?signed(prior[i],1):"—",signed(h[i],1),prior?signed(h[i]-prior[i],1):"—"]),"lab-table")+
        '<p class="lab-explain">'+delta+direction+'，分数 '+signed(h[1],1)+'。'+(row.date!==day?"该市场当日暂无更新收盘。":"")+'</p>';
    }
    $("mapGroups").innerHTML=groups.map((g,j)=>{
      const members=list.filter(v=>v.q===j);
      if(!members.length&&j===4)return "";
      return '<div style="--group:'+g[2]+'"><b>'+g[0]+' · '+members.length+'</b><div>'+members.map(v=>'<button type="button" data-quadrant="'+v.a.symbol+'" aria-pressed="'+(v===active)+'" aria-label="'+v.a.name+' '+v.a.exchange+'">'+v.a.symbol+(v.row.date!==day?'*':'')+'</button>').join("")+'</div></div>';
    }).join("");
    $("mapGroups").querySelectorAll("button").forEach(b=>b.onclick=()=>pick(b.dataset.quadrant));
    function paint(){
      const w=Math.max(225,host.clientWidth),H=Math.max(336,Math.min(446,w*.73)),L=39,R=w-16,T=47,B=H-66;
      const x=l=>L+(R-L)*(l+100)/200,y=s=>B-(B-T)*(s+100)/200;
      const tx=(u,v,text,c="#52728b",align="middle")=>'<text x="'+u+'" y="'+v+'" text-anchor="'+align+'" fill="'+c+'">'+text+'</text>';
      const seg=(a,b,c,d,color,attr="")=>'<line x1="'+a+'" x2="'+c+'" y1="'+b+'" y2="'+d+'" stroke="'+color+'" '+attr+'/>';
      const point=h=>[x(h[2]),y(h[0])];
      let svg='<svg width="'+w+'" height="'+H+'" role="img" aria-label="Fast and slow trend scores from minus 100 to 100"><defs><marker id="mapArrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path fill="#234f77" d="M0 0 L6 3 L0 6Z"/></marker></defs>';
      for(const [i,u,v] of [[2,L,T],[0,x(0),T],[1,L,y(0)],[3,x(0),y(0)]]){
        svg+='<rect x="'+u+'" y="'+v+'" width="'+(R-L)/2+'" height="'+(B-T)/2+'" fill="'+groups[i][3]+'"/>';
      }
      for(const z of [-100,-50,0,50,100]){
        const color=z===0?"#7797ad":"#c7ddec";
        svg+=seg(x(z),T,x(z),B,color)+seg(L,y(z),R,y(z),color)+tx(x(z),B+16,z)+tx(L-5,y(z)+4,z,"#50708d","end");
      }
      svg+=tx(L,12,"Short score ↑","#163e62","start")+tx((L+R)/2,H-6,"Long score →","#163e62");
      const compact=w<470;
      for(const [i,c,d] of [[2,-50,0],[0,50,0],[1,-50,1],[3,50,1]]){
        svg+=tx(x(c),d?B+36:T-12,compact?["Bullish","Bearish","Recovery","Weakness"][i]:groups[i][0],groups[i][2]);
      }
      const ordered=[...list.filter(v=>v!==current),current];
      for(const v of ordered){
        if(!v.prior||trails.value==="none"||(v!==current&&trails.value!=="all"))continue;
        const [u,b]=point(v.prior),[c,d]=point(v.h);
        svg+='<g opacity="'+(v===current?1:.55)+'">'+seg(u,b,c,d,"#234f77",'stroke-width="1.6" marker-end="url(#mapArrow)"')+
          '<circle cx="'+u+'" cy="'+b+'" r="4" fill="#fff" stroke="#345573" stroke-width="1.5"/></g>';
      }
      for(const v of ordered){
        const [u,b]=point(v.h),focus=v===current;
        const rad=Math.sqrt(12+.48*Math.abs(v.net));
        svg+='<circle data-dot="'+v.a.symbol+'" cx="'+u+'" cy="'+b+'" r="'+rad+'" fill="'+groups[v.q][2]+'" opacity="'+(focus?1:.64)+'" stroke="'+(focus?"#153959":"#fff")+'" stroke-width="'+(focus?2.6:1.15)+'"/>';
      }
      if(current.prior&&trails.value!=="none"){
        const [u,v]=point(current.prior);
        svg+='<circle cx="'+u+'" cy="'+v+'" r="3" fill="white" stroke="#173e5d" stroke-width="1.4" pointer-events="none"/>';
      }
      // Keep true data coordinates even in dense groups; only labels move.
      const taken=[],dots=ordered.map(v=>point(v.h));
      for(const v of ordered.reverse()){
        const [u,b]=point(v.h),width=v.a.symbol.length*7+10;
        for(const [dx,dy] of [[12,0],[-width-12,0],[8,-20],[8,20],[-width-8,-20],[-width-8,20],[10,38],[-width-10,-38]]){
          const l=u+dx,t=b+dy-9;
          if(l<L||l+width>R||t<T||t+18>B||taken.some(([i,j,k])=>l<i+k+2&&l+width+2>i&&t<j+19&&t+19>j))continue;
          if(v!==current&&(compact||dots.some(([p,q])=>p>l-6&&p<l+width+6&&q>t-5&&q<t+22)||t<T+3||t>B-20))continue;
          taken.push([l,t,width]);const c=v===current?"#093b67":groups[v.q][2];
          svg+='<g pointer-events="none">'+seg(u,b,l+(dx>0?0:width),t+9,c,'opacity=".55"')+'<rect x="'+l+'" y="'+t+'" rx="3" width="'+width+'" height="18" fill="'+(v===current?c:"#ffffff")+'" opacity=".96"/>'+tx(l+width/2,t+13,v.a.symbol,v===current?"white":c)+'</g>';
          break;
        }
      }
      host.innerHTML=svg+"</svg>";
      function nearest(e){
        const box=host.getBoundingClientRect();let best=null,dist=18;
        for(const v of list){
          const [u,b]=point(v.h),d=Math.hypot(u-e.clientX+box.left,b-e.clientY+box.top);
          if(d<dist){dist=d;best=v}
        }
        return best;
      }
      host.onpointermove=e=>{if(e.pointerType==="mouse")highlight(nearest(e)||active)};
      host.onclick=e=>{const v=nearest(e);if(v)pick(v.a.symbol)};
    }
    function highlight(v){
      if(current===v)return;
      current=v;details(v);paint();
    }
    host.onpointerleave=()=>highlight(active);
    host.onkeydown=e=>{
      if(e.key==="Enter"){pick(current.a.symbol);return}
      const d={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key];
      if(d){e.preventDefault();highlight(list[(list.indexOf(current)+d+list.length)%list.length])}
    };
    trails.onchange=paint;details(active);paint();resize=paint;
    if(!observer){observer=new ResizeObserver(()=>{if(host.clientWidth)resize()});observer.observe(host)}
  }
  return {draw,quadrant};
})();
if(typeof module!=="undefined")module.exports=CtaMap;
