"""Acceptance test for the public coverage receipt. Can also inspect an offline site build."""
import json
import sys
from pathlib import Path

def check(audit):
    gaps = {k: v["missing"] for k,v in audit["modules"].items() if v.get("missing")}
    errors = []
    for k, symbols in gaps.items():
        evidence = audit["modules"][k].get("missing_detail", {})
        absent = [s for s in symbols if not evidence.get(s)]
        if absent:
            errors.append(f"{k}: {', '.join(absent)} 缺逐项说明")
    if errors:
        raise AssertionError("；".join(errors))
    return gaps

if __name__ == '__main__':
    if len(sys.argv)>1:
        data = json.loads(Path(sys.argv[1]).read_bytes())
    else:
        from tools.site_inventory import remote
        data = json.loads(remote('site-audit.json'))
    print(data["expected"], check(data))
