/* Ẹ̀rí landing page: the demo photos (listed in eri/web/landing.py), the scroll story and the "Disguise a photo" demo. Everything runs in the
   browser; nothing is uploaded. This is a simplified matcher, not the one in eri/matcher. The page's
   Content-Security-Policy forbids inline styles, so positions are set through the DOM. */
(async () => {
"use strict";
document.documentElement.classList.add("js");
/* texts in the page's language (eri/web/i18n/landing): tr("comparing", {n: 6}) */
const STR = JSON.parse(document.body.dataset.strings);
const PHOTOS = JSON.parse(document.body.dataset.photos);
const tr = (k, v = {}) => STR[k].replace(/\{(\w+)\}/g, (_, x) => v[x]);
const esc = s => String(s).replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const $ = id => document.getElementById(id);
const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- drawing kit ---------- */
const W = 640, H = 420;
const mk = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };
const rng = seed => { let s = seed % 2147483647; if (s <= 0) s += 2147483646; return () => (s = s * 16807 % 2147483647) / 2147483647; };
const lin = (c, x0, y0, x1, y1, st) => { const g = c.createLinearGradient(x0, y0, x1, y1); st.forEach((s, i) => g.addColorStop(i / (st.length - 1), s)); return g; };
const R = (c, x, y, w, h, f) => { c.fillStyle = f; c.fillRect(x, y, w, h); };
const circ = (c, x, y, r, f) => { c.beginPath(); c.arc(x, y, Math.max(.5, r), 0, 7); c.fillStyle = f; c.fill(); };
const ell = (c, x, y, rx, ry, f) => { c.beginPath(); c.ellipse(x, y, rx, ry, 0, 0, 7); c.fillStyle = f; c.fill(); };
const poly = (c, p, f) => { c.beginPath(); c.moveTo(p[0], p[1]); for (let i = 2; i < p.length; i += 2) c.lineTo(p[i], p[i + 1]); c.closePath(); c.fillStyle = f; c.fill(); };
const rr = (c, x, y, w, h, r, f) => { c.beginPath(); if (c.roundRect) c.roundRect(x, y, w, h, r); else c.rect(x, y, w, h); c.fillStyle = f; c.fill(); };
const pick = (r, a) => a[Math.floor(r() * a.length)];
const SKIN = ["#5a3825","#6b4429","#4a2e1e","#7a4f31","#3f271a","#8a5a3b"];
const SHIRT = ["#c0392b","#e5b432","#2e86ab","#f1efe8","#3c9a5f","#7d3c98","#d35400","#1f3a5f","#e17fa0","#16a085"];
function person(c, x, b, s, r, shirt) {
 R(c, x - s * .3, b - s * 1.05, s * .24, s * 1.05, "#2b2b33"); R(c, x + s * .06, b - s * 1.05, s * .24, s * 1.05, "#23232b");
 rr(c, x - s * .45, b - s * 2.25, s * .9, s * 1.3, s * .28, shirt || pick(r, SHIRT));
 rr(c, x + s * .08, b - s * 2.25, s * .37, s * 1.3, s * .2, "rgba(0,0,0,.18)");
 circ(c, x, b - s * 2.6, s * .33, pick(r, SKIN));
 if (r() < .35) ell(c, x, b - s * 2.85, s * .42, s * .2, pick(r, SHIRT));
}
function tree(c, x, b, s, r) {
 R(c, x - s * .07, b - s * .9, s * .14, s * .9, "#4e3320");
 for (let i = 0; i < 8; i++) circ(c, x + (r() - .5) * s * .9, b - s * (1 + r() * .6), s * (.26 + r() * .2), ["#2f6b35","#3d8443","#245a2b","#4a9550"][i % 4]);
}
function grain(cv, r, amt) {
 const c = cv.getContext("2d"), g = c.createRadialGradient(cv.width / 2, cv.height / 2, cv.height * .3, cv.width / 2, cv.height / 2, cv.width * .7);
 g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, "rgba(0,0,0,.28)"); c.fillStyle = g; c.fillRect(0, 0, cv.width, cv.height);
 const im = c.getImageData(0, 0, cv.width, cv.height), d = im.data;
 for (let i = 0; i < d.length; i += 4) { const n = (r() - .5) * amt; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
 c.putImageData(im, 0, 0);
}

const SCENES = [
 {id:"S-01", name: tr("s1_name"), seed:11, first:"16 Jul 2022", found: tr("s1_found"), shared:"Later shared as “voters chased away from this unit”.",
  draw(c, r) {
   R(c, 0, 0, W, H, lin(c, 0, 0, 0, 260, ["#8fc1e6","#e8eef0"]));
   for (let i = 0; i < 10; i++) circ(c, i * 70 + 10, 112, 34 + r() * 20, "#79a372");
   R(c, 0, 108, W, 150, "#ead9b8"); poly(c, [0,108,W,108,W,88,0,95], "#8a4b2e");
   for (let i = 0; i < 9; i++) { R(c, 24 + i * 70, 138, 38, 50, "#33424f"); R(c, 24 + i * 70, 161, 38, 3, "#ead9b8"); R(c, 42 + i * 70, 138, 3, 50, "#ead9b8"); }
   R(c, 0, 248, W, 10, "#cdb894");
   R(c, 0, 256, W, H - 256, lin(c, 0, 256, 0, H, ["#c99c62","#a67543"]));
   ell(c, 165, 312, 150, 18, "rgba(60,35,15,.28)");
   R(c, 62, 160, 6, 145, "#55575c"); R(c, 262, 160, 6, 145, "#55575c");
   for (let i = 0; i < 8; i++) poly(c, [40 + i * 31.25, 165, 71.25 + i * 31.25, 165, 70 + (i + 1) * 23.75, 128, 70 + i * 23.75, 128], i % 2 ? "#f3f3f3" : "#2d62b3");
   person(c, 135, 300, 20, r, "#1f3a5f"); person(c, 215, 300, 20, r, "#f1efe8");
   R(c, 85, 250, 170, 12, "#6a4a2d"); R(c, 92, 262, 8, 45, "#4e3620"); R(c, 240, 262, 8, 45, "#4e3620");
   for (const bx of [108, 180]) { c.globalAlpha = .88; rr(c, bx, 200, 52, 50, 4, "#dfe9f0"); c.globalAlpha = 1; R(c, bx - 2, 196, 56, 8, "#2d62b3"); R(c, bx + 18, 198, 16, 3, "#111"); }
   for (let i = 11; i >= 0; i--) person(c, 300 + i * 26, 380 - i * 8, 25 - i * 1.15, r);
   tree(c, 604, 330, 112, r);
  }},
 {id:"S-02", name: tr("s2_name"), seed:23, first:"20 Nov 2021", found: tr("s2_found"), shared:"Later shared as “polling unit shut down before noon”.",
  draw(c, r) {
   R(c, 0, 0, W, 250, lin(c, 0, 0, 0, 250, ["#d8ccb1","#c3b48d"]));
   R(c, 0, 250, W, H - 250, lin(c, 0, 250, 0, H, ["#8b6e4c","#5a4530"]));
   for (let i = 0; i < 4; i++) { R(c, 55 + i * 150, 8, 90, 7, "#fffbe8"); ell(c, 100 + i * 150, 16, 70, 10, "rgba(255,250,220,.35)"); }
   for (const x of [18, 542]) { R(c, x, 60, 80, 112, "#9bb7c9"); R(c, x + 38, 60, 4, 112, "#e3d8c0"); R(c, x, 112, 80, 4, "#e3d8c0"); }
   R(c, 140, 40, 360, 80, "#1d5a8e"); R(c, 170, 58, 300, 12, "#f4f8fb"); R(c, 212, 82, 216, 9, "#bcd6ec"); R(c, 250, 100, 140, 6, "#bcd6ec");
   circ(c, 590, 26, 14, "#f6f1e3"); R(c, 589, 16, 2, 10, "#222"); R(c, 589, 25, 8, 2, "#222");
   for (let k = 0; k < 3; k++) {
    const y = 200 + k * 66, sc = .8 + k * .3;
    for (let j = 0; j < 6; j++) { const x = 55 + j * 106 + (k % 2) * 30; if (r() < .85) { rr(c, x - 16 * sc, y - 18 * sc, 32 * sc, 24 * sc, 8 * sc, pick(r, SHIRT)); circ(c, x, y - 28 * sc, 10 * sc, pick(r, SKIN)); } }
    R(c, 10, y, 620, 12 * sc, "#eee6d3"); R(c, 10, y + 12 * sc, 620, 6 * sc, "#a99b7c");
    for (let j = 0; j < 7; j++) R(c, 40 + j * 85 + r() * 30, y + 2, 18 * sc, 8 * sc, "#ffffff");
   }
  }},
 {id:"S-03", name: tr("s3_name"), seed:37, first:"3 Feb 2019", found: tr("s3_found"), shared:"Later shared as “polling unit attacked this morning”.",
  draw(c, r) {
   R(c, 0, 0, W, 230, lin(c, 0, 0, 0, 230, ["#a39c94","#e3c597"]));
   for (let i = 0; i < 15; i++) { const w = 30 + r() * 40, h = 18 + r() * 52; R(c, i * 45 - 10, 212 - h, w, h, i % 2 ? "#8d877e" : "#7f796f"); }
   R(c, 0, 210, W, H - 210, lin(c, 0, 210, 0, H, ["#a5835a","#7a5b39"]));
   poly(c, [272,210,368,210,630,H,10,H], "#58544e");
   for (let i = 0; i < 7; i++) { const t0 = i / 7, t1 = t0 + .06, y0 = 210 + (H - 210) * t0, y1 = 210 + (H - 210) * t1, w0 = 1 + t0 * 7, w1 = 1 + t1 * 7; poly(c, [320 - w0, y0, 320 + w0, y0, 320 + w1, y1, 320 - w1, y1], "#e9e2c8"); }
   tree(c, 40, 310, 160, r); tree(c, 612, 318, 170, r); tree(c, 170, 228, 62, r); tree(c, 486, 230, 74, r);
   const fg = c.createRadialGradient(398, 262, 4, 398, 262, 80); fg.addColorStop(0, "rgba(255,190,90,.9)"); fg.addColorStop(1, "rgba(255,150,60,0)"); c.fillStyle = fg; c.fillRect(300, 180, 200, 160);
   for (let i = 0; i < 46; i++) { const t = i / 46, x = 400 + t * 130 + (r() - .5) * 50, y = 258 - t * 250, rad = 16 + t * 72, v = 40 + t * 70 | 0; circ(c, x, y, rad, `rgba(${v},${v - 3},${v - 6},${.62 - t * .3})`); }
   poly(c, [380,268,392,236,398,262,405,230,414,268], "#ff8c2a"); poly(c, [388,268,396,248,402,266,408,250,412,268], "#ffd36b");
   ell(c, 398, 270, 22, 5, "#1b1b1b");
   const crowd = []; for (let i = 0; i < 28; i++) crowd.push([90 + r() * 460, 258 + r() * 100]);
   crowd.sort((a, b) => a[1] - b[1]).forEach(p => person(c, p[0], p[1], 7 + (p[1] - 250) * .17, r));
  }},
 {id:"S-04", name: tr("s4_name"), seed:41, first:"22 Sep 2020", found: tr("s4_found"), shared:"Later shared as “ballot box snatched this afternoon”.",
  draw(c, r) {
   R(c, 0, 0, W, 300, lin(c, 0, 0, 0, 300, ["#6fb0df","#d4e9f3"]));
   for (const [cx, cy] of [[110, 70], [420, 50], [560, 110]]) for (let i = 0; i < 6; i++) circ(c, cx + (i - 3) * 18, cy + (r() - .5) * 14, 18 + r() * 12, "rgba(255,255,255,.92)");
   for (let i = 0; i < 17; i++) circ(c, i * 40, 286, 22 + r() * 16, i % 2 ? "#3f7d3a" : "#2f6b35");
   R(c, 0, 290, W, H - 290, lin(c, 0, 290, 0, H, ["#b98d55","#91663a"]));
   R(c, 0, 320, W, 50, "#4a4846"); R(c, 0, 342, W, 3, "#e8e2cc");
   for (const x of [90, 340, 600]) R(c, x, 80, 6, 232, "#5b4a3a");
   c.strokeStyle = "#2b2b2b"; c.lineWidth = 1.5; for (const dy of [0, 10]) { c.beginPath(); c.moveTo(0, 96 + dy); c.quadraticCurveTo(45, 118 + dy, 93, 88 + dy); c.quadraticCurveTo(216, 125 + dy, 343, 88 + dy); c.quadraticCurveTo(470, 125 + dy, 603, 88 + dy); c.quadraticCurveTo(625, 100 + dy, 640, 106 + dy); c.stroke(); }
   ell(c, 320, 322, 175, 12, "rgba(0,0,0,.35)");
   rr(c, 160, 204, 320, 112, 16, "#f1c232"); R(c, 168, 198, 304, 10, "#d9a81f"); R(c, 160, 266, 320, 9, "#1c1c1c"); R(c, 160, 282, 320, 5, "#1c1c1c");
   for (let i = 0; i < 6; i++) rr(c, 178 + i * 42, 216, 34, 36, 4, "#2d3e4c");
   R(c, 436, 220, 32, 86, "#2d3e4c"); R(c, 462, 214, 14, 40, "#9fc4d8");
   for (const x of [222, 418]) { circ(c, x, 314, 24, "#1b1b1b"); circ(c, x, 314, 10, "#9a9a9a"); }
   person(c, 118, 352, 22, r); person(c, 528, 350, 22, r); person(c, 566, 356, 21, r);
  }},
 {id:"S-05", name: tr("s5_name"), seed:53, first:"9 Jun 2018", found: tr("s5_found"), shared:"Later shared as “voting started before the official time”.",
  draw(c, r) {
   R(c, 0, 0, W, 200, lin(c, 0, 0, 0, 200, ["#e9cf9f","#f6e8cf"]));
   for (let i = 0; i < 5; i++) { const x = i * 135 - 10; R(c, x + 6, 120, 120, 140, "#3a2c22"); for (let j = 0; j < 8; j++) R(c, x + 14 + j * 13, 180 + (j % 3) * 18, 10, 12, pick(r, ["#e5b432","#c0392b","#3c9a5f","#f1efe8"])); poly(c, [x - 6, 124, x + 138, 124, x + 126, 96, x + 6, 96], i % 2 ? "#9ea4a8" : "#a55a3a"); R(c, x + 4, 120, 5, 140, "#6b5a48"); R(c, x + 122, 120, 5, 140, "#6b5a48"); }
   R(c, 0, 258, W, H - 258, lin(c, 0, 258, 0, H, ["#c29462","#986b3e"]));
   for (const [x, y, s, a, b] of [[140, 190, 92, "#d64541", "#f5f1e6"], [360, 176, 104, "#2f6fb0", "#f2c230"], [565, 196, 84, "#3c9a5f", "#f5f1e6"]]) {
    R(c, x - 2, y, 4, 92, "#3b3b3b");
    for (let k = 0; k < 8; k++) { c.beginPath(); c.moveTo(x, y); c.arc(x, y, s, Math.PI + k * Math.PI / 8, Math.PI + (k + 1) * Math.PI / 8); c.closePath(); c.fillStyle = k % 2 ? a : b; c.fill(); }
   }
   for (let i = 0; i < 8; i++) person(c, 70 + i * 72 + r() * 20, 300 + r() * 24, 18 + r() * 4, r);
   const sack = (x, y, st) => { rr(c, x, y, 74, 48, 16, "#efe7d4"); rr(c, x + 44, y, 30, 48, 14, "rgba(0,0,0,.08)"); R(c, x + 10, y + 18, 54, 6, st); R(c, x + 18, y + 30, 38, 4, st); };
   for (const [ox, st] of [[20, "#c0392b"], [410, "#2e86ab"]]) { for (let k = 0; k < 3; k++) sack(ox + k * 70, 370, st); for (let k = 0; k < 2; k++) sack(ox + 35 + k * 70, 326, st); sack(ox + 70, 282, st); }
  }},
 {id:"S-06", name: tr("s6_name"), seed:67, first:"11 Mar 2023", found: tr("s6_found"), shared:"Later shared as “ballot boxes left unguarded tonight”.",
  draw(c, r) {
   R(c, 0, 0, W, H, lin(c, 0, 0, 0, H, ["#04061a","#1b1642"]));
   for (let i = 0; i < 46; i++) circ(c, r() * W, r() * 230, 3 + r() * 12, `hsla(${200 + r() * 140 | 0},80%,70%,${.12 + r() * .2})`);
   for (const x of [170, 262, 378, 470]) { const d = (x - 320) * 1.4; poly(c, [x - 6, 152, x + 6, 152, x + d + 70, 0, x + d - 70, 0], "rgba(255,236,190,.12)"); }
   R(c, 150, 170, 340, 100, "#1c1c33"); R(c, 146, 148, 348, 9, "#3a3a55"); R(c, 146, 148, 8, 122, "#3a3a55"); R(c, 486, 148, 8, 122, "#3a3a55");
   R(c, 190, 184, 260, 48, "#d9d4ff"); R(c, 214, 198, 212, 7, "#4a3f8f"); R(c, 246, 213, 148, 5, "#4a3f8f");
   for (const x of [170, 262, 378, 470]) { const g = c.createRadialGradient(x, 154, 1, x, 154, 26); g.addColorStop(0, "#fffbe6"); g.addColorStop(1, "rgba(255,240,200,0)"); c.fillStyle = g; c.fillRect(x - 26, 128, 52, 52); }
   person(c, 300, 268, 16, r, "#f1efe8"); person(c, 344, 268, 15, r, "#e5b432");
   for (let row = 0; row < 4; row++) for (let i = 0; i < 16; i++) {
    const x = i * 42 + (row % 2) * 20 + r() * 10, y = 318 + row * 30, s = 1 + row * .16, f = row % 2 ? "#0b0b16" : "#07070f";
    rr(c, x - 22 * s, y, 44 * s, 70, 16 * s, f); circ(c, x, y - 6 * s, 13 * s, f);
    if (r() < .18) { c.strokeStyle = f; c.lineWidth = 7 * s; c.beginPath(); c.moveTo(x + 14 * s, y + 6); c.lineTo(x + 26 * s, y - 48 * s); c.stroke(); R(c, x + 22 * s, y - 60 * s, 10 * s, 16 * s, "#cfe8ff"); }
   }
  }}
];

/* ---------- matcher ---------- */
const N = 17, NC = 9, WORK = 320;
const T1 = .20, T2 = .235, SCALE = .4;
function gray(cv, maxW) {
 const s = Math.min(1, maxW / cv.width), w = Math.max(8, Math.round(cv.width * s)), h = Math.max(8, Math.round(cv.height * s));
 const t = mk(w, h), c = t.getContext("2d", {willReadFrequently: true}); c.imageSmoothingQuality = "high"; c.drawImage(cv, 0, 0, w, h);
 const d = c.getImageData(0, 0, w, h).data, g = new Float32Array(w * h);
 for (let i = 0; i < w * h; i++) g[i] = .299 * d[i * 4] + .587 * d[i * 4 + 1] + .114 * d[i * 4 + 2];
 return {w, h, g};
}
function integ(G) {
 const {w, h, g} = G, W1 = w + 1, I = new Float64Array(W1 * (h + 1));
 for (let y = 0; y < h; y++) { let row = 0; for (let x = 0; x < w; x++) { row += g[y * w + x]; I[(y + 1) * W1 + x + 1] = I[y * W1 + x + 1] + row; } }
 return {w, h, I, W1, G};
}
function box(T, x0, y0, x1, y1) {
 let a = Math.round(x0), b = Math.round(y0), e = Math.round(x1), f = Math.round(y1);
 a = Math.max(0, Math.min(T.w - 1, a)); e = Math.max(a + 1, Math.min(T.w, e)); b = Math.max(0, Math.min(T.h - 1, b)); f = Math.max(b + 1, Math.min(T.h, f));
 const I = T.I, W1 = T.W1;
 return (I[f * W1 + e] - I[b * W1 + e] - I[f * W1 + a] + I[b * W1 + a]) / ((e - a) * (f - b));
}
const words = n => Math.ceil(2 * n * (n - 1) / 32);
const GR = new Float32Array(N * N), HB = new Uint32Array(words(N)), HC = new Uint32Array(words(NC)), XS = new Int32Array(N + 1), YS = new Int32Array(N + 1);
/* rotated / mirrored sampling, used when refining */
function grid(T, cx, cy, ww, wh, ang, mir, n, out) {
 const cw = ww / n, ch = wh / n, co = Math.cos(ang), si = Math.sin(ang);
 for (let j = 0; j < n; j++) { const v = ((j + .5) / n - .5) * wh;
  for (let i = 0; i < n; i++) { let u = ((i + .5) / n - .5) * ww; if (mir) u = -u; const x = cx + u * co - v * si, y = cy + u * si + v * co; out[j * n + i] = box(T, x - cw / 2, y - ch / 2, x + cw / 2, y + ch / 2); } }
 return out;
}
/* axis-aligned fast path for the wide sweep */
function gridAA(T, x0, y0, ww, wh, n, out) {
 for (let i = 0; i <= n; i++) { XS[i] = Math.min(T.w, Math.max(0, Math.round(x0 + ww * i / n))); YS[i] = Math.min(T.h, Math.max(0, Math.round(y0 + wh * i / n))); }
 const I = T.I, W1 = T.W1;
 for (let j = 0; j < n; j++) { const b = YS[j], f = Math.max(YS[j + 1], b + 1);
  for (let i = 0; i < n; i++) { const a = XS[i], e = Math.max(XS[i + 1], a + 1); out[j * n + i] = (I[f * W1 + e] - I[b * W1 + e] - I[f * W1 + a] + I[b * W1 + a]) / ((e - a) * (f - b)); } }
 return out;
}
function hash(g, n, out) {
 out.fill(0); let b = 0;
 for (let j = 0; j < n; j++) for (let i = 0; i < n - 1; i++, b++) if (g[j * n + i + 1] > g[j * n + i]) out[b >> 5] |= 1 << (b & 31);
 for (let j = 0; j < n - 1; j++) for (let i = 0; i < n; i++, b++) if (g[(j + 1) * n + i] > g[j * n + i]) out[b >> 5] |= 1 << (b & 31);
 return out;
}
function pop(x) { x -= x >>> 1 & 0x55555555; x = (x & 0x33333333) + (x >>> 2 & 0x33333333); return Math.imul(x + (x >>> 4) & 0x0f0f0f0f, 0x01010101) >>> 24; }
function ham(a, b, n) { let s = 0; for (let k = 0; k < a.length; k++) s += pop(a[k] ^ b[k]); return s / (2 * n * (n - 1)); }
function texture(g) { let n = 0; for (let j = 0; j < N; j++) for (let i = 0; i < N - 1; i++) if (Math.abs(g[j * N + i + 1] - g[j * N + i]) > 3) n++; return n / (N * (N - 1)); }
/* screenshot bars: strip near-black or near-white rows (and columns) from each edge until real picture starts */
function trimBars(G) {
 const {w, h, g} = G;
 const bar = (n, at) => { let dk = 0, lt = 0; for (let k = 0; k < n; k++) { const v = at(k); if (v < 32) dk++; else if (v > 226) lt++; } return dk >= n * .8 || lt >= n * .8; };
 const edge = (len, isBar, fromEnd) => { for (let k = 0; k < len * .48; k++) { let ok = true; for (let m = 0; m < 6 && ok; m++) { const j = k + m; if (isBar(fromEnd ? len - 1 - j : j)) ok = false; } if (ok) return k; } return 0; };
 const rowBar = y => bar(w, k => g[y * w + k]);
 const y0 = edge(h, rowBar, false), y1 = h - edge(h, rowBar, true);
 const colBar = x => bar(y1 - y0, k => g[(y0 + k) * w + x]);
 const x0 = edge(w, colBar, false), x1 = w - edge(w, colBar, true);
 if (y1 - y0 < h * .2 || x1 - x0 < w * .2) return null;
 return (y0 > h * .03 || h - y1 > h * .03 || x0 > w * .03 || w - x1 > w * .03) ? {x0, y0, x1, y1} : null;
}
const frame = () => new Promise(res => requestAnimationFrame(() => res()));
let queue = Promise.resolve();
function search(qc, onProg) { const p = queue.then(() => run(qc, onProg)); queue = p.catch(() => {}); return p; }
async function run(qc, onProg) {
 const t0 = performance.now();
 const Q = gray(qc, WORK), QT = integ(Q);
 const base = [{x0: 0, y0: 0, x1: Q.w, y1: Q.h, bars: false}], tb = trimBars(Q);
 if (tb) base.push({...tb, bars: true});
 const vars = [], gc = new Float32Array(NC * NC);
 let tex = 1;
 for (const b of base) { const bh = b.y1 - b.y0;
  for (const [tt, bt, cap] of [[0, 0, ""], [.26, 0, "top"], [.26, .15, "both"]]) {
   const v = {x0: b.x0, x1: b.x1, y0: b.y0 + bh * tt, y1: b.y1 - bh * bt, bars: b.bars, cap};
   v.r = (v.x1 - v.x0) / (v.y1 - v.y0);
   const cx = (v.x0 + v.x1) / 2, cy = (v.y0 + v.y1) / 2, ww = v.x1 - v.x0, wh = v.y1 - v.y0;
   grid(QT, cx, cy, ww, wh, 0, false, N, GR); if (!vars.length) tex = texture(GR);
   v.h0 = hash(GR, N, new Uint32Array(words(N))); grid(QT, cx, cy, ww, wh, 0, true, N, GR); v.h1 = hash(GR, N, new Uint32Array(words(N)));
   grid(QT, cx, cy, ww, wh, 0, false, NC, gc); v.c0 = hash(gc, NC, new Uint32Array(words(NC))); grid(QT, cx, cy, ww, wh, 0, true, NC, gc); v.c1 = hash(gc, NC, new Uint32Array(words(NC)));
   vars.push(v);
  } }
 if (tex < .2) return {plain: true, ms: performance.now() - t0};
 let count = 0; const cands = [];
 for (let a = 0; a < ARCH.length; a++) {
  const T = ARCH[a].T, all = [];
  for (const v of vars) {
   const local = [], maxW = Math.min(T.w, T.h * v.r);
   for (let ww = maxW; ww >= maxW * .33; ww *= .91) {
    const wh = ww / v.r, st = Math.max(2, ww * .075);
    for (let y = 0; y <= T.h - wh + .01; y += st) for (let x = 0; x <= T.w - ww + .01; x += st) {
     gridAA(T, x, y, ww, wh, NC, gc); hash(gc, NC, HC); count++;
     const d0 = ham(HC, v.c0, NC), d1 = ham(HC, v.c1, NC), d = Math.min(d0, d1);
     if (local.length < 4 || d < local[local.length - 1].d) { local.push({a, v, x: x + ww / 2, y: y + wh / 2, ww, wh, ang: 0, mir: d1 < d0, d}); local.sort((p, q) => p.d - q.d); if (local.length > 4) local.pop(); }
    }
   }
   all.push(...local);
  }
  const fine = all.map(c => { grid(T, c.x, c.y, c.ww, c.wh, 0, false, N, GR); hash(GR, N, HB); return {...c, d: ham(HB, c.mir ? c.v.h1 : c.v.h0, N)}; }).sort((p, q) => p.d - q.d).slice(0, 3);
  cands.push(...fine);
  onProg && onProg((a + 1) / (ARCH.length + 1));
  await frame();
 }
 const refined = cands.map(c => { const o = refine(c); count += o.n; return o.best; }).sort((p, q) => p.d - q.d);
 onProg && onProg(1);
 const best = refined[0];
 const runner = refined.find(c => c.a !== best.a);
 return {best, runner, count, ms: performance.now() - t0, q: Q};
}
function refine(c) {
 const T = ARCH[c.a].T, hv = c.mir ? c.v.h1 : c.v.h0, r = c.v.r; let n = 0;
 const ev = (x, y, ww, ang) => { n++; grid(T, x, y, ww, ww / r, ang, false, N, GR); hash(GR, N, HB); return ham(HB, hv, N); };
 let best = {...c};
 for (const deg of [-6, -4, -2, 2, 4, 6]) { const ang = deg * Math.PI / 180, d = ev(c.x, c.y, c.ww, ang); if (d < best.d) best = {...best, ang, d}; }
 let sx = c.ww * .04, ss = .04, sa = Math.PI / 180;
 for (let it = 0; it < 5; it++) {
  let improved = true, guard = 0;
  while (improved && guard++ < 16) { improved = false;
   for (const [dx, dy, ds, da] of [[sx,0,0,0],[-sx,0,0,0],[0,sx,0,0],[0,-sx,0,0],[0,0,ss,0],[0,0,-ss,0],[0,0,0,sa],[0,0,0,-sa]]) {
    const ww = best.ww * (1 + ds), x = best.x + dx, y = best.y + dy, ang = best.ang + da, d = ev(x, y, ww, ang);
    if (d < best.d - 1e-9) { best = {...best, x, y, ww, wh: ww / r, ang, d}; improved = true; }
   } }
  sx /= 2; ss /= 2; sa /= 2;
 }
 return {best, n};
}
const level = d => d <= T1 ? "strong" : d <= T2 ? "possible" : "none";

/* ---------- altered copies: every one is stamped TEST SAMPLE (AGENTS.md rule 10) ---------- */
function stampTest(c, w, h, px, right) { c.save(); c.font = `700 ${px}px system-ui,sans-serif`; const tw = c.measureText("TEST SAMPLE").width; const x = right ? w - tw - px * 5 : 0; R(c, x, h - px * 1.6, tw + px, px * 1.6, "rgba(255,255,255,.85)"); c.fillStyle = "#1d1d1f"; c.fillText("TEST SAMPLE", x + px / 2, h - px * .45); c.restore(); }
/* altered copies of real photos say more, so a screenshot of the demo can't pass as news */
function stampSample(c, top) {
 c.save(); c.font = "700 15px 'Be Vietnam Pro',system-ui,sans-serif";
 const t = "TEST SAMPLE · NOT REAL NEWS", tw = c.measureText(t).width;
 rr(c, 8, top + 8, tw + 14, 24, 5, "rgba(0,0,0,.75)"); c.fillStyle = "#fff"; c.fillText(t, 15, top + 25); c.restore();
}
function wrap(c, text, maxW) { const words = text.split(/\s+/), lines = []; let ln = ""; for (const w of words) { const t = ln ? ln + " " + w : w; if (c.measureText(t).width > maxW && ln) { lines.push(ln); ln = w; } else ln = t; } if (ln) lines.push(ln); return lines; }
function makeCopy(src, o) {
 const sw = src.width, sh = src.height;
 let cw, ch, cx, cy;
 if (o.rect) { cw = o.rect.w; ch = o.rect.h; cx = o.rect.cx; cy = o.rect.cy; }
 else { cw = sw * (1 - o.crop); ch = sh * (1 - o.crop); if (o.square) { const m = Math.min(cw, ch); cw = ch = m; } cx = cw / 2 + (sw - cw) * o.px; cy = ch / 2 + (sh - ch) * o.py; }
 const outW = 480, outH = Math.round(outW * ch / cw);
 const img = mk(outW, outH), c = img.getContext("2d");
 const a = o.rot * Math.PI / 180, co = Math.abs(Math.cos(a)), si = Math.abs(Math.sin(a));
 const k = Math.max((outW * co + outH * si) / outW, (outW * si + outH * co) / outH);
 c.save(); c.translate(outW / 2, outH / 2); c.rotate(a); if (o.mirror) c.scale(-1, 1); const s = k * outW / cw; c.scale(s, s); c.drawImage(src, -cx, -cy); c.restore();
 let top = 0;
 if (o.caption && o.text.trim()) {
  c.font = "700 22px 'Be Vietnam Pro',system-ui,sans-serif";
  const lines = wrap(c, o.text.trim(), outW - 28).slice(0, 2), bh = 16 + lines.length * 27;
  R(c, 0, 0, outW, bh, "rgba(190,24,24,.94)"); c.fillStyle = "#fff"; lines.forEach((l, i) => c.fillText(l, 14, 33 + i * 27)); top = bh;
 }
 if (src.isPhoto) stampSample(c, top); else stampTest(c, outW, outH, 18);
 let out = img;
 if (o.bars) {
  const bar = Math.round(outH * .42); out = mk(outW, outH + bar * 2); const d = out.getContext("2d");
  R(d, 0, 0, out.width, out.height, "#000"); d.drawImage(img, 0, bar);
  d.fillStyle = "#fff"; d.font = "600 17px system-ui,sans-serif"; d.fillText("09:14", 22, 30); R(d, outW - 58, 18, 30, 13, "#fff"); R(d, outW - 26, 21, 3, 7, "#fff");
  d.font = "15px system-ui,sans-serif"; d.fillText("‹  Group chat", 18, 66);
 }
 return new Promise(res => { const url = out.toDataURL("image/jpeg", o.q), im = new Image(); im.onload = () => { const f = mk(out.width, out.height); f.getContext("2d").drawImage(im, 0, 0); res(f); }; im.onerror = () => res(out); im.src = url; });
}

/* ---------- rendering results ---------- */
function fit(cv, w, h) { if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } }
function quad(b) { const co = Math.cos(b.ang), si = Math.sin(b.ang), k = W / WORK; return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([p, q]) => { const u = p * b.ww / 2, v = q * b.wh / 2; return [(b.x + u * co - v * si) * k, (b.y + u * si + v * co) * k]; }); }
const fmtMs = ms => ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;

