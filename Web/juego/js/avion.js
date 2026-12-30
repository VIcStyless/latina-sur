// Las avionetas de Cuatro Vientos: cómo ruedan, cómo vuelan y cómo se estrellan. Las cuentas son las de la versión de Windows. Y el paracaídas.
import * as THREE from 'three';
import { clamp, suave, vuelta, azar, TAU } from './base.js';

// Metros, metros por segundo y grados por segundo. `morro` y `eje`: dónde va la hélice. `pata`: del centro al suelo. `tercera`: la rueda del morro o la de la cola.
export const AVION = {
  cierzo:  { sube: 'a la Cierzo 2', largo: 7.8, alas: 10.6, morro: 2.62, eje: .08, pata: 1.28, via: 1.18, tercera: 1.52, empuje: 5.2, crucero: 56, perdida: 21.5, alabeo: 70, cabeceo: 34, reposo: 0, alta: .7 },
  alcotan: { sube: 'a la Alcotán', largo: 6.6, alas: 7.8, morro: 2.68, eje: .06, pata: 1.22, via: 1.12, tercera: -3.3, empuje: 9, crucero: 86, perdida: 27, alabeo: 165, cabeceo: 62, reposo: 9, alta: 0 },
  vencejo: { sube: 'a la Vencejo', largo: 6.4, alas: 8.2, morro: 2.32, eje: .12, pata: 1.42, via: .92, tercera: -3.18, empuje: 6.4, crucero: 54, perdida: 19, alabeo: 100, cabeceo: 46, reposo: 11, alta: 0 },
};
const G = 9.8, RAD = Math.PI / 180, V3 = () => new THREE.Vector3(), F = V3(), U = V3(), R = V3(), A = V3(), D = V3(), S = V3(), P = V3(), C = V3(), Qt = new THREE.Quaternion(), M = new THREE.Matrix4(), N = new THREE.Matrix4(), EX = new THREE.Vector3(1, 0, 0), EY = new THREE.Vector3(0, 1, 0), EZ = new THREE.Vector3(0, 0, 1);
const gira = (q, eje, a) => q.multiply(Qt.setFromAxisAngle(eje, a));

