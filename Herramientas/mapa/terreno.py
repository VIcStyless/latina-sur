"""Terreno del juego a 50 cm: el suelo que ve el vuelo de 2023, completado con cotas de la cartografia donde lo tapan arboles, coches...

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/terreno.py

El MDT de 2023 no es una medida: es una malla de triangulos hecha con las propias cotas de la cartografia 1:1000 (coincide con ellas
al centimetro). Entre ellas estan las de muros, vallas y setos, que van por arriba, asi que levanta monticulos donde no los hay. Aqui
solo sirve para saber que parte de lo que ve el vuelo (el modelo de superficies, MDS, a 10 cm) es suelo:

  1. MDS a 50 cm con un percentil bajo de sus 25 pixeles, y su rugosidad.
  2. Diferencia con el MDT en suelo liso, por bloques de 8 m y luego de 2 m: corrige la malla sin fiarse de ella.
  3. Es suelo lo liso que queda pegado a esa malla corregida.
  4. Lo tapado sale de los puntos de campo (levantamientos topograficos) y de las lineas de la cartografia que van a ras de suelo
     (aceras, bordillos, sendas, curvas de nivel, escaleras), unidos como una membrana que no atraviesa los muros (membrana.py).

El error que se publica se mide en puntos de campo apartados: uno de cada cinco bloques de 20 m se deja fuera, se rehace el terreno sin
el y se compara ahi. Donde el vuelo ve el suelo, los puntos solo quitan el sesgo comun del vuelo.

Salida en Datos/procesados: terreno_50cm.tif, suelo_visto_50cm.tif (1 = medido, 0 = deducido), cimas_50cm.tif (parte alta de lo que hay: copas, setos) y resultados/terreno.json
"""
from __future__ import annotations

import concurrent.futures as cf
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
import rasterio.features
import shapely
from osgeo import gdal
from scipy import ndimage

import comun as c
import viaducto
from membrana import cortes, superficie
from rasters import ruta

gdal.UseExceptions()
PASO, FINO = 0.5, 0.1
K = round(PASO / FINO)
PROCESOS = 8
RUGOSO = 0.10                    # metros entre los pixeles bajos y altos de 50 x 50 cm: por encima no es suelo liso
SOBRE, BAJO = 0.15, 0.35         # lo que el suelo puede quedar por encima y por debajo de la malla corregida
DISCREPA = 4.0                   # un punto topografico a mas de esto de la superficie es de otra cosa (un muro, un tablero)
ACERA_ALTA = 0.13                # lo que levanta de media una acera sobre su calzada
PESO = {"visto": 1.0, "punto": 3.0, "linea": 1.0}       # frente a la tension de la membrana, que vale 1
CARTO = "cartografia.gpkg"
A_RAS = ("03_acera_isleta_l", "03_acera_p", "03_acera_nivel_p", "03_isleta_p", "03_bordillo_l", "03_vado_p", "03_aparcamiento_l", "03_camino_senda_via_pecuaria_l",
         "03_rampa_l", "03_adoquinado_l", "03_barbacana_l", "03_carretera_l", "03_autopista_autovia_l", "04_curva_nivel_l", "04_curva_nivel_directora_l",
         "04_curva_nivel_depresion_normal_l", "04_punto_acotado_pt", "04_talud_pie_l", "04_talud_cabeza_l", "06_carril_bici_p", "07_zona_ajardinada_p",
         "07_zona_juegos_infantiles_p", "07_pista_deportiva_p", "07_pista_deportiva_decorativa_l", "07_jardinera_l", "07_alcorque_l", "07_huerto_urbano_p",
         "07_area_canina_p", "01_escalera_l")
SOBRESALE = ("01_muro_contencion_l", "01_muro_pared_tapia_l", "01_alambrada_l", "01_verja_l", "01_valla_l", "01_barandilla_l", "07_seto_l",
             "01_cerramiento_sin_especificar_l", "01_edificio_fachada_l", "01_puente_obra_l", "01_pasarela_l")
MUROS = ("01_muro_contencion_l", "01_muro_pared_tapia_l", "18_muro_tunel_l")      # lo que separa dos alturas de terreno


def marco() -> tuple[float, float, float, float]:
    """Rectangulo de celdas enteras que cubre el ambito."""
    return tuple(float(v) for v in c.celdas().total_bounds)


