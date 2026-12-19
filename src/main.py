#!/usr/bin/env python3
"""Uronto Bangla auto bulletin builder. Runs without Muse, ₹0.
Modes: world | desher | shorts. Produces video+thumbnail+metadata in --out.
Posting is separate (post.py) and skipped without secrets."""
import argparse, json, os, re, subprocess, sys
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(__file__))
import feeds, render, tts, audio, broll, seo, selfimprove, backup, rewrite, card, export_web
try:
    import control
except Exception:
    control=None

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.join(os.path.dirname(__file__), "..")

TRANSITIONS = ["এবার পরের খবর।", "এদিকে আরেকটি গুরুত্বপূর্ণ খবর।",
               "এবার জানা যাক অন্য খবর।", "পরের সংবাদে আসি।",
               "এদিকে আরও একটি খবর।", "এবার অন্য প্রসঙ্গ।",
               "সবশেষে আরেকটি খবর।"]

def _matched_transition(it, n):
    """Bagbul 2026-12-16: 'Akta Khobor Theke Onno Khobor Jabar Somai
    Mil Khache Ma' — the bridge line must match the NEXT story's topic,
    not a generic rotation that ignores what comes next."""
    text = (it.get("title", "") + " " + (it.get("summary") or ""))[:600]
    topics = [
        (("ক্রিকেট", "খেলা", "ম্যাচ", "আইপিএল", "ফুটবল", "জিতেছে",
          "cricket", "ipl", "football", "auction"),
         "এবার খেলার খবর।"),
        (("বৃষ্টি", "আবহাওয়া", "তাপমাত্রা", "ঝড়", "ঘূর্ণিঝড়", "ঠান্ডা",
          "weather", "temperature", "rain", "storm"),
         "এবার আবহাওয়ার খবর।"),
        (("শেয়ার", "বাজার", "ব্যবসা", "অর্থনীতি", "বাণিজ্য",
          "stock", "market", "business", "economy"),
         "এবার বাণিজ্যের খবর।"),
        (("দুর্ঘটনা", "আহত", "হাসপাতাল", "আগুন", "ভূমিকম্প",
          "accident", "fire", "earthquake", "hospital"),
         "এবার আরেকটি গুরুত্বপূর্ণ খবর।"),
        (("সরকার", "মুখ্যমন্ত্রী", "মন্ত্রী", "বিধানসভা", "লোকসভা", "নির্বাচন",
          "government", "election", "minister", "assembly"),
         "এবার রাজ্যের আরেকটি খবর।"),
    ]
    for words, line in topics:
        if any(w in text for w in words):
            return line
    return TRANSITIONS[n % len(TRANSITIONS)]

def _voice_starts(durs, xf):
    """Audio timeline aligned to the visual xfade chain.
    Scene i fades in at sum(durs[:i]) - i*xf and is fully visible xf
    later; its voice (bridge line first) starts at that fade end.
    Without this the cumulative xfade shortening drifted every later
    whoosh/voice late by xf per transition — 'khobor theke khobor
    mil khacche na' (Bagbul, 2026-12-16). xf < 0.7s voice pause, so
    consecutive voices never overlap."""
    starts, acc = [], 0.0
    for i, d in enumerate(durs):
        starts.append(acc - max(0, i - 1) * xf)
        acc += d
    return starts

def _norm_sent(x):
    return re.sub(r"[^\u0980-\u09ff0-9]", "", x)

LIVE_INTROS = {
    "world": ["সরাসরি সম্প্রচারে উড়ন্ত বাংলা নিউজ। এবার বিশ্বের খবর।",
              "সরাসরি লাইভে বিশ্বের সংবাদ নিয়ে ফিরলাম।"],
    "desher": ["সরাসরি সম্প্রচারে উড়ন্ত বাংলা নিউজ। এবার দেশের খবর।",
               "সরাসরি লাইভে দেশের সংবাদ নিয়ে ফিরলাম।"],
    "shorts": ["উড়ন্ত বাংলা নিউজ। সর্বশেষ খবর।"]}
# Live outro: a bridge to the next segment, NEVER a closing line.
# Bagbul 2026-12-17 heard "আজকের সংবাদ এই পর্যন্তই" every segment
# in live and objected ("A To Live Cholche") — live does not end.
LIVE_OUTROS = ["সরাসরি সম্প্রচারে পরের খবরে যাচ্ছি। সঙ্গেই থাকুন।",
               "এবার পরের গুরুত্বপূর্ণ খবরে আসি।",
               "সঙ্গেই থাকুন, পরের খবর আসছে।",
               "এবার অন্য খবরে যাই। সরাসরি সম্প্রচার চলছে।"]

