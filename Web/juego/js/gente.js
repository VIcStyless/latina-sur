// Personas: el esqueleto, cómo andan, corren, nadan o pedalean, y los vecinos que van por la acera.
import * as THREE from 'three';
import { Q, dato, bin, imagen, lerp, clamp, suave, TAU, vuelta, azar, elige } from './base.js';
import { persona } from './materiales.js';

const [PELVIS, LOMO, PECHO, HOMBROS, CUELLO, CABEZA, , BRAZO_I, ANTE_I, MANO_I, , BRAZO_D, ANTE_D, MANO_D, MUSLO_I, GEMELO_I, PIE_I, , MUSLO_D, GEMELO_D, PIE_D] = Array.from({ length: 22 }, (_, i) => i);
const MIL = 1e-4, moldes = new Map(), V = () => new THREE.Vector3();

export function molde(nombre) {
  if (!moldes.has(nombre)) moldes.set(nombre, (async () => {
    const [{ a, meta }, im] = await Promise.all([bin(dato(`gente/${nombre}.bin`)), imagen(`gente/${nombre}.webp`)]);
    const t = new THREE.Texture(im); t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.repeat.set(1, -1); t.offset.set(0, 1); t.anisotropy = 4; t.needsUpdate = true;
    const geo = k => {
      const W = a['w' + k]; for (let i = 0; i < W.length; i += 4) { let m = i, s = 0; for (let j = i; j < i + 4; j++) { s += W[j]; if (W[j] > W[m]) m = j; } W[m] += 255 - s; }      // los cuatro pesos tienen que sumar justo uno
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.InterleavedBufferAttribute(new THREE.InterleavedBuffer(a['p' + k], 4), 3, 0)); g.setAttribute('normal', new THREE.BufferAttribute(a['n' + k], 4, true));
      g.setAttribute('uv', new THREE.BufferAttribute(a['u' + k], 2, true)); g.setAttribute('skinIndex', new THREE.BufferAttribute(a['j' + k], 4)); g.setAttribute('skinWeight', new THREE.BufferAttribute(a['w' + k], 4, true)); g.setIndex(new THREE.BufferAttribute(a['i' + k], 1));
      g.boundingSphere = new THREE.Sphere(V(), 1e9);
      return g;
    };
    return { geo: [geo(0), geo(1)], mat: persona(t), cab: meta.cabeza.map(v => new THREE.Vector3(...v)), padre: meta.padre, alto: meta.alto };
  })());
  return moldes.get(nombre);
}

const q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion(), v1 = V(), v2 = V(), v3 = V(), v4 = V(), v5 = V();
const EJE_I = new THREE.Vector3(-.73, -.68, 0), EJE_D = new THREE.Vector3(-.73, .68, 0);

