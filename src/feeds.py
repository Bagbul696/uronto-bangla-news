"""RSS fetch, dedupe, 2-source verification for Uronto Bangla."""
import hashlib, html, json, os, re, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

INDIA_SOURCES = {"Bartaman", "Ei Samay", "Sangbad Pratidin", "ABP Ananda",
                 "HT Bangla", "Kolkata24x7", "News18 Bangla", "Anandabazar"}
# Bagbul 2026-12-15: India/West Bengal Bangla news dominate. Bangladesh
# outlets (BBC Bangla/Prothom Alo/JagoNews24/Daily Star) REMOVED entirely.
# News18 Bangla/Anandabazar direct RSS 403 -> Google News RSS (IN edition).
# Zee 24 Ghanta: no usable feed (403 / keyword junk) -> skipped.
_GN = "https://news.google.com/rss/search?q=site%3A{}+when%3A1d&hl=bn&gl=IN&ceid=IN%3Abn"
FEEDS = [  # (name, [primary, backup...], lang) — Desher = India/West Bengal
    ("Ei Samay", ["https://eisamay.com/feed", _GN.format("eisamay.com")], "bn"),
    ("Sangbad Pratidin", ["https://www.sangbadpratidin.in/feed", _GN.format("sangbadpratidin.in")], "bn"),
    ("ABP Ananda", ["https://bengali.abplive.com/home/feed", _GN.format("bengali.abplive.com")], "bn"),
    ("Kolkata24x7", ["https://kolkata24x7.in/feed", _GN.format("kolkata24x7.in")], "bn"),
    ("News18 Bangla", [_GN.format("bengali.news18.com")], "bn"),
    ("Anandabazar", [_GN.format("anandabazar.com")], "bn"),
    ("HT Bangla", ["https://www.hindustantimes.com/feeds/rss/bengali/rssfeed.xml"], "bn"),
    # English world feeds: cross-verification only, never displayed as-is
    ("BBC World", ["https://feeds.bbci.co.uk/news/world/rss.xml",
                   "https://feeds.bbci.co.uk/news/rss.xml"], "en"),
    ("Al Jazeera", ["https://www.aljazeera.com/xml/rss/all.xml"], "en"),
]
CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "state", "feed_cache.json")
INDIA_KEYS = ["ভারত", "দিল্লি", "কলকাতা", "পশ্চিমবঙ্গ", "মোদী", "মমতা", "মুম্বাই",
              "চেন্নাই", "বেঙ্গালুরু", "হায়দরাবাদ", "উত্তর প্রদেশ", "বিহার", "আসাম",
              "ত্রিপুরা", "কেরালা", "গুজরাট", "রাজস্থান", "পাঞ্জাব", "ঝাড়খণ্ড",
              "ওড়িশা", "মধ্যপ্রদেশ", "মুর্শিদাবাদ", "নদিয়া", "হাওড়া", "হুগলি",
              "শিলিগুড়ি", "দার্জিলিং", "মালদহ", "বর্ধমান", "মেদিনীপুর", "বাঁকুড়া",
              "পুরুলিয়া", "বীরভূম", "কোচবিহার", "জলপাইগুড়ি", "আলিপুরদুয়ার",
              "উত্তরবঙ্গ", "দক্ষিণবঙ্গ", "লোকসভা", "রাজ্যসভা", "বিধানসভা",
              "কুলটি", "আসানসোল", "দুর্গাপুর", "রানিগঞ্জ", "শিল্পাঞ্চল",
              "india", "delhi", "kolkata", "modi", "mumbai"]
WORLD_KEYS = ["আমেরিকা", "ট্রাম্প", "রাশিয়া", "পুতিন", "ইউক্রেন", "ইসরায়েল",
              "গাজা", "প্যালেস্তাইন", "ইরান", "চিন", "বেজিং", "পাকিস্তান",
              "ব্রিটেন", "লন্ডন", "ফ্রান্স", "জার্মানি", "জাপান", "অস্ট্রেলিয়া",
              "কানাডা", "জাতিসংঘ", "হোয়াইট হাউস", "ক্রেমলিন", "ন্যাটো",
              "ইউরোপ", "আফ্রিকা", "ওয়াশিংটন", "মস্কো", "কিয়েভ", "তেহরান",
              "লেবানন", "সিরিয়া", "আফগানিস্তান", "নেপাল", "শ্রীলঙ্কা",
              "মালদ্বীপ", "মায়ানমার", "আন্তর্জাতিক", "বিশ্বকাপ"]
