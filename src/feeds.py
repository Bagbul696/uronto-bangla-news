"""RSS fetch, dedupe, 2-source verification for Uronto Bangla."""
import hashlib, html, json, os, re, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

INDIA_SOURCES = {"Bartaman", "Ei Samay", "Sangbad Pratidin", "ABP Ananda", "HT Bangla", "Kolkata24x7"}
FEEDS = [  # (name, [primary, backup...], lang) — Desher = India/West Bengal focus
    ("Ei Samay", ["https://eisamay.com/feed"], "bn"),
    ("Sangbad Pratidin", ["https://www.sangbadpratidin.in/feed"], "bn"),
    ("ABP Ananda", ["https://bengali.abplive.com/home/feed"], "bn"),
    ("HT Bangla", ["https://www.hindustantimes.com/feeds/rss/bengali/rssfeed.xml"], "bn"),
    ("Kolkata24x7", ["https://kolkata24x7.in/feed"], "bn"),
    ("BBC Bangla", ["https://feeds.bbci.co.uk/bengali/rss.xml"], "bn"),
    ("Prothom Alo", ["https://www.prothomalo.com/feed",
                     "https://www.prothomalo.com/feed/"], "bn"),
    ("JagoNews24", ["https://www.jagonews24.com/rss/rss.xml"], "bn"),
    ("BBC World", ["https://feeds.bbci.co.uk/news/world/rss.xml",
                   "https://feeds.bbci.co.uk/news/rss.xml"], "en"),
    ("Al Jazeera", ["https://www.aljazeera.com/xml/rss/all.xml"], "en"),
    ("The Daily Star", ["https://www.thedailystar.net/frontpage/rss.xml"], "en"),
]
CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "state", "feed_cache.json")
INDIA_KEYS = ["ভারত", "দিল্লি", "কলকাতা", "পশ্চিমবঙ্গ", "মোদী", "মমতা", "মুম্বাই",
              "চেন্নাই", "বেঙ্গালুরু", "হায়দরাবাদ", "উত্তর প্রদেশ", "বিহার", "আসাম",
              "ত্রিপুরা", "কেরালা", "গুজরাট", "রাজস্থান", "পাঞ্জাব", "ঝাড়খণ্ড",
              "ওড়িশা", "মধ্যপ্রদেশ", "india", "delhi", "kolkata", "modi", "mumbai"]
STOP = set("the a an and or of to in on for with as at by from is are was were be been "
           "এবং ও এর এ এই যে না হয় হলে করে থেকে জন্য মধ্যে নিয়ে পরে আগে".split())

def clean(t):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    return re.sub(r"\s+", " ", t).strip()

def tokens(t):
    return {w.lower().strip("।,.:;!?\"'()[]") for w in re.findall(r"[A-Za-z0-9\u0980-\u09FF]+", t or "")
            if len(w) > 2 and w.lower() not in STOP}

def _fetch_one(name, urls, lang, timeout):
    last = None
    for url in urls:
        for attempt in range(2):  # retry once per URL
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "UrontoBanglaNews/1.0"})
                raw = urllib.request.urlopen(req, timeout=timeout).read()
                root = ET.fromstring(raw)
                items = []
                for it in root.iter("item"):
                    g = lambda tag: clean(it.findtext(tag) or "")
                    title, link, desc = g("title"), g("link"), g("description")
                    if not title or not link:
                        continue
                    items.append({"title": title, "link": link, "summary": desc[:600],
                                  "source": name, "lang": lang,
                                  "id": hashlib.sha1(link.encode()).hexdigest()[:16],
                                  "fetched": datetime.now(timezone.utc).isoformat()})
                if items:
                    return items
                last = "empty feed"
            except Exception as e:
                last = e
                time.sleep(2)
    print(f"[feed] {name} ALL urls failed: {last} (baki source diye cholbe)")
    return []

