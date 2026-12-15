"""Offline, self-contained previews of the current research build. No publication."""
import re
import sys
from pathlib import Path

DIST = Path(__file__).resolve().parents[1] / "dist"
SITE = "https://sukima17.github.io/metals-momentum-monitor/"


def page(name, anchor):
    html = (DIST / name).read_text(encoding="utf8")
    scripts = []

    def embed(match):
        style, script = match.groups()
        body = (DIST / (style or script).split("?")[0]).read_text(encoding="utf8")
        if style:
            return "<style>" + body + "</style>"
        scripts.append("<script>" + body.replace("</script", r"<\/script") + "</script>")
        return ""

    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">|<script (?:defer )?src="([^"]+)"></script>', embed, html)
    # A local copy only contains these two research views. Send unrelated links
    # to the existing public site without changing in-page links or selections.
    startup = """<script>
    if(!location.hash) history.replaceState(null, "", "#%s");
    document.addEventListener("click",event=>{
      const link=event.target.closest("a[href]");
      if(link && /^[a-z0-9-]+(?:\\/[a-z0-9-]+)*\\.html/i.test(link.getAttribute("href"))){
        link.href=new URL(link.getAttribute("href"),"%s").href;
      }
    },true);
    </script>""" % (anchor, SITE)
    end = """<script>
    if(location.hash==="#projections"){
      window.addEventListener("load",()=>requestAnimationFrame(()=>window.scrollTo({top:0,behavior:"instant"})));
    }
    if(location.hash==="#horizonMap"){
      requestAnimationFrame(()=>document.querySelector(location.hash)?.scrollIntoView({behavior:"instant"}));
    }
    </script>"""
    return html.replace("</body>", startup + "\n".join(scripts) + end + "</body>")


def build(output):
    output.mkdir(exist_ok=True, parents=True)
    for filename, source, anchor in [
        ("CTA-Projections.html", "cta.html", "projections"),
        ("CTA-Trend-Alignment.html", "cta.html", "horizonMap"),
        ("Style-Open-Interest.html", "style-switching.html", "open-interest")
    ]:
        (output / filename).write_text(page(source, anchor), encoding="utf8")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
