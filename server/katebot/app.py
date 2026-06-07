"""Katebot aiohttp application entry point.

Run locally:   python -m katebot.app        (from the ``server/`` directory)
Run via systemd: see ``deploy/katebot.service``.

Binds to 127.0.0.1 by default — Cloudflare Tunnel terminates TLS and proxies in;
the app is never exposed directly on the LAN/Internet.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import aiohttp
from aiohttp import web

from .config import Config
from .drive import DriveController, drive_handler
from .ice import ice_handler
from .romi import Romi
from .signaling import signal_handler
from .telemetry import telemetry_loop

log = logging.getLogger("katebot")


# --- minimal sd_notify (avoids a python-systemd build dependency) ---
def _sd_notify(state: str) -> None:
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):  # abstract namespace socket
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.connect(addr)
            sock.sendall(state.encode())
    except OSError as exc:
        log.debug("sd_notify failed: %s", exc)


async def _watchdog_ping(app: web.Application) -> None:
    """Ping systemd's watchdog — but ONLY while the drive control loop is healthy
    (it recently landed an I2C write). If the bus wedges or the loop dies, we stop
    pinging, so systemd restarts the process and the fresh start re-asserts motors=0.
    This couples the liveness ping to the safety-critical loop, not just the event loop."""
    usec = os.environ.get("WATCHDOG_USEC")
    if not usec:
        return
    interval = max(1.0, int(usec) / 1_000_000 / 2)
    max_silence = max(3.0, interval)  # must stay below WatchdogSec so systemd trips
    ctrl = app["drive"]
    while True:
        if ctrl.health_ok(max_silence):
            _sd_notify("WATCHDOG=1")
        else:
            log.error("control loop unhealthy (no I2C write in >%.1fs) — withholding watchdog ping", max_silence)
        await asyncio.sleep(interval)


def _on_task_done(task: "asyncio.Task") -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc:
        log.error("background task %r exited unexpectedly: %r", task.get_name(), exc)


def _page(web_dir: str, name: str):
    async def handler(_request: web.Request) -> web.FileResponse:
        return web.FileResponse(Path(web_dir) / name)

    return handler


async def on_startup(app: web.Application) -> None:
    cfg = app["config"]
    app["http"] = aiohttp.ClientSession()
    app["drive"] = DriveController(app)
    coros = {
        "drive": app["drive"].run(),
        "telemetry": telemetry_loop(app),
        "watchdog": _watchdog_ping(app),
    }
    app["_tasks"] = []
    for name, coro in coros.items():
        task = asyncio.create_task(coro, name=name)
        task.add_done_callback(_on_task_done)
        app["_tasks"].append(task)
    _sd_notify("READY=1")
    log.info("katebot up on http://%s:%s (web=%s)", cfg.host, cfg.port, cfg.web_dir)


async def on_cleanup(app: web.Application) -> None:
    for task in app.get("_tasks", []):
        task.cancel()
    # Best-effort: stop the motors on the way down.
    try:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(app["i2c_pool"], app["romi"].motors, 0, 0)
    except Exception:
        pass
    if "http" in app:
        await app["http"].close()
    app["i2c_pool"].shutdown(wait=False)


def create_app() -> web.Application:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    cfg = Config.from_env()
    app = web.Application()
    app["config"] = cfg
    app["rooms"] = {}
    app["drive_clients"] = set()
    app["romi"] = Romi(bus=cfg.i2c_bus, address=cfg.romi_addr)
    app["i2c_pool"] = ThreadPoolExecutor(max_workers=1, thread_name_prefix="i2c")

    web_dir = cfg.web_dir
    app.router.add_get("/", _page(web_dir, "drive.html"))
    app.router.add_get("/head", _page(web_dir, "head.html"))
    app.router.add_get("/drive", _page(web_dir, "drive.html"))
    app.router.add_get("/sw.js", _page(web_dir, "sw.js"))
    app.router.add_get("/manifest.webmanifest", _page(web_dir, "manifest.webmanifest"))
    app.router.add_get("/api/ice", ice_handler)
    app.router.add_get("/ws/signal", signal_handler)
    app.router.add_get("/ws/drive", drive_handler)
    app.router.add_static("/static", web_dir)

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


def main() -> None:
    app = create_app()
    cfg = app["config"]
    web.run_app(app, host=cfg.host, port=cfg.port)


if __name__ == "__main__":
    main()
