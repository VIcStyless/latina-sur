// Texturas en pilas y los materiales del barrio. Todos salen de MeshStandardMaterial: luces, sombras, niebla y reflejos son los de three.js;
// aquí solo se decide el color, el relieve y el brillo de cada punto.
import * as THREE from 'three';
import { Q, imagen } from './base.js';

export const U = {
  uSup: { value: null }, uTono: { value: null }, uHue: { value: null }, uHueD: { value: null }, uMat: { value: [] },
  uNoche: { value: 0 }, uReloj: { value: 0 }, uMoja: { value: 0 }, uSeco: { value: 0 }, uFar: { value: Array.from({ length: Q.ligero ? 6 : 20 }, () => new THREE.Vector4(0, -999, 0, 0)) },
  uHojas: { value: null }, uLejos: { value: null }, uViento: { value: 1 }, uSujeto: { value: new THREE.Vector4(0, -999, 0, 1) },
};
const N_FAR = U.uFar.value.length;

async function pila(f, cols, n) {
  const im = await imagen(f), lado = im.width / cols, l = document.createElement('canvas');
  l.width = im.width; l.height = im.height;
  const x = l.getContext('2d', { willReadFrequently: true });
  x.drawImage(im, 0, 0);
  const d = new Uint8Array(lado * lado * 4 * n);
  for (let i = 0; i < n; i++) d.set(x.getImageData(i % cols * lado, Math.floor(i / cols) * lado, lado, lado).data, i * lado * lado * 4);
  im.close?.();
  const t = new THREE.DataArrayTexture(d, lado, lado, n);
  t.format = THREE.RGBAFormat; t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.anisotropy = Q.ligero ? 2 : 8;
  t.needsUpdate = true;
  return t;
}
async function plana(f, srgb = true) {
  const im = await imagen(f), t = new THREE.Texture(im);
  t.flipY = false; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 4; t.needsUpdate = true;
  return t;
}
export async function texturas(lista) {
  const L = Q.textura;
  [U.uSup.value, U.uTono.value, U.uHue.value, U.uHueD.value, U.uHojas.value, U.uLejos.value] = await Promise.all([
    pila(`superficies_${L}.jpg`, 6, 27), pila(`tonos_${L}.jpg`, 6, 27), pila(`huecos_${L}.jpg`, 8, 32), pila(`huecosd_${L}.jpg`, 8, 32), plana('arboles_hojas.webp'), plana('arboles_lejos.webp')]);
  for (const m of lista) U.uMat.value.push(new THREE.Vector4(m[1], m[2], m[0] === 'vidrio_claro' ? .42 : m[3], m[4]), new THREE.Vector4(m[5], m[6], m[7], m[8]));
}

const COMUN = /* glsl */`
uniform mediump sampler2DArray uSup, uTono;
uniform float uNoche, uReloj, uMoja, uSeco;
uniform vec4 uFar[${N_FAR}];
varying vec3 vMundo;
vec3 lin(vec3 c) { return mix(c / 12.92, pow((c + .055) / 1.055, vec3(2.4)), step(.04045, c)); }
// farolas de la calle: luz que cae hacia abajo, sin sombra
vec3 farolas(vec3 p, vec3 n) {
  vec3 s = vec3(0.);
  if (uNoche < .02) return s;
  for (int i = 0; i < ${N_FAR}; i++) {
    vec3 d = uFar[i].xyz - p;
    float r2 = dot(d, d);
    if (r2 > 900. || uFar[i].w < .01) continue;
    vec3 l = d / sqrt(r2);
    float corta = 1. - r2 / 900.;
    s += uFar[i].w * (max(dot(n, l), 0.) * .85 + .15) * smoothstep(-.25, .75, l.y) * corta * corta / (r2 + 9.) * vec3(1., .70, .42);
  }
  return s * smoothstep(.02, .45, uNoche) * 620.;
}
`;
const V_COMUN = /* glsl */`
varying vec3 vMundo;
`;
const mundoV = (copias) => copias ? 'vMundo = (modelMatrix * instanceMatrix * vec4(transformed, 1.)).xyz;' : 'vMundo = (modelMatrix * vec4(transformed, 1.)).xyz;';
const FAR_LUZ = /* glsl */`
#include <lights_fragment_end>
{ vec3 nw = inverseTransformDirection(normal, viewMatrix); reflectedLight.directDiffuse += farolas(vMundo, nw) * BRDF_Lambert(material.diffuseColor); }
`;

export const taller = { csm: null, todos: [] };
// Une lo de las sombras en cascada con lo de cada material
export function prepara(m, clave, toca) {
  taller.csm?.setupMaterial(m);
  const antes = m.onBeforeCompile;
  m.onBeforeCompile = (s, r) => { antes.call(m, s, r); Object.assign(s.uniforms, U); toca(s); };
  m.customProgramCacheKey = () => clave + (Q.ligero ? 'L' : 'A') + (taller.csm ? 'c' : '');
  taller.todos.push(m);
  return m;
}
const cambia = (s, d, a) => { if (!s.includes(d)) throw new Error('falta ' + d); return s.replace(d, a); };

