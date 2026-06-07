# Runbook (operating Katebot)

## Daily use
1. Power on the Romi (the chassis power switch) and the Pi. Confirm the Pi's `katebot`
   service and `cloudflared` are running (they auto-start).
2. Phone: it boots into the head page (Fully Kiosk) or you open `/head` in Chrome and tap
   **Start head**.
3. Kate: open `https://katebot.<yourdomain>/drive`, log in (if prompted), tap **Connect**.
4. Drive with the on-screen stick or **WASD**/arrow keys. 📣 honks; 🎥/🎙️ toggle her
   camera/mic.

## ⚠️ Safety: the watchdog and its one limitation
The driving failsafe lives on the **Pi** (`server/katebot/drive.py`):
- If no drive command arrives for ~350 ms (frozen tab, dropped network, closed page), or
  the drive socket closes, the motors **ramp to a stop**.

What it **cannot** do: if the **Pi itself** loses power or hangs, the *stock firmware keeps
applying the last motor command* (there is no firmware watchdog — a deliberate choice to
avoid re-flashing). Mitigations:
- **Always watch the robot while driving** and keep the Romi's **power switch** within
  reach as a physical e-stop.
- The systemd watchdog ping is tied to the drive loop *actually writing I2C*, so a stuck
  bus or dead control loop forces a restart within ~10 s (and a fresh start re-asserts
  motors = 0). The I2C layer also has a ~50 ms transfer timeout and auto-reopens the bus
  after repeated errors.
- Only the most recently connected driver controls the motors; when that driver
  disconnects the robot stops (a leftover/duplicate tab can't keep it moving).
- `KATEBOT_MAX_MOTOR` (default 300/400) keeps speed modest.

If you ever want true unattended safety, add the firmware watchdog (a `commandSeq`
heartbeat + staleness stop in the `.ino`) — see `firmware/README.md`. That's the only thing
that survives a Pi failure.

## Service management (on the Pi)
```bash
systemctl status katebot cloudflared
journalctl -u katebot -f             # live app logs
sudo systemctl restart katebot       # after editing deploy/katebot.env or code
```

## Tuning
Edit `deploy/katebot.env` (then `sudo systemctl restart katebot`):
- `KATEBOT_MAX_MOTOR` — top speed (0–400).
- `KATEBOT_WATCHDOG_MS` — failsafe timeout (raise if a laggy link false-stops; don't go
  below ~150).
- `KATEBOT_ACCEL_STEP` / `KATEBOT_DECEL_STEP` — ramp smoothness / stop sharpness.
- `KATEBOT_BATTERY_FULL_MV` / `_EMPTY_MV` — calibrate the battery % gauge to your pack.

## Troubleshooting
| Symptom | Check |
|---|---|
| Robot won't move | Romi powered + switch on? `i2cdetect -y 1` shows `14`? `journalctl -u katebot` for I2C errors. |
| "camera/mic blocked" | Grant permission in the browser/Fully Kiosk and reload. Must be HTTPS (it is, via the tunnel). |
| Video connects but no audio at the head | Autoplay blocked — tap the head screen once, or use the Fully Kiosk autoplay flag (PHONE_SETUP.md). |
| Connects on Wi-Fi but not cellular | TURN not configured — set `TURN_KEY_ID`/`TURN_KEY_API_TOKEN` (CLOUDFLARE_SETUP.md) and check `curl 127.0.0.1:8080/api/ice`. |
| Disconnects after ~100 s idle | Should be handled by WS heartbeat; confirm you're on the current code and cloudflared is up to date. |
| Page won't load remotely | `systemctl status cloudflared`; DNS route exists; Access policy allows the email. |
| "Robot head left / driver left" | The other side dropped — it auto-reconnects; re-tap Start/Connect if it doesn't. |

## Battery
Watch the 🔋 gauge on the driver page; it turns red at ≤20%. The reading comes straight
from the Romi (`read_battery_millivolts`). Recharge/replace the pack before it gets low —
low voltage causes weak/erratic motors.
