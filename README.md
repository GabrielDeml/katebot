# Katebot 🤖

A telepresence robot: a **Pololu Romi 32U4** + **Raspberry Pi 5** + an **Android phone**
as the robot's head. From anywhere, the driver can **see, hear, talk, and drive** the robot
through a web page — secured by a **Cloudflare Tunnel + Access**.

- **Two-way audio + video** over WebRTC (the phone shows the driver's face and plays their
  voice; the driver sees and hears the robot). Sub-second latency, peer-to-peer.
- **Low-latency driving** over a WebSocket, with a **Pi-side safety watchdog** that stops
  the robot if the connection drops.
- **The Pi does no video work** — media flows directly between the phone and the driver.
- **Stock Romi firmware** — nothing to re-flash.

## Layout
```
firmware/   Stock Pololu Romi 32U4 firmware + vendored library (reference / reflash only)
server/     Raspberry Pi backend (aiohttp): signaling, drive bridge, TURN creds, telemetry
web/        The two pages: /head (phone) and /drive (driver), vanilla JS + PWA
deploy/     systemd unit, cloudflared config, env template, setup.sh
docs/       ARCHITECTURE, CLOUDFLARE_SETUP, PHONE_SETUP, RUNBOOK
```

## Quickstart
```bash
# 1. Install backend + service (recreates .venv, installs systemd unit)
bash deploy/setup.sh

# 2. Local smoke test
curl -s http://127.0.0.1:8080/api/ice           # -> {"iceServers":[...]}
#   open http://127.0.0.1:8080/drive in a browser on the Pi's network

# 3. Expose + secure it  -> docs/CLOUDFLARE_SETUP.md   (tunnel, Access, TURN)
# 4. Set up the phone     -> docs/PHONE_SETUP.md
# 5. Drive it / safety     -> docs/RUNBOOK.md
```

The robot head opens `https://katebot.<yourdomain>/head`; the driver opens `/drive`. They
meet in the same room (default `?room=kate`).

## How it works
See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**. Short version: the Cloudflare Tunnel
carries the web app + signaling WebSockets; the audio/video goes peer-to-peer (WebRTC,
DTLS-SRTP encrypted) with Cloudflare TURN as the NAT fallback; the Pi relays signaling and
bridges `{forward, turn}` drive commands to the Romi over I2C.

## Safety
The driving watchdog runs on the Pi and stops the motors on connection loss (~350 ms). It
**cannot** stop the robot if the Pi itself dies (stock firmware holds the last command), so
**watch the robot while driving** and keep the Romi power switch reachable. Details and the
optional firmware-watchdog upgrade: **[docs/RUNBOOK.md](docs/RUNBOOK.md)**.

## Credits
Built on Pololu's [pololu-rpi-slave-arduino-library](https://github.com/pololu/pololu-rpi-slave-arduino-library)
(vendored under `firmware/lib/`, see its LICENSE).
