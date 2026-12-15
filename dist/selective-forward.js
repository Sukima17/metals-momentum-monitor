(() => {
  const keys=['original','overview_method_v1','overview_four_v1'], names=['原规则盘','总览适配盘','四法共识盘'];
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=(v,n=2)=>Number.isFinite(v)?v.toLocaleString('zh-CN',{minimumFractionDigits:n,maximumFractionDigits:n}):'—';
  const pct=v=>Number.isFinite(v)?num(v)+'%':'—';
  function html(x){
    if(x.version!==1 || !keys.every(k=>x.accounts?.[k]))throw Error('三盘回执不完整');
    const act=Boolean(x.common_start), acc=keys.map(k=>x.accounts[k]), err=x.status==='review';
    const row=(s,entries)=>'<tr><th scope="row">'+esc(s)+'</th>'+entries.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
    const metric=(field,fmt)=>acc.map(a=>fmt(a.metrics?.[field]));
    const base=acc.map((a,i)=>a.metrics?num(a.metrics.opening_equity/10000,4):i?'1,000.0000':'待起算');
    return '<p>主连模拟 · 人民币 · 正式账本收盘 '+esc(x.book_day)+'。'+(act?'同期区间：'+esc(x.common_start)+' 收盘至 '+esc(x.comparison_day)+' 收盘。':x.registration?'两盘已登记起始仓，15 日收盘前不计算前向收益。':'尚未共同起算。')+'</p>'+
      (err?'<p class="three-warn">新盘待核：'+esc(x.warning)+'。缺失项不按零计算。</p>':'')+
      '<div class="three-scroll"><table><thead><tr><th>账户 / 指标</th>'+names.map(n=>'<th scope="col">'+n+'</th>').join('')+'</tr></thead><tbody>'+
      row('同期起始权益（万元）',act?base:keys.map(()=> '待起算'))+row(x.registration?'原盘上次收盘 / 新盘开仓扣费后（万元）':'当前权益（万元）',acc.map(a=>Number.isFinite(a.current_equity)?num(a.current_equity/10000,4):'—'))+
      row('同期扣费收益',metric('return_pct',pct))+row('同期最大回撤',metric('max_drawdown_pct',pct))+
      row('累计单边换手',metric('turnover_x',v=>Number.isFinite(v)?num(v)+' 倍':'—'))+
      row('首次触及 20%',acc.map(a=>a.metrics?(a.metrics.first_breach||'未触及'):'未起算'))+
      row('原盘历史总收益',[pct(x.legacy_return_pct),'不承接','不承接'])+'</tbody></table></div>'+
      '<p>原盘保留原三票与末项除波动率。适配盘按首页合格方法；四法盘至少三票同向。两新盘均去掉末项除法。20% 为实盘淘汰线，不是模拟盘强平线。</p>'+
      '<details><summary>查看三盘实持与已冻结目标</summary>'+acc.map((a,i)=>{
        const lots=n=>n===0?'空仓':n>0?'多 '+n+' 手':'空 '+(-n)+' 手';
        if(i&&x.registration)return '<p><strong>'+names[i]+'</strong> · 起始实持（模拟，事后补录）：'+a.positions.map(p=>esc(p.symbol)+' '+lots(p.lots)).join('、')+'。下期未冻结。</p>';
        return '<p><strong>'+names[i]+'</strong> · 实持：'+(a.positions.map(p=>esc(p.symbol)+' '+lots(p.lots)).join('、')||(err&&!a.metrics&&i?'待核':'空仓'))+
        '。下期：'+(a.plans.length?esc(a.plans[0].due)+' 交易日 · '+a.plans.map(p=>esc(p.symbol)+' '+lots(p.target)).join('、'):'未冻结')+'。</p>';
      }).join('')+'</details><details><summary>如何计算同期指标</summary><p>共同起点是两新盘起始仓完成首次盯市的收盘，保留三盘各自的持仓。起始仓盈亏、成本和换手只计入起始段。扣费收益＝期末权益／起始权益−1；最大回撤从共同起点以来逐日权益高点计算。换手按每日成交手数变化绝对值 × 成交价 × 乘数，除以上日权益后逐日累加。三项均不年化；未开始用“—”，真实零值显示为零。</p></details>';
  }
  let last=0,busy=false,flight,readAt=0;
  function read(){
    if(!flight||Date.now()-readAt>=30000){
      readAt=Date.now();flight=fetch('selective-forward.json?ts='+readAt,{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('三盘回执不可用');return r.json()}).catch(e=>{flight=null;throw e});
    }
    return flight;
  }
  async function refresh(){
    const el=document.getElementById('threeData');if(!el||busy||Date.now()-last<30000)return;
    busy=true;try{el.innerHTML=html(await read());last=Date.now()}
    catch{el.textContent='未能读取三盘正式回执；请刷新重试。未将缺数当作空仓或零收益。'}finally{busy=false}
  }
  window.SelectiveForward={refresh,html,read};
})();
