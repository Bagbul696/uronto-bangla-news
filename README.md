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

## YouTube Live (automatic, fresh news)
- `src/live.py` + `.github/workflows/live.yml`: GitHub Actions starts a
  session every 6 hours (05:30/11:30/17:30/23:30 IST, +20 min backup
  queues behind), each streams fresh-news bulletin segments for 5h45m
  to YouTube via RTMP. Builder thread fetches newest verified stories
  while the current segment plays — no looped bulletin; standby
  headlines slate only fills build gaps.
- One owner step: YouTube Studio -> Create -> Go Live -> Stream ->
  persistent stream key -> GitHub secret `YOUTUBE_STREAM_KEY`
  (never in chat/code). Channel live must be enabled (phone
  verification; first enable can take up to 24h).
- Oracle Always-Free VM upgrade: `deploy/live-oracle.sh` (systemd,
  11h sessions, auto-restart) — same `src/live.py`.
- Admin panel Control tab can switch live off (`src/control.py`).
