"""Runtime configuration, loaded from environment variables.

All values have sensible defaults so the app runs out-of-the-box for local
testing. In production they come from the systemd EnvironmentFile
(``deploy/katebot.env``). See ``deploy/katebot.env.example``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ[name])
    except (KeyError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


@dataclass
class Config:
    # HTTP server (bind localhost only; Cloudflare terminates TLS and proxies in)
    host: str = "127.0.0.1"
    port: int = 8080
    web_dir: str = ""

    # I2C / Romi
    i2c_bus: int = 1
    romi_addr: int = 20  # 0x14

    # Drive + safety watchdog
    watchdog_timeout_ms: int = 350   # stop if no fresh command within this window
    max_motor: int = 300             # cap of |motor| (hard limit is 400); gentle for indoor use
    drive_tick_hz: int = 50          # control-loop / watchdog rate
    accel_step: int = 20             # max change per tick when speeding up
    decel_step: int = 40             # max change per tick toward 0 (faster stop)

    # Telemetry
    telemetry_hz: float = 3.0
    battery_full_mv: int = 8400      # ~6x charged NiMH; tune to your pack
    battery_empty_mv: int = 6000

    # ICE / TURN (Cloudflare Realtime TURN). Empty -> STUN-only fallback.
    turn_key_id: str = ""
    turn_api_token: str = ""
    turn_ttl: int = 7200
    stun_url: str = "stun:stun.cloudflare.com:3478"

    @classmethod
    def from_env(cls) -> "Config":
        repo_root = Path(__file__).resolve().parents[2]
        return cls(
            host=os.environ.get("KATEBOT_HOST", "127.0.0.1"),
            port=_int("KATEBOT_PORT", 8080),
            web_dir=os.environ.get("KATEBOT_WEB_DIR", str(repo_root / "web")),
            i2c_bus=_int("KATEBOT_I2C_BUS", 1),
            romi_addr=_int("KATEBOT_ROMI_ADDR", 20),
            watchdog_timeout_ms=_int("KATEBOT_WATCHDOG_MS", 350),
            max_motor=_int("KATEBOT_MAX_MOTOR", 300),
            drive_tick_hz=_int("KATEBOT_DRIVE_HZ", 50),
            accel_step=_int("KATEBOT_ACCEL_STEP", 20),
            decel_step=_int("KATEBOT_DECEL_STEP", 40),
            telemetry_hz=_float("KATEBOT_TELEMETRY_HZ", 3.0),
            battery_full_mv=_int("KATEBOT_BATTERY_FULL_MV", 8400),
            battery_empty_mv=_int("KATEBOT_BATTERY_EMPTY_MV", 6000),
            turn_key_id=os.environ.get("TURN_KEY_ID", ""),
            turn_api_token=os.environ.get("TURN_KEY_API_TOKEN", ""),
            turn_ttl=_int("TURN_TTL", 7200),
            stun_url=os.environ.get("KATEBOT_STUN_URL", "stun:stun.cloudflare.com:3478"),
        )
