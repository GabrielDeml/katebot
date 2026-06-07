"""Telemetry: poll the Romi for battery + encoders and push JSON to drivers.

Runs as a background task and broadcasts to every connected ``/ws/drive`` client
so the driver UI can show a battery gauge / low-battery warning and a basic
"is it moving" sanity check. Reads go through the single I2C worker, so they are
serialized with motor writes.
"""
from __future__ import annotations

import asyncio
import logging
import time

from aiohttp import web

log = logging.getLogger("katebot.telemetry")


def _battery_pct(mv: int, full: int, empty: int):
    if full <= empty:
        return None
    pct = (mv - empty) / (full - empty) * 100.0
    return int(max(0, min(100, round(pct))))


async def telemetry_loop(app: web.Application) -> None:
    cfg = app["config"]
    pool = app["i2c_pool"]
    romi = app["romi"]
    ctrl = app["drive"]
    clients: set = app["drive_clients"]
    loop = asyncio.get_running_loop()
    period = 1.0 / max(0.5, cfg.telemetry_hz)

    while True:
        if clients:  # only hit the bus when someone is watching
            try:
                mv = await loop.run_in_executor(pool, romi.read_battery_millivolts)
                enc = await loop.run_in_executor(pool, romi.read_encoders)
                payload = {
                    "type": "telemetry",
                    "battery_mv": mv,
                    "battery_pct": _battery_pct(mv, cfg.battery_full_mv, cfg.battery_empty_mv),
                    "encoders": list(enc),
                    "driving": ctrl.driving,
                    "stale": ctrl.is_stale(),
                    "ts": time.time(),
                }
            except Exception as exc:
                log.warning("telemetry read failed: %s", exc)
                payload = {"type": "telemetry", "error": str(exc)}

            for ws in list(clients):
                if ws.closed:
                    clients.discard(ws)
                    continue
                try:
                    await ws.send_json(payload)
                except Exception:
                    clients.discard(ws)

        await asyncio.sleep(period)
