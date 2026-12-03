"""Never replace the published portfolio with a new book or an old 17/10 snapshot."""
import json
from pathlib import Path
import sys


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def verify_restored():
    ledger=read("state/paper_portfolio.json")
    old=read("state/cloud_latest.json")["paper_trading"]
    port=ledger["allocation_portfolio_v1"]
    assert port["started_at"]==old["started_at"] and port["equity"]>0, "Original portfolio not restored"
    accounts=ledger["individual_forced_v1"]["accounts"]
    assert all(row["symbol"] in accounts for row in old["individual_forced"]["accounts"]), "Missing old accounts"
    assert len(accounts)>=17 and port["trades"]>=old["strategies"][0]["trades"], "Ledger incomplete"


def verify_built():
    new=read("dist/latest.json"); p=new["paper_trading"]; old=read("state/cloud_latest.json")["paper_trading"]
    cfg=read("config.json")
    assert p["updated_at"]!=old["updated_at"] and p["started_at"]==old["started_at"]
    assert p["strategies"][0]["trades"]>=old["strategies"][0]["trades"]
    assert {a["id"] for a in new["assets"]}=={a["id"] for a in cfg["assets"]}
    assert {a["asset_id"] for a in p["individual_forced"]["accounts"]}=={a["id"] for a in cfg["assets"]}
    assert {a["id"] for a in p["scope"]}==set(cfg["paper_asset_ids"])
    assert set(cfg["paper_asset_ids"])=={r["asset_id"] for r in p["positions"]}
    for a in new["assets"]:
        if a["id"] not in cfg["forward_onboarding_ids"]:continue
        assert len(a["operation_view"]["votes"])==4 and "move_watch" in a
    assert read("dist/paper-history.json")["updated_at"]==p["updated_at"]


if __name__=="__main__":
    (verify_restored if sys.argv[1]=="restored" else verify_built)()
