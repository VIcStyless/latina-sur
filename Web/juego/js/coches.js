// Los carriles del barrio, el tráfico que va por ellos y lo que conduce el jugador: coches, bicis y motos.
import * as THREE from 'three';
import { Q, lerp, clamp, suave, TAU, vuelta, azar, elige } from './base.js';
import { contraCaja } from './mundo.js';
import { U } from './materiales.js';

const COLORES = { taxi: 0, patrulla: 0, autobus: 0 };
const f32 = a => a instanceof Float32Array ? a : new Float32Array(a.buffer, a.byteOffset, a.length);

// El campo de vuelo y el camino de servicio que lo une con la calle, seguido sobre el propio mapa
const CAMPO = [[-1500, 1085], [-1472, 1146], [-1429, 1206], [-1379, 1246], [-1329, 1268], [-1222, 1296], [-1110, 1324], [-1000, 1343], [-800, 1390], [-800, 2150], [-2750, 2150], [-2750, 1150], [-1700, 1150], [-1590, 1135], [-1540, 1120]];
const SALIDA = [[-1420, 85.4, 1365], [-1500, 86.1, 1343], [-1560, 86.9, 1332], [-1622, 87.7, 1322], [-1641, 88.3, 1291], [-1648, 89, 1231], [-1653, 89.4, 1217], [-1649, 89.3, 1201], [-1645.5, 89.3, 1188], [-1641, 89.4, 1172], [-1638, 89.6, 1139], [-1578, 89.8, 1086], [-1536, 89.8, 1046]]
  .flatMap((p, i, t) => { const q = t[i + 1], n = q ? Math.ceil(Math.hypot(q[0] - p[0], q[2] - p[2]) / 12) : 1; return Array.from({ length: n }, (_, k) => q ? p.map((v, e) => lerp(v, q[e], k / n)) : p); });
/** Una ruta sin ganchos: donde sale y vuelve casi al mismo punto en pocos metros, porque la calle lateral empieza al otro lado de la avenida, se corta recto. */
const sinGanchos = p => {
  const n = p.length / 3, r = [];
  for (let i = 0; i < n; i++) {
    r.push(p[i * 3], p[i * 3 + 1], p[i * 3 + 2]); let m = i;
    for (let k = i + 1, s = 0; k < n && s < 26; k++) { s += Math.hypot(p[k * 3] - p[k * 3 - 3], p[k * 3 + 2] - p[k * 3 - 1]); if (s > 5 && Math.hypot(p[k * 3] - p[i * 3], p[k * 3 + 2] - p[i * 3 + 2]) < 2.6 && Math.abs(p[k * 3 + 1] - p[i * 3 + 1]) < 1.5) m = k; }
    if (m > i) i = m - 1;
  }
  return r;
};
const enCampo = (x, z) => { let s = false; for (let i = 0, k = CAMPO.length - 1; i < CAMPO.length; k = i++) { const [ax, az] = CAMPO[i], [bx, bz] = CAMPO[k]; if ((az > z) !== (bz > z) && x < (bx - ax) * (z - az) / (bz - az) + ax) s = !s; } return s; };

