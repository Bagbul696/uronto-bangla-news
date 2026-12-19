"""Viral SEO metadata generator: title/description/tags/thumbnail text.

Title/description pattern adapted (safe version) from high-ranking Bangla
international-news bulletins: Bangla headline + Bangla date, then
"International News | ajker khobor" keyword tail; description carries a
keyword paragraph (Bangla + Roman variants), hashtag set and tags.
Only the metadata pattern is adopted -- all video content is our own
(script, voice, cards, stock B-roll); no third-party clips are reused.
Viewer copy never says the affiliate network name; section is
"Shopping Deals". Only verified link patterns are constructed; product
pool lives in data/affiliate_pool.json (no invented links)."""
import json, os, re

ROOT = os.path.join(os.path.dirname(__file__), "..")
FACEBOOK_URL = "https://www.facebook.com/1482340651635075"  # Uronto Bangla Page (100-follower live goal)

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন",
             "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]

def bangla_date(now):
    """15 December 2026 -> ১৫ ডিসেম্বর ২০২৬"""
    return (f"{now.day} {BN_MONTHS[now.month - 1]} {now.year}"
            .translate(BN_DIGITS))

HOOKS = {
    "world": ["বিশ্বজুড়ে তোলপাড়!", "সারা বিশ্বে যা ঘটছে", "আজকের সবচেয়ে বড় খবর"],
    "desher": ["দেশজুড়ে আলোচনা!", "আজকের বড় খবর", "সবাই যা জানতে চাইছে"],
    "shorts": ["এইমাত্র পাওয়া খবর!", "Breaking!", "সর্বশেষ আপডেট"],
}
# topic -> (tags, detect keywords, description keywords)
TOPIC_TAGS = {
    "war": (["যুদ্ধ", "World War News", "Breaking News", "juddher khobor"],
            ["war", "army", "missile", "attack", "যুদ্ধ", "হামলা", "সেনা"],
            ["juddher khobor", "যুদ্ধের খবর", "world war news", "hamlar khobor",
             "হামলার খবর", "military news", "sena bahini news"]),
    "cricket": (["ক্রিকেট", "Cricket News", "খেলার খবর", "khelar khobor"],
                ["cricket", "ক্রিকেট", "wicket", "match", "রান"],
                ["cricket news", "ক্রিকেট খবর", "khelar khobor", "খেলার খবর",
                 "live cricket update", "match result"]),
    "weather": (["আবহাওয়ার খবর", "Weather Update", "ঝড় বৃষ্টি", "abohawar khobor"],
                ["weather", "rain", "storm", "বৃষ্টি", "ঝড়", "আবহাওয়া"],
                ["abohawar khobor", "আবহাওয়ার খবর", "weather update bangla",
                 "jhor brishti", "ঝড় বৃষ্টির খবর"]),
    "economy": (["অর্থনীতি", "Business News", "টাকা পয়সা", "dollar er dam"],
                ["dollar", "market", "ডলার", "বাজার", "টাকা", "অর্থ"],
                ["dollar er dam", "ডলারের দাম", "bajarer khobor", "বাজারের খবর",
                 "business news bangla", "orthoniti news"]),
    "politics": (["রাজনীতি", "Politics News", "সরকার", "rajnitir khobor"],
                 ["election", "minister", "নির্বাচন", "মন্ত্রী", "সরকার"],
                 ["rajnitir khobor", "রাজনীতির খবর", "election news bangla",
                  "নির্বাচনের খবর", "world politics", "antorjatik rajniti"]),
}

BASE_KEYWORDS = [
    "bangla news", "ajker khobor", "antorjatik khobor", "world news bangla",
    "breaking news", "bangla news today", "ajker bangla khobor",
    "international news", "antorjatik news", "world news today",
    "bangla khobor", "ajker news", "latest bangla news", "bissher khobor",
    "বাংলা খবর", "আজকের খবর", "আন্তর্জাতিক খবর", "বিশ্ব সংবাদ",
    "আজকের আন্তর্জাতিক খবর", "সর্বশেষ খবর", "bangla news live",
    "news bulletin bangla", "top news bangla", "global news bangla",
    "international updates", "taza khobor", "sorbeshesh khobor",
    "ajker boro khobor", "world politics bangla", "bangla songbad",
]
DESHER_KEYWORDS = ["desher khobor", "দেশের খবর", "ajker desher khobor",
                   "india news bangla", "rajyer khobor", "রাজ্যের খবর"]

