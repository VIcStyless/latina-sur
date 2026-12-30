// Lee los ficheros .bin que deja Herramientas/web/exporta.py: gzip, una cabecera JSON y tablas de números.
const TIPO = { f4: Float32Array, u2: Uint16Array, i2: Int16Array, u1: Uint8Array, i1: Int8Array, u4: Uint32Array, i4: Int32Array };
export async function bin(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  const b = await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const n = new DataView(b).getUint32(0, true), d = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), a = {};
  for (const k in d.a) { const [i, t, c] = d.a[k]; a[k] = new TIPO[t](b, 4 + n + i, c); }
  return { meta: d.meta, a };
}
