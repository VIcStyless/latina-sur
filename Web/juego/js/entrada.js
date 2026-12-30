// Teclado y ratón, mando y dedos: todo acaba en las mismas órdenes.
import { Q, clamp } from './base.js';
const TECLA = { Space: 'saltar', KeyE: 'usar', Enter: 'usar', KeyF: 'claxon', KeyR: 'radio', KeyM: 'mapa', Escape: 'pausa', KeyP: 'pausa', KeyC: 'camara', KeyH: 'ayuda', KeyT: 'hora' };
const BOTON = { 0: 'saltar', 3: 'usar', 2: 'radio', 8: 'mapa', 9: 'pausa', 11: 'claxon', 12: 'camara' };
export class Entrada {
  constructor(lienzo) {
    this.t = new Set(); this.golpes = new Set(); this.mx = this.my = 0; this.lienzo = lienzo; this.sens = +(localStorage.getItem('ls_sens') ?? 1); this.palo = { x: 0, y: 0 }; this.dedo = {}; this.antes = [];
    addEventListener('keydown', e => { if (e.target.tagName === 'INPUT') return; if (['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'AltLeft', 'Tab'].includes(e.code)) e.preventDefault(); if (!e.repeat) { this.t.add(e.code); if (TECLA[e.code]) this.golpes.add(TECLA[e.code]); this.mando = false; } });
    addEventListener('keyup', e => this.t.delete(e.code)); addEventListener('blur', () => this.t.clear());
    addEventListener('mousemove', e => { if (document.pointerLockElement === lienzo) { this.mx += e.movementX * .0023 * this.sens; this.my += e.movementY * .0021 * this.sens; } });
    addEventListener('wheel', e => { this.rueda = (this.rueda || 0) + Math.sign(e.deltaY); }, { passive: true });
    if (Q.tactil) this.tactil();
  }
  atrapa() { if (!Q.tactil && document.pointerLockElement !== this.lienzo) this.lienzo.requestPointerLock?.()?.catch?.(() => {}); }
  suelta() { if (document.pointerLockElement) document.exitPointerLock(); }
  tactil() {
    const c = this.caja = document.createElement('div'); c.id = 'dedos'; c.innerHTML = `<div class="palo"><i></i></div>
      <button data-t="saltar" class="b1">Saltar</button><button data-m="correr" class="b2">Correr</button><button data-t="usar" class="b3">Usar</button>
      <button data-m="gas" class="c1">Gas</button><button data-m="freno" class="c2">Freno</button><button data-m="mano" class="c3">Mano</button><button data-t="claxon" class="c4">Pita</button><button data-t="radio" class="c5">Radio</button>
      <button data-t="pausa" class="p1" aria-label="Pausa">II</button><button data-t="mapa" class="p2">Mapa</button>`;
    document.body.append(c); const palo = c.querySelector('.palo'), pomo = palo.firstChild; let id = null, ox = 0, oy = 0, mira = null, lx = 0, ly = 0;
    c.addEventListener('pointerdown', e => {
      const b = e.target.closest('button'); e.preventDefault(); this.mando = false;
      if (b) { b.classList.add('ya'); b.setPointerCapture(e.pointerId); if (b.dataset.t) this.golpes.add(b.dataset.t); else this.dedo[b.dataset.m] = true; const fin = () => { b.classList.remove('ya'); if (b.dataset.m) this.dedo[b.dataset.m] = false; }; b.addEventListener('pointerup', fin, { once: true }); b.addEventListener('pointercancel', fin, { once: true }); return; }
      if (e.clientX < innerWidth * .42 && id === null) { id = e.pointerId; ox = e.clientX; oy = e.clientY; palo.style.cssText = `left:${ox}px;top:${oy}px;opacity:1`; } else if (mira === null) { mira = e.pointerId; lx = e.clientX; ly = e.clientY; }
    });
    addEventListener('pointermove', e => {
      if (e.pointerId === id) { let x = (e.clientX - ox) / 52, y = (e.clientY - oy) / 52; const d = Math.hypot(x, y); if (d > 1) { x /= d; y /= d; } this.palo.x = x; this.palo.y = -y; pomo.style.transform = `translate(${x * 34}px,${y * 34}px)`; }
      else if (e.pointerId === mira) { this.mx += (e.clientX - lx) * .0052 * this.sens; this.my += (e.clientY - ly) * .0042 * this.sens; lx = e.clientX; ly = e.clientY; }
    });
    const fin = e => { if (e.pointerId === id) { id = null; this.palo.x = this.palo.y = 0; palo.style.opacity = ''; pomo.style.transform = ''; } else if (e.pointerId === mira) mira = null; };
    addEventListener('pointerup', fin); addEventListener('pointercancel', fin);
  }
  una(a) { const s = this.golpes.has(a); this.golpes.delete(a); return s; }
  /** Lo que se está pidiendo ahora mismo. */
  lee(dt) {
    const t = k => this.t.has(k) ? 1 : 0, r = { x: t('KeyD') + t('ArrowRight') - t('KeyA') - t('ArrowLeft') + this.palo.x, y: t('KeyW') + t('ArrowUp') - t('KeyS') - t('ArrowDown') + this.palo.y, correr: t('ShiftLeft') || t('ShiftRight') || this.dedo.correr, pasear: t('AltLeft'), mano: t('Space') || this.dedo.mano, gas: 0, motor: t('KeyW') - t('KeyS'), lados: t('KeyD') - t('KeyA') + t('ArrowRight') - t('ArrowLeft'), alza: t('ArrowUp') - t('ArrowDown') };
    r.gas = clamp(r.y, -1, 1) * (Math.abs(this.palo.y) > .05 ? 0 : 1) + (this.dedo.gas ? 1 : 0) - (this.dedo.freno ? 1 : 0);
    const g = navigator.getGamepads?.().find?.(p => p && p.connected);
    if (g) {
      const e = i => Math.abs(g.axes[i] || 0) > .15 ? g.axes[i] : 0, b = i => g.buttons[i]?.value || 0; if (g.buttons.some(q => q.pressed) || e(0) || e(1)) this.mando = true;
      r.x += e(0); r.y -= e(1); this.mx += e(2) * Math.abs(e(2)) * 3.1 * dt; this.my += e(3) * Math.abs(e(3)) * 2.1 * dt; r.gas += b(7) - b(6); r.mano = r.mano || b(5) > .5; r.correr = r.correr || b(10) > .5 || b(1) > .5; r.pasear = r.pasear || b(4) > .5;
      g.buttons.forEach((q, i) => { if (q.pressed && !this.antes[i] && BOTON[i]) this.golpes.add(BOTON[i]); this.antes[i] = q.pressed; }); this.pad = g;
    }
    const d = Math.hypot(r.x, r.y); if (d > 1) { r.x /= d; r.y /= d; } r.gas = clamp(r.gas, -1, 1); r.mx = this.mx; r.my = this.my; this.mx = this.my = 0;
    return r;
  }
}
