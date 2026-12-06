(() => {
  const data = window.copperOptionStudy;
  if (!data || new URLSearchParams(location.search).get('id') !== 'copper') return;
  document.getElementById('copperOptionStudy').hidden = false;
  const common = data.common, d = data.different;
  document.getElementById('cuOptionSummary').textContent =
    '冻结信号 '+data.signals+' 期，两条规则同时选边 '+common+' 期，其中 '+(common-d)+' 期同向、'+d+' 期反向。已按信号日资料选出 '+data.pairs+' 对候选，其中反向 '+data.different_pairs+' 对。';
  const s = data.concentration;
  document.getElementById('cuOptionResult').textContent = data.priced_different
    ? '反向样本中已按盘口及账户费率核验 '+s.n+' 期。逐期净增量合计 '+s.delta.toFixed(2)+' 元，正贡献 '+s.wins+' 期，负贡献 '+s.losses+' 期。前三笔占全部正贡献 '+(s.top3_pos_share==null?'—':(100*s.top3_pos_share).toFixed(1)+'%')+'，去掉最大一笔剩 '+s.ex_best.toFixed(2)+' 元，去掉前三笔剩 '+s.ex_top3.toFixed(2)+' 元。'
    : '历史盘口及账户费率已核价 '+data.priced+' 期，分歧交易已核价 0 期。可成交净增量、胜负笔数和前三笔收益占比均待核验。';
  const tbody=document.getElementById('cuOptionRows');
  const marks=window.copperCloseMarks;
  const markRows=new Map((marks?.rows||[]).map(r=>[r.signal,r]));
  if(marks?.summary?.n){
    const m=marks.summary;
    const ranked=marks.rows.filter(r=>r.mark_diff!=null).sort((a,b)=>b.mark_diff-a.mark_diff);
    const best=ranked[0];
    document.getElementById('cuOptionClose').textContent='收盘成交价诊断（两日各取最后成交，未计点差与手续费） · '+m.n+' 期，逐期一手差额合计 '+m.delta.toLocaleString()+' 元。最大一笔 '+best.signal+' 贡献 '+best.mark_diff.toLocaleString()+' 元；去掉前三笔剩 '+m.ex_top3.toLocaleString()+' 元。交易日里的最后一笔成交可能早于收盘，两翼成交时刻也可能不同。';
    const th=document.createElement('th'); th.textContent='收盘价诊断差额（元）';
    tbody.closest('table').tHead.rows[0].append(th);
  }
  const fmt = v => v == null ? '—' : Number(v).toFixed(2);
  const wing = s => s==='C'?'看涨':'看跌';
  for(const r of data.rows){
    const tr=document.createElement('tr');
    const fields=[r.signal,r.entry+' / '+r.exit,wing(r.elastic)+' / '+wing(r.base), r.call?r.call+' / '+r.put:'—',
                  r.call?fmt(r.call_otm)+'% / '+fmt(r.put_otm)+'%':'—',r.expiry||'—',
                  fmt(r.elastic_net)+' / '+fmt(r.base_net),fmt(r.increment),r.status];
    if(marks?.summary?.n) fields.push(fmt(markRows.get(r.signal)?.mark_diff));
    for(const val of fields){const td=document.createElement('td');td.textContent=val;tr.append(td);}
    tbody.append(tr);
  }
})();