HASHTAGS = ["#UrontoBangla", "#ajkerkhobor", "#antorjatikkhobor", "#banglanews",
            "#worldnewsbangla", "#internationalnews", "#breakingnews",
            "#banglakhobor", "#আজকেরখবর", "#আন্তর্জাতিকখবর", "#বাংলাখবর",
            "#worldnewstoday", "#latestnews", "#globalnews", "#newstoday"]
TOPIC_HASHTAGS = {
    "war": ["#warnews", "#worldwar"],
    "cricket": ["#cricketnews", "#khelarKhobor"],
    "weather": ["#weatherupdate", "#abohawa"],
    "economy": ["#businessnews", "#dollar"],
    "politics": ["#worldpolitics", "#electionnews"],
}

def topics_of(items):
    text = " ".join(it["title"] + " " + it.get("summary", "") for it in items).lower()
    return [t for t, (_, keys, _) in TOPIC_TAGS.items() if any(k in text for k in keys)]

def _trim_words(text, room):
    """Word-boundary trim, NEVER an ellipsis (audit: truncated "…"
    titles killed CTR; a clean clause beats a cut headline)."""
    if len(text) <= room:
        return text
    clause = re.split(r"[,।—:]", text)[0].strip()
    if 15 <= len(clause) <= room:
        return clause
    out = ""
    for w in text.split():
        if len(out) + (1 if out else 0) + len(w) > room:
            break
        out = (out + " " + w).strip()
    return out or text[:room]

def viral_title(items, mode, now, variant=0):
    """Growth pattern (2026-12-19 audit): bulletin title <=60 visible
    chars = full strongest headline clause + "| আজকের খবর". Date and
    "International News | ajker khobor" tail dropped from the title
    (kept in tags/description). Shorts = full headline + hashtags.
    No fake clickbait claims (India egregious-clickbait rule)."""
    lead = re.sub(r"\s+", " ", items[0]["title"]).strip().rstrip("।")
    if mode == "shorts":
        tail = " #shorts #banglanews #ajkerkhobor"
        return _trim_words(lead, 100 - len(tail)) + tail
    tail = " | আজকের খবর"
    return _trim_words(lead, 60 - len(tail)) + tail

def thumbnail_text(items, mode):
    """3-4 huge words for thumbnail overlay, chosen from the middle
    of the headline so they ADD to the title instead of repeating
    its first words. Rendered >=90px at 1280x720 (render.thumbnail)."""
    words = [w.strip(",।:") for w in re.split(r"\s+", items[0]["title"])
             if len(w.strip(",।:")) > 2]
    if len(words) >= 6:
        pick = words[2:5]
    elif len(words) >= 4:
        pick = words[1:4]
    else:
        pick = words[:3]
    return " ".join(pick)[:40]

def keyword_paragraph(items, mode, now):
    kws = list(BASE_KEYWORDS)
    if mode == "desher":
        kws += DESHER_KEYWORDS
    for t in topics_of(items):
        kws += TOPIC_TAGS[t][2]
    kws += [f"ajker khobor {now.strftime('%d %B %Y')}",
            f"antorjatik khobor {bangla_date(now)}",
            "uronto bangla news", "uronto bangla"]
    seen, out = set(), []
    for k in kws:
        if k.lower() not in seen:
            seen.add(k.lower()); out.append(k)
    return ", ".join(out)

def hashtag_set(items, mode):
    tags_ = list(HASHTAGS)
    if mode == "desher":
        tags_ += ["#desherkhobor", "#দেশেরখবর"]
    if mode == "shorts":
        tags_ = ["#shorts", "#ajkerkhobor", "#banglanews", "#breakingnews",
                 "#antorjatikkhobor", "#UrontoBangla"]
    for t in topics_of(items):
        tags_ += TOPIC_HASHTAGS.get(t, [])
    seen, out = set(), []
    for h in tags_:
        if h.lower() not in seen:
            seen.add(h.lower()); out.append(h)
    return " ".join(out[:18])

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
    if not lines:
        return ""  # placeholder pool: no empty Shopping Deals block
    block = ["🛍️ Shopping Deals (আজকের সেরা অফার):"] + lines
    block.append("Disclosure: এই লিংক থেকে কিনলে আমরা সামান্য কমিশন পেতে পারি, আপনার দাম বাড়বে না।")
    return "\n".join(block)

