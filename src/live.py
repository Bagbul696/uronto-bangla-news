#!/usr/bin/env python3
"""Uronto Bangla automatic YouTube Live — fresh news, no Muse, ₹0.

How it runs without any agent:
  GitHub Actions (public repo, free) starts this every 6 hours
  (.github/workflows/live.yml). One session streams up to 5h45m
  (GitHub job limit is 6h), then the next scheduled session takes
  over on the same persistent stream key. On an Oracle Always-Free
  VM the same file runs under systemd (deploy/live-oracle.sh) with
  --max-minutes 660 and auto-restart.

Fresh, not looped (Bagbul 2026-12-16: "aki khobor ghure ghure kano"):
  A builder thread keeps fetching the newest verified stories and
  renders the next bulletin segment (alternating desher/world,
  deduped in state/live_used.json) WHILE the current segment is
  streaming. Every segment is built from a fresh feed pull, so new
  khobor enters the live within one segment (~5-10 min). If a build
  is slow or feeds are empty, a standby slate with the latest
  headlines + ticker fills the gap — the same bulletin is never
  replayed to fill time.

Stream key: env YOUTUBE_STREAM_KEY only (GitHub Secret / VM env
file). It is never printed. Get it once from YouTube Studio ->
Create -> Go Live -> Stream tab (persistent key), save it as the
GitHub secret YOUTUBE_STREAM_KEY. Live must be enabled on the
channel (phone verification done 2026-12-16; first enable can take
up to 24h on YouTube's side).
"""
import argparse, json, os, queue, shutil, subprocess, sys, threading, time
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import backup, feeds, render
try:
    import control
except Exception:
    control=None

IST = timezone(timedelta(hours=5, minutes=30))
# Dual live (Bagbul 2026-12-19 "Ai Rokom Hobe"): landscape
# 1920x1080 on YOUTUBE_STREAM_KEY + native vertical 1080x1920 on
# YOUTUBE_STREAM_KEY_VERTICAL (second broadcast, Encoder option).
# Vertical secret absent -> landscape only, logged, never fatal.
LW, LH = 1080, 1920
ROOT = os.path.join(os.path.dirname(__file__), "..")
STATE = os.path.join(ROOT, "state", "live_used.json")


def log(*a):
    print("[live]", datetime.now(IST).strftime("%H:%M:%S"), *a, flush=True)


def standby_segment(workdir, seconds=45, vertical=True):
    """Headlines-recap segment for build gaps / exhausted fresh pool:
    vertical real-TV frame, FRESH clock, top headlines spoken in
    Voice A (never a silent frozen slate — Bagbul 2026-12-19).
    Rebuilt in background every cycle; see standby_refresher."""
    os.makedirs(workdir, exist_ok=True)
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  %I:%M %p IST")
    titles = []
    try:
        data = json.load(open(os.path.join(ROOT, "data", "news.json")))
        items = data.get("items", data) if isinstance(data, dict) else data
        titles = [i["title"] for i in items[:5] if i.get("title")]
    except Exception:
        pass
    item = {"title": titles[0] if titles else "সর্বশেষ খবর আসছে",
            "summary": "  |  ".join(titles[1:3]), "image": ""}
    W, H = (LW, LH) if vertical else (1920, 1080)
    img = render.live_story_scene(W, H, item, datebar, 1, 1)
    if titles:
        tick, tick_w = render.ticker_strip(titles)
        img.paste(tick.crop((0, 0, W, 96)), (0, H - 96))
    png = os.path.join(workdir, "standby_v.png" if vertical else "standby_l.png")
    img.save(png)
    out = os.path.join(workdir, "standby_v.mp4" if vertical else "standby_l.mp4")
    import audio
    audio.make_assets(workdir, seconds=seconds + 30)
    # Voice A headline recap over the bed
    voice = None
    if titles:
        try:
            import tts
            script = ("সরাসরি সম্প্রচারে উড়ন্ত বাংলা নিউজ। সর্বশেষ খবরের "
                      "শিরোনাম। " + "। ".join(t.rstrip("।") for t in titles) +
                      "। সঙ্গেই থাকুন, পরের খবর আসছে।")
            vp = os.path.join(workdir, "standby_voice.wav")
            tts.synth(script, vp, workdir)
            voice = vp
            seconds = max(20, min(90, int(tts.duration(vp)) + 2))
        except Exception as e:
            log("standby voice failed, bed only:", e)
    cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png,
           "-i", os.path.join(workdir, "bed.wav")]
    if voice:
        cmd += ["-i", voice]
        fc = ("[1:a]volume=0.10[bed];[2:a]aresample=48000[vo];"
              "[bed][vo]amix=inputs=2:duration=longest:normalize=0,"
              "loudnorm=I=-14:TP=-1.5,aresample=48000[a]")
        cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
    cmd += ["-t", str(seconds), "-vf", "fps=24,format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-shortest", out]
    subprocess.run(cmd, check=True)
    return out


