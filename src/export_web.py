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

TAG_KEYWORDS = {
 "kolkata": ["কলকাতা", "হাওড়া", "শিয়ালদহ"],
 "rajya": ["পশ্চিমবঙ্গ", "মমতা", "নবান্ন", "মুর্শিদাবাদ", "নদিয়া", "মালদহ", "শিলিগুড়ি", "উত্তরবঙ্গ", "বিধানসভা"],
 "desh": ["ভারত", "দিল্লি", "মোদী", "লোকসভা", "মুম্বাই"],
 "bidesh": ["আমেরিকা", "ট্রাম্প", "রাশিয়া", "চীন", "ইউক্রেন", "ইজরায়েল", "গাজা"],
 "khela": ["ক্রিকেট", "ফুটবল", "আইপিএল", "IPL", "ম্যাচ", "উইকেট", "বিশ্বকাপ", "গোল"],
 "binodon": ["সিনেমা", "অভিনেতা", "অভিনেত্রী", "ট্রেলার", "বলিউড", "টলিউড", "সিরিয়াল"],
 "byabsa": ["বাজার", "শেয়ার", "সোনার দাম", "বাণিজ্য", "অর্থনীতি", "ব্যাঙ্ক", "টাকা"],
 "rajneeti": ["বিজেপি", "তৃণমূল", "কংগ্রেস", "নির্বাচন", "ভোট", "মন্ত্রী", "সাংসদ"],
 "abhawa": ["বৃষ্টি", "ঝড়", "আবহাওয়া", "তাপমাত্রা", "শীত", "ঘূর্ণিঝড়"],
}
def tags_of(it):
    t = (it.get("title") or "") + " " + (it.get("summary") or "")
    out = [k for k, ks in TAG_KEYWORDS.items() if any(x in t for x in ks)]
    cat = feeds.category(it)
    if cat == "world" and "bidesh" not in out: out.append("bidesh")
    if cat == "desher" and "desh" not in out and "rajya" not in out: out.append("desh")
    return out[:5]

def export(max_items=40):
    items = feeds.verify(feeds.fetch_all())
    bn = [i for i in items if i["lang"] == "bn" and i["verified"]
          and feeds.category(i) != "drop"]  # Bangladesh-topic bad
    # Trending first (Bagbul 2026-12-16): trend_score already carries
    # recency decay + real trending-match boost + low-value penalty, so
    # sorting by it puts hot fresh news on top and horoscope/filler last.
    # 24h er purono bad (Sunday article alada preserve hoy niche).
    now_ts = datetime.now(timezone.utc).timestamp()
    bn = [i for i in bn if not i.get("published_ts") or now_ts - i["published_ts"] < 24 * 3600]
    bn.sort(key=lambda i: -feeds.trend_score(i))
    # dedupe BEFORE quota slice, else duplicates eat the quota (15-item bug)
    deduped = []
    for it in bn:
        if any(feeds.match_score(it, s)[0] >= 6 for s in deduped):
            continue
        deduped.append(it)
    # India/WB dominate (Bagbul 2026-12-15), World section alada choto
    desher = [i for i in deduped if feeds.category(i) == "desher"][:28]
    world = [i for i in deduped if feeds.category(i) == "world"][:12]
    bn = sorted(desher + world, key=lambda i: -feeds.trend_score(i))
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
            "tags": tags_of(it),
            "published": (datetime.fromtimestamp(it["published_ts"], timezone.utc).isoformat()
                          if it.get("published_ts") else it.get("fetched")
                          or datetime.now(timezone.utc).isoformat()),
        })
        if len(out) >= max_items:
            break
    # Sunday Special article 14 din thakbe (bulletin export muche debe na)
    try:
        old = json.load(open(OUT)).get("items", [])
        cutoff = datetime.now(IST) - timedelta(days=14)
        for i in old:
            if i.get("category") == "sunday":
                try:
                    pub = datetime.fromisoformat(i.get("published", ""))
                except Exception:
                    pub = datetime.now(IST)
                if pub >= cutoff and all(o["id"] != i["id"] for o in out):
                    out.insert(0, i)
    except Exception as e:
        print("[web] sunday preserve skip:", e)
    payload = {"updated": datetime.now(IST).isoformat(), "items": out[:41]}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(payload, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(f"[web] exported {len(out)} items -> data/news.json")
    return payload

if __name__ == "__main__":
    export()