// ------------------------------------------------------------------ carriles
export class Red {
  constructor({ a }) {
    const c = this.c = a.carril, P = this.P = a.punto; this.n = c.length / 10; this.largo = a.largo; this.vel = a.vel; this.en = a.enlace; this.ch = a.choque; this.cr = a.cruce; this.cab = a.cabeza; this.cabi = f32(a.cabezai);
    this.ac = new Float32Array(P.length / 3); this.v = new Float32Array(this.n); this.pega = new Uint8Array(this.n); this.rej = new Map(); this.entra = Array.from({ length: this.n }, () => []);
    for (let l = 0; l < this.n; l++) {
      const p = c[l * 10], n = c[l * 10 + 1]; let s = 0, g0 = 0, tuerce = 0, celda = null, cuesta = 0;
      for (let i = p; i < p + n; i++) {
        if (i > p) { const dx = P[i * 3] - P[i * 3 - 3], dz = P[i * 3 + 2] - P[i * 3 - 1], g = Math.atan2(dz, dx); s += Math.hypot(dx, P[i * 3 + 1] - P[i * 3 - 2], dz); if (i > p + 1) tuerce += Math.abs(vuelta(g - g0)); g0 = g; }
        if (i > p) { const L = Math.hypot(P[i * 3] - P[i * 3 - 3], P[i * 3 + 2] - P[i * 3 - 1]); if (L > .8) cuesta = Math.max(cuesta, Math.abs(P[i * 3 + 1] - P[i * 3 - 2]) / L); }
        this.ac[i] = s; const k = Math.floor(P[i * 3] / 48) * 65536 + Math.floor(P[i * 3 + 2] / 48);
        if (k !== celda) { celda = k; let h = this.rej.get(k); if (!h) this.rej.set(k, h = new Set()); h.add(l); }
      }
      this.largo[l] = s; const R = tuerce > .15 ? s / tuerce : 1e3; this.v[l] = Math.min(this.vel[l] || 8, Math.max(2.6, Math.sqrt(2.6 * R))); 
      const z = p + n - 1; this.pega[l] = cuesta > .25 ? 3 : tuerce > 1.9 && Math.hypot(P[z * 3] - P[p * 3], P[z * 3 + 2] - P[p * 3 + 2]) < 9 ? 1 : 0;      // lo que un coche no hace: subir un talud o dar media vuelta en cinco metros
      for (const b of this.salidas(l)) this.entra[b].push(l);
    }
    this.reloj = 0;
    // La red principal: los carriles desde los que se llega a todas partes. Las dársenas y los patios sueltos quedan fuera
    const llena = (de, sigue) => { const v = new Uint8Array(this.n), cola = [de]; v[de] = 1; while (cola.length) for (const b of sigue(cola.pop())) if (!v[b]) { v[b] = 1; cola.push(b); } return v; };
    this.pr = new Uint8Array(this.n).fill(1);
    for (let l = 0, veces = 0; l < this.n && veces < 40; l += 97) { if (this.rango(l) > 4) continue; veces++; const a = llena(l, b => this.salidas(b)), z = llena(l, b => this.entra[b]); let k = 0; for (let i = 0; i < this.n; i++) k += a[i] &= z[i]; if (k > this.n * .4) { this.pr = a; break; } }
  }
  salidas(l) { const c = this.c; return this.en.subarray(c[l * 10 + 2], c[l * 10 + 2] + c[l * 10 + 3]); }
  choques(l) { const c = this.c; return this.ch.subarray(c[l * 10 + 4], c[l * 10 + 4] + c[l * 10 + 5]); }
  rango(l) { return this.c[l * 10 + 9]; }
  /** ¿Pasa algún carril tan cerca de esta caja que un coche la rozaría? */
  pisa(b, m = .95) {
    const P = this.P, c = this.c, visto = new Set(), R = Math.hypot(b.hx, b.hz) + m;
    for (let i = Math.floor((b.x - 5) / 48); i <= Math.floor((b.x + 5) / 48); i++) for (let j = Math.floor((b.z - 5) / 48); j <= Math.floor((b.z + 5) / 48); j++) for (const l of this.rej.get(i * 65536 + j) || []) {
      if (visto.has(l)) continue; visto.add(l);
      for (let p = c[l * 10], e = p + c[l * 10 + 1] - 1; p < e; p++) {
        const ax = P[p * 3] - b.x, az = P[p * 3 + 2] - b.z, dx = P[p * 3 + 3] - P[p * 3], dz = P[p * 3 + 5] - P[p * 3 + 2], L = Math.hypot(dx, dz); if (Math.hypot(ax, az) > R + L || Math.abs(P[p * 3 + 1] - b.y0) > 2.5) continue;
        for (let s = 0, n = Math.ceil(L / .5); s <= n; s++) { const x = ax + dx * s / n, z = az + dz * s / n; if (Math.hypot(Math.max(0, Math.abs(x * b.ux + z * b.uz) - b.hx), Math.max(0, Math.abs(-x * b.uz + z * b.ux) - b.hz)) < m) return true; }
      }
    }
    return false;
  }
  /** El punto a `s` metros del comienzo: posición y rumbo. */
  punto(l, s, r) {
    let a = this.c[l * 10], b = a + this.c[l * 10 + 1] - 1; const ac = this.ac, P = this.P;
    while (b - a > 1) { const m = (a + b) >> 1; if (ac[m] <= s) a = m; else b = m; }
    const L = ac[b] - ac[a] || 1, t = (s - ac[a]) / L, i = a * 3, j = b * 3;
    r.x = P[i] + (P[j] - P[i]) * t; r.y = P[i + 1] + (P[j + 1] - P[i + 1]) * t; r.z = P[i + 2] + (P[j + 2] - P[i + 2]) * t; r.dx = (P[j] - P[i]) / L; r.dz = (P[j + 2] - P[i + 2]) / L;
    return r;
  }
  /** El carril más cercano y a qué altura de él se está. Con rumbo, solo los que van hacia allá. */
  cerca(x, z, rumbo = null, radio = 60, rangoMax = 6, principal = false) {
    let ml = -1, ms = 0, md = radio * radio; const P = this.P, c = this.c, hx = rumbo === null ? 0 : Math.cos(rumbo), hz = rumbo === null ? 0 : Math.sin(rumbo), R = Math.ceil(radio / 48);
    const visto = new Set();
    for (let i = -R; i <= R; i++) for (let j = -R; j <= R; j++) for (const l of this.rej.get((Math.floor(x / 48) + i) * 65536 + Math.floor(z / 48) + j) || []) {
      if (visto.has(l) || this.rango(l) > rangoMax || (principal && !this.pr[l])) continue; visto.add(l);
      for (let p = c[l * 10], e = p + c[l * 10 + 1] - 1; p < e; p++) {
        const ax = P[p * 3], az = P[p * 3 + 2], dx = P[p * 3 + 3] - ax, dz = P[p * 3 + 5] - az, L2 = dx * dx + dz * dz || 1e-6;
        if (rumbo !== null && (dx * hx + dz * hz) / Math.sqrt(L2) < .3) continue;
        const t = clamp(((x - ax) * dx + (z - az) * dz) / L2, 0, 1), d = (x - ax - dx * t) ** 2 + (z - az - dz * t) ** 2;
        if (d < md) { md = d; ml = l; ms = lerp(this.ac[p], this.ac[p + 1], t); }
      }
    }
    return ml < 0 ? null : { l: ml, s: ms, d: Math.sqrt(md) };
  }
  /** Verde 2, ámbar 1, rojo 0 al final del carril; 3 si no hay semáforo. */
  luz(l) { const c = this.c[l * 10 + 6]; return c < 0 ? 3 : this.luzDe(c, this.c[l * 10 + 7]); }
  luzDe(c, grupo) {
    const k = c * 6, dos = this.cr[k + 5] > 1.5, T = (this.reloj + this.cr[k + 4]) % (dos ? 52 : 44), s = dos && grupo ? T - 26 : T, v = dos ? 20 : 26;
    return s >= 0 && s < v ? 2 : s >= v && s < v + 3 ? 1 : 0;
  }
  /** En una dársena o un patio que en los datos no enlaza con ninguna calle: su carril hasta el final, si desde ahí se sale a una a la misma altura. */
  patio(de) {
    let mejor = null; const c = this.c, P = this.P;
    for (const g of de.g == null ? [null] : [de.g, de.g + Math.PI]) {
      const L = this.cerca(de.x, de.z, g, 14, 5); if (!L || this.pr[L.l] || this.salidas(L.l).length || this.largo[L.l] - L.s < 6) continue;
      const q = this.punto(L.l, this.largo[L.l], {}), S = this.cerca(q.x, q.z, null, 40, 5, true); if (!S || Math.abs(this.punto(S.l, S.s, {}).y - q.y) > 2.5 || (mejor && mejor.d <= S.d)) continue;
      const pts = [], p = c[L.l * 10]; for (let k = p, e = p + c[L.l * 10 + 1]; k < e; k++) if (this.ac[k] > L.s + 2) pts.push(P[k * 3], P[k * 3 + 1], P[k * 3 + 2]);
      mejor = { d: S.d, pts, metros: this.largo[L.l] - L.s, fin: { x: q.x, z: q.z, g: Math.atan2(q.dz, q.dx) } };
    }
    return mejor;
  }
  /** El camino más corto en tiempo de un sitio a otro, por carriles y en su sentido. */
  camino(de, a, fuera = false) {          // fuera: ya se viene de un patio, y no se vuelve a buscar otro (una vía aislada de dos sentidos no acabaría nunca)
    const O = !fuera && !enCampo(de.x, de.z) && this.patio(de); if (O) {
      const r = this.camino(O.fin, a, true), f = O.fin; if (!r) return null;
      let k = 0; for (let i = 0; i < Math.min(90, r.pts.length); i += 3) { const dx = r.pts[i] - f.x, dz = r.pts[i + 2] - f.z; if (dx * Math.cos(f.g) + dz * Math.sin(f.g) > .3 * Math.hypot(dx, dz)) { k = i; break; } }      // se entra en la calle hacia delante
      return { ...r, pts: [...O.pts, ...r.pts.slice(k)], metros: r.metros + O.metros };
    }
    const D = enCampo(de.x, de.z), A = enCampo(a.x, a.z), fin = SALIDA.at(-1), va = (p, q) => this.une(p, q, false) || this.une(p, q, true); if (D === A) return D ? null : va(de, a);
    // el aeródromo está tapiado: hasta su única salida se va por el camino de servicio
    const c = D ? va({ x: fin[0], z: fin[2] }, a) : va(de, { x: fin[0], z: fin[2] }), q = D ? de : a; if (!c) return null;
    let m = 0, d = 1e9; SALIDA.forEach((p, i) => { const k = Math.hypot(p[0] - q.x, p[2] - q.z); if (k < d) { d = k; m = i; } }); const tramo = SALIDA.slice(m), l = tramo.reduce((s, p, i) => s + (i ? Math.hypot(p[0] - tramo[i - 1][0], p[2] - tramo[i - 1][2]) : d), 0);
    return { carriles: c.carriles, pts: D ? [...tramo.flat(), ...c.pts] : [...c.pts, ...tramo.reverse().flat()], metros: c.metros + l };
  }
  une(de, a, pr) {
    const A = this.cerca(de.x, de.z, de.g ?? null, 80, 5, pr) || this.cerca(de.x, de.z, null, 160, 6, pr) || this.cerca(de.x, de.z, null, 900, 5, pr), B = this.cerca(a.x, a.z, null, 160, 5, pr) || this.cerca(a.x, a.z, null, 200, 6, pr) || this.cerca(a.x, a.z, null, 900, 5, pr);
    if (!A || !B) return null;
    // para llegar vale cualquiera de las dos manos de la calle, pero no si por la otra se pasa tan lejos que la parada no cuenta
    const pb = this.punto(B.l, B.s, {}), O = this.cerca(a.x, a.z, Math.atan2(-pb.dz, -pb.dx), 60, 5, pr), metas = new Map([[B.l, B.s]]); if (O && O.l !== B.l && O.d < B.d + 9 && (B.d >= 11 || O.d <= 11)) metas.set(O.l, O.s);
    let fin = -1;
    const g = new Float32Array(this.n).fill(1e9), padre = new Int32Array(this.n).fill(-1), P = this.P, c = this.c, bx = a.x, bz = a.z, h = [], hv = [];
    const h0 = l => { const i = (c[l * 10] + c[l * 10 + 1] - 1) * 3; return Math.hypot(P[i] - bx, P[i + 2] - bz) / 17; };
    const mete = (l, v) => { let i = h.push(l) - 1; hv.push(v); while (i) { const q = (i - 1) >> 1; if (hv[q] <= v) break; h[i] = h[q]; hv[i] = hv[q]; i = q; } h[i] = l; hv[i] = v; };
    const saca = () => { const r = h[0], l = h.pop(), v = hv.pop(); if (h.length) { let i = 0; for (;;) { let k = 2 * i + 1; if (k >= h.length) break; if (k + 1 < h.length && hv[k + 1] < hv[k]) k++; if (hv[k] >= v) break; h[i] = h[k]; hv[i] = hv[k]; i = k; } h[i] = l; hv[i] = v; } return r; };
    g[A.l] = 0; mete(A.l, 0); let vueltas = 0, primera = true;
    while (h.length && vueltas++ < 40000) {
      const l = saca(); if (metas.has(l) && !(primera && A.s > metas.get(l))) { fin = l; break; } primera = false;
      for (const b of this.salidas(l)) { const co = g[l] + this.largo[b] / Math.max(3, this.v[b]) + (this.rango(b) > 5 ? 6 : 0) + (this.c[b * 10 + 6] >= 0 ? 4 : 0) + this.pega[b] * 60; if (co < g[b]) { g[b] = co; padre[b] = l; mete(b, co + h0(b)); } }
    }
    if (fin < 0) return null;
    const sf = metas.get(fin), l = [fin]; for (let x = fin; x !== A.l && l.length < 3000;) { x = padre[x]; if (x < 0) return null; l.push(x); } l.reverse();
    const pts = []; l.forEach((x, i) => { const p = c[x * 10], n = c[x * 10 + 1], s0 = i ? 0 : A.s, s1 = i === l.length - 1 ? sf : 1e9; for (let k = p; k < p + n; k++) if (this.ac[k] >= s0 && this.ac[k] <= s1) pts.push(P[k * 3], P[k * 3 + 1], P[k * 3 + 2]); });
    return { carriles: l, pts: sinGanchos(pts), metros: l.reduce((t, x) => t + this.largo[x], 0) };
  }
}