def bloques_mds(tarea: tuple[str, tuple]) -> tuple[tuple[int, int], np.ndarray, np.ndarray, np.ndarray] | None:
    """Percentil 20, rugosidad (p90 - p10) y percentil 95 del MDS en cada cuadro de 50 cm de una hoja, recortado al marco."""
    hoja, (x0, y0, x1, y1) = tarea
    gdal.SetCacheMax(256 << 20)
    a, b, d, e = c.caja_hoja(hoja).bounds
    a, b, d, e = max(a, x0), max(b, y0), min(d, x1), min(e, y1)
    if d <= a or e <= b:
        return None
    ds = gdal.Open(ruta("mds", hoja))
    filas, columnas = round((e - b) / PASO), round((d - a) / PASO)
    bajo, rugoso, alto = (np.full((filas, columnas), np.nan, np.float32) for _ in range(3))
    tramo = 200
    for f in range(0, filas, tramo):
        h = min(tramo, filas - f)
        z = gdal.Warp("", ds, format="MEM", outputBounds=(a, e - (f + h) * PASO, d, e - f * PASO), xRes=FINO, yRes=FINO, resampleAlg="near",
                      dstNodata=float("nan"), outputType=gdal.GDT_Float32).ReadAsArray()
        v = z.reshape(h, K, columnas, K).swapaxes(1, 2).reshape(h, columnas, K * K)
        v = np.partition(v, (2, 5, 22, 23), axis=2)
        bajo[f:f + h], rugoso[f:f + h], alto[f:f + h] = v[:, :, 5], v[:, :, 22] - v[:, :, 2], v[:, :, 23]
    return (round((y1 - e) / PASO), round((a - x0) / PASO)), bajo, rugoso, alto


def cuantil(v: np.ndarray, vale: np.ndarray, k: int, q: float, minimo: float) -> tuple[np.ndarray, np.ndarray]:
    """Cuantil q de los valores validos de cada bloque de k x k; el bloque cuenta si tiene al menos esa fraccion de validos."""
    f, g = v.shape[0] // k, v.shape[1] // k
    b = np.where(vale, v, np.nan)[:f * k, :g * k].reshape(f, k, g, k).swapaxes(1, 2).reshape(f, g, k * k)
    b = np.sort(b, axis=2)                                   # los NaN quedan al final
    n = np.isfinite(b).sum(2)
    r = np.take_along_axis(b, np.maximum(0, (q * (n - 1)).astype(int))[:, :, None], 2)[:, :, 0]
    return r, n >= minimo * k * k


def rellena(v: np.ndarray, vale: np.ndarray) -> np.ndarray:
    """Completa los huecos promediando a escalas cada vez mayores: junto al borde del hueco manda el borde."""
    s, w = np.where(vale, v, 0).astype(np.float32), vale.astype(np.float32)
    niveles = []
    while min(s.shape) > 2:
        niveles.append((s, w))
        p = [(0, s.shape[0] % 2), (0, s.shape[1] % 2)]
        a, b = np.pad(s * w, p), np.pad(w, p)
        suma = lambda m: m[0::2, 0::2] + m[1::2, 0::2] + m[0::2, 1::2] + m[1::2, 1::2]
        n, t = suma(b), suma(a)
        s, w = np.where(n > 0, t / np.maximum(n, 1e-6), 0).astype(np.float32), np.minimum(n, 1).astype(np.float32)
    x = s
    for s, w in reversed(niveles):
        x = np.repeat(np.repeat(x, 2, 0), 2, 1)[:s.shape[0], :s.shape[1]]
        x = ndimage.uniform_filter(x, 3, mode="nearest")
        x = w * s + (1 - w) * x
    return x


def amplia(m: np.ndarray, k: int, forma: tuple[int, int]) -> np.ndarray:
    """De bloques de k x k a pixeles, con interpolacion bilineal entre centros."""
    f = (np.arange(forma[0]) + .5) / k - .5
    g = (np.arange(forma[1]) + .5) / k - .5
    f0, g0 = np.clip(np.floor(f).astype(int), 0, m.shape[0] - 2), np.clip(np.floor(g).astype(int), 0, m.shape[1] - 2)
    tf, tg = np.clip(f - f0, 0, 1).astype(np.float32)[:, None], np.clip(g - g0, 0, 1).astype(np.float32)[None, :]
    filas = m[f0] * (1 - tf) + m[f0 + 1] * tf
    return filas[:, g0] * (1 - tg) + filas[:, g0 + 1] * tg


