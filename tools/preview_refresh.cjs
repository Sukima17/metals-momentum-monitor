// Render the actual dashboard panel from a downloaded Pages artifact; stdout only.
const fs=require('node:fs'),path=require('node:path'),app=require('../dist/paper-health.js');
const dir=process.argv[2], read=n=>JSON.parse(fs.readFileSync(path.join(dir,n),'utf8'));
const market=read('latest.json'),receipt=read('refresh-status.json');
if(market.generated_at!==receipt.snapshot)throw Error('snapshot mismatch');
const css=fs.readFileSync(path.join(__dirname,'../dist/reader.css'),'utf8').split('\n').filter(x=>x.startsWith('.paper-freshness')).join('\n');
console.log(`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>刷新核验 · 本地回放</title><style>
*{box-sizing:border-box}body{margin:0;background:#eef7fc;font:16px/1.65 system-ui,sans-serif;color:#183c53}main{max-width:860px;margin:4vh auto;padding:clamp(16px,4vw,36px);background:white;border:1px solid #cbe2f1;border-radius:14px}h1{font-size:clamp(24px,5vw,34px);margin:4px 0 8px}h2{font-size:18px;margin:24px 0 6px}small{color:#386981}p{margin:8px 0}a{color:#196489}details p{border-top:1px solid #dfebf1}summary{padding:5px 0}${css}</style><main>
<small>本地审阅 · 真实发布文件回放 · 未上线</small><h1>模拟盘刷新核验</h1>
<p>下方是拟放在模拟盘顶部的提示。点开账户名称可看上一次冻结的手数和计划日期。</p>
${app.html(market,receipt)}
<h2>合并后的刷新时间（北京时间）</h2>
<p><b>开盘：</b>08:38、20:38 请求启动取证，仅接受实际开盘窗口内的分月报价。迟到记缺口，不用盘中价补单。</p>
<p><b>盘中：</b>保留原日、夜盘的 15 分钟刷新。</p>
<p><b>收盘：</b>15:17、15:47、16:10、18:23、20:20 检查。已发布的同日行情、研究、分月和账户数据全部核齐，就跳过重复扫描；开盘缺证另报。</p>
<p><b>边界：</b>五个时间是计划触发点，不是到点必有成交。这个页面只回放上述快照，不显示实时行情。</p></main></html>`);
