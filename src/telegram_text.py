#!/usr/bin/env python3
"""Telegram LONG news text posts for Uronto Bangla.

Full Bangla article per bulletin/story, Telegram HTML formatting
(bold headline, emoji section markers, hashtags),
auto-split over the 4096-char sendMessage limit, free Telegraph
(telegra.ph) Instant View version, pinned summary message, and
inline buttons (YouTube / Facebook / full article).
No salam greeting. No place names in branding.
Source attribution shown NOWHERE (Bagbul rule); 2-source check internal only."""
import html, json, os, re, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import seo, rewrite

ROOT = os.path.join(os.path.dirname(__file__), "..")
TG_STATE = os.path.join(ROOT, "state", "telegraph.json")
CHANNEL = "@urontobangla"
YOUTUBE_URL = "https://www.youtube.com/@UrontoBanglaNews"
FACEBOOK_URL = "https://www.facebook.com/1482340651635075"
WEBSITE_URL = "https://urontobangla.pages.dev"
LABELS = {"world": "🌍 আজকের আন্তর্জাতিক সব খবর",
          "desher": "🇮🇳 আজকের দেশের সব খবর",
          "shorts": "🚨 সর্বশেষ খবর",
          "sunday": "🌟 রবিবারের বিশেষ গল্প"}

def esc(t):
    return html.escape(t or "", quote=False)

def article_html(items, mode, now, video_title=""):
    """Full bulletin article, Telegram HTML."""
    parts = [f"<b>{LABELS[mode]}</b>",
             f"📅 <b>{seo.bangla_date(now)}</b> | <b>Uronto Bangla News</b>",
             "━━━━━━━━━━━━━━━"]
    for i, it in enumerate(items, 1):
        parts.append(f"\n📰 <b>{i}. {esc(it['title'])}</b>")
        if it.get("full_text"):
            parts.append(esc(it["full_text"]))
        else:
            summary = rewrite.strip_source_mentions(rewrite.rewrite((it.get("summary") or "")[:600]))
            if summary:
                parts.append(esc(summary))
    parts += ["\n━━━━━━━━━━━━━━━",
              "📺 <b>ভিডিও বুলেটিন দেখুন</b> নিচের বোতামে 👇",
              "🌐 <b>Website:</b> https://urontobangla.pages.dev",
              "📲 প্রতিদিনের খবর পেতে চ্যানেলটি Follow করুন।",
              f"👍 <b>Facebook পেজ Follow করুন:</b> {FACEBOOK_URL}",
              "",
              seo.hashtag_set(items, mode)]
    return "\n".join(parts)

def summary_html(items, mode, now):
    """Short pinned summary: headline list only."""
    lines = [f"📌 <b>{LABELS[mode]} — {seo.bangla_date(now)}</b>", ""]
    lines += [f"{i}. {esc(it['title'])}" for i, it in enumerate(items, 1)]
    lines += ["", "🌐 https://urontobangla.pages.dev", "👇 বিস্তারিত খবর ও ভিডিও নিচে"]
    return "\n".join(lines)

def split_html(text, limit=4000):
    """Split >4096 chars at paragraph boundaries (Telegram limit 4096)."""
    if len(text) <= limit:
        return [text]
    chunks, cur = [], ""
    for para in text.split("\n"):
        add = para if not cur else "\n" + para
        if len(cur) + len(add) > limit and cur:
            chunks.append(cur); cur = para
        else:
            cur += add
        while len(cur) > limit:  # single huge paragraph: hard split
            chunks.append(cur[:limit]); cur = cur[limit:]
    if cur:
        chunks.append(cur)
    return [f"{c}\n\n<i>({i+1}/{len(chunks)})</i>" if len(chunks) > 1 else c
            for i, c in enumerate(chunks)]

def inline_buttons(telegraph_url=None):
    row = [{"text": "▶️ YouTube ভিডিও", "url": YOUTUBE_URL},
           {"text": "📘 Facebook পেজ", "url": FACEBOOK_URL},
           {"text": "🌐 Website", "url": WEBSITE_URL}]
    rows = [row]
    if telegraph_url:
        rows.append([{"text": "📖 পুরো খবর পড়ুন (Instant View)",
                      "url": telegraph_url}])
    return {"inline_keyboard": rows}

# ---------------- Telegraph (free Instant View) ----------------
def _tg_api(method, params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://api.telegra.ph/{method}", data=data)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())

def _telegraph_token():
    tok = os.environ.get("TELEGRAPH_TOKEN")
    if tok:
        return tok
    try:
        tok = json.load(open(TG_STATE)).get("access_token")
        if tok:
            return tok
    except Exception:
        pass
    d = _tg_api("createAccount", {"short_name": "UrontoBangla",
                                  "author_name": "Uronto Bangla News",
                                  "author_url": "https://t.me/urontobangla"})
    tok = d["result"]["access_token"]
    os.makedirs(os.path.dirname(TG_STATE), exist_ok=True)
    json.dump({"access_token": tok}, open(TG_STATE, "w"))
    print("[telegraph] account created, token state/telegraph.json e save")
    return tok

def telegraph_page(items, mode, now):
    """Publish full article to telegra.ph -> Instant View in Telegram.
    Returns URL or None (never blocks posting)."""
    try:
        tok = _telegraph_token()
        nodes = [{"tag": "p", "children": [f"{seo.bangla_date(now)} | Uronto Bangla News"]}]
        for i, it in enumerate(items, 1):
            nodes.append({"tag": "h3", "children": [f"{i}. {it['title']}"]})
            if it.get("full_text"):
                for para in it["full_text"].split("\n"):
                    if para.strip():
                        nodes.append({"tag": "p", "children": [para]})
            else:
                summary = rewrite.strip_source_mentions(rewrite.rewrite((it.get("summary") or "")[:600]))
                if summary:
                    nodes.append({"tag": "p", "children": [summary]})
        nodes.append({"tag": "p", "children": [
            "Telegram: ", {"tag": "a", "attrs": {"href": "https://t.me/urontobangla"},
                           "children": ["t.me/urontobangla"]}, {"tag": "br"},
                 "Website: ", {"tag": "a", "attrs": {"href": WEBSITE_URL},
                           "children": ["urontobangla.pages.dev"]},
            " | YouTube: ", {"tag": "a", "attrs": {"href": YOUTUBE_URL},
                              "children": ["@UrontoBanglaNews"]}]})
        title = re.sub(r"[<>]", "", f"{LABELS[mode]} — {seo.bangla_date(now)}")[:256]
        d = _tg_api("createPage", {"access_token": tok, "title": title,
                                   "author_name": "Uronto Bangla News",
                                   "author_url": "https://t.me/urontobangla",
                                   "content": json.dumps(nodes, ensure_ascii=False),
                                   "return_content": "false"})
        url = d["result"]["url"]
        print("[telegraph] Instant View:", url)
        return url
    except Exception as e:
        print("[telegraph] failed, Telegram text post cholbe:", e)
        return None