// ------------------------------------------------------------------ dibujo
const mt = new Float32Array(16);
/** Matriz de una pieza en milímetros: dónde está, hacia dónde mira y cuánto cabecea y se tumba. */
export function pone(m, x, y, z, g, cab = 0, ala = 0, e = 1) {
  const cg = Math.cos(g), sg = Math.sin(g), cc = Math.cos(cab), sc = Math.sin(cab), ca = Math.cos(ala), sa = Math.sin(ala), k = .001 * e;
  const ax = cg * cc, ay = sc, az = sg * cc, ux = -cg * sc, uy = cc, uz = -sg * sc, lx = -sg, lz = cg;
  m[0] = ax * k; m[1] = ay * k; m[2] = az * k; m[3] = 0; m[4] = (ux * ca + lx * sa) * k; m[5] = uy * ca * k; m[6] = (uz * ca + lz * sa) * k; m[7] = 0; m[8] = (lx * ca - ux * sa) * k; m[9] = -uy * sa * k; m[10] = (lz * ca - uz * sa) * k; m[11] = 0; m[12] = x; m[13] = y; m[14] = z; m[15] = 1;
  return m;
}
const M = new THREE.Matrix4(), N = new THREE.Matrix4(), R = new THREE.Matrix4(), E = new THREE.Euler();
export function pintaCoche(mundo, sitios, c, d, ligero = false) {
  const f = sitios.coches[c.tipo], n = 'coche_' + c.tipo;
  pone(mt, c.x, c.y, c.z, c.g, c.cab || 0, c.ala || 0);
  if (d > 95) { mundo.pool(n, 2, false)?.pon(mt, 0, 128, c.cual); return; }
  mundo.pool(n + '_caja', d < Q.cocheA && !ligero ? 0 : d < Q.cocheB ? 1 : 2, false).pon(mt, 0, 128, c.cual);
  const po = mundo.pool(n + '_rueda', d < 22 ? 0 : 1, false); M.fromArray(mt);
  for (let k = 0; k < 4; k++) {
    const s = k % 2 ? 1 : -1;
    N.makeRotationFromEuler(E.set(0, -(k < 2 ? c.dir || 0 : 0) + (s > 0 ? Math.PI : 0), 0)).multiply(R.makeRotationZ(s > 0 ? c.vuelta : -c.vuelta)); N.setPosition((k < 2 ? f[2] : f[3]) * 10, f[5] * 10 + (c.sube?.[k] || 0) * 1000, s * f[4] * 10);
    po.pon(N.premultiply(M).elements, 0, 128, 0);
  }
  // Faros y pilotos encendidos al caer el sol, y los de freno a cualquier hora. El cristal ya trae la forma de cada coche
  const noche = U.uNoche.value > .35 && !c.vacio; pone(mt, c.x, c.y, c.z, c.g, c.cab || 0, c.ala || 0);
  if (noche) mundo.pool(n + '_faros', 0, false, false)?.pon(mt, 0, 128, 0);
  if (noche || (c.freno && !c.vacio)) mundo.pool(n + '_pilotos', 0, false, false)?.pon(mt, 0, 128, 200);
}

