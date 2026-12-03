"""Build a standalone review file outside dist; no server, push, or deployment."""
import argparse
import json
import re
import time
from html import escape
from pathlib import Path
from urllib.request import urlopen

DIST = Path(__file__).resolve().parents[1] / "dist"
BASE = "https://sukima17.github.io/metals-momentum-monitor/"


def fetch_pair():
    for attempt in range(3):
        query = f"?review={time.time_ns()}"
        pair = []
        for name in ("latest.json", "paper-history.json"):
            with urlopen(BASE + name + query, timeout=30) as response:
                pair.append(json.load(response))
        if pair[0]["paper_trading"]["updated_at"] == pair[1]["updated_at"]:
            return pair
    raise ValueError("No matching portfolio snapshot and archive; nothing packaged")


def make(destination):
    destination = destination.resolve()
    if destination.is_relative_to(DIST):
        raise ValueError("Review files must stay outside the publish directory")
    snapshot, history = fetch_pair()
    page = (DIST / "index.html").read_text(encoding="utf-8")
    page = re.sub(r'<link rel="stylesheet" href="([^"?]+)(?:\?[^"]*)?">', lambda m:
                  '<style>' + (DIST / m[1]).read_text(encoding="utf-8") + '</style>', page)
    page = re.sub(r'<script src="([^"?]+)(?:\?[^"]*)?"></script>', lambda m:
                  '<script>' + (DIST / m[1]).read_text(encoding="utf-8") + '</script>', page)
    bundle = json.dumps({"latest.json": snapshot, "paper-history.json": history}, ensure_ascii=False,
                        separators=(",", ":")).replace("<", "\\u003c")
    policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'">"""
    page = page.replace("<head>", "<head>"+policy, 1).replace("</head>", """<style>
      html{scroll-behavior:auto}body{background:#f3f8fc}.rail,main>:not(#operation):not(#paper),
      #paper>:not(#allocationPaperPanel),#allocationPaperPanel>:not(#allocationReview),.op-detail a{display:none!important}
      main{margin:0 auto!important;max-width:1450px;padding:12px!important}#operation,#paper{margin:0!important}
      body[data-pane="book"] #operation,body[data-pane="op"] #paper{display:none!important}
      .review-bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:0 auto;max-width:1450px;padding:12px 14px;background:white;border-bottom:1px solid #cbdfee}
      .review-bar small{color:#556d80}.review-bar button{border:1px solid #bdd7ea;border-radius:6px;padding:7px 11px;background:white;color:#235c83;cursor:pointer}
      .review-bar button[aria-pressed="true"]{background:#215b8b;color:white}.review-bar b{margin-right:auto}
      #allocationReview{margin:0;border:0;padding:0}
    </style></head>""", 1)
    stamp = escape(snapshot["paper_trading"]["updated_at"])
    page = page.replace("<body>", f"""<body data-pane="book"><header class="review-bar"><b>本地审阅 · 未发布</b>
        <small>固定快照 {stamp}</small><button data-pane="book">1000万组合</button><button data-pane="op">操作总结</button></header>
        <script id="review-bundle" type="application/json">{bundle}</script>
        <script>const reviewData=JSON.parse(document.getElementById('review-bundle').textContent);
        window.fetch=async(input,opts)=>{{const k=new URL(input,location.href).pathname.split('/').pop();
        if((opts?.method||'GET')!=='GET'||!Object.hasOwn(reviewData,k))throw Error('离线审阅：禁止网络操作');
        return new Response(JSON.stringify(reviewData[k]),{{headers:{{'Content-Type':'application/json'}}}})}};</script>""", 1)
    page = page.replace("</body>", """<script>
      function chooseReview(k){document.body.dataset.pane=k;
        document.querySelectorAll('.review-bar button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.pane===k)));
        if(k==='book'&&state.data)document.querySelector('[data-paper-tab="allocation"]').click();}
      document.querySelectorAll('.review-bar button').forEach(b=>b.onclick=()=>chooseReview(b.dataset.pane));
      (function ready(){if(!state.data)return requestAnimationFrame(ready);chooseReview(location.hash==='#operation'?'op':'book')})();
      document.title='商品动量模型｜本地审阅（未发布）';
    </script></body>""", 1)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as out:
        out.write(page)
    print(f"{destination} ({stamp})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    make(parser.parse_args().output)
