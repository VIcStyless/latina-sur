// La partida: quién eres, qué conduces, qué hay cerca, y el bucle que lo mueve todo.
import * as THREE from 'three';
import { Q, json, bin, dato, lerp, clamp, suave, vuelta, hacia, azar, elige, TAU } from './base.js';
import { Motor } from './motor.js';
import { U } from './materiales.js';
import { Mundo, contraCaja } from './mundo.js';
import { Persona, Vecinos, molde } from './gente.js';
import { Red, Trafico, Vehiculo, DOS, pone } from './coches.js';
import { Avion, AVION, Ronda, planea } from './avion.js';
import { Sonido, EMISORAS } from './sonido.js';
import { Entrada } from './entrada.js';
import { Encargos } from './encargos.js';
import { Interfaz } from './interfaz.js';

const QUIEN = ['m01', 'p01', 'h08'], GRADO = Math.PI / 180, CLAVE = 'ls_partida';
const NUEVA = () => ({ v: 1, empezada: false, quien: 0, dinero: 40, hechos: [], marcas: {}, azulejos: [], hora: 10.4, sitio: null, va: null, km: 0 });
const TIENDAS = {
  tienda_fruta: ['Frutas Loli', [['Melocotones', 1.8, 'recuperas el aliento', 'aliento'], ['Sandía entera', 4.2, 'un minuto sin cansarte', 'fuelle'], ['Cerezas', 3.5, 'recuperas el aliento', 'aliento']]],
  tienda_bar: ['Bar La Esquina de Finat', [['Café con leche', 1.5, 'recuperas el aliento', 'aliento'], ['Bocata de calamares', 5.2, 'dos minutos sin cansarte', 'fuelle2'], ['Agua fresquita', 1.2, 'recuperas el aliento', 'aliento']]],
  tienda_trastero: ['El Trastero', [['Bici de segunda mano', 60, 'te la dejan en la puerta', 'bici'], ['Moto con mil historias', 900, 'te la dejan en la puerta', 'moto']]],
};

// dónde duerme cada avioneta
const HANGAR = [['aparcamiento1', 'cierzo', 0], ['aparcamiento2', 'alcotan', 0], ['aparcamiento3', 'vencejo', 0], ['aparcamiento4', 'cierzo', 0]];
/** Un aro en el aire, para los recorridos de vuelo. */
function haceAro(escena) { const x = new THREE.Mesh(new THREE.TorusGeometry(24, .8, 8, 56), new THREE.MeshBasicMaterial({ color: 0xF2B632, transparent: true, fog: false, toneMapped: false, depthWrite: false })); x.visible = false; x.renderOrder = 8; escena.add(x); return x; }
/** Círculo de luz en el suelo: dónde empieza un encargo o por dónde hay que pasar. */
function haceMarca(escena) {
  const g = new THREE.CylinderGeometry(1, 1, 1, 48, 1, true); g.translate(0, .5, 0);
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { c: { value: new THREE.Color() }, f: { value: 1 }, t: { value: 0 } },
    vertexShader: 'varying float h; varying float a; void main(){ h = uv.y; a = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: 'uniform vec3 c; uniform float f, t; varying float h, a; void main(){ float v = pow(1. - h, 2.2) * (.62 + .12 * sin(a * 75.4 + t * 2.)); gl_FragColor = vec4(c, v * f); }' });
  const x = new THREE.Mesh(g, m); x.renderOrder = 8; x.visible = false; x.frustumCulled = false; escena.add(x); return x;
}

