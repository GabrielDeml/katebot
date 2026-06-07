"""``GET /ws/signal?room=<name>`` — a tiny 2-peer WebRTC signaling relay.

The Pi never terminates WebRTC; it only forwards SDP offer/answer and ICE
candidates verbatim between the two browsers in a room (the phone "head" and the
driver). When the second peer joins, the *first* peer is told to create the
offer, so exactly one side offers (no glare). A third joiner is rejected.

``heartbeat=30`` makes aiohttp send WebSocket pings every 30s, which keeps the
connection alive through Cloudflare's ~100s idle-WS timeout.
"""
from __future__ import annotations

import logging

from aiohttp import WSMsgType, web

log = logging.getLogger("katebot.signal")


async def signal_handler(request: web.Request) -> web.WebSocketResponse:
    room_name = request.query.get("room", "kate")
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)

    rooms = request.app["rooms"]
    peers = rooms.setdefault(room_name, [])

    # Reap any sockets already known-closed before counting (avoids a false "full").
    peers[:] = [p for p in peers if not p.closed]

    if len(peers) >= 2:
        await ws.send_json({"type": "full"})
        await ws.close()
        log.warning("Rejected extra peer for full room %r", room_name)
        return ws

    peers.append(ws)
    log.info("Peer joined room %r (%d/2)", room_name, len(peers))

    # Second peer present -> tell the first peer to make the offer.
    if len(peers) == 2:
        try:
            await peers[0].send_json({"type": "ready"})
        except Exception:
            pass

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                for peer in peers:
                    if peer is not ws and not peer.closed:
                        try:
                            await peer.send_str(msg.data)
                        except Exception:
                            pass  # a failed send to B must not kill A's relay loop
            elif msg.type == WSMsgType.ERROR:
                log.warning("signal ws error: %s", ws.exception())
    finally:
        if ws in peers:
            peers.remove(ws)
        for peer in peers:
            if not peer.closed:
                try:
                    await peer.send_json({"type": "peer-left"})
                except Exception:
                    pass
        if not peers:
            rooms.pop(room_name, None)
        log.info("Peer left room %r (%d remain)", room_name, len(peers))

    return ws
