#!/usr/bin/env python3
"""Posting with backup chain (BACKUP.md).
- Each platform isolated: YouTube fail holeo Telegram/Facebook post hobe.
- Fail -> state/retry_queue.json, `post.py --retry` abar try kore
  (backoff 30m/2h/6h/12h/24h, max 5, tarpor dead + alert).
- Token expired -> alert, baki platform cholbe.
- Kill switch on -> kichui post hobe na.
- Secrets na thakle skip (fail na, queue o na).
Secrets: TELEGRAM_BOT_TOKEN, FACEBOOK_PAGE_TOKEN,
YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN.
Optional: TELEGRAM_ALERT_CHAT_ID (alert message pete)."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
import backup
try:
    import control
except Exception:
    control=None, telegram_text
from datetime import datetime, timezone, timedelta

FB_PAGE_ID = "1482340651635075"  # Uronto Bangla


def clip_credits(meta):
    """Credit lines for raw/stock clips used in the video (Bagbul
    2026-12-16: jar video use hobe, take credit dite hobe)."""
    out = []
    for c in meta.get("clip_credits") or []:
        c = str(c).strip()
        if c and c not in out:
            out.append(c if c.lower().startswith("video credit")
                       else "Video credit: " + c)
    if not out:  # older meta: credits already in description footer
        for line in (meta.get("description") or "").splitlines():
            line = line.strip().lstrip("•🎥 ").strip()
            if line.lower().startswith("video credit") and line not in out:
                out.append(line)
    return out


def description_with_credits(meta):
    desc = meta.get("description", "") or ""
    missing = [c for c in clip_credits(meta) if c not in desc]
    if missing:
        desc += "\n\n🎥 " + "\n".join(missing)
    return desc


def _curl(args):
    r = subprocess.run(["curl", "-s"] + args, capture_output=True, text=True, timeout=600)
    return r.stdout


def telegram(meta, video_path):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        print("[post] Telegram skipped: secret not set"); return "skipped"
    credits = clip_credits(meta)
    tail = ("\n🎥 " + "\n".join(credits) if credits else "") + \
        "\n🌐 https://urontobangla.pages.dev\nhttps://t.me/urontobangla" + \
        "\n▶️ YouTube Subscribe: https://www.youtube.com/@UrontoBanglaNews?sub_confirmation=1"
    # Telegram caption cap 1024: title choto hobe, credit bad jabe na
    caption = meta["title"][:max(0, 1024 - len(tail))] + tail
    out = _curl(["-F", "chat_id=@urontobangla", "-F", f"video=@{video_path}",
                 "-F", f"caption={caption}",
                 f"https://api.telegram.org/bot{tok}/sendVideo"])
    print("[post] Telegram:", out[:200])
    d = json.loads(out or "{}")
    if not d.get("ok"):
        raise RuntimeError(f"telegram: {out[:200]}")
    return "ok"


def _fb_description(meta):
    desc = description_with_credits(meta)
    if "youtube.com/@UrontoBanglaNews" not in desc:
        desc += ("\n▶️ YouTube Subscribe: "
                 "https://www.youtube.com/@UrontoBanglaNews?sub_confirmation=1")
    return desc


def facebook(meta, video_path):
    """Resumable upload via graph-video (simple graph upload boro file
    e ok bole kintu video publish hoy na — run7 card gelo, video jayni)."""
    tok = (os.environ.get("FACEBOOK_PAGE_TOKEN") or "").strip().strip(chr(34)).strip(chr(39))
    if not tok:
        print("[post] Facebook skipped: secret not set"); return "skipped"
    size = os.path.getsize(video_path)
    print(f"[post] Facebook video {size/1048576:.1f} MB resumable upload")
    base = f"https://graph-video.facebook.com/v21.0/{FB_PAGE_ID}/videos"
    out = _curl(["-F", "upload_phase=start", "-F", f"file_size={size}",
                 "-F", f"access_token={tok}", base])
    d = json.loads(out or "{}")
    if d.get("error") or not d.get("upload_session_id"):
        raise RuntimeError(f"facebook start: {out[:200]}")
    sid, vid = d["upload_session_id"], d.get("video_id")
    start, end = int(d.get("start_offset", 0)), int(d.get("end_offset", 0))
    with open(video_path, "rb") as f:
        data = f.read()
    while start < size:
        chunk = data[start:end] if end > start else data[start:start+4194304]
        tmp = video_path + ".chunk"
        open(tmp, "wb").write(chunk)
        out = _curl(["-F", "upload_phase=transfer",
                     "-F", f"upload_session_id={sid}",
                     "-F", f"start_offset={start}",
                     "-F", f"video_file_chunk=@{tmp}",
                     "-F", f"access_token={tok}", base])
        d = json.loads(out or "{}")
        if d.get("error"):
            raise RuntimeError(f"facebook transfer: {out[:200]}")
        start, end = int(d["start_offset"]), int(d["end_offset"])
    out = _curl(["-F", "upload_phase=finish",
                 "-F", f"upload_session_id={sid}",
                 "-F", f"title={meta['title'][:255]}",
                 "-F", f"description={_fb_description(meta)}",
                 "-F", "published=true",
                 "-F", f"access_token={tok}", base])
    print("[post] Facebook finish:", out[:200], "video_id:", vid)
    d = json.loads(out or "{}")
    if d.get("error") or not d.get("success", True):
        raise RuntimeError(f"facebook finish: {out[:200]}")
    # Views: first comment = question + cross links (reply bait)
    try:
        msg = meta.get("engagement_comment") or ""
        if vid and msg:
            out2 = _curl(["-F", f"message={msg}", "-F", f"access_token={tok}",
                          f"https://graph.facebook.com/v21.0/{vid}/comments"])
            print("[post] Facebook first comment:", out2[:160])
    except Exception as e:
        print("[post] Facebook first comment failed (video live):", e)
    return f"ok:{vid}"


YT_QUOTA_PATH = os.path.join(os.path.dirname(__file__), "..", "state",
                             "yt_quota.json")
# Growth fix 2026-12-19: the old guard (6 uploads/day, 2 Shorts/day)
# was based on the pre-2026 API cost (upload = 1,600 of 10,000 units).
# Since June 2026 uploads have their own bucket: 100 uploads/day per
# project. The old guard quota-skipped the Shorts that actually bring
# views (250-1,581) to protect quota for bulletins (0-23 views).
# New caps stay well inside the real limit; env-overridable.
YT_MAX_UPLOADS_DAY = int(os.environ.get("YT_MAX_UPLOADS_DAY", "40"))
YT_MAX_SHORTS_DAY = int(os.environ.get("YT_MAX_SHORTS_DAY", "30"))

def _yt_quota_state():
    try:
        from zoneinfo import ZoneInfo
        today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    except Exception:
        today = (datetime.now(timezone.utc) - timedelta(hours=8)).date().isoformat()
    try:
        st = json.load(open(YT_QUOTA_PATH))
    except Exception:
        st = {}
    if st.get("date_pt") != today:
        st = {"date_pt": today, "uploads": 0, "shorts": 0}
    return st

def _yt_quota_record(mode):
    st = _yt_quota_state()
    st["uploads"] = st.get("uploads", 0) + 1
    if mode == "shorts":
        st["shorts"] = st.get("shorts", 0) + 1
    os.makedirs(os.path.dirname(YT_QUOTA_PATH), exist_ok=True)
    json.dump(st, open(YT_QUOTA_PATH, "w"), indent=1)
    print(f"[post] YouTube quota {st['date_pt']}: "
          f"{st['uploads']}/{YT_MAX_UPLOADS_DAY} uploads, "
          f"{st['shorts']}/{YT_MAX_SHORTS_DAY} shorts")

def youtube(meta, video_path):
    cid, sec, ref = (os.environ.get(k) for k in
                     ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET",
                      "YOUTUBE_REFRESH_TOKEN"))
    if not (cid and sec and ref):
        print("[post] YouTube skipped: OAuth secrets not set"); return "skipped"
    mode = meta.get("mode", "")
    st = _yt_quota_state()
    # Shorts priority: a Short is NEVER skipped to protect bulletin
    # quota — Shorts are the discovery surface. Only the Shorts cap
    # itself (30/day, far above hourly cadence) can hold a Short.
    if mode == "shorts":
        blocked = st.get("shorts", 0) >= YT_MAX_SHORTS_DAY
    else:
        blocked = st.get("uploads", 0) >= YT_MAX_UPLOADS_DAY
    if blocked:
        print(f"[post] YouTube skipped: daily quota guard "
              f"({st.get('uploads',0)}/{YT_MAX_UPLOADS_DAY} uploads, "
              f"{st.get('shorts',0)}/{YT_MAX_SHORTS_DAY} shorts "
              f"aj {st['date_pt']} PT) — Facebook/Telegram cholbe")
        return "skipped:quota"
    import urllib.request, urllib.parse
    data = urllib.parse.urlencode({
        "client_id": cid, "client_secret": sec, "refresh_token": ref,
        "grant_type": "refresh_token"}).encode()
    tok = json.loads(urllib.request.urlopen(
        "https://oauth2.googleapis.com/token", data=data, timeout=60).read())
    access = tok["access_token"]
    body = {"snippet": {"title": meta["title"][:100],
                        "description": description_with_credits(meta)[:4900],
                        "tags": meta.get("tags", [])[:30],
                        "categoryId": "25", "defaultLanguage": "bn"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    # resumable upload session
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos"
        "?uploadType=resumable&part=snippet,status",
        data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {access}",
                 "Content-Type": "application/json",
                 "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(os.path.getsize(video_path))})
    session = urllib.request.urlopen(req, timeout=60).headers["Location"]
    with open(video_path, "rb") as f:
        payload = f.read()
    req2 = urllib.request.Request(session, data=payload, method="PUT",
        headers={"Content-Type": "video/mp4"})
    resp = json.loads(urllib.request.urlopen(req2, timeout=900).read())
    vid = resp.get("id")
    print(f"[post] YouTube uploaded https://youtu.be/{vid}")
    if vid:
        _yt_quota_record(mode)
    thumb = meta.get("thumbnail")
    if vid and thumb and os.path.exists(os.path.join(os.path.dirname(video_path), thumb)):
        try:
            tp = os.path.join(os.path.dirname(video_path), thumb)
            req3 = urllib.request.Request(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
                data=open(tp, "rb").read(), method="POST",
                headers={"Authorization": f"Bearer {access}",
                         "Content-Type": "image/jpeg"})
            urllib.request.urlopen(req3, timeout=120)
        except Exception as e:
            print("[post] YouTube thumbnail failed (video live ache):", e)
    try:
        msg = meta.get("engagement_comment") or ""
        if vid and msg:
            cbody = {"snippet": {"videoId": vid, "topLevelComment":
                     {"snippet": {"textOriginal": msg}}}}
            reqc = urllib.request.Request(
                "https://www.googleapis.com/youtube/v3/commentThreads?part=snippet",
                data=json.dumps(cbody).encode(), method="POST",
                headers={"Authorization": f"Bearer {access}",
                         "Content-Type": "application/json"})
            urllib.request.urlopen(reqc, timeout=60)
            print("[post] YouTube first comment posted")
    except Exception as e:
        # 403 here = advanced-features gating (pinned comments /
        # external links need verification); log the real API error
        body = ""
        try:
            body = e.read().decode()[:300]
        except Exception:
            pass
        print("[post] YouTube first comment failed (video live):", e, body)
    if vid:
        try:
            _yt_playlist_add(access, meta.get("mode", ""), vid)
        except Exception as e:
            body = ""
            try:
                body = e.read().decode()[:300]
            except Exception:
                pass
            print("[post] YouTube playlist add failed (video live):", e, body)
    return f"ok:{vid}"


# Playlists (growth fix 2026-12-19): auto-add every upload so the
# channel page has browsable shelves. IDs cached in state; created
# via API if missing. NOTE: YouTube Data API has NO pin-comment and
# NO end-screen endpoint — those remain Studio-only (reported).
YT_PLAYLISTS = {"world": "আন্তর্জাতিক খবর", "desher": "দেশের খবর",
                "shorts": "আজকের খবর", "sunday": "আজকের খবর",
                "live": "লাইভ"}
YT_PLAYLIST_STATE = os.path.join(os.path.dirname(__file__), "..",
                                 "state", "yt_playlists.json")

def _yt_api(access, method, url, body=None):
    import urllib.request
    req = urllib.request.Request(
        url, data=json.dumps(body).encode() if body else None,
        method=method,
        headers={"Authorization": f"Bearer {access}",
                 "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read() or "{}")

def _yt_playlist_add(access, mode, vid):
    title = YT_PLAYLISTS.get(mode)
    if not title:
        return
    try:
        cache = json.load(open(YT_PLAYLIST_STATE))
    except Exception:
        cache = {}
    pid = cache.get(title)
    if not pid:
        mine = _yt_api(access, "GET",
            "https://www.googleapis.com/youtube/v3/playlists"
            "?part=snippet&mine=true&maxResults=50")
        for pl in mine.get("items", []):
            cache[pl["snippet"]["title"]] = pl["id"]
        pid = cache.get(title)
    if not pid:
        created = _yt_api(access, "POST",
            "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status",
            {"snippet": {"title": title,
                         "description": "Uronto Bangla — আজকের খবর, বাংলা নিউজ, ajker khobor"},
             "status": {"privacyStatus": "public"}})
        pid = created.get("id")
        if pid:
            cache[title] = pid
            print(f"[post] YouTube playlist created: {title}")
    if not pid:
        print("[post] YouTube playlist: no id for", title); return
    os.makedirs(os.path.dirname(YT_PLAYLIST_STATE), exist_ok=True)
    json.dump(cache, open(YT_PLAYLIST_STATE, "w"), ensure_ascii=False, indent=1)
    _yt_api(access, "POST",
        "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet",
        {"snippet": {"playlistId": pid,
                     "resourceId": {"kind": "youtube#video", "videoId": vid}}})
    print(f"[post] YouTube playlist add OK: {title}")


def telegram_card(meta, photo_path):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        print("[post] Telegram card skipped: secret not set"); return "skipped"
    out = _curl(["-F", "chat_id=@urontobangla", "-F", f"photo=@{photo_path}",
                 "-F", f"caption={meta.get('description','')[:1024]}",
                 f"https://api.telegram.org/bot{tok}/sendPhoto"])
    print("[post] Telegram card:", out[:200])
    if not json.loads(out or "{}").get("ok"):
        raise RuntimeError(f"telegram card: {out[:200]}")
    return "ok"


def facebook_card(meta, photo_path):
    # short hook caption for reach; credits appended
    tok = (os.environ.get("FACEBOOK_PAGE_TOKEN") or "").strip().strip(chr(34)).strip(chr(39))
    if not tok:
        print("[post] Facebook card skipped: secret not set"); return "skipped"
    out = _curl(["-F", f"source=@{photo_path}",
                 "-F", f"caption={meta.get('description','')}",
                 "-F", f"access_token={tok}",
                 f"https://graph.facebook.com/v21.0/{FB_PAGE_ID}/photos"])
    print("[post] Facebook card:", out[:200])
    if json.loads(out or "{}").get("error"):
        raise RuntimeError(f"facebook card: {out[:200]}")
    return "ok"


def _tg_send(tok, method, payload):
    out = _curl(["-H", "Content-Type: application/json",
                 "-d", json.dumps(payload, ensure_ascii=False),
                 f"https://api.telegram.org/bot{tok}/{method}"])
    d = json.loads(out or "{}")
    if not d.get("ok"):
        raise RuntimeError(f"telegram {method}: {out[:200]}")
    return d["result"]


def telegram_long(meta, _path=None):
    """Full Bangla article text post + Telegraph Instant View +
    pinned summary + inline buttons. Split >4096 chars."""
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        print("[post] Telegram long text skipped: secret not set"); return "skipped"
    items = meta.get("items") or []
    if not items:
        print("[post] Telegram long text: no items"); return "skipped"
    mode = meta.get("mode", "world")
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    tg_url = telegram_text.telegraph_page(items, mode, now)
    # pinned summary first
    try:
        msg = _tg_send(tok, "sendMessage", {
            "chat_id": telegram_text.CHANNEL,
            "text": telegram_text.summary_html(items, mode, now),
            "parse_mode": "HTML", "disable_notification": True,
            "link_preview_options": {"is_disabled": True}})
        _tg_send(tok, "pinChatMessage", {
            "chat_id": telegram_text.CHANNEL, "message_id": msg["message_id"],
            "disable_notification": True})
        print("[post] Telegram summary pinned")
    except Exception as e:
        print("[post] Telegram pin failed (bot admin pin permission?):", e)
    # full article, split, buttons on last chunk
    chunks = telegram_text.split_html(
        telegram_text.article_html(items, mode, now, meta.get("title", "")))
    for i, chunk in enumerate(chunks):
        payload = {"chat_id": telegram_text.CHANNEL, "text": chunk,
                   "parse_mode": "HTML",
                   "link_preview_options": {"is_disabled": True}}
        if i == len(chunks) - 1:
            payload["reply_markup"] = telegram_text.inline_buttons(tg_url)
        _tg_send(tok, "sendMessage", payload)
    print(f"[post] Telegram long article OK ({len(chunks)} message)")
    return "ok"


PLATFORMS = {"telegram": telegram, "facebook": facebook, "youtube": youtube}
CARD_PLATFORMS = {"telegram_card": telegram_card, "facebook_card": facebook_card}


def post_all(meta, outdir):
    if control and not control.on("posting"):
        print("[post] Admin panel: posting OFF"); return {"panel_off": True}
    if backup.kill_switch_on():
        print("[post] KILL SWITCH on — post bondho")
        return {"kill_switch": True}
    backup.check_tokens()  # expired hole alert, post theme thakbe na
    video_path = os.path.join(outdir, meta["video"])
    results = {}
    for name, fn in PLATFORMS.items():
        if control and not control.on(name):
            results[name]="panel_off"; continue
        try:
            results[name] = fn(meta, video_path)
        except Exception as e:
            results[name] = f"failed: {e}"
            backup.enqueue(name, meta, e, video_path=os.path.abspath(video_path))
    # viral news cards: FB portrait (1080x1350) + Telegram square (1080x1080)
    for c in meta.get("cards", []):
        for name, fn, key in (("facebook_card", facebook_card, "portrait"),
                              ("telegram_card", telegram_card, "square")):
            path = os.path.join(outdir, c[key])
            cmeta = {"title": c["title"], "description": c["caption"],
                     "video": c[key], "mode": meta.get("mode", "")}
            try:
                results[f"{name}:{c[key]}"] = fn(cmeta, path)
            except Exception as e:
                results[f"{name}:{c[key]}"] = f"failed: {e}"
                backup.enqueue(name, cmeta, e, video_path=os.path.abspath(path))
    # Telegram long article text (full Bangla news + Instant View + pin)
    try:
        results["telegram_long"] = telegram_long(meta)
    except Exception as e:
        results["telegram_long"] = f"failed: {e}"
        backup.enqueue("telegram_long", meta, e,
                       video_path=os.path.abspath(video_path))
    print("[post] results:", results)
    return results


def retry_due():
    """Retry queue er due entry gulo abar try. Video file na thakle
    entry pending thake + alert (Actions artifact theke manual post)."""
    if backup.kill_switch_on():
        print("[retry] KILL SWITCH on"); return
    q = backup.load_queue()
    changed = False
    for e in backup.due_entries(q):
        vp = e.get("video_path") or ""
        if not vp or not os.path.exists(vp):
            print(f"[retry] {e['platform']} {e['video']}: video file nai "
                  f"(artifact run {e.get('artifact_hint') or '?'} theke nao)")
            backup.alert("retry-no-video",
                         f"{e['platform']} retry: {e['video']} file nai. "
                         f"GitHub Actions artifact theke download kore manual post koro.")
            continue
        meta = {"title": e["title"], "description": e.get("description", ""),
                "clip_credits": e.get("clip_credits", []),
                "video": e["video"], "mode": e.get("mode", "world"),
                "items": e.get("items", [])}
        try:
            if e["platform"] == "telegram_long":
                res = telegram_long(meta)
                if str(res).startswith("skipped"):
                    print("[retry] telegram_long secret nai, pending thaklo")
                    continue
                backup.mark_attempt(e, True); changed = True
                print("[retry] telegram_long OK"); continue
            fn = PLATFORMS.get(e["platform"]) or CARD_PLATFORMS[e["platform"]]
            res = fn(meta, vp)
            if str(res).startswith("skipped"):
                print(f"[retry] {e['platform']} secret nai, pending thaklo")
                continue
            backup.mark_attempt(e, True)
            print(f"[retry] {e['platform']} {e['video']} OK")
        except Exception as ex:
            backup.mark_attempt(e, False, ex)
            print(f"[retry] {e['platform']} fail ({e['attempts']}): {ex}")
        changed = True
    if changed:
        backup.save_queue(q)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--retry":
        retry_due(); sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--check-tokens":
        print(json.dumps(backup.check_tokens(), indent=1)); sys.exit(0)
    outdir = sys.argv[1] if len(sys.argv) > 1 else "out"
    meta = json.load(open(os.path.join(outdir, "result.json")))
    if not meta.get("built"):
        print("[post] nothing built"); sys.exit(0)
    post_all(meta, outdir)
