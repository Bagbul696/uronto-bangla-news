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
         "-b:a", "160k", "-shortest", out], check=True)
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
         "-b:a", "160k", "-shortest", out], check=True)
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


def start_encoder(dest):
    """Single RTMP encoder fed MPEG-TS over stdin, so segment
    changes never drop the YouTube connection."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-fflags", "+genpts",
           "-f", "mpegts", "-i", "pipe:0",
           "-vf", "scale=1280:720,fps=24,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-b:v", "2500k",
           "-maxrate", "2500k", "-bufsize", "5000k", "-g", "48",
           "-keyint_min", "48", "-sc_threshold", "0",
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
           "-af", "aresample=async=1:first_pts=0",
           "-f", "flv", dest]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def feed_segment(enc, path):
    """Play one segment in realtime into the encoder."""
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-re", "-i", path,
         "-c", "copy", "-f", "mpegts", "pipe:1"],
        stdout=subprocess.PIPE)
    try:
        while True:
            chunk = p.stdout.read(65536)
            if not chunk:
                break
            enc.stdin.write(chunk)
            enc.stdin.flush()
    except BrokenPipeError:
        p.kill()
        raise
    p.wait()


def run(dest, max_minutes, max_items, workroot):
    stop_at = time.time() + max_minutes * 60
    ensure_piper_model(workroot)
    q = queue.Queue()
    # First segment built before encoder starts, so the live opens
    # with real khobor, not a slate. Standby covers only later gaps.
    log("building first fresh segment...")
    first = None
    for attempt in range(3):
        try:
            first = build_segment(0, workroot, max_items)
        except Exception as e:
            log("first build failed:", e)
        if first:
            break
        time.sleep(60)
    if first:
        q.put(first)
    t = threading.Thread(target=builder_thread,
                         args=(q, stop_at, workroot, max_items, 1),
                         daemon=True)
    t.start()
    enc = start_encoder(dest)
    log(f"streaming (session max {max_minutes} min)")
    played = 0
    news_played = 0
    promo_idx = 0
    try:
        while time.time() < stop_at:
            if enc.poll() is not None:
                raise RuntimeError(f"encoder exited rc={enc.returncode}")
            if PROMO_EVERY and news_played >= PROMO_EVERY:
                # own-channel promo break; builder keeps filling the
                # queue meanwhile, so the next khobor waits ready
                seg = promo_segment(os.path.join(workroot, "promo"), promo_idx)
                log("promo slate: " + PROMOS[promo_idx % len(PROMOS)][0])
                promo_idx += 1
                news_played = 0
            else:
                try:
                    seg = q.get(timeout=5)
                    news_played += 1
                except queue.Empty:
                    seg = standby_segment(os.path.join(workroot, "standby"))
                    log("gap: standby slate with latest headlines")
            feed_segment(enc, seg)
            played += 1
            # free disk: drop played segment dirs except standby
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
