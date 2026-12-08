(() => {
  const F=window.StyleFactors;
  if(!F)return;
  const table=document.querySelector('.tc-table');
  const body=table.tBodies[0],date=document.getElementById('smDate');
  const choice=document.getElementById('stageAsset'),wings=document.getElementById('smWing');
  const finite=Number.isFinite;

  function verdict(down,up){
    if(!finite(down)||!finite(up))return '待核';
    if(down>=F.tailCut&&up>=F.tailCut)return '两边都突出';
    if(down>=F.tailCut)return '大跌突出';
    if(up>=F.tailCut)return '大涨突出';
    return '都未增强';
  }

  function wingCell(tr,r,key,day,scale){
    const td=tr.insertCell(),value=r[key]?.[0];
    td.className='tc-'+key;
    if(!finite(value)){td.append(F.el('span','tc-missing',F.tailGap(r)));return;}
    const wingName=key==='down'?'大跌':'大涨', label=r.name+' · '+wingName+' '+F.ratio(value);
    const link=F.el('a','tc-reading');link.href='#carry-convexity';link.title=day+' · '+label;
    link.setAttribute('aria-label',label+'，查看 Carry 图');
    link.onclick=()=>{
      const selected=wings.querySelector('[value="'+key+'"]');
      const assetChanged=choice.value!==r.id,wingChanged=!selected.checked;
      selected.checked=true;choice.value=r.id;
      if(assetChanged)choice.dispatchEvent(new Event('change'));
      else if(wingChanged)selected.dispatchEvent(new Event('change',{bubbles:true}));
    };
    const number=F.el('span','tc-value',
      value<F.tailCut&&Number(value.toFixed(2))>=F.tailCut?value.toFixed(4):value.toFixed(2));
    const track=F.el('span','tc-track'),bar=F.el('span','tc-bar');track.setAttribute('aria-hidden','true');
    bar.style.width=(100*value/scale)+'%';track.append(bar);
    if(key==='down')link.append(number,track);else link.append(track,number);
    td.classList.toggle('tc-hit',value>=F.tailCut);td.append(link);
  }

  function markSelected(){
    for(const tr of body.rows)tr.classList.toggle('tc-selected',tr.dataset.market===choice.value);
  }

  function draw(){
    const day=date.value,rows=F.rows(day),values=rows.flatMap(r=>[r.down?.[0],r.up?.[0]]).filter(finite);
    const scale=Math.ceil(2*Math.max(F.tailCut,...values))/2;
    table.style.setProperty('--tc-cut',(100*F.tailCut/scale)+'%');body.replaceChildren();
    let paired=0;
    for(const r of rows){
      const tr=body.insertRow();tr.dataset.market=r.id;
      const name=F.el('th','',r.name);name.scope='row';tr.append(name);
      wingCell(tr,r,'down',day,scale);wingCell(tr,r,'up',day,scale);
      const result=verdict(r.down?.[0],r.up?.[0]);
      const cell=tr.insertCell();cell.className='tc-verdict';cell.textContent=result;
      if(result!=='待核')paired++;
    }
    document.getElementById('compDate').textContent=day+' 收盘 · 两侧读数完整 '+paired+'/'+rows.length+' 个品种';
    markSelected();
  }

  date.addEventListener('change',draw);choice.addEventListener('change',markSelected);draw();
})();
