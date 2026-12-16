"""Update only the CTA UI and its portable counterpart on the verified artifact."""
from pathlib import Path
from shutil import copyfile
import sys

from publish_research import DIST, check, digest, unpack, research
import cta_preview

BASE = {
    "cta.html": "43d755b0aa863a1fc8fbf8fbaa90e78529802ee44dc7d7d9f58ab3e860ba56a0",
    "cta.js": "bba82b04a93d5504930c4a98c87b3791b572a7d21ddbc695a06e6361aa5fb36f",
    "cta-pulse.js": "186e1273f54b93fc7ddaa2892635428dd4f7317550b998977f8c6d34f5abc1ff",
    "cta-pulse.css": "8b273c9faf4c3c428410fb00ae0a29e05df4b0944ea3562fe3680005b500536b",
}
NEW = {"cta-reversals.js", "cta-reversal-review.html"}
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
    check(digest(site / "cta-pulse-calc.js") == digest(DIST / "cta-pulse-calc.js"),
          "Unexpected change to original P2 calculation")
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
    check("const CtaReversals=" in portable and "三级反转预警" in portable, "Missing reversal view")
    check(protected() == before, "Unexpected change outside the CTA interface")
    print("Live CTA prices from", pricing["built"], "preserved.", len(before), "protected files verified.")


if __name__ == "__main__":
    publish(Path(sys.argv[1]).resolve())