export class Persona {
  constructor(m, escena) {
    this.m = m; this.escena = escena; this.h = new THREE.Object3D(); this.b = m.cab.map(() => new THREE.Bone());
    m.padre.forEach((p, i) => { if (p < 0) { this.b[i].position.copy(m.cab[i]); this.h.add(this.b[i]); } else { this.b[i].position.subVectors(m.cab[i], m.cab[p]); this.b[p].add(this.b[i]); } });
    this.esq = new THREE.Skeleton(this.b, m.cab.map(c => new THREE.Matrix4().set(MIL, 0, 0, -c.x, 0, MIL, 0, -c.y, 0, 0, MIL, -c.z, 0, 0, 0, 1)));
    this.malla = m.geo.map(g => { const s = new THREE.SkinnedMesh(g, m.mat); s.bind(this.esq, new THREE.Matrix4()); s.frustumCulled = false; s.castShadow = s.receiveShadow = true; s.matrixAutoUpdate = false; escena.add(s); return s; });
    escena.add(this.h);
    const c = m.cab, d = (i, j) => [c[i].y - c[j].y, c[i].z - c[j].z];
    this.pata = [[MUSLO_I, GEMELO_I, PIE_I], [MUSLO_D, GEMELO_D, PIE_D]].map(([a, b, p]) => ({ a: d(b, a), b: d(p, b), talon: [-c[p].y + .004, -.05], punta: [-c[p].y + .004, .17] }));
    this.hueco = c[PELVIS].y - c[MUSLO_I].y;
    this.fase = azar(TAU); this.t = azar(20); this.and = this.cor = this.sal = this.nad = 0; this.giro = 0; this.mira = 0;
  }
  quita() { for (const s of this.malla) this.escena.remove(s); this.escena.remove(this.h); this.esq.dispose(); }
  ve(si, cerca = true) { this.malla[0].visible = si && cerca; this.malla[1].visible = si && !cerca; }
  pon(x, y, z, giro) { this.h.position.set(x, y, z); this.giro = giro; this.h.rotation.set(0, Math.PI / 2 - giro, 0); this.lleva(); }
  /** La malla va con el cuerpo: con números pequeños no tiembla lejos del origen. */
  lleva() { for (const s of this.malla) { s.position.copy(this.h.position); s.updateMatrix(); } }
  /** Un paso de animación: `v` en m/s sobre el suelo. */
  pose(dt, v, { aire = 0, nada = 0, lado = 0, habla = 0 } = {}) {
    const b = this.b, L = this.m.alto / 1.7, e = k => 1 - Math.exp(-dt * k);
    this.and += (clamp(v / 1.2, 0, 1) - this.and) * e(9); this.cor += (suave(2.1, 4.2, v) - this.cor) * e(7); this.sal += (aire - this.sal) * e(11); this.nad += (nada - this.nad) * e(5);
    this.t += dt; this.fase = (this.fase + v * dt / (lerp(1.36, 2.6, this.cor) * lerp(1, 1.4, suave(4.2, 7, v)) * L) * TAU + (nada ? dt * 2.4 : 0)) % TAU;
    const { and, cor, sal, nad, t } = this, A = and * lerp(.42, .80, cor), K = and * lerp(1.02, 1.75, cor), k0 = .05 + .20 * cor * and;
    let bajo = 1e9;
    const pone = (s, f, muslo, gemelo, pie, z) => {
      const P = this.pata[s];
      let th = A * Math.sin(f) + and * lerp(.05, .20, cor), kn = k0 + K * Math.pow(Math.max(0, Math.cos(f + .5)), 1.5);
      th = lerp(th, s ? .85 : .12, sal); kn = lerp(kn, s ? 1.25 : .55, sal); th = lerp(th, .15 + .3 * Math.sin(f * 2), nad); kn = lerp(kn, .3 + .25 * Math.cos(f * 2), nad);
      const apoya = suave(.35, -.35, Math.cos(f)), empuja = Math.pow(Math.max(0, -Math.sin(f)), 3) * and;
      let pi = (th - kn) * lerp(.35, 1, lerp(1, apoya, and)) + empuja * lerp(.42, .7, cor); pi = lerp(pi, .5, Math.max(sal, nad));
      b[muslo].rotation.set(-th, 0, z); b[gemelo].rotation.set(kn, 0, 0); b[pie].rotation.set(pi, 0, 0);
      const g = (v, r) => v[0] * Math.cos(r) - v[1] * Math.sin(r), y = g(P.a, -th) + g(P.b, kn - th);
      bajo = Math.min(bajo, y + g(P.talon, kn - th + pi), y + g(P.punta, kn - th + pi));
    };
    pone(0, this.fase, MUSLO_I, GEMELO_I, PIE_I, -.05); pone(1, this.fase + Math.PI, MUSLO_D, GEMELO_D, PIE_D, .05);
    const s = Math.sin(this.fase), resp = Math.sin(t * 1.7) * .012, vuela = cor * and * .055 * (1 + Math.cos(this.fase * 2 + .6));
    b[PELVIS].position.set(this.m.cab[PELVIS].x + s * .018 * and * (1 - cor), lerp(this.hueco - bajo + vuela, this.m.cab[PELVIS].y, Math.max(sal, nad)), this.m.cab[PELVIS].z);
    b[PELVIS].rotation.set(lerp(.02 * and + .06 * cor * and, 1.25, nad), -.10 * s * and, -.03 * Math.cos(this.fase) * and + lado * .10);
    b[LOMO].rotation.set(.03 * and + .12 * cor * and + resp, .05 * s * and, 0); b[PECHO].rotation.set(resp + .04 * cor, .08 * s * and, lado * -.04); b[HOMBROS].rotation.set(-resp, .06 * s * and, 0);
    b[CUELLO].rotation.set(lerp(-.08 * cor * and, -.55, nad), this.mira * .4, 0); b[CABEZA].rotation.set(lerp(-.06 * cor * and, -.35, nad) + habla * .05 * Math.sin(t * 5.1), this.mira * .5 + habla * .06 * Math.sin(t * 2.3), 0);
    const br = and * lerp(.44, .95, cor), codo = lerp(-.42 + .16 * and, 1.02, cor * and);
    const brazo = (i, ante, eje, si, z) => {
      const f = s * si, ha = habla * (si > 0 ? .55 + .22 * Math.sin(t * 3.7) : 0), n = Math.sin(this.fase + (si > 0 ? 0 : Math.PI));
      b[i].rotation.set(lerp(lerp(f * br + .06 + .12 * cor * and, -.5 - .3 * si, sal) - ha * .5, -1.6 - 1.1 * n, nad), 0, z * lerp(lerp(.60, .46, cor * and), .1, Math.max(sal * .7, nad)));
      b[ante].quaternion.setFromAxisAngle(eje, lerp(codo + .30 * Math.max(0, -f) * and + ha * 1.6 + sal * .5, .2, nad));
    };
    brazo(BRAZO_I, ANTE_I, EJE_I, 1, -1); brazo(BRAZO_D, ANTE_D, EJE_D, -1, 1);
  }
  /** Lleva una mano o un pie a un punto del mundo doblando codo o rodilla hacia `polo`. */
  dobla(i, T, polo) {
    const A = this.b[i], B = this.b[i + 1], C = this.b[i + 2], P = A.parent;
    P.updateWorldMatrix(true, false); P.matrixWorld.decompose(v4, q1, v5);
    const pa = v1.copy(A.position).applyMatrix4(P.matrixWorld), a = B.position.length(), c = C.position.length(), d = v2.subVectors(T, pa), D = clamp(d.length(), .05, (a + c) * .998);
    d.normalize(); const co = clamp((a * a + D * D - c * c) / (2 * a * D), -1, 1), p = v3.copy(polo).addScaledVector(d, -polo.dot(d)).normalize();
    const u = d.clone().multiplyScalar(a * co).addScaledVector(p, a * Math.sqrt(1 - co * co)), w = d.multiplyScalar(D).sub(u);
    q2.copy(q1).invert(); A.quaternion.setFromUnitVectors(v4.copy(B.position).normalize(), u.normalize().applyQuaternion(q2));
    q2.copy(q1).multiply(A.quaternion).invert(); B.quaternion.setFromUnitVectors(v4.copy(C.position).normalize(), w.normalize().applyQuaternion(q2));
  }
  /** Colgado del paracaídas: las piernas sueltas y las manos en las bandas. `abre`: de 0, cayendo, a 1, con la tela abierta. */
  cuelga(dt, abre, mece) {
    const b = this.b, s = Math.sin((this.t += dt) * 1.4), c = 1 - abre; this.and = this.cor = this.nad = 0; this.sal = 1;
    b[PELVIS].position.copy(this.m.cab[PELVIS]); b[PELVIS].rotation.set(c * 1.15 + mece, 0, mece); b[LOMO].rotation.set(-c * .25, 0, 0); b[PECHO].rotation.set(-c * .2, 0, 0); b[HOMBROS].rotation.set(0, 0, 0); b[CUELLO].rotation.set(-c * .5, 0, 0); b[CABEZA].rotation.set(.18 * abre - c * .3, .12 * s, 0);
    for (const [m, k] of [[MUSLO_I, -1], [MUSLO_D, 1]]) { b[m].rotation.set(-.16 * abre + c * .25 + k * .07 * s, 0, k * (.06 + c * .16)); b[m + 1].rotation.set(.34 + c * .5 - k * .06 * s, 0, 0); b[m + 2].rotation.set(.45, 0, 0); }
    this.h.updateMatrixWorld(true); const a = this.m.alto, P = (x, y, z) => this.h.localToWorld(new THREE.Vector3(x, y, z));
    for (const [i, k] of [[BRAZO_I, 1], [BRAZO_D, -1]]) this.dobla(i, P(k * lerp(.62, .24, abre), a * lerp(.98, 1.08, abre), lerp(.30, .06, abre)), P(k, -.6, -.4).sub(P(0, 0, 0)));
  }
  /** Montado en bici o moto. `m`: la matriz de la bici, en metros, con x hacia delante. */
  monta(m, f) {
    const P = (x, y, z) => new THREE.Vector3(x, y, z).applyMatrix4(m), ad = new THREE.Vector3().setFromMatrixColumn(m, 0).normalize(), ar = new THREE.Vector3().setFromMatrixColumn(m, 1).normalize(), la = new THREE.Vector3().setFromMatrixColumn(m, 2).normalize();
    this.h.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(la.clone().negate(), ar, ad)); this.h.position.copy(P(f.sillin[0] - .02, f.sillin[1] + .10 + (f.pie || 0) * .14, 0)).addScaledVector(ar, -this.m.cab[PELVIS].y); this.lleva();
    this.b[PELVIS].position.copy(this.m.cab[PELVIS]);
    const inc = f.motor ? .22 : .42 + .12 * (f.pie || 0);
    this.b[PELVIS].rotation.set(inc * .6, 0, 0); this.b[LOMO].rotation.set(inc * .5, 0, 0); this.b[PECHO].rotation.set(inc * .35, 0, 0); this.b[HOMBROS].rotation.set(inc * .2, 0, 0); this.b[CUELLO].rotation.set(-inc * .8, 0, 0); this.b[CABEZA].rotation.set(-inc * .6, -(f.gira || 0) * .5, 0);
    this.h.updateMatrixWorld(true);
    const cg = Math.cos(f.gira || 0), sg = Math.sin(f.gira || 0);
    for (const [s, brazo, muslo] of [[-1, BRAZO_I, MUSLO_I], [1, BRAZO_D, MUSLO_D]]) {
      const [px, py, pz] = f.puno, hx = px * cg - s * pz * sg, hz = px * sg + s * pz * cg;
      this.dobla(brazo, P(f.dir[0] + hx - .07, f.dir[1] + py + .045, hz), la.clone().multiplyScalar(s * .9).addScaledVector(ar, -.45).addScaledVector(ad, -.25));
      const g = f.biela + (s > 0 ? 0 : Math.PI), r = f.motor ? 0 : .17;
      this.dobla(muslo, P(f.ped[0] + r * Math.cos(g) - (f.motor ? .04 : .09), f.ped[1] - r * Math.sin(g) + .10, s * f.ancho), ad.clone().addScaledVector(ar, .35).addScaledVector(la, s * .12));
      const pie = this.b[muslo + 2]; pie.parent.updateWorldMatrix(true, false); pie.parent.matrixWorld.decompose(v4, q1, v5); pie.quaternion.copy(q1.invert()).multiply(this.h.quaternion);
    }
  }
}

