"""Que hay en cada punto del suelo: clase, color sin sombras ni coches y altura por tipo de superficie.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/clases_suelo.py

La clase sale de la cartografia 1:1000 (aceras, isletas, vados, zonas ajardinadas, pistas, agua...). La cartografia no dibuja la
calzada: es lo que queda de los recintos de las calles al quitar lo demas. El interior de las manzanas tampoco tiene superficie
declarada: se parte por muros, bordillos y vallas, y cada trozo toma la clase que indica su color en la ortofoto municipal de 2023
(deducido, y asi consta en la salida).

El color es el de la ortofoto donde el vuelo ve el suelo, sin sombras, promediado y completado dentro de cada clase: sirve de tinte,
nunca de textura. Las alturas se suavizan por separado en calzada, acera y resto, para que el bordillo sea un escalon y no una rampa.
Junto a un muro cada lado se suaviza por su cuenta.

Salida en Datos/procesados: clases_50cm.tif, alturas_suelo_50cm.tif (calzada, acera, resto), color_suelo_1m.tif y
resultados/clases_suelo.json
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
import rasterio.features
import shapely
from scipy import ndimage

import aerodromo
import comun as c
import viaducto
from membrana import cortes, difumina
from terreno import MUROS, PASO, marco, rellena

# Orden de los materiales del suelo en el juego. "Deducidas": su clase sale del color, no de la cartografia
LADRILLO = (.235, .140, .100)                    # la plaza de la estacion de Aluche, pardo rojizo como en las fotos; lineal
CLASES = ("fuera", "calzada", "acera", "isleta", "vado", "bici", "jardin", "tierra", "pavimento", "asfalto", "pista", "juegos",
          "huerto", "agua", "balasto", "edificio", "bordillo", "escalon",
          "circuito", "raya_roja", "raya_blanca")      # las tres ultimas, solo en lo trazado a mano (a_mano.py)
COD = {n: i for i, n in enumerate(CLASES)}
VIA, ACERA, RESTO = 0, 1, 2                      # alturas que no se mezclan entre si
GRUPO = np.full(len(CLASES), RESTO, np.uint8)
GRUPO[[COD[n] for n in ("calzada", "asfalto", "circuito", "raya_roja", "raya_blanca")]] = VIA
GRUPO[[COD["acera"], COD["isleta"], COD["vado"], COD["bici"]]] = ACERA

CARTO = "cartografia.gpkg"
POLIGONOS = (                                    # de menos a mas prioridad
    ("jardin", CARTO, "07_zona_ajardinada_p"), ("tierra", CARTO, "07_area_canina_p"), ("huerto", CARTO, "07_huerto_urbano_p"),
    ("pista", CARTO, "07_pista_deportiva_p"), ("juegos", CARTO, "07_zona_juegos_infantiles_p"), ("bici", CARTO, "06_carril_bici_p"),
    ("acera", CARTO, "03_acera_p"), ("acera", CARTO, "03_acera_nivel_p"), ("isleta", CARTO, "03_isleta_p"), ("vado", CARTO, "03_vado_p"),
    ("agua", CARTO, "05_estanque_p"), ("agua", CARTO, "05_piscina_p"), ("edificio", CARTO, "01_edificio_p"))
BARRERAS = ("01_muro_contencion_l", "01_muro_pared_tapia_l", "01_alambrada_l", "01_verja_l", "01_valla_l", "01_barandilla_l",
            "03_bordillo_l", "03_acera_isleta_l", "07_seto_l", "01_edificio_fachada_l")
VIA_ANCHO = 1.7                                  # del eje de la via al borde del balasto
BORDILLO = (0.10, 0.17)                          # altura vista del bordillo: la medida, dentro de lo que es un bordillo


def lee(fichero: str, capa: str, **k) -> np.ndarray:
    g = gpd.read_file(c.PROCESADOS / fichero, layer=capa, **k).geometry.values
    return shapely.make_valid(shapely.force_2d(g))


def quema(g, forma, t, todo: bool = False) -> np.ndarray:
    g = [x for x in g if not x.is_empty]
    return rasterio.features.rasterize(g, forma, transform=t, all_touched=todo, dtype=np.uint8).astype(bool) if g else np.zeros(forma, bool)


def lee_orto(forma, t) -> np.ndarray:
    """Ortofoto municipal de 2023 (la PNOA donde falta) promediada a 50 cm, en float."""
    x0, y1 = t.c, t.f
    caja = (x0, y1 - forma[0] * PASO, x0 + forma[1] * PASO, y1)

    def una(nombre):
        with rasterio.open(c.BRUTOS / "ortofoto" / nombre) as f:
            ventana = rasterio.windows.from_bounds(*caja, f.transform)
            if max(abs(v - round(v)) for v in (ventana.col_off, ventana.row_off)) > .01 or abs(f.transform.a - PASO / 2) > 1e-6:
                raise SystemExit(f"{nombre} no casa con la rejilla de 50 cm")
            a = f.read((1, 2, 3), window=ventana.round_offsets().round_lengths(), boundless=True, fill_value=0)
        return a.reshape(3, forma[0], 2, forma[1], 2).astype(np.float32).mean(axis=(2, 4))

    with cf.ThreadPoolExecutor(2) as hilos:
        a, b = hilos.map(una, ("madrid_2023_25cm.tif", "pnoa_2023_25cm.tif"))
    return np.where((a.sum(0) < 6)[None], b, a)


# --- Alturas -------------------------------------------------------------------------------------------------

def plano_local(z: np.ndarray, w: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    """Ajusta un plano por minimos cuadrados con peso gaussiano alrededor de cada pixel. Devuelve altura y peso total."""
    f = lambda m: ndimage.gaussian_filter(m, sigma, mode="constant", truncate=3)
    y, x = np.mgrid[0:z.shape[0], 0:z.shape[1]].astype(np.float32)
    x, y = (x - z.shape[1] / 2) / sigma, (y - z.shape[0] / 2) / sigma
    z0 = float(np.average(z, weights=w)) if w.any() else 0.0
    d = z - z0
    n, sx, sy, sz = f(w), f(w * x), f(w * y), f(w * d)
    m = np.maximum(n, 1e-9)
    mx, my, mz = sx / m, sy / m, sz / m
    xx, yy, xy = f(w * x * x) / m - mx * mx, f(w * y * y) / m - my * my, f(w * x * y) / m - mx * my
    xz, yz = f(w * x * d) / m - mx * mz, f(w * y * d) / m - my * mz
    e = 0.05                                     # con pocos vecinos el plano tiende a horizontal
    det = (xx + e) * (yy + e) - xy * xy
    a, b = ((yy + e) * xz - xy * yz) / det, ((xx + e) * yz - xy * xz) / det
    return (z0 + mz + a * (x - mx) + b * (y - my)).astype(np.float32), n


def guiado(z: np.ndarray, w: np.ndarray, lado: int, ruido: float) -> np.ndarray:
    """Filtro guiado con mascara: borra el ruido de esa amplitud (m) y respeta los escalones mayores, como muros y taludes."""
    f = lambda m: ndimage.uniform_filter(m, lado, mode="nearest")
    z0 = float(np.average(z, weights=w)) if w.any() else 0.0
    d = z - z0
    n = np.maximum(f(w), 1e-6)
    m = f(w * d) / n
    var = np.maximum(f(w * d * d) / n - m * m, 0)
    a = var / (var + ruido * ruido)
    b = m - a * m
    return (f(w * a) / n * d + f(w * b) / n + z0).astype(np.float32)


SIGMA = {VIA: 3.0, ACERA: 2.0}                   # pixeles de 50 cm


def _alisa(tarea):
    """Alturas suavizadas de un bloque, una por grupo. Calzada y acera, por planos, quitando peso a lo que se sale de ellos."""
    z, visto, grupo, der, aba, muro, solape = tarea
    r = []
    # muro: 1 pegado a uno, 0 lejos. Los planos y el filtro mezclarian los dos lados
    lados = lambda a, m, n: a if not muro.any() else (lambda b: np.where((muro > 0) & np.isfinite(b), np.where(np.isfinite(a), a + muro * (b - a), b), a))(difumina(z, m, der, aba, n))
    for g, sigma in SIGMA.items():
        w = np.where(grupo == g, np.where(visto, 1.0, 0.25), 0).astype(np.float32)
        if not w.any():
            r.append(np.full(z.shape, np.nan, np.float32))
            continue
        a, n = plano_local(z, w, sigma)
        for _ in range(2):
            a, n = plano_local(z, w / (1 + ((z - a) / 0.05) ** 2), sigma)
        r.append(lados(np.where(n > 1e-4, a, np.nan), grupo == g, 8))
    w = (grupo == RESTO).astype(np.float32)
    a = guiado(guiado(z, w, 5, .06), w, 5, .04)
    r.append(lados(np.where(ndimage.uniform_filter(w, 5, mode="nearest") > .02, a, np.nan), grupo == RESTO, 4))
    s = slice(solape, -solape)
    return np.stack(r)[:, s, s]


def suave(d, a, b):
    """0 cuando d <= a, 1 cuando d >= b."""
    t = np.clip((d - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def alturas(z: np.ndarray, visto: np.ndarray, clase: np.ndarray, muros: np.ndarray, t, grupo_pool) -> np.ndarray:
    """Tres modelos de altura (calzada, acera, resto), cada uno extendido un poco mas alla de su superficie, y casados en los bordes."""
    grupo = GRUPO[clase]
    B, S = 1024, 16
    der, aba = cortes(muros, z.shape, t)
    junto = der | aba
    junto[:, 1:] |= der[:, :-1]
    junto[1:] |= aba[:-1]
    muro = 1 - suave(ndimage.distance_transform_edt(~junto).astype(np.float32) * PASO, 2.5, 4.5)
    capas = [np.pad(m, S, mode="edge") for m in (z, visto, grupo, der, aba, muro)]
    sitios = [(f, k) for f in range(0, z.shape[0], B) for k in range(0, z.shape[1], B)]
    tareas = ([m[f:f + B + 2 * S, k:k + B + 2 * S] for m in capas] + [S] for f, k in sitios)
    h = np.empty((3,) + z.shape, np.float32)
    for (f, k), r in zip(sitios, grupo_pool.map(_alisa, tareas)):
        h[:, f:f + r.shape[1], k:k + r.shape[2]] = r
    via, acera, resto = h
    en = [grupo == g for g in (VIA, ACERA, RESTO)]
    d_via = ndimage.distance_transform_edt(~en[VIA]).astype(np.float32) * PASO - PASO / 2
    d_acera = ndimage.distance_transform_edt(~en[ACERA]).astype(np.float32) * PASO - PASO / 2

    # Acera junto a la calzada: el bordillo mide lo que mide, dentro de lo razonable; un desnivel mayor es un muro y se respeta
    salto = acera - via
    objetivo = via + np.clip(salto, *BORDILLO)
    vado = clase == COD["vado"]
    objetivo = np.where(vado, via + 0.03, objetivo)
    w = (1 - suave(np.abs(salto - 0.13), .30, .45)) * (1 - suave(d_via, 0, 1.5))
    acera = np.where(np.isfinite(via) & np.isfinite(acera), acera + np.nan_to_num(w * (objetivo - acera)), acera)
    # Resto junto a acera y calzada: a ras, salvo desnivel de verdad
    for vecina, dist, a, b in ((acera, d_acera, .15, .35), (via, d_via, .06, .20)):
        salto = resto - vecina
        w = (1 - suave(np.abs(salto), a, b)) * (1 - suave(dist, 0, 1.2))
        resto = np.where(np.isfinite(vecina), resto - np.nan_to_num(w * salto), resto)
    base = np.where(np.isfinite(resto), resto, z)
    return np.stack([np.where(np.isfinite(a), a, base) for a in (via, acera, base)]).astype(np.float32)


# --- Clases --------------------------------------------------------------------------------------------------

LUZ_MINIMA = 62                                  # por debajo es sombra (0-255)
CARRETERA, SENDA = 128, 0.185                    # luz maxima del asfalto; tono calido a partir del cual es tierra


def cartografia(forma, t) -> tuple[np.ndarray, np.ndarray]:
    """Clases que declara la cartografia (0 = no lo dice) y lineas que separan superficies."""
    capas = [("callejero.gpkg", "viales"), (CARTO, "03_eje_ferrocarril_l")] + [(f, k) for _, f, k in POLIGONOS]
    with cf.ThreadPoolExecutor(8) as hilos:
        geo = list(hilos.map(lambda fk: lee(*fk), capas))
        geo[1] = shapely.buffer(geo[1], VIA_ANCHO)
        m = list(hilos.map(lambda g: quema(g, forma, t), geo))
        linea = quema(np.concatenate(list(hilos.map(lambda k: lee(CARTO, k), BARRERAS))), forma, t, todo=True)
    clase = np.zeros(forma, np.uint8)
    clase[m[0]] = COD["calzada"]
    clase[m[1] & ~m[0]] = COD["balasto"]
    for (nombre, *_), donde in zip(POLIGONOS, m[2:]):
        if nombre == "edificio":
            clase[quema(aerodromo.superficies(), forma, t)] = COD["asfalto"]
        clase[donde] = COD[nombre]
    return clase, linea


def deduce(clase: np.ndarray, linea: np.ndarray, rgb: np.ndarray, limpio: np.ndarray, carril: np.ndarray) -> tuple[np.ndarray, dict]:
    """Da clase a lo que la cartografia deja en blanco, trozo a trozo, por el color del suelo que se ve al sol."""
    luz = rgb.mean(0)
    r, g, b = rgb
    calido, verde = (r - b) / np.maximum(luz, 1), (2 * g - r - b) / np.maximum(luz, 1)
    vial, libre = clase == COD["calzada"], clase == 0
    trozos, a = ndimage.label(vial & ~linea)
    otros, n = ndimage.label(libre & ~linea)
    trozos = np.where(otros > 0, otros + a, trozos)          # 1..a son de los recintos de calle
    n += a
    cual = trozos[limpio]
    cuenta = np.bincount(cual, minlength=n + 1)
    media = lambda m: np.bincount(cual, weights=m[limpio], minlength=n + 1) / np.maximum(cuenta, 1)
    m_luz, m_calido, f_verde = media(luz), media(calido), media(verde > .10)
    sabe = cuenta >= 40                                      # 10 m2 de suelo visto y al sol
    decide = np.full(n + 1, COD["pavimento"], np.uint8)
    decide[sabe & (m_luz < CARRETERA)] = COD["asfalto"]
    decide[sabe & (m_calido >= SENDA)] = COD["tierra"]
    decide[sabe & (f_verde > .45)] = COD["jardin"]
    es_vial = np.arange(n + 1) <= a
    con_carril = np.bincount(trozos[carril], minlength=n + 1) > 0
    decide[es_vial & (con_carril | ~sabe | (m_luz < CARRETERA))] = COD["calzada"]
    # las lineas de separacion toman la clase del trozo mas cercano de su mismo lado
    nueva = clase.copy()
    for zona, propios in ((vial, (trozos > 0) & (trozos <= a)), (libre, trozos > a)):
        cerca = ndimage.distance_transform_edt(~propios, return_distances=False, return_indices=True)
        nueva[zona] = decide[trozos[cerca[0][zona], cerca[1][zona]]]
    # de que color es lo que si se conoce: sirve para comprobar los umbrales
    ref = {}
    for nombre, m in (("calzada con carril", (nueva == COD["calzada"]) & limpio), ("acera", (clase == COD["acera"]) & limpio), ("zona ajardinada", (clase == COD["jardin"]) & limpio)):
        ref[nombre] = {"luz": np.percentile(luz[m], (5, 25, 50, 75, 95)).round().tolist(), "calido": np.percentile(calido[m], (5, 25, 50, 75, 95)).round(3).tolist(),
                       "verde": round(float((verde[m] > .10).mean()), 2)}
    return nueva, ref


def colores(rgb: np.ndarray, clase: np.ndarray, limpio: np.ndarray, linea: np.ndarray) -> np.ndarray:
    """Color lineal a 1 m del suelo visto al sol, completado dentro de cada clase."""
    f, k = clase.shape[0] // 2, clase.shape[1] // 2
    bloque = lambda m: m.reshape(f, 2, k, 2)
    b = bloque(clase)
    clase1 = b[:, 0, :, 0]
    puro = (b.max(axis=(1, 3)) == b.min(axis=(1, 3)))
    v = limpio & ~linea
    n = bloque(v).sum(axis=(1, 3)).astype(np.float32)
    tabla = np.arange(0, 256.01, .25) / 255
    tabla = np.where(tabla <= .04045, tabla / 12.92, ((tabla + .055) / 1.055) ** 2.4).astype(np.float32)
    lin = lambda i: (bloque(np.where(v, tabla[(rgb[i] * 4).astype(np.int16)], 0)).sum(axis=(1, 3)) / np.maximum(n, 1)).astype(np.float32)
    color = np.full((3, f, k), .2, np.float32)
    bien = puro & (n >= 2)

    def una(tarea):
        i, cod = tarea
        vale = bien & (clase1 == cod)
        if cod == COD["edificio"] or vale.sum() < 50:
            return
        # solo la parte de la imagen donde esta la clase
        fi, ki = (np.flatnonzero((clase1 == cod).any(e)) for e in (1, 0))
        s = np.s_[max(0, fi[0] - 8):fi[-1] + 9, max(0, ki[0] - 8):ki[-1] + 9]
        x = ndimage.gaussian_filter(rellena(banda[i][s], vale[s]), 1.0)
        m = (clase1 == cod)[s]
        color[i][s][m] = x[m]

    with cf.ThreadPoolExecutor(8) as hilos:
        banda = list(hilos.map(lin, range(3)))
        list(hilos.map(una, [(i, cod) for cod in np.unique(clase1) for i in range(3)]))
    return color


def principal() -> int:
    t0 = time.monotonic()
    aviso = lambda texto: print(f"{texto}   {time.monotonic() - t0:.0f} s", flush=True)
    with rasterio.open(c.PROCESADOS / "terreno_50cm.tif") as f:
        z, t = f.read(1), f.transform
    with rasterio.open(c.PROCESADOS / "suelo_visto_50cm.tif") as f:
        visto = f.read(1).astype(bool)
    forma = z.shape
    with cf.ThreadPoolExecutor(3) as hilos:
        a, b, d = hilos.submit(cartografia, forma, t), hilos.submit(lee_orto, forma, t), hilos.submit(lambda: quema(lee("callejero.gpkg", "carriles"), forma, t, todo=True))
        (declarada, linea), rgb, carril = a.result(), b.result(), d.result()
    aviso("cartografia y ortofoto leidas")
    limpio = visto & (rgb.mean(0) > LUZ_MINIMA)
    clase, ref = deduce(declarada, linea, rgb, limpio, carril)
    viaducto.limpia(clase, t, COD)
    plaza = viaducto.plaza(clase, t, COD)
    aviso("clases")
    with cf.ProcessPoolExecutor(6) as grupo, cf.ThreadPoolExecutor(1) as hilo:
        pinta = hilo.submit(colores, rgb, clase, limpio, linea)
        h = alturas(z, visto, clase, np.concatenate([lee(CARTO, k) for k in MUROS]), t, grupo)
        color = pinta.result()
    color[:, plaza[1::2, 1::2]] = np.array(LADRILLO, np.float32)[:, None]
    aviso("alturas y colores")

    perfil = dict(driver="GTiff", crs=c.EPSG, tiled=True, compress="ZSTD", num_threads="ALL_CPUS")
    srgb = np.where(color <= .0031308, color * 12.92, 1.055 * np.maximum(color, 1e-6) ** (1 / 2.4) - .055)
    salidas = (("clases_50cm.tif", clase[None], t, {}), ("alturas_suelo_50cm.tif", h, t, {"predictor": 3}),
               ("color_suelo_1m.tif", np.clip(srgb * 255 + .5, 0, 255).astype(np.uint8), t * t.scale(2), {"photometric": "RGB"}))

    def escribe(s):
        nombre, m, tr, mas = s
        with rasterio.open(c.PROCESADOS / nombre, "w", width=m.shape[2], height=m.shape[1], count=len(m), dtype=m.dtype, transform=tr, **perfil, **mas) as sal:
            sal.write(m)
    with cf.ThreadPoolExecutor(3) as hilos:
        list(hilos.map(escribe, salidas))
    dentro = quema([c.ambito()], forma, t)
    ha = {CLASES[i]: round(float(v) * PASO * PASO / 1e4, 2) for i, v in enumerate(np.bincount(clase[dentro], minlength=len(CLASES))) if v}
    d = (h[ACERA] - h[VIA])[ndimage.binary_dilation(clase == COD["calzada"]) & (GRUPO[clase] == ACERA) & (clase != COD["vado"]) & dentro]
    r = {"hectareas_por_clase": ha, "deducido_del_color_ha": round(float(((declarada == 0) & dentro).sum()) * PASO * PASO / 1e4, 1), "referencia_de_color": ref,
         "bordillo_m": {f"p{p}": round(float(np.percentile(d, p)), 3) for p in (5, 25, 50, 75, 95)}}
    c.guarda_resultado("clases_suelo", r)
    print(*(f"  {k}: {v}" for k, v in r.items()), sep="\n")
    aviso("guardado")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())