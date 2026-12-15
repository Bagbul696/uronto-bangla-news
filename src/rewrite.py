#!/usr/bin/env python3
"""AI summary rewrite with template fallback (backup chain).
Primary (optional): Cloudflare Workers AI if CF_ACCOUNT_ID + CF_AI_TOKEN
secrets set. Any error/timeout/no-secret -> original summary (template).
Posting never stops because AI is down. Salam greeting always stripped."""
import json, os, re, urllib.request

SALAM = ["আসসালামু আলাইকুম", "আসসালামুআলাইকুম", "সালাম"]


def _strip_salam(text):
    for s in SALAM:
        text = text.replace(s, "")
    return re.sub(r"\s+", " ", text).strip(" ।,") + ("।" if text.strip() else "")


def rewrite(summary):
    summary = (summary or "").strip()
    if not summary:
        return summary
    acct = os.environ.get("CF_ACCOUNT_ID")
    tok = os.environ.get("CF_AI_TOKEN")
    if acct and tok:
        try:
            url = (f"https://api.cloudflare.com/client/v4/accounts/{acct}"
                   "/ai/run/@cf/meta/llama-3.1-8b-instruct")
            body = json.dumps({"messages": [
                {"role": "system", "content":
                 "Rewrite this Bangla news summary in 2 short sentences for a "
                 "news bulletin voiceover. Bangla script only. No greeting, "
                 "no salam. Keep all facts and numbers exact."},
                {"role": "user", "content": summary}]}).encode()
            req = urllib.request.Request(url, data=body, headers={
                "Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read().decode())
            out = ((d.get("result") or {}).get("response") or "").strip()
            if len(out) > 20:
                print("[rewrite] Workers AI OK")
                return _strip_salam(out)
            print("[rewrite] AI empty -> template fallback")
        except Exception as e:
            print("[rewrite] AI failed -> template fallback:", e)
    return _strip_salam(summary)

SOURCE_NAMES = ["বিবিসি বাংলা", "বিবিসি", "BBC Bangla", "BBC", "প্রথম আলো",
                "Prothom Alo", "জাগো নিউজ", "JagoNews24", "আল জাজিরা",
                "Al Jazeera", "ডেইলি স্টার", "Daily Star", "বর্তমান পত্রিকা",
                "এই সময়", "সংবাদ প্রতিদিন", "এবিপি আনন্দ", "ABP Ananda",
                "নিউজ18 বাংলা", "News18 Bangla", "আনন্দবাজার", "Anandabazar",
                "কলকাতা 24x7", "Kolkata24x7", "জি ২৪ ঘণ্টা", "Zee 24 Ghanta"]

def strip_source_mentions(text):
    """Bagbul rule: source attribution nowhere. Drop sentences naming
    a source outlet from summary text."""
    if not text:
        return text
    parts = re.split(r"(?<=[।.!?])\s+", text)
    kept = [p for p in parts if not any(n in p for n in SOURCE_NAMES)]
    out = " ".join(kept).strip()
    return out if out else ""
