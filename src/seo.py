"""Viral SEO metadata generator: title/description/tags/thumbnail text.
Bangla+English mix, curiosity hook, date, hashtags, chapters, affiliate block.
Viewer copy never says the affiliate network name; section is "Shopping Deals".
Only verified link patterns are constructed; product pool lives in
data/affiliate_pool.json (no invented links)."""
import json, os, re
from urllib.parse import quote

ROOT = os.path.join(os.path.dirname(__file__), "..")
HOOKS = {
    "world": ["বিশ্বজুড়ে তোলপাড়!", "সারা বিশ্বে যা ঘটছে", "আজকের সবচেয়ে বড় খবর"],
    "desher": ["দেশজুড়ে আলোচনা!", "আজকের বড় খবর", "সবাই যা জানতে চাইছে"],
    "shorts": ["এইমাত্র পাওয়া খবর!", "Breaking!", "সর্বশেষ আপডেট"],
}
TOPIC_TAGS = {
    "war": (["যুদ্ধ", "World War News", "Breaking News"], ["war", "army", "missile", "attack", "যুদ্ধ", "হামলা", "সেনা"]),
    "cricket": (["ক্রিকেট", "Cricket News", "খেলার খবর"], ["cricket", "ক্রিকেট", "wicket", "match", "রান"]),
    "weather": (["আবহাওয়ার খবর", "Weather Update", "ঝড় বৃষ্টি"], ["weather", "rain", "storm", "বৃষ্টি", "ঝড়", "আবহাওয়া"]),
    "economy": (["অর্থনীতি", "Business News", "টাকা পয়সা"], ["dollar", "market", "ডলার", "বাজার", "টাকা", "অর্থ"]),
    "politics": (["রাজনীতি", "Politics News", "সরকার"], ["election", "minister", "নির্বাচন", "মন্ত্রী", "সরকার"]),
}

def topics_of(items):
    text = " ".join(it["title"] + " " + it.get("summary", "") for it in items).lower()
    return [t for t, (_, keys) in TOPIC_TAGS.items() if any(k in text for k in keys)]

def viral_title(items, mode, now, variant=0):
    label = {"world": "আজকের বিশ্ব সংবাদ", "desher": "আজকের দেশের সংবাদ",
             "shorts": "সর্বশেষ খবর"}[mode]
    hook = HOOKS[mode][variant % len(HOOKS[mode])]
    lead = re.sub(r"\s+", " ", items[0]["title"]).strip().rstrip("।")
    date = now.strftime("%d %B %Y")
    suffix = " | Uronto Bangla News" if mode == "shorts" else f" | {label} {date} | Uronto Bangla News"
    room = 100 - len(hook) - 1 - len(suffix)
    if len(lead) > room:
        lead = lead[:room].rsplit(" ", 1)[0] + "…"
    return f"{hook} {lead}{suffix}"

def thumbnail_text(items, mode):
    """2-4 word punch text for thumbnail overlay (formula: hook + keyword)."""
    words = [w for w in re.split(r"\s+", items[0]["title"]) if len(w) > 2][:4]
    return " ".join(words)[:40]

def affiliate_block(items):
    """Shopping Deals section from stored pool; constructs only verified
    patterns: Flipkart via affid/affExtParam1, Amazon via tag."""
    pool_path = os.path.join(ROOT, "data", "affiliate_pool.json")
    try:
        pool = json.load(open(pool_path))
    except Exception:
        pool = {"products": []}
    topics = set(topics_of(items)) | {"general"}
    picks = [p for p in pool.get("products", []) if p.get("theme", "general") in topics][:6]
    if len(picks) < 4:
        picks += [p for p in pool.get("products", []) if p not in picks][: 4 - len(picks)]
    lines = []
    for i, p in enumerate(picks[:6], 1):
        url = p.get("url", "")
        if p.get("store") == "flipkart" and url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}affid=adminpais&affExtParam1=EPTG2041730"
        elif p.get("store") == "amazon" and url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}tag=extrape2003-21"
        if url:
            lines.append(f"{i}. {p.get('name','Product')} - {url}")
    block = ["🛍️ Shopping Deals (আজকের সেরা অফার):"]
    block += lines if lines else ["(আজকের অফার শীঘ্রই আসছে)"]
    block.append("Disclosure: এই লিংক থেকে কিনলে আমরা সামান্য কমিশন পেতে পারি, আপনার দাম বাড়বে না।")
    return "\n".join(block)

def description(items, mode, now, chapters=None):
    date = now.strftime("%d %B %Y")
    label = {"world": "আজকের বিশ্ব সংবাদ", "desher": "আজকের দেশের সংবাদ",
             "shorts": "সর্বশেষ খবর"}[mode]
    parts = [f"🔴 {label} | {date} | Uronto Bangla News — সারা বিশ্বের সর্বশেষ খবর, প্রতিদিন।",
             "", "📌 আজকের খবর:"]
    parts += [f"• {it['title']} (সূত্র: {it['source']}) {it['link']}" for it in items]
    if chapters:
        parts += ["", "⏱️ Chapters:"] + chapters
    parts += ["", "📲 Telegram: https://t.me/urontobangla",
              "📲 BS Deals India: https://t.me/bsdealsindia", "",
              affiliate_block(items), "",
              "#UrontoBangla #BanglaNews #WorldNews #বাংলাখবর #আজকেরখবর #BreakingNews"]
    return "\n".join(parts)

def tags(items, mode):
    base = ["Uronto Bangla", "Bangla News", "World News", "বাংলা খবর", "আজকের খবর",
            "breaking news bangla", "bangla news today", "world news bangla",
            "আন্তর্জাতিক সংবাদ", "সর্বশেষ খবর"]
    for t in topics_of(items):
        base += TOPIC_TAGS[t][0]
    if mode == "desher":
        base += ["দেশের খবর", "India News Bangla"]
    seen, out = set(), []
    for t in base:
        if t.lower() not in seen:
            seen.add(t.lower()); out.append(t)
    return out[:30]
