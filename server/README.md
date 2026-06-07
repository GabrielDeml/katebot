# Server (Raspberry Pi backend)

A single aiohttp process. It serves the web UI, relays WebRTC signaling between
the two browsers, mints Cloudflare TURN credentials, and bridges drive commands
to the Romi over I2C with a safety watchdog. It **never touches** the audio/video
media (that goes peer-to-peer). See `../docs/ARCHITECTURE.md`.

```
katebot/
  app.py         # aiohttp wiring, static routes, systemd watchdog, lifecycle
  config.py      # env-driven config (Config.from_env)
  romi.py        # clean Romi 32U4 I2C class (single-threaded use only)
  signaling.py   # GET /ws/signal — 2-peer SDP/ICE relay
  drive.py       # GET /ws/drive — drive cmds -> motors + Pi-side watchdog
  telemetry.py   # battery/encoder poll -> push to drivers
  ice.py         # GET /api/ice — Cloudflare TURN creds (token stays server-side)
```

## Run locally (on the Pi)

```bash
cd /home/gabe/katebot
python -m venv .venv               # if not already created
.venv/bin/pip install -r server/requirements.txt
cd server
../.venv/bin/python -m katebot.app
# -> http://127.0.0.1:8080/drive  and  /head
```

Without TURN env vars set, `/api/ice` returns STUN-only (fine for same-network
testing; cellular/strict-NAT needs TURN — see `../docs/CLOUDFLARE_SETUP.md`).

## Key endpoints
- `GET /` , `GET /drive` — driver page
- `GET /head` — phone "head" page
- `GET /api/ice` — `{ "iceServers": [...] }`
- `GET /ws/signal?room=<name>` — WebRTC signaling relay (2 peers/room)
- `GET /ws/drive` — bidirectional: receives `{type:"drive",v,w}` / `{type:"honk"}`, sends telemetry

## Important invariants
- **All Romi/I2C access goes through the single `i2c_pool` worker** (`max_workers=1`).
  Never call `Romi` methods directly from a coroutine.
- Bind **127.0.0.1** only (Cloudflare terminates TLS). Never `0.0.0.0`.
- Tunable via env (see `../deploy/katebot.env.example`): `KATEBOT_MAX_MOTOR`,
  `KATEBOT_WATCHDOG_MS`, battery calibration, TURN credentials, etc.
