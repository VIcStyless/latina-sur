// El barrio: carga las celdas según se acerca uno, reparte las copias (coches, farolas, ventanas…) y dice dónde está el suelo y qué frena.
import * as THREE from 'three';
import { Q, dato, bin, json, imagen, clamp } from './base.js';
import * as M from './materiales.js';

const LADO = 256;
const HASTA = { Relieve: 170, Vallas: 190, Coches: 330, Alumbrado: 380, Vias: 260, Bancos: 130, Papeleras: 110, Semaforos: 240, Contenedores: 240, Marquesinas: 260, Paradas: 160, Senales: 180, Bolardos: 90, Mesas: 110, Fuentes: 110, Piedras: 200, Interior: 60, Genero: 45, Mobiliario: 60, Surtidores: 700 };
const PARA = new Set(['Coches', 'Alumbrado', 'Bancos', 'Contenedores', 'Marquesinas', 'Papeleras', 'Semaforos', 'Bolardos', 'Mesas', 'Fuentes', 'Vallas', 'Interior', 'Piedras', 'Surtidores', 'Paradas']);

/** Un modelo repetido muchas veces de un solo golpe de pintura. */
export class Copias {
  constructor(geo, mat, padre, sombra = true, cabe = 64) { Object.assign(this, { geo, mat, padre, sombra }); this.n = 0; this.crece(cabe); }
  crece(cabe) {
    const v = this.malla, m = new THREE.InstancedMesh(this.geo.clone(), this.mat, cabe);
    m.geometry.setAttribute('dato', new THREE.InstancedBufferAttribute(new Uint8Array(cabe * 2), 2));
    m.frustumCulled = false; m.castShadow = this.sombra; m.receiveShadow = true; m.count = 0; m.matrixAutoUpdate = false;
    m.instanceMatrix.setUsage(THREE.DynamicDrawUsage); m.geometry.attributes.dato.setUsage(THREE.DynamicDrawUsage);
    if (v) { m.instanceMatrix.array.set(v.instanceMatrix.array); m.geometry.attributes.dato.array.set(v.geometry.attributes.dato.array); this.padre.remove(v); v.dispose(); v.geometry.dispose(); }
    this.padre.add(this.malla = m); this.cabe = cabe; this.mm = m.instanceMatrix.array; this.dd = m.geometry.attributes.dato.array;
  }
  pon(m, k, tono, cual) {
    if (this.n >= this.cabe) this.crece(this.cabe * 2);
    const i = this.n++ * 16, a = this.mm;
    for (let j = 0; j < 16; j++) a[i + j] = m[k + j];
    this.dd[this.n * 2 - 2] = tono; this.dd[this.n * 2 - 1] = cual;
  }
  acaba() {
    const m = this.malla; m.count = this.n; m.visible = this.n > 0;
    if (this.n) { const a = m.instanceMatrix, d = m.geometry.attributes.dato; a.clearUpdateRanges(); a.addUpdateRange(0, this.n * 16); a.needsUpdate = true; d.clearUpdateRanges(); d.addUpdateRange(0, this.n * 2); d.needsUpdate = true; }
    this.n = 0;
  }
}

