"""Import user-supplied Kpler PDFs with the local, deterministic report reader used by the first tracker."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def run(folder,ocr,reader_root,verify):
    sys.path.insert(0,str(reader_root))
    if (ocr/"ocr").is_dir():
        sys.path.insert(0,str(ocr/"ocr"))
    import cta_report_replay as reader
    dest=ROOT/"data"/"cta-reports.json"
    existing={r["issue"]:r for r in json.loads(dest.read_text(encoding="utf8"))}
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    changed=0
    with tempfile.TemporaryDirectory() as images:
        reader.OUT=Path(images)
        for issue,path in reader.read_issues(sorted(folder.rglob("*.pdf"))):
            day=issue.isoformat()
            if day in existing and verify!=day: continue
            schedule=reader.read_schedule(path,ocr)
            values=reader.actuals(schedule)
            if not values or set(values)!=set(schedule["panels"]):
                raise ValueError("Incomplete panel recognition: "+day)
            markets={}
            for symbol,v in values.items():
                end=schedule["panels"][symbol]["end"]
                if end>day or abs(v["level"])>100 or abs(v["day"])>200:
                    raise ValueError("Invalid dated exposure: "+day+" "+symbol)
                markets[symbol]={"end":end,"net":v["level"],"change":v["day"]}
            record={"issue":day,"markets":markets}
            if day in existing and existing[day]!=record:
                raise ValueError("Conflicting report reading: "+day)
            if day not in existing:
                existing[day]=record
                changed+=1
            else:print("Verified",day,len(markets),"markets")
    if changed:
        with tempfile.NamedTemporaryFile("w",encoding="utf8",dir=dest.parent,delete=False) as tmp:
            json.dump([existing[d] for d in sorted(existing)],tmp,indent=1)
            tmp.write("\n")
        os.replace(tmp.name,dest)
    print(changed,"new reports;",len(existing),"dated reports in registry")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--ocr-dir",type=Path,default=Path(tempfile.gettempdir())/"cta-rolling-review-20261204")
    parser.add_argument("--reader-dir",type=Path,default=ROOT.parents[1]/"review")
    parser.add_argument("--verify",help="Re-read one registered report and compare all fields, e.g. 2026-11-30")
    a=parser.parse_args()
    run(a.folder,a.ocr_dir,a.reader_dir,a.verify)