# Self-promo slates (Bagbul 2026-12-17: "majhe majhe nijer channel er
# ad dewa jay — Ata Set Koro"). Every PROMO_EVERY news segments, an
# 18s promo slate rotates through the channel's own properties:
# Facebook Page follow, Telegram news, website, BS Deals India.
# No third-party ads, no invented links — only live URLs.
PROMOS = [
    ("ফেসবুকে ফলো করো", "Uronto Bangla Page — প্রতিদিনের খবর সবার আগে"),
    ("টেলিগ্রামে যুক্ত হও", "t.me/urontobangla — প্রতিদিনের খবর"),
    ("ওয়েবসাইটে সব খবর", "urontobangla.pages.dev — একসাথে সব আপডেট"),
    ("সেরা ডিল ও অফার", "BS Deals India — t.me/bsdealsindia"),
]
PROMO_EVERY = int(os.environ.get("URONTO_PROMO_EVERY", "3"))  # 0 = off
PROMO_SECONDS = 18


def promo_segment(workdir, variant, seconds=PROMO_SECONDS, vertical=True):
    """Own-channel promo slate with soft news bed (no copyright)."""
    os.makedirs(workdir, exist_ok=True)
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  %I:%M %p IST")
    head, sub = PROMOS[variant % len(PROMOS)]
    W, H = (LW, LH) if vertical else (1920, 1080)
    img = render.studio_base(W, H)
    render.header(img, datebar)
    x0, y0, x1, y1 = render.screen_box(W, H)
    d = render.ImageDraw.Draw(img, "RGBA")
    u = min(W, H) / 1080
    cy = (y0 + y1) // 2 - int(120 * u)
    render.draw_lines(d, W, [["URONTO", "BANGLA", "NEWS"]],
                      render.F(render.EN_BOLD, int(66 * u)), cy, int(88 * u))
    render.draw_lines(d, W, [head.split()],
                      render.F(render.BN_BLACK, int(64 * u)), cy + int(110 * u),
                      int(84 * u), render.ORANGE)
    render.lower_third(img, "URONTO BANGLA", head, sub)
    tag = "v" if vertical else "l"
    png = os.path.join(workdir, f"promo{variant % len(PROMOS)}_{tag}.png")
    img.save(png)
    out = os.path.join(workdir, f"promo{variant % len(PROMOS)}_{tag}.mp4")
    import audio
    audio.make_assets(workdir, seconds=seconds + 5)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png,
         "-i", os.path.join(workdir, "bed.wav"), "-t", str(seconds),
         "-vf", "fps=24,format=yuv420p", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "23", "-c:a", "aac",
         "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest", out], check=True)
    return out


def ensure_piper_model(workroot):
    """Download Piper model once per session; tts.py copies it into
    each segment instead of re-downloading ~60MB every segment."""
    if os.environ.get("URONTO_PIPER_MODEL"):
        return
    d = os.path.join(workroot, "piper"); os.makedirs(d, exist_ok=True)
    model = os.path.join(d, "bn_BD-google-medium.onnx")
    if not os.path.exists(model):
        base = ("https://huggingface.co/rhasspy/piper-voices/resolve/"
                "main/bn/bn_BD/google/medium/")
        for f in ("bn_BD-google-medium.onnx",
                  "bn_BD-google-medium.onnx.json"):
            subprocess.run(["curl", "-sL", "--retry", "3", "-o",
                            os.path.join(d, f), base + f], check=False)
    if os.path.exists(model):
        os.environ["URONTO_PIPER_MODEL"] = model
        log("piper model cached for session")


