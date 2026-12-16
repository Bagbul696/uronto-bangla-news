#!/usr/bin/env python3
"""Uronto Bangla SUNDAY SPECIAL (Bagbul 2026-12-15): every Sunday morning
one special long story video auto-built + posted, no Muse, zero cost.
Story bank: data/sunday_stories.json (original Bangla history / mystery /
inspirational true stories, rotated weekly, never repeated until bank
exhausted). Deep male anchor voice (Piper speaker 0 final), photo/stock
B-roll, viral title, chapters. Posting via post.py (YouTube queued until
OAuth secrets exist, Facebook + Telegram live with tokens). Website
article injected into data/news.json (category "sunday", kept 14 days
by export_web.py). No salam, no source attribution anywhere."""
import argparse, json, os, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(__file__))
import render, tts, audio, broll, seo, card, backup, selfimprove
from PIL import Image, ImageDraw

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.join(os.path.dirname(__file__), "..")
BANK = os.path.join(ROOT, "data", "sunday_stories.json")
STATE = os.path.join(ROOT, "state", "sunday_used.json")
NEWS_JSON = os.path.join(ROOT, "data", "news.json")
W, H = 1920, 1080


def load_bank():
    return json.load(open(BANK))["stories"]


def pick_story(story_id=None):
    stories = load_bank()
    if story_id:
        for s in stories:
            if s["id"] == story_id:
                return s
        raise SystemExit(f"story not found: {story_id}")
    used = []
    try:
        used = json.load(open(STATE)).get("used", [])
    except Exception:
        pass
    for s in stories:
        if s["id"] not in used:
            return s
    # bank exhausted -> recycle oldest, never same as last week
    last = used[-1] if used else None
    for s in stories:
        if s["id"] != last:
            print("[sunday] bank exhausted, recycling:", s["id"],
                  "(data/sunday_stories.json e notun golpo jog koro)")
            return s
    return stories[0]


def mark_used(story_id):
    used = []
    try:
        used = json.load(open(STATE)).get("used", [])
    except Exception:
        pass
    used = [u for u in used if u != story_id] + [story_id]
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({"used": used, "last_ist": datetime.now(IST).isoformat()},
              open(STATE, "w"), ensure_ascii=False, indent=1)


def wikimedia_photo(query):
    """Free still photo from Wikimedia Commons (no key). URL or ''."""
    try:
        api = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
            "gsrlimit": 8, "prop": "imageinfo",
            "iiprop": "url|size|mime", "iiurlwidth": 1600})
        req = urllib.request.Request(api, headers={"User-Agent": "UrontoBanglaNews/1.0"})
        data = json.loads(urllib.request.urlopen(req, timeout=20).read())
        pages = (data.get("query") or {}).get("pages") or {}
        for p in pages.values():
            for ii in p.get("imageinfo", []):
                if ii.get("mime") in ("image/jpeg", "image/png") and \
                        (ii.get("width") or 0) >= 640:
                    return ii.get("thumburl") or ii["url"]
    except Exception as e:
        print("[sunday] photo search failed:", e)
    return ""


