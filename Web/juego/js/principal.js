import { Juego } from './juego.js';
import { Q, VERSION } from './base.js';
if ('serviceWorker' in navigator && location.protocol === 'https:' && location.hostname !== 'juego.local') navigator.serviceWorker.register('sw.js?v=' + VERSION).catch(() => {});
const di = t => { document.body.insertAdjacentHTML('beforeend', `<main class="menu"><h1>No arranca</h1><p>${t}</p><p><a href="../">Volver a la página del juego</a></p></main>`); };
const prueba = document.createElement('canvas').getContext('webgl2');
if (!prueba) di('Este navegador o esta tarjeta gráfica no tiene WebGL 2. Prueba con una versión reciente de Chrome, Edge, Firefox o Safari.');
else {
  prueba.getExtension('WEBGL_lose_context')?.loseContext();
  const j = window.LS = new Juego(), u = new URLSearchParams(location.search); j.ver = u.has('ver');
  document.addEventListener('visibilitychange', () => { if (document.hidden) { j.guarda(); if (j.estado === 'jugando') { j.para('pausa'); j.ui.pausa(); } j.son.c?.suspend(); j.son.a?.pause(); } else j.son.c?.resume(); });
  document.addEventListener('pointerlockchange', () => { if (!document.pointerLockElement && j.estado === 'jugando' && !Q.tactil && !j.ent.mando) { j.para('pausa'); j.ui.pausa(); } });
  j.motor.r.domElement.addEventListener('click', () => { if (j.estado === 'jugando') j.ent.atrapa(); }); addEventListener('pagehide', () => j.guarda()); addEventListener('contextmenu', e => e.preventDefault());
  j.carga().catch(e => { console.error(e); di('No se han podido cargar los datos del barrio. Comprueba la conexión y vuelve a cargar la página.'); });
}