/** Suelo, muros, muebles y modelos: el color viene en el vértice y el grano, de la pila de texturas. */
export function general({ copias = false, doble = false, extra = {} } = {}) {
  const m = new THREE.MeshStandardMaterial({ side: doble ? THREE.DoubleSide : THREE.FrontSide, ...extra });
  return prepara(m, `general${copias ? 'C' : 'F'}${doble}`, s => {
    s.vertexShader = cambia(cambia(cambia(s.vertexShader, '#include <common>', `#include <common>
${V_COMUN}
attribute float mat; attribute vec4 tinta; ${copias ? 'attribute vec2 dato; attribute float luzc;' : ''}
uniform vec4 uMat[102];
${copias ? 'varying vec2 vEn;' : 'flat varying vec3 vHilo;'} varying vec3 vTinta; varying vec3 vTg;
flat varying vec4 vA, vB; flat varying vec2 vD;`), '#include <begin_vertex>', `#include <begin_vertex>
int cm = int(mat + .5); vA = uMat[cm * 2]; vB = uMat[cm * 2 + 1];
vTinta = tinta.rgb;
vD = ${copias ? 'vec2(tinta.a > .9 && cm == 43 ? dato.y : -1., cm == 45 || cm == 46 ? 1. : cm == 47 && dato.y > 150. ? 2. : 0.)' : 'vec2(-1., cm == 45 || cm == 46 ? 1. : 0.)'};
{ vec3 pm = ${copias ? 'position' : '(modelMatrix * vec4(position, 1.)).xyz'}; vec3 an = abs(objectNormal), t;
  if (an.y > .7) { t = vec3(1., 0., 0.); ${copias ? 'vEn = pm.xz;' : 'vHilo = vec3(0., 1., 0.);'} }
  else { t = normalize(vec3(-objectNormal.z, 0., objectNormal.x) + vec3(1e-5, 0., 0.)); ${copias ? 'vEn = vec2(dot(pm, t), -pm.y);' : `
    // en un muro curvo cada triángulo lleva su dirección, de cinco en cinco grados: así las hiladas no se estiran
    float gi = floor(atan(t.z, t.x) * 11.459156 + .5) / 11.459156; vHilo = vec3(cos(gi), 0., sin(gi));`} }
  ${copias ? 't = mat3(instanceMatrix) * t;' : ''}
  vTg = normalize((viewMatrix * vec4(mat3(modelMatrix) * t, 0.)).xyz); }
${mundoV(copias)}`), '#include <defaultnormal_vertex>', '#include <defaultnormal_vertex>');
    s.fragmentShader = cambia(cambia(cambia(cambia(cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>
${COMUN}
${copias ? 'varying vec2 vEn;' : 'flat varying vec3 vHilo;\n#define vEn (vHilo.y > .5 ? vMundo.xz : vec2(dot(vMundo.xz, vHilo.xz), -vMundo.y))'}
varying vec3 vTinta; varying vec3 vTg;
flat varying vec4 vA, vB; flat varying vec2 vD;
const vec3 CARTA[12] = vec3[12](vec3(.80, .80, .78), vec3(.72, .73, .73), vec3(.42, .43, .45), vec3(.14, .145, .155), vec3(.050, .052, .056), vec3(.012, .012, .014),
  vec3(.32, .33, .34), vec3(.022, .055, .16), vec3(.30, .014, .016), vec3(.10, .16, .24), vec3(.055, .085, .070), vec3(.36, .30, .22));`),
    '#include <color_fragment>', `
vec2 pu = vEn / vA.y;
// de lejos, cuando la foto entera cabe en pocos píxeles, se queda en su color medio: desde un avión no se ve repetida
vec2 fu = fwidth(pu); float le = vB.y >= 0. ? 7. * clamp((max(fu.x, fu.y) - .05) * 9., 0., 1.) : 0.;
vec4 tx = texture(uSup, vec3(pu, vA.x), le);
vec3 ox = texture(uTono, vec3(pu, vA.x), le).rgb;
float man = 1., charco = 0.;
${Q.ligero ? '' : `if (vB.y >= 0.) {
  float gr = texture(uSup, vec3(vMundo.xz / 53., 17.)).r, me = texture(uSup, vec3(vMundo.zx / 14.3 + .31, 17.)).r;
  // la misma foto girada y a otra escala, a rodales: así no se ve la cuadrícula
  vec2 r = vec2(-pu.y, pu.x) * .77 + .37;
  vec4 t2 = texture(uSup, vec3(r, vA.x), le); vec3 o2 = texture(uTono, vec3(r, vA.x), le).rgb;
  float w = clamp((me - .5) * 14. + .5, 0., 1.) * .8;
  tx = mix(tx, vec4(t2.r, 1. - t2.b, t2.g, 1.), w); ox = mix(ox, o2, w);
  float k = texture(uSup, vec3(vMundo.xz / 23.1 + .57, 17.)).r * .6 + me * .4;
  float se = clamp((k - mix(.60, .40, vB.w)) * 26., 0., 1.);
  vec2 q = vEn / vB.z;
  tx = mix(tx, texture(uSup, vec3(q, vB.y), le), se); ox = mix(ox, texture(uTono, vec3(q, vB.y), le).rgb, se);
  man = mix(.84, 1.16, clamp((gr - .42) * 6.2, 0., 1.));
  charco = smoothstep(.5, .54, me * .72 + gr * .28 + (uMoja - 1.) * .12) * uMoja * smoothstep(.975, .996, abs(normalize(cross(dFdx(vMundo), dFdy(vMundo))).y)) * (1. - uSeco * smoothstep(75., 35., distance(cameraPosition, vMundo)));      // en cuesta no hay charcos, y a cubierto tampoco
}`}
vec3 base = lin(vTinta) * (tx.r * 2.) * (ox * 2.) * man;
float asp = vA.z, met = vA.w;
if (vD.x >= 0.) {
  int k = int(vD.x + .5); bool metal = k >= 2 && k != 5 && k != 8;
  base = CARTA[min(k, 11)] * (metal ? 1.15 : 1.); asp = .22; met = metal ? .35 : 0.;
}
float baja = vB.y >= 0. ? uMoja : 0.;
base *= mix(1., .58, max(baja * .75, charco)); asp = mix(asp, .32, baja * .8); asp = mix(asp, .04, charco);
if (vD.y > 1.5) asp = 1.;
diffuseColor.rgb = vD.y > 1.5 ? vec3(0.) : base;`), '#include <roughnessmap_fragment>', 'float roughnessFactor = asp;'), '#include <metalnessmap_fragment>', 'float metalnessFactor = met;'),
    '#include <normal_fragment_maps>', `
{ vec3 T = normalize(vTg - normal * dot(vTg, normal)), B = cross(T, normal); vec2 nn = (tx.gb * 2. - 1.) * vB.x * (1. - charco);
  normal = normalize(T * nn.x + B * nn.y + normal * sqrt(max(1. - dot(nn, nn), .05))); }`), '#include <emissivemap_fragment>', `
totalEmissiveRadiance += base * (vD.y > 1.5 ? mix(4.2, 1.7, uNoche) : vD.y * (.25 + 7. * uNoche));`), '#include <lights_fragment_end>', FAR_LUZ);
  });
}

/** Fachadas: cada paño sabe su estilo, sus plantas y su sorteo, y de ahí salen ventanas, terrazas, toldos, portales y comercios. */
export function fachada() {
  const m = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide });
  return prepara(m, 'fachada', s => {
    s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', `#include <common>
${V_COMUN}
attribute float mat; attribute vec4 tinta, fa; attribute vec2 fb;
varying vec2 vU, vC; varying vec4 vTinta; flat varying vec3 vE;`), '#include <begin_vertex>', `#include <begin_vertex>
vTinta = tinta; vU = fa.xy / 100.; vC = fa.zw / 512. - 4.; float es = floor(fb.x / 1000.); vE = vec3(es, fb.x - es * 1000., fb.y / 512.); if (mat > .5) vE.x = -1.;
${mundoV(false)}`);
    s.fragmentShader = cambia(cambia(cambia(cambia(cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>
${COMUN}
uniform mediump sampler2DArray uHue, uHueD;
varying vec2 vU, vC; varying vec4 vTinta; flat varying vec3 vE;
void sortea(inout uvec3 v) { v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; }
// Lo que vende cada comercio, en el orden de los rótulos: es la tabla de HLSL_FACHADA (Herramientas/unreal/materiales.py)
const vec4 GA[16] = vec4[16](vec4(8., 5., 0.46, 0.14), vec4(5., 3.4, 0.66, 0.1), vec4(30., 4.2, 0.6, 0.24), vec4(26., 8., 0.62, 0.22), vec4(3., 1.25, 0.8, 0.), vec4(15., 6., 0.52, 0.38), vec4(17., 5.5, 0.55, 0.36), vec4(11., 6., 0.34, 0.1), vec4(20., 3.2, 0.46, 0.22), vec4(21., 5.5, 0.6, 0.26), vec4(7., 6.5, 0.44, 0.12), vec4(4., 2.3, 0.9, 0.), vec4(11., 1.9, 0.74, 0.14), vec4(34., 2.1, 0.7, 0.1), vec4(5., 3.2, 0.9, 0.), vec4(6., 3.2, 0.8, 0.));
const vec4 GB[16] = vec4[16](vec4(0.5, 0.26, 0.09, 1.), vec4(0.6, 0.07, 0.03, 0.), vec4(0.04, 0.12, 0.05, 1.), vec4(0.74, 0.78, 0.76, 0.), vec4(0.5, 0.55, 0.58, 0.), vec4(0.24, 0.25, 0.27, 0.), vec4(0.5, 0.5, 0.5, 0.), vec4(0.02, 0.02, 0.03, 1.), vec4(0.4, 0.22, 0.1, 1.), vec4(0.4, 0.4, 0.4, 0.), vec4(0.26, 0.13, 0.06, 1.), vec4(0.72, 0.74, 0.76, 2.), vec4(0.34, 0.05, 0.035, 3.), vec4(0.1, 0.1, 0.13, 3.), vec4(0.02, 0.02, 0.022, 2.), vec4(0.78, 0.78, 0.76, 0.));
const vec4 GC[16] = vec4[16](vec4(0.66, 0.42, 0.18, 0.), vec4(0.3, 0.48, 0.05, 0.25), vec4(0.36, 0.16, 0.04, 0.1), vec4(0.16, 0.5, 0.36, 0.12), vec4(0.34, 0.38, 0.42, 0.), vec4(0.62, 0.3, 0.04, 0.2), vec4(0.5, 0.5, 0.5, 1.), vec4(0.2, 0.09, 0.04, 0.1), vec4(0.1, 0.06, 0.04, 0.1), vec4(0.4, 0.4, 0.4, 1.), vec4(0.05, 0.05, 0.06, 0.15), vec4(0.66, 0.7, 0.74, 0.), vec4(0.52, 0.2, 0.13, 0.), vec4(0.52, 0.48, 0.42, 0.55), vec4(0.035, 0.035, 0.038, 0.), vec4(0.7, 0.74, 0.8, 0.25));
const float GD[16] = float[16](0.2, 0.16, 0.07, 0.55, 0.3, 0.14, 0.11, 0.58, 0.12, 0.11, 0.26, 0.42, 0.58, 0.34, 0.24, 0.48);
#define F01(x) (float((x) & 0xFFFFu) / 65536.)
#define sat(x) clamp(x, 0., 1.)`), '#include <color_fragment>', `
vec3 base, emi = vec3(0.), eT = vec3(1., 0., 0.), eB = vec3(0., 1., 0.); vec2 nn = vec2(0.); float asp = .9, espejo = 0.;
{ vec3 a1 = dFdx(vMundo), a2 = dFdy(vMundo); vec2 b1 = dFdx(vU), b2 = dFdy(vU); float det = b1.x * b2.y - b2.x * b1.y; vec3 t = (a1 * b2.y - a2 * b1.y) * sign(det); if (dot(t, t) > 1e-14) eT = normalize(t); }
vec3 tinte = lin(vTinta.rgb);
if (vE.x < 0.) {
  bool teja = vTinta.a > .5; float la = teja ? 2.2 : 1.9, ca = teja ? 11. : 12.;
  vec4 t = texture(uSup, vec3(vU / la, ca)); vec3 o = texture(uTono, vec3(vU / la, ca)).rgb;
  float g = texture(uSup, vec3(vU / 23., 17.)).r;
  nn = (t.gb * 2. - 1.) * (teja ? 1. : .6); asp = .92;
  base = tinte * .72 * (t.r * 2.) * (o * 2.) * mix(.78, 1.18, sat((g - .42) * 6.2));
} else {
  float est = vE.x, sem = vE.y, azar = (sem + .5) / 997., alto = vE.z;
  vec2 cel = floor(vC), f = vC - cel;
  uvec3 h1 = uvec3(uint(int(cel.x) + 64), 7u, uint(sem + .5)), h2 = uvec3(h1.x, uint(int(cel.y) + 64), h1.z);
  sortea(h1); sortea(h2);
  float col = F01(h1.x), sue = F01(h2.x), ed = fract(azar * 7.13), k = 0.;
  if (est < 3.5) {
    if (col < .34) k = sue < .20 ? 8. : sue < .34 ? 9. : sue < .38 ? 13. : sue < .62 ? 10. : sue < .80 ? 11. : 12.;
    else if (col < .86) k = sue < .18 ? 1. : sue < .38 ? 2. : sue < .60 ? 3. : sue < .76 ? 4. : sue < .86 ? 5. : sue < .94 ? 6. : 7.;
    else k = sue < .7 ? 14. : 15.;
  }
  else if (est < 4.5) k = col < .38 ? 27. : col < .55 ? 26. : sue < .5 ? 28. : 29.;
  else if (est < 5.5) k = (cel.y + 2. > alto && col > .3) ? 24. : 0.;
  else k = ed < .5 ? 23. : 22.;
  if (cel.y < .5) {
    if (est < 4.5 && alto >= 3.6 && ed > .45) k = col < .16 ? 16. : col < .42 ? 17. : col < .60 ? 18. : col < .76 ? 19. : col < .88 ? 31. : 0.;
    else if (est < 4.5) k = col < .14 ? 16. : col < .70 ? 20. : col < .86 ? 14. : est > 3.5 ? 21. : 0.;
    else if (est < 5.5) k = col < .22 ? 25. : col < .32 ? 16. : 0.;
    else k = col < .12 ? 16. : k;
  }
  float cabe = (cel.y > -.5 && cel.y + .96 < alto && vTinta.a > .5) ? 1. : 0.;
  vec2 q = vec2(f.x, 1. - f.y), gx = dFdx(vC) * vec2(1., -1.), gy = dFdy(vC) * vec2(1., -1.);
  vec4 c = textureGrad(uHue, vec3(q, k), gx, gy), d = textureGrad(uHueD, vec3(q, k), gx, gy);
  float me = d.r * cabe;
  float muro = est < .5 ? 8. : est < 3.5 ? (fract(azar * 3.71) < .6 ? 9. : 20.) : est < 4.5 ? (ed < .55 ? 20. : 8.) : est < 5.5 ? 10. : (ed < .6 ? 9. : 8.);
  float la = muro < 8.5 ? 2. : muro < 9.5 ? 1.4 : muro < 10.5 ? 2. : 2.7;
  vec4 w = texture(uSup, vec3(vU / la, muro)); vec3 w2 = texture(uTono, vec3(vU / la, muro)).rgb;
  base = tinte * (w.r * 2.) * (w2 * 2.);
  float forj = (est > .5 && est < 3.5 && ed > .62 && vC.y > .9) ? 1. - smoothstep(.075, .085, f.y) : 0.;
  base = mix(base, vec3(.46, .43, .38), forj);
  base = mix(base, vec3(.26, .25, .23) * (w.r * 2.), (est < 4.5 && vU.y < .55) ? .75 : 0.);
${Q.ligero ? '' : `  float s1 = texture(uSup, vec3(vU.x / 3.1, vU.y / 27., 17.)).r, s2 = texture(uSup, vec3(vU / 13., 17.)).r;
  base *= 1. - .34 * sat((s1 - .49) * 13.) * mix(1., .55, sat(f.y * 2.6));
  base *= mix(.88, 1.10, sat((s2 - .42) * 6.2)) * mix(.74, 1., sat(vU.y / 1.3 + (s2 - .5) * 5.));`}
  nn = (w.gb * 2. - 1.) * (1. - forj);
  float vid = d.g * step(.6, me);
  asp = mix(.92, d.b, step(.6, me));
  base = mix(base, lin(c.rgb), me); nn *= 1. - me;
  if (vid > .05) {
    uvec3 h3 = uvec3(h2.x ^ 0x5bd1e995u, h2.y + 77u, h2.z); sortea(h3);
    float quien = F01(h3.x), luz = F01(h3.y); bool portal = abs(k - 16.) < .5, tienda = abs(k - 18.5) < 1. || k > 30.5, calle = tienda || portal;
    float prende = smoothstep(.35, .75, uNoche) * (quien < (tienda ? .24 : portal ? .70 : .36) ? 1. : 0.);
    vec3 tono = luz < .72 ? vec3(1., .66, .34) : luz < .90 ? vec3(1., .84, .62) : vec3(.42, .60, 1.);
${Q.ligero ? `    vec3 dentro = vec3(.05, .055, .06) + .10 * step(.4, fract(quien * 17.3)) * vec3(.9, .85, .75);
    base = mix(base, dentro, vid * .9); emi = vid * prende * tono * (.55 + .45 * f.y) * mix(.5, 1.6, fract(luz * 13.7));` : `    vec3 ojo = cameraPosition - vMundo, nW = normalize(cross(dFdx(vMundo), dFdy(vMundo))); if (dot(nW, ojo) < 0.) nW = -nW;
    vec3 vi = normalize(vec3(dot(ojo, eT), ojo.y, dot(ojo, nW)));
    float hondo = tienda ? 6. : 4.;
    vec3 r = vec3(-vi.x / 3., -vi.y / 2.9, max(vi.z, .07) / hondo), inv = 1. / max(abs(r), 1e-4);
    vec3 ch = vec3(r.x > 0. ? 1. - f.x : f.x, r.y > 0. ? 1. - f.y : f.y, 1.) * inv;
    float l = min(ch.x, min(ch.y, ch.z)); vec3 h = vec3(f, 0.) + r * l;
    vec3 dentro = mix(vec3(.60, .54, .44), vec3(.46, .52, .54), fract(luz * 7.3));
    if (ch.y <= l) dentro = r.y > 0. ? vec3(.70, .68, .64) : vec3(.27, .17, .10);
    if (portal) {
      float veta = .85 + .3 * fract(sin(floor(h.x * 7. + h.z * 9.) * 12.99 + floor(h.y * 5.) * 78.23) * 437.585);
      if (ch.y > l) dentro = h.y < .40 ? vec3(.40, .32, .24) * veta : vec3(.66, .62, .54); else if (r.y < 0.) dentro = vec3(.46, .43, .38) * veta;
      if (ch.z <= l && abs(h.x - .66) < .16 && h.y < .74) dentro = abs(h.x - .66) < .006 || abs(h.x - .66) > .145 ? vec3(.10, .10, .11) : vec3(.46, .47, .49);
      if (ch.x <= l && abs(h.z - .42) < .20 && abs(h.y - .54) < .10) dentro = vec3(.40, .33, .20) * (step(.10, fract(h.z * 20.)) * step(.12, fract(h.y * 15.)) * .75 + .25);
    } else if (tienda) {
      uvec3 ht = uvec3(uint(int(cel.x) + 64), uint(int(cel.y) + 200), uint(sem + .5) + 1000u); sortea(ht);
      int ve = int((ht.y & 0xFFFFu) >> 12u); vec4 ga = GA[ve], gb = GB[ve], gc = GC[ve];
      vec2 e = (ch.x <= l ? vec2(h.z * 2., h.y) : h.xy) * ga.xy, fe = fract(e);
      uint u = uint(int(floor(e.x / 4. + fract(floor(e.y) * .37))) + 40) * 7919u + uint(int(floor(e.y)) + 9) * 104729u + h3.z;
      u ^= u >> 13u; u *= 1274126177u; u ^= u >> 16u;
      vec3 ge = vec3(float(u & 255u), float((u >> 8u) & 255u), float((u >> 16u) & 255u)) / 255.;
      float uno = fract(sin(floor(e.x) * 12.99 + floor(e.y) * 78.23) * 437.585), lleno = sat(ga.z + ga.w * (1.5 * ge.g + .5 * uno - 1.)), hay, ra = length((fe - vec2(.5, .47)) / .44);
      if (gb.w < .5) hay = step(fe.x, .88) * step(fe.y, lleno);
      else if (gb.w < 1.5) hay = step(length(vec2((fe.x - .46) / .45, max(fe.y - lleno * .4, 0.) / (lleno * .6))), 1.);
      else if (gb.w < 2.5) hay = step(ra, 1.) * (.30 + .70 * step(.52, ra));
      else hay = step(fe.x, .80) * step(1. - lleno, fe.y);
      vec3 colr = mix(mix(gb.rgb, gc.rgb, ge.r), mix(vec3(dot(ge, vec3(.333))), ge, .5) * .5 + .07, gc.w) * (.62 + .6 * uno);
      if (ve == 1) {
        vec2 pf = fe * vec2(7., 6.); pf.x += .5 * step(1., mod(floor(pf.y), 2.));
        vec2 pz = fract(pf) - .5; float bola = dot(pz, pz) * 4., cual = fract(sin(dot(floor(pf), vec2(12.99, 78.23)) + uno * 40.) * 437.585);
        colr = fe.y < .26 ? vec3(.30, .20, .10) : colr * (.7 + .5 * cual) * (bola < 1. ? .55 + .55 * sqrt(1. - bola) + .5 * pz.y : .22);
      }
      if (ch.y > l && h.y < .84) dentro = gb.w < 1.5 && fe.y < .12 ? vec3(.35, .34, .32) : mix(GD[ve] * vec3(1., .96, .90), colr, hay);
    } else {
      float lm = .55 * inv.z; vec2 hm = f + r.xy * lm;
      bool mueble = (abs(hm.x - mix(.2, .8, fract(luz * 5.1))) < .13 && hm.y < .74) || (abs(hm.x - mix(.3, .7, fract(quien * 9.7))) < .26 && hm.y < .33);
      if (mueble && lm < l) { dentro = mix(vec3(.16, .09, .05), vec3(.20, .21, .24), fract(luz * 23.)) * (.8 + .4 * hm.y); h = vec3(hm, .55); }
    }
    vec3 q2 = (h - vec3(.5, .88, .5)) * vec3(3., 2.9, hondo);
    float cae = calle ? .55 : 1. / (.35 + dot(q2, q2) * .42);
    float corre = fract(quien * 17.3), abre = corre < .25 ? 0. : corre < .62 ? mix(.05, .20, fract(luz * 11.)) : 1.;
    float vis = calle ? 0. : smoothstep(abre, abre + .012, abs(f.x - .5 + .04 * (fract(luz * 31.) - .5)));
    vec3 tej = mix(vec3(.50, .48, .43), vec3(.42, .37, .30), fract(luz * 19.)) * (.74 + .26 * sin(f.x * 118. + 2.2 * sin(f.x * 41. + luz * 9.)));
    base = mix(base, mix(dentro * (calle ? .16 : .055) * (1. - .6 * h.z), tej * .62, vis * .9), vid * .92);
    emi = vid * prende * tono * mix(dentro * cae * 1.9, tej * .85, vis * .8) * mix(.7, 2.4, fract(luz * 13.7));
    nn = (vec2(float(h3.z & 255u), float((h3.z >> 8u) & 255u)) / 255. - .5) * .05;`}
    asp = mix(asp, .06, vid); espejo = vid;
  }
}
diffuseColor.rgb = base * mix(1., .72, uMoja * .6);`), '#include <roughnessmap_fragment>', 'float roughnessFactor = asp;'), '#include <metalnessmap_fragment>', 'float metalnessFactor = 0.;'),
    '#include <normal_fragment_maps>', `
{ vec3 T = normalize((viewMatrix * vec4(eT, 0.)).xyz); T = normalize(T - normal * dot(T, normal)); vec3 B = cross(normal, T); if ((viewMatrix * vec4(0., 1., 0., 0.)).y * B.y < 0.) B = -B;
  normal = normalize(T * nn.x + B * nn.y + normal * sqrt(max(1. - dot(nn, nn), .05))); }`), '#include <emissivemap_fragment>', 'totalEmissiveRadiance += emi;'), '#include <lights_fragment_end>', FAR_LUZ);
  });
}