INTERLUDES = [
    "গল্পের এই জায়গায় এসে একটু থামি। ভাবুন তো, আমাদের নিজের জীবনে এমন মুহূর্ত কতবার এসেছে, যখন সবকিছু অসম্ভব মনে হয়েছে? এই গল্পের মূল শক্তি হলো {theme}। আর সেই শক্তি কোনো বড় মানুষের একচেটিয়া সম্পত্তি নয়। সাধারণ মানুষের বুকের ভিতরেও সেই শক্তি ঘুমিয়ে থাকে, দরকার শুধু জেগে ওঠার একটা মুহূর্ত। গল্পটা আরও এগিয়ে যাক, দেখা যাক এরপর কী ঘটল।",
    "শুনতে শুনতে হয়তো আপনার মনেও প্রশ্ন জাগছে, এরপর কী হবে? ঠিক এই কৌতূহলই মানুষকে এগিয়ে নেয়। {theme} নিয়ে এই গল্প আমাদের মনে করিয়ে দেয়, প্রতিটি বড় ঘটনার পিছনে থাকে অনেক ছোট ছোট সিদ্ধান্ত। একটি সিদ্ধান্ত বদলে দিতে পারে পুরো জীবনের মোড়। তাই শেষ পর্যন্ত সঙ্গে থাকুন, কারণ আসল মোড়টা এখনো বাকি।",
    "একটু ভাবুন, আজকের দিনে আমরা কত তাড়াতাড়ি হাল ছেড়ে দিই। একবার ব্যর্থ হলেই মনে হয়, আমাকে দিয়ে হবে না। কিন্তু এই গল্প বলছে অন্য কথা। {theme} মানে একদিনের উত্তেজনা নয়, প্রতিদিন নিজেকে আবার গুছিয়ে নেওয়া। যারা টিকে থাকে, ইতিহাস তাদেরই মনে রাখে। চলুন, গল্পের পরের অংশে যাই।",
    "এই গল্প শুধু অতীতের কথা নয়, এটা আজকের আমাদেরও কথা। {theme} আজও সমান সত্যি, আজও সমান দরকারি। পরিবারের সঙ্গে বসে এই গল্প শুনলে ছোটরাও শিখবে, বড়রাও নতুন করে ভাববে। রবিবারের এই বিশেষ আয়োজন ঠিক সেই জন্যই—একটা গল্প, আর তার ভিতরে লুকিয়ে থাকা জীবনের শিক্ষা। এবার শুনুন বাকি অংশ।",
    "গল্প প্রায় শেষের দিকে। কিন্তু শেষটা জানার আগেই একটা কথা বলে রাখি—এই কাহিনির সবচেয়ে সুন্দর দিক হলো {theme}। সাফল্য বা রহস্য যাই হোক, মানুষের মনের জোরই এখানে আসল নায়ক। আপনার জীবনেও এমন একটা অধ্যায় লেখা হতে পারে, যদি আপনি আজ থেকে শুরু করেন। চলুন, শেষ অংশটা শুনে নিই।",
]