export class Avion {
  constructor(mundo, tipo, x, y, z, g, cual = 0) {
    const f = AVION[tipo];
    // para lo que anda por el suelo solo cuenta el fuselaje: por debajo del ala se pasa
    Object.assign(this, { mundo, tipo, f, cual, x, y, z, g, vuela: true, dos: null, largo: f.largo * .86, ancho: 1.2, vel: V3(), q: new THREE.Quaternion(), v: 0, vx: 0, vz: 0, vy: 0, dir: 0, cab: 0, ala: 0, gas: 0, timon: 0, vueltas: 0, helice: azar(TAU), enAire: 0, sobre: 0, apoya: true, pierde: false, roto: false, dano: 0, golpe: 0, mio: true, vacio: true, aterrizajes: 0 });
    this.orienta(g, f.reposo * RAD, 0);
  }
  orienta(g, cab, ala) { this.q.setFromAxisAngle(EY, -g); gira(this.q, EZ, cab); gira(this.q, EX, ala); this.angulos(); }
  ejes() { F.copy(EX).applyQuaternion(this.q); U.copy(EY).applyQuaternion(this.q); R.copy(EZ).applyQuaternion(this.q); }
  angulos() { this.ejes(); this.g = Math.atan2(F.z, F.x); this.cab = Math.asin(clamp(F.y, -1, 1)); this.ala = Math.atan2(-R.y, U.y); }
  /** El suelo o el tejado que hay debajo; donde el detalle no ha llegado, el terreno a lo lejos. */
  alto(x, z, y, sube) { const s = this.mundo.suelo(x, z, y, sube); return s ? s.y : this.mundo.altura(x, z); }
  /** Se apaga y se queda donde está. */
  para() { this.vel.set(0, 0, 0); this.v = this.gas = 0; }
  /** `m`: {gas, gira, morro, freno, mira: {g, c}}. Con `mira` se señala hacia dónde ir; sin ella, los mandos van directos. */
  mueve(dt, m) {
    const n = Math.max(1, Math.ceil(dt * Math.max(60, this.vel.length() * 1.25))); this.golpe = 0;
    for (let i = 0; i < n && !this.roto; i++) this.paso(dt / n, m);
    this.v = this.vel.length(); this.vx = this.vel.x; this.vz = this.vel.z; this.vueltas = m.gas === null ? this.gas * .6 : .25 + this.gas * .75; this.helice = (this.helice + this.vueltas * 57 * dt) % TAU;
  }
  paso(dt, m) {
    const f = this.f, V = this.vel; this.gas = m.gas === null ? Math.max(0, this.gas - dt * .3) : clamp(this.gas + m.gas * dt * .55, 0, 1);
    // en el aire: todo por kilo, así que son aceleraciones
    this.ejes(); const rap = V.length(), del = Math.max(1, V.dot(F)), at = Math.atan2(-V.dot(U), del) / RAD;
    const cz = at < 15 ? clamp(.32 + at * .074, -.9, 1.43) : Math.max(.45, 1.43 - (at - 15) * .075), kl = G / (1.43 * f.perdida ** 2), kd = f.empuje * .45 / f.crucero ** 2;
    this.pierde = !this.apoya && (at > 16 || rap < f.perdida * .82); if (rap > .01) D.copy(V).divideScalar(rap); else D.copy(F);
    S.copy(U).addScaledVector(D, -U.dot(D)).normalize();
    A.copy(F).multiplyScalar(f.empuje * this.gas * Math.max(0, 1 - .55 * (del / f.crucero) ** 2)).addScaledVector(S, Math.min(kl * rap * rap * cz, G * 6)).addScaledVector(D, -kd * rap * rap * (1 + .35 * cz * cz)).addScaledVector(R, -V.dot(R) * Math.min(3.2, rap * .11));
    A.y -= G; V.addScaledVector(A, dt).clampLength(0, f.crucero * 1.45);
    C.set(this.x, this.y + f.pata, this.z); this.rueda(dt, m); if (this.roto) return;
    if (!this.apoya) this.manda(dt, m);
    C.addScaledVector(V, dt); this.angulos(); this.choca(); this.x = C.x; this.y = C.y - f.pata; this.z = C.z;
    if (C.y > 1500) V.y = Math.min(V.y, 0);
  }
  /** En el suelo: patas, frenos y dirección. */
  rueda(dt, m) {
    const f = this.f, V = this.vel, del = f.tercera > 0 ? -.28 : .58, rep = f.tercera < 0 ? Math.tan(f.reposo * RAD) * -f.tercera : 0; let tocan = 0, alza = -1e9; const h = [];
    this.sobre = Math.max(0, C.y - f.pata - this.alto(C.x, C.z, C.y, 0));
    if (this.sobre > 14) { this.apoya = false; this.enAire += dt; return; }
    for (const [a, b, c] of [[del, -f.via, 0], [del, f.via, 0], [f.tercera, 0, rep]]) {
      P.set(a, c - f.pata, b).applyQuaternion(this.q).add(C); const s = this.alto(P.x, P.z, P.y, 1.5); h.push([P.x, s, P.z]);
      if (P.y <= s + .06) { tocan++; alza = Math.max(alza, s - P.y); }
    }
    const antes = this.apoya; this.apoya = tocan > 0 && V.y < 1.6; if (!this.apoya) { this.enAire += dt; return; }
    if (!antes) {
      const cae = -V.y; if (cae > 9 || Math.abs(this.ala) > 38 * RAD || this.cab < -22 * RAD) { this.roto = true; return; }
      this.dano += Math.max(0, cae - 3.5) * .6; this.golpe = Math.max(this.golpe, cae); if (this.enAire > 4) this.aterrizajes++; this.enAire = 0;
    }
    V.y = Math.max(V.y, 0); if (alza > 0) C.y += Math.min(alza, .4);
    // se posa sobre el terreno poco a poco, y con velocidad deja levantar el morro
    const mx = (h[0][0] + h[1][0]) / 2, my = (h[0][1] + h[1][1]) / 2, mz = (h[0][2] + h[1][2]) / 2, s = f.tercera > 0 ? 1 : -1, llano = Math.hypot(V.x, V.z), aire = clamp(llano / f.perdida, 0, 1.3), k = q => 1 - Math.exp(-dt * q);
    const plano = Math.atan2((h[2][1] - my) * s, Math.hypot(h[2][0] - mx, h[2][2] - mz)), tira = m.mira ? clamp((m.mira.c / RAD + 6) / 12, 0, 1) : Math.max(0, m.morro || 0);
    const quiere = plano + f.reposo * RAD * (1 - suave(.35, .75, aire)) + RAD * Math.max(tira * 11 * suave(.55, 1, aire), this.gas > .5 ? 9.5 * suave(1, 1.18, aire) : 0);
    const ladea = -Math.atan2(h[1][1] - h[0][1], Math.hypot(h[1][0] - h[0][0], h[1][2] - h[0][2])); this.timon += ((m.gira || 0) - this.timon) * k(3);
    this.orienta(this.g + this.timon * clamp(llano * 7, 0, 42) * (1 - .72 * clamp(aire, 0, 1)) * RAD * dt, this.cab + (quiere - this.cab) * k(3.5), this.ala + (ladea - this.ala) * k(6));
    // rozamiento: poco rodando, mucho frenando y casi nada de lado
    const cg = Math.cos(this.g), sg = Math.sin(this.g), roza = (m.freno ? 5.2 : this.gas < .04 ? .9 : .22) * dt; let l = V.x * cg + V.z * sg; const w = (-V.x * sg + V.z * cg) * Math.exp(-6 * dt);
    l = Math.abs(l) < roza && this.gas < .1 ? 0 : l - Math.sign(l) * roza; V.x = cg * l - sg * w; V.z = sg * l + cg * w;
  }
  /** Los mandos en el aire. */
  manda(dt, m) {
    const f = this.f, V = this.vel, fuerza = clamp(V.length() / f.perdida - .25, .08, 1.15) * (this.pierde ? .45 : 1) * dt * RAD; let ala, morro, pie = 0; this.angulos();
    if (m.mira) {
      let c = m.mira.c + 6 * RAD;                                                          // la cámara va por encima y mira un poco hacia abajo
      if (this.enAire < 3.5 && this.gas > .5) c = Math.max(c, 7 * RAD);                     // recién despegada no se va contra el suelo
      else if (this.sobre < 7 && this.gas < .4 && V.y < 0) c = Math.max(c, (3.5 - this.sobre * .6) * RAD);      // recogida al aterrizar
      // si se mira hacia atrás, vira hacia ese lado sin perder la altura: el blanco siempre queda por delante
      const va = vuelta(m.mira.g - this.g) / RAD, g = this.g + clamp(va, -60, 60) * RAD; P.set(Math.cos(g) * Math.cos(c), Math.sin(c), Math.sin(g) * Math.cos(c)).applyQuaternion(Qt.copy(this.q).invert());
      const x = Math.max(.05, P.x); ala = clamp((clamp(va * 2.1, -62, 62) - this.ala / RAD) / 26, -1, 1);
      morro = clamp(Math.atan2(P.y, x) / RAD / 11 + Math.abs(Math.sin(this.ala)) * Math.min(1, Math.abs(va) / 12), -1, 1); pie = clamp(Math.atan2(P.z, x) / RAD / 24, -1, 1);
    } else {
      // con la palanca suelta se endereza sola; y al ladearse, tira un poco para no perder altura
      const x = m.gira || 0, y = m.morro || 0; ala = Math.abs(x) > .08 ? clamp((x * 58 - this.ala / RAD) / 20, -1, 1) : clamp(-this.ala / RAD / 32, -.7, .7);
      const llano = this.enAire < 3.5 && this.gas > .5 ? 7 : this.sobre < 7 && this.gas < .4 && V.y < 0 ? 3.5 - this.sobre * .6 : 1.5;
      morro = Math.abs(y) > .08 ? clamp((y * 32 - this.cab / RAD) / 14, -1, 1) : clamp((llano - this.cab / RAD) / 14, -.7, .7); morro = clamp(morro + Math.abs(Math.sin(this.ala)) * .55, -1, 1);
    }
    gira(this.q, EX, ala * f.alabeo * fuerza); gira(this.q, EZ, morro * f.cabeceo * fuerza); gira(this.q, EY, -pie * f.cabeceo * .3 * fuerza);
    if (this.pierde) { gira(this.q, EZ, -26 * RAD * dt); gira(this.q, EX, Math.sin(this.enAire * 5) * 14 * RAD * dt); }      // en pérdida, el morro cae solo
    // la cola pone el morro hacia donde se avanza, y al ladearse la avioneta gira
    if (V.length() > 6) { this.ejes(); D.copy(V).normalize(); S.copy(F).addScaledVector(R, D.dot(R)).normalize(); Qt.setFromUnitVectors(F, S); this.q.premultiply(new THREE.Quaternion().slerp(Qt, Math.min(1, 2.2 * dt))); }
    this.q.normalize();
  }
  /** Morro, cola y puntas de las alas contra muros, tejados y terreno. */
  choca() {
    const f = this.f, V = this.vel, W = this.mundo; if (C.y - W.altura(C.x, C.z) > 110) return;
    for (const [a, b, r] of [[f.morro * .85, 0, .5], [0, f.alas * .46, .25], [0, -f.alas * .46, .25], [-f.largo * .42, 0, .35]]) {
      P.copy(C).addScaledVector(F, a).addScaledVector(R, b).addScaledVector(U, b ? f.alta : .25); const q = { x: P.x, z: P.z }, e = W.empuja(q, P.y, r); let G2 = 0;
      if (e > .004) { const dx = q.x - P.x, dz = q.z - P.z, l = Math.hypot(dx, dz) || 1, c = -(V.x * dx + V.z * dz) / l; C.x += dx; C.z += dz; if (c > 0) { V.x += dx / l * c * 1.15; V.z += dz / l * c * 1.15; G2 = c; } }
      if (!this.apoya) { const s = W.suelo(P.x, P.z, P.y, 1.3); if (s && P.y < s.y - .04) G2 = Math.max(G2, V.length()); }
      if (G2 > 6.5) { this.roto = true; return; }
      if (G2 > .5) { this.golpe = Math.max(this.golpe, G2); this.dano += Math.max(0, G2 - 2) * .5; }
    }
    if (this.dano > 9) this.roto = true;
  }
  /** Sin nadie dentro: aparcada, o cayendo sola si quien la llevaba ha saltado. */
  suelta(dt) {
    if (this.puesta) return; const c = this.mundo.celdas.get(`${Math.floor(this.x / 256)},${Math.floor(this.z / 256)}`);
    if (!this.cae) { if (!c?.b) return; const s = this.mundo.suelo(this.x, this.z, this.y + .5, 2.5); if (s) this.y = s.y; this.orienta(this.g, this.f.reposo * RAD, 0); this.puesta = true; return; }
    this.mueve(dt, { gas: null, gira: .25, morro: -.25, freno: true }); if (this.apoya && this.v < .3) { this.cae = false; this.puesta = true; }
  }
  pinta(d) {
    const W = this.mundo, n = 'avion_' + this.tipo, f = this.f, e = new THREE.Vector3(.001, .001, .001); M.compose(P.set(this.x, this.y + f.pata, this.z), this.q, e);
    W.pool(n, d < 45 ? 0 : d < 170 ? 1 : 2, false)?.pon(N.makeTranslation(0, -f.pata * 1000, 0).premultiply(M).elements, 0, 128, this.cual); const disco = this.vueltas > .3;
    if (!disco) W.pool(n + '_helice', d < 60 ? 0 : 1, false)?.pon(N.makeRotationX(this.helice).setPosition(f.morro * 1000, f.eje * 1000, 0).premultiply(M).elements, 0, 128, 0);
    if (disco && d < 700) {
      if (!this.velo) { const c = W.modelos.meta.modelos[n + '_helice'].caja, r = Math.max(...c[1].map(Math.abs), ...c[0].map(Math.abs)); this.velo = new THREE.Mesh(new THREE.RingGeometry(r * .13, r, 40).rotateY(Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x4d5054, transparent: true, opacity: .2, side: THREE.DoubleSide, depthWrite: false })); this.velo.matrixAutoUpdate = false; W.e.add(this.velo); }
      this.velo.visible = true; this.velo.matrix.compose(P, this.q, e.setScalar(1)).multiply(N.makeTranslation(f.morro, f.eje, 0)); this.velo.matrixWorldNeedsUpdate = true;
    } else if (this.velo) this.velo.visible = false;
  }
  quita() { if (this.velo) { this.mundo.e.remove(this.velo); this.velo.geometry.dispose(); this.velo.material.dispose(); this.velo = null; } }
}

