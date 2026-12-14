"""Archive dated main-model decisions alongside the style page's CTA close history."""
import json
import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

from close_packet import for_freeze,checked_packet
from momentum_monitor import DIST, STATE_DIR, atomic_json, build_operation_research_view
def read_script(path):
    text = path.read_text(encoding="utf-8-sig")
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]

OUTPUT = DIST / "style-model-closes.js"
CACHE = STATE_DIR / "raw/style-model-closes.json"
PREFIX = "window.styleModelCloses="


def confirmed_view(a, day, generated):
    packet = for_freeze(a, day)
    research_only=packet is None and bool(a.get('research_close_inputs'))
    if research_only:packet=checked_packet(a,day,a['research_close_inputs'])
    if packet:
        model = dict(packet)
        selected = model["strategy_selection"].get("selected")
        if selected:
            target = next(m["latest_target"] for m in model["strategy_comparison"]
                          if m["key"] == selected["key"] and m.get("signal_asof") == day)
            model["strategy_selection"] = {"selected": {**selected, "latest_target": target}}
        contemporaneous=(generated.date().isoformat()==day and time(15,5)<=generated.time()<time(21))
        return build_operation_research_view(model), ("15:00 冻结输入" if contemporaneous and not research_only else "按15:00截止数据复算（仅研究，非事前冻结单）")
    live = a.get("live_daily") or {}
    if (generated.date().isoformat() == day and time(15,5) <= generated.time() < time(21)
            and a.get("bar_time") == day+" 15:00:00" and live.get("confirmed_date") == day
            and live.get("date") == day and live.get("status") == "closed" and live.get("provisional") is False):
        return a.get("operation_view"), "收盘后原模型快照"
    return None, None


def decision(view, close, source):
    action = view["action"]
    direction = {"顺势做多":1,"观察偏多":1,"顺势做空":-1,"观察偏空":-1}.get(action,0)
    return dict(side=direction, action=action, ready=view["entry_ready"], source=source,
                blocks=[b["label"] for b in view["entry_blocks"].values()], close=close)


def update(archive, latest, styles):
    generated = datetime.fromisoformat(latest["generated_at"]).astimezone(ZoneInfo("Asia/Shanghai"))
    for a in latest["assets"]:
        day = (a.get("daily_date") or "")[:10]
        row = next((r for r in styles["rows"].get(day,[]) if r["id"] == a["id"]), None)
        close = row.get("close") if row else None
        if (not isinstance(close, (int, float)) or not math.isfinite(close) or close <= 0
                or row["symbol"] != a["symbol"] or close != a.get("daily_close")):
            continue
        view, source = confirmed_view(a, day, generated)
        if not view or not isinstance(view.get("entry_ready"),bool):
            continue
        point = decision(view, row["close"], source)
        book = archive.setdefault(day,{})
        if book.get(a["id"],{}).get("source") == "15:00 冻结输入" and source != "15:00 冻结输入":
            continue
        book[a["id"]] = point
    return archive


def build(latest=None, styles=None):
    archive = read_script(OUTPUT) if OUTPUT.exists() else {}
    if CACHE.exists():
        for day,records in json.loads(CACHE.read_text(encoding="utf8")).items():
            archive.setdefault(day,{}).update(records)
    latest = latest if latest is not None else json.loads((DIST/"latest.json").read_text(encoding="utf8"))
    styles = styles if styles is not None else read_script(DIST/"style-observations.js")
    update(archive,latest,styles)
    atomic_json(CACHE,archive)
    tmp = OUTPUT.with_suffix(".tmp")
    tmp.write_text(PREFIX+json.dumps(archive,ensure_ascii=False,separators=(",",":"))+";\n",encoding="utf8")
    tmp.replace(OUTPUT)
    return archive


if __name__ == "__main__":
    build()
