"""I2C interface to the Romi 32U4 control board (Pololu RPi-slave protocol).

The Romi runs the *stock* Pololu firmware as an I2C slave at address 20 (0x14).
We exchange a shared struct by byte offset; the offsets here MUST match the
firmware's ``struct Data`` (see ``firmware/README.md``).

smbus2 is blocking. Every method here must be called from the single dedicated
I2C worker thread (see the ThreadPoolExecutor in ``app.py``) so that access is
serialized — the AVR's TWI cannot handle overlapping/quick transactions.
"""
from __future__ import annotations

import fcntl
import struct
import time

try:
    import smbus2 as smbus
except ImportError:  # pragma: no cover - fall back to legacy smbus name
    import smbus  # type: ignore

# ioctl to bound the kernel-side transfer time, in units of 10 ms. Without this a
# wedged / clock-stretched bus can block the (single) I2C worker thread forever,
# which would silently defeat the drive watchdog. 5 -> 50 ms (normal transactions
# are well under 1 ms, so this only trips on a genuinely stuck bus).
_I2C_TIMEOUT = 0x0702
_I2C_TIMEOUT_UNITS = 5

# Shared-struct byte offsets (must match the firmware's struct Data).
_OFF_LEDS = 0
_OFF_MOTORS = 6
_OFF_BATTERY = 10
_OFF_NOTES = 24
_OFF_ENCODERS = 39

# The ATmega32U4 TWI module cannot reliably handle a quick write->read
# transition, so we write the index, wait, then read bytes one at a time.
# Do NOT "optimize" this into read_i2c_block_data — it corrupts.
_WRITE_SETTLE_S = 0.0001  # 100 us


class Romi:
    """Minimal, clean wrapper over the Romi 32U4 I2C shared buffer."""

    def __init__(self, bus: int = 1, address: int = 20) -> None:
        self.address = address
        self._bus_num = bus
        self.bus = None
        self._open()

    def _open(self) -> None:
        self.bus = smbus.SMBus(self._bus_num)
        # Best-effort: bound transfer time so a stuck bus raises instead of hanging.
        try:
            fcntl.ioctl(self.bus.fd, _I2C_TIMEOUT, _I2C_TIMEOUT_UNITS)
        except Exception:
            pass

    def reopen(self) -> None:
        """Close and re-open the bus — used by the drive loop to recover from
        repeated I2C failures without restarting the whole process."""
        try:
            if self.bus is not None:
                self.bus.close()
        except Exception:
            pass
        self._open()

    # --- low-level (load-bearing AVR/RPi I2C workarounds; do not change) ---
    def _read(self, offset: int, size: int, fmt: str) -> tuple:
        self.bus.write_byte(self.address, offset)
        time.sleep(_WRITE_SETTLE_S)
        data = bytes(self.bus.read_byte(self.address) for _ in range(size))
        return struct.unpack(fmt, data)

    def _write(self, offset: int, fmt: str, *values) -> None:
        payload = list(struct.pack(fmt, *values))
        self.bus.write_i2c_block_data(self.address, offset, payload)
        time.sleep(_WRITE_SETTLE_S)

    # --- motors ---
    def motors(self, left: int, right: int) -> None:
        """Set motor speeds; each is clamped to the hardware range [-400, 400]."""
        left = max(-400, min(400, int(left)))
        right = max(-400, min(400, int(right)))
        self._write(_OFF_MOTORS, "hh", left, right)

    # --- telemetry ---
    def read_battery_millivolts(self) -> int:
        return self._read(_OFF_BATTERY, 2, "H")[0]

    def read_encoders(self) -> tuple[int, int]:
        return self._read(_OFF_ENCODERS, 4, "hh")  # (left, right)

    # --- indicators (optional niceties) ---
    def leds(self, red: bool, yellow: bool, green: bool) -> None:
        self._write(_OFF_LEDS, "BBB", int(bool(red)), int(bool(yellow)), int(bool(green)))

    def play_notes(self, notes: str = "c16") -> None:
        """Play a short buzzer tune in Pololu notation (e.g. a 'honk')."""
        self._write(_OFF_NOTES, "B14s", 1, notes.encode("ascii")[:14])
