// Bezugskurve nach dem Vorbild der Roxy-App: links bar und ml/s, rechts °C und g.

// Reihenfolge eines Messpunkts, siehe Shot.sample() in protocol.py
export const F = { t: 0, p: 1, pt: 2, f: 3, ft: 4, temp: 5, tt: 6, w: 7 };

export const SERIES = [
  { key: F.p, name: "Druck", color: "#f03a2c", width: 3 },
  { key: F.pt, name: "Solldruck", color: "#a5332b", width: 1.5 },
  { key: F.f, name: "Flow", color: "#3a72ff", width: 3 },
  { key: F.ft, name: "Sollflow", color: "#1c3d7d", area: true },
  { key: F.temp, name: "Temperatur", color: "#73fb76", width: 3, right: true },
  { key: F.tt, name: "Solltemperatur", color: "#3f8a47", width: 1.5, right: true },
  { key: F.w, name: "Gewicht", color: "#a68f2a", width: 3, right: true },
];
const DRAW_ORDER = [F.ft, F.pt, F.tt, F.w, F.temp, F.f, F.p].map((key) =>
  SERIES.find((s) => s.key === key));
const GAP_S = 2; // fehlen Daten, bleibt eine Lücke statt einer erfundenen Linie
const PAD = { left: 30, right: 38, top: 10, bottom: 26 };

export class Chart {
  constructor(box, onCursor) {
    this.box = box;
    this.canvas = box.appendChild(document.createElement("canvas"));
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", "Kurven für Druck, Flow, Temperatur und Gewicht über die Zeit");
    this.samples = [];
    this.minSpan = 10;
    this.cursor = null;
    this.onCursor = onCursor;
    this.observer = new ResizeObserver(() => this.draw());
    this.observer.observe(box);
    const move = (event) => this.point(event.clientX);
    box.addEventListener("pointerdown", move);
    box.addEventListener("pointermove", move);
    for (const end of ["pointerleave", "pointercancel"]) box.addEventListener(end, () => this.clear());
  }

  destroy() { this.observer.disconnect(); }

  set(samples, minSpan) {
    this.samples = samples;
    this.minSpan = minSpan;
    // Neue Werte dürfen die Stelle unter dem Finger nicht wegnehmen, nur ein neuer Bezug.
    if (this.cursor) this.cursor = samples.find((s) => s[F.t] === this.cursor[F.t]) ?? null;
    this.onCursor?.(this.cursor);
    this.draw();
  }

  clear() {
    this.cursor = null;
    this.onCursor?.(null);
    this.draw();
  }

  point(clientX) {
    if (!this.samples.length) return;
    const t = (clientX - this.box.getBoundingClientRect().left - PAD.left) / this.scale;
    this.cursor = this.samples.reduce((a, b) => (Math.abs(b[F.t] - t) < Math.abs(a[F.t] - t) ? b : a));
    this.onCursor?.(this.cursor);
    this.draw();
  }

  draw() {
    const { width, height } = this.box.getBoundingClientRect();
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    if (this.canvas.width !== Math.round(width * ratio) || this.canvas.height !== Math.round(height * ratio)) {
      this.canvas.width = Math.round(width * ratio);
      this.canvas.height = Math.round(height * ratio);
    }
    const g = this.canvas.getContext("2d");
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, width, height);

    const w = width - PAD.left - PAD.right;
    const h = height - PAD.top - PAD.bottom;
    const last = this.samples.at(-1)?.[F.t] ?? 0;
    const span = Math.max(last, this.minSpan);
    this.scale = w / span;
    // Normal 0 bis 10 und 0 bis 100; nur wenn Werte darüber liegen, wächst die Achse.
    const peak = this.samples.reduce((m, s) => Math.max(
      m, s[F.p], s[F.pt], s[F.f], s[F.ft], s[F.temp] / 10, s[F.tt] / 10, s[F.w] / 10), 10);
    const top = Math.ceil(peak / 2) * 2;
    const x = (t) => PAD.left + t * this.scale;
    const y = (v) => PAD.top + h - (Math.max(v, 0) / top) * h;

    g.font = "13px -apple-system, system-ui, sans-serif";
    g.lineWidth = 1;
    g.textBaseline = "middle";
    const stepY = top > 14 ? Math.ceil(top / 10) * 2 : 2;
    for (let v = 0; v <= top; v += stepY) {
      g.strokeStyle = "#444";
      g.beginPath();
      g.moveTo(PAD.left, y(v));
      g.lineTo(PAD.left + w, y(v));
      g.stroke();
      g.fillStyle = "#c4c4c4";
      g.textAlign = "right";
      if (v) g.fillText(v, PAD.left - 7, y(v));
      g.textAlign = "left";
      if (v) g.fillText(v * 10, PAD.left + w + 7, y(v));
    }
    g.textBaseline = "alphabetic";
    g.fillStyle = "#c4c4c4";
    const stepX = [5, 10, 20, 30, 60, 120, 300].find((s) => s * this.scale >= 52) ?? 600;
    for (let t = 0; t <= span; t += stepX) {
      g.textAlign = t ? "center" : "left";
      g.fillText(`${t} s`, x(t), height - 6);
    }

    for (const series of DRAW_ORDER) this.line(g, series, x, y);

    if (this.cursor) {
      const cx = x(this.cursor[F.t]);
      g.strokeStyle = "#ddd";
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(cx, PAD.top);
      g.lineTo(cx, PAD.top + h);
      g.stroke();
      for (const s of SERIES.filter((s) => s.width === 3)) {
        g.fillStyle = s.color;
        g.strokeStyle = "#111";
        g.lineWidth = 2;
        g.beginPath();
        g.arc(cx, y(this.cursor[s.key] / (s.right ? 10 : 1)), 5, 0, 7);
        g.fill();
        g.stroke();
      }
    }
  }

  line(g, series, x, y) {
    const value = (s) => y(s[series.key] / (series.right ? 10 : 1));
    const parts = [];
    this.samples.forEach((s, i) => {
      if (!i || s[F.t] - this.samples[i - 1][F.t] > GAP_S) parts.push([]);
      parts.at(-1).push(s);
    });
    g.lineJoin = g.lineCap = "round";
    for (const part of parts) {
      g.beginPath();
      part.forEach((s, i) => g[i ? "lineTo" : "moveTo"](x(s[F.t]), value(s)));
      if (series.area) {
        g.lineTo(x(part.at(-1)[F.t]), y(0));
        g.lineTo(x(part[0][F.t]), y(0));
        g.globalAlpha = 0.6;
        g.fillStyle = series.color;
        g.fill();
        g.globalAlpha = 1;
      } else {
        g.strokeStyle = series.color;
        g.lineWidth = series.width;
        g.stroke();
      }
    }
  }
}