/* ---------- build archive ---------- */
async function loadPhoto(o) {
 if (!o || !o.src) return null;
 const im = new Image(); im.src = o.src;
 try { await im.decode(); return im; } catch { console.warn(`Ẹ̀rí demo: couldn't load ${o.src}, using the drawn scene.`); return null; }
}
/* cover-fit to W x H; false if the browser won't let the page read the pixels back */
function drawPhoto(c, im, o) {
 const s = Math.max(W / im.naturalWidth, H / im.naturalHeight) * o.zoom, w = im.naturalWidth * s, h = im.naturalHeight * s;
 c.imageSmoothingQuality = "high"; c.drawImage(im, (W - w) * o.fx, (H - h) * o.fy, w, h);
 try { c.getImageData(0, 0, 1, 1); return true; } catch { console.warn("Ẹ̀rí demo: the browser won't let the page read its photos. Using the drawn scenes."); return false; }
}
const canvas = () => { const cv = mk(W, H); return [cv, cv.getContext("2d", {willReadFrequently: true})]; };
const IMGS = await Promise.all(SCENES.map(s => loadPhoto(PHOTOS[s.id])));
const ARCH = SCENES.map((s, i) => {
 let [cv, c] = canvas();
 const photo = !!IMGS[i] && drawPhoto(c, IMGS[i], PHOTOS[s.id]);
 if (!photo) { [cv, c] = canvas(); s.draw(c, rng(s.seed)); grain(cv, rng(s.seed + 7), 14); }      // a tainted canvas can't be reused
 cv.isPhoto = photo;
 return {...s, cv, photo, T: integ(gray(cv, WORK)), url: cv.toDataURL("image/jpeg", .86)};
});
{
 const n = ARCH.filter(A => A.photo).length;
 if (n < ARCH.length) for (const id of ["demoNote", "faqPhotos"]) $(id).textContent = tr("mix", {photos: n, drawn: ARCH.length - n});
}
const BADGE = {strong: tr("label_strong"), possible: tr("label_possible"), none: tr("label_not_found")};
const TITLE = {strong: tr("seen"), possible: tr("maybe_seen"), none: tr("not_found", {n: ARCH.length})};
const NOT_FOUND = tr("not_found_rider");
function tags(b) {
 const area = (b.ww * b.wh) / (ARCH[b.a].T.w * ARCH[b.a].T.h), deg = Math.round(Math.abs(b.ang) * 180 / Math.PI), o = [];
 if (area < .9) o.push(tr("tag_crop", {n: Math.round(area * 100)})); if (b.mir) o.push(tr("tag_flip")); if (deg >= 2) o.push(tr("tag_turn", {n: deg}));
 if (b.v.cap) o.push(tr("tag_caption")); if (b.v.bars) o.push(tr("tag_bars")); return o;
}
function drawFound(cv, a, b, t) {
 fit(cv, W, H); const c = cv.getContext("2d"); c.drawImage(ARCH[a].cv, 0, 0); if (!b) return;
 const P = quad(b);
 c.save(); c.beginPath(); c.rect(0, 0, W, H); c.moveTo(P[0][0], P[0][1]); for (let i = 3; i >= 0; i--) c.lineTo(P[i][0], P[i][1]); c.closePath();
 c.fillStyle = `rgba(20,20,30,${.5 * Math.min(1, t * 1.5)})`; c.fill("evenodd");
 let L = 0; for (let i = 0; i < 4; i++) { const p = P[i], q = P[(i + 1) % 4]; L += Math.hypot(q[0] - p[0], q[1] - p[1]); }
 c.beginPath(); P.forEach((p, i) => i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1])); c.closePath();
 c.setLineDash([L * t, L]); c.lineWidth = 6; c.lineJoin = "round"; c.strokeStyle = "#ffd84d"; c.stroke(); c.restore();
}
function animateFound(cv, a, b) { if (RM || !b) { drawFound(cv, a, b, 1); return; } const t0 = performance.now(); const step = now => { const t = Math.min(1, (now - t0) / 700); drawFound(cv, a, b, 1 - (1 - t) ** 3); if (t < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); }
const captionOf = A => { const m = /“(.+?)”/.exec(A.shared); const s = m ? m[1] : "Share before they delete it"; return s[0].toUpperCase() + s.slice(1); };

/* ---------- hero pile ---------- */
const PILE = [
 {src: 2, square: true, crop: .2, px: .75, py: .3, rot: 3, mirror: true, r: "-9deg", y: "40px"},
 {src: 0, square: true, crop: .1, px: .5, py: .4, rot: -2, mirror: false, r: "-3deg", y: "0px"},
 {src: 3, square: true, crop: .2, px: .5, py: .55, rot: 2, mirror: true, r: "4deg", y: "18px"},
 {src: 1, square: true, crop: .1, px: .7, py: .7, rot: -3, mirror: false, r: "10deg", y: "56px"}
];
$("pile").innerHTML = PILE.map((p, i) => { const A = ARCH[p.src]; return `<button class="vc" type="button" aria-pressed="false" aria-label="${esc(tr("card_alt", {caption: captionOf(A)}))}"><span class="in"><span class="f front"><canvas width="480" height="480"></canvas><span class="cap"><b>“${esc(captionOf(A))}”</b>${esc(tr("forwarded"))}</span><span class="tap">${esc(tr("tap"))}</span></span><span class="f back"><canvas width="640" height="420"></canvas><span class="cap"><b>${esc(tr("first", {date: A.first}))}</b>${esc(A.found)}</span></span></span></button>`; }).join("");
const cards = [...document.querySelectorAll(".vc")];
cards.forEach((el, i) => { el.style.setProperty("--r", PILE[i].r); el.style.setProperty("--y", PILE[i].y); el.style.setProperty("--d", `${.15 + i * .1}s`); });
cards.forEach(c => c.addEventListener("click", () => c.setAttribute("aria-pressed", c.getAttribute("aria-pressed") !== "true")));
async function pile() {
 const qs = [];
 for (let i = 0; i < PILE.length; i++) {
  const p = PILE[i], A = ARCH[p.src];
  const qc = await makeCopy(A.cv, {...p, caption: true, text: captionOf(A), q: .5, bars: false});
  const fc = cards[i].querySelector(".front canvas"); fit(fc, qc.width, qc.height); fc.getContext("2d").drawImage(qc, 0, 0);
  drawFound(cards[i].querySelector(".back canvas"), p.src, null, 1);
  qs.push(qc);
 }
 return qs;
}

/* ---------- scroll story ---------- */
const HERO = {src: 2, crop: .38, px: .72, py: .35, rot: 3, mirror: true, square: false, bars: false, caption: true, text: "Polling unit attacked this morning. Share before they delete it", q: .5};
const sv = $("storyCv"), sx = sv.getContext("2d"), SW = 1280, SH = 840;
let storyBest = null, lastP = -1;
const D0 = (() => { const cw = W * (1 - HERO.crop), ch = H * (1 - HERO.crop); return {cx: cw / 2 + (W - cw) * HERO.px, cy: ch / 2 + (H - ch) * HERO.py, cw, rot: HERO.rot * Math.PI / 180}; })();
const ez = t => t <= 0 ? 0 : t >= 1 ? 1 : t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
const seg = (p, a, b) => ez((p - a) / (b - a));
const lerp = (a, b, t) => a + (b - a) * t;
function drawStory(p) {
 const capA = 1 - seg(p, .12, .28), u = seg(p, .3, .48), z = seg(p, .52, .74), bx = seg(p, .76, .9);
 const rot = lerp(D0.rot, 0, u), mf = u * u * (3 - 2 * u), cw = lerp(D0.cw, W, z), cx = lerp(D0.cx, W / 2, z), cy = lerp(D0.cy, H / 2, z);
 const co = Math.abs(Math.cos(rot)), si = Math.abs(Math.sin(rot)), k = Math.max((SW * co + SH * si) / SW, (SW * si + SH * co) / SH), s = SW / cw * k;
 sx.fillStyle = "#dfe2f6"; sx.fillRect(0, 0, SW, SH);
 for (const m of [-1, 1]) { const a = m < 0 ? 1 - mf : mf; if (a <= 0.001) continue; sx.save(); sx.globalAlpha = m < 0 ? 1 : a; sx.translate(SW / 2, SH / 2); sx.rotate(rot); sx.scale(m * s, s); sx.drawImage(ARCH[2].cv, -cx, -cy); sx.restore(); }
 if (capA > 0) {
  const bh = 128; sx.save(); sx.globalAlpha = capA; sx.translate(0, -(1 - capA) * bh);
  sx.fillStyle = "rgba(200,28,28,.95)"; sx.fillRect(0, 0, SW, bh); sx.fillStyle = "#fff"; sx.font = "700 44px 'Be Vietnam Pro',system-ui,sans-serif";
  sx.fillText("Polling unit attacked this morning.", 36, 56); sx.fillText("Share before they delete it", 36, 106); sx.restore();
  sx.save(); sx.globalAlpha = capA; sx.fillStyle = "rgba(255,255,255,.9)"; sx.beginPath(); sx.roundRect ? sx.roundRect(28, SH - 76, 300, 48, 24) : sx.rect(28, SH - 76, 300, 48); sx.fill();
  sx.fillStyle = "#1d1d1f"; sx.font = "italic 500 24px 'Be Vietnam Pro',system-ui,sans-serif"; sx.fillText("Forwarded copy", 52, SH - 44); sx.restore();
  if (ARCH[2].photo) { sx.save(); sx.globalAlpha = capA; sx.translate(0, -(1 - capA) * bh); sx.scale(2, 2); stampSample(sx, bh / 2); sx.restore(); }
 }
 if (bx > 0 && storyBest) {
  const P = quad(storyBest).map(q => [q[0] * 2, q[1] * 2]);
  sx.save(); sx.beginPath(); sx.rect(0, 0, SW, SH); sx.moveTo(P[0][0], P[0][1]); for (let i = 3; i >= 0; i--) sx.lineTo(P[i][0], P[i][1]); sx.closePath();
  sx.fillStyle = `rgba(20,20,40,${.5 * bx})`; sx.fill("evenodd");
  let L = 0; for (let i = 0; i < 4; i++) { const a = P[i], b = P[(i + 1) % 4]; L += Math.hypot(b[0] - a[0], b[1] - a[1]); }
  sx.beginPath(); P.forEach((q, i) => i ? sx.lineTo(q[0], q[1]) : sx.moveTo(q[0], q[1])); sx.closePath();
  sx.setLineDash([L * bx, L]); sx.lineWidth = 10; sx.lineJoin = "round"; sx.strokeStyle = "#ffd84d"; sx.stroke(); sx.restore();
 }
 stampTest(sx, SW, SH, 24, true);
 $("stamp").classList.toggle("on", p > .86);
 const beat = p < .12 ? 0 : p < .3 ? 1 : p < .5 ? 2 : p < .76 ? 3 : 4;
 document.querySelectorAll("#beats li").forEach((li, i) => li.classList.toggle("on", i === beat));
 $("sbar").style.width = (p * 100).toFixed(1) + "%";
}
const storySec = $("story");
function storyP() { const r = storySec.getBoundingClientRect(), span = storySec.offsetHeight - innerHeight; return span > 0 ? Math.min(1, Math.max(0, -r.top / span)) : 1; }
let ticking = false;
function onScroll() { if (ticking) return; ticking = true; requestAnimationFrame(() => { ticking = false; const p = RM ? 1 : storyP(); if (Math.abs(p - lastP) > .0005) { lastP = p; drawStory(p); } }); }
addEventListener("scroll", onScroll, {passive: true}); addEventListener("resize", onScroll);

/* ---------- disguise a photo ---------- */
const DS = {src: 2, r: {x: .42, y: .08, w: .5, h: .62}, flip: true, turn: false, cap: true, comp: true, shot: false};
let token = 0, deb = 0, upMode = false;
$("pick").innerHTML = ARCH.map((A, i) => `<button type="button" role="radio" aria-checked="${i === DS.src}" aria-label="${esc(A.name)}" data-i="${i}" tabindex="${i === DS.src ? 0 : -1}"></button>`).join("");
document.querySelectorAll("#pick button").forEach((b, i) => { b.style.backgroundImage = `url(${ARCH[i].url})`; });
const stage = $("stage"), frameEl = $("frame");
function placeFrame() { const r = DS.r; Object.assign(frameEl.style, {left: r.x * 100 + "%", top: r.y * 100 + "%", width: r.w * 100 + "%", height: r.h * 100 + "%"}); }
function setSrc(i) { DS.src = i; $("stageImg").src = ARCH[i].url; $("stageImg").alt = ARCH[i].name; document.querySelectorAll("#pick button").forEach(b => { b.setAttribute("aria-checked", +b.dataset.i === i); b.tabIndex = +b.dataset.i === i ? 0 : -1; }); }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function opts() {
 const A = ARCH[DS.src], r = DS.r;
 return {rect: {cx: (r.x + r.w / 2) * W, cy: (r.y + r.h / 2) * H, w: r.w * W, h: r.h * H}, rot: DS.turn ? 4 : 0, mirror: DS.flip, caption: DS.cap, text: captionOf(A), q: DS.comp ? .32 : .9, bars: DS.shot, square: false, crop: 0, px: .5, py: .5};
}
function setProg(p) { $("dProg").style.width = (p * 100).toFixed(0) + "%"; }
function waiting() { $("dBadge").className = "badge b-wait"; $("dBadge").textContent = tr("searching"); $("dTitle").textContent = tr("looking"); $("dMeta").textContent = tr("comparing", {n: ARCH.length}); }
async function runCopy() {
 upMode = false; stage.classList.remove("dim"); $("copyLbl").textContent = tr("altered"); $("copyNote").hidden = false; $("upErr").textContent = "";
 const my = ++token; waiting(); setProg(.05);
 const qc = await makeCopy(ARCH[DS.src].cv, opts()); if (my !== token) return;
 const dc = $("dCopy"); fit(dc, qc.width, qc.height); dc.getContext("2d").drawImage(qc, 0, 0);
 const res = await search(qc, p => my === token && setProg(p)); if (my !== token) return;
 show(res, DS.src);
}
function show(res, known) {
 if (res.plain) { $("dBadge").className = "badge b-none"; $("dBadge").textContent = BADGE.none; $("dTitle").textContent = TITLE.none; $("dMeta").textContent = `${NOT_FOUND} ${tr("plain")}`; $("dTags").innerHTML = ""; $("dTech").textContent = ""; drawFound($("dOrig"), 0, null, 0); return; }
 const b = res.best, A = ARCH[b.a], lv = level(b.d);
 $("dBadge").className = "badge b-" + lv; $("dBadge").textContent = BADGE[lv];
 $("dTitle").textContent = TITLE[lv];
 if (lv === "none") $("dMeta").textContent = known != null ? `${NOT_FOUND} ${tr("missed")}` : NOT_FOUND;
 else $("dMeta").textContent = tr("meta", {name: A.name, date: A.first});
 $("dTags").innerHTML = lv === "none" ? "" : tags(b).map(t => `<span>${esc(t)}</span>`).join("");
 $("dTech").textContent = tr("tech", {d: b.d.toFixed(2), max: T1.toFixed(2), count: res.count.toLocaleString(), time: fmtMs(res.ms)});
 const fb = $("dBadge"); fb.style.animation = "none"; void fb.offsetWidth; fb.style.animation = "";
 if (lv === "none") drawFound($("dOrig"), b.a, null, 0); else animateFound($("dOrig"), b.a, b);
}
const schedule = (ms = 160) => { clearTimeout(deb); deb = setTimeout(runCopy, ms); };
let drag = null;
frameEl.addEventListener("pointerdown", e => { drag = {h: e.target.dataset.h || "move", sx: e.clientX, sy: e.clientY, r: {...DS.r}, W: stage.clientWidth, H: stage.clientHeight}; frameEl.setPointerCapture(e.pointerId); e.preventDefault(); });
frameEl.addEventListener("pointermove", e => {
 if (!drag) return;
 const dx = (e.clientX - drag.sx) / drag.W, dy = (e.clientY - drag.sy) / drag.H, o = drag.r, MIN = .25; let {x, y, w, h} = o;
 if (drag.h === "move") { x = clamp(o.x + dx, 0, 1 - o.w); y = clamp(o.y + dy, 0, 1 - o.h); }
 else {
  if (drag.h.includes("e")) w = clamp(o.w + dx, MIN, 1 - o.x);
  if (drag.h.includes("s")) h = clamp(o.h + dy, MIN, 1 - o.y);
  if (drag.h.includes("w")) { const R = o.x + o.w; x = clamp(o.x + dx, 0, R - MIN); w = R - x; }
  if (drag.h.includes("n")) { const B = o.y + o.h; y = clamp(o.y + dy, 0, B - MIN); h = B - y; }
 }
 DS.r = {x, y, w, h}; placeFrame(); schedule(260);
});
const endDrag = () => { if (drag) { drag = null; schedule(40); } };
frameEl.addEventListener("pointerup", endDrag); frameEl.addEventListener("pointercancel", endDrag);
frameEl.addEventListener("keydown", e => {
 const k = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key]; if (!k) return; e.preventDefault();
 const r = {...DS.r}, st = .03;
 if (e.shiftKey) { r.w = clamp(r.w + k[0] * st, .25, 1 - r.x); r.h = clamp(r.h + k[1] * st, .25, 1 - r.y); } else { r.x = clamp(r.x + k[0] * st, 0, 1 - r.w); r.y = clamp(r.y + k[1] * st, 0, 1 - r.h); }
 DS.r = r; placeFrame(); schedule();
});
$("pick").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; setSrc(+b.dataset.i); runCopy(); });
$("pick").addEventListener("keydown", e => { const d = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[e.key]; if (!d) return; e.preventDefault(); const i = (DS.src + d + ARCH.length) % ARCH.length; setSrc(i); document.querySelector(`#pick [data-i="${i}"]`).focus(); runCopy(); });
document.querySelectorAll(".chip[data-k]").forEach(c => c.addEventListener("click", () => { const k = c.dataset.k; DS[k] = !DS[k]; c.setAttribute("aria-pressed", DS[k]); runCopy(); }));
$("back").addEventListener("click", runCopy);
async function checkUpload(file) {
 const err = $("upErr"); err.textContent = ""; if (!file) return;
 if (!/^image\/(jpeg|png|webp|gif)$/.test(file.type)) { err.textContent = tr("err_type"); return; }
 if (file.size > 15 * 1024 * 1024) { err.textContent = tr("err_big"); return; }
 let bmp; try { bmp = await createImageBitmap(file); } catch (e) { err.textContent = tr("err_open"); return; }
 const sc = Math.min(1, 960 / bmp.width), qc = mk(Math.max(1, Math.round(bmp.width * sc)), Math.max(1, Math.round(bmp.height * sc)));
 qc.getContext("2d").drawImage(bmp, 0, 0, qc.width, qc.height);
 upMode = true; stage.classList.add("dim"); $("copyLbl").textContent = tr("own"); $("copyNote").hidden = true;
 const dc = $("dCopy"); fit(dc, qc.width, qc.height); dc.getContext("2d").drawImage(qc, 0, 0);
 const my = ++token; waiting(); setProg(.05);
 const res = await search(qc, p => my === token && setProg(p)); if (my !== token) return; show(res, null);
}
$("file").addEventListener("change", e => { checkUpload(e.target.files[0]); e.target.value = ""; });
const lab = $("lab");
["dragenter", "dragover"].forEach(t => lab.addEventListener(t, e => { e.preventDefault(); stage.classList.add("drop"); }));
["dragleave", "drop"].forEach(t => lab.addEventListener(t, e => { e.preventDefault(); stage.classList.remove("drop"); }));
lab.addEventListener("drop", e => { const f = e.dataTransfer.files[0]; if (f) checkUpload(f); });
document.addEventListener("paste", e => { const it = [...(e.clipboardData?.items || [])].find(i => i.type.startsWith("image/")); if (!it) return; e.preventDefault(); checkUpload(it.getAsFile()); });

