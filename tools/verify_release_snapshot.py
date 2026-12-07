"""Never replace the published portfolio with a new book or an old 17/10 snapshot."""
import json
import hashlib
import os
from pathlib import Path
import sys


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fill_hashes(rows):
    return [hashlib.sha256(json.dumps(r,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest() for r in rows]


def audit_path():
    return Path(os.environ["RUNNER_TEMP"])/"selective-book-before.json"


def verify_restored():
    ledger=read("state/paper_portfolio.json")
    old=read("state/cloud_latest.json")["paper_trading"]
    port=ledger["allocation_portfolio_v1"]
    assert port["started_at"]==old["started_at"] and port["equity"]>0, "Original portfolio not restored"
    accounts=ledger["individual_forced_v1"]["accounts"]
    assert all(row["symbol"] in accounts for row in old["individual_forced"]["accounts"]), "Missing old accounts"
    assert len(accounts)>=17 and port["trades"]>=old["strategies"][0]["trades"], "Ledger incomplete"
    if os.environ.get("RUNNER_TEMP"):
        audit_path().write_text(json.dumps([port["trades"],fill_hashes(port["change_history"])]),encoding="utf-8")


def verify_built():
    new=read("dist/latest.json"); p=new["paper_trading"]; old=read("state/cloud_latest.json")["paper_trading"]
    cfg=read("config.json")
    assert p["updated_at"]!=old["updated_at"] and p["started_at"]==old["started_at"]
    assert p["strategies"][0]["trades"]>=old["strategies"][0]["trades"]
    assert {a["id"] for a in new["assets"]}=={a["id"] for a in cfg["assets"]}
    assert {a["asset_id"] for a in p["individual_forced"]["accounts"]}=={a["id"] for a in cfg["assets"]}
    assert {a["id"] for a in p["scope"]}==set(cfg["paper_asset_ids"])
    assert set(cfg["paper_asset_ids"])=={r["asset_id"] for r in p["positions"]}
    order=[a["symbol"] for a in cfg["assets"]]
    assert order[0]=="CU0" and order[order.index("SN0")+1]=="AO0"
    i=order.index("AU0"); assert order[i:i+4]==["AU0","AG0","PT0","PD0"]
    assert [a["symbol"] for a in new["assets"]]==order
    assert [r["symbol"] for r in p["scope"]]==[a["symbol"] for a in cfg["assets"] if a["id"] in cfg["paper_asset_ids"]]
    for a in new["assets"]:
        bars=a.get("daily_candles") or []
        assert bars and bars[-1]["date"]==a["daily_date"][:10] and bars[-1]["close"]==a["daily_close"], a["symbol"]
        if a["id"] not in cfg["forward_onboarding_ids"]:continue
        assert len(a["operation_view"]["votes"])==4 and "move_watch" in a
    assert read("dist/paper-history.json")["updated_at"]==p["updated_at"]
    if os.environ.get("RUNNER_TEMP"):
        count,prior=read(audit_path())
        port=read("state/paper_portfolio.json")["allocation_portfolio_v1"]
        delta=port["trades"]-count
        hashes=fill_hashes(port["change_history"])
        assert 0<=delta<=len(hashes) and len(hashes)==min(3000,len(prior)+delta), "Unexpected selective-book history length"
        retained=len(hashes)-delta
        assert not retained or hashes[:retained]==prior[-retained:], "Historical selective fills changed"
        assert "allocation_status" in p, "Date-safe selective book not published"


if __name__=="__main__":
    (verify_restored if sys.argv[1]=="restored" else verify_built)()
