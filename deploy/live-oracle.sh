#!/usr/bin/env bash
# Oracle Cloud Always-Free VM route (optional upgrade from GitHub
# Actions): true always-on box, 11h sessions (YouTube archive
# limit), systemd auto-restart. Owner steps first: create Oracle
# account (card verification), launch Always-Free A1 VM (Ubuntu),
# SSH in, then run this script. Stream key goes in the env file
# below on the VM only — never in chat or git.
set -euo pipefail
sudo apt-get update -qq
sudo apt-get install -y -qq ffmpeg fonts-noto-core fonts-dejavu-core \
  python3 python3-pip git
cd /opt
[ -d uronto-bangla-news ] || sudo git clone \
  https://github.com/Bagbul696/uronto-bangla-news.git
cd uronto-bangla-news
sudo git pull
sudo pip3 install -q --break-system-packages -r requirements.txt
sudo install -d -m 700 /etc/uronto
if [ ! -f /etc/uronto/live.env ]; then
  echo "YOUTUBE_STREAM_KEY=PASTE_KEY_HERE" | sudo tee /etc/uronto/live.env >/dev/null
  sudo chmod 600 /etc/uronto/live.env
  echo ">> Edit /etc/uronto/live.env with the real stream key, then:"
  echo ">> sudo systemctl enable --now uronto-live"
fi
sudo tee /etc/systemd/system/uronto-live.service >/dev/null <<'UNIT'
[Unit]
Description=Uronto Bangla YouTube Live (fresh news)
After=network-online.target
Wants=network-online.target
[Service]
WorkingDirectory=/opt/uronto-bangla-news
EnvironmentFile=/etc/uronto/live.env
ExecStartPre=/usr/bin/git -C /opt/uronto-bangla-news pull --ff-only
ExecStart=/usr/bin/python3 src/live.py --max-minutes 660 --max-items 6
Restart=always
RestartSec=30
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
echo "Done. Start with: sudo systemctl enable --now uronto-live"
