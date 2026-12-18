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
ROOT = os.path.join(os.path.dirname(__file__), "..")
STATE = os.path.join(ROOT, "state", "live_used.json")


def log(*a):
    print("[live]", datetime.now(IST).strftime("%H:%M:%S"), *a, flush=True)


def standby_segment(workdir, seconds=45):
    """Latest-headlines slate for build gaps. Fresh titles each time."""
    os.makedirs(workdir, exist_ok=True)
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  %I:%M %p IST")
    titles = []
    try:
        data = json.load(open(os.path.join(ROOT, "data", "news.json")))
        items = data.get("items", data) if isinstance(data, dict) else data
        titles = [i["title"] for i in items[:8] if i.get("title")]
    except Exception:
        pass
    img = render.intro_scene(1920, 1080, datebar)
    if titles:
        tick, tick_w = render.ticker_strip(titles)
        img.paste(tick.crop((0, 0, 1920, 96)), (0, 1080 - 96))
    png = os.path.join(workdir, "standby.png")
    img.save(png)
    out = os.path.join(workdir, "standby.mp4")
    # soft news bed under the slate (generated, no copyright)
    import audio
    audio.make_assets(workdir, seconds=seconds + 5)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png,
         "-i", os.path.join(workdir, "bed.wav"), "-t", str(seconds),
         "-vf", "fps=24,format=yuv420p", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "23", "-c:a", "aac",
         "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest", out], check=True)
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


def promo_segment(workdir, variant, seconds=PROMO_SECONDS):
    """Own-channel promo slate with soft news bed (no copyright)."""
    os.makedirs(workdir, exist_ok=True)
    now = datetime.now(IST)
    datebar = now.strftime("%d %B %Y  |  %I:%M %p IST")
    head, sub = PROMOS[variant % len(PROMOS)]
    img = render.studio_base(1920, 1080)
    render.header(img, datebar)
    x0, y0, x1, y1 = render.screen_box(1920, 1080)
    d = render.ImageDraw.Draw(img, "RGBA")
    u = 1920 / 1920
    cy = (y0 + y1) // 2 - int(120 * u)
    render.draw_lines(d, 1920, [["URONTO", "BANGLA", "NEWS"]],
                      render.F(render.EN_BOLD, int(66 * u)), cy, int(88 * u))
    render.draw_lines(d, 1920, [head.split()],
                      render.F(render.BN_BLACK, int(64 * u)), cy + int(110 * u),
                      int(84 * u), render.ORANGE)
    render.lower_third(img, "URONTO BANGLA", head, sub)
    png = os.path.join(workdir, f"promo{variant % len(PROMOS)}.png")
    img.save(png)
    out = os.path.join(workdir, f"promo{variant % len(PROMOS)}.mp4")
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


def build_segment(idx, workroot, max_items):
    """One fresh bulletin segment. Returns mp4 path or None."""
    import main as bulletin
    # Bagbul 2026-12-17: "Antorjatik Khobor Suru Koro" — live opens
    # with world (antorjatik) news, then alternates desher/world.
    mode = "world" if idx % 2 == 0 else "desher"
    outdir = os.path.join(workroot, f"seg{idx}")
    shutil.rmtree(outdir, ignore_errors=True)
    meta = bulletin.build(mode, max_items, outdir, STATE, light=True, live_idx=idx)
    if not meta or not meta.get("built"):
        return None
    log(f"segment {idx} ready: {mode}, {meta['duration_sec']:.0f}s, "
        f"{len(meta['items'])} fresh stories")
    return os.path.join(outdir, meta["video"])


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


def feed_segment(enc, path, ts_offset=0.0):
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
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-re", "-i", path,
         "-vf", "scale=1280:720,fps=24,format=yuv420p,setpts=N/(24*TB)",
         "-af", "aresample=48000:async=1:first_pts=0,asetpts=N/SR/TB",
         "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "2500k",
         "-maxrate", "2500k", "-bufsize", "5000k", "-g", "48",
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
    """Prebuild standby + every promo variant BEFORE the encoder
    starts (2026-12-17 crash fix). Building them inline during
    streaming blocked the feed loop for minutes and starved the
    encoder; a build error there also crashed the session.
    Returns (standby_path_or_None, [promo_path, ...])."""
    standby = None
    try:
        standby = standby_segment(os.path.join(workroot, "standby"))
        log("prebuilt standby slate")
    except Exception as e:
        log("standby prebuild failed (will retry in loop):", e)
    promos = []
    for v in range(len(PROMOS)):
        try:
            promos.append(promo_segment(os.path.join(workroot, "promo"), v))
        except Exception as e:
            log(f"promo{v} prebuild failed:", e)
            promos.append(None)
    if any(promos):
        log("prebuilt promo slates:", sum(1 for p in promos if p), "/", len(PROMOS))
    return standby, promos