DUAL = {"vertical": False}  # set in run() when second key present

def build_segment(idx, workroot, max_items):
    """One fresh bulletin segment as {land, vert} pair. Vertical is
    rendered natively 9:16 from the SAME stories (never a crop).
    Returns dict or None."""
    import main as bulletin
    # Bagbul 2026-12-17: "Antorjatik Khobor Suru Koro" — live opens
    # with world (antorjatik) news, then alternates desher/world.
    mode = "world" if idx % 2 == 0 else "desher"
    outdir = os.path.join(workroot, f"seg{idx}")
    shutil.rmtree(outdir, ignore_errors=True)
    meta = bulletin.build(mode, max_items, outdir, STATE, light=True, live_idx=idx)
    if not meta or not meta.get("built"):
        return None
    pair = {"land": os.path.join(outdir, meta["video"]), "vert": None}
    if DUAL["vertical"]:
        vdir = os.path.join(workroot, f"seg{idx}v")
        shutil.rmtree(vdir, ignore_errors=True)
        try:
            vmeta = bulletin.build(mode, max_items, vdir,
                                   STATE + ".vert", light=True,
                                   live_idx=idx, live_vertical=True,
                                   dry_items=meta.get("_items_full"))
            if vmeta and vmeta.get("built"):
                pair["vert"] = os.path.join(vdir, vmeta["video"])
        except Exception as e:
            log(f"vertical segment {idx} build failed (landscape cholbe):", e)
    log(f"segment {idx} ready: {mode}, {meta['duration_sec']:.0f}s, "
        f"{len(meta['items'])} fresh stories, vertical={'yes' if pair['vert'] else 'no'}")
    return pair


def builder_thread(q, stop_at, workroot, max_items, first_idx=0):
    idx = first_idx
    while time.time() < stop_at:
        if q.qsize() >= 2:          # queue full: wait, feeds stay fresh
            time.sleep(20)
            continue
        try:
            seg = build_segment(idx, workroot, max_items)
        except Exception as e:
            log("build failed:", e)
            seg = None
        idx += 1
        if seg:
            q.put(seg)
        else:
            # no fresh items right now: short wait, then try again
            # (standby slate covers the stream meanwhile)
            time.sleep(120)


ENCODER_LOG = None  # opened in run(); encoder stderr goes here
ENCODER_LOG_PATH = None


def dump_encoder_log(context, lines=30):
    """Surface the encoder log tail in the job log (2026-12-19 fix).

    Encoder stderr went only to encoder.log inside the runner, which
    is discarded with the job — so when runs #33/#35 streamed for
    hours without ever reaching YouTube, no RTMP/encoder error was
    visible anywhere and the root cause could not be diagnosed.
    Called on every encoder death/restart and at session end.
    Stream keys are scrubbed before printing: ffmpeg warnings can
    echo the full RTMP destination URL."""
    if not ENCODER_LOG_PATH:
        return
    try:
        import re
        with open(ENCODER_LOG_PATH, "rb") as f:
            tail = f.read()[-16384:].decode("utf-8", "replace")
        tail = re.sub(r"rtmps?://\S+", "rtmp://<redacted>", tail)
        for secret in (os.environ.get("YOUTUBE_STREAM_KEY", ""),
                       os.environ.get("YOUTUBE_STREAM_KEY_VERTICAL", "")):
            if secret:
                tail = tail.replace(secret, "<redacted>")
        rows = [r for r in tail.splitlines() if r.strip()][-lines:]
        if rows:
            log(f"encoder.log tail ({context}):")
            for r in rows:
                log("  enc|", r[:300])
        else:
            log(f"encoder.log empty ({context}) — encoder wrote no warning")
    except Exception as e:
        log("encoder.log dump failed:", e)