def quema(capas: list[tuple[str, str]], forma: tuple[int, int], t, margen: float = 0.0) -> np.ndarray:
    """Pixeles que tocan los poligonos de esas capas, engordados 'margen' metros."""
    g = np.concatenate([gpd.read_file(c.PROCESADOS / f, layer=capa).geometry.values for f, capa in capas])
    g = shapely.force_2d(g)
    return rasterio.features.rasterize(shapely.buffer(g, margen) if margen else g, forma, transform=t, all_touched=True, dtype=np.uint8).astype(bool)


def puntos_de_campo(forma: tuple[int, int], t) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cotas topograficas fuera de los edificios: x, y, z, y su fila y columna en la rejilla."""
    p = shapely.get_coordinates(gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="04_punto_campo_pt").geometry.values, include_z=True)
    k, f = ~t * (p[:, 0], p[:, 1])
    f, k = np.floor(f).astype(int), np.floor(k).astype(int)
    ok = (p[:, 2] > 500) & (f >= 0) & (f < forma[0]) & (k >= 0) & (k < forma[1])
    edif = shapely.make_valid(shapely.force_2d(gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="01_edificio_p").geometry.values))
    ok[np.unique(shapely.STRtree(edif).query(shapely.points(p[:, :2]), predicate="within")[0])] = False
    return p[ok], f[ok], k[ok]


def a_ras(forma: tuple[int, int], t, edificio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cota media en cada pixel de las lineas que van a ras de suelo, y donde la hay. Se descartan junto a lo que sobresale: ahi la linea
    puede compartir vertices con el muro y llevar la cota de arriba."""
    with cf.ThreadPoolExecutor(8) as hilos:
        capas = list(hilos.map(lambda k: gpd.read_file(c.PROCESADOS / CARTO, layer=k).geometry.values, A_RAS))
    alto = quema([(CARTO, k) for k in SOBRESALE], forma, t, .8)
    suma, n = np.zeros(forma, np.float64), np.zeros(forma, np.float32)
    for capa, g in zip(A_RAS, capas):
        g = shapely.get_parts(np.where(shapely.get_dimensions(g) == 2, shapely.boundary(g), g))
        lineas = shapely.get_dimensions(g) == 1
        p = np.concatenate([shapely.get_coordinates(x, include_z=True) for x in (shapely.segmentize(g[lineas], PASO), g[~lineas])])
        k, f = (np.floor(v).astype(int) for v in ~t * (p[:, 0], p[:, 1]))
        ok = (p[:, 2] > 500) & (p[:, 2] < 800) & (f >= 0) & (k >= 0) & (f < forma[0]) & (k < forma[1])
        p, f, k = p[ok], f[ok], k[ok]
        ok = ~edificio[f, k] & ((capa == "01_escalera_l") | ~alto[f, k])
        np.add.at(suma, (f[ok], k[ok]), p[ok, 2])
        np.add.at(n, (f[ok], k[ok]), 1)
    return np.where(n > 0, suma / np.maximum(n, 1), 0).astype(np.float32), n > 0


def sesgo_local(d: np.ndarray, vale: np.ndarray, radio: float = 12.0) -> np.ndarray:
    """Media de d alrededor de cada pixel: cada campana de cartografia tiene su propio desfase con el vuelo."""
    m = 4                                        # basta con bloques de 2 m
    junta = lambda v: np.add.reduceat(np.add.reduceat(np.where(vale, v, 0).astype(np.float32), np.arange(0, d.shape[0], m), 0), np.arange(0, d.shape[1], m), 1)
    a, b = (ndimage.gaussian_filter(junta(v), radio / PASO / m, truncate=2.5) for v in (d, np.ones_like(d)))
    bien = b > 1e-2
    return amplia(rellena(np.where(bien, a / np.maximum(b, 1e-6), 0), bien), m, d.shape)

def resume(d: np.ndarray) -> dict:
    d = d[np.isfinite(d)]
    a = np.abs(d)
    return {"puntos": int(d.size), "mediana_m": round(float(np.median(d)), 3)} | {
        f"p{p}_abs_m": round(float(np.percentile(a, p)), 3) for p in (50, 90, 95)} | {
        "a_menos_de_25cm_pct": round(float((a < .25).mean() * 100), 1), "a_mas_de_50cm_pct": round(float((a > .5).mean() * 100), 2),
        "a_mas_de_1m_pct": round(float((a > 1).mean() * 100), 2)} if d.size else {"puntos": 0}