def script_parts(story, sample=False):
    """Returns (segments, chapters). Segment = {heading, text, kind}."""
    chapters = story["chapters"][:2] if sample else story["chapters"]
    segs = [{"heading": story["title"], "kind": "intro", "text":
             ("উড়ন্ত বাংলা নিউজে স্বাগতম। আজ রবিবার, আর রবিবার মানেই আমাদের "
              f"বিশেষ গল্প। আজকের গল্প—{story['title'].rstrip('!।')}। "
              "মন দিয়ে শুনুন, শেষ পর্যন্ত থাকুন, কারণ এই গল্পের শেষে আছে "
              "জীবন বদলে দেওয়ার মতো এক শিক্ষা।")}]
    for i, ch in enumerate(chapters):
        segs.append({"heading": ch["heading"], "kind": "chapter",
                     "text": ch["text"], "chapter_idx": i + 1})
        if not sample and i < len(chapters) - 1:
            facts = story.get("facts", [])
            if i in (1, 3) and facts:
                segs.append({"heading": "জানেন কি?", "kind": "interlude",
                             "text": facts[(i - 1) // 2 % len(facts)]})
            segs.append({"heading": "একটু ভাবুন", "kind": "interlude",
                         "text": INTERLUDES[i % len(INTERLUDES)].format(
                             theme=story["theme"])})
    if not sample and len(story.get("facts", [])) > 2:
        segs.append({"heading": "জানেন কি?", "kind": "interlude",
                     "text": story["facts"][2]})
    segs.append({"heading": "আজকের শিক্ষা", "kind": "outro", "text":
                 (f"এই ছিল আজকের রবিবারের বিশেষ গল্প। মনে রাখবেন—{story['moral']} "
                  "গল্পটি ভালো লাগলে ভিডিওটি শেয়ার করুন, কমেন্টে জানান আপনার "
                  "কেমন লাগল, আর প্রতি রবিবার এমন বিশেষ গল্প পেতে উড়ন্ত "
                  "বাংলা নিউজের সঙ্গেই থাকুন। ধন্যবাদ।")})
    return segs, chapters


def sunday_header(img, datebar):
    """Compact top bar (render.header badge overlaps story content)."""
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, 0, W, 168], fill=(4, 14, 40, 238))
    d.rectangle([0, 168, W, 176], fill=render.ORANGE + (255,))
    lg = render.logo_circle(132); img.paste(lg, (36, 18), lg)
    d = ImageDraw.Draw(img, "RGBA")
    d.text((192, 30), "URONTO BANGLA NEWS", font=render.F(render.EN_BOLD, 58),
           fill=render.WHITE)
    d.text((196, 102), datebar, font=render.F(render.EN_BOLD, 36),
           fill=render.LIGHT)
    label = "SUNDAY SPECIAL"
    f = render.F(render.EN_BOLD, 44)
    tw = d.textlength(label, font=f)
    d.rounded_rectangle([W - tw - 110, 44, W - 44, 128], radius=18,
                        fill=render.RED + (255,))
    d.text((W - tw - 77, 62), label, font=f, fill=render.WHITE)
    return d


def chapter_scene(story, ch, idx, total, datebar, image_url):
    item = {"title": ch["heading"], "summary": ch["text"][:300],
            "image": image_url}
    img = render.photo_base(W, H, item, darken=0.58)
    d = sunday_header(img, datebar)
    d = ImageDraw.Draw(img, "RGBA")
    s = W / 1080
    # category + chapter kicker
    kick = f"রবিবারের বিশেষ গল্প · {story['category']} · অধ্যায় {idx}/{total}"
    f0 = render.F(render.BN_BOLD, int(40 * s))
    tw = d.textlength(kick, font=f0)
    d.rounded_rectangle([(W - tw) / 2 - 30, int(H * 0.30),
                         (W + tw) / 2 + 30, int(H * 0.30) + int(72 * s)],
                        radius=20, fill=render.ORANGE + (255,))
    d.text(((W - tw) / 2, int(H * 0.30) + int(12 * s)), kick, font=f0,
           fill=render.WHITE)
    f = render.F(render.BN_BLACK, int(76 * s))
    lines = render.wrap(d, ch["heading"].split(), f, int(W * 0.86))
    y = int(H * 0.42)
    box_h = len(lines) * int(108 * s) + int(80 * s)
    d.rounded_rectangle([int(60 * s), y, W - int(60 * s), y + box_h],
                        radius=32, fill=(3, 12, 36, 232))
    d.rounded_rectangle([int(60 * s), y, W - int(60 * s), y + 12],
                        radius=6, fill=render.ORANGE + (255,))
    render.draw_lines(d, W, lines, f, y + int(40 * s), int(108 * s))
    return img


def intro_scene(story, datebar, image_url):
    item = {"title": story["title"], "image": image_url}
    img = render.photo_base(W, H, item, darken=0.5)
    d = sunday_header(img, datebar)
    d = ImageDraw.Draw(img, "RGBA")
    s = W / 1080
    kick = "রবিবারের বিশেষ গল্প"
    f0 = render.F(render.BN_BLACK, int(58 * s))
    tw = d.textlength(kick, font=f0)
    d.rounded_rectangle([(W - tw) / 2 - 40, int(H * 0.30),
                         (W + tw) / 2 + 40, int(H * 0.30) + int(96 * s)],
                        radius=24, fill=render.RED + (255,))
    d.text(((W - tw) / 2, int(H * 0.30) + int(16 * s)), kick, font=f0,
           fill=render.WHITE)
    f = render.F(render.BN_BLACK, int(72 * s))
    lines = render.wrap(d, story["title"].split(), f, int(W * 0.88))[:3]
    y = int(H * 0.45)
    box_h = len(lines) * int(102 * s) + int(80 * s)
    d.rounded_rectangle([int(60 * s), y, W - int(60 * s), y + box_h],
                        radius=32, fill=(3, 12, 36, 235))
    d.rounded_rectangle([int(60 * s), y, W - int(60 * s), y + 12],
                        radius=6, fill=render.ORANGE + (255,))
    render.draw_lines(d, W, lines, f, y + int(40 * s), int(102 * s),
                      highlight=card.highlight_words(story["title"]))
    return img


def thumbnail(story, image_url):
    img = render.photo_base(1280, 720, {"image": image_url}, darken=0.42)
    d = ImageDraw.Draw(img, "RGBA")
    lg = render.logo_circle(260); img.paste(lg, (50, 46), lg)
    label = "SUNDAY SPECIAL"
    f_lab = render.F(render.EN_BOLD, 46)
    d.rounded_rectangle([50, 386, 50 + int(d.textlength(label, font=f_lab)) + 64, 466],
                        radius=16, fill=render.ORANGE + (255,))
    d.text((82, 400), label, font=f_lab, fill=render.WHITE)
    f = render.F(render.BN_BLACK, 84)
    lines = render.wrap(d, story["thumbnail_text"].split(), f, 820)[:3]
    y = 70
    for line in lines:
        txt = " ".join(line)
        d.text((363, y + 3), txt, font=f, fill=(0, 0, 0, 180))
        d.text((360, y), txt, font=f, fill=render.WHITE)
        y += 112
    d.rectangle([0, 600, 1280, 720], fill=render.RED + (255,))
    d.text((60, 632), "URONTO BANGLA NEWS", font=render.F(render.EN_BOLD, 56),
           fill=render.WHITE)
    return img


def viral_title(story, now):
    tail = f" | রবিবারের গল্প | {seo.bangla_date(now)}"
    lead = story["title"].strip()
    room = 100 - len(tail)
    if len(lead) > room:
        lead = lead[:room].rsplit(" ", 1)[0] + "…"
    return f"{lead}{tail}"[:100]


def description(story, now, chapters_ts):
    parts = [f"🌟 রবিবারের বিশেষ গল্প | {story['category']} | {seo.bangla_date(now)}",
             "", story["title"], "",
             story["chapters"][0]["text"], "",
             "⏱️ Chapters:"] + chapters_ts + [
             "", f"💡 আজকের শিক্ষা: {story['moral']}", "",
             "প্রতি রবিবার সকালে এমন বিশেষ সত্যি গল্প, ইতিহাসের রহস্য আর "
             "অনুপ্রেরণার কাহিনি পেতে চ্যানেলটি Subscribe করে পাশে থাকুন।",
             "", "🌐 Website: https://urontobangla.pages.dev",
             "📲 Telegram: https://t.me/urontobangla",
             "📲 BS Deals India: https://t.me/bsdealsindia", "",
             seo.affiliate_block([{"title": story["title"], "summary": ""}]), "",
             "Keywords: bangla story, sunday special, robar er golpo, "
             "inspirational story bangla, true story bangla, history mystery "
             "bangla, bangla golpo, motivational story bangla, "
             "ajker golpo, uronto bangla, " + ", ".join(story.get("tags", [])),
             "", "#SundaySpecial #banglastory #রবিবারেরগল্প #UrontoBangla "
             "#inspirationalstory #truestory #banglagolpo #motivational"]
    return "\n".join(parts)


def article_text(story):
    paras = [story["title"], ""]
    for ch in story["chapters"]:
        paras += [ch["heading"], ch["text"], ""]
    paras += [f"আজকের শিক্ষা: {story['moral']}"]
    return "\n".join(paras)


def inject_website(story, now, image_url):
    """Prepend Sunday article to data/news.json (site reads GitHub raw).
    export_web.py preserves category=sunday items for 14 days."""
    try:
        payload = json.load(open(NEWS_JSON))
    except Exception:
        payload = {"updated": now.isoformat(), "items": []}
    item = {
        "id": f"sunday-{story['id']}-{now.strftime('%Y%m%d')}",
        "title": f"🌟 রবিবারের বিশেষ গল্প: {story['title']}",
        "summary": story["chapters"][0]["text"][:500],
        "body": article_text(story),
        "category": "sunday",
        "image": image_url or "",
        "trend": 99,
        "tags": ["golpo", "sunday-special"],
        "published": now.isoformat(),
    }
    items = [i for i in payload.get("items", []) if i.get("id") != item["id"]]
    payload["items"] = [item] + items[:39]
    payload["updated"] = now.isoformat()
    json.dump(payload, open(NEWS_JSON, "w"), ensure_ascii=False, indent=1)
    print("[sunday] website article injected:", item["id"])
    return item


def build(outdir, story_id=None, sample=False, mark=True, web=True):
    os.makedirs(outdir, exist_ok=True)
    work = os.path.join(outdir, "work"); os.makedirs(work, exist_ok=True)
    story = pick_story(story_id)
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  Sunday Special")
    print(f"[sunday] story: {story['id']} | {story['title']}")
    image_url = ""
    q = story.get("image_query", "")
    for cand in (q, " ".join(q.split()[:3]), " ".join(q.split()[:2])):
        if cand:
            image_url = wikimedia_photo(cand)
            if image_url:
                break
    print("[sunday] photo:", image_url[:90] or "none -> graphic/stock")
    segs, chapters = script_parts(story, sample=sample)
    parts = [g["text"] for g in segs]
    scenes = []
    for g in segs:
        if g["kind"] in ("intro", "outro"):
            scenes.append(intro_scene(story, datebar, image_url))
        else:
            scenes.append(chapter_scene(
                story, {"heading": g["heading"], "text": g["text"]},
                g.get("chapter_idx", len(chapters)), len(chapters),
                datebar, image_url))
    scene_files = []
    for i, img in enumerate(scenes):
        p = os.path.join(work, f"scene{i}.png"); img.save(p); scene_files.append(p)
    # stock B-roll per chapter (free; overlay heading card over clip)
    brolls = {}
    for i, g in enumerate(segs):
        if g["kind"] != "chapter":
            continue
        dest = os.path.join(work, f"broll{i}.mp4")
        clip = None
        for fn in (broll.pexels, broll.wikimedia):
            try:
                if fn(story.get("image_query", "nature landscape"), dest):
                    clip = dest; break
            except Exception as e:
                print(f"[sunday] broll {fn.__name__} failed:", e)
        if clip:
            ov = os.path.join(work, f"overlay{i}.png")
            render.story_overlay(W, H, {"title": g["heading"]}, datebar,
                                 g["chapter_idx"], len(chapters)).save(ov)
            brolls[i] = (clip, ov)
    tick, tick_w = render.ticker_strip(
        [f"রবিবারের বিশেষ গল্প: {story['title']}", story["category"]])
    tick_path = os.path.join(work, "ticker.png"); tick.save(tick_path)
    # deep male anchor voice per part
    voices, durs, voice_names = [], [], []
    for i, text in enumerate(parts):
        vp = os.path.join(work, f"voice{i}.wav")
        voice_names.append(tts.synth(text, vp, work))
        voices.append(vp); durs.append(tts.duration(vp) + 0.9)
    print("[sunday] voice:", voice_names[0], "| total ~", round(sum(durs)), "s")
    audio.make_assets(work, seconds=int(sum(durs)) + 10)
    total = sum(durs)
    inputs, scene_idx = [], {}
    for i, p in enumerate(scene_files):
        scene_idx[i] = len([x for x in inputs if x == "-i"])
        if i in brolls:
            inputs += ["-stream_loop", "-1", "-i", brolls[i][0],
                       "-loop", "1", "-i", brolls[i][1]]
        else:
            inputs += ["-loop", "1", "-i", p]
    tick_idx = len([x for x in inputs if x == "-i"])
    inputs += ["-loop", "1", "-i", tick_path]
    for v in voices:
        inputs += ["-i", v]
    base_idx = tick_idx + 1
    inputs += ["-i", os.path.join(work, "sting.wav"),
               "-i", os.path.join(work, "whoosh.wav"),
               "-i", os.path.join(work, "bed.wav")]
    fc = []
    for i, d in enumerate(durs):
        ii = scene_idx[i]
        if i in brolls:
            fc.append(f"[{ii}:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                      f"crop={W}:{H},fps=24,trim=duration={d:.2f},setpts=PTS-STARTPTS,"
                      f"eq=brightness=-0.16:saturation=0.92,setsar=1[bg{i}]")
            fc.append(f"[bg{i}][{ii+1}:v]overlay=0:0,setsar=1[v{i}]")
        else:
            fc.append(f"[{ii}:v]scale={int(W*1.08)}:{int(H*1.08)},"
                      f"crop={W}:{H}:x='(in_w-out_w)*min(t/{d:.2f}\\,1)':y='(in_h-out_h)/2',"
                      f"fps=24,trim=duration={d:.2f},setpts=PTS-STARTPTS,setsar=1[v{i}]")
    cur, offset = "v0", durs[0] - 0.6
    for i in range(1, len(durs)):
        fc.append(f"[{cur}][v{i}]xfade=transition=fade:duration=0.6:offset={offset:.2f}[vx{i}]")
        cur = f"vx{i}"; offset += durs[i] - 0.6
    fc.append(f"[{tick_idx}:v]crop=w={W}:h=96:x='mod(t*150\\,{tick_w})':y=0[tick]")
    fc.append(f"[{cur}][tick]overlay=0:H-96[vtk]")
    fc.append(f"color=c=0xD61826:s=340x96:d={total:.2f}[lab]")
    en = render.font_path(render.EN_BOLD)
    fc.append(f"[vtk][lab]overlay=0:H-96,drawtext=fontfile={en}:text='SUNDAY SPECIAL':"
              f"fontsize=32:fontcolor=white:x=18:y=H-66,format=yuv420p[vout]")
    labels, vlabels, t0 = [], [], 0.0
    for i in range(len(voices)):
        fc.append(f"[{base_idx+i}:a]adelay={int(t0*1000)}|{int(t0*1000)},"
                  f"apad,atrim=0:{total:.2f}[a{i}]")
        vlabels.append(f"[a{i}]"); t0 += durs[i]
    fc.append("".join(vlabels) +
              f"amix=inputs={len(vlabels)}:duration=first:normalize=0,asplit=2[vmain][vkey]")
    labels.append("[vmain]")
    sting_i, whoosh_i, bed_i = (base_idx + len(voices), base_idx + len(voices) + 1,
                                base_idx + len(voices) + 2)
    fc.append(f"[{sting_i}:a]apad,atrim=0:{total:.2f},volume=0.5[sting]")
    labels.append("[sting]")
    t0 = durs[0]
    for i in range(1, len(durs)):
        fc.append(f"[{whoosh_i}:a]adelay={int((t0-0.35)*1000)}|{int((t0-0.35)*1000)},"
                  f"apad,atrim=0:{total:.2f},volume=0.30[w{i}]")
        labels.append(f"[w{i}]"); t0 += durs[i]
    # soft story bed, ducked under voice (no breaking alert in story mode)
    fc.append(f"[{bed_i}:a]atrim=0:{total:.2f},highpass=f=160,lowpass=f=6000,volume=0.18,"
              f"afade=t=in:st=0:d=1.2,afade=t=out:st={total-2:.2f}:d=2[bedraw]")
    fc.append("[bedraw][vkey]sidechaincompress=threshold=0.01:ratio=12:attack=10:release=250[bed]")
    labels.append("[bed]")
    fc.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
              "loudnorm=I=-14:TP=-1.5,alimiter=limit=0.95[aout]")
    stamp = now.strftime("%Y%m%d-%H%M")
    video = os.path.join(outdir, f"uronto-sunday-{stamp}.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + inputs + [
        "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
        "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "ultrafast",
        "-crf", "23", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", video], check=True)
    thumb = os.path.join(outdir, f"uronto-sunday-{stamp}-thumb.jpg")
    thumbnail(story, image_url).save(thumb, quality=90)
    # share cards (FB portrait + Telegram square)
    cards = []
    try:
        item = {"title": story["title"],
                "summary": story["chapters"][0]["text"][:300],
                "image": image_url}
        sq = f"card-sunday-{stamp}-1-1080x1080.png"
        pt = f"card-sunday-{stamp}-1-1080x1350.png"
        card.news_card(item, datebar, (1080, 1080), "SUNDAY SPECIAL").save(
            os.path.join(outdir, sq))
        card.news_card(item, datebar, (1080, 1350), "SUNDAY SPECIAL").save(
            os.path.join(outdir, pt))
        caption = (f"🌟 রবিবারের বিশেষ গল্প\n📰 {story['title']}\n"
                   f"📅 {seo.bangla_date(now)} | Uronto Bangla News\n\n"
                   f"{story['chapters'][0]['text'][:380]}\n\n"
                   "👉 পুরো গল্প ভিডিওতে দেখুন, প্রতি রবিবার বিশেষ গল্প পেতে "
                   "পেজটি Follow করুন।\n🌐 https://urontobangla.pages.dev\n"
                   "📲 Telegram: https://t.me/urontobangla\n"
                   "▶️ YouTube: https://www.youtube.com/@UrontoBanglaNews\n\n"
                   "#SundaySpecial #banglastory #রবিবারেরগল্প #UrontoBangla")
        cards = [{"title": story["title"], "square": sq, "portrait": pt,
                  "caption": caption}]
    except Exception as e:
        print("[sunday] card failed, video unaffected:", e)
    chapters_ts, tacc = ["00:00 শুরু"], 0.0
    for i, g in enumerate(segs):
        if g["kind"] == "chapter":
            mm, ss = divmod(int(tacc), 60)
            chapters_ts.append(f"{mm:02d}:{ss:02d} {g['heading']}")
        tacc += durs[i]
    meta = {
        "built": True, "mode": "sunday", "story_id": story["id"],
        "video": os.path.basename(video),
        "thumbnail": os.path.basename(thumb),
        "duration_sec": round(total, 1), "voice": voice_names[0],
        "title": viral_title(story, now),
        "thumbnail_text": story["thumbnail_text"],
        "topics": [story["category"], story["theme"]],
        "description": description(story, now, chapters_ts),
        "tags": (["Uronto Bangla", "sunday special", "bangla story",
                  "রবিবারের গল্প", "inspirational story bangla",
                  "true story bangla", "bangla golpo"] +
                 story.get("tags", []))[:30],
        "cards": cards,
        "items": [{"title": f"🌟 রবিবারের বিশেষ গল্প: {story['title']}",
                   "summary": story["chapters"][0]["text"][:500],
                   "full_text": article_text(story),
                   "image": image_url}],
        "created_ist": now.isoformat(),
    }
    json.dump(meta, open(os.path.join(outdir, "result.json"), "w"),
              ensure_ascii=False, indent=1)
    try:
        selfimprove.log_build(meta, meta["items"])
    except Exception as e:
        print("[sunday] selfimprove log failed", e)
    if web and not sample:
        try:
            inject_website(story, now, image_url)
        except Exception as e:
            print("[sunday] website inject failed (video cholbe):", e)
    if mark and not sample:
        mark_used(story["id"])
    print("[sunday] Built:", video, f"{total:.0f}s")
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--story", default=None, help="force story id")
    ap.add_argument("--sample", action="store_true",
                    help="short proof render (intro+2 chapters), no state/web")
    a = ap.parse_args()
    if backup.kill_switch_on():
        print("[backup] KILL SWITCH on — Sunday build bondho")
        os.makedirs(a.out, exist_ok=True)
        json.dump({"built": False, "reason": "kill_switch"},
                  open(os.path.join(a.out, "result.json"), "w"))
        sys.exit(0)
    try:
        build(a.out, story_id=a.story, sample=a.sample)
    except Exception as e:
        backup.alert("sunday-build-failed", f"Sunday Special build fail: {e}")
        os.makedirs(a.out, exist_ok=True)
        json.dump({"built": False, "reason": f"error: {e}"},
                  open(os.path.join(a.out, "result.json"), "w"))
        raise