export function marcas() {
  const m = new THREE.MeshStandardMaterial({ roughness: .72, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -12, transparent: true, depthWrite: false });
  return prepara(m, 'marcas', s => {
    s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${V_COMUN}\nattribute vec4 tinta; varying vec3 vTinta;`), '#include <begin_vertex>', `#include <begin_vertex>\nvTinta = tinta.rgb; ${mundoV(false)}`);
    s.fragmentShader = cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}\nvarying vec3 vTinta;`), '#include <color_fragment>', `
float ar = texture(uSup, vec3(vMundo.xz / 1.7, 0.)).r, gs = clamp((texture(uSup, vec3(vMundo.xz / 9.3, 17.)).r - .44) * 7.5, 0., 1.);
diffuseColor.rgb = lin(vTinta) * mix(.62, .92, clamp(1.15 - gs * .7, 0., 1.)) * mix(.88, 1.08, ar); diffuseColor.a = clamp((ar * 1.1 + .42 - gs * .55) * 3. - .6, 0., 1.);`), '#include <lights_fragment_end>', FAR_LUZ);
  });
}

export function agua() {
  const m = new THREE.MeshStandardMaterial({ color: 0x1d2f2a, roughness: .07, metalness: 0 });
  return prepara(m, 'agua', s => {
    s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${V_COMUN}`), '#include <begin_vertex>', `#include <begin_vertex>\n${mundoV(false)}`);
    s.fragmentShader = cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}`), '#include <normal_fragment_maps>', `
{ vec2 a = texture(uSup, vec3(vMundo.xz / 6. + uReloj * vec2(.018, .011), 13.)).gb * 2. - 1., b = texture(uSup, vec3(vMundo.zx / 9.7 - uReloj * vec2(.012, .015), 13.)).gb * 2. - 1.;
  vec2 o = (a + b) * .16; normal = normalize((viewMatrix * vec4(o.x, 1., o.y, 0.)).xyz); }`), '#include <lights_fragment_end>', FAR_LUZ);
  });
}

/** El surtidor del lago: hebras de agua que suben y caen. El rojo de cada vértice es la velocidad; lo que va deprisa, sube. */
export function chorro() {
  const m = new THREE.MeshStandardMaterial({ color: 0xf2f6f7, roughness: .5, metalness: 0, transparent: true, side: THREE.DoubleSide, depthWrite: false });
  return prepara(m, 'chorro', s => {
    s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${V_COMUN}\nattribute vec4 tinta; varying vec3 vP; varying float vVel;`), '#include <begin_vertex>', `#include <begin_vertex>\nvP = position / 1000.; vVel = tinta.r; ${mundoV(true)}`);
    s.fragmentShader = cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}\nvarying vec3 vP; varying float vVel;`), '#include <color_fragment>', `
{ float an = atan(vP.z, vP.x) * .32, sube = vVel > .8 ? -1. : 1., t = uReloj * (.5 + vVel * 1.3) * sube, alto = clamp(vP.y / 18., 0., 1.);
  float a1 = texture(uSup, vec3(an + vP.x * .11, vP.y * .07 + t * .33, 17.)).r, a2 = texture(uSup, vec3(an * 2.3 + .37, vP.y * .23 + t * .9, 17.)).r;
  float hay = smoothstep(.40, .72, a1 * .55 + a2 * .45) * (vVel > .8 ? .95 - alto * .45 : .62 * smoothstep(0., .12, alto + .04));
  diffuseColor.a = hay; diffuseColor.rgb *= mix(.82, 1.1, a2); }`), '#include <lights_fragment_end>', FAR_LUZ + 'reflectedLight.indirectDiffuse *= 1.25;');
  });
}

export function cristal() {
  return prepara(new THREE.MeshStandardMaterial({ color: 0x9fb4b8, roughness: .04, metalness: 0, transparent: true, opacity: .24, side: THREE.DoubleSide, depthWrite: false }), 'cristal', () => {});
}

const HOJA_V = /* glsl */`
attribute vec3 centro; attribute vec4 forma; attribute vec3 fuera, tono; attribute vec4 sitio; attribute vec2 giroT;
varying vec2 vH; varying vec3 vCol; uniform float uReloj, uViento; uniform vec4 uSujeto;
// Las ramas que se ponen entre la cámara y el protagonista se encogen, para que no lo tapen
float estorba(vec3 c) { vec3 v = uSujeto.xyz - cameraPosition; float l = length(v), t = dot(c - cameraPosition, v / l); return 1. - smoothstep(-.6, .4, t) * smoothstep(l + .3, l - 1.2, t) * (1. - smoothstep(uSujeto.w, uSujeto.w * 1.7, length(c - cameraPosition - v / l * t))); }`;
const HOJA_P = /* glsl */`
float ca = cos(giroT.x), sa = sin(giroT.x);
vec3 pc = vec3(centro.x * ca - centro.z * sa, centro.y, centro.x * sa + centro.z * ca) * sitio.w;
vec3 fu = vec3(fuera.x * ca - fuera.z * sa, fuera.y, fuera.x * sa + fuera.z * ca);
pc.xz += sin(uReloj * vec2(1.3, 1.1) + sitio.xz * .7 + centro.y) * .03 * uViento * centro.y * .35;
vec3 cen = pc + sitio.xyz;`;
/** Copas de cerca: ramilletes que dan siempre la cara a quien mira. */
export function hojas(sombra = false) {
  const comun = (s, lado) => {
    s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${sombra ? '' : V_COMUN}\n${HOJA_V}`), '#include <begin_vertex>', `${HOJA_P}
vec3 dx = ${lado}[0], dy = ${lado}[1]; float gi = forma.y, cg = cos(gi), sg = sin(gi); vec2 es = vec2(position.x * cg - position.y * sg, position.x * sg + position.y * cg) * forma.x * sitio.w * ${sombra ? '1.' : 'smoothstep(.5, 2.4, distance(cen, cameraPosition)) * estorba(cen)'};
vec3 transformed = cen + dx * es.x + dy * es.y;
vH = (vec2(mod(forma.z, 4.), floor(forma.z / 4.)) + vec2(position.x, -position.y) * .5 * .96 + .5) / vec2(4., 2.);
vCol = tono * forma.w; ${sombra ? '' : 'vMundo = transformed;'}`);
    return s;
  };
  if (sombra) {
    const m = new THREE.MeshDepthMaterial({ side: THREE.DoubleSide });
    m.onBeforeCompile = s => {
      Object.assign(s.uniforms, U);
      comun(s, 'transpose(mat3(viewMatrix))');
      s.fragmentShader = cambia(cambia(s.fragmentShader, '#include <common>', '#include <common>\nuniform sampler2D uHojas; varying vec2 vH; varying vec3 vCol;'), '#include <map_fragment>', 'if (texture2D(uHojas, vH).a < .45) discard;');
    };
    return m;
  }
  const m = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 1, alphaToCoverage: true });
  return prepara(m, 'hojas', s => {
    comun(s, 'transpose(mat3(viewMatrix))');
    s.vertexShader = cambia(s.vertexShader, '#include <beginnormal_vertex>', `vec3 objectNormal = normalize(vec3(fuera.x * cos(giroT.x) - fuera.z * sin(giroT.x), fuera.y + .35, fuera.x * sin(giroT.x) + fuera.z * cos(giroT.x)));`);
    s.fragmentShader = cambia(cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}\nuniform sampler2D uHojas; varying vec2 vH; varying vec3 vCol;`), '#include <color_fragment>', `
vec4 ho = texture2D(uHojas, vH); float al = (ho.a - .42) / max(fwidth(ho.a), 1e-3) + .5; if (al < .15) discard;
diffuseColor = vec4(ho.rgb * 2. * vCol, clamp(al, 0., 1.));`), '#include <normal_fragment_begin>', '#include <normal_fragment_begin>\nnormal = normalize(vNormal);'), '#include <lights_fragment_end>', `
#include <lights_fragment_end>
#if NUM_DIR_LIGHTS > 0
{ // la hoja deja pasar el sol: a contraluz se enciende
  float tras = pow(max(dot(-geometryViewDir, directionalLights[0].direction), 0.), 3.) * .55 + .16;
  reflectedLight.directDiffuse += directionalLights[0].color * tras * diffuseColor.rgb * vec3(1.05, 1.15, .45) * ${Q.sombras ? 'max(.25, 1.)' : '1.'}; }
#endif
{ reflectedLight.directDiffuse += farolas(vMundo, inverseTransformDirection(normal, viewMatrix)) * BRDF_Lambert(material.diffuseColor); }
reflectedLight.directSpecular *= .3; reflectedLight.indirectSpecular *= .12;`);
  });
}

/** Troncos: el mismo grano que el resto, con el sitio de cada árbol en vez de una matriz. */
export function troncos(sombra = false) {
  const pone = /* glsl */`float ca = cos(giroT.x), sa = sin(giroT.x); vec3 transformed = vec3(position.x * ca - position.z * sa, position.y, position.x * sa + position.z * ca) * sitio.w + sitio.xyz;`;
  if (sombra) {
    const m = new THREE.MeshDepthMaterial();
    m.onBeforeCompile = s => { s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', '#include <common>\nattribute vec4 sitio; attribute vec2 giroT;'), '#include <begin_vertex>', pone); };
    return m;
  }
  return prepara(new THREE.MeshStandardMaterial({ roughness: .95 }), 'troncos', s => {
    s.vertexShader = cambia(cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${V_COMUN}\nattribute vec4 sitio, tinta; attribute vec2 giroT; varying vec3 vTinta; varying vec2 vEn;`), '#include <beginnormal_vertex>',
      'vec3 objectNormal = vec3(normal.x * cos(giroT.x) - normal.z * sin(giroT.x), normal.y, normal.x * sin(giroT.x) + normal.z * cos(giroT.x));'), '#include <begin_vertex>', `${pone}\nvTinta = tinta.rgb; vMundo = transformed; vEn = vec2(atan(normal.z, normal.x) * .32, position.y);`);
    s.fragmentShader = cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}\nvarying vec3 vTinta; varying vec2 vEn;`), '#include <color_fragment>', `
