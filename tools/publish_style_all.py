"""Overlay only the all-market views on the verified public release."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
import sys

BASE = {
    "style-board.js": "c28c07c9ca0daee56bd9cc355cac7abd1f6adb23cec19a447fdaeebc3fb6451a",
    "style-switching.html": "44914546fe569181273269ab0d5158ae9824f0dc8958d12647e1cdda2dfa0ea7",
    "style-tabs.js": "3c8344ea92a94e61708ab842d5379f2d10f3e7df7c20d452a773eb21e8feae4c",
    "style-tabs.css": "9bd25da2eeac27b4eb4a433024e390f7fb52e7bac0be879407681577f6acda66",
}
DIST = Path(__file__).resolve().parents[1] / "dist"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def publish(site):
    def protected():
        return {p.relative_to(site): digest(p) for p in site.rglob("*")
                if p.is_file() and p.relative_to(site).as_posix() not in BASE}

    before = protected()
    for name, baseline in BASE.items():
        if digest(site / name) not in (baseline, digest(DIST / name)):
            raise RuntimeError(f"Live file changed independently: {name}")
    for name in BASE:
        copyfile(DIST / name, site / name)
    if protected() != before:
        raise RuntimeError("Unexpected changes outside the four style files")
    print(f"Verified {len(before)} unmodified files. Replaced {', '.join(BASE)}")


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