def run(dest, max_minutes, max_items, workroot):
    global ENCODER_LOG
    stop_at = time.time() + max_minutes * 60
    ensure_piper_model(workroot)
    # encoder stderr -> workroot/encoder.log (kept in job artifacts/log)
    ENCODER_LOG = open(os.path.join(workroot, "encoder.log"), "ab", buffering=0)
    q = queue.Queue()
    # Seg0 + seg1 built BEFORE the encoder starts (2026-12-17 fix):
    # live opens with real khobor and the second segment is already
    # ready, so no build delay can starve the encoder at the start.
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
    # Standby + promos prebuilt before encoder too.
    standby_path, promo_paths = prebuild_slates(workroot)
    t = threading.Thread(target=builder_thread,
                         args=(q, stop_at, workroot, max_items, next_idx),
                         daemon=True)
    t.start()
    enc = start_encoder_retry(dest)
    log(f"streaming (session max {max_minutes} min)")
    played = 0
    news_played = 0
    promo_idx = 0
    ts_offset = 0.0  # cumulative seconds fed on this RTMP connection
    try:
        while time.time() < stop_at:
            if enc.poll() is not None:
                log(f"encoder exited rc={enc.returncode} — restarting")
                enc = start_encoder_retry(dest)
                ts_offset = 0.0  # new RTMP connection: timestamps restart
            if PROMO_EVERY and news_played >= PROMO_EVERY:
                # own-channel promo break (prebuilt file; builder
                # keeps filling the queue meanwhile)
                v = promo_idx % len(PROMOS)
                seg = promo_paths[v] if v < len(promo_paths) else None
                if not seg:
                    try:
                        seg = promo_segment(os.path.join(workroot, "promo"), v)
                        promo_paths[v] = seg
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
                    seg = standby_path
                    if not seg:
                        try:
                            seg = standby_segment(os.path.join(workroot, "standby"))
                            standby_path = seg
                        except Exception as e:
                            log("standby build failed, waiting for builder:", e)
                            time.sleep(20)
                            continue
                    log("gap: standby slate with latest headlines")
            # Feed with encoder-restart retries: a BrokenPipe (dead
            # RTMP/encoder) restarts the encoder and re-feeds the
            # SAME segment instead of killing the session.
            fed = False
            for attempt in range(1, 6):
                try:
                    if enc.poll() is not None:
                        log(f"encoder rc={enc.returncode} before feed — restarting")
                        enc = start_encoder_retry(dest)
                        ts_offset = 0.0
                    dur = feed_segment(enc, seg, ts_offset)
                    # +0.04 guard: container duration can end a hair
                    # before the last audio frame; a 40ms gap is
                    # inaudible, an overlap clamps DTS
                    ts_offset += dur + 0.04
                    fed = True
                    break
                except BrokenPipeError as e:
                    log(f"pipe broke feeding {os.path.basename(seg)} "
                        f"(attempt {attempt}/5): {e} — restarting encoder")
                    try:
                        enc.kill()
                    except Exception:
                        pass
                    if attempt == 5:
                        raise
                    time.sleep(min(30, 5 * attempt))
                    enc = start_encoder_retry(dest)
                    ts_offset = 0.0  # new RTMP connection
            if not fed:
                continue
            played += 1
            # free disk: drop played segment dirs except standby/promo
            parent = os.path.dirname(seg)
            if os.path.basename(parent).startswith("seg"):
                shutil.rmtree(parent, ignore_errors=True)
    finally:
        try:
            enc.stdin.close()
        except Exception:
            pass
        try:
            enc.wait(timeout=30)
        except Exception:
            enc.kill()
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
    os.makedirs(a.work, exist_ok=True)
    try:
        run(dest, a.max_minutes, a.max_items, a.work)
    except Exception as e:
        backup.alert("live-failed", f"YouTube live session fail: {e}")
        raise
