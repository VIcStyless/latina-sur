// La historia y los trabajos sueltos. Cada encargo es una lista de pasos.
const H = (...l) => ['habla', l];
export const ENCARGOS = [
  { id: 'taller', t: 'El taller', que: 'La furgoneta de Loli, la frutera, no pasa de segunda. Sin furgoneta no hay fruta.', quien: 0, sitio: 'taller', paga: 120, historia: true, pasos: [
    H(['Loli', 'Nuria, hija, que se me ha muerto la furgoneta en la puerta del mercado. Y mañana tengo que ir a por género.'], ['Nuria', '¿Muerta, muerta? ¿O muerta de las tuyas?'], ['Loli', 'Hace un ruido como de cafetera. Ven, anda, y te guardo unos melocotones.']),
    ['ve', 'Ve al Mercado de Las Águilas', 'mercado', 6],
    H(['Loli', 'Ahí la tienes. Ayer vino otra vez el de la Cornisa a decirme que venda el puesto, que esto lo van a tirar.'], ['Nuria', '¿Y tú qué le dijiste?'], ['Loli', 'Que las sandías a uno veinte. Pero esta mañana la furgoneta tenía azúcar en el depósito.']),
    ['monta', 'Súbete a la furgoneta de Loli', 'mercado_carga', 'furgoneta', 0], ['puertas', 'Lleva la furgoneta al taller sin destrozarla', 'al_taller', 9, 330],
    H(['Nuria', 'Azúcar, sí. Y un cable cortado con alicates. Esto no es una avería, Loli: es una visita.'], ['Loli', 'Pues que vuelvan, que tengo la fruta madura y muy buena puntería.'])] },
  { id: 'luz', t: 'Sin luz en el mercado', que: 'Alguien ha dejado a oscuras el mercado. Chispa sabe qué cuadros mirar, y en bici llega antes que nadie.', quien: 1, sitio: 'pumptrack', antes: 'taller', paga: 150, historia: true, pasos: [
    H(['Nuria', 'Chispa, se ha ido la luz en el mercado y solo en el mercado. A Loli se le está descongelando hasta el genio.'], ['Chispa', 'Eso son los cuadros de la calle. Tres. Si voy en bici, en cinco minutos están.']),
    ['monta', 'Coge una bici', 'pumptrack', 'bici', 1], ['ve', 'Ve al primer cuadro', 'cuadro1', 5, 270], ['espera', 'Rearma el cuadro: quédate a su lado', 'cuadro1', 6, 4], ['ve', 'Ve al segundo cuadro', 'cuadro2', 5, 220], ['espera', 'Rearma el cuadro: quédate a su lado', 'cuadro2', 6, 4], ['ve', 'Ve al tercer cuadro', 'cuadro3', 5, 200], ['espera', 'Rearma el último cuadro', 'cuadro3', 6, 5],
    H(['Chispa', 'Ya hay luz. Y alguien se ha dejado una tarjeta: «Grupo Cornisa. Pensamos en tu barrio».'], ['Nuria', 'Pues sí que piensan, sí.'])] },
  { id: 'aceite', t: 'Aceite de motor', que: 'El coche de Ledesma, el hombre de la Cornisa, sale todas las tardes hacia el mismo sitio. A ver cuál.', quien: 0, sitio: 'plaza', antes: 'luz', paga: 200, historia: true, pasos: [
    H(['Chispa', 'Ese es Ledesma. Coche oscuro, gafas oscuras y negocios oscuros.'], ['Nuria', 'Le cambié el aceite el mes pasado. Siempre trae barro rojo en los bajos, y en Aluche no hay barro rojo.'], ['Chispa', 'Pues síguelo. Pero sin pegarte, que tú conduces como si fueras a apagar un fuego.']),
    ['monta', 'Súbete a tu coche', 'plaza_coche', 'utilitario', 8], ['sigue', 'Sigue a Ledesma sin que te vea y sin perderlo', 'aerodromo_calle'],
    H(['Nuria', 'Cuatro Vientos. Descarga cajas junto a las avionetas y no son bocadillos.'], ['Nuria', 'Esto es para Anselmo. Se conoce el aeródromo mejor que su casa.'])] },
  { id: 'mercancia', t: 'La mercancía', que: 'La Cornisa mueve cajas por el aeródromo. Anselmo va a cruzarse en su camino a trescientos metros de altura.', quien: 2, sitio: 'aerodromo', antes: 'aceite', paga: 350, historia: true, pasos: [
    H(['Nuria', 'Anselmo, tiran la mercancía desde el aire y la recogen luego. Si llegamos antes, tenemos la prueba.'], ['Anselmo', 'Treinta años arreglando aviones para que otros se diviertan. Ya era hora.']),
    ['monta', 'Súbete a la Cierzo 2', 'aparcamiento1', 'cierzo', 0], ['puertas', 'Despega y sigue los aros', 'vuelo_mercancia', 45, 420, 'avion'], ['aterriza', 'Aterriza en Cuatro Vientos', 'pista', 420],
    ['ve', 'Baja y recoge la caja que ha caído junto a la pista', 'caja', 2.6, 0, 'pie'],
    H(['Anselmo', 'La tengo. Polvos de los que no son para la lavadora, y las facturas con el sello de la Cornisa.'], ['Nuria', 'No la abras más. Eso va entero a quien tiene que verlo.']),
    ['ve', 'Deja la caja en la biblioteca', 'biblioteca', 6],
    H(['Benito', 'Buenas. Las devoluciones, en ese carro.'], ['Anselmo', 'Esto no es una devolución, Benito. Es un préstamo, y hay que llamar a un juzgado.'], ['', 'El final de la historia, con la nave de la Cornisa, está en la versión de Windows.'])] },
  { id: 's_pan', t: 'Pan del día', que: 'Seis barras calientes, seis bares y poco tiempo.', sitio: 'mercado_carga', paga: 90, pasos: [['monta', 'Súbete a la furgoneta del pan', 'mercado_carga', 'furgoneta', 0], ['puertas', 'Reparte el pan', 'reparto', 9, 780]] },
  { id: 's_taxi', t: 'Turno de tarde', que: 'Cuatro carreras en taxi por el barrio.', sitio: 'taxi', paga: 110, pasos: [['monta', 'Coge el taxi', 'taxi', 'taxi', 0], ['puertas', 'Recoge y deja a los clientes', 'taxi', 9, 1900]] },
  { id: 's_bus', t: 'Refuerzo de línea', que: 'Falta quien conduzca el autobús, y tú tienes dos manos.', sitio: 'bus', paga: 130, pasos: [['monta', 'Súbete al autobús', 'bus', 'autobus', 0], ['puertas', 'Haz todas las paradas', 'bus', 11, 1200]] },
  { id: 's_circuito', t: 'La vuelta grande', que: 'De Aluche a Las Águilas y vuelta, contra el reloj.', sitio: 'circuito', paga: 160, marca: true, pasos: [['monta', 'Súbete a la berlina', 'circuito', 'berlina', 7], ['puertas', 'Pasa por todas las puertas', 'circuito', 10, 1080]] },
  { id: 's_lago', t: 'Vuelta al lago', que: 'Corriendo, que para eso está.', sitio: 'lago', paga: 30, marca: true, pasos: [['puertas', 'Rodea el lago a pie', 'lago', 5, 150, 'pie']] },
  { id: 's_pump', t: 'Vuelta al pumptrack', que: 'Una vuelta entera sin parar. Se guarda tu mejor marca.', sitio: 'pumptrack_salida', paga: 40, marca: true, pasos: [['monta', 'Coge una bici', 'pumptrack_salida', 'bici', 2], ['puertas', 'Da la vuelta al circuito', 'pumptrack', 3.4, 90, 'bici']] },
  { id: 's_aros', t: 'Aros de Cuatro Vientos', que: 'Un circuito de aeródromo de libro, con la Cierzo 2.', sitio: 'aerodromo_vuelos', paga: 180, marca: true, pasos: [['monta', 'Súbete a la Cierzo 2', 'aparcamiento1', 'cierzo', 0], ['puertas', 'Pasa por los aros', 'aros', 45, 300, 'avion'], ['aterriza', 'Aterriza', 'pista', 420]] },
  { id: 's_acrobacia', t: 'Alcotán sobre Aluche', que: 'Rápido, bajo y torcido. Solo con la Alcotán.', sitio: 'aerodromo_acro', antes: 's_aros', paga: 260, marca: true, pasos: [['monta', 'Súbete a la Alcotán', 'aparcamiento2', 'alcotan', 0], ['puertas', 'Pasa por los aros', 'acrobacia', 38, 240, 'avion'], ['aterriza', 'Aterriza', 'pista', 420]] },
  { id: 's_cruces', t: 'Bajada a las Cruces', que: 'De lo alto del parque al lago, en bici.', sitio: 'cruces_alto', paga: 50, marca: true, pasos: [['monta', 'Coge una bici', 'cruces_alto', 'bici', 0], ['puertas', 'Baja hasta el lago', 'cruces', 6, 120, 'bici']] },
];
export const tiempo = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

