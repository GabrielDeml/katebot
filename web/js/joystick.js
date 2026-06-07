// A simple touch/mouse virtual joystick.
//
// Reports normalized axes via onChange(v, w):
//   v = forward (+up, -down) in [-1, 1]
//   w = turn-right (+right, -left) in [-1, 1]
// Returns to (0, 0) on release. Uses Pointer Events (works for touch + mouse).

export class Joystick {
  constructor(el, { onChange } = {}) {
    this.el = el;
    this.onChange = onChange || (() => {});
    this.knob = document.createElement("div");
    this.knob.className = "joystick-knob";
    this.el.appendChild(this.knob);
    this.active = false;
    this.pointerId = null;
    this.v = 0;
    this.w = 0;

    this.el.addEventListener("pointerdown", (e) => this._down(e));
    this.el.addEventListener("pointermove", (e) => this._move(e));
    this.el.addEventListener("pointerup", (e) => this._up(e));
    this.el.addEventListener("pointercancel", (e) => this._up(e));
    this.el.addEventListener("lostpointercapture", (e) => this._up(e));
    this._center();
  }

  _down(e) {
    if (this.active) return;                              // ignore a 2nd/stray touch
    if (e.button !== undefined && e.button > 0) return;   // left mouse button only
    if (e.isPrimary === false) return;                    // primary pointer only
    this.active = true;
    this.pointerId = e.pointerId;
    try { this.el.setPointerCapture(e.pointerId); } catch (_) {}
    this._update(e);
  }

  _move(e) {
    if (!this.active || e.pointerId !== this.pointerId) return;
    this._update(e);
  }

  _up(e) {
    if (e.pointerId !== this.pointerId) return;
    this.active = false;
    this.pointerId = null;
    this.v = 0;
    this.w = 0;
    this._center();
    this.onChange(0, 0);
  }

  _update(e) {
    const rect = this.el.getBoundingClientRect();
    const r = Math.min(rect.width, rect.height) / 2;
    let dx = e.clientX - (rect.left + rect.width / 2);
    let dy = e.clientY - (rect.top + rect.height / 2);
    // clamp to circle
    const dist = Math.hypot(dx, dy);
    if (dist > r) { dx = (dx / dist) * r; dy = (dy / dist) * r; }
    this.knob.style.transform = `translate(${dx}px, ${dy}px)`;
    this.w = Math.max(-1, Math.min(1, dx / r));   // right = +
    this.v = Math.max(-1, Math.min(1, -dy / r));  // up = +
    this.onChange(this.v, this.w);
  }

  _center() {
    this.knob.style.transform = "translate(0px, 0px)";
  }
}
