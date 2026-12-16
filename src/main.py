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

def _norm_sent(x):
    return re.sub(r"[^\u0980-\u09ff0-9]", "", x)

def script_for(items, mode):
    """No filler, no repeated sentence anywhere in the bulletin.
    Bagbul 2026-12-16: 'aki kotha bar bar bolche' — the old identical
    padding paragraph after every story is removed for good."""
    intro = {"world": "উড়ন্ত বাংলা নিউজে স্বাগতম। আজকের বিশ্বের গুরুত্বপূর্ণ সংবাদ।",
             "desher": "উড়ন্ত বাংলা নিউজে স্বাগতম। আজকের দেশের গুরুত্বপূর্ণ সংবাদ।",
             "shorts": "উড়ন্ত বাংলা নিউজ। সর্বশেষ খবর।"}[mode]
    parts = [intro]
    seen = {_norm_sent(x) for x in re.split(r"(?<=[।!?])\s+", intro)}
    for i, it in enumerate(items, 1):
        sents = []
        title = it["title"].strip().rstrip("।") + "।"
        if _norm_sent(title) not in seen:
            sents.append(title); seen.add(_norm_sent(title))
        if it.get("summary"):
            body = rewrite.strip_source_mentions(rewrite.rewrite(it["summary"][:950]))
            for sent in re.split(r"(?<=[।.!?])\s+", body or ""):
                sent = sent.strip()
                if len(sent) < 25:
                    continue
                key = _norm_sent(sent)
                # skip exact repeats and sentences that just restate title
                if key in seen or key in _norm_sent(title) or _norm_sent(title) in key:
                    continue
                seen.add(key)
                sents.append(sent if sent.endswith(("।", "!", "?")) else sent + "।")
                if sum(len(x) for x in sents) > 650:
                    break
        if not sents:
            continue  # duplicate story: skip entirely, no empty transition
        if mode != "shorts" and len(parts) > 1:
            sents.insert(0, TRANSITIONS[(len(parts) - 2) % len(TRANSITIONS)])
        if sents:
            parts.append(" ".join(sents))
    parts.append("আজকের সংবাদ এই পর্যন্তই। ধন্যবাদ।")
    return parts

def _shorts_scene(W,H,it,datebar,i,total):
    img=render.photo_base(W,H,it).convert("RGBA")
    img.alpha_composite(render.headline_top_overlay(W,H,it,datebar,i,total))
    return img.convert("RGB")

