// Shared peer-to-peer WebRTC + signaling client.
//
// Both pages (the phone "head" and the driver) run this identical code. The Pi
// only relays signaling; audio/video flows directly browser-to-browser (P2P),
// with Cloudflare TURN as the NAT-traversal fallback. Exactly one peer offers
// (the one the server sends "ready" to); the other answers. The peer connection
// is rebuilt fresh on every (re)negotiation so reconnection "just works".

export class RobotLink {
  constructor({ room, onRemoteStream, onState, onPeerLeft } = {}) {
    this.room = room || "kate";
    this.onRemoteStream = onRemoteStream || (() => {});
    this.onState = onState || (() => {});
    this.onPeerLeft = onPeerLeft || (() => {});
    this.localStream = null;
    this.pc = null;
    this.ws = null;
    this.remoteSet = false;
    this.pendingCandidates = [];
    this._queue = Promise.resolve();
    this._closed = false;
    this._reconnectTimer = null;
    this._discTimer = null;
  }

  start(localStream) {
    this.localStream = localStream;
    this._closed = false;
    this._connectSignaling();
  }

  close() {
    this._closed = true;
    clearTimeout(this._reconnectTimer);
    clearTimeout(this._discTimer);
    this._teardownPeer();
    if (this.ws) {
      try { this.ws.close(); } catch (_) {}
      this.ws = null;
    }
  }

  // --- ICE servers (fetched fresh per negotiation; TURN creds are short-lived,
  // so we must NOT cache them for the whole session). The server caches the
  // upstream Cloudflare response, so this call is cheap. ---
  async _getIceServers() {
    const fallback = [{ urls: ["stun:stun.cloudflare.com:3478"] }];
    try {
      const resp = await fetch("/api/ice", { cache: "no-store" });
      if (!resp.ok) throw new Error("ice http " + resp.status);
      const data = await resp.json();
      const servers = data && data.iceServers;
      return Array.isArray(servers) && servers.length ? servers : fallback;
    } catch (e) {
      console.warn("Failed to fetch ICE servers, using public STUN", e);
      return fallback;
    }
  }

  // --- signaling websocket (auto-reconnecting) ---
  _signalUrl() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    return `${proto}://${location.host}/ws/signal?room=${encodeURIComponent(this.room)}`;
  }

  _connectSignaling() {
    if (this._closed) return;
    const ws = new WebSocket(this._signalUrl());
    this.ws = ws;

    ws.onopen = () => this.onState("waiting");
    ws.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch (_) { return; }
      // serialize async handlers so SDP/ICE are applied in order
      this._queue = this._queue.then(() => this._handleSignal(msg)).catch((e) =>
        console.error("signal handler error", e)
      );
    };
    ws.onclose = () => {
      if (this._closed) return;
      this.onState("reconnecting");
      this._reconnectTimer = setTimeout(() => this._connectSignaling(), 1500);
    };
    ws.onerror = () => { try { ws.close(); } catch (_) {} };
  }

  _send(obj) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(obj));
    }
  }

  // --- peer connection lifecycle ---
  _teardownPeer() {
    if (this.pc) {
      try { this.pc.close(); } catch (_) {}
      this.pc = null;
    }
    this.remoteSet = false;
    this.pendingCandidates = [];
  }

  async _setupPeer() {
    this._teardownPeer();
    const iceServers = await this._getIceServers();
    const pc = new RTCPeerConnection({ iceServers });
    this.pc = pc;

    if (this.localStream) {
      for (const track of this.localStream.getTracks()) {
        pc.addTrack(track, this.localStream);
      }
    }

    pc.ontrack = (ev) => {
      const stream = ev.streams && ev.streams[0];
      if (stream) this.onRemoteStream(stream);
    };
    pc.onicecandidate = (ev) => {
      if (ev.candidate) this._send({ type: "ice", candidate: ev.candidate.toJSON() });
    };
    pc.onconnectionstatechange = () => {
      const st = pc.connectionState;
      this.onState(st);
      if (st === "connected") {
        clearTimeout(this._discTimer);
      } else if (st === "failed") {
        this._teardownPeer();
        this._recover();
      } else if (st === "disconnected") {
        // give ICE a few seconds to self-heal; if not, force recovery
        clearTimeout(this._discTimer);
        this._discTimer = setTimeout(() => {
          if (this.pc && this.pc.connectionState === "disconnected") {
            this._teardownPeer();
            this._recover();
          }
        }, 4000);
      }
    };
    return pc;
  }

  // Recover from a dead media path: bounce the signaling socket so the existing
  // auto-reconnect re-runs the join handshake (the other peer gets peer-left, then
  // a fresh "ready"/offer is issued). There is no server-side re-offer trigger
  // otherwise, so without this a single network blip strands the call permanently.
  _recover() {
    if (this._closed) return;
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      try { this.ws.close(); } catch (_) {}  // onclose -> 1.5s reconnect -> rejoin
    }
  }

  async _handleSignal(msg) {
    switch (msg.type) {
      case "ready": // we are the offerer
        await this._negotiateAsOfferer();
        break;
      case "offer":
        await this._acceptOffer(msg);
        break;
      case "answer":
        if (this.pc) {
          await this.pc.setRemoteDescription({ type: "answer", sdp: msg.sdp });
          this.remoteSet = true;
          await this._flushCandidates();
        }
        break;
      case "ice":
        if (this.pc && this.remoteSet) {
          try { await this.pc.addIceCandidate(msg.candidate); } catch (e) { console.warn("addIceCandidate", e); }
        } else {
          this.pendingCandidates.push(msg.candidate);
        }
        break;
      case "peer-left":
        this._teardownPeer();
        this.onState("waiting");
        this.onPeerLeft();
        break;
      case "full":
        this.onState("full");
        break;
    }
  }

  async _negotiateAsOfferer() {
    const pc = await this._setupPeer();
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    this._send({ type: "offer", sdp: pc.localDescription.sdp });
  }

  async _acceptOffer(msg) {
    const pc = await this._setupPeer();
    await pc.setRemoteDescription({ type: "offer", sdp: msg.sdp });
    this.remoteSet = true;
    await this._flushCandidates();
    const answer = await pc.createAnswer();
    await pc.setLocalDescription(answer);
    this._send({ type: "answer", sdp: pc.localDescription.sdp });
  }

  async _flushCandidates() {
    const pending = this.pendingCandidates;
    this.pendingCandidates = [];
    for (const c of pending) {
      try { await this.pc.addIceCandidate(c); } catch (e) { console.warn("flush ice", e); }
    }
  }
}

// Standard two-way A/V capture constraints (AEC on so the speaker doesn't echo).
export async function getAVStream({ facingMode = "user" } = {}) {
  return navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    video: { facingMode, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } },
  });
}