def script_and_items(items, mode, live=False, live_idx=0):
    """Returns (parts, kept_items) aligned 1:1 with the scenes build()
    makes: parts[0]=intro, parts[1..n]=kept stories, parts[-1]=outro.
    A story skipped here (duplicate/title-only) must NOT get a scene —
    that mismatch was the 'khobor theke khobor mil khacche na' bug.
    No filler, no repeated sentence anywhere in the bulletin.
    Bagbul 2026-12-16: 'aki kotha bar bar bolche' — the old identical
    padding paragraph after every story is removed for good."""
    if mode == "shorts" and items:
        # Growth format (2026-12-19): hook-first — headline spoken in
        # the first 1.5s, NO intro/logo sting, one scene, 15-34s.
        # Script = headline + at most ~2 short summary sentences,
        # hard char cap so Voice A stays inside 34s.
        it = items[0]
        sents = [it["title"].strip().rstrip("।") + "।"]
        if it.get("summary"):
            body = rewrite.strip_source_mentions(rewrite.rewrite(it["summary"][:600]))
            for sent in re.split(r"(?<=[।.!?])\s+", body or ""):
                sent = sent.strip()
                if len(sent) < 25:
                    continue
                if sum(len(x) for x in sents) + len(sent) > 215:
                    break
                sents.append(sent if sent.endswith(("।", "!", "?")) else sent + "।")
        sents.append("পুরো খবর বুলেটিনে।")
        return [" ".join(sents)], [it]
    if live:
        _intros = LIVE_INTROS[mode]
        intro = _intros[live_idx % len(_intros)]
    else:
        intro = {"world": "উড়ন্ত বাংলা নিউজে স্বাগতম। আজকের বিশ্বের গুরুত্বপূর্ণ সংবাদ।",
                 "desher": "উড়ন্ত বাংলা নিউজে স্বাগতম। আজকের দেশের গুরুত্বপূর্ণ সংবাদ।",
                 "shorts": "উড়ন্ত বাংলা নিউজ। সর্বশেষ খবর।"}[mode]
    parts = [intro]
    kept = []
    seen = {_norm_sent(x) for x in re.split(r"(?<=[।!?])\s+", intro)}
    for i, it in enumerate(items, 1):
        sents = []
        title = it["title"].strip().rstrip("।") + "।"
        # pure-English title -> _norm_sent is "" (no Bangla/digits);
        # "" in every key would silently drop the whole summary and
        # the story. Fall back to the raw title as its dedupe key.
        tkey = _norm_sent(title) or title.lower()
        if tkey not in seen:
            sents.append(title); seen.add(tkey)
        if it.get("summary"):
            body = rewrite.strip_source_mentions(rewrite.rewrite(it["summary"][:950]))
            for sent in re.split(r"(?<=[।.!?])\s+", body or ""):
                sent = sent.strip()
                if len(sent) < 25:
                    continue
                key = _norm_sent(sent)
                # skip exact repeats and sentences that just restate title
                if key in seen or key in tkey or tkey in key:
                    continue
                seen.add(key)
                sents.append(sent if sent.endswith(("।", "!", "?")) else sent + "।")
                # Shorts must stay <=60s WITH voice (Bagbul 2026-12-18:
                # voice-less Shorts were a mistake, never again).
                if sum(len(x) for x in sents) > (150 if mode == "shorts" else 650):
                    break
        if not sents:
            continue  # duplicate story: skip entirely, no scene, no transition
        if mode != "shorts" and len(parts) > 1:
            sents.insert(0, _matched_transition(it, len(parts) - 2))
        if sents:
            parts.append(" ".join(sents))
            kept.append(it)
    if live:
        parts.append(LIVE_OUTROS[live_idx % len(LIVE_OUTROS)])
    elif mode == "shorts":
        parts.append("আরও খবরের জন্য সঙ্গেই থাকুন।")
    else:
        parts.append("আজকের সংবাদ এই পর্যন্তই। ধন্যবাদ।")
    return parts, kept

