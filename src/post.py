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

FB_PAGE_ID = "1482340651635075"  # Uronto Bangla


def _curl(args):
    r = subprocess.run(["curl", "-s"] + args, capture_output=True, text=True, timeout=600)
    return r.stdout


def telegram(meta, video_path):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        print("[post] Telegram skipped: secret not set"); return "skipped"
    out = _curl(["-F", "chat_id=@urontobangla", "-F", f"video=@{video_path}",
                 "-F", f"caption={meta['title']}\nhttps://t.me/urontobangla",
                 f"https://api.telegram.org/bot{tok}/sendVideo"])
    print("[post] Telegram:", out[:200])
    d = json.loads(out or "{}")
    if not d.get("ok"):
        raise RuntimeError(f"telegram: {out[:200]}")
    return "ok"


def facebook(meta, video_path):
    tok = os.environ.get("FACEBOOK_PAGE_TOKEN")
    if not tok:
        print("[post] Facebook skipped: secret not set"); return "skipped"
    out = _curl(["-F", f"source=@{video_path}", "-F", f"title={meta['title']}",
                 "-F", f"description={meta.get('description','')}",
                 "-F", f"access_token={tok}",
                 f"https://graph.facebook.com/v21.0/{FB_PAGE_ID}/videos"])
    print("[post] Facebook:", out[:200])
    d = json.loads(out or "{}")
    if d.get("error"):
        raise RuntimeError(f"facebook: {out[:200]}")
    return "ok"


def youtube(meta, video_path):
    if not os.environ.get("YOUTUBE_REFRESH_TOKEN"):
        print("[post] YouTube skipped: secrets not set"); return "skipped"
    # Upload code Phase 2 — queue kore rakha hoy jate hariye na jay.
    raise RuntimeError("youtube upload Phase 2 pending (queued, hariye jabe na)")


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
    tok = os.environ.get("FACEBOOK_PAGE_TOKEN")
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


PLATFORMS = {"telegram": telegram, "facebook": facebook, "youtube": youtube}
CARD_PLATFORMS = {"telegram_card": telegram_card, "facebook_card": facebook_card}


def post_all(meta, outdir):
    if backup.kill_switch_on():
        print("[post] KILL SWITCH on — post bondho")
        return {"kill_switch": True}
    backup.check_tokens()  # expired hole alert, post theme thakbe na
    video_path = os.path.join(outdir, meta["video"])
    results = {}
    for name, fn in PLATFORMS.items():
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
                "video": e["video"]}
        try:
            fn = PLATFORMS.get(e["platform"]) or CARD_PLATFORMS[e["platform"]]
            res = fn(meta, vp)
            if res == "skipped":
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
