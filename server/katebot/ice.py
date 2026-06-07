"""``GET /api/ice`` — hand the browsers a set of ICE servers for WebRTC.

If Cloudflare TURN credentials are configured, we mint *short-lived* ICE
credentials server-side (the API token never reaches the client) and cache them
until shortly before they expire. Without credentials we return a STUN-only
list, which works for same-network / simple-NAT testing but will fail on strict
NAT or cellular — see ``docs/CLOUDFLARE_SETUP.md``.
"""
from __future__ import annotations

import logging
import time

from aiohttp import web

log = logging.getLogger("katebot.ice")

_CF_URL = (
    "https://rtc.live.cloudflare.com/v1/turn/keys/{key_id}"
    "/credentials/generate-ice-servers"
)


async def _fetch_turn(app: web.Application):
    cfg = app["config"]
    url = _CF_URL.format(key_id=cfg.turn_key_id)
    headers = {
        "Authorization": f"Bearer {cfg.turn_api_token}",
        "Content-Type": "application/json",
    }
    async with app["http"].post(url, headers=headers, json={"ttl": cfg.turn_ttl}) as resp:
        resp.raise_for_status()
        data = await resp.json()
    servers = data.get("iceServers")
    if not servers:
        raise ValueError("Cloudflare returned no iceServers")
    return servers


async def get_ice_servers(app: web.Application):
    cfg = app["config"]
    stun_only = [{"urls": [cfg.stun_url]}]

    if not (cfg.turn_key_id and cfg.turn_api_token):
        log.warning(
            "TURN credentials not set; serving STUN-only ICE "
            "(P2P only — will fail on strict NAT / cellular)"
        )
        return stun_only

    cache = app.get("_ice_cache")
    now = time.monotonic()
    if cache and cache["expires"] > now:
        return cache["servers"]

    try:
        servers = await _fetch_turn(app)
        app["_ice_cache"] = {
            "servers": servers,
            "expires": now + max(60, cfg.turn_ttl - 120),
        }
        return servers
    except Exception as exc:  # network error, bad creds, etc.
        log.error("Failed to fetch Cloudflare TURN creds (%s); STUN-only fallback", exc)
        return stun_only


async def ice_handler(request: web.Request) -> web.Response:
    servers = await get_ice_servers(request.app)
    return web.json_response({"iceServers": servers})
