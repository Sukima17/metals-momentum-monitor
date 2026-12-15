// Pure close-by-close diagnostics. The supplied model callback is the existing Tracker estimator.
const PulseCalc=(()=>{
  const finite=Number.isFinite,mean=a=>a.reduce((x,y)=>x+y,0)/a.length;
  const bandSign=(x,b)=>x>=b?1:x<=-b?-1:0;
  const valid=r=>r?.close>0&&finite(r.research?.raw)&&r.research.h?.length===3&&r.research.h.every(finite);
  const pairMap={CU0:['CAD','HG'],AL0:['AHD'],PB0:['PBD'],ZN0:['ZSD'],NI0:['NID'],SN0:['SND'],AU0:['GC'],AG0:['SI'],PT0:['XPT'],PD0:['XPD'],I0:['FEF'],HC0:['HRC']};
  const groupOf=sym=>Object.keys(pairMap).find(k=>pairMap[k].includes(sym))||sym;
  const label=n=>n>0?'Long':n<0?'Short':'Neutral';
  function series(a,day,model,band){
    const rows=[];
    for(const r of a.history){
      if(r.date>day)break;
      if(!valid(r)){rows.push({r,date:r.date,missing:true});continue;}
      const last=rows.at(-1),p=last&&!last.missing&&last.date===r.prior?last:null;
      const m=model(r),{h,raw}=r.research,[s,mid,l]=h.map(x=>bandSign(x,band)),d=bandSign(raw,band);
      const age=p&&p.d===d?p.age+1:1;
      const held=p&&p.d===d?p.start:r.date;
      const left=p&&p.d===d?p.left:!p;
      const block=p?p.block:r.date;
      const seq=p?p.seq+1:1,five=seq>=6?rows.at(-5):null;
      const swing=five?raw-five.raw:null;
      const fade=!!(d&&five&&d*swing<=-15);
      const aligned=d!==0&&s===d&&mid===d&&l===d;
      const stage=!d?(s*l<0||s*mid<0||mid*l<0?'Transition':'Neutral'):
        s===-d?'Countertrend':fade||(!s&&mid===d)?'Cooling':
        age<=3?(left?'In progress':'New trend'):aligned?'Aligned':'Building';
      const same=p&&p.stage===stage&&p.d===d;
      const phaseAge=same?p.phaseAge+1:1;
      const extreme=finite(m.p)&&Math.abs(m.p)>=90?Math.sign(m.p):0;
      const extremeAge=extreme?(p?.extreme===extreme?p.extremeAge+1:1):0;
      const netTurn=!!(p&&finite(m.p)&&finite(p.m.p)&&m.p*p.m.p<0);
      const check=finite(r.priceChange)&&Math.abs(r.priceChange)>=8;
      const base=rows.slice(Math.max(0,rows.length-Math.min(5,seq-1))).reverse().find(v=>v.d&&v.age>=3);
      const old=base?.d||0;
      let event='',severity=0;
      if(old){
        if(d===-old&&age===2){event='Trend flip';severity=4;}
        else if(s===-old&&p.s===-old&&mid===-old&&p.mid===-old){event='S + M risk';severity=3;}
        else if(s===-old&&p.s===-old){event='Short risk';severity=2;}
        else if(s===-old||d===-old){event='First break';severity=1;}
        else if((s===0&&p.s===0)||(five&&old*swing<=-15)){event='Cooling';severity=1;}
      }
      const review=check||(severity>0&&!!p.check);
      const unchanged=!!event&&p?.event===event&&p.old===old;
      const alertAge=event?(unchanged?p.alertAge+1:1):0;
      const alertFrom=unchanged?p.alertFrom:r.date;
      const split=!!(d&&finite(m.p)&&d*m.p<0);
      const score=(review?90:0)+severity*10+(netTurn?6:0)+(split?4:0)+(p&&age===1&&d?2:0);
      rows.push({a,r,date:r.date,m,raw,h,s,mid,l,d,age,start:held,left,block,seq,swing,aligned,stage,phaseAge,
        extreme,extremeAge,netTurn,check,review,old,event,severity,alertAge,alertFrom,split,score,prev:p});
    }
    return {a,rows,latest:rows.at(-1),byDate:new Map(rows.filter(x=>!x.missing).map(x=>[x.date,x]))};
  }
  function pairs(markets){
    const map=new Map(markets.map(m=>[m.a.symbol,m])),out=[];
    for(const [cn,symbols] of Object.entries(pairMap)){
      const domestic=map.get(cn);
      if(!domestic)continue;
      for(const sym of symbols){
        const overseas=map.get(sym);
        if(!overseas)continue;
        const obs=domestic.rows.flatMap(x=>{
          const y=overseas.byDate.get(x.date);
          if(x.missing||!y)return [];
          const delta=x.raw-y.raw;
          const kind=x.d*y.d<0?'Opposite':x.d!==y.d?'One neutral':Math.abs(delta)>=20?'Strength gap':'Aligned';
          return [{x,y,delta,kind,date:x.date}];
        });
        const now=obs.at(-1);
        if(!now){out.push({cn,sym,missing:true});continue;}
        let age=1;
        for(let i=obs.length-2;i>=0&&obs[i].kind===now.kind&&obs[i].x.d===now.x.d&&obs[i].y.d===now.y.d;i--){
          if(obs[i+1].x.block!==obs[i].x.block||obs[i+1].y.block!==obs[i].y.block)break;
          age++;
        }
        out.push({...now,cn,sym,age,obs,proxy:sym==='HRC'});
      }
    }
    return out.sort((a,b)=>Number(!!a.missing)-Number(!!b.missing)||Number(b.kind==='Opposite')-Number(a.kind==='Opposite')||Math.abs(b.delta)-Math.abs(a.delta));
  }
  // Keep a fixed basket within each history comparison. Do not forward-fill foreign closes.
  function breadth(markets,band){
    const active=markets.filter(m=>m.byDate.size);
    if(!active.length)return [];
    const dates=[...active[0].byDate.keys()].filter(day=>active.every(m=>m.byDate.has(day)));
    return dates.map(date=>{
      const obs=active.map(m=>m.byDate.get(date));
      const counts=list=>{
        const groups=new Map();
        for(const o of list){
          const k=groupOf(o.a.symbol);
          if(!groups.has(k))groups.set(k,[]);
          groups.get(k).push(o);
        }
        const votes=[...groups.values()].map(g=>{
          const raw=mean(g.map(v=>v.raw));
          return {name:g.find(v=>v.a.basis==='主连')?.a.name||g[0].a.name,raw,d:bandSign(raw,band),g};
        });
        const n=votes.length,bull=votes.filter(v=>v.d>0).length,bear=votes.filter(v=>v.d<0).length;
        return {n,bull,bear,flat:n-bull-bear,b:n?(bull-bear)*100/n:null,votes};
      };
      return {date,...counts(obs),dom:counts(obs.filter(x=>x.a.basis==='主连')),off:counts(obs.filter(x=>x.a.basis!=='主连')),
        segments:['nonferrous','precious','ferrous','new_energy'].map(k=>counts(obs.filter(x=>x.a.sector===k)))};
    });
  }
  return {series,pairs,breadth,bandSign,valid,label,groupOf};
})();