def _assert_audible(path):
    """Guard (Bagbul 2026-12-18 'abar theke jano vul na hoi'): a voice
    track that is silent must FAIL the build, never post voice-less."""
    r = subprocess.run(["ffmpeg", "-i", path, "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    if not m or float(m.group(1)) < -50:
        raise RuntimeError(f"Voice track silent/unreadable: {path} "
                           f"mean_volume={m.group(1) if m else 'unknown'}")
    print(f"[voice-guard] {os.path.basename(path)} mean_volume={m.group(1)} dB OK")

def script_for(items, mode):
    return script_and_items(items, mode)[0]

def _shorts_scene(W,H,it,datebar,i,total):
    img=render.photo_base(W,H,it).convert("RGBA")
    img.alpha_composite(render.headline_top_overlay(W,H,it,datebar,i,total))
    return img.convert("RGB")

def build(mode, max_items, outdir, state_path, dry_items=None, light=False, live_idx=0, live_vertical=False):
    os.makedirs(outdir, exist_ok=True)
    work = os.path.join(outdir, "work"); os.makedirs(work, exist_ok=True)
    try:
        if not light:
            export_web.export()
    except Exception as e:
        print("[web] export failed (video cholbe):", e)
    state = feeds.load_state(state_path)
    # light=True is the live builder (live.py) — live must never
    # reuse an already-played story (2026-12-17 repeat bug).
    items = dry_items or feeds.select(mode, max_items, state,
                                      allow_used_fallback=not light)
    if not items:
        print("No verified new items; nothing to build.")
        json.dump({"built": False, "reason": "no_items"}, open(os.path.join(outdir, "result.json"), "w"))
        return None
    # drop duplicate stories (same title) so script/scenes stay aligned
    _seen_t, _uniq = set(), []
    for _it in items:
        _k = _norm_sent(_it["title"]) or _it["title"].lower()
        if _k not in _seen_t:
            _seen_t.add(_k); _uniq.append(_it)
    items = _uniq
    print(f"Selected {len(items)} items:")
    for it in items:
        print(" -", it["title"][:80], "|", it["verify_note"])
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  %I:%M %p IST")
    vertical = mode == "shorts"
    # Dual live (Bagbul 2026-12-19 "Ai Rokom Hobe"): landscape
    # 1920x1080 + native vertical 1080x1920 rendered separately
    # (never a crop), second stream key for vertical.
    W, H = (1080, 1920) if (vertical or live_vertical) else (1920, 1080)
    parts, items = script_and_items(items, mode, live=light, live_idx=live_idx)
    if not items:
        print("No story with usable script; nothing to build.")
        json.dump({"built": False, "reason": "no_script_items"}, open(os.path.join(outdir, "result.json"), "w"))
        return None
    # scenes: intro + one per kept item — aligned 1:1 with voice parts
    if vertical:
        # first frame = big headline + photo (hook), no intro scene
        scenes = [_shorts_scene(W, H, items[0], datebar, 1, 1)]
    else:
        scenes = [render.intro_scene(W, H, datebar)]
        for i, it in enumerate(items, 1):
            if light:  # live: real-TV frame with Anchor 1 presenter
                scenes.append(render.live_story_scene(W, H, it, datebar, i, len(items)))
            else:
                scenes.append(render.story_scene(W, H, it, datebar, i, len(items)))
        scenes.append(render.intro_scene(W, H, datebar))  # outro
    assert len(scenes) == len(parts), f"scene/script mismatch {len(scenes)} vs {len(parts)}"
    scene_files = []
    for i, img in enumerate(scenes):
        p = os.path.join(work, f"scene{i}.png"); img.save(p); scene_files.append(p)
    # Raw news clip 3-4s halka-edit (legal/public source only) else stock;
    # clip plays first seconds, then story photo Ken Burns under overlay.
    brolls = {}
    for i, it in enumerate(items, 1):
        clip = broll.fetch(it, work, i, size=(W, H))
        if clip:
            ov = os.path.join(work, f"overlay{i}.png")
            (render.headline_top_overlay(W,H,it,datebar,i,len(items)) if vertical else render.story_overlay(W, H, it, datebar, i, len(items))).save(ov)
            still = os.path.join(work, f"still{i}.png")
            render.photo_base(W, H, it).save(still)
            brolls[i] = (clip, ov, still)
    # burned-in captions (Shorts): <=8 words/screen, timed by char share
    caption_files = []
    if vertical:
        words = parts[0].split()
        chunks = [" ".join(words[i:i+8]) for i in range(0, len(words), 8)]
        for ci, ch in enumerate(chunks):
            cp = os.path.join(work, f"caption{ci}.png")
            render.caption_png(ch, W, H).save(cp)
            caption_files.append((cp, len(ch)))
    tick, tick_w = render.ticker_strip([it["title"] for it in items])
    tick_path = os.path.join(work, "ticker.png"); tick.save(tick_path)
    # voice per part — EVERY format incl. vertical Shorts gets Bangla
    # Voice A TTS. Bagbul 2026-12-18 rejected voice-less Shorts
    # ("Sort Video Cherecho Kintu Kono Kotha Nai", "Abar Theke Jano
    # Vul Na Hoi"): the 2026-12-16 silent anullsrc branch is removed
    # for good. TTS failure raises -> build fails, nothing posts.
    voices, durs, voice_names = [], [], []
    for i, text in enumerate(parts):
        vp = os.path.join(work, f"voice{i}.wav")
        voice_names.append(tts.synth(text, vp, work))
        _assert_audible(vp)
        voices.append(vp); durs.append(tts.duration(vp) + 0.7)
    print("Voice used:", voice_names[0])
    if vertical and sum(durs) > 59:
        raise RuntimeError(f"Shorts with voice too long: {sum(durs):.1f}s > 59s")
    if vertical:
        print(f"[shorts] duration {sum(durs):.1f}s (target 15-34s)")
    bed = audio.make_assets(work, seconds=int(sum(durs)) + 10)
    total = sum(durs)
    # ffmpeg filtergraph
    inputs = []; scene_input_idx = {}
    for i, p in enumerate(scene_files):
        if i in brolls:
            scene_input_idx[i] = len([x for x in inputs if x == "-i"])
            inputs += ["-i", brolls[i][0], "-loop", "1", "-i", brolls[i][1],
                       "-loop", "1", "-i", brolls[i][2]]
        else:
            scene_input_idx[i] = len([x for x in inputs if x == "-i"])
            inputs += ["-loop", "1", "-i", p]
    tick_idx = len([x for x in inputs if x == "-i"])
    inputs += ["-loop", "1", "-i", tick_path]
    caption_idx = []
    for cp, _ in caption_files:
        caption_idx.append(len([x for x in inputs if x == "-i"]))
        inputs += ["-loop", "1", "-i", cp]
    for v in voices: inputs += ["-i", v]
    base_idx = tick_idx + 1 + len(caption_files)
    inputs += ["-i", os.path.join(work, "sting.wav"), "-i", os.path.join(work, "whoosh.wav"),
               "-i", os.path.join(work, "bed.wav"), "-i", os.path.join(work, "alert.wav")]
    fc = []
    for i, d in enumerate(durs):
        ii = scene_input_idx[i]
        if i in brolls:
            # raw/stock clip first 3-4s (muted in broll.py), then photo
            seg = min(broll.RAW_SECONDS, d)
            fc.append(f"[{ii}:v]scale={W}:{H},fps=24,trim=duration={seg:.2f},"
                      f"setpts=PTS-STARTPTS,eq=brightness=-0.08:saturation=1.0,"
                      f"setsar=1[clip{i}]")
            if d - seg > 0.6:
                rest = d - seg + 0.5
                fc.append(f"[{ii+2}:v]scale={int(W*1.08)}:{int(H*1.08)},"
                          f"crop={W}:{H}:x='(in_w-out_w)*min(t/{rest:.2f}\\,1)'"
                          f":y='(in_h-out_h)/2',fps=24,trim=duration={rest:.2f},"
                          f"setpts=PTS-STARTPTS,setsar=1[still{i}]")
                fc.append(f"[clip{i}][still{i}]xfade=transition=fade:duration=0.5"
                          f":offset={seg-0.5:.2f},trim=duration={d:.2f},"
                          f"setpts=PTS-STARTPTS[bg{i}]")
            else:
                fc.append(f"[clip{i}]trim=duration={d:.2f},setpts=PTS-STARTPTS[bg{i}]")
            fc.append(f"[bg{i}][{ii+1}:v]overlay=0:0,setsar=1[v{i}]")
        else:
            fc.append(f"[{ii}:v]scale={int(W*1.08)}:{int(H*1.08)},"
                      f"crop={W}:{H}:x='(in_w-out_w)*min(t/{d:.2f}\,1)':y='(in_h-out_h)/2',"
                      f"fps=24,trim=duration={d:.2f},setpts=PTS-STARTPTS,setsar=1[v{i}]")
    # matched story-to-story transition: smooth fade inside the 0.7s
    # voice pause; audio delays/whoosh/chapters use _voice_starts so
    # bridge line, headline swap and whoosh land together on every cut
    _xf = 0.6
    _vstarts = _voice_starts(durs, _xf)
    _vtotal = total - max(0, len(durs) - 1) * _xf
    cur, offset = "v0", durs[0] - _xf
    for i in range(1, len(durs)):
        fc.append(f"[{cur}][v{i}]xfade=transition=fade:duration={_xf}:offset={offset:.2f}[vx{i}]")
        cur = f"vx{i}"; offset += durs[i] - _xf
    fc.append(f"[{tick_idx}:v]crop=w={W}:h=96:x='mod(t*170\\,{tick_w})':y=0[tick]")
    fc.append(f"[{cur}][tick]overlay=0:H-96[vtk]")
    if caption_files:
        _total_chars = max(1, sum(c for _, c in caption_files))
        _t = 0.0
        for ci, ((_, _chars), cidx) in enumerate(zip(caption_files, caption_idx)):
            _dur = _vtotal * _chars / _total_chars
            fc.append(f"[vtk][{cidx}:v]overlay=0:0:enable='between(t,{_t:.2f},{_t+_dur:.2f})'[vcap{ci}]")
            _t += _dur
            # rename chain: next overlay reads previous output
            fc[-1] = fc[-1].replace("[vtk]", "[vtk]" if ci == 0 else f"[vcap{ci-1}]")
        fc.append(f"[vcap{len(caption_files)-1}]null[vtk2]")
    fc.append(f"color=c=0xD61826:s=300x96:d={total:.2f}[lab]")
    en = render.font_path(render.EN_BOLD)
    _vtk = "vtk2" if caption_files else "vtk"
    fc.append(f"[{_vtk}][lab]overlay=0:H-96,drawtext=fontfile={en}:text='LIVE UPDATES':"
              f"fontsize=34:fontcolor=white:x=18:y=H-66,format=yuv420p[vout]")
    # audio: voice bus + SFX + bed ducked under voice (news sound audible)
    labels, vlabels = [], []
    for i, v in enumerate(voices):
        _d = int(_vstarts[i] * 1000)
        fc.append(f"[{base_idx+i}:a]adelay={_d}|{_d},apad,atrim=0:{total:.2f}[a{i}]")
        vlabels.append(f"[a{i}]")
    fc.append("".join(vlabels) + f"amix=inputs={len(vlabels)}:duration=first:normalize=0,asplit=2[vmain][vkey]")
    labels.append("[vmain]")
    sting_i, whoosh_i, bed_i, alert_i = (base_idx + len(voices), base_idx + len(voices) + 1,
                                         base_idx + len(voices) + 2, base_idx + len(voices) + 3)
    fc.append(f"[{sting_i}:a]apad,atrim=0:{total:.2f},volume=0.40[sting]")
    labels.append("[sting]")
    for i in range(1, len(durs)):
        _fade_start = sum(durs[:i]) - i * _xf
        _whoosh = max(0.0, _fade_start + _xf / 2 - 0.2)
        fc.append(f"[{whoosh_i}:a]adelay={int(_whoosh*1000)}|{int(_whoosh*1000)},"
                  f"apad,atrim=0:{total:.2f},volume=0.16[w{i}]")
        labels.append(f"[w{i}]")
    fc.append(f"[{alert_i}:a]apad,atrim=0:{total:.2f},volume=0.22[al0]")
    labels.append("[al0]")
    fc.append(f"[{bed_i}:a]atrim=0:{total:.2f},highpass=f=160,lowpass=f=6000,volume=0.11,"
              f"afade=t=in:st=0:d=0.8,afade=t=out:st={total-1.5:.2f}:d=1.5[bedraw]")
    # sidechain duck: voice bolle bed neme jay, pause e bed shona jay
    fc.append("[bedraw][vkey]sidechaincompress=threshold=0.01:ratio=12:attack=10:release=250[bed]")
    labels.append("[bed]")
    fc.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
              # aresample after loudnorm: loudnorm output is 192kHz,
              # which made segment AAC 96kHz mono and cut live audio
              # at segment joins (Bagbul 2026-12-18)
              "loudnorm=I=-14:TP=-1.5,aresample=48000,alimiter=limit=0.95[aout]")
    stamp = now.strftime("%Y%m%d-%H%M")
    video = os.path.join(outdir, f"uronto-{mode}-{stamp}.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error"] + inputs + [
        "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
        "-t", f"{_vtotal:.2f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", video]
    subprocess.run(cmd, check=True)
    thumb = os.path.join(outdir, f"uronto-{mode}-{stamp}-thumb.jpg")
    if not light:
        render.thumbnail(items[0], datebar, mode, seo.thumbnail_text(items, mode)).save(thumb, quality=90)
    # viral news cards (1080x1080 + 1080x1350) for top stories
    try:
        cards = [] if light else card.make_cards(items, mode, now, datebar, outdir, stamp)
    except Exception as e:
        print("[card] failed, video unaffected:", e); cards = []
    # chapters from scene durations (intro = scene 0)
    chapters = []
    for i, it in enumerate(items):
        mm, ss = divmod(int(_vstarts[i if vertical else i + 1]), 60)
        chapters.append(f"{mm:02d}:{ss:02d} {it['title'][:60]}")
    # Clip credits (Bagbul: jar video use hobe, take credit dite hobe):
    # description/caption footer only, never burned on the video.
    clip_credits = []
    for i in sorted(brolls):
        cf = brolls[i][0] + ".credit.txt"
        if os.path.exists(cf):
            c = open(cf).read().strip()
            if c and c not in clip_credits:
                clip_credits.append(c)
    description = seo.description(items, mode, now, chapters)
    if clip_credits:
        description += "\n\n🎥 " + "\n".join(clip_credits)
    meta = {
        "built": True, "mode": mode, "video": os.path.basename(video),
        "clip_credits": clip_credits,
        "thumbnail": os.path.basename(thumb), "duration_sec": round(_vtotal, 1),
        "voice": voice_names[0],
        "title": seo.viral_title(items, mode, now),
        "thumbnail_text": seo.thumbnail_text(items, mode),
        "topics": seo.topics_of(items),
        "description": description,
        "tags": seo.tags(items, mode),
        "engagement_comment": seo.engagement_comment(items, mode),
        "card_caption": seo.card_caption(items, mode, now),
        "cards": cards,
        "items": [{"title": it["title"], "summary": it.get("summary", "")} for it in items],
        "created_ist": now.isoformat(),
    }
    json.dump(meta, open(os.path.join(outdir, "result.json"), "w"), ensure_ascii=False, indent=1)
    try:
        if not light: selfimprove.log_build(meta, items)
    except Exception as e: print("[selfimprove] log failed", e)
    state["used_ids"] += [it["id"] for it in items]
    state["used_headlines"] = state.get("used_headlines", []) + \
        [feeds.headline_hash(it["title"]) for it in items]
    feeds.save_state(state_path, state)
    print("Built:", video, f"{total:.0f}s")
    meta["_items_full"] = items  # live dual-render reuse; not in json
    return meta

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["world", "desher", "shorts"], default="world")
    ap.add_argument("--max-items", type=int, default=8)
    ap.add_argument("--out", default="out")
    ap.add_argument("--state", default=os.path.join(ROOT, "state", "used.json"))
    a = ap.parse_args()
    if control and os.environ.get("GITHUB_EVENT_NAME")=="schedule":
        _slot="slot_"+datetime.now(IST).strftime("%H")
        if not control.on("schedule") or not control.on(_slot):
            print("[control] Admin panel schedule OFF — ei slot skip"); sys.exit(0)
    if backup.kill_switch_on():
        print("[backup] KILL SWITCH on — build bondho (BACKUP.md dekho)")
        os.makedirs(a.out, exist_ok=True)
        json.dump({"built": False, "reason": "kill_switch"},
                  open(os.path.join(a.out, "result.json"), "w"))
        sys.exit(0)
    try:
        build(a.mode, a.max_items, a.out, a.state)
    except Exception as e:
        backup.alert("build-failed", f"{a.mode} build fail: {e}")
        os.makedirs(a.out, exist_ok=True)
        json.dump({"built": False, "reason": f"error: {e}"},
                  open(os.path.join(a.out, "result.json"), "w"))
        raise
