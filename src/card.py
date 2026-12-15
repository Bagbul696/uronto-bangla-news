#!/usr/bin/env python3
"""Viral shareable news CARD posts for Uronto Bangla.

Per top story: 1080x1080 (Facebook feed) + 1080x1350 (portrait, more
feed space) Bangla news card — logo, big bold headline with orange
key-word highlights, summary box, source + date, ticker bar at bottom,
Uronto Bangla branding only (no place names in branding).
Posted to Facebook Page + Telegram by post.py with viral caption.
Schedule: rides with every bulletin (top 3 stories) and hourly
breaking Shorts run (top story) — no extra cron needed."""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image, ImageDraw
import render, seo

NAVY, ORANGE, RED = render.NAVY, render.ORANGE, render.RED
WHITE, LIGHT, DARK = render.WHITE, render.LIGHT, render.DARK

# words that pop orange on the card (numbers always highlighted too)
HOT = {"বড়", "হামলা", "যুদ্ধ", "নিহত", "আহত", "ব্রেকিং", "সর্বশেষ", "জরুরি",
       "বিজয়", "জয়", "রেকর্ড", "ঝড়", "বৃষ্টি", "ডলার", "নির্বাচন", "মৃত্যু",
       "বিস্ফোরণ", "আগুন", "ভূমিকম্প", "চ্যাম্পিয়ন", "সেঞ্চুরি", "উইকেট"}

def highlight_words(title):
    out = set()
    for tok in title.split():
        clean = tok.strip("।,.:;!?()\"'")
        if clean in HOT or any(ch.isdigit() for ch in clean):
            out.add(clean)
    return out

def _fit_headline(d, title, maxw, max_lines, start=92):
    """Shrink headline font until it fits max_lines."""
    for size in range(start, 44, -6):
        f = render.F(render.BN_BLACK, size)
        lines = render.wrap(d, title.split(), f, maxw)
        if len(lines) <= max_lines:
            return f, lines, size
    f = render.F(render.BN_BLACK, 46)
    return f, render.wrap(d, title.split(), f, maxw)[:max_lines], 46

def news_card(item, datebar, size=(1080, 1080), label="BREAKING NEWS"):
    W, H = size
    img = render.base(W, H)
    d = render.header(img, datebar, label)
    d = ImageDraw.Draw(img, "RGBA")
    portrait = H > W
    # headline box
    y = int(H * (0.34 if portrait else 0.40))
    f, lines, fsize = _fit_headline(d, item["title"], int(W * 0.86),
                                    5 if portrait else 4)
    lh = int(fsize * 1.32)
    box_h = len(lines) * lh + 76
    d.rounded_rectangle([44, y, W - 44, y + box_h], radius=32, fill=(3, 12, 36, 238))
    d.rounded_rectangle([44, y, W - 44, y + 14], radius=7, fill=ORANGE + (255,))
    y = render.draw_lines(d, W, lines, f, y + 42, lh,
                          highlight=highlight_words(item["title"])) + 30
    # summary box (white, dark text) if room above ticker
    summary = (item.get("summary") or "")[:260].strip()
    ticker_h = 92
    if summary:
        f2 = render.F(render.BN_BOLD, 44)
        sl = render.wrap(d, summary.split(), f2, int(W * 0.82))
        max_sl = 4 if portrait else 2
        sl = sl[:max_sl]
        card_h = len(sl) * 66 + 64
        if y + card_h < H - ticker_h - 96:
            d.rounded_rectangle([54, y, W - 54, y + card_h], radius=28, fill=WHITE + (255,))
            d.rounded_rectangle([54, y, 76, y + card_h], radius=11, fill=ORANGE + (255,))
            yy = y + 32
            space = d.textlength(" ", font=f2)
            for line in sl:
                tw = sum(d.textlength(t, font=f2) for t in line) + space * (len(line) - 1)
                x = (W - tw) / 2
                for tok in line:
                    d.text((x, yy), tok, font=f2, fill=DARK)
                    x += d.textlength(tok, font=f2) + space
                yy += 66
            y += card_h + 22
    # source + follow line
    render.draw_lines(d, W, [["Source:", item.get("source", "")]],
                      render.F(render.EN_BOLD, 38), min(y, H - ticker_h - 58), 50, LIGHT)
    # ticker bar (static strip, bottom)
    d.rectangle([0, H - ticker_h, W, H], fill=(8, 10, 18, 255))
    d.rectangle([0, H - ticker_h, 300, H], fill=RED + (255,))
    d.text((22, H - ticker_h + 26), "LIVE UPDATES", font=render.F(render.EN_BOLD, 34), fill=WHITE)
    tick = "উড়ন্ত বাংলা নিউজ  |  সর্বশেষ খবর"
    d.text((326, H - ticker_h + 24), tick, font=render.F(render.BN_BOLD, 40), fill=WHITE)
    return img

def card_caption(item, mode, now):
    """Viral caption: hook + headline + summary + links + hashtags."""
    hook = seo.HOOKS.get(mode, seo.HOOKS["shorts"])[0]
    parts = [f"🔴 {hook}",
             f"📰 {item['title']}",
             f"📅 {seo.bangla_date(now)} | সূত্র: {item.get('source','')}"]
    if item.get("summary"):
        parts += ["", item["summary"][:400].strip()]
    parts += ["",
              "👉 পুরো খবর ভিডিওতে দেখুন, পেজটি Follow করুন প্রতিদিনের আপডেটের জন্য।",
              "📲 Telegram: https://t.me/urontobangla",
              "▶️ YouTube: https://www.youtube.com/@UrontoBanglaNews",
              "",
              seo.hashtag_set([item], mode)]
    return "\n".join(parts)

def make_cards(items, mode, now, datebar, outdir, stamp):
    """Cards for top stories: bulletin top 3, shorts/breaking top 1.
    Returns list of dicts for result.json / post.py."""
    top = items[:1] if mode == "shorts" else items[:3]
    label = {"world": "WORLD NEWS", "desher": "DESHER NEWS",
             "shorts": "BREAKING NEWS"}[mode]
    cards = []
    for i, it in enumerate(top, 1):
        sq = f"card-{mode}-{stamp}-{i}-1080x1080.png"
        pt = f"card-{mode}-{stamp}-{i}-1080x1350.png"
        news_card(it, datebar, (1080, 1080), label).save(os.path.join(outdir, sq))
        news_card(it, datebar, (1080, 1350), label).save(os.path.join(outdir, pt))
        cards.append({"title": it["title"], "source": it.get("source", ""),
                      "link": it.get("link", ""), "square": sq, "portrait": pt,
                      "caption": card_caption(it, mode, now)})
        print("[card] built", sq, "+", pt)
    return cards