def completa(grupo, vuelo: np.ndarray, visto: np.ndarray, p: np.ndarray, f: np.ndarray, k: np.ndarray, forma, t) -> tuple[np.ndarray, dict]:
    """Terreno entero a partir de lo que ve el vuelo, los puntos de campo y las lineas a ras de suelo. Devuelve tambien su error."""
    with cf.ThreadPoolExecutor(4) as hilos:
        a = hilos.submit(quema, [(CARTO, "01_edificio_p")], forma, t)
        b = hilos.submit(quema, [(CARTO, "03_acera_p"), (CARTO, "03_isleta_p")], forma, t)
        v = hilos.submit(quema, [("callejero.gpkg", "viales")], forma, t)
        m = hilos.submit(lambda: cortes(np.concatenate([gpd.read_file(c.PROCESADOS / CARTO, layer=n).geometry.values for n in MUROS]), forma, t))
        edificio, acera, via, (der, aba) = a.result(), b.result(), v.result(), m.result()
    acera &= ~edificio
    via &= ~acera
    alta = np.where(acera, np.float32(ACERA_ALTA), np.float32(0))        # todo se calcula al nivel de la calzada: el bordillo no es un desnivel
    dentro = rasterio.features.rasterize([c.ambito()], forma, transform=t, dtype=np.uint8).astype(bool)
    ambito = dentro[f, k]
    sesgo = float(np.median((vuelo[f, k] - p[:, 2])[visto[f, k] & ambito]))
    z = np.where(visto, vuelo - alta - sesgo, 0).astype(np.float32)
    linea, hay = a_ras(forma, t, edificio)
    linea -= np.where(acera, np.float32(ACERA_ALTA / 2), 0)              # el borde de la acera se dibuja unas veces arriba y otras abajo
    junto = hay & visto & (np.abs(linea - z) < .6)
    linea -= sesgo_local(linea - z, junto)
    zona = ndimage.binary_dilation(dentro[::16, ::16], iterations=4).repeat(16, 0).repeat(16, 1)[:forma[0], :forma[1]]

    def une(usa):
        suma, n = np.zeros(forma, np.float32), np.zeros(forma, np.float32)
        np.add.at(suma, (f[usa], k[usa]), (p[usa, 2] - alta[f[usa], k[usa]]).astype(np.float32))
        np.add.at(n, (f[usa], k[usa]), 1)
        punto = (n > 0) & ~visto
        d = np.where(visto, z, np.where(punto, suma / np.maximum(n, 1), linea)).astype(np.float32)
        sabe = (visto | punto | hay) & ~edificio
        base = rellena(np.where(sabe, d, 0), sabe).astype(np.float32)
        w = np.where(visto, PESO["visto"], np.where(punto, PESO["punto"], np.where(hay, PESO["linea"], 0))).astype(np.float32)
        return superficie(grupo, base, d, w, der, aba, edificio, zona) + alta

    _, b = np.unique(np.floor(p[:, 0] / 20).astype(np.int64) * 1_000_003 + np.floor(p[:, 1] / 20).astype(np.int64), return_inverse=True)
    fuera = (np.random.default_rng(5).integers(0, 5, b.max() + 1) == 0)[b]
    with cf.ThreadPoolExecutor(2) as hilos:
        r, e = hilos.map(une, (np.ones(len(p), bool), ~fuera))
    e = e[f, k] - p[:, 2]
    prueba = fuera & ambito & ~visto[f, k]
    error = {"sesgo_del_vuelo_m": round(sesgo, 3), "suelo_visto": resume((vuelo[f, k] - sesgo - p[:, 2])[ambito & visto[f, k]]), "suelo_tapado": resume(e[prueba])}
    return r, error | {f"tapado_{n}": resume(e[prueba & m[f, k]]) for n, m in (("calzada", via), ("acera", acera), ("resto", ~via & ~acera))}


