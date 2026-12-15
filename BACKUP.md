# Uronto Bangla — Backup Plan (Bagbul: "Backup Plan Rakhba")

System nije nije backup route e chole. Ekta jinis fail korle video/post
theme thakbe na — niche table e **ki hole ki hobe, owner ki korbe**.

## Failure table

| Ki holo | System nije ki korbe | Owner (Bagbul) ki korbe |
|---|---|---|
| Edge voice fail | Piper speaker 0 (final voice) diye banabe | Kichu na |
| Piper model download fail | 3 bar retry, tarpor build fail + alert, workflow ekbar retry | Alert ele Muse ke bolo |
| Voice processing (rubberband) fail | Raw Piper voice use hobe | Kichu na |
| Stock clip (Pexels) fail | Wikimedia free clip, setao fail hole graphic card | Kichu na (Pexels key dile clip valo hobe) |
| AI rewrite fail / AI nai | Template summary diye script hobe | Kichu na |
| Ekta RSS source down | Baki 5 source diye cholbe, backup URL o try hobe | Kichu na |
| Sob RSS down | Last-good cache (`state/feed_cache.json`) theke khobor, dedupe shoho | Kichu na, porer slot e thik hobe |
| Khobor kom / 2-source mile nai | Video banabe na (bhul khobor na), porer slot e try | Kichu na |
| GitHub Actions schedule deri | Cloudflare timer worker dispatch korbe (deploy hole) | Timer deploy er jonno GitHub PAT lagbe (one-time) |
| Actions build fail | 60s por **ekbar auto retry**, tao fail hole alert + artifact e result.json | Alert ele Muse ke bolo |
| YouTube post fail | Telegram + Facebook post hobe, YouTube retry queue te jabe | Kichu na |
| Jekono post fail | `state/retry_queue.json` e queue, hourly retry (30m→2h→6h→12h→24h, max 5) | Kichu na |
| Retry 5 bar fail (dead) | Alert asbe | Actions artifact theke video download kore manual post, ba Muse ke bolo |
| Retry te video file nai | Alert asbe, entry pending thakbe | Artifact theke video niye manual post |
| Token expired (FB/Telegram/YouTube) | Alert asbe, baki platform post cholbe, failed ta queue te | Notun token bosao (niche dekho) |
| Secret bosano nai | Sei platform skip, video artifact e thakbe | Secret bosale auto post shuru |
| State file noshto | Dedupe reset hote pare (purono khobor abar aste pare ekbar) | Weekly backup theke restore (niche) |
| GitHub repo/account problem | Local mirror theke abar push (niche) | Muse ke bolo |

## Alert kothay asbe
- `TELEGRAM_ALERT_CHAT_ID` secret bosale Telegram e alert message asbe
  (bot ke age nijer chat e /start korte hobe, chat id @userinfobot diye pawa jay).
- Na bosale alert `state/alerts.jsonl` file e joma thakbe (repo te commit hoy).

## Kill switch (sob bondho korte hole)
1. Repo te `state/KILL_SWITCH` file baniye commit koro, **ba**
2. Actions secret/variable `URONTO_KILL=1` bosao.
Build + post dutai bondho. Chalu korte file delete / variable 0.
Local: `python3 src/backup.py kill-on` / `kill-off` (commit korte hobe).

## Manual run (nije chalate chaile)
- GitHub → repo → **Actions** → "Uronto Bangla Bulletin" → **Run workflow**
  → mode `world`/`desher`/`shorts`, max_items → Run.
- Shorts: "Uronto Bangla Shorts" → Run workflow.
- Backup ekhoni: "Uronto Bangla Weekly Backup" → Run workflow.
- Local computer e: `python3 src/main.py --mode world --max-items 8 --out out`
  tarpor `python3 src/post.py out` (secret env e thakle post hobe).

## Data backup + restore
- Proti run e state commit hoy: `state/used.json` (dedupe),
  `state/retry_queue.json`, `state/alerts.jsonl`,
  `state/performance.jsonl`, `state/feed_cache.json`.
- **Weekly** (Monday 10:00 IST) `backup.yml`: state+data+config zip →
  Actions artifact (90 din) + GitHub Release `backup-YYYYMMDD`.
  Secret kokhono backup e thake na (secret sudhu GitHub Secrets e).
- Restore: Release theke zip download → `state/` + `data/` folder repo te
  replace kore commit. Bas, system sekhan theke cholbe.
- Local mirror: `git clone https://github.com/Bagbul696/uronto-bangla-news`
  majhe majhe `git pull` kore rakho — repo hariye gele ekhan theke abar push.

## Token notun bosano (expired alert ele)
- Telegram: @BotFather → /mybots → bot → API Token → GitHub repo →
  Settings → Secrets → Actions → `TELEGRAM_BOT_TOKEN` update.
- Facebook: Meta app theke long-lived Page token → secret
  `FACEBOOK_PAGE_TOKEN` update.
- YouTube: Google Cloud OAuth refresh token → secret
  `YOUTUBE_REFRESH_TOKEN` update.
Token bosale queue te thaka post porer hourly retry te nijei jabe.

## Audio (news sound) — level guarantee
Intro sting, prottek khobore breaking alert + whoosh, background bed
voice er niche shona jay emon level e mix kora (bed mean ≈ −28dB,
voice ≈ −15dB). `src/audio.py` + `src/main.py` mix level change korle
ffmpeg volumedetect diye segment check korte hobe.