/** La que da vueltas al aeródromo todo el día: una curva suave por unos cuantos puntos. */
export class Ronda {
  constructor(mundo, puntos, v = 34) { this.a = new Avion(mundo, 'vencejo', 0, 0, 0, 0, 1); this.p = puntos; this.t = azar(puntos.length); this.v = v; }
  punto(t, r) {
    const p = this.p, n = p.length, k = Math.floor(t), u = t - k, [a, b, c, d] = [-1, 0, 1, 2].map(i => p[((k + i) % n + n) % n]);
    return r.set(...[0, 1, 2].map(i => .5 * (2 * b[i] + (c[i] - a[i]) * u + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * u * u + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * u * u * u)));
  }
  actualiza(dt, cam) {
    const a = this.a, n = this.p.length; this.punto(this.t, C); this.punto(this.t + .02, S); const paso = Math.max(.01, C.distanceTo(S)) / .02; this.t = (this.t + this.v * dt / paso) % n;
    S.sub(C).normalize(); this.punto(this.t + .2, A); this.punto(this.t + .22, D); D.sub(A); const g = Math.atan2(S.z, S.x), w = vuelta(Math.atan2(D.z, D.x) - g);
    this.ladeo = (this.ladeo || 0) + (clamp(w * 1.5, -.73, .73) - (this.ladeo || 0)) * (1 - Math.exp(-dt * 2.5)); a.x = C.x; a.y = C.y; a.z = C.z; a.orienta(g, Math.asin(clamp(S.y, -1, 1)) + .035, this.ladeo); a.vueltas = .8;
    const d = C.distanceTo(cam); if (d < 5200) a.pinta(d); return d;
  }
}

