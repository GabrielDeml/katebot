"""Driving: ``GET /ws/drive`` plus the motor control loop + safety watchdog.

The driver's browser sends ``{"type":"drive","v":<-1..1>,"w":<-1..1>}`` at ~15 Hz
(``v`` = forward, ``w`` = turn-right). We convert that unicycle command to
differential motor speeds, ramp toward it (so motion is smooth), and write to the
Romi over the single I2C worker thread.

Safety watchdog (Pi-side — the firmware is stock, no firmware failsafe):
  * if no fresh drive command arrives within ``watchdog_timeout_ms``, target -> 0
  * if the last drive socket closes, target -> 0
  * the control loop always runs and ramps the motors down to 0 on its own.

This protects against the network/driver dying. It cannot protect against the Pi
itself dying (stock firmware would hold the last command) — see docs/RUNBOOK.md.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import time

from aiohttp import WSMsgType, web

log = logging.getLogger("katebot.drive")


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


class DriveController:
    """Holds the target/current motor speeds and runs the control + watchdog loop."""

    def __init__(self, app: web.Application) -> None:
        self.app = app
        self.cfg = app["config"]
        self.target_l = 0
        self.target_r = 0
        self.cur_l = 0
        self.cur_r = 0
        self._last_written: tuple[int, int] | None = None
        self._last_write_ts = 0.0
        self.last_cmd_ts = 0.0
        self.has_cmd = False
        # The single active driver. Only this socket's commands move the robot, and
        # its disconnect (not "the last socket") is the stop trigger.
        self.owner = None
        # Liveness heartbeat: monotonic time of the last *successful* I2C write. The
        # systemd watchdog ping is gated on this, so a hung bus or dead loop -> restart.
        self.last_ok_write = time.monotonic()

    def set_command(self, v, w, source=None) -> None:
        if source is not None and source is not self.owner:
            return  # ignore commands from anyone but the active driver
        try:
            v = _clamp(float(v), -1.0, 1.0)
            w = _clamp(float(w), -1.0, 1.0)
        except (TypeError, ValueError):
            return
        if not (math.isfinite(v) and math.isfinite(w)):
            return  # reject NaN/Infinity (json.loads accepts these literals)
        # Unicycle -> differential. w > 0 turns right (left wheel faster).
        left = v + w
        right = v - w
        mag = max(abs(left), abs(right), 1.0)  # preserve direction, cap at 1.0
        self.target_l = int(round(left / mag * self.cfg.max_motor))
        self.target_r = int(round(right / mag * self.cfg.max_motor))
        self.last_cmd_ts = time.monotonic()
        self.has_cmd = True

    def stop(self) -> None:
        self.target_l = 0
        self.target_r = 0

    def is_stale(self) -> bool:
        if not self.has_cmd:
            return True
        return (time.monotonic() - self.last_cmd_ts) > (self.cfg.watchdog_timeout_ms / 1000.0)

    @property
    def driving(self) -> bool:
        return self.cur_l != 0 or self.cur_r != 0

    def health_ok(self, max_silence_s: float) -> bool:
        """True if the control loop has landed an I2C write recently. The systemd
        watchdog ping is gated on this so a hung bus / dead loop forces a restart."""
        return (time.monotonic() - self.last_ok_write) < max_silence_s

    def _ramp(self, cur: int, target: int) -> int:
        if target == cur:
            return cur
        decel = abs(target) < abs(cur)  # heading toward zero -> stop faster
        step = self.cfg.decel_step if decel else self.cfg.accel_step
        if target > cur:
            return min(cur + step, target)
        return max(cur - step, target)

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        pool = self.app["i2c_pool"]
        romi = self.app["romi"]
        tick = 1.0 / max(1, self.cfg.drive_tick_hz)
        fails = 0
        while True:
            try:
                stale = self.is_stale()
                tl = 0 if stale else self.target_l
                tr = 0 if stale else self.target_r
                self.cur_l = self._ramp(self.cur_l, tl)
                self.cur_r = self._ramp(self.cur_r, tr)

                now = time.monotonic()
                changed = (self.cur_l, self.cur_r) != self._last_written
                refresh = (now - self._last_write_ts) > 0.25  # periodic re-assert
                if changed or refresh:
                    try:
                        await loop.run_in_executor(pool, romi.motors, self.cur_l, self.cur_r)
                        self._last_written = (self.cur_l, self.cur_r)
                        self._last_write_ts = now
                        self.last_ok_write = now  # liveness heartbeat
                        fails = 0
                    except Exception as exc:
                        fails += 1
                        log.error("I2C motor write failed (%d): %s", fails, exc)
                        if fails in (3, 10, 30):  # try to recover a wedged bus
                            try:
                                await loop.run_in_executor(pool, romi.reopen)
                                log.warning("re-opened I2C bus after %d failures", fails)
                            except Exception as exc2:
                                log.error("I2C reopen failed: %s", exc2)
            except Exception:
                # Never let the safety-critical loop die from an unexpected error.
                log.exception("drive control loop iteration error")
            await asyncio.sleep(tick)


async def drive_handler(request: web.Request) -> web.WebSocketResponse:
    app = request.app
    ctrl: DriveController = app["drive"]
    clients: set = app["drive_clients"]

    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)
    clients.add(ws)
    ctrl.owner = ws  # newest connection takes the wheel (only the owner can drive)
    ctrl.stop()      # neutral during handover; the new owner must send to move
    log.info("Drive client connected (%d total, took ownership)", len(clients))

    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                if msg.type == WSMsgType.ERROR:
                    log.warning("drive ws error: %s", ws.exception())
                continue
            try:
                data = json.loads(msg.data, parse_constant=lambda _c: None)
            except ValueError:
                continue
            mtype = data.get("type")
            if mtype == "drive":
                ctrl.set_command(data.get("v", 0.0), data.get("w", 0.0), source=ws)
            elif mtype == "stop":
                ctrl.set_command(0.0, 0.0, source=ws)
            elif mtype == "honk" and ws is ctrl.owner:
                try:
                    loop = asyncio.get_running_loop()
                    await loop.run_in_executor(app["i2c_pool"], app["romi"].play_notes, "l16o5cg")
                except Exception:
                    pass
    finally:
        clients.discard(ws)
        if ctrl.owner is ws:
            # the active driver left -> stop now, hand control to any other client
            ctrl.stop()
            ctrl.owner = next(iter(clients), None)
        log.info("Drive client disconnected (%d remain)", len(clients))

    return ws