# Bangladesh-topic items dropped unless a strong India angle (Bagbul rule)
BD_KEYS = ["বাংলাদেশ", "ঢাকা", "চট্টগ্রাম", "সিলেট", "রাজশাহী", "খুলনা",
           "বরিশাল", "রংপুর", "কুমিল্লা", "নারায়ণগঞ্জ", "বিজিবি", "সাভার"]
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
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"})
                raw = urllib.request.urlopen(req, timeout=timeout).read()
                root = ET.fromstring(raw)
                items = []
                for it in list(root.iter("item"))[:50]:
                    g = lambda tag: clean(it.findtext(tag) or "")
                    title, link, desc = g("title"), g("link"), g("description")
                    if not title or not link:
                        continue
                    if "news.google.com" in link:  # Google News RSS wrapper
                        title = re.sub(r"\s+-\s+[^-]{2,40}$", "", title).strip()
                        desc = ""  # desc is a link list, not a summary
                    image = ""
                    for el in it.iter():
                        if el.tag.endswith(("}content", "}thumbnail", "enclosure")) \
                                and (el.get("url") or "").startswith("http"):
                            image = el.get("url"); break
                    if not image:
                        m = re.search(r'<img[^>]+src="([^"]+)"',
                                      it.findtext("description") or "")
                        if m:
                            image = html.unescape(m.group(1))
                    pub_ts = None
                    try:
                        from email.utils import parsedate_to_datetime
                        pub_ts = parsedate_to_datetime(g("pubDate")).timestamp()
                    except Exception:
                        pass
                    items.append({"title": title, "link": link, "summary": desc[:600],
                                  "image": image, "published_ts": pub_ts,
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

def _fetch_bartaman(limit=30):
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
            summary, image = "", ""
            try:
                r2 = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
                page = urllib.request.urlopen(r2, timeout=10).read(120000).decode("utf-8", "ignore")
                m = re.search(r'property="og:description" content="([^"]+)"', page) or \
                    re.search(r'name="description" content="([^"]+)"', page)
                if m:
                    summary = clean(m.group(1))[:500]
                mi = re.search(r'property="og:image" content="([^"]+)"', page) or \
                    re.search(r'name="twitter:image" content="([^"]+)"', page)
                if mi:
                    image = html.unescape(mi.group(1))
            except Exception:
                pass
            pub_ts = None
            try:
                pub_ts = datetime.fromisoformat(
                    clean(url.findtext("n:news/n:publication_date", "", ns))
                    .replace("Z", "+00:00")).timestamp()
            except Exception:
                pass
            items.append({"title": title, "link": link, "summary": summary,
                          "image": image, "published_ts": pub_ts,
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

def category(item):
    """desher (India/WB) / world / drop (Bangladesh-topic, no India angle).
    Topic-based, not source-based: India outlets' world stories -> world,
    their local WB stories (no keyword) -> desher by default."""
    t = (item["title"] + " " + item.get("summary", "")).lower()
    india = any(k.lower() in t for k in INDIA_KEYS)
    if any(k in t for k in BD_KEYS) and not india:
        return "drop"
    if india:
        return "desher"
    if any(k in t for k in WORLD_KEYS):
        return "world"
    return "desher" if item.get("source") in INDIA_SOURCES else "world"

def is_india(item):
    return category(item) == "desher"

HEAT_KEYS = ["ব্রেকিং", "হামলা", "নিহত", "মৃত্যু", "বিস্ফোরণ", "আগুন", "ঝড়",
             "বৃষ্টি", "ভূমিকম্প", "গ্রেফতার", "জয়", "রেকর্ড", "সেঞ্চুরি",
             "নির্বাচন", "যুদ্ধ", "দুর্ঘটনা", "ভাইরাল", "বড়", "জরুরি",
             "উদ্ধার", "ধস", "বন্যা", "খুন", "ধর্ষণ", "ইস্তফা", "নিষেধাজ্ঞা"]
# Evergreen filler is NOT trending news (Bagbul 2026-12-16: trending post
# hocche na — horoscope was ranking #1 via false multi-source matches).
LOW_KEYS = ["রাশিফল", "জ্যোতিষ", "কুণ্ডলী", "বাস্তু", "সংখ্যাতত্ত্ব",
            "আজকের দিন", "শুভ সময়", "রাহুকাল", "কুইজ", "ধাঁধা", "রাশির",
            "জাতক", "ভাগ্য ফিরবে", "ট্যারো",
            "horoscope", "astrology"]
def is_low_value(item):
    t = (item.get("title") or "").lower()
    return any(k in t for k in LOW_KEYS)

# Real trending signal: Google News Top Stories (Bangla, India) + Google
# Trends India. Used ONLY as a ranking boost (titles matched by tokens);
# source names/links from there are never shown (Bagbul rule).
_TREND_URLS = ["https://news.google.com/rss?hl=bn&gl=IN&ceid=IN:bn",
               "https://news.google.com/rss/headlines/section/topic/NATION?hl=bn&gl=IN&ceid=IN:bn",
               "https://trends.google.com/trending/rss?geo=IN"]
_trend_cache = {"ts": 0, "titles": []}
def trending_titles():
    if time.time() - _trend_cache["ts"] < 1800 and _trend_cache["titles"]:
        return _trend_cache["titles"]
    titles = []
    for url in _TREND_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            root = ET.fromstring(urllib.request.urlopen(req, timeout=15).read())
            for it in list(root.iter("item"))[:40]:
                t = clean(it.findtext("title") or "")
                t = re.sub(r"\s+-\s+[^-]{2,40}$", "", t).strip()
                if t:
                    titles.append(t)
        except Exception as e:
            print("[trend] signal fetch fail (ranking cholbe):", e)
    if titles:
        _trend_cache.update(ts=time.time(), titles=titles)
        print(f"[trend] {len(titles)} trending signal titles")
    return titles

def trend_boost(item, titles):
    """+boost if this story matches a currently-trending headline/keyword."""
    if not titles or is_low_value(item):
        return 0
    mine = tokens(item["title"])
    best = 0
    for t in titles:
        shared = mine & tokens(t)
        if len(shared) >= 3:
            best = max(best, 22)
        elif len(shared) == 2 and any(any(c.isdigit() for c in w) or len(w) > 5 for w in shared):
            best = max(best, 12)
    return best

def trend_score(item, now=None):
    """Trending rank: real trending match + multi-source + heat + recency.
    Recency fades in ~11h so yesterday's story cannot stay on top."""
    now = now or datetime.now(timezone.utc)
    score = min(len(item.get("sources", [item.get("source")])), 3) * 8
    t = item["title"] + " " + item.get("summary", "")
    score += min(sum(4 for k in HEAT_KEYS if k in t), 16)
    score += 4 if any(c.isdigit() for c in item["title"]) else 0
    ts = item.get("published_ts")
    if ts:
        age_h = max(0.0, (now.timestamp() - ts) / 3600)
        score += max(0.0, 32 - age_h * 3)
        if age_h > 24:
            score -= 25
    else:
        score += 8  # unknown date: neutral, not freshest
    if item.get("image"):
        score += 3
    # summary-ala khobor age: title-only item = choto/unclear bulletin
    sl = len(item.get("summary", ""))
    score += 12 if sl >= 250 else (7 if sl >= 100 else (3 if sl >= 40 else 0))
    score += item.get("trend_boost", 0)
    # Growth fix 2026-12-19: West Bengal/India emotional-local stories
    # are what actually got views (Mamata tea stall, Mohun Bagan, mine
    # rescue); dry international filler got ~0. Weight local first.
    if category(item) == "desher":
        score += 6
        if any(k in t for k in LOCAL_EMOTIONAL_KEYS):
            score += 8
    elif not any(k in t for k in HEAT_KEYS):
        score -= 4  # dry world item, no heat: deprioritize
    if is_low_value(item):
        score -= 60
    return score

LOCAL_EMOTIONAL_KEYS = ["মমতা", "মোহনবাগান", "ইস্টবেঙ্গল", "কলকাতা", "উদ্ধার",
                        "মৃত্যু", "নিহত", "আহত", "দুর্ঘটনা", "আগুন", "বন্যা",
                        "ঝড়", "বৃষ্টি", "জয়", "চ্যাম্পিয়ন", "রেকর্ড",
                        "ভাইরাল", "চাঞ্চল্য", "বিস্ফোরণ", "গ্রেফতার", "খুন"]

def match_score(a, b):
    """Shared significant tokens; numbers/proper nouns weigh more."""
    ta, tb = tokens(a["title"] + " " + a["summary"][:200]), tokens(b["title"] + " " + b["summary"][:200])
    shared = ta & tb
    score = sum(3 if any(c.isdigit() for c in w) else 1 for w in shared)
    return score, shared

def verify(items):
    """Attach sources[]; verified = same event in >=2 feeds, or India outlet."""
    for it in items:
        srcs = {it["source"]}
        for other in items:
            if other["id"] == it["id"] or other["source"] == it["source"]:
                continue
            score, shared = match_score(it, other)
            if score >= 5 and len(shared) >= 3:
                srcs.add(other["source"])
        it["sources"] = sorted(srcs)
        it["verified"] = len(srcs) >= 2 or it["source"] in INDIA_SOURCES
        it["verify_note"] = ("2-source: " + ", ".join(it["sources"])) if len(srcs) >= 2 \
            else "India outlet lane"
    titles = trending_titles()
    for it in items:
        it["trend_boost"] = trend_boost(it, titles)
    return items

def headline_hash(title):
    """Stable hash of the normalized headline (growth fix 2026-12-19:
    same headline was re-uploaded 3x in 4 days because dedupe was by
    article URL id only — a different outlet URL for the same story
    slipped through, and the used-fallback pool re-picked it)."""
    norm = re.sub(r"[^\u0980-\u09ffa-z0-9]", "", (title or "").lower())
    return hashlib.sha1(norm.encode()).hexdigest()[:16]

def load_state(path):
    try:
        st = json.load(open(path))
    except Exception:
        st = {}
    st.setdefault("used_ids", [])
    st.setdefault("used_headlines", [])
    return st

def save_state(path, state):
    d=os.path.dirname(path)
    if d: os.makedirs(d, exist_ok=True)
    state["used_ids"] = state["used_ids"][-2000:]
    state["used_headlines"] = state.get("used_headlines", [])[-2000:]
    json.dump(state, open(path, "w"), ensure_ascii=False, indent=1)

def _enrich(item):
    """Fetch article excerpt so bulletin script is long (8-10 min), not title-only."""
    if len(item.get("summary",""))>=450:
        return item
    try:
        req=urllib.request.Request(item["link"],headers={"User-Agent":"Mozilla/5.0"})
        page=urllib.request.urlopen(req,timeout=12).read(250000).decode("utf-8","ignore")
        paras=[clean(x) for x in re.findall(r"<p[^>]*>(.*?)</p>",page,re.S)]
        text=" ".join(x for x in paras if len(x)>60 and ("\u0980"<=x[0]<="\u09ff" or len(x)>120))
        if len(text)<150:
            m=re.search(r'property="og:description" content="([^"]+)"',page) or re.search(r'name="description" content="([^"]+)"',page)
            if m and len(clean(m.group(1)))>len(text): text=clean(m.group(1))
        if len(text)>len(item.get("summary","")):
            item["summary"]=text[:950]
    except Exception as e:
        print("[enrich] fail",e)
    return item

def select(mode, max_items, state, allow_used_fallback=True):
    items = verify(fetch_all())
    used = set(state["used_ids"])
    used_h = set(state.get("used_headlines", []))
    def _headline_fresh(i):
        return headline_hash(i["title"]) not in used_h
    bn = [i for i in items if i["lang"] == "bn" and i["verified"]
          and category(i) != "drop"]
    now_ts = datetime.now(timezone.utc).timestamp()
    def recent(i):
        ts = i.get("published_ts")
        return not ts or now_ts - ts < 24 * 3600
    fresh=[i for i in bn if i["id"] not in used and recent(i)
           and _headline_fresh(i) and not is_low_value(i)]
    # Live (allow_used_fallback=False): NEVER fall back to already-used
    # stories. Bagbul heard the same khobor bar bar in live on
    # 2026-12-17 — the old 3rd pool ignored used_ids, so once fresh
    # items ran out it re-picked the same top stories every segment.
    # With no fresh pool left, return fewer/none and let live.py wait
    # for new feeds (standby slate covers the gap).
    if mode == "desher":
        pools=[[i for i in fresh if category(i)=="desher"],
               [i for i in fresh if category(i)=="world"]]
        if allow_used_fallback:
            pools.append([i for i in bn if category(i)=="desher" and recent(i)
                and _headline_fresh(i) and not is_low_value(i)])
    elif mode == "world":
        pools=[[i for i in fresh if category(i)=="world"],
               [i for i in fresh if category(i)=="desher"]]
        if allow_used_fallback:
            pools.append([i for i in bn if category(i)=="world" and recent(i)
                and _headline_fresh(i) and not is_low_value(i)])
    else:  # shorts/breaking: single most-trending fresh story first
        pools=[fresh, [i for i in bn if recent(i) and _headline_fresh(i)
                       and not is_low_value(i)]]
    picked=[]
    for pool in pools:
        pool.sort(key=lambda i:-trend_score(i))
        for it in pool:
            def _dup(p):
                ta,tb=tokens(it["title"]),tokens(p["title"])
                jac=len(ta&tb)/max(1,len(ta|tb))
                return it["id"]==p["id"] or match_score(it,p)[0]>=6 or jac>=0.35
            if any(_dup(p) for p in picked):
                continue
            picked.append(it)
            if len(picked)>=max_items: break
        if len(picked)>=max_items: break
    picked.sort(key=lambda i:-trend_score(i))  # trending first: video+cards
    for it in picked:
        print(f"[trend] {trend_score(it):.0f} boost={it.get('trend_boost',0)}"
              f" src={len(it.get('sources',[]))} {it['title'][:60]}")
    print(f"[select] {mode}: {len(picked)}/{max_items} items")
    return [_enrich(i) for i in picked]
