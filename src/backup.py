#!/usr/bin/env python3
"""Backup / resilience layer for Uronto Bangla (Bagbul: "Backup Plan Rakhba").

- Kill switch: env URONTO_KILL=1 or file state/KILL_SWITCH -> build/post stop.
- Alerts: Telegram alert chat if secrets set, else state/alerts.jsonl + log.
  Alerting NEVER raises (a broken alert must not break the pipeline).
- Retry queue: state/retry_queue.json for failed posts; post.py --retry
  re-attempts entries whose video file still exists, else keeps + alerts
  (video artifact on GitHub Actions is the manual-repost source).
- Token health checks: Telegram getMe, Facebook page token probe,
  YouTube refresh-token exchange. Expired token -> alert, other platforms
  still post.
- Weekly backup bundle: zip of state/ + data/ + config (no secrets).
See BACKUP.md for the failure table (ki hole ki hobe, owner ki korbe).
"""
import json, os, sys, urllib.parse, urllib.request, zipfile
from datetime import datetime, timezone, timedelta

ROOT = os.path.join(os.path.dirname(__file__), "..")
STATE = os.path.join(ROOT, "state")
QUEUE_PATH = os.path.join(STATE, "retry_queue.json")
ALERTS_PATH = os.path.join(STATE, "alerts.jsonl")
KILL_PATH = os.path.join(STATE, "KILL_SWITCH")
MAX_ATTEMPTS = 5
BACKOFF_MIN = [30, 120, 360, 720, 1440]  # minutes before next retry


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def kill_switch_on():
    if os.environ.get("URONTO_KILL") == "1":
        return True
    return os.path.exists(KILL_PATH)


