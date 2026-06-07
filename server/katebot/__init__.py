"""Katebot — Raspberry Pi backend for the Romi 32U4 telepresence robot.

A small aiohttp app that:
  * serves the two web pages (``/head`` for the phone, ``/drive`` for the driver),
  * relays WebRTC signaling between the two browsers (``/ws/signal``),
  * mints short-lived Cloudflare TURN credentials (``/api/ice``),
  * receives drive commands and bridges them to the Romi over I2C with a
    safety watchdog (``/ws/drive``),
  * pushes telemetry (battery, encoders) back to the driver.

The Pi never touches the audio/video media — that flows peer-to-peer between the
phone and the driver's browser. See ``docs/ARCHITECTURE.md``.
"""

__version__ = "1.0.0"
