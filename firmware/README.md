# Firmware (Romi 32U4)

Katebot uses the **stock Pololu RPi-slave firmware, unchanged**. The Romi 32U4 acts
as an I2C slave at address **20 (`0x14`)**; the Raspberry Pi is the I2C master and does
all the high-level work (WebRTC signaling, driving, telemetry). See `../docs/ARCHITECTURE.md`.

The Romi on this robot is **already flashed and running** (confirmed live on the bus).
You only need the steps below if you ever wipe the board or want to re-flash from scratch.

```
firmware/
  katebot/katebot.ino      # the sketch to flash (stock Pololu RomiRPiSlaveDemo, verbatim)
  lib/pololu-rpi-slave/    # the PololuRPiSlave library, vendored so this repo is self-contained
```

## Why the firmware is unchanged

The Pi-side driving **watchdog** lives in the Raspberry Pi app (`server/katebot/drive.py`),
not in firmware — a deliberate choice for this robot (low-powered, always operator-watched),
which avoids ever re-flashing. The one trade-off: if the **Pi itself** loses power or hangs,
the stock firmware keeps applying the last motor command. The operator mitigates this by
watching the robot and using the Romi's power switch. See `../docs/RUNBOOK.md` for the full
safety discussion and the firmware-watchdog upgrade path (a `commandSeq` heartbeat) if
unattended operation is ever wanted.

## I2C buffer layout (shared contract with `server/katebot/romi.py`)

The Pi reads/writes a shared struct by byte offset. Do **not** change these without changing
both the `.ino` `struct Data` and `romi.py` together:

| Offset | Field            | Type        | Direction        |
|-------:|------------------|-------------|------------------|
| 0      | leds (R,Y,G)     | 3 × bool    | Pi → Romi        |
| 3      | buttons A,B,C    | 3 × bool    | Romi → Pi        |
| 6      | leftMotor, rightMotor | 2 × int16 | Pi → Romi    |
| 10     | batteryMillivolts| uint16      | Romi → Pi        |
| 12     | analog[6]        | 6 × uint16  | Romi → Pi        |
| 24     | playNotes, notes[14] | bool+char[14] | Pi → Romi |
| 39     | leftEncoder, rightEncoder | 2 × int16 | Romi → Pi |

## Re-flashing (only if needed)

The Romi 32U4 is an ATmega32U4 (Arduino Leonardo-class). Flash over the Romi's **own**
micro-USB port (the USB-A-to-micro on the control board), not the Pi's GPIO header.

### Required libraries
- **Romi32U4** (Pololu) — install via Arduino Library Manager (pulls in the AVR/Pololu deps).
- **PololuRPiSlave** — the vendored copy in `lib/pololu-rpi-slave/` (or install the upstream
  "PololuRPiSlave" library from the Library Manager — they are the same).

### Option A — Arduino IDE on a PC (simplest)
1. Copy `lib/pololu-rpi-slave/` into your Arduino `libraries/` folder (or install via Library Manager).
2. Install the **Romi32U4** library via Library Manager.
3. Open `katebot/katebot.ino`, select board **Pololu A-Star 32U4** (or Arduino Leonardo),
   pick the Romi's serial port, and Upload. To enter the bootloader, double-press the
   Romi's reset button if the upload doesn't auto-reset.

### Option B — arduino-cli (e.g. from the Pi, if the Romi's USB is plugged into it)
```bash
# one-time
curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | sh
arduino-cli core update-index
arduino-cli core install arduino:avr           # ATmega32U4 toolchain
arduino-cli lib install Romi32U4

# compile + upload (vendored PololuRPiSlave passed via --libraries)
cd firmware
arduino-cli compile --fqbn arduino:avr:leonardo --libraries lib katebot
arduino-cli upload  --fqbn arduino:avr:leonardo -p /dev/ttyACM0 katebot
```
Adjust `-p` to the Romi's serial device. After flashing, confirm it returns to the bus:
```bash
i2cdetect -y 1     # expect a device at 14
```

Upstream source / license: see `lib/pololu-rpi-slave/LICENSE.txt` and
<https://github.com/pololu/pololu-rpi-slave-arduino-library>.