/** Colgado del paracaídas: baja a cinco metros y medio por segundo y se deja llevar hacia donde se le pida. Devuelve false al tocar suelo. */
export function planea(j, dt, e) {
  const Y = j.yo, W = j.mundo, c = Math.cos(j.giraCam), s = Math.sin(j.giraCam), k = q => 1 - Math.exp(-dt * q); Y.tela += dt;
  const abre = suave(.3, 1.5, Y.tela), tope = 7.5, vx = (c * e.y - s * e.x) * tope, vz = (s * e.y + c * e.x) * tope; Y.vx += (vx - Y.vx) * k(.35 + abre * .8); Y.vz += (vz - Y.vz) * k(.35 + abre * .8); Y.vy += ((abre > .02 ? -5.6 - 40 * (1 - abre) : -52) - Y.vy) * k(.25 + abre * 2.6);
  const n = Math.max(1, Math.ceil(Math.hypot(Y.vx, Y.vz) * dt / .3)), q = { x: Y.x, z: Y.z }; for (let i = 0; i < n; i++) { q.x += Y.vx * dt / n; q.z += Y.vz * dt / n; W.empuja(q, Y.y + 1, .35); } Y.x = q.x; Y.z = q.z;
  const g = W.suelo(Y.x, Y.z, Y.y, .4), su = g ? Math.max(g.y, g.agua > g.y + 1 ? g.agua - 1.2 : -1e9) : W.altura(Y.x, Y.z); Y.y += Y.vy * dt; if (Y.y <= su + .02) { Y.y = su; Y.vy = 0; Y.aire = false; Y.tela = 0; return false; }
  const v = Math.hypot(Y.vx, Y.vz); if (v > .6) Y.g += vuelta(Math.atan2(Y.vz, Y.vx) - Y.g) * k(2.2); const mece = Math.sin(j.per.t * 1.4) * .05;
  j.per.pon(Y.x, Y.y, Y.z, Y.g); j.per.cuelga(dt, abre, mece); j.per.ve(true);
  if (abre > .02) { const a = j.per.m.alto; N.makeRotationFromEuler(new THREE.Euler(mece, -Y.g, 0, 'YXZ')).scale(P.set(.001, .001 * (.35 + .65 * abre), .001)).multiply(M.makeScale(.18 + .82 * abre, 1, .18 + .82 * abre)).setPosition(Y.x, Y.y + a * .79, Y.z); W.pool('paracaidas', 0, false)?.pon(N.elements, 0, 128, 0); }
  return true;
}
