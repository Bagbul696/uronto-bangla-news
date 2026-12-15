"""Self-improvement loop.
Every build appends a record to state/performance.jsonl (title, thumbnail
text, topics, mode, hook variant). Weekly job (workflows/selfimprove.yml)
fetches public view counts for posted videos (YouTube Data API if
YOUTUBE_API_KEY/OAuth secrets exist; else public oEmbed/no-key check is
skipped and only the log is summarised), ranks hook/topic performance and
writes state/learnings.json which seo.py template choice can read next.
Until YouTube OAuth exists this is log+design only - no fake analytics."""
import json, os, sys
from collections import Counter, defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..")
LOG = os.path.join(ROOT, "state", "performance.jsonl")

def log_build(meta, items, hook_variant=0):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    rec = {"created_ist": meta.get("created_ist"), "mode": meta.get("mode"),
           "title": meta.get("title"), "thumbnail_text": meta.get("thumbnail_text"),
           "topics": meta.get("topics", []), "hook_variant": hook_variant,
           "items": [it["title"] for it in items],
           "youtube_video_id": meta.get("youtube_video_id"), "views": None}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec

def analyse():
    if not os.path.exists(LOG):
        return {"records": 0, "note": "no builds logged yet"}
    recs = [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]
    by_hook, by_topic = defaultdict(list), defaultdict(list)
    for r in recs:
        if r.get("views") is not None:
            by_hook[r.get("hook_variant")].append(r["views"])
            for t in r.get("topics", []):
                by_topic[t].append(r["views"])
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    learnings = {
        "records": len(recs),
        "with_views": sum(1 for r in recs if r.get("views") is not None),
        "modes": dict(Counter(r.get("mode") for r in recs)),
        "topics": dict(Counter(t for r in recs for t in r.get("topics", []))),
        "avg_views_by_hook": {str(k): avg(v) for k, v in by_hook.items()},
        "avg_views_by_topic": {k: avg(v) for k, v in by_topic.items()},
        "note": ("View data needs posted video ids + YouTube API key/OAuth; "
                 "until then templates rotate hook variants for A/B learning."),
    }
    json.dump(learnings, open(os.path.join(ROOT, "state", "learnings.json"), "w"),
              ensure_ascii=False, indent=1)
    return learnings

if __name__ == "__main__":
    print(json.dumps(analyse(), ensure_ascii=False, indent=1))
