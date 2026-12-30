// Aparte del hilo del juego: descomprime una celda y prepara la rejilla con la que se choca.
// No importa nada a propósito: la página lo carga como texto, para que funcione igual en la web y dentro de la aplicación del móvil.
const LADO = 2, TIPO = { f4: Float32Array, u2: Uint16Array, i2: Int16Array, u1: Uint8Array, i1: Int8Array, u4: Uint32Array, i4: Int32Array };
async function abre(gz) {
  const b = await new Response(new Blob([gz]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(), n = new DataView(b).getUint32(0, true), d = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), a = {};
  for (const k in d.a) { const [i, t, c] = d.a[k]; a[k] = new TIPO[t](b, 4 + n + i, c); }
  return { meta: d.meta, a };
}

// Triángulos de los grupos que paran, en metros del mundo, y por cada cuadro de 2 m la lista de los que lo tocan
function rejilla(d, grupos) {
  const { o, s } = d.meta, a = d.a;
  let n = 0;
  for (const g of grupos) if (a[g + 'i']) n += a[g + 'i'].length / 3;
  if (!n) return null;
  const tri = new Float32Array(n * 9), mat = new Uint8Array(n);
  let k = 0, x0 = 1e9, z0 = 1e9, x1 = -1e9, z1 = -1e9;
  for (const g of grupos) {
    const p = a[g + 'p'], ix = a[g + 'i'];
    if (!ix) continue;
    for (let i = 0; i < ix.length; i += 3, k++) {
      for (let j = 0; j < 3; j++) {
        const v = ix[i + j] * 4, x = p[v] * s + o[0], z = p[v + 2] * s + o[2];
        tri[k * 9 + j * 3] = x; tri[k * 9 + j * 3 + 1] = p[v + 1] * s + o[1]; tri[k * 9 + j * 3 + 2] = z;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (z < z0) z0 = z; if (z > z1) z1 = z;
      }
      mat[k] = g === 'w' ? 250 : p[ix[i] * 4 + 3];
    }
  }
  x0 = Math.floor(x0 / LADO) * LADO; z0 = Math.floor(z0 / LADO) * LADO;
  const nx = Math.floor((x1 - x0) / LADO) + 1, nz = Math.floor((z1 - z0) / LADO) + 1, ini = new Uint32Array(nx * nz + 1);
  const cada = f => {
    for (let t = 0; t < n; t++) {
      const i = t * 9;
      const a0 = Math.floor((Math.min(tri[i], tri[i + 3], tri[i + 6]) - x0 - .02) / LADO), a1 = Math.floor((Math.max(tri[i], tri[i + 3], tri[i + 6]) - x0 + .02) / LADO);
      const b0 = Math.floor((Math.min(tri[i + 2], tri[i + 5], tri[i + 8]) - z0 - .02) / LADO), b1 = Math.floor((Math.max(tri[i + 2], tri[i + 5], tri[i + 8]) - z0 + .02) / LADO);
      for (let z = Math.max(0, b0); z <= Math.min(nz - 1, b1); z++) for (let x = Math.max(0, a0); x <= Math.min(nx - 1, a1); x++) f(z * nx + x, t);
    }
  };
  cada(c => ini[c + 1]++);
  for (let i = 0; i < nx * nz; i++) ini[i + 1] += ini[i];
  const pon = ini.slice(), lista = new Uint32Array(ini[nx * nz]);
  cada((c, t) => { lista[pon[c]++] = t; });
  return { x0, z0, nx, nz, x1, z1, ini, lista, tri, mat };
}

// Una matriz por copia, ya en el mundo, para no volver a calcularlas
function copias(d) {
  const { grupos, oi } = d.meta, { ip, is, ia } = d.a;
  if (!ip) return null;
  const n = ip.length / 4, m = new Float32Array(n * 16), dato = new Uint8Array(n * 2);
  for (let i = 0; i < n; i++) {
    const g = -ip[i * 4 + 3] / 65536 * Math.PI * 2, c = ia[i] / 100 * Math.PI / 180, cg = Math.cos(g), sg = Math.sin(g), cc = Math.cos(c), sc = Math.sin(c);
    const sx = is[i * 4] / 1e6, sz = is[i * 4 + 1] / 1e6, sy = is[i * 4 + 2] / 1e6, k = i * 16;
    m[k] = cg * cc * sx; m[k + 1] = sc * sx; m[k + 2] = -sg * cc * sx;
    m[k + 4] = -cg * sc * sy; m[k + 5] = cc * sy; m[k + 6] = sg * sc * sy;
    m[k + 8] = sg * sz; m[k + 10] = cg * sz;
    m[k + 12] = ip[i * 4] * .01 + oi[0]; m[k + 13] = ip[i * 4 + 1] * .01 + oi[1]; m[k + 14] = ip[i * 4 + 2] * .01 + oi[2]; m[k + 15] = 1;
    dato[i * 2] = is[i * 4 + 3] & 255; dato[i * 2 + 1] = is[i * 4 + 3] >> 8;
  }
  return { grupos, m, dato };
}

onmessage = async ({ data: { id, gz, choca, solo } }) => {
  try {
    const d = await abre(gz);
    if (solo) { const red = rejilla(d, choca); postMessage({ id, red }, red ? ['ini', 'lista', 'tri', 'mat'].map(k => red[k].buffer) : []); return; }
    const red = choca ? rejilla(d, choca) : null, cop = copias(d);
    delete d.a.ip; delete d.a.is; delete d.a.ia;
    const cajas = {};                            // lo que ocupa cada malla, en sus propias unidades
    for (const g of ['c', 's', 'm', 'g', 'k', 'w']) {
      const p = d.a[g + 'p']; if (!p) continue;
      let a0 = 65535, a1 = 65535, a2 = 65535, b0 = 0, b1 = 0, b2 = 0;
      for (let i = 0; i < p.length; i += 4) { const x = p[i], y = p[i + 1], z = p[i + 2]; if (x < a0) a0 = x; if (x > b0) b0 = x; if (y < a1) a1 = y; if (y > b1) b1 = y; if (z < a2) a2 = z; if (z > b2) b2 = z; }
      cajas[g] = [a0, a1, a2, b0, b1, b2];
    }
    const manda = new Set();
    for (const k in d.a) manda.add(d.a[k].buffer);
    if (red) for (const k of ['ini', 'lista', 'tri', 'mat']) manda.add(red[k].buffer);
    if (cop) { manda.add(cop.m.buffer); manda.add(cop.dato.buffer); }
    postMessage({ id, meta: d.meta, a: d.a, red, cop, cajas }, [...manda]);
  } catch (e) { postMessage({ id, error: String(e) }); }
};