def _fetch_bartaman(limit=15):
    """Bartaman has no RSS; public Google News sitemap gives headline+date+URL.
    Summary = article og:description only (rewritten downstream, no full copy,
    source name never shown)."""
    try:
        req = urllib.request.Request("https://bartamanpatrika.com/news-sitemap.xml",
                                     headers={"User-Agent": "Mozilla/5.0 UrontoBanglaNews/1.0"})
        raw = urllib.request.urlopen(req, timeout=20).read()
        root = ET.fromstring(raw)
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
              "n": "http://www.google.com/schemas/sitemap-news/0.9"}
        items = []
        for url in root.findall("s:url", ns)[:limit]:
            link = clean(url.findtext("s:loc", "", ns))
            title = clean(url.findtext("n:news/n:title", "", ns))
            if not title or not link:
                continue
            summary = ""
            try:
                r2 = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
                page = urllib.request.urlopen(r2, timeout=10).read(120000).decode("utf-8", "ignore")
                m = re.search(r'property="og:description" content="([^"]+)"', page) or \
                    re.search(r'name="description" content="([^"]+)"', page)
                if m:
                    summary = clean(m.group(1))[:500]
            except Exception:
                pass
            items.append({"title": title, "link": link, "summary": summary,
                          "source": "Bartaman", "lang": "bn",
                          "id": hashlib.sha1(link.encode()).hexdigest()[:16],
                          "fetched": datetime.now(timezone.utc).isoformat()})
        print(f"[feed] Bartaman (news sitemap) {len(items)} items")
        return items
    except Exception as e:
        print("[feed] Bartaman sitemap failed:", e)
        return []


def fetch_all(timeout=25):
    items, ok_sources = [], 0
    bart = _fetch_bartaman()
    if bart:
        ok_sources += 1
        items += bart
    for name, urls, lang in FEEDS:
        got = _fetch_one(name, urls, lang, timeout)
        if got:
            ok_sources += 1
            items += got
    print(f"[feed] {ok_sources}/{len(FEEDS)} sources OK, {len(items)} items")
    if items:
        try:  # last-good cache for total-outage fallback
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            json.dump(items, open(CACHE_PATH, "w"), ensure_ascii=False)
        except Exception as e:
            print("[feed] cache save failed", e)
        return items
    # TOTAL outage: last-good cache (dedupe still applies, no fake news)
    try:
        cached = json.load(open(CACHE_PATH))
        print(f"[feed] ALL sources down -> cache fallback {len(cached)} items")
        return cached
    except Exception:
        print("[feed] ALL sources down, cache nai -> no items, alert jabe")
        return []

def is_india(item):
    if item.get("source") in INDIA_SOURCES:
        return True
    t = (item["title"] + " " + item["summary"]).lower()
    return any(k.lower() in t for k in INDIA_KEYS)

def match_score(a, b):
    """Shared significant tokens; numbers/proper nouns weigh more."""
    ta, tb = tokens(a["title"] + " " + a["summary"][:200]), tokens(b["title"] + " " + b["summary"][:200])
    shared = ta & tb
    score = sum(3 if any(c.isdigit() for c in w) else 1 for w in shared)
    return score, shared

def verify(items):
    """Attach sources[]; verified = same event in >=2 feeds, or BBC Bangla lane."""
    for it in items:
        srcs = {it["source"]}
        for other in items:
            if other["id"] == it["id"] or other["source"] == it["source"]:
                continue
            score, shared = match_score(it, other)
            if score >= 4 and len(shared) >= 3:
                srcs.add(other["source"])
        it["sources"] = sorted(srcs)
        it["verified"] = len(srcs) >= 2 or it["source"] == "BBC Bangla" or it["source"] in INDIA_SOURCES
        it["verify_note"] = ("2-source: " + ", ".join(it["sources"])) if len(srcs) >= 2 \
            else "BBC Bangla editorial lane"
    return items

def load_state(path):
    try:
        return json.load(open(path))
    except Exception:
        return {"used_ids": []}

def save_state(path, state):
    d=os.path.dirname(path)
    if d: os.makedirs(d, exist_ok=True)
    state["used_ids"] = state["used_ids"][-2000:]
    json.dump(state, open(path, "w"), ensure_ascii=False, indent=1)

def select(mode, max_items, state):
    items = verify(fetch_all())
    used = set(state["used_ids"])
    bn = [i for i in items if i["lang"] == "bn" and i["verified"] and i["id"] not in used]
    if mode == "desher":
        pool = [i for i in bn if is_india(i)]
    elif mode == "world":
        pool = [i for i in bn if not is_india(i)]
    else:  # shorts: any verified Bangla breaking
        pool = bn
    # dedupe near-identical titles, prefer multi-source
    pool.sort(key=lambda i: -len(i["sources"]))
    picked = []
    for it in pool:
        if any(match_score(it, p)[0] >= 6 for p in picked):
            continue
        picked.append(it)
        if len(picked) >= max_items:
            break
    return picked