const FRASES = ['¡Hombre, cuánto tiempo!', 'Hace un calor que se fríen huevos en el capó.', 'El 34 viene cuando quiere. Como mi cuñado.', '¿Has visto el lago? Está precioso esta tarde.', 'En el mercado tienen los melocotones de diez.', 'Yo llevo aquí desde que esto eran huertas.', 'Aparcar aquí es deporte olímpico.',
  'Dicen que van a abrir otra cafetería. La cuarta.', 'Si subes a las Cruces, mira hacia la sierra.', 'Mi portal tiene ascensor desde el martes. Una fiesta.', 'Perdona, voy con prisa.', '¿Tienes hora? Da igual, llego tarde.', 'Esa avioneta despega de Cuatro Vientos, seguro.', 'Los del pumptrack no se cansan nunca.',
  'Cuidado con el carril bus.', 'La sombra buena es la de los plátanos de Rafael Finat.', 'En Aluche todo queda a diez minutos andando.', 'He perdido un azulejo azul. Si lo ves…', 'Hoy se está bien en la calle, ¿eh?', 'Que tengas buen día, majo.'];

export class Vecinos {
  constructor(mundo) { this.mundo = mundo; this.l = []; this.moldes = []; }
  async carga(nombres) {
    const { a } = await bin(dato('peatones.bin'));
    this.p = a.punto; this.n = a.punto.length / 5; const e = a.enlace, g = new Int32Array(this.n + 1);
    for (let i = 0; i < e.length; i++) g[e[i] + 1]++;
    for (let i = 0; i < this.n; i++) g[i + 1] += g[i];
    const l = new Int32Array(e.length), k = g.slice();
    for (let i = 0; i < e.length; i += 2) { l[k[e[i]]++] = e[i + 1]; l[k[e[i + 1]]++] = e[i]; }
    this.ini = g; this.lista = l; this.rej = new Map();
    for (let i = 0; i < this.n; i++) { if (g[i + 1] === g[i]) continue; const c = Math.floor(this.p[i * 5] / 32) * 65536 + Math.floor(this.p[i * 5 + 2] / 32); let h = this.rej.get(c); if (!h) this.rej.set(c, h = []); h.push(i); }
    this.moldes = await Promise.all(nombres.map(molde));
  }
  sigue(de, a) {
    const p = this.p, x = p[a * 5], z = p[a * 5 + 2], dx = x - p[de * 5], dz = z - p[de * 5 + 2], d = Math.hypot(dx, dz) || 1; let mejor = de, m = -1;
    for (let i = this.ini[a]; i < this.ini[a + 1]; i++) { const b = this.lista[i]; if (b === de) continue; const ex = p[b * 5] - x, ez = p[b * 5 + 2] - z, w = Math.exp((ex * dx + ez * dz) / (Math.hypot(ex, ez) || 1) / d * 1.8) * Math.random(); if (w > m) { m = w; mejor = b; } }
    return mejor;
  }
  nace(foco, mira) {
    const r = azar(26, 96), g = azar(TAU), x = foco.x + Math.cos(g) * r, z = foco.z + Math.sin(g) * r, h = this.rej.get(Math.floor(x / 32) * 65536 + Math.floor(z / 32));
    if (!h) return;
    const a = elige(h), p = this.p, dx = p[a * 5] - foco.x, dz = p[a * 5 + 2] - foco.z, d = Math.hypot(dx, dz);
    if (d < 20 || (this.hecho && d < 62 && dx * mira.x + dz * mira.z > d * .35)) return;
    const b = this.sigue(a, a), per = new Persona(elige(this.moldes), this.mundo.e);
    this.l.push({ per, a, b, s: 0, lado: azar(-.8, .8), v: azar(1.05, 1.5), va: 0, x: p[a * 5], y: p[a * 5 + 1], z: p[a * 5 + 2], g: Math.atan2(p[b * 5 + 2] - p[a * 5 + 2], p[b * 5] - p[a * 5]), espera: 0, salta: 0, sx: 0, sz: 0, ox: 0, oz: 0 });
  }
  /** `coches`: [{x, z, g, v, largo, ancho}]; `yo`: dónde está el jugador si va a pie. */
  actualiza(dt, foco, mira, coches, yo, cuantos) {
    if (this.l.length < cuantos) for (let i = 0; i < (this.hecho ? 2 : 60) && this.l.length < cuantos; i++) this.nace(foco, mira);
    if (this.l.length >= cuantos * .7) this.hecho = true;
    const p = this.p;
    for (let i = this.l.length - 1; i >= 0; i--) {
      const o = this.l[i], d = Math.hypot(o.x - foco.x, o.z - foco.z);
      if (d > 125 || (this.l.length > cuantos + 2 && d > 70)) { o.per.quita(); this.l.splice(i, 1); continue; }
      const A = o.a * 5, B = o.b * 5, lx = p[B] - p[A], lz = p[B + 2] - p[A + 2], L = Math.hypot(lx, lz) || .01;
      let quiere = o.espera > 0 ? 0 : o.v;
      o.espera -= dt; o.habla = Math.max(0, (o.habla || 0) - dt);
      if (yo && o.espera <= 0) { const ex = yo.x - o.x, ez = yo.z - o.z, e = Math.hypot(ex, ez); if (e < 1.15 && ex * lx + ez * lz > 0) quiere *= .15; }
      for (const c of coches) {                   // si viene un coche hacia aquí, se aparta de un salto
        if (Math.abs(c.v) < 1.6 || o.salta > 0) continue;
        const ex = o.x - c.x, ez = o.z - c.z, cx = Math.cos(c.g), cz = Math.sin(c.g), s = c.v < 0 ? -1 : 1, ad = (ex * cx + ez * cz) * s, la = -ex * cz + ez * cx;
        if (ad > -c.largo / 2 && ad < c.largo / 2 + 1.2 + Math.abs(c.v) * .75 && Math.abs(la) < c.ancho / 2 + .55 && Math.abs((c.y ?? o.y) - o.y) < 2) { const k = la >= 0 ? 1 : -1; o.salta = .55; o.sx = -cz * k * 5.2; o.sz = cx * k * 5.2; o.asusta?.(); if (c.mio) { o.dice = elige(['¡Eh! ¡Mira por dónde vas!', '¡Que hay gente!', '¡Oye, la acera no!', '¡Casi me llevas!']); o.dura = 2.2; } }
      }
      if (o.salta > 0) { o.salta -= dt; o.ox += o.sx * dt; o.oz += o.sz * dt; if (o.salta <= 0) o.espera = azar(1.2, 2.6); }
      else if (o.espera <= 0) { const k = Math.exp(-dt * .7); o.ox *= k; o.oz *= k; }
      o.va += (quiere - o.va) * (1 - Math.exp(-dt * 6)); o.s += o.va * dt / L;
      if (o.s >= 1) { const n = this.sigue(o.a, o.b); o.a = o.b; o.b = n; o.s = 0; continue; }
      const h = lerp(p[A + 3], p[B + 3], o.s) * o.lado, nx = p[A] + lx * o.s - lz / L * h + o.ox, nz = p[A + 2] + lz * o.s + lx / L * h + o.oz, k = 1 - Math.exp(-dt * 7);
      const ax = o.x, az = o.z; o.x += (nx - o.x) * k; o.z += (nz - o.z) * k;
      const vx = (o.x - ax) / dt, vz = (o.z - az) / dt, ve = Math.hypot(vx, vz);
      const gq = o.mirame ? Math.atan2(foco.z - o.z, foco.x - o.x) : ve > .25 ? Math.atan2(vz, vx) : o.g; o.g += vuelta(gq - o.g) * (1 - Math.exp(-dt * 7));
      const y = lerp(p[A + 1], p[B + 1], o.s); if (d < 45 && (o.mide = (o.mide || 0) - dt) < 0) { o.mide = .12; const g = this.mundo.suelo(o.x, o.z, y + .3, .5); o.ys = g && Math.abs(g.y - y) < .9 ? g.y : y; } else if (d >= 45) o.ys = y;
      o.y += ((o.ys ?? y) - o.y) * (1 - Math.exp(-dt * 12)); if (o.habla <= 0) o.mirame = false;
      const de = (o.x - foco.x) * mira.x + (o.z - foco.z) * mira.z, ve2 = d < 14 || de > -d * .2; o.d = d;
      o.per.pon(o.x, o.y, o.z, o.g); o.per.ve(ve2, d < (Q.movil ? 7 : 16)); if (ve2) o.per.pose(dt, Math.min(ve, 6), { aire: o.salta > 0 ? .7 : 0, habla: o.habla > 0 ? 1 : 0 });
    }
  }
  charla(o) { o.dice = elige(FRASES); o.dura = 3.4; o.habla = 3.4; o.espera = 3.6; o.mirame = true; }
}
