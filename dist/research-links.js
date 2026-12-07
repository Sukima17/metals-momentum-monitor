// Only link instruments with an actual page in this snapshot (not every breadth quote).
const ResearchLinks=(()=>{
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const url=id=>'asset.html?id='+encodeURIComponent(id)+'#factors';
  function link(row,label,universe){
    const id=row?.asset_id||row?.id;
    const a=universe?.find(a=>id===a.id|| (!!row?.symbol&&a.symbol===row.symbol));
    return a?'<a class="research-link" href="'+url(a.id)+'" aria-label="'+esc(a.name+'独立研究页')+'">'+esc(label)+'</a>':esc(label);
  }
  return {url,link};
})();
if(typeof module!=='undefined')module.exports=ResearchLinks;