def start_encoder(dest):
    """Single RTMP connection fed MPEG-TS over stdin, so segment
    changes never drop the YouTube connection.
    -v warning + stderr to encoder.log (2026-12-17 crash fix):
    with -v error a dead RTMP/flv connection was invisible in the
    job log until BrokenPipe killed the session.
    Stream-copy since 2026-12-18: the feeder now normalizes every
    segment to identical 720p24 + AAC 48kHz stereo with continuous
    timestamps. The old design (feeder -c copy of files whose PTS
    restart at ~1.4s and whose audio flipped 96kHz mono <->
    44.1kHz mono, re-encoded here) made this encoder clamp
    non-monotonic DTS at every join — speech cut out / vanished
    for whole segments (Bagbul: "NEWS LIVE A KOTHA BADCHE").
    Reproduced locally: 25s seg + 18s promo + 25s seg gave 25s of
    silence and audio timestamps running to 111s; the feeder-
    normalize design gives a continuous 68s with no gaps."""
    cmd = ["ffmpeg", "-y", "-v", "warning", "-fflags", "+genpts",
           "-f", "mpegts", "-i", "pipe:0",
           "-c", "copy", "-f", "flv", dest]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stderr=ENCODER_LOG)


def start_encoder_retry(dest, attempts=5):
    """Start encoder, retrying with backoff if it dies instantly
    (e.g. RTMP refused). Returns a live proc or raises RuntimeError."""
    last = None
    for i in range(1, attempts + 1):
        enc = start_encoder(dest)
        time.sleep(2)
        if enc.poll() is None:
            if i > 1:
                log(f"encoder restarted (attempt {i})")
            return enc
        last = enc.returncode
        log(f"encoder died at start rc={last} (attempt {i}/{attempts})")
        dump_encoder_log("died at start")
        try:
            enc.kill()
        except Exception:
            pass
        time.sleep(min(30, 5 * i))
    raise RuntimeError(f"encoder failed to start after {attempts} tries, rc={last}")


def segment_duration(path):
    """Container/stream duration in seconds (0.0 if unprobeable)."""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=duration", "-of", "csv=p=0", path],
            timeout=30).decode()
        vals = [float(x) for x in out.replace(",", "\n").split()
                if x not in ("", "N/A")]
        return max(vals) if vals else 0.0
    except Exception:
        return 0.0


def feed_segment(enc, path, ts_offset=0.0, vertical=False):
    """Play one segment in realtime into the encoder, normalized.

    Every segment (news/promo/standby, whatever its source format)
    is decoded and re-encoded to the SAME stream shape — 720p24
    H.264 + AAC 48kHz stereo — with timestamps rebased to zero
    and then shifted by ts_offset (cumulative seconds already fed
    on this RTMP connection). The encoder stream-copies, so joins
    are seamless: no PTS resets, no sample-rate flips, no DTS
    clamping (the 2026-12-18 audio-cutting root cause).
    Returns the segment duration so the caller can advance
    ts_offset after a successful feed."""
    dur = segment_duration(path)
    W, H, br = (1080, 1920, "6000k") if vertical else (1920, 1080, "6000k")
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-re", "-i", path,
         "-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p,"
                "setpts=N/(24*TB)",
         "-af", "aresample=48000:async=1:first_pts=0,asetpts=N/SR/TB",
         "-c:v", "libx264", "-preset", "ultrafast", "-b:v", br,
         "-maxrate", br, "-bufsize", "12000k", "-g", "48",
         "-keyint_min", "48", "-sc_threshold", "0",
         "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
         "-f", "mpegts", "-output_ts_offset", f"{ts_offset:.3f}",
         "pipe:1"],
        stdout=subprocess.PIPE)
    try:
        while True:
            chunk = p.stdout.read(65536)
            if not chunk:
                break
            enc.stdin.write(chunk)
            enc.stdin.flush()
    except (BrokenPipeError, OSError) as e:
        # encoder side closed (dead RTMP / crashed ffmpeg): caller
        # restarts the encoder and re-feeds this segment — never
        # let one pipe break kill the whole session (2026-12-17 fix)
        try:
            p.kill()
        except Exception:
            pass
        raise BrokenPipeError(f"encoder pipe broke feeding {path}: {e}")
    p.wait()
    return dur


def prebuild_slates(workroot):
    """Prebuild standby + promo pairs BEFORE encoders start
    (2026-12-17 starvation fix). Returns (standby_pair, [promo_pair])."""
    def pair(fn, *a):
        out = {"land": None, "vert": None}
        try:
            out["land"] = fn(*a, vertical=False)
        except Exception as e:
            log("slate landscape prebuild failed:", e)
        if DUAL["vertical"]:
            try:
                out["vert"] = fn(*a, vertical=True)
            except Exception as e:
                log("slate vertical prebuild failed:", e)
        return out
    standby = pair(standby_segment, os.path.join(workroot, "standby"))
    log("prebuilt standby slate pair")
    promos = [pair(promo_segment, os.path.join(workroot, "promo"), v)
              for v in range(len(PROMOS))]
    log("prebuilt promo slate pairs:", len(promos))
    return standby, promos