// ------------------------------------------------------------------ tráfico
const TIPOS = ['utilitario', 'utilitario', 'utilitario', 'berlina', 'berlina', 'todocamino', 'todocamino', 'furgoneta', 'taxi'];
const u = {}, w = {};
export class Trafico {
  constructor(mundo, red, sitios) { Object.assign(this, { mundo, red, sitios }); this.l = []; this.por = new Map(); }
  nuevo(tipo, l, s) {
    const f = this.sitios.coches[tipo], c = { tipo, cual: COLORES[tipo] ?? Math.floor(azar(12)), l, s, v: 0, largo: f[0] / 100, ancho: f[1] / 100, del: f[2] / 100, tras: f[3] / 100, r: f[5] / 100, vuelta: 0, dir: 0, espera: 0, antes: -1, ruta: [], x: 0, y: 0, z: 0, g: 0 };
    this.amplia(c); this.coloca(c); return c;
  }
  amplia(c) {
    while (c.ruta.length < 3) {
      const u2 = c.ruta.length ? c.ruta[c.ruta.length - 1] : c.l, s = this.red.salidas(u2); if (!s.length) return;
      let m = -1, b = s[0]; for (const x of s) { const p = Math.random() * (this.red.rango(x) > 5 ? .25 : 1) * (this.red.salidas(x).length ? 1 : .02) * (this.red.pega[x] ? .02 : 1); if (p > m) { m = p; b = x; } }
      c.ruta.push(b);
    }
  }
  enRuta(c, s, r) {
    let l = c.l;
    if (s < 0) { if (c.antes >= 0) { l = c.antes; s = Math.max(0, s + this.red.largo[l]); } else s = 0; }
    else for (const n of c.ruta) { if (s <= this.red.largo[l]) break; s -= this.red.largo[l]; l = n; }
    return this.red.punto(l, Math.min(s, this.red.largo[l]), r);
  }
  coloca(c) {
    const a = this.enRuta(c, c.s + c.del, u), ax = a.x, ay = a.y, az = a.z, b = this.enRuta(c, c.s + c.tras, w), dx = ax - b.x, dz = az - b.z, D = Math.hypot(dx, dz) || 1, t = -c.tras / (c.del - c.tras);
    c.x = b.x + dx * t; c.z = b.z + dz * t; const g = Math.atan2(dz, dx); c.y = b.y + (ay - b.y) * t; c.cab = Math.atan2(ay - b.y, D);
    c.dir = clamp(vuelta(Math.atan2(a.dz, a.dx) - g) * 1.2, -.6, .6); c.g = g;
  }
  nace(foco, mira, lejos) {
    const g = azar(TAU), r = azar(45, 170), x = foco.x + Math.cos(g) * r, z = foco.z + Math.sin(g) * r, h = this.red.rej.get(Math.floor(x / 48) * 65536 + Math.floor(z / 48)); if (!h) return;
    const cand = [...h].filter(l => this.red.rango(l) < 6 && this.red.largo[l] > 9); if (!cand.length) return;
    const l = elige(cand), s = azar(4, this.red.largo[l] - 3); this.red.punto(l, s, u); const dx = u.x - foco.x, dz = u.z - foco.z, d = Math.hypot(dx, dz);
    if (d < 40 || (lejos && d < 130 && dx * mira.x + dz * mira.z > d * .3)) return;
    if (this.l.some(o => Math.hypot(o.x - u.x, o.z - u.z) < 13)) return;
    const c = this.nuevo(this.red.rango(l) < 4 && Math.random() < .10 ? 'autobus' : elige(TIPOS), l, s); c.v = this.red.v[l] * .7; this.l.push(c);
  }
  /** `estorbos`: [{x, z, r, y}] que hay que no atropellar (el jugador, su coche y los vecinos). */
  actualiza(dt, foco, mira, estorbos, cuantos) {
    const red = this.red; red.reloj += dt;
    for (let i = 0; i < (this.hecho ? 2 : 90) && this.l.length < cuantos; i++) this.nace(foco, mira, this.hecho);
    if (this.l.length >= cuantos * .7) this.hecho = true;
    this.por.clear(); for (const c of this.l) { let h = this.por.get(c.l); if (!h) this.por.set(c.l, h = []); h.push(c); }
    for (let i = this.l.length - 1; i >= 0; i--) {
      const c = this.l[i], d = c.d = Math.hypot(c.x - foco.x, c.z - foco.z);
      if (!c.fijo && (d > 235 || c.muere)) { this.l.splice(i, 1); continue; }
      const L = red.largo[c.l], V = c.v; let vq = red.v[c.l] * (c.prisa || 1), hueco = 90, suya = V;
      const sig = c.ruta[0], falta = L - c.s - c.largo / 2;
      if (sig !== undefined && red.v[sig] < vq) vq = Math.min(vq, Math.sqrt(red.v[sig] ** 2 + 4 * Math.max(0, falta)));
      let ac = -c.s; const ls = [c.l, ...c.ruta];
      for (const l of ls) {                       // el de delante, en este carril o en los siguientes
        for (const o of this.por.get(l) || []) if (o !== c) { const g = ac + o.s - (o.largo + c.largo) / 2; if (ac + o.s > 0 && g < hueco && (l !== c.l || o.s > c.s)) { hueco = Math.max(.1, g); suya = o.v; } }
        ac += red.largo[l]; if (ac > 60) break;
      }
      const luz = red.luz(c.l), frena = V * V / 7;
      if ((luz === 0 || (luz === 1 && falta > frena)) && falta > -1 && falta - .6 < hueco) { hueco = Math.max(.1, falta - .6); suya = 0; }
      if (sig !== undefined && falta < 14 && falta > -1.5 && luz > 1) {       // cruce: si alguien ocupa un carril que corta el mío, espero
        let para = false;
        for (const x of red.choques(sig)) for (const o of this.por.get(x) || []) if (o !== c && !(o.espera > 4 && c.espera > 1 && o.id > c.id)) { para = true; break; }
        if (para && c.espera < 9 && falta < hueco) { hueco = Math.max(.1, falta); suya = 0; }
      }
      const cx = Math.cos(c.g), cz = Math.sin(c.g); c.pita = false;
      if (d < 130) for (const e of estorbos) {
        const ex = e.x - c.x, ez = e.z - c.z, ad = ex * cx + ez * cz, la = Math.abs(-ex * cz + ez * cx);
        if (ad > 0 && ad < 8 + V * 2.2 && la < c.ancho / 2 + (e.r || .3) + .35 && Math.abs((e.y ?? c.y) - c.y) < 3) { const g = ad - c.largo / 2 - (e.r || .3) - 1.1; if (g < hueco) { hueco = Math.max(.1, g); suya = 0; c.pita = c.espera > 3; } }
      }
      if (c.golpe > 0) { c.golpe -= dt; vq = 0; }
      const guarda = 1.7 + 1.15 * V + V * (V - suya) / (2 * Math.sqrt(1.7 * 2.6)), am = c.tipo === 'autobus' ? 1.1 : 1.75;
      const a = clamp(am * (1 - (V / Math.max(.1, vq)) ** 4 - (Math.max(1.7, guarda) / Math.max(.3, hueco)) ** 2), -7.5, 2);
      c.v = Math.max(0, V + a * dt); if (hueco < 1.2 && suya < .2) c.v = Math.max(0, c.v - 6 * dt); c.freno = a < -.6 || c.v < .15; c.espera = c.v < .3 ? c.espera + dt : 0;
      const av = c.v * dt; c.s += av; c.vuelta = (c.vuelta + av / c.r) % TAU;
      if (c.s > red.largo[c.l] && c.ruta.length) { c.s -= red.largo[c.l]; c.antes = c.l; c.l = c.ruta.shift(); if (!c.fijo) this.amplia(c); }
      else if (c.s >= red.largo[c.l]) { c.s = red.largo[c.l]; c.v = 0; if (d > 60 || c.espera > 9) c.muere = true; }        // la calle se acaba en el borde de los datos
      if (c.espera > 30 && luz !== 0 && d > 12 && (c.x - foco.x) * mira.x + (c.z - foco.z) * mira.z < d * .2) c.muere = true;   // un atasco sin salida se deshace cuando nadie mira
      if (d < 220) this.coloca(c);
    }
  }
  pinta(cam, mira) {
    for (const c of this.l) { const dx = c.x - cam.x, dz = c.z - cam.z, d = Math.hypot(dx, dz, c.y - cam.y); if (d < 260 && (d < 30 || dx * mira.x + dz * mira.z > -d * .25)) pintaCoche(this.mundo, this.sitios, c, d, Q.ligero); }
  }
  /** Las luces encendidas de los semáforos de alrededor. */
  semaforos(cam) {
    const { cab, cabi, reloj } = this.red, n = cab.length / 4, col = ['roja', 'ambar', 'verde'];
    if (!this.cerca || Math.hypot(this.cerca.x - cam.x, this.cerca.z - cam.z) > 30) { this.cerca = { x: cam.x, z: cam.z, l: [] }; for (let i = 0; i < n; i++) if (Math.hypot(cab[i * 4] - cam.x, cab[i * 4 + 2] - cam.z) < 190) this.cerca.l.push(i); }
    for (const i of this.cerca.l) {
      const pea = cabi[i * 3] > .5, c = Math.round(cabi[i * 3 + 1]), g = cab[i * 4 + 3] * Math.PI / 180; let k, baja;
      if (pea) { if (c < 0) continue; k = this.red.luzDe(c, cabi[i * 3 + 2]) === 0 ? 2 : 0; baja = k ? .25 : 0; }
      else { k = c < 0 ? 1 : this.red.luzDe(c, cabi[i * 3 + 2]); if (c < 0 && reloj % 1 > .5) continue; baja = k === 0 ? 0 : k === 1 ? .25 : .5; k = k === 0 ? 0 : k === 1 ? 1 : 2; }
      pone(mt, cab[i * 4] + Math.cos(g) * .253, cab[i * 4 + 1] - baja, cab[i * 4 + 2] + Math.sin(g) * .253, g); this.mundo.pool('semaforo_luz_' + col[k], 0, false, false)?.pon(mt, 0, 128, 200);
    }
  }
}

