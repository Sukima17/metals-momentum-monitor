"""Pack the read-only report as standalone HTML; the original simulation stays untouched."""
from month_data import HERE
import json
from pathlib import Path

def export():
    dist=HERE/'dist';doc=(dist/'month-shadow.html').read_text(encoding='utf8')
    payload=(dist/'month-shadow-data.json').read_text(encoding='utf8').replace('<','\\u003c')
    js=(dist/'month-shadow.js').read_text(encoding='utf8')
    mark=js.index("fetch('month-shadow-data.json'");end=js.index('.then(d=>{data=d;',mark)
    js=js[:mark]+"Promise.resolve(JSON.parse(document.querySelector('#evidence').textContent))"+js[end:]
    js+="\nconst dump=document.querySelector('a[download]');dump.href=URL.createObjectURL(new Blob([document.querySelector('#evidence').textContent],{type:'application/json'}));dump.download='month-shadow-data.json';"
    doc=doc.replace('href="index.html#paper"','href="https://sukima17.github.io/metals-momentum-monitor/#paper"').replace('<script src="month-shadow.js?v=1"></script>','<script type="application/json" id="evidence">'+payload+'</script><script>'+js+'</script>')
    out=HERE/'分月对照账-离线审阅.html';out.write_text(doc,encoding='utf8');return out
if __name__=='__main__':print(export())
