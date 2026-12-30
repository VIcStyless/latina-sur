// La pantalla, el cielo, el sol y la hora.
import * as THREE from 'three';
import { CSM } from '../lib/csm/CSM.js';
import { Sky } from '../lib/objects/Sky.js';
import { Q, lerp, suave, clamp } from './base.js';
import { U, taller } from './materiales.js';

export class Motor {
  constructor(lienzo) {
    const r = this.r = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, powerPreference: 'high-performance', stencil: false });
    r.toneMapping = THREE.ACESFilmicToneMapping;
    r.shadowMap.enabled = true;
    r.shadowMap.type = THREE.PCFShadowMap;
    r.info.autoReset = false;
    this.escena = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(62, 1, .22, 9000);
    this.escena.fog = new THREE.FogExp2(0xbfd0e0, .00021);
    this.sol = new THREE.Vector3(.4, .8, .2);
    this.csm = taller.csm = new CSM({ maxFar: Q.luz, cascades: Q.sombras, mode: 'practical', parent: this.escena, shadowMapSize: Q.mapaSombra, lightDirection: new THREE.Vector3(-.4, -.8, -.2), camera: this.cam, lightMargin: 220, lightFar: 900, shadowBias: -.00012 });
    for (const l of this.csm.lights) { l.shadow.normalBias = .035; l.shadow.radius = 2; }
    const cielo = this.cielo = new Sky();
    cielo.scale.setScalar(8000); cielo.frustumCulled = false;
    const u = cielo.material.uniforms;
    u.turbidity.value = 3.2; u.rayleigh.value = 1.5; u.mieCoefficient.value = .004; u.mieDirectionalG.value = .82;
    u.cloudCoverage.value = .42; u.cloudDensity.value = .5; u.cloudElevation.value = .45; u.cloudScale.value = .00022;
    // a ras de horizonte el cielo se funde con la calima, que es el mismo color al que tiende todo lo lejano
    u.uCalima = { value: new THREE.Color(.7, .8, .9) };
    cielo.material.fragmentShader = 'uniform vec3 uCalima;\n' + cielo.material.fragmentShader.replace('#include <colorspace_fragment>', '#include <colorspace_fragment>\ngl_FragColor.rgb = mix(gl_FragColor.rgb, uCalima, pow(1. - clamp(direction.y / .16, 0., 1.), 2.6));');
    this.escena.add(cielo);
    // para los reflejos y la luz del cielo: el mismo cielo, sin disco solar y con un suelo que devuelve algo de luz
    this.eEnv = new THREE.Scene();
    this.cEnv = new Sky(); this.cEnv.scale.setScalar(900);
    this.cEnv.material.uniforms.showSunDisc.value = 0;
    // menos azul y sin el cerco del sol, que ya lo pone la luz de verdad
    this.cEnv.material.fragmentShader = this.cEnv.material.fragmentShader.replace(/gl_FragColor = vec4\( *texColor, 1\.0 *\);/, 'texColor = min(texColor, vec3(7.)); gl_FragColor = vec4((mix(vec3(dot(texColor, vec3(.35, .5, .15))), texColor, .62) + uBase) * uEsc, 1.0);');
    for (const k of ['turbidity', 'rayleigh', 'mieCoefficient', 'mieDirectionalG', 'cloudCoverage', 'cloudDensity', 'cloudElevation', 'cloudScale', 'sunPosition']) this.cEnv.material.uniforms[k] = u[k];
    this.cEnv.material.fragmentShader = 'uniform float uEsc; uniform vec3 uBase;\n' + this.cEnv.material.fragmentShader;
    Object.assign(this.cEnv.material.uniforms, { uEsc: { value: 1 }, uBase: { value: new THREE.Vector3() } });
    this.ojo = new THREE.PerspectiveCamera(9, 1, .1, 2000); this.vista = new THREE.WebGLRenderTarget(4, 4); this.puntos = new Uint8Array(64); this.calima = new THREE.Color(.7, .8, .9);
    this.suelo = new THREE.Mesh(new THREE.CircleGeometry(800, 24).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xffffff }));
    this.suelo.position.y = -12;
    this.eEnv.add(this.cEnv, this.suelo);
    this.pmrem = new THREE.PMREMGenerator(r);
    this.estrellas = this.haceEstrellas(); this.escena.add(this.estrellas);
    this.hora = 11.5; this.corre = 1 / 150; this.lluvia = 0; this.ultimo = -99;
    this.mide(); addEventListener('resize', () => this.mide());
  }
  mide() {
    const w = innerWidth, h = innerHeight;
    this.r.setPixelRatio(Math.min(devicePixelRatio, Q.movil ? 2 : 1.5) * Q.escala * (this.apura || 1));
    this.r.setSize(w, h, false);
    this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); this.csm.updateFrustums();
  }
  haceEstrellas() {
    const n = 900, p = new Float32Array(n * 3);
    let s = 7; const az = () => (s = (s * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < n; i++) { const a = az() * 6.283, y = az() * .95 + .05, r = Math.sqrt(1 - y * y); p.set([Math.cos(a) * r * 6000, y * 6000, Math.sin(a) * r * 6000], i * 3); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3));
    const e = new THREE.Points(g, new THREE.PointsMaterial({ size: 1.5, sizeAttenuation: false, color: 0xcdd8ff, transparent: true, opacity: 0, fog: false, depthWrite: false })); e.frustumCulled = false;
    return e;
  }
  /** Dónde está el sol en Madrid a esa hora, a mediados de junio. */
  static sol(hora) {
    const H = (hora - 14.25) * Math.PI / 12, dec = 23.2 * Math.PI / 180, lat = 40.39 * Math.PI / 180;
    const alto = Math.asin(Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(H));
    const az = Math.atan2(-Math.sin(H) * Math.cos(dec), Math.cos(lat) * Math.sin(dec) - Math.sin(lat) * Math.cos(dec) * Math.cos(H));
    return new THREE.Vector3(Math.sin(az) * Math.cos(alto), Math.sin(alto), -Math.cos(az) * Math.cos(alto));
  }
  actualiza(dt) {
    this.hora = (this.hora + dt * this.corre + 24) % 24;
    const s = this.sol = Motor.sol(this.hora), alto = Math.asin(s.y) * 57.3;
    const noche = 1 - suave(-7, 5, alto), dia = suave(-3, 14, alto), dorado = suave(-4, 3, alto) * (1 - suave(6, 24, alto));
    U.uNoche.value = noche; U.uReloj.value += dt; U.uMoja.value += (this.lluvia - U.uMoja.value) * Math.min(1, dt * .25); U.uSeco.value = this.seco || 0;
    this.cEnv.material.uniforms.uBase.value.set(.030, .034, .050).multiplyScalar(noche);
    const u = this.cielo.material.uniforms, nub = lerp(1, .32, this.lluvia);
    u.sunPosition.value.copy(s).multiplyScalar(1000); u.time.value = this.cEnv.material.uniforms.time.value = U.uReloj.value;
    u.rayleigh.value = lerp(1.35, 2.4, dorado); u.turbidity.value = lerp(3, 7, dorado) + this.lluvia * 6; u.cloudCoverage.value = lerp(.42, .85, this.lluvia); u.cloudDensity.value = lerp(.5, .9, this.lluvia);
    // de noche manda la luna, enfrente del sol y mucho más floja
    const luna = noche > .93, d = luna ? new THREE.Vector3(-s.x, Math.max(.45, -s.y), -s.z).normalize() : s.clone();
    if (d.y < .03) { d.y = .03; d.normalize(); }
    this.csm.lightDirection.copy(d).negate();
    const fuerza = luna ? .16 * suave(.93, 1, noche) : 12.5 * suave(-1.5, 14, alto) * nub;
    for (const l of this.csm.lights) { l.intensity = fuerza; l.color.setRGB(luna ? .55 : 1, luna ? .68 : lerp(.95, .58, dorado), luna ? 1 : lerp(.88, .28, dorado)); }
    // el ojo se abre según cae el sol; ya de noche manda la luz de las farolas
    this.r.toneMappingExposure = lerp(lerp(.38, 1.25, 1 - suave(-2, 17, alto)), 1.05, suave(.55, 1, noche)) * lerp(1, 1.25, this.lluvia * dia);
    const f = this.escena.fog;
    Motor.revela(this.calima, this.r.toneMappingExposure, this.lejos ||= new THREE.Color()); f.color.lerp(this.lejos, 1 - Math.exp(-dt * 3)); f.color.getRGB(u.uCalima.value, THREE.SRGBColorSpace); f.density = lerp(.00020, .0007, this.lluvia);
    this.estrellas.material.opacity = suave(.8, 1, noche) * (1 - this.lluvia); this.estrellas.position.copy(this.cam.position); this.cielo.position.copy(this.cam.position);
    this.suelo.material.color.setRGB(1.25, 1.08, .88).multiplyScalar(lerp(.012, 1, dia) * nub);
    if (Math.abs(this.hora - this.ultimo) > .06 || this.ultimoMoja !== this.lluvia) {
      this.ultimo = this.hora; this.ultimoMoja = this.lluvia;
      const viejo = this.env;
      this.env = this.pmrem.fromScene(this.eEnv, 0, .1, 2000); viejo?.dispose();
      this.escena.environment = this.env.texture;
      this.mideCalima(noche);
    }
    this.escena.environmentIntensity = lerp(lerp(.42, 1.7, 1 - suave(-1, 34, alto)), 1.5, noche) * lerp(1, 1.1, this.lluvia);
    this.noche = noche; this.dia = dia;
  }
  /** El color de la lejanía es el del cielo a ras de horizonte: se mira a los cuatro lados y se hace la media. */
  mideCalima(noche) {
    const u = this.cEnv.material.uniforms, r = this.r, tm = r.toneMapping, c = [0, 0, 0], v = r.getRenderTarget();
    u.uEsc.value = .2; r.toneMapping = THREE.NoToneMapping; this.suelo.visible = false;
    for (let k = 0; k < 4; k++) {
      this.ojo.rotation.set(.045, k * Math.PI / 2 + .6, 0, 'YXZ'); r.setRenderTarget(this.vista); r.render(this.eEnv, this.ojo);
      r.readRenderTargetPixels(this.vista, 0, 0, 4, 4, this.puntos);
      for (let i = 0; i < 64; i += 4) for (let j = 0; j < 3; j++) c[j] += this.puntos[i + j] / 255 / 64 / .2;
    }
    u.uEsc.value = 1; r.toneMapping = tm; this.suelo.visible = true; r.setRenderTarget(v);
    this.calima.setRGB(c[0], c[1], c[2], THREE.LinearSRGBColorSpace); if (noche > .5) this.calima.add(new THREE.Color().setRGB(.02, .016, .012));
    if (this.primera !== true) { this.primera = true; Motor.revela(this.calima, this.r.toneMappingExposure, this.escena.fog.color); }
  }
  /** El mismo revelado (ACES) que hace la tarjeta con todo lo demás: three.js pone la niebla después, sin él, y se notaba el corte con el cielo. */
  static revela(c, exposicion, sale) {
    const k = exposicion / .6, r = c.r * k, g = c.g * k, b = c.b * k, f = v => (v * (v + .0245786) - .000090537) / (v * (.983729 * v + .4329510) + .238081);
    const x = f(.59719 * r + .35458 * g + .04823 * b), y = f(.076 * r + .90834 * g + .01566 * b), z = f(.0284 * r + .13383 * g + .83777 * b);
    return sale.setRGB(clamp(1.60475 * x - .53108 * y - .07367 * z, 0, 1), clamp(-.10208 * x + 1.10813 * y - .00605 * z, 0, 1), clamp(-.00327 * x - .07276 * y + 1.07602 * z, 0, 1), THREE.LinearSRGBColorSpace);
  }
  pinta() {
    this.cam.updateMatrixWorld(); this.csm.update();
    this.r.info.reset(); this.r.render(this.escena, this.cam);
  }
  /** Si va a tirones, baja la nitidez poco a poco; si sobra, la recupera. */
  vigila(ms) {
    if (ms > 250) return;      // una pestaña tapada o un parón al cargar no dicen nada de la gráfica
    this.media = lerp(this.media || 16, ms, .04);
    if ((this.espera = (this.espera || 0) - ms) > 0) return;
    const a = this.apura || 1, n = this.media > 24 && a > .55 ? a - .1 : this.media < 14 && a < 1 ? a + .05 : a;
    if (n !== a) { this.apura = clamp(n, .55, 1); this.mide(); }
    this.espera = 1500;
  }
}