const tabla = (a, p) => {
  const g = new THREE.BufferGeometry(), b = new THREE.InterleavedBuffer(a[p + 'p'], 4);
  g.setAttribute('position', new THREE.InterleavedBufferAttribute(b, 3, 0)); g.setAttribute('mat', new THREE.InterleavedBufferAttribute(b, 1, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(a[p + 'n'], 4, true)); g.setAttribute('tinta', new THREE.BufferAttribute(a[p + 'c'], 4, true)); g.setIndex(new THREE.BufferAttribute(a[p + 'i'], 1));
  return g;
};

export class Mundo {
  constructor(motor) {
    this.motor = motor; this.e = motor.escena; this.celdas = new Map(); this.pide = []; this.vivos = 0; this.pools = new Map();
    this.obreros = [];
    this.cogidos = []; this.donde = new THREE.Vector3(1e9, 0, 0); this.mira = new THREE.Vector3(); this.farolas = [];
  }
  async carga(avisa) {
    const codigo = URL.createObjectURL(new Blob([await (await fetch(new URL('./obrero.js', import.meta.url))).text()], { type: 'text/javascript' }));
    this.obreros = Array.from({ length: Q.movil ? 2 : 4 }, () => { const w = new Worker(codigo); w.libre = true; w.onmessage = e => this.llega(w, e.data); return w; });
    const [celdas, sitios, modelos, arboles, lejos] = await Promise.all([json('celdas.json'), json('sitios.json'), bin(dato('modelos.bin')), bin(dato('arboles.bin')), bin(dato('lejos.bin'))]);
    avisa(.35);
    this.sitios = sitios; this.modelos = modelos;
    await M.texturas(sitios.materiales); avisa(.7);
    this.mat = { fijo: M.general(), copia: M.general({ copias: true, doble: true }), casa: M.fachada(), marca: M.marcas(), agua: M.agua(), cristal: M.cristal(), chorro: M.chorro() };
    for (const c of celdas) this.celdas.set(`${c.x / LADO},${c.z / LADO}`, { ...c, a: null, b: null, c: null, pedida: {} });
    this.haceLejos(lejos, await imagen(Q.lejosTex)); this.haceArboles(arboles); avisa(.85);
  }

  // ------------------------------------------------------------ modelos
  geo(nombre, lod = 0) {
    const { a, meta } = this.modelos, f = meta.modelos[nombre];
    if (!f) return null;
    const [v, nv, i, ni] = f.lod[Math.min(lod, f.lod.length - 1)], g = new THREE.BufferGeometry(), b = new THREE.InterleavedBuffer(a.p.subarray(v * 4, (v + nv) * 4), 4);
    g.setAttribute('position', new THREE.InterleavedBufferAttribute(b, 3, 0)); g.setAttribute('mat', new THREE.InterleavedBufferAttribute(b, 1, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(a.n.subarray(v * 4, (v + nv) * 4), 4, true)); g.setAttribute('tinta', new THREE.BufferAttribute(a.c.subarray(v * 4, (v + nv) * 4), 4, true));
    g.setIndex(new THREE.BufferAttribute(a.i.subarray(i, i + ni), 1));
    return g;
  }
  /** El montón de copias de un modelo; la escala de milímetros va en la matriz. */
  pool(nombre, lod = 0, fijo = true, sombra = true) {
    const k = `${nombre}|${lod}|${fijo}`;
    let p = this.pools.get(k);
    if (!p) { const g = this.geo(nombre, lod); if (!g) return null; this.pools.set(k, p = new Copias(g, nombre === 'surtidor' ? this.mat.chorro : this.mat.copia, this.e, sombra && nombre !== 'surtidor')); p.fijo = fijo; }
    return p;
  }

  // ------------------------------------------------------------ fondo
  haceLejos({ a, meta }, im) {
    const { x, z, paso, nx, nz, ancho, fondo } = meta, p = new Float32Array(nx * nz * 3), uv = new Float32Array(nx * nz * 2), ix = [];
    for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) { const k = j * nx + i; p.set([x + i * paso, a.y[k] / 50 - .35, z + j * paso], k * 3); uv.set([i * paso / ancho, j * paso / fondo], k * 2); if (i < nx - 1 && j < nz - 1) ix.push(k, k + nx, k + 1, k + 1, k + nx, k + nx + 1); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setIndex(ix); g.computeVertexNormals();
    const t = new THREE.Texture(im); t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.needsUpdate = true;
    this.mascara = new THREE.DataTexture(new Uint8Array(32 * 32), 32, 32, THREE.RedFormat); this.mascara.needsUpdate = true;
    const m = M.prepara(new THREE.MeshStandardMaterial({ map: t, roughness: 1 }), 'lejos', s => {
      s.uniforms.uTapa = { value: this.mascara };
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vMundo;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvMundo = position;');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vMundo; uniform sampler2D uTapa;').replace('#include <map_fragment>', 'if (texelFetch(uTapa, ivec2(floor(vMundo.xz / 256.)) + 16, 0).r > .5) discard;\n#include <map_fragment>\ndiffuseColor.rgb *= .92;');
    });
    const q = this.lejos = new THREE.Mesh(g, m); q.receiveShadow = true; this.e.add(q);
    this.alturas = { x, z, paso, nx, nz, y: a.y };
    // más allá del mapa: el llano de Madrid, que la calima se come
    const borde = new THREE.Mesh(new THREE.RingGeometry(1900, 26000, 72, 6).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x77705f, roughness: 1 }));
    borde.position.set(0, 47, -120); this.e.add(borde);
  }
  altura(x, z) {
    const h = this.alturas, i = clamp((x - h.x) / h.paso, 0, h.nx - 1.001), j = clamp((z - h.z) / h.paso, 0, h.nz - 1.001), a = Math.floor(i), b = Math.floor(j), f = i - a, g = j - b, y = (p, q) => h.y[q * h.nx + p] / 50;
    return (y(a, b) * (1 - f) + y(a + 1, b) * f) * (1 - g) + (y(a, b + 1) * (1 - f) + y(a + 1, b + 1) * f) * g;
  }

  // ------------------------------------------------------------ árboles
  haceArboles({ a, meta }) {
    const n = a.sitio.length / 4, tipos = meta.orden.map(k => meta.tipos[k]);
    this.arboles = { n, sitio: a.sitio, dato: a.dato, tipos }; this.cercaArbol = Q.ligero ? 45 : 120;
    const cuadro = [[-1, -1], [1, -1], [1, 1], [-1, 1]], g = new THREE.InstancedBufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0]), 3)); g.setIndex([0, 1, 2, 0, 2, 3]);
    const tipo = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) { const t = tipos[a.dato[i * 4 + 2]]; tipo.set([t.n, a.dato[i * 4] & 1, t.radio, t.alto], i * 4); }
    g.setAttribute('sitio', new THREE.InstancedBufferAttribute(a.sitio, 4)); g.setAttribute('tipo', new THREE.InstancedBufferAttribute(tipo, 4)); g.instanceCount = n;
    const ml = M.lejanos(); ml.userData.cerca = { value: this.cercaArbol };
    const l = new THREE.Mesh(g, ml); l.frustumCulled = false; l.receiveShadow = false; this.e.add(l);
    // los de cerca: tronco con ramas y ramilletes de hojas
    const mt = M.troncos(), mh = M.hojas(), st = M.troncos(true), sh = M.hojas(true);
    let semilla = 5; const az = () => (semilla = (semilla * 16807) % 2147483647) / 2147483647;
    this.copas = tipos.map(t => {
      const cabe = 48, sit = new THREE.InstancedBufferAttribute(new Float32Array(cabe * 4), 4), gir = new THREE.InstancedBufferAttribute(new Float32Array(cabe * 2), 2);
      const [v, nv] = t.v, [ii, ni] = t.i, p = new Float32Array(nv * 3);
      for (let i = 0; i < nv; i++) for (let j = 0; j < 3; j++) p[i * 3 + j] = a.p[(v + i) * 4 + j] * .001 + t.o[j];
      const gt = new THREE.InstancedBufferGeometry(); gt.setAttribute('position', new THREE.BufferAttribute(p, 3)); gt.setAttribute('normal', new THREE.BufferAttribute(a.n.slice(v * 4, (v + nv) * 4), 4, true)); gt.setAttribute('tinta', new THREE.BufferAttribute(a.c.slice(v * 4, (v + nv) * 4), 4, true));
      gt.setIndex(new THREE.BufferAttribute(a.i.slice(ii, ii + ni), 1)); gt.setAttribute('sitio', sit); gt.setAttribute('giroT', gir); gt.instanceCount = 0;
      const tronco = new THREE.Mesh(gt, mt); tronco.customDepthMaterial = st;
      const [ci, cn] = t.cartas, gh = new THREE.InstancedBufferGeometry(), P = [], C = [], F = [], N = [], T = [], I = [];
      for (let i = 0; i < cn; i++) {
        const k = (ci + i) * 11, c = a.k.subarray(k, k + 11), gi = az() * 6.28, cual = t.hoja * 2 + (az() < .5 ? 0 : 1), luz = .62 + .5 * c[10];
        for (const [x, y] of cuadro) { P.push(x, y, 0); C.push(c[0], c[1], c[2]); F.push(c[3] * (.92 + .25 * az() * 0 + .1), gi, cual, luz); N.push(c[4], c[5], c[6]); T.push(c[7], c[8], c[9]); }
        const b = i * 4; I.push(b, b + 1, b + 2, b, b + 2, b + 3);
      }
      const f3 = (x, m) => new THREE.BufferAttribute(new Float32Array(x), m);
      gh.setAttribute('position', f3(P, 3)); gh.setAttribute('normal', f3(N, 3)); gh.setAttribute('centro', f3(C, 3)); gh.setAttribute('forma', f3(F, 4)); gh.setAttribute('fuera', f3(N, 3)); gh.setAttribute('tono', f3(T, 3)); gh.setIndex(I);
      gh.setAttribute('sitio', sit); gh.setAttribute('giroT', gir); gh.instanceCount = 0;
      const copa = new THREE.Mesh(gh, mh); copa.customDepthMaterial = sh; copa.visible = cn > 0;
      for (const m of [tronco, copa]) { m.frustumCulled = false; m.castShadow = true; m.receiveShadow = true; this.e.add(m); }
      return { tronco, copa, sit, gir, cabe, n: 0, hay: cn > 0 };
    });
    // en qué cuadro de 16 m cae cada uno, para chocar y para encontrarlos deprisa
    this.bosque = new Map();
    for (let i = 0; i < n; i++) { const k = Math.floor(a.sitio[i * 4] / 16) * 65536 + Math.floor(a.sitio[i * 4 + 2] / 16); let l2 = this.bosque.get(k); if (!l2) this.bosque.set(k, l2 = []); l2.push(i); }
  }
  plantaCerca(p) {
    const { sitio, dato } = this.arboles, R = this.cercaArbol, d = Math.ceil(R / 16), cx = Math.floor(p.x / 16), cz = Math.floor(p.z / 16);
    for (const c of this.copas) c.n = 0;
    for (let i = -d; i <= d; i++) for (let j = -d; j <= d; j++) {
      for (const k of this.bosque.get((cx + i) * 65536 + cz + j) || []) {
        const x = sitio[k * 4], z = sitio[k * 4 + 2];
        if ((x - p.x) ** 2 + (z - p.z) ** 2 > R * R) continue;
        const c = this.copas[dato[k * 4 + 2]];
        if (c.n >= c.cabe) this.creceCopa(c);
        c.sit.array.set(sitio.subarray(k * 4, k * 4 + 4), c.n * 4); c.gir.array[c.n * 2] = -dato[k * 4] / 255 * 6.2832; c.gir.array[c.n * 2 + 1] = dato[k * 4 + 1] / 255; c.n++;
      }
    }
    for (const c of this.copas) { c.tronco.geometry.instanceCount = c.copa.geometry.instanceCount = c.n; c.tronco.visible = c.n > 0; c.copa.visible = c.hay && c.n > 0; c.sit.needsUpdate = c.gir.needsUpdate = true; }
  }
  creceCopa(c) {
    c.cabe *= 2;
    const s = new THREE.InstancedBufferAttribute(new Float32Array(c.cabe * 4), 4), g = new THREE.InstancedBufferAttribute(new Float32Array(c.cabe * 2), 2);
    s.array.set(c.sit.array); g.array.set(c.gir.array); c.sit = s; c.gir = g;
    for (const m of [c.tronco, c.copa]) { m.geometry.dispose(); m.geometry.setAttribute('sitio', s); m.geometry.setAttribute('giroT', g); m.geometry._maxInstanceCount = undefined; }
  }

  // ------------------------------------------------------------ celdas
  llega(w, d) {
    w.libre = true; this.vivos--;
    const { c, que } = w.trabajo;
    c.pedida[que] = false;
    if (d.error) { console.warn(c.n, que, d.error); c.falla = (c.falla || 0) + 1; return; }
    if (que === 'r') { if (c.a) { c.a.red = d.red; c.a.lisa = true; } return; }
    const grupo = new THREE.Group(), pon = (p, mat, cast, rec = true, orden = 0) => {
      if (!d.a[p + 'p']) return;
      const g = tabla(d.a, p);
      if (p === 'c') { const u = new THREE.InterleavedBuffer(d.a.cu, 6); g.setAttribute('fa', new THREE.InterleavedBufferAttribute(u, 4, 0)); g.setAttribute('fb', new THREE.InterleavedBufferAttribute(u, 2, 4)); }
      const [ax, ay, az, bx, by, bz] = d.cajas[p]; g.boundingSphere = new THREE.Sphere(new THREE.Vector3((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2), Math.hypot(bx - ax, by - ay, bz - az) / 2); g.boundingBox = new THREE.Box3(new THREE.Vector3(ax, ay, az), new THREE.Vector3(bx, by, bz));
      const m = new THREE.Mesh(g, mat); m.position.fromArray(d.meta.o); m.scale.setScalar(d.meta.s); m.castShadow = cast; m.receiveShadow = rec; m.renderOrder = orden; m.updateMatrix(); m.matrixAutoUpdate = false; grupo.add(m);
    };
    pon('c', this.mat.casa, true); pon('s', this.mat.fijo, false); pon('m', this.mat.fijo, true); pon('w', this.mat.agua, false); pon('k', this.mat.marca, false, true, 1); pon('g', this.mat.cristal, false, false, 3);
    this.e.add(grupo);
    c[que] = { grupo, red: d.red, cop: d.cop, clase: d.a.clase, lisa: w.trabajo.choca };
    if (d.cop) { c[que].bultos = this.bultos(d.cop); this.despeja(c[que]); this.donde.x = 1e9; for (const q of this.cogidos) if (q[2] === c && q[3] === que) this.esconde(c[que], q[0], q[1]); }
    if (que === 'b') this.tapa(c, 255);
    this.cambiado = true;
  }
  tapa(c, v) { this.mascara.image.data[(c.z / LADO + 16) * 32 + c.x / LADO + 16] = v; this.mascara.needsUpdate = true; }
  suelta(c, que) {
    const q = c[que]; if (!q) return;
    this.e.remove(q.grupo); q.grupo.traverse(m => m.geometry?.dispose()); c[que] = null; this.donde.x = 1e9;
    if (que === 'b') this.tapa(c, 0);
  }
  reparte(p) {
    const lista = [];
    for (const c of this.celdas.values()) {
      const dx = Math.max(c.x - p.x, 0, p.x - c.x - LADO), dz = Math.max(c.z - p.z, 0, p.z - c.z - LADO), d = Math.hypot(dx, dz);
      c.d = d;
      if ((c.falla || 0) > 4) continue;
      const quiere = { a: d < Q.casas, b: d < Q.cerca, c: d < Q.cerca && c.t.c };
      for (const q in quiere) {
        if (quiere[q] && !c[q] && !c.pedida[q]) lista.push([d + (q === 'a' ? 60 : q === 'c' ? 30 : 0), c, q]);
        else if (c[q] && !quiere[q] && d > (q === 'a' ? Q.casas : Q.cerca) + 110) this.suelta(c, q);
      }
      if (c.a && !c.a.lisa && !c.pedida.r && d < 330) lista.push([d, c, 'r']);          // se cargó de lejos: ahora hacen falta sus paredes
    }
    lista.sort((a, b) => a[0] - b[0]);
    this.faltan = lista.filter(l => l[0] < 130).length;
    for (const w of this.obreros) {
      const l = w.libre && lista.shift();
      if (!l) continue;
      const [, c, que] = l;
      const choca = que === 'r' || (que === 'a' && c.d < 330) ? ['c'] : que === 'a' ? null : ['s', 'm', 'g', 'w'];
      w.libre = false; w.trabajo = { c, que, choca: !!choca }; c.pedida[que] = true; this.vivos++;
      fetch(dato(`celdas/${c.n}${{ a: '.a', b: '.b', c: '_osm', r: '.a' }[que]}.bin`)).then(r => { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); }).then(gz => w.postMessage({ id: c.n, gz, choca, solo: que === 'r' }, [gz])).catch(e => this.llega(w, { error: String(e) }));
    }
  }

  // ------------------------------------------------------------ copias a la vista
  llena(p, mira) {
    const F = this.farolas, A2 = Q.cocheA ** 2, B2 = Q.cocheB ** 2; F.length = 0;
    for (const po of this.pools.values()) if (po.fijo) po.n = 0;
    const fx = mira.x, fz = mira.z, fl = Math.hypot(fx, fz) || 1;
    for (const c of this.celdas.values()) for (const que of ['b', 'c']) {
      const cop = c[que]?.cop; if (!cop) continue;
      const { m, dato } = cop;
      for (const [modelo, ini, n, tipo] of cop.grupos) {
        const lejos = (HASTA[tipo] || 120) * Q.detalle, coche = tipo === 'Coches', luz = tipo === 'Alumbrado';
        if (c.d > lejos) continue;
        const L2 = lejos * lejos, p0 = this.pool(modelo, 0, true, !/ventana|rotulo|garaje|portal/.test(modelo)), p1 = coche ? this.pool(modelo, 1) : p0, p2 = coche ? this.pool(modelo, 2) : p0;
        if (!p0) continue;
        for (let i = ini; i < ini + n; i++) {
          const k = i * 16, dx = m[k + 12] - p.x, dy = m[k + 13] - p.y, dz = m[k + 14] - p.z, d2 = dx * dx + dy * dy + dz * dz;
          if (d2 > L2) continue;
          if (luz && d2 < 8100) F.push([d2, m, k, modelo]);
          if (d2 > 1600 && (dx * fx + dz * fz) / fl < -.35 * Math.sqrt(d2)) continue;
          (d2 < A2 ? p0 : d2 < B2 ? p1 : p2).pon(m, k, dato[i * 2], dato[i * 2 + 1]);
        }
      }
    }
    for (const po of this.pools.values()) if (po.fijo) po.acaba();
    F.sort((a, b) => a[0] - b[0]);
    const u = M.U.uFar.value;
    for (let i = 0; i < u.length; i++) {
      const f = F[i];
      if (!f) { u[i].w = 0; continue; }
      const [, m, k, mod] = f, viaria = mod === 'farola_viaria', [x, y, z] = viaria ? [1.5, 8.8, 0] : [0, mod === 'farola_globo' ? 3.6 : 3.9, 0], s = 1000;
      u[i].set((m[k] * x + m[k + 4] * y + m[k + 8] * z) * s + m[k + 12], (m[k + 1] * x + m[k + 5] * y + m[k + 9] * z) * s + m[k + 13], (m[k + 2] * x + m[k + 6] * y + m[k + 10] * z) * s + m[k + 14], viaria ? 1 : .35);
    }
  }
  actualiza(p, mira) {
    this.turno = (this.turno || 0) + 1;
    if (this.turno % 6 === 1 || this.cambiado) { this.cambiado = false; this.reparte(p); }
    const giro = Math.abs(Math.atan2(mira.x, mira.z) - Math.atan2(this.mira.x, this.mira.z));
    if (this.donde.distanceToSquared(p) > 64 || (giro > .22 && giro < 6.06)) { if (this.donde.distanceToSquared(p) > 64) this.plantaCerca(p); this.donde.copy(p); this.mira.copy(mira); this.llena(p, mira); }
  }

  // ------------------------------------------------------------ coches aparcados
  /** El coche aparcado que hay a mano. */
  aparcado(x, z, y, r = 2.6) {
    let m = null, md = 1e9;
    for (const c of this.celdas.values()) if (c.d < 8) for (const que of ['b', 'c']) for (const [modelo, ini, n, tipo] of c[que]?.cop?.grupos || []) {
      if (tipo !== 'Coches' || !modelo.startsWith('coche_')) continue; const a = c[que].cop.m;
      for (let i = ini; i < ini + n; i++) { const k = i * 16, dx = x - a[k + 12], dz = z - a[k + 14]; if (Math.abs(dx) > 8 || Math.abs(dz) > 8 || Math.abs(a[k + 13] - y) > 2) continue; const g = Math.atan2(a[k + 2], a[k]), L = this.sitios.coches[modelo.slice(6)], ex = Math.max(0, Math.abs(dx * Math.cos(g) + dz * Math.sin(g)) - (L ? L[0] / 200 : 2)), ez = Math.max(0, Math.abs(-dx * Math.sin(g) + dz * Math.cos(g)) - (L ? L[1] / 200 : 1)), d = Math.hypot(ex, ez); if (d < r && d < md && L) { md = d; m = { c, que, i, tipo: modelo.slice(6), x: a[k + 12], y: a[k + 13], z: a[k + 14], g, cual: c[que].cop.dato[i * 2 + 1], d }; } }
    }
    return m;
  }
  coge(q) { this.cogidos.push([q.x, q.z, q.c, q.que]); this.esconde(q.c[q.que], q.x, q.z); this.donde.x = 1e9; }
  /** Con la red de carriles ya cargada, quita los coches aparcados que asoman a uno. */
  ponRed(red) { this.red = red; for (const c of this.celdas.values()) for (const q of ['b', 'c']) if (c[q]?.cop) this.despeja(c[q]); this.donde.x = 1e9; }
  despeja(p) { if (this.red) for (const b of p.bultos.l) if (b.tipo === 'Coches' && b.x < 1e8 && this.red.pisa(b)) { p.cop.m[b.i * 16 + 13] = -900; b.x = b.z = 1e9; } }
  esconde(p, x, z) {
    const { m, grupos } = p.cop; for (const [modelo, ini, n, tipo] of grupos) if (tipo === 'Coches') for (let i = ini; i < ini + n; i++) if (Math.hypot(m[i * 16 + 12] - x, m[i * 16 + 14] - z) < .3) m[i * 16 + 13] = -900;
    for (const b of p.bultos.l) if (b.tipo === 'Coches' && Math.hypot(b.x - x, b.z - z) < 1.2) { b.x = b.z = 1e9; }
  }

  /** Lo que se mueve (tráfico, bicis, luces) se vuelve a poner en cada imagen. */
  mueve() { for (const po of this.pools.values()) if (!po.fijo) po.acaba(); }

  // ------------------------------------------------------------ choques
  bultos(cop) {
    const f = this.modelos.meta.modelos, l = [], r = new Map();
    for (const [modelo, ini, n, tipo] of cop.grupos) {
      const q = f[modelo];
      if (!PARA.has(tipo) || !q || q.sin_choque || /luz|semaforo_(co|pe)/.test(modelo)) continue;
      const [a, b] = q.caja, tr = q.tronco;
      for (let i = ini; i < ini + n; i++) {
        const m = cop.m, k = i * 16, s = 1000, X = [m[k] * s, m[k + 2] * s], sx = Math.hypot(X[0], X[1]) || 1, sy = m[k + 5] * s, sz = Math.hypot(m[k + 8], m[k + 10]) * s;
        const cx = tr ? 0 : (a[0] + b[0]) / 2, cz = tr ? 0 : (a[1] + b[1]) / 2, hx = tr ? tr[0] / 100 : (b[0] - a[0]) / 2 * sx, hz = tr ? tr[0] / 100 : (b[1] - a[1]) / 2 * sz;
        const x = m[k + 12] + X[0] * cx + m[k + 8] * s * cz, z = m[k + 14] + X[1] * cx + m[k + 10] * s * cz, y0 = m[k + 13] + a[2] * sy, y1 = m[k + 13] + (tr ? tr[1] / 100 : b[2]) * sy;
        const j = l.push({ x, z, hx, hz, ux: X[0] / sx, uz: X[1] / sx, y0, y1, tipo, i }) - 1, R = Math.hypot(hx, hz) + .1;
        for (let u = Math.floor((x - R) / 6); u <= Math.floor((x + R) / 6); u++) for (let v = Math.floor((z - R) / 6); v <= Math.floor((z + R) / 6); v++) { const c = u * 65536 + v; let h = r.get(c); if (!h) r.set(c, h = []); h.push(j); }
      }
    }
    return { l, r };
  }
  *redes(x, z, margen = 24) {
    for (let i = Math.floor((x - margen) / LADO); i <= Math.floor((x + margen) / LADO); i++) for (let j = Math.floor((z - margen) / LADO); j <= Math.floor((z + margen) / LADO); j++) {
      const c = this.celdas.get(`${i},${j}`); if (!c) continue;
      for (const q of ['b', 'c', 'a']) if (c[q]?.red) yield c[q].red;
    }
  }
  /** El suelo que hay debajo de un punto: altura, inclinación y material. */
  suelo(x, z, y, sube = .6) {
    let my = -1e9, mt = -1, mr = null, agua = -1e9;
    for (const r of this.redes(x, z, 60)) {
      const cx = Math.floor((x - r.x0) / 2), cz = Math.floor((z - r.z0) / 2);
      if (cx < 0 || cz < 0 || cx >= r.nx || cz >= r.nz) continue;
      const c = cz * r.nx + cx, T = r.tri;
      for (let i = r.ini[c]; i < r.ini[c + 1]; i++) {
        const t = r.lista[i] * 9, x0 = T[t], z0 = T[t + 2], a = T[t + 3] - x0, b = T[t + 5] - z0, d = T[t + 6] - x0, e = T[t + 8] - z0, det = a * e - d * b;
        if (Math.abs(det) < 1e-7) continue;
        const u = ((x - x0) * e - (z - z0) * d) / det, v = ((z - z0) * a - (x - x0) * b) / det;
        if (u < -1e-3 || v < -1e-3 || u + v > 1.001) continue;
        const h = T[t + 1] + u * (T[t + 4] - T[t + 1]) + v * (T[t + 7] - T[t + 1]);
        if (r.mat[t / 9] === 250) { if (h > agua && h < y + 3) agua = h; continue; }
        if (h > my && h < y + sube) { my = h; mt = t; mr = r; }
      }
    }
    if (mt < 0) return null;
    const T = mr.tri, t = mt, ax = T[t + 3] - T[t], ay = T[t + 4] - T[t + 1], az = T[t + 5] - T[t + 2], bx = T[t + 6] - T[t], by = T[t + 7] - T[t + 1], bz = T[t + 8] - T[t + 2];
    let nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx; const l = Math.hypot(nx, ny, nz) * (ny < 0 ? -1 : 1) || 1;
    return { y: my, nx: nx / l, ny: ny / l, nz: nz / l, mat: mr.mat[t / 9], agua };
  }
  /** Saca una bola de los muros y de los muebles. Devuelve cuánto ha empujado. */
  empuja(q, y, r, bajo = y - r) {          // lo que no llega a la altura `bajo` se pisa: un coche sube un bordillo
    let tot = 0;
    for (const re of this.redes(q.x, q.z, 60)) {
      const a0 = Math.max(0, Math.floor((q.x - r - re.x0) / 2)), a1 = Math.min(re.nx - 1, Math.floor((q.x + r - re.x0) / 2)), b0 = Math.max(0, Math.floor((q.z - r - re.z0) / 2)), b1 = Math.min(re.nz - 1, Math.floor((q.z + r - re.z0) / 2)), T = re.tri;
      for (let b = b0; b <= b1; b++) for (let a = a0; a <= a1; a++) { const c = b * re.nx + a; for (let i = re.ini[c]; i < re.ini[c + 1]; i++) {
        const t = re.lista[i] * 9;
        if (Math.max(T[t + 1], T[t + 4], T[t + 7]) < bajo || Math.min(T[t + 1], T[t + 4], T[t + 7]) > y + r) continue;
        const ux = T[t + 3] - T[t], uy = T[t + 4] - T[t + 1], uz = T[t + 5] - T[t + 2], vx = T[t + 6] - T[t], vy = T[t + 7] - T[t + 1], vz = T[t + 8] - T[t + 2], ny = uz * vx - ux * vz, nn = Math.hypot(uy * vz - uz * vy, ny, ux * vy - uy * vx);
        if (nn < 1e-9 || Math.abs(ny) / nn > .72) continue;       // lo que se puede pisar no empuja
        const p = cercano(q.x, y, q.z, T, t), dx = q.x - p[0], dy = y - p[1], dz = q.z - p[2], d = Math.hypot(dx, dy, dz), pl = Math.hypot(dx, dz);
        if (d >= r || pl < 1e-5 || p[1] < bajo) continue;
        const f = (Math.sqrt(Math.max(0, r * r - dy * dy)) - pl) / pl; if (f <= 0) continue;
        q.x += dx * f; q.z += dz * f; tot += f * pl;
      } }
    }
    const c = Math.floor(q.x / 6) * 65536 + Math.floor(q.z / 6);
    for (let i = Math.floor(q.x / LADO) - 1; i <= Math.floor(q.x / LADO) + 1; i++) for (let j = Math.floor(q.z / LADO) - 1; j <= Math.floor(q.z / LADO) + 1; j++) for (const k of ['b', 'c']) {
      const B = this.celdas.get(`${i},${j}`)?.[k]?.bultos; if (!B) continue;
      for (const h of B.r.get(c) || []) tot += contraCaja(q, y, r, B.l[h]);
    }
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const k of this.bosque.get((Math.floor(q.x / 16) + i) * 65536 + Math.floor(q.z / 16) + j) || []) {
      const s = this.arboles.sitio, dx = q.x - s[k * 4], dz = q.z - s[k * 4 + 2], d = Math.hypot(dx, dz), R = r + .17 * s[k * 4 + 3];
      if (d < R && d > 1e-4 && Math.abs(y - s[k * 4 + 1]) < 4) { q.x += dx / d * (R - d); q.z += dz / d * (R - d); tot += R - d; }
    }
    return tot;
  }
  /** Hasta dónde llega una línea sin tocar pared, para la cámara. */
  rayo(o, d, largo) {
    const p = { x: 0, z: 0 };
    for (let s = .3; s < largo; s += .22) {
      p.x = o.x + d.x * s; p.z = o.z + d.z * s; const y = o.y + d.y * s, x0 = p.x, z0 = p.z, g = this.suelo(p.x, p.z, y + .12, .12);
      if (this.empujaMuro(p, y, .2) > .004 || (g && y < g.y + .16)) return Math.max(.25, s - .25);
      p.x = x0; p.z = z0;
    }
    return largo;
  }
  empujaMuro(q, y, r) { const b = this.bosque; this.bosque = VACIO; const c = this.celdas, t = this.empuja(q, y, r); this.bosque = b; return t; }
  /** La clase de suelo (0–255) a un metro de resolución. */
  clase(x, z) { const c = this.celdas.get(`${Math.floor(x / LADO)},${Math.floor(z / LADO)}`); return c?.b?.clase ? c.b.clase[Math.floor(z - c.z) * 256 + Math.floor(x - c.x)] : 0; }
}
const VACIO = new Map();

