#!/usr/bin/env python3
"""Breaking news instant check (Bagbul 2026-12-16: "Breaking news asle
sathe sathe real hobe").

Shorts workflow proti 15 min e check kore:
- minute 15 (hourly regular): ager motoi Short hobe.
- minute 00/30/45: sudhu sotti breaking holei Short hobe — notun
  (<=90 min), unused, high trend score / multi-source + heat keyword.
  Ordinary khobor e spam hobe na, YouTube quota o bachbe.
Cooldown: breaking Short er por 45 min gap (score >=75 hole 20 min)."""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import feeds

ROOT = os.path.join(os.path.dirname(__file__), "..")
STATE_PATH = os.path.join(ROOT, "state", "breaking.json")
USED_PATH = os.path.join(ROOT, "state", "used.json")

def emit(**kv):
    for k, v in kv.items():
        print(f"{k}={v}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")

def load_state():
    try:
        return json.load(open(STATE_PATH))
    except Exception:
        return {}

def is_breaking(it, now_ts):
    ts = it.get("published_ts")
    if not ts or now_ts - ts > 90 * 60:
        return False, "purono/unknown time"
    score = feeds.trend_score(it)
    heat = any(k in it["title"] for k in feeds.HEAT_KEYS)
    multi = len(it.get("sources", [])) >= 2
    if score >= 55:
        return True, f"score {score:.0f}"
    if it.get("trend_boost", 0) >= 12 and heat:
        return True, f"trending+heat score {score:.0f}"
    if multi and heat and now_ts - ts <= 60 * 60:
        return True, f"multi-source+heat score {score:.0f}"
    return False, f"ordinary score {score:.0f}"

def check(schedule):
    if (schedule or "").strip() == "15 * * * *":
        print("[breaking] hourly regular Short slot")
        emit(run="true", kind="regular")
        return
    if not schedule:  # manual dispatch
        emit(run="true", kind="manual")
        return
    state = load_state()
    now_ts = time.time()
    gap_min = (now_ts - state.get("last_breaking_ts", 0)) / 60
    items = feeds.verify(feeds.fetch_all())
    used = set(feeds.load_state(USED_PATH)["used_ids"])
    cand = [i for i in items if i["lang"] == "bn" and i["verified"]
            and feeds.category(i) != "drop" and i["id"] not in used
            and not feeds.is_low_value(i)]
    cand.sort(key=lambda i: -feeds.trend_score(i))
    for it in cand[:5]:
        ok, why = is_breaking(it, now_ts)
        print(f"[breaking] {'YES' if ok else 'no'} ({why}) {it['title'][:70]}")
        if ok:
            need_gap = 20 if feeds.trend_score(it) >= 75 else 45
            if gap_min < need_gap:
                print(f"[breaking] cooldown {gap_min:.0f}/{need_gap} min -> wait")
                emit(run="false", kind="cooldown")
                return
            state["last_breaking_ts"] = now_ts
            state["last_title"] = it["title"][:120]
            os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
            json.dump(state, open(STATE_PATH, "w"), ensure_ascii=False, indent=1)
            emit(run="true", kind="breaking")
            return
    print("[breaking] sotti breaking nai -> skip (spam na)")
    emit(run="false", kind="none")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--schedule", default="")
    check(ap.parse_args().schedule)