vec4 tx = texture(uSup, vec3(vEn / 1.8, 15.)); diffuseColor.rgb = lin(vTinta) * tx.r * 2.;`), '#include <lights_fragment_end>', FAR_LUZ);
  });
}

/** Árboles de lejos: una foto de cada especie plantada de cara a quien mira. */
export function lejanos() {
  const m = new THREE.MeshStandardMaterial({ roughness: 1, alphaToCoverage: true });
  return prepara(m, 'lejanos', s => {
    s.vertexShader = cambia(cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${V_COMUN}\nattribute vec4 sitio; attribute vec4 tipo; varying vec2 vH; varying float vAl, vTo;`), '#include <beginnormal_vertex>',
      'vec3 objectNormal = normalize(vec3(cameraPosition.x - sitio.x, 0., cameraPosition.z - sitio.z) * .004 + vec3(0., .9, 0.));'), '#include <begin_vertex>', `
vec3 ha = vec3(cameraPosition.x - sitio.x, 0., cameraPosition.z - sitio.z); float di = length(ha); vec3 la = vec3(ha.z, 0., -ha.x) / max(di, .1);
if (tipo.y > .5) la = -la;
float cre = smoothstep(uCerca - 9., uCerca, di);
vec3 transformed = sitio.xyz + (la * position.x * tipo.z + vec3(0., position.y * tipo.w, 0.)) * sitio.w * step(.01, cre);
vH = (vec2(mod(tipo.x, 4.), floor(tipo.x / 4.)) + vec2(position.x * .5 + .5, 1. - position.y) * .992 + .004) / 4.; vAl = cre; vTo = fract(sitio.x * .37 + sitio.z * .71); vMundo = transformed;`);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nuniform float uCerca;');
    s.uniforms.uCerca = m.userData.cerca;
    s.fragmentShader = cambia(cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}\nuniform sampler2D uLejos; varying vec2 vH; varying float vAl, vTo;`), '#include <color_fragment>', `
vec4 ho = texture2D(uLejos, vH); float al = (ho.a - .5) / max(fwidth(ho.a), 1e-3) + .5; if (al * vAl < .12) discard;
diffuseColor = vec4(pow(ho.rgb, vec3(.86)) * vec3(2.1, 2.05, 1.7) * mix(.82, 1.12, vTo), clamp(al, 0., 1.) * vAl);`), '#include <lights_fragment_end>', FAR_LUZ + 'reflectedLight.directSpecular *= .2; reflectedLight.indirectSpecular *= .1;');
  });
}

/** Personas: su foto de piel y ropa, con la luz de las farolas. */
export function persona(mapa) {
  const m = new THREE.MeshStandardMaterial({ map: mapa, roughness: .82 });
  return prepara(m, 'persona', s => {
    s.vertexShader = cambia(cambia(s.vertexShader, '#include <common>', `#include <common>\n${V_COMUN}`), '#include <skinning_vertex>', `#include <skinning_vertex>\n${mundoV(false)}`);
    s.fragmentShader = cambia(cambia(s.fragmentShader, '#include <common>', `#include <common>\n${COMUN}`), '#include <lights_fragment_end>', FAR_LUZ);
  });
}
