'use strict';
// Mapa 3D em canvas puro: projeção ortográfica, blocos desenhados de trás para a frente.
const FAIXAS = {
  '2.4': {lo: 2400, hi: 2490, ticks: [[2412, 1], [2437, 6], [2462, 11]]},
  '5': {lo: 5150, hi: 5850, ticks: [[5180, 36], [5320, 64], [5500, 100], [5660, 132], [5745, 149], [5825, 165]]},
  '6': {lo: 5925, hi: 7125, ticks: [[5955, 1], [6115, 33], [6435, 97], [6755, 161], [7075, 225]]},
};
const camera = {yaw: -.42, pit: .5};
const sonda = document.createElement('span');
sonda.hidden = true;
document.body.append(sonda);
const cor = v => { sonda.style.color = `var(--${v})`; return getComputedStyle(sonda).color; };

function criarMapa(cv, banda, girou, dica) {
  const b = FAIXAS[banda];
  let redes = [], alvos = [];
  function desenhar() {
    const w = cv.clientWidth, h = cv.clientHeight, q = devicePixelRatio || 1;
    if (!w) return;
    cv.width = w * q; cv.height = h * q;
    const g = cv.getContext('2d'); g.scale(q, q);
    const S = Math.min(w * .4, 230), Z = S * .7, H = 150;
    const ca = Math.cos(camera.yaw), sa = Math.sin(camera.yaw), sp = Math.sin(camera.pit), cp = Math.cos(camera.pit);
    const X = f => ((f - b.lo) / (b.hi - b.lo) * 2 - 1) * S;
    const P = (x, y, z) => [w / 2 + x * ca + z * sa, h * .66 + (z * ca - x * sa) * sp - y * cp];
    const poli = pts => { const p = new Path2D(); pts.forEach((v, i) => p[i ? 'lineTo' : 'moveTo'](...P(...v))); p.closePath(); return p; };
    const tinta = cor('ink'), suave = cor('mut'), fundo = cor('bg');
    g.font = '600 13px system-ui,sans-serif'; g.textAlign = 'center';
    g.strokeStyle = cor('line'); g.stroke(poli([[-S, 0, -Z], [S, 0, -Z], [S, 0, Z], [-S, 0, Z]]));
    g.fillStyle = suave;
    for (const [f, t] of b.ticks) {
      const x = X(f), p = P(x, 0, Z + 16);
      g.beginPath(); g.moveTo(...P(x, 0, -Z)); g.lineTo(...P(x, 0, Z)); g.stroke();
      g.fillText(t, p[0], p[1] + 8);
    }
    const c = P(0, 0, Z + 46); g.fillText('canal', c[0], c[1] + 12);
    alvos = [];
    const n = Math.max(3, redes.length), rotulos = [];
    redes.forEach((r, i) => {
      const z = ((i + .5) / n * 2 - 1) * Z, t = Z / n * .62, x0 = X(r.ini), x1 = X(r.fim);
      const y = Math.max(.03, Math.min(1, (r.sinal + 95) / 75)) * H, xs = sa < 0 ? x1 : x0;
      const faces = [
        [poli([[xs, 0, z - t], [xs, y, z - t], [xs, y, z + t], [xs, 0, z + t]]), '#000', .35],
        [poli([[x0, 0, z + t], [x1, 0, z + t], [x1, y, z + t], [x0, y, z + t]]), '#000', 0],
        [poli([[x0, y, z - t], [x1, y, z - t], [x1, y, z + t], [x0, y, z + t]]), '#fff', .3]];
      for (const [p, tom, a] of faces) {
        g.fillStyle = cor(r.papel); g.fill(p);
        g.globalAlpha = a; g.fillStyle = tom; g.fill(p); g.globalAlpha = 1;
        g.strokeStyle = fundo; g.lineWidth = 1.5; g.stroke(p);
      }
      alvos.push([faces.map(f => f[0]), r]);
      const nome = (r.ssid || 'Oculta'), txt = `${nome.length > 18 ? nome.slice(0, 17) + '…' : nome}  ${r.sinal} dBm`;
      const larg = g.measureText(txt).width;
      let p = banda === '2.4' ? P((x0 + x1) / 2, y, z) : P(x1, y * .5, z + t), x = banda === '2.4' ? p[0] - larg / 2 : p[0] + Math.abs(sa) * t * 2 + 12;
      x = Math.max(2, Math.min(w - larg - 2, x));
      rotulos.push([txt, x, p[1], larg]);
    });
    g.textAlign = 'left'; g.lineJoin = 'round';
    const postos = [];
    for (const [txt, x, y0, larg] of rotulos) {
      let y = y0;
      for (let k = 0; k < 40 && postos.some(o => x < o[0] + o[2] + 6 && o[0] < x + larg + 6 && Math.abs(o[1] - y) < 16); k++) y += 4;
      postos.push([x, y, larg]);
      g.strokeStyle = fundo; g.lineWidth = 5; g.strokeText(txt, x, y);
      g.fillStyle = tinta; g.fillText(txt, x, y);
    }
  }
  const girar = (x, y) => {
    camera.yaw = Math.max(-1, Math.min(1, camera.yaw + x));
    camera.pit = Math.max(.2, Math.min(1.2, camera.pit + y));
    girou();
  };
  let arrasto = null;
  cv.onpointerdown = e => { arrasto = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); };
  cv.onpointerup = cv.onpointercancel = () => { arrasto = null; };
  cv.onpointerleave = () => dica(null);
  cv.onpointermove = e => {
    if (arrasto) {
      girar((e.clientX - arrasto[0]) * .007, (e.clientY - arrasto[1]) * .006);
      arrasto = [e.clientX, e.clientY];
      return dica(null);
    }
    const g = cv.getContext('2d'), q = devicePixelRatio || 1;
    const m = [...alvos].reverse().find(([f]) => f.some(p => g.isPointInPath(p, e.offsetX * q, e.offsetY * q)));
    dica(m && `${m[1].ssids.join(', ') || 'Rede oculta'}\nCanal ${m[1].canal}, ${m[1].fim - m[1].ini} MHz de largura, ${m[1].sinal} dBm`, e);
  };
  cv.onkeydown = e => {
    const v = {ArrowLeft: [-.1, 0], ArrowRight: [.1, 0], ArrowUp: [0, -.1], ArrowDown: [0, .1]}[e.key];
    if (v) { e.preventDefault(); girar(...v); }
  };
  const ordem = {uso: 0, minha: 1, vizinho: 2};
  return {desenhar, definir(l) {
    redes = [...l].sort((p, q) => q.sinal - p.sinal).slice(0, 7).sort((p, q) => ordem[p.papel] - ordem[q.papel] || q.sinal - p.sinal);
    desenhar();
  }};
}