/* ---------- bento ---------- */
function fingerprint() {
 const T = ARCH[2].T; grid(T, T.w / 2, T.h / 2, T.w, T.h, 0, false, N, GR);
 const vals = [...GR], cv = $("fpCv"), c = cv.getContext("2d"), cw = cv.width / N, ch = cv.height / N, order = vals.map((_, i) => i).sort(() => Math.random() - .5);
 $("fpImg").src = ARCH[2].url; $("fpImg").alt = ARCH[2].name;
 const paint = n => { c.clearRect(0, 0, cv.width, cv.height); for (let k = 0; k < n; k++) { const i = order[k], v = vals[i] / 255; c.fillStyle = `rgba(255,255,255,${.12 + v * .88})`; c.beginPath(); c.roundRect ? c.roundRect((i % N) * cw + 2, Math.floor(i / N) * ch + 2, cw - 4, ch - 4, 5) : c.rect((i % N) * cw + 2, Math.floor(i / N) * ch + 2, cw - 4, ch - 4); c.fill(); } };
 return () => { if (RM) { paint(order.length); return; } const t0 = performance.now(); const step = now => { const t = Math.min(1, (now - t0) / 1400); paint(Math.round(order.length * t)); if (t < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); };
}
const fpRun = fingerprint();
let n24done = false;
function count24() { if (n24done) return; n24done = true; if (RM) return; const el = $("n24"), t0 = performance.now(); const step = now => { const t = Math.min(1, (now - t0) / 1200); el.textContent = Math.round(24 * (1 - (1 - t) ** 3)); if (t < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); }
const onView = new IntersectionObserver(es => es.forEach(e => {
 if (!e.isIntersecting) return; const el = e.target; el.classList.add("on"); onView.unobserve(el);
 if (el.id === "tPhoto") fpRun(); if (el.id === "t24") count24();
}), {threshold: .35});
["tPhoto", "tChat", "t24"].forEach(id => onView.observe($(id)));

/* side by side: the copy is a plain crop, so the same four spots can be marked on both pictures */
function duo() {
 const src = ARCH[3].cv, crop = {x: 200, y: 80, w: 380, h: 380 * 315 / 480}, pts = [[264, 142], [517, 118], [352, 250], [485, 298]];
 const dot = (c, x, y, n) => { circ(c, x, y, 31, "#1d1d1f"); circ(c, x, y, 27, "#ffd84d"); c.fillStyle = "#1d1d1f"; c.font = "700 36px system-ui,sans-serif"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(n, x, y + 1); };
 const draw = (id, r, stamp) => { const cv = $(id), c = cv.getContext("2d"), k = cv.width / r.w; c.drawImage(src, r.x, r.y, r.w, r.h, 0, 0, cv.width, cv.height); if (stamp) stampTest(c, cv.width, cv.height, 26); pts.forEach((p, i) => dot(c, (p[0] - r.x) * k, (p[1] - r.y) * k, i + 1)); };
 draw("duoA", crop, true); draw("duoB", {x: 0, y: 0, w: W, h: H}, false);
}
duo();

/* ---------- cases carousel ---------- */
const track = $("track"), stepBy = d => { const c = track.querySelector(".case"); track.scrollBy({left: d * (c.offsetWidth + 18), behavior: RM ? "auto" : "smooth"}); };
$("prev").addEventListener("click", () => stepBy(-1)); $("next").addEventListener("click", () => stepBy(1));
track.addEventListener("keydown", e => { if (e.key === "ArrowRight") { e.preventDefault(); stepBy(1); } if (e.key === "ArrowLeft") { e.preventDefault(); stepBy(-1); } });

/* ---------- nav location ---------- */
const links = [...document.querySelectorAll(".links a")];
const navObs = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) links.forEach(l => l.setAttribute("aria-current", l.getAttribute("href") === "#" + e.target.id)); }), {rootMargin: "-45% 0px -50% 0px"});
links.forEach(l => { const s = document.querySelector(l.getAttribute("href")); if (s) navObs.observe(s); });

/* ---------- boot ---------- */
setSrc(DS.src); placeFrame();
document.querySelectorAll(".chip[data-k]").forEach(c => c.setAttribute("aria-pressed", !!DS[c.dataset.k]));
drawStory(0); onScroll();
(async () => {
 const qc = await makeCopy(ARCH[2].cv, HERO);
 const cc = $("chatCv"); fit(cc, qc.width, qc.height); cc.getContext("2d").drawImage(qc, 0, 0);
 const sr = await search(qc); storyBest = sr.best; lastP = -1; onScroll();
 const qs = await pile();
 await runCopy();
 for (let i = 0; i < qs.length; i++) { const r = await search(qs[i]); if (!r.plain && level(r.best.d) !== "none") drawFound(cards[i].querySelector(".back canvas"), r.best.a, r.best, 1); }
})();
})();
