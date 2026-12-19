#!/usr/bin/env python3
"""Bulletin slot guard: timed big bulletin miss hole backup trigger chalbe,
kintu ek slot e dubar post hobe na.

Primary crons (UTC): 30 2=08:00 IST world, 30 7=13:00 desher,
30 14=20:00 world, 0 14=19:30 desher (moved from 22:00, 2026-12-19).
Backup crons +25 min: 55 2 / 55 7 / 55 14 / 25 14 — primary schedule
GitHub miss/delay korle backup slot ta puron kore. Primary success hole
state/slots.json e slot done mark hoy, backup tokhon skip kore.
Mode schedule string theke ashe (clock hour theke na), tai run delay
holeo vul mode hobe na."""
import argparse, json, os
from datetime import datetime, timezone, timedelta

ROOT = os.path.join(os.path.dirname(__file__), "..")
SLOTS_PATH = os.path.join(ROOT, "state", "slots.json")
IST = timezone(timedelta(hours=5, minutes=30))
# schedule -> (slot_id, mode, is_backup)
SCHEDULES = {
    "30 2 * * *": ("0800-world", "world", False),
    "55 2 * * *": ("0800-world", "world", True),
    "30 7 * * *": ("1300-desher", "desher", False),
    "55 7 * * *": ("1300-desher", "desher", True),
    "30 14 * * *": ("2000-world", "world", False),
    "55 14 * * *": ("2000-world", "world", True),
    "0 14 * * *": ("1930-desher", "desher", False),
    "25 14 * * *": ("1930-desher", "desher", True),
}

def load():
    try:
        return json.load(open(SLOTS_PATH))
    except Exception:
        return {}

def save(d):
    # 14 diner purono slot prune
    cutoff = (datetime.now(IST) - timedelta(days=14)).strftime("%Y-%m-%d")
    d = {k: v for k, v in d.items() if k[:10] >= cutoff}
    os.makedirs(os.path.dirname(SLOTS_PATH), exist_ok=True)
    json.dump(d, open(SLOTS_PATH, "w"), ensure_ascii=False, indent=1, sort_keys=True)

def slot_key(slot_id, when=None):
    return f"{(when or datetime.now(IST)).strftime('%Y-%m-%d')}-{slot_id}"

def emit(**kv):
    for k, v in kv.items():
        print(f"{k}={v}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")

def check(schedule):
    info = SCHEDULES.get((schedule or "").strip())
    if not info:  # manual/dispatch: guard nai, mode workflow decide kore
        emit(run="true", mode="", slot="manual", backup="false")
        return
    slot_id, mode, is_backup = info
    key = slot_key(slot_id)
    done = load().get(key)
    if done:
        print(f"[slot] {key} already done ({done}) -> skip, dubar post hobe na")
        emit(run="false", mode=mode, slot=key, backup=str(is_backup).lower())
        return
    if is_backup:
        print(f"[slot] {key} primary miss/fail -> BACKUP trigger diye chalano hocche")
        try:
            with open(os.path.join(ROOT, "state", "alerts.jsonl"), "a") as f:
                f.write(json.dumps({"ts": datetime.now(IST).isoformat(),
                                    "kind": "slot-backup-used", "slot": key},
                                   ensure_ascii=False) + "\n")
        except Exception:
            pass
    emit(run="true", mode=mode, slot=key, backup=str(is_backup).lower())

def mark(schedule):
    info = SCHEDULES.get((schedule or "").strip())
    if not info:
        print("[slot] manual run, mark lagbe na"); return
    key = slot_key(info[0])
    d = load(); d[key] = datetime.now(IST).isoformat(); save(d)
    print(f"[slot] {key} done mark holo")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "mark"])
    ap.add_argument("--schedule", default="")
    a = ap.parse_args()
    check(a.schedule) if a.cmd == "check" else mark(a.schedule)
