// Sonidos, motor, ambiente y radio. Todo compuesto y sintetizado para el juego.
import { dato, lerp, clamp, Q } from './base.js';
export const EMISORAS = [['radio_toldo', 'Radio Toldo'], ['radio_suburbana', 'La Suburbana'], ['radio_azotea', 'Azotea FM']];
export class Sonido {
  constructor() { this.b = new Map(); this.bucles = {}; this.volumen = +(localStorage.getItem('ls_vol') ?? .8); this.radio = -1; }
  abre() {
    if (this.c) { this.c.resume(); return; }
    this.c = new (window.AudioContext || window.webkitAudioContext)(); this.g = this.c.createGain(); this.g.gain.value = this.volumen; this.g.connect(this.c.destination);
    for (const n of ['paso', 'pisada', 'elige', 'menu', 'puerta', 'choque', 'claxon', 'cumplido', 'torcido', 'encargo', 'azulejo', 'derrape', 'golpe', 'tela']) this.trae(n);
  }
  trae(n) {
    if (!this.b.has(n)) this.b.set(n, fetch(dato(`sonido/${n}.mp3`)).then(r => r.arrayBuffer()).then(b => this.c.decodeAudioData(b)).then(b => { this.b.set(n, b); return b; }).catch(() => null));
    return this.b.get(n);
  }
  toca(n, vol = 1, tono = 1) {
    if (!this.c || this.c.state !== 'running') return;
    const b = this.trae(n); if (!b || b.then) return;
    const s = this.c.createBufferSource(), g = this.c.createGain(); s.buffer = b; s.playbackRate.value = tono; g.gain.value = vol; s.connect(g).connect(this.g); s.start();
  }
  /** Un sonido que no para: se le va diciendo cuánto se oye y a qué velocidad gira. */
  bucle(n, vol, tono = 1) {
    if (!this.c) return; let l = this.bucles[n];
    if (!l) { if (vol < .01) return; const b = this.trae(n); if (!b || b.then) return; const s = this.c.createBufferSource(), g = this.c.createGain(); s.buffer = b; s.loop = true; g.gain.value = 0; s.connect(g).connect(this.g); s.start(); l = this.bucles[n] = { s, g }; }
    const t = this.c.currentTime; l.g.gain.setTargetAtTime(vol, t, .09); l.s.playbackRate.setTargetAtTime(clamp(tono, .3, 3), t, .06);
  }
  sube(v) { this.volumen = v; localStorage.setItem('ls_vol', v); if (this.g) this.g.gain.value = v; if (this.a) this.a.volume = Math.min(1, v * .55); }
  /** La música larga se trae entera y se toca desde la memoria: así también va dentro de la aplicación del móvil. */
  async pon(a, n, vol) { a.que = n; a.volume = Math.min(1, this.volumen * vol); try { const b = await (await fetch(dato(`sonido/${n}.mp3`))).blob(); if (a.que !== n) return; if (a.url) URL.revokeObjectURL(a.url); a.src = a.url = URL.createObjectURL(b); await a.play(); } catch { /* sin sonido se juega igual */ } }
  sintoniza(k) {
    this.radio = k; if (this.a) { this.a.que = ''; this.a.pause(); } if (k < 0) return ''; if (!this.a) { this.a = new Audio(); this.a.loop = true; }
    this.pon(this.a, EMISORAS[k][0], .55); return EMISORAS[k][1];
  }
  musica(n) { if (n) { if (!this.m) { this.m = new Audio(); this.m.loop = true; } this.pon(this.m, n, .6); } else this.m?.pause(); }
}
