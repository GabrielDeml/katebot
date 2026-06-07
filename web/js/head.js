// Phone "head" page: shows the driver's face + plays their voice, sends the
// phone's camera + mic, keeps the screen awake, and auto-reconnects.
import { RobotLink, getAVStream } from "./webrtc.js";

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

const params = new URLSearchParams(location.search);
const ROOM = params.get("room") || "kate";

const remoteVideo = document.getElementById("remote");
const selfVideo = document.getElementById("self");
const startBtn = document.getElementById("start");
const startScreen = document.getElementById("startScreen");
const statusEl = document.getElementById("status");

let link = null;
let wakeLock = null;

function setStatus(s) {
  statusEl.textContent = s;
  statusEl.dataset.state = s;
}

async function requestWakeLock() {
  try {
    if ("wakeLock" in navigator) {
      wakeLock = await navigator.wakeLock.request("screen");
      // The OS can release the lock even while visible (e.g. battery saver) —
      // re-acquire so the mounted head screen never goes dark unattended.
      wakeLock.addEventListener("release", () => {
        wakeLock = null;
        if (document.visibilityState === "visible") requestWakeLock();
      });
    }
  } catch (e) {
    console.warn("wakeLock", e);
  }
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") requestWakeLock();
});

function attachRemote(stream) {
  remoteVideo.srcObject = stream;
  remoteVideo.play().catch(() => setStatus("tap screen to enable audio"));
}

async function startHead() {
  startBtn.disabled = true;
  setStatus("starting camera…");
  let local;
  try {
    local = await getAVStream({ facingMode: "user" });
  } catch (e) {
    setStatus("camera/mic blocked — allow it and reload");
    startBtn.disabled = false;
    return;
  }
  selfVideo.srcObject = local;
  selfVideo.play().catch(() => {});

  // Unlock audio playback (Chrome autoplay policy needs a gesture-driven resume).
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (Ctx) await new Ctx().resume();
  } catch (_) {}

  await requestWakeLock();
  startScreen.classList.add("hidden");

  link = new RobotLink({
    room: ROOM,
    onRemoteStream: attachRemote,
    onState: setStatus,
    onPeerLeft: () => setStatus("driver left — waiting…"),
  });
  link.start(local);
}

startBtn.addEventListener("click", startHead);
// A tap anywhere can (re)enable audio if autoplay was blocked.
document.body.addEventListener("click", () => remoteVideo.play().catch(() => {}));