export class Juego {
  constructor() {
    this.motor = new Motor(document.getElementById('lienzo')); this.mundo = new Mundo(this.motor); this.son = new Sonido(); this.ent = new Entrada(this.motor.r.domElement); this.cam = this.motor.cam;
    this.tmp = new THREE.Vector3(); this.mira = new THREE.Vector3(1, 0, 0); this.estado = 'carga'; this.giraCam = 0; this.cabeceo = -.12; this.lejosCam = 3.7; this.dCam = 3.7; this.aguante = 1; this.fuelle = 0; this.vehiculos = []; this.v = null; this.yo = { x: 0, y: 0, z: 0, g: 0, vx: 0, vz: 0, vy: 0, va: 0, aire: false, nada: false };
    try { this.p = { ...NUEVA(), ...JSON.parse(localStorage.getItem(CLAVE)) }; } catch { this.p = NUEVA(); }
    this.ui = new Interfaz(this); this.enc = new Encargos(this); this.marcas = Array.from({ length: 6 }, () => haceMarca(this.motor.escena)); this.aros = [0, 1].map(() => haceAro(this.motor.escena));
    this.faro = new THREE.SpotLight(0xffe7c4, 0, 60, .55, .7, 1.4); this.faro.castShadow = false; this.motor.escena.add(this.faro, this.faro.target);
  }
  async carga() {
    const ui = this.ui; ui.cargando(.05, 'Cargando el barrio…');
    const [calles, tra] = await Promise.all([json('calles.json'), bin(dato('trafico_osm.bin')), this.mundo.carga(f => ui.cargando(f * .7))]);
    this.sitios = this.mundo.sitios; this.red = new Red(tra); this.mundo.ponRed(this.red); this.trafico = new Trafico(this.mundo, this.red, this.sitios); this.vecinos = new Vecinos(this.mundo);
    this.callejero(calles); ui.cargando(.72, 'Llegan los vecinos…');
    const todos = ['h01', 'h02', 'h03', 'h04', 'h05', 'h06', 'h07', 'm02', 'm03', 'm04', 'm05', 'm06', 'm07', 'm08'], n = Q.movil ? 6 : 14; todos.sort(() => Math.random() - .5);
    await Promise.all([this.vecinos.carga(todos.slice(0, n)), this.pones(this.p.quien)]); this.haceAzulejos(); this.haceLluvia(); this.llenaPlazas(); this.ronda = new Ronda(this.mundo, this.sitios.rutas.aros);
    this.portada(); this.t0 = performance.now(); this.motor.r.setAnimationLoop(t => this.bucle(t));
    ui.cargando(.85, 'Colocando las calles…'); const T = performance.now();
    await new Promise(f => { const m = () => { const q = this.mundo.faltan; if ((q === 0 && performance.now() - T > 900) || performance.now() - T > 25000) f(); else { ui.cargando(Math.max(.85, .99 - q * .012)); setTimeout(m, 150); } }; m(); });
    ui.cargando(1);
  }
  async pones(i) { const m = await molde(QUIEN[i]); this.per?.quita(); this.per = new Persona(m, this.motor.escena); this.per.ve(false); }
  // ------------------------------------------------------------ estados
  para(que) { this.estado = que; this.ent.suelta(); document.body.classList.add('parado'); for (const k in this.son.bucles) if (!k.startsWith('amb')) this.son.bucle(k, 0); }
  portada() { this.para('portada'); this.ui.ui.hidden = true; this.vuelo = { t: 0, k: Math.floor(azar(VUELOS.length)) }; this.ui.portada(); this.son.sintoniza(-1); }
  juega() {
    const nuevo = this.estado === 'portada'; this.son.abre(); this.son.musica(null);
    if (nuevo) { this.coloca(); this.mundo.donde.x = 1e9; } this.ui.cierra(); this.ui.map.hidden = true; this.ui.ui.hidden = false; document.body.classList.remove('en-portada', 'parado'); this.estado = 'jugando'; this.ent.golpes.clear(); this.ent.atrapa(); this.per.ve(!this.v || !!this.v.dos); if (this.son.radio >= 0 && this.v) this.son.sintoniza(this.son.radio);
  }
  nueva() { this.p = NUEVA(); this.p.empezada = true; this.enc.a = null; this.ui.calla(); this.baja(true); this.yo.tela = 0; for (const v of this.vehiculos) v.quita?.(); this.vehiculos = []; this.llenaPlazas(); this.motor.hora = this.p.hora; this.pones(0).then(() => { this.juega(); this.guarda(); setTimeout(() => this.ui.titular('Latina Sur', 'Acércate al círculo de luz para empezar «El taller». O vete por ahí: el barrio entero está abierto.'), 900); }); }
  coloca() { const l = this.sitios.lugares.taller, s = this.p.sitio || [l.p[0] + 7, l.p[1], l.p[2] - 6, l.giro * GRADO + 2.4]; this.pon(s[0], s[1], s[2], s[3]); this.motor.hora = this.p.hora; }
  pon(x, y, z, g) { const Y = this.yo; Object.assign(Y, { x, y: y + .2, z, g, vx: 0, vz: 0, vy: 0, aire: false }); Y.cae = 0; Y.tela = 0; this.giraCam = g; this.cabeceo = -.1; this.dCam = this.lejosCam; }
  guarda() { const y = this.yo, p = this.p; if (!p.empezada) return; const v = this.v; if (!(v?.vuela && !v.apoya) && !y.tela) p.sitio = v ? [v.x + 2.2 * Math.sin(v.g), v.y, v.z - 2.2 * Math.cos(v.g), v.g] : [y.x, y.y, y.z, y.g]; p.hora = this.motor.hora; try { localStorage.setItem(CLAVE, JSON.stringify(p)); } catch { /* sin sitio o en privado: se juega igual */ } }
  encarna(i) { if (this.p.quien === i) return; this.p.quien = i; this.ui.fundido(() => this.pones(i).then(() => { this.per.ve(!this.v || !!this.v.dos); })); this.ui.titular(['Nuria', 'Chispa', 'Anselmo'][i], ['Mecánica', 'Electricista', 'Mecánico de aviones'][i]); this.guarda(); }
  donde() { return this.v || this.yo; }
  /** El botón de volver del teléfono: cierra lo que haya abierto o pone la pausa. Devuelve false si ya no queda nada que cerrar. */
  atras() { if (this.estado === 'jugando') { this.para('pausa'); this.ui.pausa(); return true; } if (this.estado === 'mapa') { this.ui.cierraMapa(); return true; } if (this.estado === 'pausa' || this.estado === 'tienda') { this.juega(); return true; } return this.ui.vuelve?.() || false; }
  // ------------------------------------------------------------ sitios
  callejero(l) { this.rejCalle = new Map(); l.forEach(([n, p]) => { for (let i = 0; i + 3 < p.length; i += 2) { const L = Math.hypot(p[i + 2] - p[i], p[i + 3] - p[i + 1]), k = Math.max(1, Math.ceil(L / 25)), vis = new Set(); for (let j = 0; j <= k; j++) { const x = lerp(p[i], p[i + 2], j / k), z = lerp(p[i + 1], p[i + 3], j / k), c = Math.floor(x / 64) * 65536 + Math.floor(z / 64); if (vis.has(c)) continue; vis.add(c); let h = this.rejCalle.get(c); if (!h) this.rejCalle.set(c, h = []); h.push([n, p[i], p[i + 1], p[i + 2], p[i + 3]]); } } }); }
  queCalle(x, z) {
    let m = 34, n = ''; for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const [q, a, b, c, d] of this.rejCalle.get((Math.floor(x / 64) + i) * 65536 + Math.floor(z / 64) + j) || []) { const dx = c - a, dz = d - b, t = clamp(((x - a) * dx + (z - b) * dz) / (dx * dx + dz * dz || 1), 0, 1), e = Math.hypot(x - a - dx * t, z - b - dz * t); if (e < m) { m = e; n = q; } }
    if (n) return n; if (Math.hypot(x - 575, z - 1030) < 130) return 'Lago del parque'; return this.mundo.clase(x, z) ? 'Parque' : '';
  }
  llenaPlazas() {
    const L = this.sitios.lugares, b = (k, tipo, dx, dz, cual, g = 0) => { const l = L[k].p; this.aparca(tipo, l[0] + dx, l[1], l[2] + dz, g, cual); };
    b('pumptrack', 'bici', 1, -2, 0, .4); b('pumptrack', 'bici', 2.2, -2.4, 1, .5); b('pumptrack', 'bici', 3.4, -2.8, 2, .6); b('cruces_alto', 'bici', 1.5, 1, 1, .9); b('taller', 'moto', 4, 3, 0, 1.2); b('plaza', 'moto', 3, 2, 1, 2.2); b('biblioteca', 'bici', 2, 2, 2, 0); b('aerodromo', 'moto', 5, 5, 2, .6); this.hangares(true);
  }
  /** Cada avioneta a su sitio: si la de una plaza falta y no hay nadie mirando, se repone. */
  hangares(ya) { const y = this.donde(); for (const [k, tipo, cual] of HANGAR) { const l = this.sitios.lugares[k], p = l.p; if ((ya || Math.hypot(p[0] - y.x, p[2] - y.z) > 260) && !this.vehiculos.some(v => v.vuela && Math.hypot(v.x - p[0], v.z - p[2]) < 16)) this.aparca(tipo, p[0], p[1], p[2], l.giro * GRADO, cual); } }
  aparca(tipo, x, y, z, g, cual) { const v = AVION[tipo] ? new Avion(this.mundo, tipo, x, y, z, g, cual) : new Vehiculo(this.mundo, this.sitios, tipo, x, y, z, g, cual); this.vehiculos.push(v); return v; }
  /** Deja un vehículo en su sitio para un encargo; si ya está ahí, vale el que hay. */
  trae(tipo, p, giro, cual) {
    let g = giro * GRADO; if (AVION[tipo]) { const a = this.vehiculos.find(v => v.tipo === tipo && Math.hypot(v.x - p[0], v.z - p[2]) < 16 && !v.cae) || this.aparca(tipo, p[0], p[1], p[2], g, cual); a.dano = 0; return a; }
    if (!DOS[tipo]) { const c = this.red.cerca(p[0], p[2], null, 14, 5); if (c && !giro) { const q = this.red.punto(c.l, c.s, {}); g = Math.atan2(q.dz, q.dx); } }
    const y = this.vehiculos.find(v => v.tipo === tipo && Math.hypot(v.x - p[0], v.z - p[2]) < 6 && v !== this.v && v.dano < 4); if (y) return y; const v = this.aparca(tipo, p[0], p[1] + .15, p[2], g, cual); v.encargo = true; return v;
  }
  /** Ledesma sale por su carril hacia donde vaya. */
  presa(a) {
    const y = this.donde(), c = this.red.camino({ x: y.x + Math.cos(y.g) * 34, z: y.z + Math.sin(y.g) * 34, g: y.g }, { x: a[0], z: a[2] }) || this.red.camino({ x: y.x, z: y.z }, { x: a[0], z: a[2] }); if (!c) return null;
    const q = this.trafico.nuevo('berlina', c.carriles[0], Math.min(this.red.largo[c.carriles[0]] * .6, 30)); q.cual = 4; q.fijo = true; q.ruta = c.carriles.slice(1); q.id = -1; this.trafico.l.push(q); this.trafico.coloca(q); return this.laPresa = q;
  }
  quitaPresa() { if (this.laPresa) { this.laPresa.fijo = false; this.laPresa.prisa = 1; this.laPresa.ruta.length = 0; this.trafico.amplia(this.laPresa); this.laPresa = null; } }
  // ------------------------------------------------------------ GPS
  destino(p) { this.p.va = p; if (!this.enc.a) this.gps(p); this.guarda(); }
  gps(p) { this.meta = p; this.camino = null; this.reGps = 0; }
  siguePor(dt) {
    const m = this.meta || (this.enc.a ? null : this.p.va), y = this.donde(); if (!m || (this.v?.vuela && !this.v.apoya) || this.yo.tela) { this.camino = null; return; }
    if (!this.enc.a && Math.hypot(m[0] - y.x, m[2] - y.z) < 14) { this.p.va = null; this.gps(null); this.ui.titular('Has llegado', this.calle || ''); return; }
    const c = this.camino; if (c) { let d = 1e9, k = c.i; for (let i = c.i; i < Math.min(c.pts.length, c.i + 240); i += 3) { const e = Math.hypot(c.pts[i] - y.x, c.pts[i + 2] - y.z); if (e < d) { d = e; k = i; } } c.i = k; c.fuera = d; }
    if ((this.reGps -= dt) <= 0 && (!c || c.fuera > 24)) { this.reGps = 2; const q = this.red.camino({ x: y.x, z: y.z, g: this.v ? y.g : null }, { x: m[0], z: m[2] }); this.camino = q && { pts: q.pts, i: 0, metros: q.metros, fuera: 0 }; if (this.camino) this.camino.pts.push(...m); }
  }
  // ------------------------------------------------------------ lo que hay a mano
  busca() {
    this.cosa = null; if (this.estado !== 'jugando' || this.ui.cola || this.yo.tela) return; const E = this.enc, L = this.sitios.lugares, Y = this.yo;
    if (this.v) { if (Math.abs(this.v.v) < 5 && !(this.v.vuela && !this.v.apoya)) { if (E.cerca && !E.a) this.cosa = { t: `Empezar «${E.cerca.t}»`, f: () => E.empieza(E.cerca) }; } return; }
    let m = 2.3, v = null; for (const o of this.vehiculos) { const dx = Y.x - o.x, dz = Y.z - o.z, c = Math.cos(o.g), s = Math.sin(o.g), d = Math.hypot(Math.max(0, Math.abs(dx * c + dz * s) - o.largo / 2), Math.max(0, Math.abs(-dx * s + dz * c) - o.ancho / 2)); if (d < m && Math.abs(o.y - Y.y) < 2) { m = d; v = o; } }
    const mision = E.a?.p?.[0] === 'monta' && v === E.a.v;
    if (v && mision) { this.cosa = { t: this.nombre(v.tipo), f: () => this.sube(v) }; return; }
    if (E.cerca && !E.a) { this.cosa = { t: `Empezar «${E.cerca.t}»`, f: () => E.empieza(E.cerca) }; return; }
    if (v) { this.cosa = { t: this.nombre(v.tipo), f: () => this.sube(v) }; return; }
    for (const k in L) { const l = L[k], d = Math.hypot(l.p[0] - Y.x, l.p[2] - Y.z); if (d > 4.5 || Math.abs(l.p[1] - Y.y) > 4) continue; if (k.startsWith('metro_')) { this.cosa = { t: `Entrar en ${l.nombre}`, f: () => this.metro(k) }; return; } if (TIENDAS[k]) { this.cosa = { t: `Comprar en ${TIENDAS[k][0]}`, f: () => this.tienda(k) }; return; } }
    const q = this.mundo.aparcado(Y.x, Y.z, Y.y, 1.5); if (q) { this.cosa = { t: this.nombre(q.tipo), f: () => { this.mundo.coge(q); this.sube(this.aparca(q.tipo, q.x, q.y + .05, q.z, q.g, q.cual)); } }; return; }
    let o = null; m = 2.2; for (const n of this.vecinos.l) if (n.d < m && !n.dice) { m = n.d; o = n; } if (o) this.cosa = { t: 'Hablar', f: () => this.vecinos.charla(o) };
  }
  nombre(t) { return `Subir ${AVION[t]?.sube || { bici: 'a la bici', moto: 'a la moto', furgoneta: 'a la furgoneta', autobus: 'al autobús', taxi: 'al taxi' }[t] || 'al coche'}`; }
  sube(v) { this.v = v; this.v.mio = true; v.vacio = false; v.vx = v.vz = v.vy = 0; this.per.ve(!!v.dos); this.son.toca(v.dos ? 'pisada' : 'puerta', .7); this.gps(this.meta); this.quieta = 0; if (v.vuela) { this.giraCam = v.g; this.cabeceo = -.1; v.puesta = false; v.cae = false; const n = v.f.sube.slice(5); this.ui.titular(n[0].toUpperCase() + n.slice(1), Q.tactil ? 'Mantén «Gas» para despegar. Con el palo, hacia dónde ir; con «Usar», saltas en paracaídas.' : this.ent.mando ? 'Gatillo derecho, gas. Palo atrás, sube el morro.' : 'W da gas y S lo quita. El ratón o las flechas señalan hacia dónde ir.'); return; } if (this.son.radio >= 0 && !v.dos) this.son.sintoniza(this.son.radio); }
  baja(ya) {
    const v = this.v; if (!v) return; this.v = null; v.vacio = true; this.son.a?.pause(); for (const k of ['motor', 'motor_moto', 'motor_avion', 'ruedas', 'derrape']) this.son.bucle(k, 0); if (v.vuela) v.para(); v.vx = v.vz = v.v = 0; v.dir = 0; if (v.dos) { v.tumba = v.ala = 0; }
    const Y = this.yo; let l = 1; for (const s of [-1, 1]) { const w = v.ancho / 2 + .55, q = { x: v.x - Math.sin(v.g) * w * s, z: v.z + Math.cos(v.g) * w * s }, a = q.x, b = q.z; this.mundo.empuja(q, v.y + .9, .3); if (Math.hypot(q.x - a, q.z - b) < .25) { l = s; break; } }
    const w = v.ancho / 2 + .55; Object.assign(Y, { x: v.x - Math.sin(v.g) * w * l, y: v.y + .25, z: v.z + Math.cos(v.g) * w * l, g: v.g, vx: 0, vz: 0, vy: 0, aire: false }); this.per.ve(true); if (!ya) this.son.toca(v.dos ? 'pisada' : 'puerta', .7); this.guarda();
  }
  /** Salto en paracaídas: la avioneta sigue sola hasta que cae. */
  salta() {
    const v = this.v, Y = this.yo; this.v = null; v.vacio = true; v.cae = true; v.puesta = false; for (const k of ['motor_avion', 'ruedas']) this.son.bucle(k, 0);
    Object.assign(Y, { x: v.x - Math.sin(v.g) * 1.7, y: v.y - 1.2, z: v.z + Math.cos(v.g) * 1.7, g: v.g, vx: v.vel.x * .75, vz: v.vel.z * .75, vy: Math.min(0, v.vel.y), va: 0, aire: true, nada: false, tela: .001 }); this.per.ve(true); this.son.toca('puerta', .5); setTimeout(() => this.son.toca('tela', .8), 700); this.dCam = 3; this.cabeceo = Math.min(this.cabeceo, -.25);
  }
  /** La avioneta se ha roto. Quien la llevaba sale por su pie en la calle más cercana. */
  estrella(v) {
    const i = this.vehiculos.indexOf(v), d = Math.hypot(v.x - this.cam.position.x, v.z - this.cam.position.z); if (i >= 0) this.vehiculos.splice(i, 1); v.quita(); const f = clamp(1 - d / 900, 0, 1); this.son.toca('choque', f, .6); this.son.toca('golpe', f, .5);
    if (v !== this.v) return; this.v = null; for (const k of ['motor_avion', 'ruedas']) this.son.bucle(k, 0); this.para('tienda');
    this.ui.fundido(() => { Object.assign(this.yo, { x: v.x, z: v.z, tela: 0 }); const a = this.sitios.lugares.aerodromo, c = Math.hypot(v.x - a.p[0], v.z - a.p[2]) > 900 && this.red.cerca(v.x, v.z, null, 400, 5); if (c) this.rescata(); else this.pon(...a.p, a.giro * GRADO); this.mundo.donde.x = 1e9; this.juega(); if (this.enc.a?.v === v) this.enc.pierde('Has estrellado la avioneta.'); else this.ui.titular('Siniestro total', 'Tú, sin un rasguño. La avioneta, para chatarra.', 'mal'); this.guarda(); });
  }
  metro(k) {
    const L = this.sitios.lugares, l = Object.keys(L).filter(q => q.startsWith('metro_') && q !== k); this.para('tienda'); const pr = 1.5;
    this.ui.pinta(`<h1>${L[k].nombre}</h1><p>Billete sencillo: 1,50 €. Llevas ${this.p.dinero.toFixed(2).replace('.', ',')} €.</p>`, [...l.map(q => ({ t: L[q].nombre.replace('Metro ', ''), no: this.p.dinero < pr, f: () => { this.p.dinero -= pr; this.son.toca('encargo', .6); this.ui.fundido(() => { const p = L[q].p; this.pon(p[0], p[1], p[2], L[q].giro * GRADO); this.motor.hora = (this.motor.hora + .15) % 24; this.mundo.donde.x = 1e9; this.juega(); this.guarda(); }); } })), { t: 'Volver a la calle', f: () => this.juega() }]);
  }
  tienda(k) {
    const [n, c] = TIENDAS[k]; this.para('tienda'); this.ui.tienda(n, c, x => {
      this.p.dinero -= x[1]; this.son.toca('caja', .8); const y = this.yo; if (x[3] === 'aliento') this.aguante = 1; if (x[3].startsWith('fuelle')) { this.aguante = 1; this.fuelle = x[3] === 'fuelle' ? 60 : 120; }
      if (x[3] === 'bici' || x[3] === 'moto') this.aparca(x[3], y.x + Math.cos(y.g) * 2.4, y.y + .1, y.z + Math.sin(y.g) * 2.4, y.g + 1.5, Math.floor(azar(3))); this.guarda(); this.tienda(k);
    });
  }
  haceAzulejos() {
    const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); g.fillStyle = '#F7F4EC'; g.fillRect(0, 0, 128, 128); g.strokeStyle = g.fillStyle = '#1D4E9E'; g.lineWidth = 6; g.strokeRect(5, 5, 118, 118);
    for (let k = 0; k < 4; k++) { g.save(); g.translate(64, 64); g.rotate(k * Math.PI / 2); g.beginPath(); g.moveTo(0, 0); g.quadraticCurveTo(26, -18, 0, -50); g.quadraticCurveTo(-26, -18, 0, 0); g.fill(); g.beginPath(); g.arc(44, 44, 9, 0, 7); g.fillStyle = '#E0A526'; g.fill(); g.restore(); g.fillStyle = '#1D4E9E'; } g.beginPath(); g.arc(64, 64, 9, 0, 7); g.fillStyle = '#E0A526'; g.fill();
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; this.azul = new THREE.Mesh(new THREE.BoxGeometry(.34, .34, .035), new THREE.MeshStandardMaterial({ map: t, roughness: .25, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: .22 })); this.azul.visible = false; this.motor.escena.add(this.azul);
  }
  azulejos(t) {
    const y = this.donde(), L = this.sitios.lugares; let m = 90, k = 0, p = null; for (let i = 1; i <= 12; i++) { if (this.p.azulejos.includes(i)) continue; const q = L['azulejo' + i]?.p; if (!q) continue; const d = Math.hypot(q[0] - y.x, q[2] - y.z); if (d < m) { m = d; k = i; p = q; } }
    this.azul.visible = !!p; if (!p) return; this.azul.position.set(p[0], p[1] + 1.15 + Math.sin(t * 2) * .06, p[2]); this.azul.rotation.y = t * 1.1;
    if (m < 1.8 && Math.abs(y.y - p[1]) < 3) { this.p.azulejos.push(k); this.p.dinero += 25; const n = this.p.azulejos.length; this.son.toca('azulejo', .9); if (n === 12) { this.p.dinero += 300; this.ui.titular('¡Los doce azulejos!', '+325 €. El barrio entero, pieza a pieza.', 'bien'); } else this.ui.titular(`Azulejo ${n} de 12`, '+25 €'); this.guarda(); }
  }
  // ------------------------------------------------------------ lluvia
  haceLluvia() {
    const n = Q.movil ? 700 : 2200, p = new Float32Array(n * 6), k = new Float32Array(n * 2); for (let i = 0; i < n; i++) { const x = azar(1), y = azar(1), z = azar(1); p.set([x, y, z, x, y, z], i * 6); k[i * 2 + 1] = 1; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('k', new THREE.BufferAttribute(k, 1));
    this.gotas = new THREE.LineSegments(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { o: { value: new THREE.Vector3() }, t: { value: 0 }, f: { value: 0 }, l: { value: 1 } }, vertexShader: 'attribute float k; uniform vec3 o; uniform float t; varying float a; void main(){ vec3 c = vec3(24., 14., 24.), v = vec3(1.4, -13., .6), p = position * c + v * t; p = mod(p - o, c) - c * .5 + o; a = k; p -= v * .028 * k; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.); }', fragmentShader: 'uniform float f, l; varying float a; void main(){ gl_FragColor = vec4(vec3(.72, .78, .84) * l, f * .30 * a); }' }));
    this.gotas.frustumCulled = false; this.gotas.visible = false; this.motor.escena.add(this.gotas); this.tiempo = azar(300, 600);
  }
  llueve(dt) {
    const m = this.motor; if ((this.tiempo -= dt) < 0) { m.lluvia = m.lluvia ? 0 : Math.random() < .45 ? 1 : 0; this.tiempo = m.lluvia ? azar(90, 170) : azar(260, 520); }
    this.moja = lerp(this.moja || 0, m.lluvia, 1 - Math.exp(-dt * .3)); const g = this.gotas, u = g.material.uniforms; if ((this.tTecho = (this.tTecho || 0) - dt) < 0) { this.tTecho = .35; const c = this.cam.position, s = this.moja > .03 && this.mundo.suelo(c.x, c.z, c.y + 34, 32); this.cubre = s && s.y > c.y + 1 ? 1 : 0; }
    m.seco = lerp(m.seco || 0, this.cubre || 0, 1 - Math.exp(-dt * 6)); g.visible = this.moja * (1 - m.seco) > .03; u.o.value.copy(this.cam.position); u.t.value += dt; u.f.value = this.moja * (1 - m.seco); u.l.value = lerp(.12, 1, m.dia ?? 1); this.son.bucle('lluvia', this.moja * .5);
  }
  // ------------------------------------------------------------ a pie
  anda(dt, e) {
    if (this.yo.tela) { if (planea(this, dt, e)) { this.son.bucle('ruedas', .22, 1.6); return; } this.son.bucle('ruedas', 0); this.son.toca('golpe', .4); this.guarda(); }
    const Y = this.yo, W = this.mundo, c = Math.cos(this.giraCam), s = Math.sin(this.giraCam), fuerza = Math.hypot(e.x, e.y), g0 = W.suelo(Y.x, Y.z, Y.y, .55), agua = g0 ? g0.agua : -1e9;
    if (this.fuelle > 0) this.fuelle -= dt; const corre = e.correr && this.aguante > .02 && fuerza > .3; this.aguante = clamp(this.aguante + dt * (corre && this.fuelle <= 0 ? -1 / 16 : 1 / 7), 0, 1);
    Y.nada = agua > (g0?.y ?? -1e9) + 1.05 && Y.y < agua - .85; const tope = Y.nada ? (corre ? 2.2 : 1.4) : e.pasear ? 1.6 : corre ? 6.4 : 3.9, dx = c * e.y - s * e.x, dz = s * e.y + c * e.x, k = 1 - Math.exp(-dt * (Y.aire ? 1.6 : 10));
    Y.vx += (dx * tope - Y.vx) * k; Y.vz += (dz * tope - Y.vz) * k;
    const n = Math.max(1, Math.ceil(Math.hypot(Y.vx, Y.vz) * dt / .22)), ax = Y.x, az = Y.z;
    for (let i = 0; i < n; i++) {
      const q = { x: Y.x + Y.vx * dt / n, z: Y.z + Y.vz * dt / n }; W.empuja(q, Y.y + .82, .30); W.empuja(q, Y.y + 1.45, .24);
      for (const o of this.solidos) if (Math.abs(o.x - q.x) < 8 && Math.abs(o.z - q.z) < 8 && Math.abs(o.y - Y.y) < 2) contraCaja(q, Y.y + .8, .3, { x: o.x, z: o.z, hx: o.largo / 2, hz: o.ancho / 2, ux: Math.cos(o.g), uz: Math.sin(o.g), y0: o.y, y1: o.y + 1.5 });
      const g = W.suelo(q.x, q.z, Y.y, Y.aire ? .3 : .55); if (g && g.ny < .5 && g.y > Y.y + .1 && !Y.aire) continue; Y.x = q.x; Y.z = q.z;
    }
    const g = W.suelo(Y.x, Y.z, Y.y, .55), suelo = g ? g.y : null;
    if (Y.nada) { Y.vy = 0; Y.y += (agua - 1.28 - Y.y) * (1 - Math.exp(-dt * 5)); Y.aire = false; if (suelo !== null && Y.y < suelo) Y.y = suelo; }
    else if (Y.aire || suelo === null || Y.y - suelo > .4) { Y.vy -= 13 * dt; Y.y += Y.vy * dt; Y.aire = true; if (suelo !== null && Y.y <= suelo && Y.vy <= 0) { if (Y.vy < -7) this.son.toca('golpe', .4); else if (Y.vy < -2) this.son.toca('pisada', .6); Y.y = suelo; Y.vy = 0; Y.aire = false; } else if (suelo === null) { Y.cae = (Y.cae || 0) + dt; if (Y.cae > (this.mundo.faltan ? 30 : 2.5)) this.rescata(); else if (this.mundo.faltan) { Y.vy = 0; Y.y = Math.max(Y.y, W.altura(Y.x, Y.z) || Y.y); } } }
    else { Y.y += (suelo - Y.y) * (1 - Math.exp(-dt * 22)); Y.vy = 0; Y.cae = 0; }
    if (this.ent.una('saltar') && !Y.aire && !Y.nada) { Y.vy = 4.9; Y.y += .03; Y.aire = true; this.son.toca('pisada', .5); }
    const v = Math.hypot(Y.x - ax, Y.z - az) / Math.max(dt, 1e-3); Y.va += (Math.min(v, 8) - Y.va) * (1 - Math.exp(-dt * 12)); if (v > .35 && fuerza > .1) Y.g += vuelta(Math.atan2(Y.vz, Y.vx) - Y.g) * (1 - Math.exp(-dt * 11));
    const f = Math.floor(this.per.fase / Math.PI); if (f !== this.pie && Y.va > .6 && !Y.aire) { this.pie = f; this.son.toca(Y.nada ? 'pisada' : 'paso', Y.va > 3 ? .42 : .25, azar(.92, 1.08)); }
    this.per.mira = clamp(vuelta(Y.g - this.giraCam), -1, 1); this.per.pon(Y.x, Y.y, Y.z, Y.g); this.per.pose(dt, Y.va, { aire: Y.aire && Math.abs(Y.vy) > .8 ? 1 : 0, nada: Y.nada ? 1 : 0 }); this.v || this.per.ve(this.dCam > .75);
  }
  rescata() { const c = this.red.cerca(this.yo.x, this.yo.z, null, 400, 5); this.yo.cae = 0; if (c) { const q = this.red.punto(c.l, c.s, {}); this.pon(q.x - q.dz * 4, q.y + .5, q.z + q.dx * 4, Math.atan2(q.dz, q.dx)); } }
  // ------------------------------------------------------------ conduciendo
  /** En avioneta: con el ratón o las flechas se señala hacia dónde ir; con el mando o los dedos, la palanca va directa. */
  pilota(dt, e) {
    const v = this.v, son = this.son, d = this.directo = Q.tactil || !!this.ent.mando, gas = d ? e.gas : e.motor;
    if (!d && !v.apoya) { const x = e.lados; if (x && vuelta(this.giraCam - v.g) * x < 1.05) this.giraCam = vuelta(this.giraCam + x * dt * 1.25); this.cabeceo = clamp(this.cabeceo + e.alza * dt * .8, -1.15, .75); }
    v.mueve(dt, { gas, gira: e.x, morro: Q.tactil ? e.y : -e.y, freno: e.mano || gas < 0, mira: d ? null : { g: this.giraCam, c: this.cabeceo } }); this.p.km += v.v * dt / 1000;
    son.bucle('motor_avion', .16 + .34 * v.vueltas, .62 + .62 * v.vueltas); son.bucle('ruedas', clamp(v.v / 110, 0, .4), v.apoya ? .7 + v.v / 60 : 1.5); if (v.golpe > 1.2) { son.toca(v.apoya ? 'derrape' : 'choque', clamp(v.golpe / 8, .15, .8), 1.3); this.sacude = Math.min(1, v.golpe / 9); }
    if (v.roto) { this.estrella(v); return; }
    const D = Math.hypot(v.x + 700, v.z - 400); if (D > 5200 && !this.lejisimos) { this.lejisimos = true; this.ui.titular('Vuelve al barrio', 'La torre no te deja ir más lejos.'); } else if (D < 5000) this.lejisimos = false; if (D > 6400) { v.vel.x *= -1; v.vel.z *= -1; v.orienta(v.g + Math.PI, v.cab, 0); this.giraCam = v.g; }
  }
  conduce(dt, e) {
    if (this.v.vuela) { this.pilota(dt, e); return; }
    const v = this.v, son = this.son; v.moja = this.moja; if (v.dos && !v.dos.motor) { const r = e.correr && this.aguante > .03; this.aguante = clamp(this.aguante + dt * (r && e.gas > 0 && this.fuelle <= 0 ? -1 / 14 : 1 / 9), 0, 1); v.f = r ? { v: 13.8, a: 4, f: 6.5, agarre: 8.8 } : { v: 9.4, a: 2.6, f: 6.5, agarre: 8.5 }; if (this.ent.una('saltar') && !v.aire) { v.vy = 3.4; v.aire = true; v.y += .05; } if (e.gas > 0) v.biela = (v.biela + v.v * dt / (v.r * 2.3)) % TAU; }
    v.mueve(dt, { gas: e.gas, gira: e.x, mano: !v.dos && e.mano }, this.solidos); this.p.km += Math.abs(v.v) * dt / 1000;
    if (v.golpe > 1.6) { son.toca('choque', clamp(v.golpe / 11, .15, 1), azar(.9, 1.1)); if (v.golpe > 4) v.dano += v.golpe / 14; this.sacude = Math.min(1, v.golpe / 12); this.ent.pad?.vibrationActuator?.playEffect?.('dual-rumble', { duration: 180, strongMagnitude: clamp(v.golpe / 12, .1, 1), weakMagnitude: .4 }).catch?.(() => {}); if (v.dos && v.golpe > 8) { this.baja(); this.yo.vy = 3; this.yo.aire = true; this.ui.titular('¡Al suelo!', 'Frena antes de las curvas.', 'mal'); return; } }
    const V = Math.abs(v.v), F = v.f.v; if (!v.dos || v.dos.motor) { const m = v.dos ? 'motor_moto' : 'motor', M = V / F * 5, g = Math.floor(M), t = .62 + (M - g) * .55 + g * .10 + Math.max(0, e.gas) * .12; this.tono = lerp(this.tono || t, t, 1 - Math.exp(-dt * 9)); son.bucle(m, .22 + Math.abs(e.gas) * .16, this.tono * (v.tipo === 'autobus' ? .62 : v.tipo === 'furgoneta' ? .82 : 1)); }
    son.bucle('ruedas', clamp(V / 40, 0, .5) * (v.aire ? .1 : 1), .7 + V / 40); son.bucle('derrape', !v.dos && !v.aire ? clamp(v.derrapa, 0, 1) * .45 : 0, .85 + V / 90);
    if (this.ent.una('claxon') && !(v.dos && !v.dos.motor)) son.toca('claxon', .7, v.tipo === 'autobus' ? .7 : 1);
    if (this.ent.una('radio') && !v.dos) { const k = son.radio >= EMISORAS.length - 1 ? -1 : son.radio + 1; son.sintoniza(k); this.ui.titular(k < 0 ? 'Radio apagada' : EMISORAS[k][1], ''); }
    if (v.hundido) { v.hundido = false; this.baja(); this.ui.titular('Al agua', 'Los coches no nadan.', 'mal'); return; }
    if (v.y < -50) { this.baja(); this.rescata(); return; }
    if (v.dos) { v.pinta(0); this.per.monta(v.enM, { ...v.dos, biela: v.biela, gira: v.giraM, pie: v.aire ? 1 : e.correr ? .6 : 0 }); this.per.ve(true); }
  }
  // ------------------------------------------------------------ cámara
  enfoca(dt, e) {
    const v = this.v, y = this.donde(), toca = Math.abs(e.mx) + Math.abs(e.my) > 1e-4; this.giraCam = vuelta(this.giraCam + e.mx); this.cabeceo = clamp(this.cabeceo - e.my, -1.15, .75); this.quieta = toca ? 0 : (this.quieta || 0) + dt;
    if (this.ent.una('camara')) this.modo = ((this.modo || 0) + 1) % 3; if (this.ent.rueda) { this.lejosCam = clamp(this.lejosCam + this.ent.rueda * .4, 2, 7.5); this.ent.rueda = 0; }
    if (v?.vuela) { if (this.quieta > .7 && (this.directo || (v.apoya && v.v > 1))) { this.giraCam += vuelta(v.g - this.giraCam) * (1 - Math.exp(-dt * 2.8)); this.cabeceo += ((v.apoya ? 0 : v.cab * .7) - .1 - this.cabeceo) * (1 - Math.exp(-dt * 2)); } }
    else if (v && this.quieta > (Q.tactil ? .5 : 1.1) && Math.abs(v.v) > 2) { const g = v.v < -2 ? v.g + Math.PI : v.g; this.giraCam += vuelta(g - this.giraCam) * (1 - Math.exp(-dt * 2.6)); this.cabeceo += (-.16 - v.cab * -.5 - this.cabeceo) * (1 - Math.exp(-dt * 1.6)); }
    const modo = [1, .72, 1.6][this.modo || 0], tela = this.yo.tela > .5, alto = v?.vuela ? 3.3 : !v && tela ? 2.7 : v ? (v.dos ? 1.35 : v.tipo === 'autobus' ? 2.6 : 1.35) : this.yo.nada ? 1.35 : 1.62, D = (!v && tela ? 8.5 * modo : v ? (v.vuela ? 12 : v.dos ? 3.7 : v.tipo === 'autobus' ? 12 : 5.9) * modo * (1 + clamp(Math.abs(v.v) / 90, 0, .28)) : this.lejosCam * modo), cg = Math.cos(this.giraCam), sg = Math.sin(this.giraCam), cp = Math.cos(this.cabeceo), sp = Math.sin(this.cabeceo);
    this.ojoY = lerp(this.ojoY ?? y.y, y.y, Math.abs((this.ojoY ?? 1e9) - y.y) > 3 ? 1 : 1 - Math.exp(-dt * 16)); const lado = v ? 0 : .34, o = { x: y.x - sg * lado, y: this.ojoY + alto, z: y.z + cg * lado }, d = { x: -cg * cp, y: -sp, z: -sg * cp }, L = v?.vuela && v.sobre > 30 ? D : this.mundo.rayo(o, d, D + .3) - .3; this.dCam = L < this.dCam ? Math.max(.3, L) : lerp(this.dCam, L, 1 - Math.exp(-dt * 5));
    this.sacude = Math.max(0, (this.sacude || 0) - dt * 2.4); const b = this.sacude * .05, c = this.cam; c.position.set(o.x + d.x * this.dCam + azar(-b, b), o.y + d.y * this.dCam + azar(-b, b), o.z + d.z * this.dCam + azar(-b, b)); c.rotation.set(this.cabeceo, -(this.giraCam + Math.PI / 2), 0, 'YXZ'); U.uSujeto.value.set(y.x, y.y + (v ? .9 : 1), y.z, v ? (v.dos ? 1.2 : v.vuela ? 5 : v.tipo === 'autobus' ? 2.6 : 1.7) : .8);
    const fov = (Q.movil ? 58 : 62) + (v ? clamp((Math.abs(v.v) - 8) * .42, 0, 15) : 0); if (Math.abs(c.fov - fov) > .05) { c.fov = lerp(c.fov, fov, 1 - Math.exp(-dt * 4)); c.updateProjectionMatrix(); }
  }
  enMarcas(t) {
    const E = this.enc, y = this.donde(); let k = 0; const pon = (p, r, col, f = 1, h = 1.5) => { const m = this.marcas[k++]; if (!m) return; m.visible = true; m.position.set(p[0], p[1] - .05, p[2]); m.scale.set(r, h, r); m.material.uniforms.c.value.set(col); m.material.uniforms.f.value = f; m.material.uniforms.t.value = t; };
    const vuelo = E.a?.p?.[5] === 'avion' && E.a.p[0] === 'puertas'; this.aros.forEach((r, i) => { const m = vuelo && E.a.ruta[E.a.k + i]; r.visible = !!m; if (!m) return; const q = E.a.ruta[E.a.k + i + 1], w = i ? E.a.ruta[E.a.k] : [y.x, y.y, y.z]; r.position.set(...m); r.rotation.set(0, 0, 0); r.lookAt(m[0] + (q ? q[0] - w[0] : m[0] - w[0]), m[1], m[2] + (q ? q[2] - w[2] : m[2] - w[2])); r.material.opacity = i ? .3 : .78 + .14 * Math.sin(t * 3); });
    if (E.a) { const a = E.a; if (a.meta && !vuelo) { pon(a.meta, a.radio ? Math.min(a.radio, 9) * .8 : 2.6, '#F2B632', 1, a.p[0] === 'aterriza' ? 60 : a.p[0] === 'puertas' && this.v && !this.v.dos ? 4 : 1.7); if (a.p[0] === 'puertas' && a.ruta[a.k + 1]) pon(a.ruta[a.k + 1], Math.min(a.radio, 9) * .8, '#F2B632', .35, 1.7); } }
    else for (const e of E.libres()) { const p = E.lugar(e.sitio).p; if (Math.hypot(p[0] - y.x, p[2] - y.z) < 170) pon(p, 1.5, e.historia ? '#E8694A' : '#7FD3A6'); }
    if (!E.a && this.p.va && k < 6) { const q = this.p.va; if (Math.hypot(q[0] - y.x, q[2] - y.z) < 200) pon([q[0], (this.mundo.altura(q[0], q[2]) || y.y), q[2]], 3, '#F2B632', .8, 6); }
    for (; k < this.marcas.length; k++) this.marcas[k].visible = false;
  }
  // ------------------------------------------------------------ bucle
  bucle(t) {
    const ms = t - this.t0; this.t0 = t; const dt = clamp(ms / 1000, .001, .05), T = t / 1000, jugando = this.estado === 'jugando', portada = this.estado === 'portada', son = this.son; if (document.hidden) return;
    const e = this.ent.lee(dt); if (jugando || portada) this.avanza(dt, e, T, jugando); else if (this.ent.una('pausa')) { if (this.estado === 'mapa') this.ui.cierraMapa(); else if (this.estado !== 'carga') this.juega(); }
    if (this.estado !== 'mapa') { this.motor.pinta(); this.motor.vigila(ms); } const n = this.motor.noche || 0; son.bucle('ambiente_dia', (1 - n) * .30 * (jugando || portada ? 1 : .4)); son.bucle('ambiente_noche', n * .32 * (jugando || portada ? 1 : .4));
    if (this.ver) document.title = `${Math.round(1000 / (this.motor.media || 16))} fps, ${this.motor.r.info.render.calls} dibujos, ${(this.motor.r.info.render.triangles / 1e6).toFixed(2)} Mtri, ${this.mundo.faltan} faltan`;
  }
  avanza(dt, e, T, jugando) {
    const m = this.motor, cam = this.cam; if (jugando) { if (this.ent.una('pausa')) { this.para('pausa'); this.ui.pausa(); return; } if (this.ent.una('mapa')) { this.ui.abreMapa(); return; } if (this.ent.una('ayuda')) { this.para('pausa'); this.ui.controles(() => this.ui.pausa()); return; } if (this.ent.una('hora')) m.hora = (m.hora + 1) % 24; }
    m.actualiza(dt); this.llueve(dt); this.solidos = [...this.trafico.l, ...this.vehiculos.filter(v => v !== this.v)]; const y = jugando ? this.donde() : cam.position;
    if (jugando) {
      if (this.ent.una('usar')) { if (this.ui.salta()) { /* pasa la frase */ } else if (this.cosa) { const f = this.cosa.f; this.cosa = null; f(); } else if (this.v?.vuela && !this.v.apoya) { if (this.v.sobre > 25) this.salta(); else this.ui.titular('Muy bajo para saltar', ''); } else if (this.v && Math.abs(this.v.v) < 7) this.baja(); }
      if (this.estado !== 'jugando') return; if (this.v) this.conduce(dt, e); if (!this.v) this.anda(dt, e); this.enfoca(dt, e);
    } else this.vuela(dt);
    cam.getWorldDirection(this.mira); this.mundo.actualiza(cam.position, this.mira);
    const mv = this.v, est = this.est ||= []; est.length = 0; if (jugando) est.push({ x: y.x, y: y.y, z: y.z, r: mv ? mv.ancho / 2 : .35 }); if (mv && !mv.dos) for (const s of [-1, 1]) est.push({ x: mv.x + Math.cos(mv.g) * s * mv.largo * .36, y: mv.y, z: mv.z + Math.sin(mv.g) * s * mv.largo * .36, r: mv.ancho / 2 });
    for (const v of this.vehiculos) if (v !== mv && v.d < 90) est.push({ x: v.x, y: v.y, z: v.z, r: v.ancho / 2 + .2 }); for (const o of this.vecinos.l) if (o.d < 70) est.push({ x: o.x, y: o.y, z: o.z, r: .2 });
    this.trafico.actualiza(dt, y, this.mira, est, Q.coches); for (const c of this.trafico.l) if (c.pita && Math.random() < dt * .4 && c.d < 45) this.son.toca('claxon', .35 * (1 - c.d / 60), azar(.9, 1.1));
    const viene = this.viene ||= []; viene.length = 0; for (const c of this.trafico.l) if (c.d < 60 && c.v > 1.6) viene.push(c); if (mv && Math.abs(mv.v) > 1.6) viene.push(mv); this.vecinos.actualiza(dt, y, this.mira, viene, jugando && !mv ? this.yo : null, Q.gente * (m.hora > 23 || m.hora < 6.5 ? .35 : 1));
    this.trafico.pinta(cam.position, this.mira); this.trafico.semaforos(cam.position);
    for (let i = this.vehiculos.length - 1; i >= 0; i--) { const v = this.vehiculos[i]; v.d = Math.hypot(v.x - cam.position.x, v.z - cam.position.z);
      if (v.vuela) { v.d = Math.hypot(v.d, v.y - cam.position.y); if (v !== mv) { v.suelta(dt); if (v.roto) { this.estrella(v); continue; } if (!v.cae) v.vueltas = Math.max(0, v.vueltas - dt * .3); } if (v.d < 1800) v.pinta(v.d); else if (v.velo) v.velo.visible = false; if (v !== mv && v.d > 1200 && !v.cae && v !== this.enc.a?.v && !HANGAR.some(([k]) => { const p = this.sitios.lugares[k].p; return Math.hypot(p[0] - v.x, p[2] - v.z) < 16; })) { v.quita(); this.vehiculos.splice(i, 1); } continue; }
      if (v !== mv && !v.puesta && v.d < 150) { v.va = 0; const g = this.mundo.suelo(v.x, v.z, v.y + .4, .6); if (g) { v.y = g.y + .02; v.mueve(.016, {}, []); v.x -= v.vx * .016; v.z -= v.vz * .016; if (++v.n > 40 || !(v.n ??= 1)) v.puesta = true; } } if (v.d < 260 && !(v === mv && v.dos)) v.pinta(v.d); if (v !== mv && v.d > 420 && this.vehiculos.length > 14 && v !== this.enc.a?.v) this.vehiculos.splice(i, 1); }
    if ((this.nRonda = (this.nRonda || 0) + 1) % 400 === 0) this.hangares(false); this.ronda.actualiza(dt, cam.position); this.mundo.mueve(); this.enMarcas(T); this.azulejos(T);
    const f = this.faro, nc = mv && !mv.vuela && (!mv.dos || mv.dos.motor) ? clamp((m.noche || 0) * 1.4 + this.moja * .3, 0, 1) : 0; f.intensity = nc * 420; if (nc) { const c = Math.cos(mv.g), s = Math.sin(mv.g); f.position.set(mv.x + c * (mv.largo / 2 + .1), mv.y + .8, mv.z + s * (mv.largo / 2 + .1)); f.target.position.set(mv.x + c * 16, mv.y - .4, mv.z + s * 16); f.target.updateMatrixWorld(); }
    if (jugando) { if ((this.nBusca = (this.nBusca || 0) + 1) % 8 === 0) this.busca(); if (this.nBusca % 40 === 0) this.calle = this.queCalle(y.x, y.z); if (this.nBusca % 1200 === 0) this.guarda(); this.enc.actualiza(dt); this.siguePor(dt); this.ui.actualiza(dt, cam); }
  }
  // ------------------------------------------------------------ vuelo de la portada
  vuela(dt) {
    const V = this.vuelo, a = VUELOS[V.k]; V.t += dt / a[2]; if (V.t > 1) { V.t = 0; V.k = (V.k + 1) % VUELOS.length; } const b = VUELOS[V.k], k = V.t, p = b[0], q = b[1], c = this.cam; if (b[3] !== undefined && this.horaV !== V.k) { this.horaV = V.k; this.motor.hora = b[3]; }
    c.position.set(lerp(p[0], q[0], k), lerp(p[1], q[1], k), lerp(p[2], q[2], k)); c.rotation.set(lerp(p[4], q[4], k) * GRADO, -(lerp(p[3], q[3], k) + 90) * GRADO, 0, 'YXZ'); if (c.fov !== 50) { c.fov = 50; c.updateProjectionMatrix(); }
  }
}
// de, a (x, y, z, giro, cabeceo), segundos, hora
const VUELOS = [
  [[60, 176, 700, -58, -12], [150, 168, 560, -50, -11], 26, 19.6],
  [[545, 66.4, 1000, 60, 2], [557, 66.2, 988, 70, 3], 22, 19.9],
  [[-540, 128, 1160, -40, -14], [-440, 122, 1060, -34, -12], 24, 10.2],
  [[1050, 150, -1300, 128, -13], [930, 142, -1180, 122, -11], 26, 20.6],
];
