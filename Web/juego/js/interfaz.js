// Portada, menús, mapa y todo lo que se lee encima del juego. El texto va en la página; las imágenes, en el lienzo.
import { Q, nivel, imagen, clamp, lerp } from './base.js';
import { ENCARGOS, tiempo } from './encargos.js';
import { EMISORAS } from './sonido.js';
const $ = (s, e = document) => e.querySelector(s), nodo = (h, p = document.body) => { const t = document.createElement('template'); t.innerHTML = h.trim(); const n = t.content.firstChild; p.append(n); return n; };
const COLOR = { yo: '#F2B632', historia: '#E8694A', suelto: '#7FD3A6', meta: '#F2B632', azulejo: '#6FA8FF', metro: '#fff' };

export class Interfaz {
  constructor(j) {
    this.j = j; this.ui = nodo('<div id="ui" hidden></div>');
    this.enc = nodo('<section class="encargo" hidden><h2></h2><p></p><b></b></section>', this.ui); this.arriba = nodo('<div class="arriba"><time></time><strong></strong></div>', this.ui);
    this.mini = nodo('<div class="mini"><canvas width="440" height="300"></canvas><div class="aguante"><i></i></div><div class="placa"></div></div>', this.ui); this.cx = $('canvas', this.mini).getContext('2d');
    this.vel = nodo('<div class="vel" hidden><b>0</b><span>km/h</span><em></em></div>', this.ui); this.pide = nodo('<div class="pide" hidden></div>', this.ui); this.sub = nodo('<div class="sub" hidden><b></b><span></span></div>', this.ui); this.tit = nodo('<div class="titular" aria-live="polite"><h2></h2><p></p></div>', this.ui); this.dic = nodo('<div class="globos"></div>', this.ui);
    this.velo = nodo('<div class="velo"></div>'); this.menu = nodo('<main class="menu" hidden></main>'); this.map = nodo('<div class="mapa" hidden><canvas></canvas><div class="barra"><b>Mapa del barrio</b><span></span><button data-b="quita">Quitar destino</button><button data-b="cierra">Cerrar</button></div></div>'); this.mc = $('canvas', this.map); this.mapaListo();
  }
  // ---------------------------------------------------------- portada y menús
  cargando(f, t) {
    if (!this.car) this.car = nodo('<div class="carga"><img src="../img/rotulo.webp" alt="Latina Sur" width="750" height="320"><div class="hilo"><i></i></div><p></p></div>');
    $('i', this.car).style.width = `${Math.round(f * 100)}%`; if (t) $('p', this.car).textContent = t; if (f >= 1) { this.car.classList.add('fuera'); setTimeout(() => this.car.remove(), 900); }
  }
  pinta(titulo, filas, pie = '', clase = '') {
    this.menu.hidden = false; this.menu.className = 'menu ' + clase; this.menu.innerHTML = `${titulo}<nav>${filas.map((f, i) => f.html || `<button data-i="${i}" ${f.no ? 'disabled' : ''}><b>${f.t}</b>${f.s ? `<small>${f.s}</small>` : ''}</button>`).join('')}</nav>${pie ? `<footer>${pie}</footer>` : ''}`;
    this.menu.onclick = e => { const b = e.target.closest('button[data-i]'); if (b) { this.j.son.toca('elige', .6); filas[+b.dataset.i].f(); } }; $('button:not([disabled])', this.menu)?.focus({ preventScroll: true }); this.filas = filas;
  }
  cierra() { this.menu.hidden = true; this.menu.innerHTML = ''; }
  portada() {
    const p = this.j.p, hay = p.empezada; this.ui.hidden = true; document.body.classList.add('en-portada');
    this.pinta('<img class="logo" src="../img/rotulo.webp" alt="Latina Sur. Las Águilas, Aluche, Madrid" width="750" height="320">', [
      ...(hay ? [{ t: 'Continuar', s: `${p.dinero.toFixed(0)} € · ${p.azulejos.length} de 12 azulejos`, f: () => this.j.juega() }] : []),
      { t: hay ? 'Nueva partida' : 'Jugar', s: hay ? 'Borra la que tienes en este navegador' : '', f: () => hay ? this.seguro('¿Empezar de cero?', 'Se borra la partida guardada en este navegador.', () => this.j.nueva(), () => this.portada()) : this.j.nueva() },
      { t: 'Ajustes', f: () => this.ajustes(() => this.portada()) }, { t: 'Controles', f: () => this.controles(() => this.portada()) }, { t: 'Datos y créditos', f: () => this.creditos(() => this.portada()) }],
    'Versión ligera para el navegador. La de Windows lleva también el combate, la policía y el final de la historia. <a href="../">Más sobre el juego</a>', 'portada');
  }
  seguro(t, s, si, no) { this.pinta(`<h1>${t}</h1><p>${s}</p>`, [{ t: 'Sí, empezar de cero', f: si }, { t: 'No, volver', f: no }]); }
  pausa() {
    const j = this.j, E = j.enc, p = j.p;
    this.pinta('<h1>Pausa</h1>', [{ t: 'Seguir', f: () => j.juega() }, { t: 'Mapa', f: () => { this.cierra(); this.abreMapa(); } }, { t: 'Encargos', s: `${ENCARGOS.filter(e => p.hechos.includes(e.id)).length} de ${ENCARGOS.length} hechos`, f: () => this.encargos() }, { t: 'Cambiar de protagonista', s: ['Nuria', 'Chispa', 'Anselmo'][p.quien], no: !!E.a, f: () => this.gente() },
      ...(E.a ? [{ t: 'Dejar el encargo', s: E.a.e.t, f: () => { E.pierde('Lo has dejado.'); j.juega(); } }] : []), { t: 'Ajustes', f: () => this.ajustes(() => this.pausa()) }, { t: 'Controles', f: () => this.controles(() => this.pausa()) }, { t: 'Salir a la portada', f: () => { j.guarda(); j.portada(); } }]);
  }
  encargos() {
    const j = this.j, p = j.p, L = j.sitios.lugares, y = j.donde();
    this.pinta('<h1>Encargos</h1><p>Elige uno para que el GPS te lleve.</p>', [...ENCARGOS.map(e => { const ab = !e.antes || p.hechos.includes(e.antes), h = p.hechos.includes(e.id), l = L[e.sitio].p; return { t: e.t, s: h && e.historia ? 'Cumplido' : !ab ? 'Antes hay que cumplir el anterior' : `${e.que}${p.marcas[e.id] ? ` Tu marca: ${tiempo(p.marcas[e.id])}.` : ''} A ${Math.round(Math.hypot(l[0] - y.x, l[2] - y.z))} m.`, no: !ab || (h && e.historia), f: () => { j.destino(l); j.juega(); } }; }), { t: 'Volver', f: () => this.pausa() }], '', 'larga');
  }
  gente() { const j = this.j; this.pinta('<h1>¿Con quién sigues?</h1>', [['Nuria Galán', 'Mecánica. Del taller de su padre.'], ['Rubén Ortuño, «Chispa»', 'Electricista. No se baja de la bici.'], ['Anselmo Viñuela', 'Mecánico de aviones, jubilado a ratos.']].map(([t, s], i) => ({ t, s, f: () => { j.encarna(i); j.juega(); } }))); }
  ajustes(vuelve) {
    const j = this.j, fila = (t, l, v, f) => ({ html: `<fieldset><legend>${t}</legend>${l.map(([k, n]) => `<button data-k="${k}" data-f="${f}" aria-pressed="${String(k) === String(v)}">${n}</button>`).join('')}</fieldset>` });
    this.pinta('<h1>Ajustes</h1>', [fila('Gráficos', [['bajo', 'Bajo'], ['medio', 'Medio'], ['alto', 'Alto']], nivel, 'calidad'), fila('Sonido', [[0, 'Quitado'], [.35, 'Bajo'], [.8, 'Medio'], [1.2, 'Alto']], j.son.volumen, 'vol'), fila('Cámara', [[.6, 'Lenta'], [1, 'Normal'], [1.5, 'Rápida']], j.ent.sens, 'sens'), { t: 'Volver', f: vuelve }], 'Cambiar los gráficos vuelve a cargar la página. Tu partida se guarda antes.');
    this.menu.addEventListener('click', e => { const b = e.target.closest('button[data-f]'); if (!b) return; const { k, f } = b.dataset; for (const o of b.parentNode.querySelectorAll('button')) o.setAttribute('aria-pressed', o === b); if (f === 'vol') j.son.sube(+k); if (f === 'sens') { j.ent.sens = +k; localStorage.setItem('ls_sens', k); } if (f === 'calidad' && k !== nivel) { localStorage.setItem('ls_calidad', k); j.guarda(); const u = new URL(location.href); u.searchParams.delete('calidad'); location.href = u; } });
  }
  controles(vuelve) {
    const l = Q.tactil ? [['Mitad izquierda', 'Moverse o girar el volante'], ['Mitad derecha', 'Mirar alrededor'], ['Correr · Saltar', 'A pie'], ['Usar', 'Subir a un coche, hablar, empezar un encargo'], ['Gas · Freno · Mano', 'Conduciendo'], ['En avioneta', 'Gas para despegar, el palo hacia dónde ir, y Usar para saltar en paracaídas']] : [['W A S D', 'Moverse y conducir'], ['Ratón', 'Mirar'], ['Mayús', 'Correr'], ['Espacio', 'Saltar o freno de mano'], ['En avioneta', 'W y S, el gas. El ratón o las flechas señalan hacia dónde ir. E, saltar en paracaídas'], ['E', 'Subir a un coche o una bici, hablar, entrar en el metro, empezar un encargo'], ['F', 'Claxon'], ['R', 'Radio'], ['C', 'Cambiar la cámara'], ['T', 'Adelantar la hora'], ['M', 'Mapa y GPS'], ['Esc', 'Pausa'], ['Mando', 'También vale: gatillos para el gas y el freno, triángulo o Y para usar']];
    this.pinta(`<h1>Controles</h1><dl>${l.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join('')}</dl>`, [{ t: 'Volver', f: vuelve }]);
  }
  creditos(vuelve) {
    this.pinta(`<h1>Datos y créditos</h1><div class="texto"><p>El barrio sale de datos públicos: calles, edificios, árboles y relieve están donde están de verdad. Las tiendas, los nombres, los personajes y la historia son inventados.</p>
      <p>Edificios, calles, arbolado y mobiliario: Ayuntamiento de Madrid. Terreno y ortofoto: Instituto Geográfico Nacional, PNOA, CC BY 4.0 scne.es. Alturas y años de los edificios: Dirección General del Catastro. Carriles, sentidos, pasos y semáforos: © colaboradores de <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>, licencia ODbL.</p>
      <p>Motor 3D: three.js, licencia MIT. Personas: MakeHuman y MPFB, CC0. Texturas: Poly Haven, CC0. Letra: Barlow Condensed, licencia OFL. Música y sonidos: compuestos para el juego.</p></div>`, [{ t: 'Volver', f: vuelve }]);
  }
  tienda(nombre, cosas, compra) { const j = this.j; this.pinta(`<h1>${nombre}</h1><p>Llevas ${j.p.dinero.toFixed(2).replace('.', ',')} €.</p>`, [...cosas.map(c => ({ t: c[0], s: `${c[1].toFixed(2).replace('.', ',')} €${c[2] ? ' · ' + c[2] : ''}`, no: j.p.dinero < c[1], f: () => { compra(c); } })), { t: 'Salir', f: () => j.juega() }]); }
  // ---------------------------------------------------------- avisos
  titular(t, s, clase = '') { const e = this.tit; $('h2', e).textContent = t; $('p', e).textContent = s; e.className = 'titular ya ' + clase; clearTimeout(this.tt); this.tt = setTimeout(() => e.classList.remove('ya'), 4200); }
  habla(l, fin) { this.cola = { l, i: 0, t: 0, fin }; this.diceUno(); }
  diceUno() { const c = this.cola, [q, x] = c.l[c.i]; this.sub.hidden = false; $('b', this.sub).textContent = q; $('span', this.sub).textContent = x; c.t = 1.5 + x.length * .052; }
  salta() { if (this.cola && this.cola.t > .1) { this.cola.t = 0; return true; } return false; }
  calla() { this.cola = null; this.sub.hidden = true; }
  fundido(f) { this.velo.classList.add('ya'); setTimeout(() => { f(); setTimeout(() => this.velo.classList.remove('ya'), 350); }, 420); }
  // ---------------------------------------------------------- mapa
  async mapaListo() { try { this.im = await imagen(Q.movil ? 'mapa_chico.webp' : 'mapa.webp'); } catch { /* sin mapa se juega igual */ } }
  puntos() {
    const j = this.j, L = j.sitios.lugares, r = [], E = j.enc;
    if (!E.a) for (const e of E.libres()) r.push([L[e.sitio].p, e.historia ? COLOR.historia : COLOR.suelto, e.historia ? '!' : '', e.t]);
    if (E.a?.meta) r.push([E.a.meta, COLOR.meta, '', '']); if (E.a?.presa) r.push([[E.a.presa.x, 0, E.a.presa.z], COLOR.historia, '', 'Ledesma']); if (j.p.va) r.push([j.p.va, COLOR.meta, '', 'Destino']);
    for (const k in L) if (k.startsWith('metro_')) r.push([L[k].p, COLOR.metro, 'M', L[k].nombre]);
    return [...j.vehiculos.filter(v => v !== j.v).map(v => [[v.x, 0, v.z], '#cfd8dc', '', '']), ...r];
  }
  dibuja(c, w, h, x, z, esc, gira, grande) {
    const [mx, mz, lado] = this.j.sitios.mapa; c.save(); c.fillStyle = '#26323a'; c.fillRect(0, 0, w, h); c.translate(w / 2, h * (grande ? .5 : .64)); c.rotate(gira); c.scale(esc, esc); c.translate(-x, -z);
    if (this.im) c.drawImage(this.im, mx, mz, lado, lado);
    const g = this.j.camino; if (g) { c.beginPath(); for (let i = g.i || 0; i < g.pts.length; i += 3) c.lineTo(g.pts[i], g.pts[i + 2]); c.lineWidth = (grande ? 6 : 7) / esc; c.lineJoin = c.lineCap = 'round'; c.strokeStyle = 'rgba(20,32,43,.55)'; c.stroke(); c.lineWidth = (grande ? 3.5 : 4.5) / esc; c.strokeStyle = COLOR.yo; c.stroke(); }
    c.restore(); const cg = Math.cos(gira), sg = Math.sin(gira), oy = h * (grande ? .5 : .64), nombres = [];
    for (const [p, col, l, n] of this.puntos()) {
      let a = (p[0] - x) * esc, b = (p[2] - z) * esc, X = a * cg - b * sg, Y = a * sg + b * cg; const m = 13; if (!grande) { const fuera = X < -w / 2 + m || X > w / 2 - m || Y < -oy + m || Y > h - oy - m; if (fuera && (l === 'M' || col === COLOR.suelto || col === '#cfd8dc')) continue; X = clamp(X, -w / 2 + m, w / 2 - m); Y = clamp(Y, -oy + m, h - oy - m); }
      X += w / 2; Y += oy; const R = l ? 11 : 8; c.beginPath(); if (l === 'M') { c.moveTo(X, Y - 12); c.lineTo(X + 15, Y); c.lineTo(X, Y + 12); c.lineTo(X - 15, Y); c.closePath(); } else c.arc(X, Y, R, 0, 7); c.fillStyle = l === 'M' ? '#17457A' : col; c.fill(); c.lineWidth = 2.5; c.strokeStyle = '#14202B'; c.stroke();
      if (l) { c.fillStyle = l === 'M' ? '#fff' : '#14202B'; c.font = '700 15px "Barlow Condensed"'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(l, X, Y + 1); }
      if (grande && n) nombres.push([n, X, Y]);
    }
    // los nombres, encima de todos los puntos y sin pisarse
    c.font = '600 17px "Barlow Condensed"'; c.textAlign = 'left'; c.textBaseline = 'middle'; c.lineWidth = 4; c.strokeStyle = 'rgba(20,32,43,.85)'; c.fillStyle = '#F3E9DC'; nombres.sort((a, b) => a[2] - b[2]); const puestos = [];
    for (const [n, X, Y0] of nombres) { let Y = Y0; const an = c.measureText(n).width; for (const q of puestos) if (Math.abs(q[1] - Y) < 18 && X < q[0] + q[2] && q[0] < X + an) Y = q[1] + 18; puestos.push([X, Y, an]); c.strokeText(n, X + 18, Y); c.fillText(n, X + 18, Y); }
    const y = this.j.donde(), a = (y.x - x) * esc, b = (y.z - z) * esc, X = a * cg - b * sg + w / 2, Y = a * sg + b * cg + oy; c.save(); c.translate(X, Y); c.rotate(y.g + Math.PI / 2 + gira); c.beginPath(); c.moveTo(0, -13); c.lineTo(9, 10); c.lineTo(0, 5); c.lineTo(-9, 10); c.closePath(); c.fillStyle = '#fff'; c.fill(); c.lineWidth = 3; c.strokeStyle = '#14202B'; c.stroke(); c.restore();
  }
  abreMapa() {
    const j = this.j, y = j.donde(); this.map.hidden = false; j.para('mapa'); const m = this.vista = { x: y.x, z: y.z, e: Q.movil ? .35 : .5 }, c = this.mc, D = Math.min(2, devicePixelRatio); let dedos = new Map(), mueve = 0, sep = 0;
    const ve = () => { c.width = innerWidth * D; c.height = innerHeight * D; this.dibuja(c.getContext('2d'), c.width, c.height, m.x, m.z, m.e * D, 0, true); }; this.repinta = ve; ve(); $('span', this.map).textContent = Q.tactil ? 'Toca para poner el GPS' : 'Arrastra, usa la rueda y haz clic para poner el GPS';
    c.onwheel = e => { const k = Math.exp(-e.deltaY * .0012), a = (e.clientX - innerWidth / 2) / m.e, b = (e.clientY - innerHeight / 2) / m.e; m.e = clamp(m.e * k, .12, 3); m.x += a - (e.clientX - innerWidth / 2) / m.e; m.z += b - (e.clientY - innerHeight / 2) / m.e; ve(); };
    c.onpointerdown = e => { dedos.set(e.pointerId, [e.clientX, e.clientY]); mueve = 0; sep = 0; c.setPointerCapture(e.pointerId); };
    c.onpointermove = e => { const d = dedos.get(e.pointerId); if (!d) return; const dx = e.clientX - d[0], dy = e.clientY - d[1]; dedos.set(e.pointerId, [e.clientX, e.clientY]); if (dedos.size > 1) { const [p, q] = [...dedos.values()], s = Math.hypot(p[0] - q[0], p[1] - q[1]); if (sep) m.e = clamp(m.e * s / sep, .12, 3); sep = s; mueve = 99; } else { mueve += Math.abs(dx) + Math.abs(dy); m.x -= dx / m.e; m.z -= dy / m.e; } ve(); };
    c.onpointerup = e => { dedos.delete(e.pointerId); if (mueve < 6) { j.destino([m.x + (e.clientX - innerWidth / 2) / m.e, 0, m.z + (e.clientY - innerHeight / 2) / m.e]); ve(); } };
    $('.barra', this.map).onclick = e => { const b = e.target.dataset.b; if (b === 'cierra') this.cierraMapa(); if (b === 'quita') { j.destino(null); ve(); } };
  }
  cierraMapa() { this.map.hidden = true; this.j.juega(); }
  // ---------------------------------------------------------- cada imagen
  actualiza(dt, cam) {
    const j = this.j, p = j.p, v = j.v, y = j.donde(), c = this.cola; this.n = (this.n || 0) + 1;
    if (c && (c.t -= dt) <= 0) { if (++c.i < c.l.length) this.diceUno(); else { const f = c.fin; this.calla(); f?.(); } }
    if (this.n % (Q.movil ? 3 : 2) === 0) { const e = v?.vuela ? lerp(1.3, .22, clamp(v.sobre / 60, 0, 1)) : v && !v.dos ? lerp(1.5, .85, clamp(Math.abs(v.v) / 30, 0, 1)) : 1.7; this.zoom = lerp(this.zoom || e, e, .08); this.dibuja(this.cx, 440, 300, y.x, y.z, this.zoom, -y.g - Math.PI / 2 + (v ? 0 : y.g - j.giraCam), false); }
    if (this.n % 12 === 0) {
      const h = j.motor.hora; $('time', this.arriba).textContent = `${Math.floor(h)}:${String(Math.floor(h % 1 * 60)).padStart(2, '0')}`; $('strong', this.arriba).textContent = `${p.dinero.toFixed(2).replace('.', ',')} €`; $('.placa', this.mini).textContent = j.calle || 'Las Águilas · Aluche';
      const l = j.enc.letrero(); this.enc.hidden = !l; if (l) { $('h2', this.enc).textContent = l.t; $('p', this.enc).textContent = l.que; $('b', this.enc).textContent = [l.x, l.reloj].filter(Boolean).join(' · '); this.enc.classList.toggle('apura', !!l.apura); }
      const q = j.cosa; this.pide.hidden = !q || !!c; if (q) this.pide.innerHTML = `${Q.tactil ? '' : `<kbd>${j.ent.mando ? 'Y' : 'E'}</kbd>`}${q.t}`; document.body.classList.toggle('conduce', !!v); document.body.classList.toggle('puede', !!q || !!v); $('i', this.mini).style.width = `${j.aguante * 100}%`; $('.aguante', this.mini).classList.toggle('lleno', j.aguante > .99);
    }
    this.vel.hidden = !v; if (v && this.n % 4 === 0) { $('b', this.vel).textContent = Math.round(Math.abs(v.v) * 3.6); $('em', this.vel).textContent = v.vuela ? `${Math.round(v.sobre)} m · gas ${Math.round(v.gas * 100)} %${v.pierde ? ' · ¡en pérdida!' : v.sobre > 25 && !Q.tactil ? ' · E, saltar' : ''}` : v.dos ? '' : j.son.radio < 0 ? (Q.tactil ? '' : 'R · radio') : EMISORAS[j.son.radio][1]; }
    // lo que dicen los vecinos, encima de su cabeza
    const G = this.dic; let k = 0; for (const o of j.vecinos.l) { if (!o.dice) continue; o.dura -= dt; if (o.dura <= 0) { o.dice = null; continue; } const q = j.tmp.set(o.x, o.y + 1.98, o.z).project(cam); if (q.z > 1 || o.d > 22) continue; const e = G.children[k] || nodo('<p></p>', G); k++; e.hidden = false; if (e.textContent !== o.dice) e.textContent = o.dice; e.style.transform = `translate(-50%,-100%) translate(${(q.x * .5 + .5) * innerWidth}px,${(-q.y * .5 + .5) * innerHeight}px)`; }
    for (; k < G.children.length; k++) G.children[k].hidden = true;
  }
}
