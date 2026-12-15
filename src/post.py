#!/usr/bin/env python3
"""Posting stubs behind secrets. Without secrets: skip cleanly, never fail build.
Secrets (GitHub Actions): TELEGRAM_BOT_TOKEN, FACEBOOK_PAGE_TOKEN,
YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN."""
import json, os, sys, urllib.request

def telegram(meta, outdir):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        print("[post] Telegram skipped: TELEGRAM_BOT_TOKEN secret not set"); return
    # sendVideo multipart via curl for simplicity
    import subprocess
    r = subprocess.run(["curl", "-s", "-F", "chat_id=@urontobangla",
                        "-F", f"video=@{os.path.join(outdir, meta['video'])}",
                        "-F", f"caption={meta['title']}\nhttps://t.me/urontobangla",
                        f"https://api.telegram.org/bot{tok}/sendVideo"],
                       capture_output=True, text=True)
    print("[post] Telegram:", r.stdout[:200])

def facebook(meta, outdir):
    tok = os.environ.get("FACEBOOK_PAGE_TOKEN")
    if not tok:
        print("[post] Facebook skipped: FACEBOOK_PAGE_TOKEN secret not set"); return
    import subprocess
    r = subprocess.run(["curl", "-s", "-F", f"source=@{os.path.join(outdir, meta['video'])}",
                        "-F", f"title={meta['title']}", "-F", f"description={meta['description']}",
                        "-F", f"access_token={tok}",
                        "https://graph.facebook.com/v21.0/1482340651635075/videos"],
                       capture_output=True, text=True)
    print("[post] Facebook:", r.stdout[:200])

def youtube(meta, outdir):
    if not os.environ.get("YOUTUBE_REFRESH_TOKEN"):
        print("[post] YouTube skipped: YOUTUBE_* secrets not set"); return
    print("[post] YouTube: OAuth secrets present — upload step to enable in Phase 2")

if __name__ == "__main__":
    outdir = sys.argv[1] if len(sys.argv) > 1 else "out"
    meta = json.load(open(os.path.join(outdir, "result.json")))
    if not meta.get("built"):
        print("[post] nothing built"); sys.exit(0)
    telegram(meta, outdir); facebook(meta, outdir); youtube(meta, outdir)
