#!/usr/bin/env bash
# Katebot Pi setup — the non-interactive parts. Safe to re-run (idempotent).
#
# Cloudflare login / tunnel / Access are interactive (need your account + a
# browser) and are documented separately in docs/CLOUDFLARE_SETUP.md.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

echo "==> Python virtualenv + dependencies"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r server/requirements.txt
echo "    installed: $(.venv/bin/python -c 'import aiohttp,smbus2; print("aiohttp", aiohttp.__version__, "+ smbus2")')"

echo "==> I2C / Romi check"
if command -v i2cdetect >/dev/null 2>&1; then
  if i2cdetect -y 1 2>/dev/null | grep -qiE ' 14( |$)'; then
    echo "    Romi found at 0x14 (good)."
  else
    echo "    WARNING: Romi not found at 0x14 — is it powered on? (driving will not work)"
  fi
fi

echo "==> systemd service"
sudo cp deploy/katebot.service /etc/systemd/system/katebot.service
sudo systemctl daemon-reload
sudo systemctl enable katebot.service >/dev/null 2>&1 || true
sudo systemctl restart katebot.service
sleep 1
sudo systemctl --no-pager --lines=0 status katebot.service | sed -n '1,6p' || true

cat <<EOF

==> Done.
   Local test:   curl -s http://127.0.0.1:8080/api/ice
   Driver page:  http://127.0.0.1:8080/drive   (via the tunnel once set up)
   Robot head:   http://127.0.0.1:8080/head

   Next steps:
     - Cloudflare tunnel + Access + TURN:  docs/CLOUDFLARE_SETUP.md
     - Phone (robot head) setup:           docs/PHONE_SETUP.md
     - Day-to-day operation + safety:      docs/RUNBOOK.md
EOF
