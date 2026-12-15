"""Publish the P1 research UI onto verified live prices without rebuilding the model site."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from publish_research import CTA, STYLE, DIST, ROOT, check, digest, research, unpack

# Only the reviewed versions of these four existing browser files may be replaced.
BASE = {
    "cta.html": "bf38cec0ee98bb78f021adf805b6100b8fdc30c7db1c3e9936c300781aa12c14",
    "cta.js": "b78a8f4e295394d226a306a4bb750bd50a359e350d2223eb147a5508fd7cf9b3",
    "style-switching.html": "6a901a38a88f1793ee36110a5d55e60b19aecbdc7d01bc5e1ad6966f0f1e13b8",
    "style-board.js": "15335c99ccf3b88995392a05e1cc29c6789d175531b7142997f373d61d3f65f6",
}
LOCKED_INPUTS = {"cta-data.js", "style-observations.js", "style-model-closes.js"}
VIEWS = set(CTA + STYLE) - LOCKED_INPUTS


def publish(site):
    # The job uses a disposable checkout. Always take the source snapshot from
    # the restored Pages artifact, including its newer foreign close and COT data.
    def lock():
        return {p.relative_to(site).as_posix():digest(p) for p in site.rglob("*")
                if p.is_file() and p.relative_to(site).as_posix() not in VIEWS}
    before = lock()
    for name, expected in BASE.items():
        check(digest(site/name) in {expected, digest(DIST/name)}, "Unreviewed live change: "+name)
    for name in VIEWS - BASE.keys() - {"cta-insights-data.js","cta-preview.html","style-interest-data.js"}:
        if (site/name).exists():
            check(digest(site/name) == digest(DIST/name), "Unexpected asset: "+name)
    old = research(site/"cta-insights-data.js")
    original = unpack(site/"cta-data.js")
    check(original == unpack(site/"cta-insights-data.js"), "Inconsistent live CTA snapshot")
    for name in LOCKED_INPUTS:
        shutil.copyfile(site/name, DIST/name)
    (ROOT/"data/cta-weekly.json").write_text(json.dumps(old["weekly"], ensure_ascii=False), encoding="utf8")
    subprocess.run([sys.executable,"cta_preview.py","--offline"],cwd=ROOT,check=True)
    check(unpack(DIST/"cta-insights-data.js") == original, "Changed input prices")
    result = research(DIST/"cta-insights-data.js")
    count = 0
    for sym, asset in result["assets"].items():
        check("start" in asset, "Missing initial state: "+sym)
        previous = old["assets"][sym]
        if "start" not in previous:
            del asset["start"]
        for day,row in asset["rows"].items():
            prior = previous["rows"][day]
            if "baseOffset" not in prior:
                row.pop("baseOffset",None)
            if "w" in row and "offset" not in prior.get("w",{}):
                row["w"].pop("offset",None)
            count += 1
    check(result == old,"Existing CTA history, triggers, weekly data or audit changed")
    if (site/"style-interest-data.js").exists():
        shutil.copyfile(site/"style-interest-data.js",DIST/"style-interest-data.js")
    subprocess.run([sys.executable,"style_interest.py"],cwd=ROOT,check=True)
    day = unpack(site/"style-observations.js")["date"]
    oi = unpack(DIST/"style-interest-data.js")["assets"]
    check(all(day in dict(oi[row["symbol"]]["rows"]) for row in unpack(site/"style-observations.js")["rows"][day]),
          "Missing current open interest")
    for name in sorted(VIEWS):
        shutil.copyfile(DIST/name,site/name)
        print(name, digest(site/name))
    check(lock()==before,"Changed protected site files")
    print(f"Verified {count} historical estimates and {len(before)} unchanged files outside research UI")
    for name in ("latest.json","paper-history.json","selective-forward.json","refresh-status.json",
                 "overview-close.json","month-shadow-data.json",*sorted(LOCKED_INPUTS)):
        print(name,before[name])


if __name__ == "__main__":
    publish(Path(sys.argv[1]).resolve())