STANDBY_REFRESH = {"path": None, "ts": 0}

def standby_refresher(stop_at, workroot):
    """Rebuild the standby/recap segment every ~4 min in background
    so its clock/headlines/voice are always fresh, without ever
    blocking the feed loop (2026-12-17 starvation lesson)."""
    d = os.path.join(workroot, "standby_bg")
    while time.time() < stop_at:
        time.sleep(240)
        try:
            pair = {"land": standby_segment(d, vertical=False),
                    "vert": standby_segment(d, vertical=True)
                    if DUAL["vertical"] else None}
            STANDBY_REFRESH.update(path=pair, ts=time.time())
            log("standby recap rebuilt (fresh clock/headlines/voice)")
        except Exception as e:
            log("standby refresh failed:", e)

def update_live_title():
    """Per-session searchable live title via YouTube API when OAuth
    secrets are present (live.yml passes them): top headline + date.
    Stream-key-only setups skip cleanly; title then stays whatever
    Studio has (owner step, reported)."""
    cid, sec, ref = (os.environ.get(k) for k in
                     ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET",
                      "YOUTUBE_REFRESH_TOKEN"))
    if not (cid and sec and ref):
        log("live title: OAuth secrets nai, Studio title-i thakbe")
        return
    try:
        import urllib.request, urllib.parse
        headline = ""
        try:
            data = json.load(open(os.path.join(ROOT, "data", "news.json")))
            items = data.get("items", data) if isinstance(data, dict) else data
            headline = items[0]["title"][:60] if items else ""
        except Exception:
            pass
        title = (f"🔴 LIVE: {headline} | আজকের খবর লাইভ" if headline
                 else "🔴 LIVE: আজকের খবর লাইভ | Uronto Bangla")
        data = urllib.parse.urlencode({
            "client_id": cid, "client_secret": sec, "refresh_token": ref,
            "grant_type": "refresh_token"}).encode()
        tok = json.loads(urllib.request.urlopen(
            "https://oauth2.googleapis.com/token", data=data, timeout=60).read())
        access = tok["access_token"]
        def api(method, url, body=None):
            req = urllib.request.Request(
                url, data=json.dumps(body).encode() if body else None,
                method=method,
                headers={"Authorization": f"Bearer {access}",
                         "Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(req, timeout=60).read() or "{}")
        for status in ("active", "upcoming"):
            res = api("GET", "https://www.googleapis.com/youtube/v3/liveBroadcasts"
                             f"?part=snippet,status&broadcastStatus={status}&maxResults=5")
            for b in res.get("items", []):
                sn = b["snippet"]
                sn["title"] = title[:100]
                sn["description"] = (
                    "উড়ন্ত বাংলা নিউজ সরাসরি সম্প্রচার — আজকের খবর, বাংলা নিউজ, "
                    "ajker khobor, bangla news today.\n"
                    "🌐 https://urontobangla.pages.dev\n"
                    "📲 Telegram: https://t.me/urontobangla\n"
                    "▶️ Subscribe: https://www.youtube.com/@UrontoBanglaNews?sub_confirmation=1")
                api("PUT", "https://www.googleapis.com/youtube/v3/liveBroadcasts?part=snippet",
                    {"id": b["id"], "snippet": sn})
                log(f"live title updated ({status}): {title}")
        log("live title: no active/upcoming broadcast found via API")
        _update_channel_branding(api)
    except Exception as e:
        body = ""
        try:
            body = e.read().decode()[:300]
        except Exception:
            pass
        log("live title update failed (stream cholbe):", e, body)

def _update_channel_branding(api):
    """One-time/idempotent channel page fix (2026-12-19 audit):
    Bangla description + keywords via API. Banner crop stays a
    Studio owner step (no safe API reposition)."""
    try:
        res = api("GET", "https://www.googleapis.com/youtube/v3/channels"
                         "?part=brandingSettings&mine=true")
        items = res.get("items", [])
        if not items:
            return
        ch = items[0]
        bs = ch.get("brandingSettings", {})
        chan = bs.setdefault("channel", {})
        desc = ("উড়ন্ত বাংলা নিউজ — আজকের খবর, দেশের খবর ও আন্তর্জাতিক খবর "
                "বাংলায়, প্রতিদিন। ajker khobor, bangla news today, "
                "desher khobor, antorjatik khobor, breaking news bangla.\n"
                "🌐 https://urontobangla.pages.dev\n"
                "📲 Telegram: https://t.me/urontobangla\n"
                "👍 Facebook: https://www.facebook.com/1482340651635075")
        if chan.get("description") == desc:
            return
        chan["description"] = desc
        chan["keywords"] = ('"ajker khobor" "bangla news" "আজকের খবর" '
                            '"বাংলা নিউজ" "desher khobor" "antorjatik khobor" '
                            '"bangla news today" "breaking news" "uronto bangla"')
        chan["country"] = "IN"
        api("PUT", "https://www.googleapis.com/youtube/v3/channels?part=brandingSettings",
            {"id": ch["id"], "brandingSettings": bs})
        log("channel description/keywords updated (Bangla)")
    except Exception as e:
        log("channel branding update failed:", e)


def run(dest, max_minutes, max_items, workroot, dest_vertical=None):
    """Dual live: landscape encoder on dest, vertical encoder on
    dest_vertical when the second key exists. Each output feeds in
    its own thread with its own ts_offset/restart; one output
    failing never kills the other or the session."""
    global ENCODER_LOG, ENCODER_LOG_PATH
    DUAL["vertical"] = bool(dest_vertical)
    if not dest_vertical:
        log("VERTICAL LIVE WAITING: YOUTUBE_STREAM_KEY_VERTICAL secret "
            "nai — landscape only cholche. Studio te second broadcast "
            "(Encoder, vertical) baniye key ta GitHub secret e dile "
            "porer session thekei dual live hobe.")
    stop_at = time.time() + max_minutes * 60
    ensure_piper_model(workroot)
    ENCODER_LOG_PATH = os.path.join(workroot, "encoder.log")
    ENCODER_LOG = open(ENCODER_LOG_PATH, "ab", buffering=0)
    q = queue.Queue()
    log("building first two fresh segments...")
    next_idx = 0
    for idx in (0, 1):
        seg = None
        for attempt in range(3 if idx == 0 else 1):
            try:
                seg = build_segment(idx, workroot, max_items)
            except Exception as e:
                log(f"segment {idx} build failed:", e)
            if seg:
                break
            time.sleep(60)
        if seg:
            q.put(seg)
            next_idx = idx + 1
    standby_pair, promo_pairs = prebuild_slates(workroot)
    threading.Thread(target=builder_thread,
                     args=(q, stop_at, workroot, max_items, next_idx),
                     daemon=True).start()
    threading.Thread(target=standby_refresher, args=(stop_at, workroot),
                     daemon=True).start()
    threading.Thread(target=update_live_title, daemon=True).start()
    outputs = [{"name": "landscape", "dest": dest, "vertical": False,
                "enc": start_encoder_retry(dest), "ts": 0.0}]
    if dest_vertical:
        outputs.append({"name": "vertical", "dest": dest_vertical,
                        "vertical": True,
                        "enc": start_encoder_retry(dest_vertical), "ts": 0.0})
    log(f"streaming dual={bool(dest_vertical)} (session max {max_minutes} min)")

    def feed_output(out, path):
        for attempt in range(1, 6):
            try:
                if out["enc"].poll() is not None:
                    log(f"{out['name']} encoder rc={out['enc'].returncode} — restarting")
                    dump_encoder_log(f"{out['name']} encoder died")
                    out["enc"] = start_encoder_retry(out["dest"])
                    out["ts"] = 0.0
                dur = feed_segment(out["enc"], path, out["ts"],
                                   vertical=out["vertical"])
                out["ts"] += dur + 0.04
                return True
            except BrokenPipeError as e:
                log(f"{out['name']} pipe broke (attempt {attempt}/5): {e}")
                dump_encoder_log(f"{out['name']} pipe broke")
                try:
                    out["enc"].kill()
                except Exception:
                    pass
                if attempt == 5:
                    log(f"{out['name']} output failed this segment, session cholbe")
                    return False
                time.sleep(min(30, 5 * attempt))
                out["enc"] = start_encoder_retry(out["dest"])
                out["ts"] = 0.0
        return False

    played = 0
    news_played = 0
    promo_idx = 0
    try:
        while time.time() < stop_at:
            if PROMO_EVERY and news_played >= PROMO_EVERY:
                v = promo_idx % len(PROMOS)
                seg = promo_pairs[v]
                if not seg.get("land"):
                    try:
                        seg = {"land": promo_segment(os.path.join(workroot, "promo"), v, vertical=False),
                               "vert": promo_segment(os.path.join(workroot, "promo"), v, vertical=True)
                               if DUAL["vertical"] else None}
                        promo_pairs[v] = seg
                    except Exception as e:
                        log("promo build failed, skipping promo:", e)
                        promo_idx += 1
                        continue
                log("promo slate: " + PROMOS[v][0])
                promo_idx += 1
                news_played = 0
            else:
                try:
                    seg = q.get(timeout=5)
                    news_played += 1
                except queue.Empty:
                    seg = STANDBY_REFRESH.get("path") or standby_pair
                    if not seg.get("land"):
                        try:
                            seg = {"land": standby_segment(os.path.join(workroot, "standby"), vertical=False),
                                   "vert": standby_segment(os.path.join(workroot, "standby"), vertical=True)
                                   if DUAL["vertical"] else None}
                            standby_pair = seg
                        except Exception as e:
                            log("standby build failed, waiting for builder:", e)
                            time.sleep(20)
                            continue
                    log("gap: headlines recap slate (fresh clock + voice)")
            threads = []
            for out in outputs:
                path = seg.get("vert") if out["vertical"] else seg.get("land")
                if not path:
                    path = seg.get("land")  # feeder pads to shape
                th = threading.Thread(target=feed_output, args=(out, path))
                th.start(); threads.append(th)
            for th in threads:
                th.join()
            played += 1
            for key in ("land", "vert"):
                if seg.get(key):
                    parent = os.path.dirname(seg[key])
                    if os.path.basename(parent).startswith("seg"):
                        shutil.rmtree(parent, ignore_errors=True)
    finally:
        for out in outputs:
            try:
                out["enc"].stdin.close()
            except Exception:
                pass
            try:
                out["enc"].wait(timeout=30)
            except Exception:
                out["enc"].kill()
        dump_encoder_log("session end")
        try:
            ENCODER_LOG.close()
        except Exception:
            pass
    log(f"session done, {played} segments streamed")
    return played


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-minutes", type=int, default=345,
                    help="345 = GitHub 6h job-safe; 660 = Oracle VM")
    ap.add_argument("--max-items", type=int, default=6,
                    help="stories per fresh segment")
    ap.add_argument("--work", default="/tmp/uronto-live")
    ap.add_argument("--output", default="",
                    help="test only: write FLV to this file instead of RTMP")
    a = ap.parse_args()
    if control and not control.on("live"):
        log("Admin panel: live OFF — start hobe na"); sys.exit(0)
    if backup.kill_switch_on():
        log("KILL SWITCH on — live bondho (BACKUP.md)")
        sys.exit(0)
    dest_vertical = None
    if a.output:
        dest = a.output
    else:
        key = os.environ.get("YOUTUBE_STREAM_KEY", "").strip()
        if not key:
            log("YOUTUBE_STREAM_KEY secret nai — live start hobe na. "
                "YouTube Studio -> Go Live -> Stream key GitHub secret-e dao.")
            sys.exit(2)
        base = os.environ.get("YOUTUBE_RTMP_URL",
                              "rtmp://a.rtmp.youtube.com/live2").rstrip("/")
        dest = f"{base}/{key}"
        vkey = os.environ.get("YOUTUBE_STREAM_KEY_VERTICAL", "").strip()
        if vkey:
            dest_vertical = f"{base}/{vkey}"
    os.makedirs(a.work, exist_ok=True)
    try:
        run(dest, a.max_minutes, a.max_items, a.work, dest_vertical)
    except Exception as e:
        backup.alert("live-failed", f"YouTube live session fail: {e}")
        raise
