# Architecture

Katebot is a telepresence robot: a **Pololu Romi 32U4** chassis, a **Raspberry Pi 5**
brain, and an **Android phone** mounted on the front as the robot's "head" (camera,
mic, screen, speaker). The driver (e.g. Kate) opens a web page from anywhere and can
**see, hear, talk, and drive**. Everything is reached through a **Cloudflare Tunnel**
and gated by **Cloudflare Access**.

```
 Driver's browser  ──(Cloudflare Access SSO)──>  cloudflared  ──>  Raspberry Pi (aiohttp)
   /drive                                                            ├ GET /ws/signal  2-peer SDP/ICE relay
     │                                                               ├ GET /api/ice    Cloudflare TURN creds
     │                                                               ├ GET /ws/drive   {v,w} -> motors + watchdog + telemetry
     │                                                               └ static /head /drive
     │                                                                        │ I2C (smbus2, single worker thread)
     │                                                                        ▼
     │                                                               Romi 32U4 (stock firmware, addr 0x14)
     │
     └────────── WebRTC media, DTLS-SRTP, TWO-WAY audio+video ──────────  Phone /head (Chrome / PWA)
                 P2P via STUN; Cloudflare TURN (TLS:443) only if direct fails.
                 Media NEVER flows through the Pi or the tunnel.
```

## Why WebRTC (not RTSP)
RTSP is one-way, buffers 1–3 s, and has no built-in return audio or echo cancellation.
WebRTC gives **two-way** audio+video at **sub-second** latency in a plain browser, with
built-in acoustic echo cancellation — exactly what telepresence needs.

## Why the media is peer-to-peer (and why the tunnel can't carry it)
`cloudflared` is an HTTP(S) proxy. WebRTC media is UDP/SRTP — it **cannot** travel through
an HTTP tunnel. So the tunnel carries only the web app + the signaling/drive WebSockets;
the audio/video flows **directly between the phone and the driver's browser** (P2P), or
via **Cloudflare's TURN relay** when a direct path is blocked (common on cellular/CGNAT).
Either way the media is end-to-end encrypted with DTLS-SRTP; the TURN relay only ever sees
ciphertext. This also means the Pi does **zero** video work (it has no hardware H.264
encoder anyway) — it just shuffles tiny JSON messages.

## Components
| Part | Role |
|---|---|
| `firmware/` | Stock Pololu RPi-slave firmware on the 32U4 (unchanged). Motor control, encoders, battery, over I2C at address 20. |
| `server/katebot/` | aiohttp app: serves the pages, relays signaling, mints TURN creds, bridges drive commands to I2C with a watchdog, pushes telemetry. |
| `web/` | Two pages: `/head` (phone) and `/drive` (driver). Vanilla JS, installable PWA. |
| `deploy/` | systemd unit, cloudflared config, env template, setup script. |

## Signaling (2-peer rooms)
`server/katebot/signaling.py` keeps `rooms[name] = [ws, ws]`. The first peer in a room is
told to create the WebRTC offer when the second joins; offer/answer/ICE are forwarded
verbatim between the two. A third joiner is rejected. The driver and head must use the
**same `?room=`** (default `kate`). aiohttp's `heartbeat=30` keeps the WebSocket alive
through Cloudflare's ~100 s idle timeout.

## Driving + safety
`server/katebot/drive.py` receives `{v, w}` (unicycle: forward + turn), converts to
differential motor speeds, ramps smoothly, clamps to `±max_motor`, and writes over I2C.
A **Pi-side watchdog** stops the motors if no fresh command arrives within
`watchdog_timeout_ms` (default 350 ms) or the drive socket closes. The firmware is stock,
so this watchdog cannot save you if the **Pi itself** dies — see `RUNBOOK.md`.

## I2C concurrency
All Romi access goes through **one** `ThreadPoolExecutor(max_workers=1)`. smbus2 is
blocking and the AVR TWI needs strictly serialized write→settle→read transactions, so a
single worker is mandatory. Never call `Romi` methods directly from a coroutine.

## Security model
- **Cloudflare Access** (browser SSO, allowlist of emails) gates the whole hostname,
  including the WebSockets — the session cookie rides the WS upgrade.
- The app binds **127.0.0.1** only; it is never directly reachable on the LAN/Internet.
- The **TURN API token never reaches the client** — the Pi mints short-lived ICE
  credentials per session via `/api/ice`.
- Media is DTLS-SRTP encrypted end-to-end.