// ------------------------------------------------------------------ lo que conduce el jugador
const FICHA = {
  utilitario: { v: 44, a: 4.6, f: 8.6, agarre: 8.2 }, berlina: { v: 56, a: 6.4, f: 9.4, agarre: 8.8 }, todocamino: { v: 48, a: 5.4, f: 8.8, agarre: 7.8 }, furgoneta: { v: 39, a: 3.9, f: 7.8, agarre: 7 }, taxi: { v: 50, a: 5.4, f: 9, agarre: 8.4 }, patrulla: { v: 60, a: 7.2, f: 9.6, agarre: 9 }, autobus: { v: 26, a: 1.9, f: 5.6, agarre: 5.6 },
  bici: { v: 10.5, a: 2.6, f: 6.5, agarre: 8.5 }, moto: { v: 37, a: 6.4, f: 8.6, agarre: 9.4 },
};
export const DOS = {
  bici: { motor: false, base: 1.06, r: .33, sillin: [-.30, .80], dir: [.33, .72], puno: [.05, .30, .31], ped: [-.09, .31], ancho: .135 },
  moto: { motor: true, base: 1.38, r: .31, sillin: [-.29, .80], dir: [.40, .84], puno: [-.074, .33, .222], ped: [-.16, .33], ancho: .185 },
};
export class Vehiculo {
  constructor(mundo, sitios, tipo, x, y, z, g, cual = Math.floor(azar(12))) {
    const dos = DOS[tipo], f = dos ? [dos.base * 100 + 66, 56, dos.base * 50, -dos.base * 50, 0, dos.r * 100] : sitios.coches[tipo];
    Object.assign(this, { mundo, sitios, tipo, cual: COLORES[tipo] ?? cual, x, y, z, g, dos, f: FICHA[tipo], largo: f[0] / 100, ancho: f[1] / 100, del: f[2] / 100, tras: f[3] / 100, via: f[4] / 100, r: f[5] / 100, vx: 0, vz: 0, vy: 0, v: 0, vl: 0, dir: 0, vuelta: 0, cab: 0, ala: 0, tumba: 0, biela: 0, sube: [0, 0, 0, 0], mio: true, vacio: true, golpeMax: 0, dano: 0 });
  }
  mueve(dt, { gas = 0, gira = 0, mano = false }, otros = []) {
    const n = Math.max(1, Math.ceil(dt * Math.max(60, Math.abs(this.v) * 4))); this.golpe = 0;
    for (let i = 0; i < n; i++) this.paso(dt / n, gas, gira, mano, otros);
    this.vuelta = (this.vuelta + this.v * dt / this.r) % TAU;
  }
  paso(dt, gas, gira, mano, otros) {
    const F = this.f, cx = Math.cos(this.g), cz = Math.sin(this.g), moja = lerp(1, .68, this.moja || 0), aire = this.aire;
    let v = this.vx * cx + this.vz * cz, l = -this.vx * cz + this.vz * cx;
    const tope = gas < 0 ? 8 : F.v, atras = gas < 0 && v < .6, frena = (gas < 0 && v > .4) || (gas > 0 && v < -.4);
    if (!aire) {
      if (frena) v -= Math.sign(v) * Math.min(Math.abs(v), F.f * moja * dt * Math.abs(gas)); else if (gas) v += gas * (atras ? F.a * .65 : F.a * Math.pow(Math.max(0, 1 - Math.abs(v) / tope), .55) * 1.25) * dt;
      else v -= Math.sign(v) * Math.min(Math.abs(v), (this.dos && !this.dos.motor ? .35 : .9) * dt);
      v -= v * Math.abs(v) * .0009 * dt * (this.dos ? 2.5 : 1); if (mano) v -= Math.sign(v) * Math.min(Math.abs(v), 5.2 * moja * dt);
      v -= 9.8 * Math.sin(this.cabS || 0) * dt * (Math.abs(v) > .3 || gas ? 1 : 0);
    }
    const tG = gira * lerp(this.dos ? .55 : .62, this.dos ? .10 : .115, suave(2, F.v * .75, Math.abs(v))); this.dir += clamp(tG - this.dir, -dt * 3.4, dt * 3.4);
    let r = v * Math.tan(this.dir) / (this.del - this.tras); const rm = F.agarre * moja * (mano ? 1.5 : 1.05) / Math.max(1.5, Math.abs(v)); r = clamp(r, -rm, rm); if (aire) r *= .1;
    this.g = vuelta(this.g + r * dt); this.giraV = r;
    const ag = (mano ? 2.6 : F.agarre * 1.35) * moja * dt; l -= r * v * dt * (mano ? .95 : .25); if (!aire) l -= Math.sign(l) * Math.min(Math.abs(l), ag);
    this.derrapa = Math.abs(l) > 1.4 || (mano && Math.abs(v) > 5) ? clamp((Math.abs(l) - .6) / 5, .15, 1) : frena && Math.abs(v) > 9 ? .22 : 0;
    const ex = Math.cos(this.g), ez = Math.sin(this.g); this.vx = v * ex - l * ez; this.vz = v * ez + l * ex; this.x += this.vx * dt; this.z += this.vz * dt; this.v = v; this.vl = l; this.freno = frena || mano;
    // paredes, farolas y árboles: tres bolas a lo largo
    const rb = this.dos ? .28 : this.ancho / 2 * .94, por = this.dos ? [0] : this.largo > 7 ? [-1, -.5, 0, .5, 1] : [-1, 0, 1], q = { x: 0, z: 0 }, K2 = (this.largo ** 2 + this.ancho ** 2) / 12;
    for (const k of por) {
      const a = k * (this.largo / 2 - rb) + (this.del + this.tras) / 2 * .4, px = this.x + ex * a, pz = this.z + ez * a; q.x = px; q.z = pz;
      const yb = this.y + a * Math.tan(clamp(this.cabS || 0, -.3, .3)); this.mundo.empuja(q, yb + (this.dos ? .75 : .72), rb, this.dos ? undefined : yb + .26); for (const o of otros) if (Math.hypot(o.x - q.x, o.z - q.z) < 9) { const b = { x: o.x, z: o.z, hx: o.largo / 2, hz: o.ancho / 2, ux: Math.cos(o.g), uz: Math.sin(o.g), y0: o.y, y1: o.y + 1.6 }; if (contraCaja(q, this.y + .7, rb, b) > .01) this.toca = o; }
      const dx = q.x - px, dz = q.z - pz, D = Math.hypot(dx, dz); if (D < 1e-4) continue;
      const nx = dx / D, nz = dz / D, vn = this.vx * nx + this.vz * nz, na = ex * nz - ez * nx;
      // un roce en una punta empuja y gira: si solo empujara, el coche se quedaba pegado a la pared
      const w = this.dos ? 0 : clamp(a * D * na / (K2 + a * a), -.05, .05); this.g += w; this.x += dx + w * a * ez; this.z += dz - w * a * ex;
      if (vn < 0) { const re = (1 + (this.toca ? .1 : .22) * Math.min(1, -vn / 2.5)) / (this.dos ? 1 : 1 + (na * a) ** 2 / K2); this.vx -= nx * vn * re; this.vz -= nz * vn * re; const G = -vn; if (G > this.golpe) this.golpe = G; this.g += clamp(na * k * G * .012, -.05, .05); if (this.toca) { this.toca.golpe = 3.5; this.toca.v *= .3; } }
      this.toca = null;
    }
    this.apoya(dt, ex, ez);
  }
  apoya(dt, ex, ez) {
    const h = [], W = this.mundo, via = this.via; let n = 0, s = 0;
    const pts = this.dos ? [[this.del, 0], [this.tras, 0]] : [[this.del, -via], [this.del, via], [this.tras, -via], [this.tras, via]];
    for (const [a, b] of pts) { const g = W.suelo(this.x + ex * a - ez * b, this.z + ez * a + ex * b, this.y + .1, .5); h.push(g ? g.y : null); if (g) { n++; s += g.y; } if (g && g.agua > g.y + .5) this.hundido = true; }
    if (!n) { this.y += 0; return; }
    const m = s / n; for (let i = 0; i < h.length; i++) if (h[i] === null) h[i] = m;
    const del = this.dos ? h[0] : (h[0] + h[1]) / 2, tr = this.dos ? h[1] : (h[2] + h[3]) / 2, D = this.del - this.tras, y = tr + (del - tr) * (-this.tras / D);
    this.vy -= 9.8 * dt; const ny = this.y + this.vy * dt;
    if (ny <= y + .02 || (!this.aire && y - this.y > -.16 && this.vy < 1.2)) {
      const cae = this.vy; if (this.aire && cae < -4) this.golpe = Math.max(this.golpe, -cae * .5); const ay = this.y; this.y += (y - this.y) * (1 - Math.exp(-dt * (this.dos ? 34 : 22))); if (y > this.y + .3) this.y = y - .3;
      this.vy = clamp((this.y - ay) / dt, -3, this.dos ? 7 : 2.2) * .92; this.aire = false;
    } else { this.y = ny; this.aire = true; }
    const e = 1 - Math.exp(-dt * (this.aire ? 1.2 : 12)); this.cabS = Math.atan2(del - tr, D); const ac = clamp((this.v - (this.va ?? this.v)) / dt, -9, 6); this.va = this.v; this.acS = lerp(this.acS || 0, ac, 1 - Math.exp(-dt * 6));
    this.cab += ((this.aire ? this.cab * .5 : this.cabS + (this.dos ? 0 : this.acS * .0045)) - this.cab) * e;
    if (this.dos) { this.tumba += (clamp(Math.atan(this.v * (this.giraV || 0) / 9.8), -.75, .75) - this.tumba) * (1 - Math.exp(-dt * 7)); this.ala = this.tumba; }
    else { const as = Math.atan2(h[1] + h[3] - h[0] - h[2], 4 * via); this.ala += (-as - clamp(this.v * (this.giraV || 0) * .0052, -.05, .05) - this.ala) * e; for (let i = 0; i < 4; i++) this.sube[i] = clamp(h[i] - (y + (i < 2 ? this.del : this.tras) * Math.tan(this.cabS)) - (i % 2 ? 1 : -1) * via * Math.tan(-this.ala), -.09, .09); }
  }
  pinta(d) {
    if (!this.dos) { pintaCoche(this.mundo, this.sitios, this, d, false); return; }
    const w = this.mundo, D = this.dos, mo = D.motor, su = mo ? ['', '_b', '_c'][this.cual % 3] : '', nom = mo ? 'moto' : 'bici';
    this.m = new THREE.Matrix4().fromArray(pone(mt, this.x, this.y, this.z, this.g, this.cab, this.ala)); const dir = -this.dir * 1.3, la = mo ? .436 : .33;
    const pon = (n, mat) => w.pool(n, d < 25 ? 0 : 1, false)?.pon(mat.elements, 0, 128, this.cual % 12), T = (x, y, z) => new THREE.Matrix4().makeTranslation(x * 1000, y * 1000, z * 1000);
    pon(`${nom}_cuadro${mo ? su : ['', '_b', '_c'][this.cual % 3]}`, this.m);
    const eje = new THREE.Vector3(-Math.sin(la), Math.cos(la), 0), man = this.m.clone().multiply(T(D.dir[0], D.dir[1], 0)).multiply(new THREE.Matrix4().makeRotationAxis(eje, dir)); pon(`${nom}_manillar${su}`, man);
    const ru = new THREE.Matrix4().makeRotationZ(-this.vuelta); pon(nom + '_rueda', man.clone().multiply(T(D.base / 2 - D.dir[0], D.r - D.dir[1], 0)).multiply(ru)); pon(nom + '_rueda', this.m.clone().multiply(T(-D.base / 2, D.r, 0)).multiply(ru));
    if (!mo) { pon('bici_biela', this.m.clone().multiply(T(D.ped[0], D.ped[1], 0)).multiply(new THREE.Matrix4().makeRotationZ(-this.biela))); for (const s of [-1, 1]) { const g = this.biela + (s > 0 ? 0 : Math.PI); pon('bici_pedal', this.m.clone().multiply(T(D.ped[0] + .17 * Math.cos(g), D.ped[1] - .17 * Math.sin(g), s * D.ancho))); } }
    // en metros, para sentar encima a quien la lleva
    this.enM = this.m.clone().scale(new THREE.Vector3(1000, 1000, 1000)); this.giraM = -dir;
  }
}
