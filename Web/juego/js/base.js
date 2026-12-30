// Lo que usan todos los demás ficheros: ajustes de calidad, carga de datos y cuatro cuentas.
/** La de la versión publicada: con ella se renueva lo que guarda el navegador. */
export const VERSION = '0.1.0';
// la versión va en la dirección: así ni el navegador ni sw.js mezclan datos de una con código de otra
export const dato = f => `datos/${f}?v=${VERSION}`;
const movil = /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && Math.min(screen.width, screen.height) < 900);
const NIVELES = {
  bajo:  { textura: 256, cerca: 190, casas: 700,  sombras: 1, mapaSombra: 1024, luz: 70,  escala: .72, coches: 9,  cocheA: 9,  cocheB: 30, gente: 9,  detalle: .55, hierba: 0,    ligero: true,  lejosTex: 'lejos_chico.webp', bloom: false },
  medio: { textura: 256, cerca: 270, casas: 1400, sombras: 2, mapaSombra: 1536, luz: 120, escala: .9,  coches: 16, cocheA: 15, cocheB: 45, gente: 16, detalle: .8,  hierba: 2500, ligero: true,  lejosTex: 'lejos_chico.webp', bloom: false },
  alto:  { textura: 512, cerca: 400, casas: 9999, sombras: 3, mapaSombra: 2048, luz: 220, escala: 1,   coches: 26, cocheA: 26, cocheB: 70, gente: 28, detalle: 1,   hierba: 7000, ligero: false, lejosTex: 'lejos.webp', bloom: true },
};
const pide = new URLSearchParams(location.search).get('calidad') || localStorage.getItem('ls_calidad') || '';
export const nivel = NIVELES[pide] ? pide : movil ? 'bajo' : 'alto';
export const Q = { ...NIVELES[nivel], movil, tactil: movil || matchMedia('(pointer: coarse)').matches };

export const lerp = (a, b, t) => a + (b - a) * t;
export const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
export const suave = (a, b, x) => { x = clamp((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); };
export const TAU = Math.PI * 2;
export const vuelta = a => { a %= TAU; return a > Math.PI ? a - TAU : a < -Math.PI ? a + TAU : a; };
export const hacia = (a, b, paso) => Math.abs(b - a) <= paso ? b : a + Math.sign(b - a) * paso;
export const azar = (a = 1, b) => b === undefined ? Math.random() * a : a + Math.random() * (b - a);
export const elige = l => l[Math.floor(Math.random() * l.length)];

export { bin } from './carga.js';
export const json = async f => { const r = await fetch(dato(f)); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); };
export async function imagen(f, opciones) {
  const r = await fetch(dato(f));
  if (!r.ok) throw new Error(`${f}: ${r.status}`);
  return createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none', ...opciones });
}
