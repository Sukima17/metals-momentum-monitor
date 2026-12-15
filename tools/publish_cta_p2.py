"""Update only the CTA UI and its portable counterpart on the verified artifact."""
from pathlib import Path
from shutil import copyfile
import sys

from publish_research import DIST, check, digest, unpack, research
import cta_preview

BASE = {
    "cta.html": "ad1ce359f575e07e757115a790a9efc6bd359e194bdc83a3ec5f7a0d14d59745",
    "cta.js": "5ab2d837bd367d20fe0c61eb688afe315570226f378105faf27c2bc20b0d42fe",
}
NEW = {"cta-pulse.css", "cta-pulse.js", "cta-pulse-calc.js"}
SCREENS = set(BASE) | NEW


def publish(site):
    def protected():
        return {p.relative_to(site): digest(p) for p in site.rglob("*")
                if p.is_file() and p.relative_to(site).as_posix() not in SCREENS | {"cta-preview.html"}}

    before = protected()
    for name in SCREENS:
        if name in BASE or (site / name).exists():
            check(digest(site / name) in {BASE.get(name), digest(DIST / name)},
                  "Unexpected independent update to " + name)
    pricing = unpack(site / "cta-data.js")
    model = research(site / "cta-insights-data.js")
    check(pricing == unpack(site / "cta-insights-data.js"), "Inconsistent pricing snapshot")
    check(model["priceBuilt"] == pricing["built"], "Mismatched research snapshot")
    for name in SCREENS:
        copyfile(DIST / name, site / name)
    # Use the live files, including the exact quote archive and current report dates.
    old = cta_preview.DIST
    try:
        cta_preview.DIST = site
        cta_preview.portable_page()
    finally:
        cta_preview.DIST = old
    portable = (site / "cta-preview.html").read_text(encoding="utf8")
    check((site / "cta-insights-data.js").read_text(encoding="utf8").replace("</script", r"<\/script") in portable,
          "Missing live data in portable page")
    check("趋势监测" in portable and "const CtaPulse=" in portable, "Missing CTA view")
    check(protected() == before, "Unexpected change outside the CTA interface")
    print("Live CTA prices from", pricing["built"], "preserved.", len(before), "protected files verified.")


if __name__ == "__main__":
    publish(Path(sys.argv[1]).resolve())
