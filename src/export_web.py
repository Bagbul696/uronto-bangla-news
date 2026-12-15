#!/usr/bin/env python3
"""Export verified Bangla news to data/news.json for the Uronto Bangla website.
No source attribution, no source links (Bagbul rule 2026-12-15).
Run by Actions each bulletin; site fetches this JSON from GitHub raw."""
import json, os, sys
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(__file__))
import feeds, rewrite

IST = timezone(timedelta(hours=5, minutes=30))
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "news.json")

def export(max_items=40):
    items = feeds.verify(feeds.fetch_all())
    bn = [i for i in items if i["lang"] == "bn" and i["verified"]
          and feeds.category(i) != "drop"]  # Bangladesh-topic bad
    bn.sort(key=lambda i: (0 if feeds.is_india(i) else 1, -feeds.trend_score(i)))  # trending age
    # India/WB dominate (Bagbul 2026-12-15), World section alada choto
    desher = [i for i in bn if feeds.category(i) == "desher"][:28]
    world = [i for i in bn if feeds.category(i) == "world"][:12]
    bn = desher + world
    seen, out = [], []
    for it in bn:
        if any(feeds.match_score(it, s)[0] >= 6 for s in seen):
            continue
        seen.append(it)
        summary = rewrite.strip_source_mentions(rewrite.rewrite((it.get("summary") or "")[:500]))
        out.append({
            "id": it["id"],
            "title": rewrite.strip_source_mentions(it["title"]),
            "summary": summary,
            "category": feeds.category(it),
            "image": it.get("image") or "",
            "trend": round(feeds.trend_score(it), 1),
            "published": it.get("fetched") or datetime.now(timezone.utc).isoformat(),
        })
        if len(out) >= max_items:
            break
    payload = {"updated": datetime.now(IST).isoformat(), "items": out}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(payload, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(f"[web] exported {len(out)} items -> data/news.json")
    return payload

if __name__ == "__main__":
    export()
