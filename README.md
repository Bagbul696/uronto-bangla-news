# Uronto Bangla News — Auto News System

Whole-world Bangla news, fully automatic, ₹0, runs without any agent.
Telegram: https://t.me/urontobangla

## Schedule (IST)
- 08:00 World News bulletin (long video)
- 13:00 Desher News bulletin (long video)
- 20:00 World News bulletin (long video)
- 22:00 Desher News bulletin (long video)
- Hourly: breaking Shorts check (unlimited)
- Sunday 09:00 IST: Sunday Special long story video (history/mystery/inspirational true story, src/sunday.py + data/sunday_stories.json, rotates weekly) -> YouTube/Facebook/Telegram + website article

## How it works
GitHub Actions (public repo = free minutes) runs the Python pipeline:
RSS (BBC Bangla, Prothom Alo, JagoNews24 + BBC World, Al Jazeera, Daily Star)
→ dedupe → 2-source verification → Bangla script → anchor voice
(Piper speaker 0 final voice, edge-tts opt-in) → PIL news cards →
FFmpeg video (1920x1080 long / 1080x1920 Short) + thumbnail + metadata.
Cloudflare Worker cron (worker/) is the reliable clock that dispatches builds.

## Posting secrets (GitHub Actions Secrets, never in code)
- TELEGRAM_BOT_TOKEN — bot must be admin of @urontobangla
- FACEBOOK_PAGE_TOKEN — long-lived Page token for Uronto Bangla Page
- YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN
Without secrets the pipeline still builds and uploads the video as an artifact.

## Backup plan
Fallback chain, retry queue, kill switch, weekly backup, failure table:
**[BACKUP.md](BACKUP.md)** — ki hole ki hobe, owner ki korbe.