def description(items, mode, now, chapters=None):
    bdate = bangla_date(now)
    label = {"world": "আজকের আন্তর্জাতিক সব খবর", "desher": "আজকের দেশের সব খবর",
             "shorts": "সর্বশেষ খবর"}[mode]
    lead = re.sub(r"\s+", " ", items[0]["title"]).strip()
    parts = [f"🔴 {lead}",
             f"{label}, {bdate} | International News | ajker khobor | Uronto Bangla News",
             "👉 এই খবর নিয়ে আপনার মতামত কী? Comment এ লিখুন।",
             "প্রতিদিনের সব খবর সবার আগে পেতে Facebook পেজটি Follow করুন, YouTube Subscribe করুন, ভিডিওটি Share করুন।",
             f"👍 Facebook Follow: {FACEBOOK_URL}",
             "", "📌 আজকের খবর:"]
    parts += [f"• {it['title']}" for it in items]
    if chapters:
        parts += ["", "⏱️ Chapters:"] + chapters
    parts += ["", "🌐 সব খবর পড়ুন: https://urontobangla.pages.dev",
              "▶️ YouTube Subscribe: https://www.youtube.com/@UrontoBanglaNews?sub_confirmation=1",
              f"👍 Facebook: {FACEBOOK_URL}",
              "📲 Telegram: https://t.me/urontobangla",
              "📲 BS Deals India: https://t.me/bsdealsindia", ""]
    aff = affiliate_block(items)
    if aff:
        parts += [aff, ""]
    parts += ["Keywords:", keyword_paragraph(items, mode, now), "",
              hashtag_set(items, mode)]
    return "\n".join(parts)

def tags(items, mode):
    base = ["Uronto Bangla", "ajker khobor", "antorjatik khobor", "bangla news",
            "world news bangla", "breaking news", "আজকের খবর", "আন্তর্জাতিক খবর",
            "বাংলা খবর", "bangla news today", "international news",
            "bissher khobor", "latest bangla news", "ajker bangla khobor",
            "world news today", "সর্বশেষ খবর", "bangla khobor", "taza khobor"]
    if mode == "desher":
        base += ["desher khobor", "দেশের খবর", "india news bangla"]
    for t in topics_of(items):
        base += TOPIC_TAGS[t][0]
    seen, out, total = set(), [], 0
    for t in base:
        if t.lower() in seen or total + len(t) + 1 > 450:  # YouTube tag budget
            continue
        seen.add(t.lower()); out.append(t); total += len(t) + 1
    return out[:30]

def engagement_comment(items, mode):
    """First comment posted automatically: question drives replies,
    links drive cross-traffic (website/Telegram/YouTube)."""
    lead = re.sub(r"\s+", " ", items[0]["title"]).strip() if items else ""
    return (f"👉 {lead}\nএই খবর নিয়ে আপনার মতামত কী? Comment এ লিখুন।\n"
            "🌐 সব খবর: https://urontobangla.pages.dev\n"
            "📲 Telegram: https://t.me/urontobangla\n"
            "▶️ YouTube Subscribe: https://www.youtube.com/@UrontoBanglaNews?sub_confirmation=1\n"
            f"👍 Facebook পেজ Follow করুন: {FACEBOOK_URL}")

def card_caption(items, mode, now):
    """Short shareable caption for cards (full description kills reach)."""
    lead = re.sub(r"\s+", " ", items[0]["title"]).strip() if items else ""
    return (f"🔴 {lead}\n👉 আপনার মতামত Comment এ লিখুন, Share করুন।\n"
            "🌐 https://urontobangla.pages.dev | 📲 https://t.me/urontobangla\n"
            "▶️ YouTube Subscribe: https://www.youtube.com/@UrontoBanglaNews?sub_confirmation=1\n"
            f"👍 Facebook Follow: {FACEBOOK_URL}\n"
            + hashtag_set(items, mode))