def build(mode, max_items, outdir, state_path, dry_items=None, light=False):
    os.makedirs(outdir, exist_ok=True)
    work = os.path.join(outdir, "work"); os.makedirs(work, exist_ok=True)
    try:
        if not light:
            export_web.export()
    except Exception as e:
        print("[web] export failed (video cholbe):", e)
    state = feeds.load_state(state_path)
    items = dry_items or feeds.select(mode, max_items, state)
    if not items:
        print("No verified new items; nothing to build.")
        json.dump({"built": False, "reason": "no_items"}, open(os.path.join(outdir, "result.json"), "w"))
        return None
    # drop duplicate stories (same title) so script/scenes stay aligned
    _seen_t, _uniq = set(), []
    for _it in items:
        _k = _norm_sent(_it["title"])
        if _k not in _seen_t:
            _seen_t.add(_k); _uniq.append(_it)
    items = _uniq
    print(f"Selected {len(items)} items:")
    for it in items:
        print(" -", it["title"][:80], "|", it["verify_note"])
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  %I:%M %p IST")
    vertical = mode == "shorts"
    W, H = (1080, 1920) if vertical else ((1280, 720) if light else (1920, 1080))  # live segment 720p: build fast, stream 720p
    parts = script_for(items, mode)
    # scenes: intro + one per item
    scenes = [render.intro_scene(W, H, datebar)]
    for i, it in enumerate(items, 1):
        scenes.append(_shorts_scene(W,H,it,datebar,i,len(items)) if vertical else render.story_scene(W, H, it, datebar, i, len(items)))
    scenes.append(render.intro_scene(W, H, datebar))  # outro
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
    tick, tick_w = render.ticker_strip([it["title"] for it in items])
    tick_path = os.path.join(work, "ticker.png"); tick.save(tick_path)
    # voice per part
    voices, durs, voice_names = [], [], []
    for i, text in enumerate(parts):
        vp = os.path.join(work, f"voice{i}.wav")
        if vertical:
            # Bagbul 2026-12-16: Shorts/breaking = NO voiceover, raw clip
            # + headline on top (reference reel format), music only.
            dur = 2.0 if i in (0, len(parts)-1) else 15.0
            subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi",
                            "-i","anullsrc=r=48000:cl=stereo","-t",str(dur),vp],check=True)
            voice_names.append("no voiceover - headline-top raw clip format")
            voices.append(vp); durs.append(dur)
        else:
            voice_names.append(tts.synth(text, vp, work))
            voices.append(vp); durs.append(tts.duration(vp) + 0.7)
    print("Voice used:", voice_names[0])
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
    for v in voices: inputs += ["-i", v]
    base_idx = tick_idx + 1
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
    cur, offset = "v0", durs[0] - 0.6
    for i in range(1, len(durs)):
        fc.append(f"[{cur}][v{i}]xfade=transition=fade:duration=0.6:offset={offset:.2f}[vx{i}]")
        cur = f"vx{i}"; offset += durs[i] - 0.6
    fc.append(f"[{tick_idx}:v]crop=w={W}:h=96:x='mod(t*170\\,{tick_w})':y=0[tick]")
    fc.append(f"[{cur}][tick]overlay=0:H-96[vtk]")
    fc.append(f"color=c=0xD61826:s=300x96:d={total:.2f}[lab]")
    en = render.font_path(render.EN_BOLD)
    fc.append(f"[vtk][lab]overlay=0:H-96,drawtext=fontfile={en}:text='LIVE UPDATES':"
              f"fontsize=34:fontcolor=white:x=18:y=H-66,format=yuv420p[vout]")
    # audio: voice bus + SFX + bed ducked under voice (news sound audible)
    labels, vlabels, t0 = [], [], 0.0
    for i, v in enumerate(voices):
        fc.append(f"[{base_idx+i}:a]adelay={int(t0*1000)}|{int(t0*1000)},apad,atrim=0:{total:.2f}[a{i}]")
        vlabels.append(f"[a{i}]"); t0 += durs[i]
    fc.append("".join(vlabels) + f"amix=inputs={len(vlabels)}:duration=first:normalize=0,asplit=2[vmain][vkey]")
    labels.append("[vmain]")
    sting_i, whoosh_i, bed_i, alert_i = (base_idx + len(voices), base_idx + len(voices) + 1,
                                         base_idx + len(voices) + 2, base_idx + len(voices) + 3)
    fc.append(f"[{sting_i}:a]apad,atrim=0:{total:.2f},volume=0.40[sting]")
    labels.append("[sting]")
    t0 = durs[0]
    for i in range(1, len(durs)):
        fc.append(f"[{whoosh_i}:a]adelay={int((t0-0.35)*1000)}|{int((t0-0.35)*1000)},"
                  f"apad,atrim=0:{total:.2f},volume=0.16[w{i}]")
        labels.append(f"[w{i}]"); t0 += durs[i]
    fc.append(f"[{alert_i}:a]apad,atrim=0:{total:.2f},volume=0.22[al0]")
    labels.append("[al0]")
    fc.append(f"[{bed_i}:a]atrim=0:{total:.2f},highpass=f=160,lowpass=f=6000,volume={0.55 if vertical else 0.11},"
              f"afade=t=in:st=0:d=0.8,afade=t=out:st={total-1.5:.2f}:d=1.5[bedraw]")
    # sidechain duck: voice bolle bed neme jay, pause e bed shona jay
    fc.append("[bedraw][vkey]sidechaincompress=threshold=0.01:ratio=12:attack=10:release=250[bed]")
    labels.append("[bed]")
    fc.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
              "loudnorm=I=-14:TP=-1.5,alimiter=limit=0.95[aout]")
    stamp = now.strftime("%Y%m%d-%H%M")
    video = os.path.join(outdir, f"uronto-{mode}-{stamp}.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error"] + inputs + [
        "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
        "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", video]
    subprocess.run(cmd, check=True)
    thumb = os.path.join(outdir, f"uronto-{mode}-{stamp}-thumb.jpg")
    if not light:
        render.thumbnail(items[0], datebar, mode).save(thumb, quality=90)
    # viral news cards (1080x1080 + 1080x1350) for top stories
    try:
        cards = [] if light else card.make_cards(items, mode, now, datebar, outdir, stamp)
    except Exception as e:
        print("[card] failed, video unaffected:", e); cards = []
    # chapters from scene durations (intro = scene 0)
    chapters, tacc = [], 0.0
    for i, it in enumerate(items):
        tacc += durs[i] if i == 0 else durs[i]
        mm, ss = divmod(int(tacc), 60)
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
        "thumbnail": os.path.basename(thumb), "duration_sec": round(total, 1),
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
    feeds.save_state(state_path, state)
    print("Built:", video, f"{total:.0f}s")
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
