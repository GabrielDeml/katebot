// Driver page: shows the robot's view + plays its audio, sends the driver's
// face + voice, and drives via an on-screen joystick or WASD/arrow keys.
import { RobotLink, getAVStream } from "./webrtc.js";
import { Joystick } from "./joystick.js";

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

const params = new URLSearchParams(location.search);
const ROOM = params.get("room") || "kate";

const remoteVideo = document.getElementById("remote");
const selfVideo = document.getElementById("self");
const connectBtn = document.getElementById("connect");
const startScreen = document.getElementById("startScreen");
const statusEl = document.getElementById("status");
const battEl = document.getElementById("battery");
const honkBtn = document.getElementById("honk");
const camToggle = document.getElementById("camToggle");
const micToggle = document.getElementById("micToggle");

let link = null;
let driveWs = null;
let sendTimer = null;
let driveReconnect = null;
let closed = false;
let localStream = null;
// Joystick and keyboard write separate inputs; sendDrive picks one (joystick wins
// when engaged) so they can't clobber each other mid-drive.
let joyV = 0, joyW = 0;
let keyV = 0, keyW = 0;

function setStatus(s) {
  statusEl.textContent = s;
  statusEl.dataset.state = s;
}

function attachRemote(stream) {
  remoteVideo.srcObject = stream;
  remoteVideo.play().catch(() => {});
}

// --- drive websocket: commands out (~15Hz), telemetry in ---
function connectDrive() {
  if (closed) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/drive`);
  driveWs = ws;
  ws.onopen = () => startSending();
  ws.onmessage = (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch (_) { return; }
    if (m.type === "telemetry") updateTelemetry(m);
  };
  ws.onclose = () => {
    stopSending();
    if (!closed) driveReconnect = setTimeout(connectDrive, 1500);
  };
  ws.onerror = () => { try { ws.close(); } catch (_) {} };
}

function sendDrive() {
  if (driveWs && driveWs.readyState === WebSocket.OPEN) {
    const useJoy = joyV !== 0 || joyW !== 0;       // joystick takes priority when engaged
    const v = useJoy ? joyV : keyV;
    const w = useJoy ? joyW : keyW;
    driveWs.send(JSON.stringify({ type: "drive", v, w }));
  }
}
function startSending() { stopSending(); sendTimer = setInterval(sendDrive, 66); } // ~15 Hz
function stopSending() { if (sendTimer) { clearInterval(sendTimer); sendTimer = null; } }

function updateTelemetry(m) {
  if (m.error) { battEl.textContent = "🔋 ?"; return; }
  const label = m.battery_pct != null ? `${m.battery_pct}%` : `${(m.battery_mv / 1000).toFixed(1)}V`;
  battEl.textContent = `🔋 ${label}`;
  battEl.classList.toggle("low", m.battery_pct != null && m.battery_pct <= 20);
}

// --- keyboard fallback (WASD / arrows) ---
const keys = {};
const DRIVE_KEYS = ["w", "a", "s", "d", "arrowup", "arrowdown", "arrowleft", "arrowright"];
function keyToVW() {
  let nv = 0, nw = 0;
  if (keys["w"] || keys["arrowup"]) nv += 1;
  if (keys["s"] || keys["arrowdown"]) nv -= 1;
  if (keys["d"] || keys["arrowright"]) nw += 1;
  if (keys["a"] || keys["arrowleft"]) nw -= 1;
  keyV = nv; keyW = nw;
}
window.addEventListener("keydown", (e) => {
  const k = e.key.toLowerCase();
  if (!DRIVE_KEYS.includes(k) || e.target.tagName === "INPUT") return;
  e.preventDefault();
  keys[k] = true;
  keyToVW();
});
window.addEventListener("keyup", (e) => {
  const k = e.key.toLowerCase();
  if (keys[k] === undefined) return;
  keys[k] = false;
  keyToVW();
});
window.addEventListener("blur", () => { for (const k in keys) keys[k] = false; keyV = 0; keyW = 0; });

async function connect() {
  connectBtn.disabled = true;
  setStatus("starting camera…");
  try {
    localStream = await getAVStream({ facingMode: "user" });
  } catch (e) {
    setStatus("camera/mic blocked — allow it and reload");
    connectBtn.disabled = false;
    return;
  }
  selfVideo.srcObject = localStream;
  selfVideo.play().catch(() => {});
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (Ctx) await new Ctx().resume();
  } catch (_) {}
  startScreen.classList.add("hidden");

  link = new RobotLink({
    room: ROOM,
    onRemoteStream: attachRemote,
    onState: setStatus,
    onPeerLeft: () => setStatus("robot head left — waiting…"),
  });
  link.start(localStream);

  // eslint-disable-next-line no-new
  new Joystick(document.getElementById("joystick"), {
    onChange: (jv, jw) => { joyV = jv; joyW = jw; },
  });

  connectDrive();
}

connectBtn.addEventListener("click", connect);
honkBtn.addEventListener("click", () => {
  if (driveWs && driveWs.readyState === WebSocket.OPEN) driveWs.send(JSON.stringify({ type: "honk" }));
});
camToggle.addEventListener("click", () => {
  const t = localStream && localStream.getVideoTracks()[0];
  if (t) { t.enabled = !t.enabled; camToggle.classList.toggle("off", !t.enabled); }
});
micToggle.addEventListener("click", () => {
  const t = localStream && localStream.getAudioTracks()[0];
  if (t) { t.enabled = !t.enabled; micToggle.classList.toggle("off", !t.enabled); }
});
window.addEventListener("beforeunload", () => { closed = true; });