export class Encargos {
  constructor(j) { this.j = j; this.a = null; this.cerca = null; }
  libres() { const p = this.j.p; return ENCARGOS.filter(e => e.historia ? !p.hechos.includes(e.id) && (!e.antes || p.hechos.includes(e.antes)) : !e.antes || p.hechos.includes(e.antes)); }
  lugar(k) { return this.j.sitios.lugares[k]; }
  empieza(e) {
    this.a = { e, i: -1, t: 0, total: 0 }; this.cerca = null; if (e.quien !== undefined && this.j.p.quien !== e.quien) this.j.encarna(e.quien);
    this.j.ui.titular(e.t, e.que); this.j.son.toca('encargo', .8); this.sigue();
  }
  sigue() {
    const a = this.a, j = this.j; a.i++; a.k = 0; a.t = 0; a.seg = 0; const p = a.e.pasos[a.i];
    if (!p) { this.gana(); return; }
    a.p = p; a.limite = 0; j.gps(null);
    if (p[0] === 'habla') { j.ui.habla(p[1], () => { if (this.a === a) this.sigue(); }); return; }
    if (p[0] === 've') { a.limite = p[4] || 0; a.radio = p[3]; a.meta = this.lugar(p[2]).p; }
    if (p[0] === 'espera') { a.radio = p[3]; a.meta = this.lugar(p[2]).p; }
    if (p[0] === 'monta') { const l = this.lugar(p[2]); a.v = j.trae(p[3], l.p, l.giro, p[4]); a.meta = [a.v.x, a.v.y, a.v.z]; a.radio = 0; }
    if (p[0] === 'puertas') { a.ruta = j.sitios.rutas[p[2]]; a.radio = p[3]; a.limite = p[4]; a.meta = a.ruta[0]; if (p[5] !== 'pie' && !j.v) a.v ??= null; }
    if (p[0] === 'aterriza') { a.meta = this.lugar(p[2]).p; a.radio = 9; }
    if (p[0] === 'sigue') { a.presa = j.presa(this.lugar(p[2]).p); a.meta = null; a.lejos = a.cerca2 = 0; if (!a.presa) { this.gana(); return; } }
    if (a.meta) j.gps(a.meta);
  }
  gana() {
    const { e, total } = this.a, p = this.j.p; this.a = null; this.j.gps(null); if (!p.hechos.includes(e.id)) p.hechos.push(e.id); let extra = '';
    if (e.marca) { const v = p.marcas[e.id]; if (!v || total < v) { p.marcas[e.id] = total; extra = ` · ${tiempo(total)}${v ? ', tu mejor marca' : ''}`; } else extra = ` · ${tiempo(total)} (tu marca: ${tiempo(v)})`; }
    p.dinero += e.paga; this.j.ui.titular('Cumplido', `${e.t} · +${e.paga} €${extra}`, 'bien'); this.j.son.toca('cumplido', .9); this.j.guarda();
  }
  pierde(por) { if (!this.a) return; const e = this.a.e; this.j.quitaPresa(); this.a = null; this.j.gps(null); this.j.ui.calla(); this.j.ui.titular('Se ha torcido', por, 'mal'); this.j.son.toca('torcido', .8); this.ultimo = e; }
  actualiza(dt) {
    const j = this.j, a = this.a, y = j.donde();
    if (!a) {
      this.cerca = null; let m = 7; for (const e of this.libres()) { const l = this.lugar(e.sitio).p, d = Math.hypot(l[0] - y.x, l[2] - y.z); if (d < m && Math.abs(l[1] - y.y) < 6) { m = d; this.cerca = e; } }
      return;
    }
    const p = a.p; if (!p || p[0] === 'habla') return;
    a.t += dt; a.total += dt; if (a.limite && a.t > a.limite) { this.pierde('Se acabó el tiempo.'); return; }
    const d = a.meta ? Math.hypot(a.meta[0] - y.x, a.meta[2] - y.z) : 1e9;
    if (p[0] === 've') { if (d < a.radio && !(p[5] === 'pie' && j.v) && !(j.v?.vuela) && !j.yo.tela) { if (p[5] === 'pie') j.son.toca('caja', .7); this.sigue(); } }
    else if (p[0] === 'aterriza') { if (a.v && !j.vehiculos.includes(a.v)) this.pierde('Te has quedado sin avioneta.'); else if (j.v?.vuela && j.v.apoya && j.v.v < 3 && d < p[3]) this.sigue(); }
    else if (p[0] === 'monta' && j.v === a.v) { j.son.toca('elige', .6); this.sigue(); }
    else if (p[0] === 'espera') { if (d < a.radio) { a.seg += dt; if (a.seg > p[4]) this.sigue(); } else a.seg = Math.max(0, a.seg - dt); }
    else if (p[0] === 'puertas') {
      const pie = p[5] === 'pie';
      if (p[5] === 'avion') { if (j.v?.vuela && Math.hypot(d, a.meta[1] - y.y) < a.radio) { a.k++; j.son.toca('azulejo', .5, 1 + a.k * .03); if (a.k >= a.ruta.length) { this.sigue(); return; } a.meta = a.ruta[a.k]; j.gps(a.meta); } else if (a.v && !j.vehiculos.includes(a.v)) this.pierde('Te has quedado sin avioneta.'); return; }
      if (d < (!j.v ? a.radio : j.v.dos ? a.radio + 2 : Math.max(12, a.radio + 2)) && (pie ? !j.v : j.v) && (p[5] !== 'bici' || j.v?.dos)) { a.k++; j.son.toca('azulejo', .5, 1 + a.k * .03); if (a.k >= a.ruta.length) { this.sigue(); return; } a.meta = a.ruta[a.k]; j.gps(a.meta); }
      if (!pie && a.v && a.v.dano > 9) this.pierde('Has destrozado el vehículo.');
    } else if (p[0] === 'sigue') {
      const q = a.presa, D = Math.hypot(q.x - y.x, q.z - y.z); a.D = D; q.prisa = D > 110 ? .35 : D > 70 ? .7 : 1; a.lejos = D > 170 ? a.lejos + dt : 0; a.cerca2 = D < 11 && q.v > 1 ? a.cerca2 + dt : Math.max(0, a.cerca2 - dt * .5);
      if (a.lejos > 12) this.pierde('Lo has perdido.'); else if (a.cerca2 > 6) this.pierde('Te ha visto. Hay que dejar más hueco.'); else if (!q.ruta.length && q.s > j.red.largo[q.l] - 12) { this.sigue(); j.quitaPresa(); }
    }
  }
  /** Lo que se lee en el recuadro del encargo. */
  letrero() {
    const a = this.a; if (!a || !a.p || a.p[0] === 'habla') return null; const p = a.p; let x = '';
    if (p[0] === 'puertas') x = `${a.k + 1} de ${a.ruta.length}`; if (p[5] === 'avion' || p[0] === 'aterriza') { const y = this.j.donde(), sube = Math.round(a.meta[1] - y.y); x += `${x && ' · '}${Math.round(Math.hypot(a.meta[0] - y.x, a.meta[2] - y.z))} m${Math.abs(sube) > 25 && p[0] !== 'aterriza' ? `, ${Math.abs(sube)} más ${sube > 0 ? 'arriba' : 'abajo'}` : ''}`; } if (p[0] === 'sigue') x = `${Math.round(a.D || 0)} m`; if (p[0] === 'espera') x = `${Math.round(Math.min(1, a.seg / p[4]) * 100)} %`;
    return { t: a.e.t, que: p[1], x, reloj: a.limite ? tiempo(Math.max(0, a.limite - a.t)) : '', apura: a.limite && a.limite - a.t < 20 };
  }
}