export function contraCaja(q, y, r, b) {
  if (y + r < b.y0 || y - r > b.y1) return 0;
  const dx = q.x - b.x, dz = q.z - b.z; let u = dx * b.ux + dz * b.uz, v = -dx * b.uz + dz * b.ux;
  const cu = clamp(u, -b.hx, b.hx), cv = clamp(v, -b.hz, b.hz); let eu = u - cu, ev = v - cv, d = Math.hypot(eu, ev);
  if (d >= r) return 0;
  if (d < 1e-5) { const a = b.hx - Math.abs(u), c = b.hz - Math.abs(v); if (a < c) { eu = Math.sign(u) || 1; ev = 0; d = -a; } else { eu = 0; ev = Math.sign(v) || 1; d = -c; } } else { eu /= d; ev /= d; }
  const f = r - d; q.x += (eu * b.ux - ev * b.uz) * f; q.z += (eu * b.uz + ev * b.ux) * f;
  return f;
}
// El punto de un triángulo más cercano a otro (Ericson, Real-Time Collision Detection, 5.1.5)
function cercano(px, py, pz, T, t) {
  const ax = T[t], ay = T[t + 1], az = T[t + 2], bx = T[t + 3], by = T[t + 4], bz = T[t + 5], cx = T[t + 6], cy = T[t + 7], cz = T[t + 8];
  const abx = bx - ax, aby = by - ay, abz = bz - az, acx = cx - ax, acy = cy - ay, acz = cz - az, apx = px - ax, apy = py - ay, apz = pz - az;
  const d1 = abx * apx + aby * apy + abz * apz, d2 = acx * apx + acy * apy + acz * apz; if (d1 <= 0 && d2 <= 0) return [ax, ay, az];
  const bpx = px - bx, bpy = py - by, bpz = pz - bz, d3 = abx * bpx + aby * bpy + abz * bpz, d4 = acx * bpx + acy * bpy + acz * bpz; if (d3 >= 0 && d4 <= d3) return [bx, by, bz];
  const vc = d1 * d4 - d3 * d2; if (vc <= 0 && d1 >= 0 && d3 <= 0) { const v = d1 / (d1 - d3); return [ax + v * abx, ay + v * aby, az + v * abz]; }
  const cpx = px - cx, cpy = py - cy, cpz = pz - cz, d5 = abx * cpx + aby * cpy + abz * cpz, d6 = acx * cpx + acy * cpy + acz * cpz; if (d6 >= 0 && d5 <= d6) return [cx, cy, cz];
  const vb = d5 * d2 - d1 * d6; if (vb <= 0 && d2 >= 0 && d6 <= 0) { const w = d2 / (d2 - d6); return [ax + w * acx, ay + w * acy, az + w * acz]; }
  const va = d3 * d6 - d5 * d4; if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) { const w = (d4 - d3) / (d4 - d3 + d5 - d6); return [bx + w * (cx - bx), by + w * (cy - by), bz + w * (cz - bz)]; }
  const de = 1 / (va + vb + vc), v = vb * de, w = vc * de; return [ax + abx * v + acx * w, ay + aby * v + acy * w, az + abz * v + acz * w];
}