def main() -> int:
    t0 = time.monotonic()
    aviso = lambda texto: print(f"{texto}   {time.monotonic() - t0:.0f} s", flush=True)
    x0, y0, x1, y1 = marco()
    forma = (round((y1 - y0) / PASO), round((x1 - x0) / PASO))
    t = rasterio.transform.from_origin(x0, y1, PASO, PASO)
    with rasterio.open(c.PROCESADOS / "mdt_50cm.tif") as f:
        malla = f.read(1, window=rasterio.windows.from_bounds(x0, y0, x1, y1, f.transform), boundless=True, fill_value=np.nan)
    s, rugoso, cimas = (np.full(forma, np.nan, np.float32) for _ in range(3))
    with cf.ProcessPoolExecutor(min(PROCESOS, os.cpu_count() or 1)) as grupo:
        for r in grupo.map(bloques_mds, [(h, (x0, y0, x1, y1)) for h in c.hojas()]):
            if r:
                (f, g), *trozos = r
                for m, a in zip((s, rugoso, cimas), trozos):
                    m[f:f + a.shape[0], g:g + a.shape[1]] = a
    aviso(f"MDS leido, {forma[1]} x {forma[0]} pixeles")

    # Lo que se sabe que no es suelo: edificios, porches y laminas de agua
    tapado = quema([("cartografia.gpkg", k) for k in ("01_edificio_p", "01_porche_caseta_cobertizo_p", "01_marquesina_p", "01_marquesina_bus_p", "01_quiosco_obra_p")], forma, t, .5)
    agua = quema([("cartografia.gpkg", k) for k in ("05_estanque_p", "05_piscina_p", "02_monumento_estatua_fuente_ornamental_p")], forma, t)
    hay = np.isfinite(s) & np.isfinite(malla)
    malla = rellena(malla, np.isfinite(malla))
    liso = hay & ~tapado & ~agua & (rugoso < RUGOSO)

    # Malla corregida, de lo grueso a lo fino. Se toma un cuantil bajo porque lo que estorba siempre esta por encima
    d = s - malla
    b, bien = cuantil(d, liso & (d > -2.5) & (d < 1.5), 16, .25, .08)
    vecinos = ndimage.generic_filter(np.where(bien, b, np.nan), np.nanmedian, 5, mode="nearest")
    bien &= np.abs(b - vecinos) < .6
    corregida = malla + amplia(ndimage.uniform_filter(rellena(b, bien), 3, mode="nearest"), 16, forma)
    aviso("malla corregida a 8 m")
    d = s - corregida
    b, bien = cuantil(d, liso & (np.abs(d) < .5), 4, .3, .2)
    corregida += amplia(rellena(b, bien), 4, forma)
    aviso("malla corregida a 2 m")

    d = s - corregida
    suelo = liso & (d < SOBRE) & (d > -BAJO)
    objeto = hay & (d > .3)
    suelo &= ~ndimage.binary_dilation(objeto)                 # el borde de un coche o de un seto mezcla las dos alturas
    trozos, n = ndimage.label(suelo)
    suelo &= np.bincount(trozos.ravel(), minlength=n + 1)[trozos] >= 8        # menos de 2 m2 suelto no es fiable
    p, fp, kp = puntos_de_campo(forma, t)
    aviso(f"suelo visto en el {suelo[hay].mean() * 100:.0f} %, {len(p)} puntos de campo")
    with cf.ProcessPoolExecutor(PROCESOS) as grupo:
        z, error = completa(grupo, s, suelo, p, fp, kp, forma, t)
    viaducto.allana(z, t)
    aviso("completado lo que no se ve")
    for nombre, m, tipo in (("terreno_50cm", z.astype(np.float32), "float32"), ("suelo_visto_50cm", suelo.astype(np.uint8), "uint8"), ("cimas_50cm", cimas, "float32")):
        with rasterio.open(c.PROCESADOS / f"{nombre}.tif", "w", driver="GTiff", width=forma[1], height=forma[0], count=1, dtype=tipo, crs=c.EPSG, transform=t,
                           tiled=True, compress="DEFLATE", predictor=3 if tipo == "float32" else 1, num_threads="ALL_CPUS") as sal:
            sal.write(m, 1)

    dentro = rasterio.features.rasterize([c.ambito()], forma, transform=t, dtype=np.uint8).astype(bool)
    r = {"marco": [x0, y0, x1, y1], "suelo_visto_pct": round(float(suelo[dentro].mean() * 100), 1), "suelo_visto_sin_edificios_pct": round(float(suelo[dentro & ~tapado].mean() * 100), 1),
         "error_en_puntos_de_campo": error}
    aqui, visto = dentro[fp, kp], suelo[fp, kp]
    r["error_del_mdt_2023"] = {donde: resume((malla[fp, kp] - p[:, 2])[m]) for donde, m in (("suelo_visto", aqui & visto), ("suelo_tapado", aqui & ~visto))}
    dif = np.abs(z - malla)[dentro & ~tapado]
    r["cambio_frente_al_mdt"] = {f"p{p}_m": round(float(np.percentile(dif, p)), 2) for p in (50, 90, 99)}
    c.guarda_resultado("terreno", r)
    for k, v in (error | {f"mdt_2023_{a}": b for a, b in r["error_del_mdt_2023"].items()}).items():
        print(f"  {k}: {v}")
    print("cambio frente al MDT:", r["cambio_frente_al_mdt"])
    aviso("terreno guardado")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