def alert(kind, message):
    """Record + (if configured) Telegram-send an alert. Never raises."""
    line = {"ts": now_iso(), "kind": kind, "message": str(message)[:500]}
    print(f"[alert:{kind}] {line['message']}")
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(ALERTS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception as e:
        print("[alert] could not write alerts.jsonl:", e)
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("TELEGRAM_ALERT_CHAT_ID")
    if tok and chat:
        try:
            data = urllib.parse.urlencode(
                {"chat_id": chat, "text": f"⚠️ Uronto Bangla [{kind}] {line['message']}"}
            ).encode()
            urllib.request.urlopen(
                f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=15)
        except Exception as e:
            print("[alert] telegram alert failed:", e)
    return line


# ---------------- retry queue ----------------

def load_queue():
    try:
        q = json.load(open(QUEUE_PATH, encoding="utf-8"))
        return q if isinstance(q, list) else []
    except Exception:
        return []


def save_queue(q):
    os.makedirs(STATE, exist_ok=True)
    json.dump(q, open(QUEUE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def enqueue(platform, meta, error, video_path=None):
    """Queue a failed post for retry. Dedupes same platform+video."""
    q = load_queue()
    vid = meta.get("video", "")
    for e in q:
        if e.get("platform") == platform and e.get("video") == vid and e.get("status") == "pending":
            e["last_error"] = str(error)[:300]
            save_queue(q)
            return e
    entry = {
        "id": f"{platform}-{vid}-{int(datetime.now(timezone.utc).timestamp())}",
        "platform": platform,
        "video": vid,
        "video_path": video_path or "",
        "title": meta.get("title", ""),
        "description": meta.get("description", ""),
        "clip_credits": meta.get("clip_credits", []),
        "thumbnail": meta.get("thumbnail", ""),
        "mode": meta.get("mode", ""),
        "items": meta.get("items", []),
        "attempts": 0,
        "status": "pending",
        "created": now_iso(),
        "next_retry": now_iso(),
        "last_error": str(error)[:300],
        "artifact_hint": os.environ.get("GITHUB_RUN_ID", ""),
    }
    q.append(entry)
    save_queue(q)
    alert("post-queued", f"{platform} post failed, retry queue te gelo: {entry['last_error']}")
    return entry


def due_entries(q=None):
    q = load_queue() if q is None else q
    now = datetime.now(timezone.utc)
    out = []
    for e in q:
        if e.get("status") != "pending":
            continue
        try:
            due = datetime.fromisoformat(e["next_retry"])
        except Exception:
            due = now
        if due <= now:
            out.append(e)
    return out


def mark_attempt(entry, ok, error=""):
    entry["attempts"] = entry.get("attempts", 0) + 1
    entry["last_try"] = now_iso()
    if ok:
        entry["status"] = "done"
        entry["done_at"] = now_iso()
    else:
        entry["last_error"] = str(error)[:300]
        if entry["attempts"] >= MAX_ATTEMPTS:
            entry["status"] = "dead"
            alert("post-dead",
                  f"{entry['platform']} {entry['video']} {MAX_ATTEMPTS} bar fail. "
                  f"Manual post lagbe (Actions artifact theke video nao). Error: {entry['last_error']}")
        else:
            mins = BACKOFF_MIN[min(entry["attempts"] - 1, len(BACKOFF_MIN) - 1)]
            entry["next_retry"] = (datetime.now(timezone.utc) + timedelta(minutes=mins)).isoformat()
    return entry


# ---------------- token health ----------------

def _get_json(url, timeout=15, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "UrontoBanglaNews/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def check_tokens():
    """Returns {platform: 'ok'|'missing'|'expired'|'error: ...'}. Alerts on expired."""
    out = {}
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        out["telegram"] = "missing"
    else:
        try:
            d = _get_json(f"https://api.telegram.org/bot{tok}/getMe")
            out["telegram"] = "ok" if d.get("ok") else "expired"
        except Exception as e:
            out["telegram"] = "expired" if "401" in str(e) or "404" in str(e) else f"error: {e}"
    ftok = (os.environ.get("FACEBOOK_PAGE_TOKEN") or "").strip().strip(chr(34)).strip(chr(39))
    if not ftok:
        out["facebook"] = "missing"
    else:
        try:
            d = _get_json("https://graph.facebook.com/v21.0/me?fields=id&access_token="
                          + urllib.parse.quote(ftok))
            out["facebook"] = "ok" if d.get("id") else "expired"
        except Exception as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")  # HTTPError body
            except Exception:
                pass
            out["facebook"] = "expired" if ('"code":190' in body or "OAuthException" in body) else f"error: {e}"
    cid = os.environ.get("YOUTUBE_CLIENT_ID")
    csec = os.environ.get("YOUTUBE_CLIENT_SECRET")
    rtok = os.environ.get("YOUTUBE_REFRESH_TOKEN")
    if not (cid and csec and rtok):
        out["youtube"] = "missing"
    else:
        try:
            data = urllib.parse.urlencode({
                "client_id": cid, "client_secret": csec,
                "refresh_token": rtok, "grant_type": "refresh_token"}).encode()
            d = _get_json("https://oauth2.googleapis.com/token", data=data)
            out["youtube"] = "ok" if d.get("access_token") else "expired"
        except Exception as e:
            out["youtube"] = "expired" if "400" in str(e) or "401" in str(e) else f"error: {e}"
    for platform, status in out.items():
        if status == "expired":
            alert("token-expired",
                  f"{platform} token expired/invalid. Notun token bosate hobe "
                  f"(BACKUP.md dekho). Baki platform post cholbe.")
    print("[backup] token health:", out)
    return out


# ---------------- weekly backup bundle ----------------

BACKUP_GLOBS = ["state", "data"]
BACKUP_FILES = ["README.md", "BACKUP.md", "requirements.txt",
                "worker/wrangler.toml", "data/affiliate_pool.json"]


def make_backup_zip(dest):
    """Zip state+data+config (never secrets — none live in repo)."""
    added = []
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for d in BACKUP_GLOBS:
            base = os.path.join(ROOT, d)
            for dirpath, _dirs, files in os.walk(base):
                for fn in files:
                    p = os.path.join(dirpath, fn)
                    arc = os.path.relpath(p, ROOT)
                    z.write(p, arc)
                    added.append(arc)
        for rel in BACKUP_FILES:
            p = os.path.join(ROOT, rel)
            if os.path.exists(p) and rel not in added:
                z.write(p, rel)
                added.append(rel)
    print(f"[backup] zip {dest}: {len(added)} files")
    return added


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "check-tokens":
        print(json.dumps(check_tokens(), indent=1))
    elif cmd == "zip":
        dest = sys.argv[2] if len(sys.argv) > 2 else "uronto-backup.zip"
        make_backup_zip(dest)
    elif cmd == "kill-on":
        os.makedirs(STATE, exist_ok=True)
        open(KILL_PATH, "w").write(now_iso())
        print("kill switch ON (state/KILL_SWITCH) — commit korle system bondho")
    elif cmd == "kill-off":
        if os.path.exists(KILL_PATH):
            os.remove(KILL_PATH)
        print("kill switch OFF")
    else:
        q = load_queue()
        print(json.dumps({
            "kill_switch": kill_switch_on(),
            "queue_pending": sum(1 for e in q if e.get("status") == "pending"),
            "queue_dead": sum(1 for e in q if e.get("status") == "dead"),
            "queue_total": len(q),
        }, indent=1))
