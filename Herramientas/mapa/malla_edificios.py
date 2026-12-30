"""Mallas de los edificios a partir del modelo 3D municipal: solo lo que se ve, con reparto de plantas y color de cubierta.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/malla_edificios.py

El modelo trae cada edificio como varias cascaras pegadas: paredes de 20 cm con cara exterior e interior, forjados, caras repetidas y
las normales hacia dentro. Aqui se les da la vuelta, se dejan solo las caras a las que llega el aire libre (soportales incluidos), se alarga
la base que no llega al suelo y se triangula cada cara con la altura de sus propios vertices (nada se allana ni se repara).

Cada vertice lleva lo que necesita el material, para que los edificios se puedan fundir en mallas lejanas sin perder nada:
  uv0  metros a lo largo del muro y altura; en cubiertas, metros este y norte
  uv1  modulo de fachada y planta (0 = baja), ya ajustados al ancho del muro
  uv2  estilo provisional + azar del edificio (parte decimal), y plantas del muro
  color  tinte: en cubiertas, el de la ortofoto; en muros, el de la epoca. Alfa: 255 fachada con huecos, 0 muro ciego

Las fachadas son provisionales: ninguna sale de una foto. Todas quedan PENDIENTE DE FOTO en fachadas_pendientes.csv.

Salida: Datos/procesados/mallas_edificios.npz, resultados/mallas_edificios.json e Informes/fachadas_pendientes.csv
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import mapbox_earcut
import numpy as np
import pandas as pd
import rasterio
import rasterio.features
import shapely
from osgeo import ogr
from scipy import ndimage

import comun as c

ogr.UseExceptions()
MURO, CUBIERTA, BAJO = 0, 1, 2
MATERIALES = ("fachada", "cubierta", "vidrio")
EDIFICIO = "01_EDIFICIO_P"
MODULO = 3.2                                     # ancho de un hueco de fachada con su muro
AZARES = 997                                     # valores distintos del azar de un edificio; los mismos que en Herramientas/unreal/materiales.py
SIN_3D = 3.0                                     # altura si no se sabe nada

# Estilo provisional por epoca y uso: (nombre, tintes sRGB). Tipologias corrientes en el distrito, no edificios concretos
ESTILOS = (
    ("enfoscado", ((222, 205, 172), (214, 190, 150), (226, 218, 200), (205, 176, 140), (196, 186, 168))),
    ("ladrillo_rojo", ((134, 84, 67), (146, 93, 74), (125, 77, 63), (152, 101, 80), (131, 88, 73))),
    ("ladrillo_ocre", ((172, 142, 108), (183, 153, 118), (164, 132, 101), (188, 161, 128), (160, 137, 110))),
    ("ladrillo_oscuro", ((102, 70, 60), (113, 78, 65), (96, 70, 62), (121, 85, 69), (108, 80, 71))),
    ("reciente", ((190, 171, 147), (166, 114, 93), (202, 194, 181), (165, 145, 127), (206, 200, 192))),
    ("nave", ((190, 192, 192), (170, 176, 182), (206, 202, 192), (150, 160, 168), (184, 178, 166))),
    ("equipamiento", ((168, 104, 78), (204, 184, 156), (186, 128, 98), (214, 204, 188), (158, 112, 88))),
)
EST = {n: i for i, (n, _) in enumerate(ESTILOS)}


# --- Lectura -------------------------------------------------------------------------------------------------

def _trae(tarea):
    modelo, filas = tarea
    ds = ogr.Open(c.vsi(f"edificios_3d/{modelo}.zip"))
    capa = ds.GetLayer(0)
    r = []
    for fila in filas:
        f = capa.GetFeature(int(fila))           # la geometria vive mientras viva el elemento
        r.append(bytes(f.GetGeometryRef().ExportToWkb()))
    return r


def lee_piezas() -> tuple[gpd.GeoDataFrame, np.ndarray, np.ndarray]:
    """Piezas del modelo, sus caras (poligonos con Z) y a que pieza pertenece cada una. Incluye las levantadas por altura oficial."""
    g = gpd.read_file(c.PROCESADOS / "edificios.gpkg", layer="piezas_3d")
    tareas, lugar = [], []
    for m, h in g.groupby("modelo"):
        for k in range(0, len(h), 300):
            tareas.append((m, h.fila.values[k:k + 300]))
            lugar.append(h.index.values[k:k + 300])
    with cf.ThreadPoolExecutor(6) as hilos:
        wkb = [x for r in hilos.map(_trae, tareas) for x in r]
    geo = np.empty(len(g), dtype=object)
    geo[np.concatenate(lugar)] = shapely.from_wkb(wkb)
    caras, quien = shapely.get_parts(geo, return_index=True)
    return g, caras, quien


def levanta(sin: gpd.GeoDataFrame, suelo) -> tuple[list, list]:
    """Prismas para los edificios sin modelo 3D, con su altura oficial. Mismo criterio de orientacion que el modelo municipal."""
    caras, quien = [], []
    for i, (g, z1) in enumerate(zip(sin.geometry.values, sin["z_cubierta"].values)):
        for p in shapely.get_parts(shapely.force_2d(g)):
            p = shapely.orient_polygons(p)       # exterior a izquierdas
            x, y = shapely.get_coordinates(p.exterior)[:-1].T
            z0 = float(suelo(x, y).min()) - .5
            techo = shapely.force_3d(p, z1)
            caras += [shapely.reverse(techo), shapely.force_3d(p, z0)]
            quien += [i, i]
            for anillo in [p.exterior, *p.interiors]:
                q = np.asarray(anillo.coords)[:, :2]
                for a, b in zip(q[:-1], q[1:]):
                    caras.append(shapely.Polygon([(*b, z0), (*a, z0), (*a, z1), (*b, z1)]))
                    quien.append(i)
    return caras, quien


# --- Geometria de caras --------------------------------------------------------------------------------------

class Caras:
    """Anillos exteriores de muchas caras, con normal de Newell hacia fuera."""

    def __init__(self, g: np.ndarray):
        self.g = g
        self.xyz, self.cara = shapely.get_coordinates(shapely.get_exterior_ring(g), include_z=True, return_index=True)
        self.n = np.bincount(self.cara, minlength=len(g))
        self.ini = np.r_[0, np.cumsum(self.n)[:-1]]
        cierre = self.ini + self.n - 1
        self.centro = (np.add.reduceat(self.xyz, self.ini) - self.xyz[cierre]) / (self.n - 1)[:, None]
        d = self.xyz - self.centro[self.cara]
        sig = np.r_[np.arange(1, len(d)), 0]
        sig[cierre] = self.ini
        nor = -np.add.reduceat(np.cross(d, d[sig]), self.ini)          # el modelo las trae hacia dentro
        largo = np.linalg.norm(nor, axis=1)
        self.area = largo / 2
        self.normal = nor / np.maximum(largo[:, None], 1e-12)
        self.z0, self.z1 = np.minimum.reduceat(self.xyz[:, 2], self.ini), np.maximum.reduceat(self.xyz[:, 2], self.ini)

    def filtra(self, m: np.ndarray) -> "Caras":
        return Caras(self.g[m])


def repetidas(k: Caras) -> np.ndarray:
    """Marca las copias de una misma cara (mismos vertices y misma orientacion)."""
    q = np.round(k.xyz * 100).astype(np.int64)
    m = np.ones(len(q), bool)
    m[k.ini + k.n - 1] = False
    q, cara = q[m], k.cara[m]
    # huella que no depende de por que vertice empieza el anillo
    r = np.random.default_rng(1).integers(1, 2 ** 61, 3)
    h = ((q[:, 0] * r[0] ^ q[:, 1] * r[1]) + q[:, 2] * r[2])
    h = (h ^ (h >> 29)) * 0x5851F42D4C957F2D
    s = np.zeros(len(k.g), np.int64)
    np.add.at(s, cara, h)
    s = s * 2 + (np.round(k.normal.sum(1) * 50).astype(np.int64) & 0xFFFF) * 131071
    _, primero = np.unique(s, return_index=True)
    copia = np.ones(len(s), bool)
    copia[primero] = False
    return copia


# --- Que se ve desde fuera -----------------------------------------------------------------------------------

PIX, LOSA, SOLAPE = 0.2, 128.0, 12.0             # metros por pixel, lado de trabajo y margen alrededor


def _a_la_vista(tarea):
    """Una losa de 128 m: a que caras llega el aire libre.

    A cada altura se dibujan los muros que la cruzan y se inunda la planta desde lo que tiene cielo encima. Asi se distinguen los
    soportales (abiertos, bajo techo) del interior (cerrado), sin fiarse de que el modelo cierre bien."""
    (x0, y0), mias, d = tarea
    x0, y0 = x0 - SOLAPE, y0 - SOLAPE
    n = round((LOSA + 2 * SOLAPE) / PIX)
    tipo, nor, cen, z0, z1, u0, u1, pieza, anillos = (d[k] for k in ("tipo", "nor", "cen", "z0", "z1", "u0", "u1", "pieza", "anillos"))
    pix = lambda p: (np.clip(((p[:, 1] - y0) / PIX).astype(int), 0, n - 1), np.clip(((p[:, 0] - x0) / PIX).astype(int), 0, n - 1))
    # techo mas alto en cada pixel y de quien es
    arriba = np.flatnonzero(tipo == CUBIERTA)
    arriba = arriba[np.argsort(cen[arriba, 2], kind="stable")]
    techo, dueno = np.full((n, n), -np.inf, np.float32), np.full((n, n), -1, np.int32)
    es_techo = np.zeros(len(tipo), np.int64)     # pixeles en los que cada cubierta es lo mas alto
    if len(arriba):
        m = rasterio.features.rasterize(((shapely.Polygon(anillos[i]), k + 1) for k, i in enumerate(arriba)), (n, n), transform=rasterio.Affine(PIX, 0, x0, 0, PIX, y0), dtype=np.int32)
        f, k = np.nonzero(m)
        i = arriba[m[f, k] - 1]
        x, y = x0 + (k + .5) * PIX, y0 + (f + .5) * PIX
        techo[f, k] = np.clip(cen[i, 2] - (nor[i, 0] * (x - cen[i, 0]) + nor[i, 1] * (y - cen[i, 1])) / nor[i, 2], z0[i], z1[i])
        dueno[f, k] = pieza[i]
        np.add.at(es_techo, i, 1)
    # muros como puntos cada 10 cm
    mu = np.flatnonzero(tipo == MURO)
    h = nor[mu, :2] / np.linalg.norm(nor[mu, :2], axis=1, keepdims=True)
    t = np.stack([-h[:, 1], h[:, 0]], 1)
    num = np.maximum(2, np.ceil((u1[mu] - u0[mu]) / .1).astype(int) + 1)
    q = np.repeat(np.arange(len(mu)), num)
    s = np.arange(len(q)) - np.repeat(np.r_[0, np.cumsum(num)[:-1]], num)
    s = u0[mu][q] + (u1 - u0)[mu][q] * s / (num[q] - 1)
    bf, bk = pix(cen[mu][q, :2] + s[:, None] * t[q])
    # tres puntos delante de cada muro
    sit = u0[mu][:, None] + (u1 - u0)[mu][:, None] * np.array([.15, .5, .85])
    of, ok = pix((cen[mu][:, None, :2] + sit[..., None] * t[:, None] + .3 * h[:, None]).reshape(-1, 2))
    of, ok = of.reshape(-1, 3), ok.reshape(-1, 3)
    # caras horizontales: un punto interior y otros junto a cada esquina, por si solo asoma una parte
    ho = mias[tipo[mias] != MURO]
    pol = shapely.make_valid(np.array([shapely.Polygon(anillos[i]) for i in ho], dtype=object)) if len(ho) else np.array([], dtype=object)
    dentro = shapely.get_coordinates(shapely.point_on_surface(pol)) if len(ho) else np.zeros((0, 2))
    esq = np.concatenate([anillos[i][:-1] for i in ho]) if len(ho) else np.zeros((0, 2))
    de = np.repeat(np.arange(len(ho)), [len(anillos[i]) - 1 for i in ho]) if len(ho) else np.zeros(0, int)
    v = dentro[de] - esq
    esq = esq + v * np.minimum(.3, .5 * np.linalg.norm(v, axis=1))[:, None] / np.maximum(np.linalg.norm(v, axis=1), 1e-9)[:, None]
    bien = shapely.contains_xy(pol[de], esq[:, 0], esq[:, 1]) if len(de) else np.zeros(0, bool)
    de, dentro = np.r_[np.arange(len(ho)), de[bien]], np.concatenate([dentro, esq[bien]])
    ho = ho[de]
    hf, hk = pix(dentro)
    hz = cen[ho, 2] - (nor[ho, 0] * (dentro[:, 0] - cen[ho, 0]) + nor[ho, 1] * (dentro[:, 1] - cen[ho, 1])) / nor[ho, 2] if len(ho) else np.zeros(0)
    ve = np.zeros(len(tipo), bool)
    visto_bajo = np.full(len(mu), np.inf)
    tapado_bajo = np.zeros(len(mu), bool)
    cruza = np.zeros(len(mu), bool)
    cielo = techo[hf, hk] <= hz + .06
    ve[ho[cielo & (tipo[ho] == CUBIERTA)]] = True
    ve[es_techo >= 2] = True
    niveles = np.arange(np.floor(z0.min()) + .5, z1.max(), 1.0)
    for z in niveles:
        pasa = (z0[mu] < z) & (z1[mu] > z)
        cerca_h = np.where(tipo[ho] == CUBIERTA, (hz < z) & (hz > z - 1.3), (hz > z) & (hz < z + 1.3))
        if not pasa.any() and not cerca_h.any():
            continue
        muro = np.zeros((n, n), bool)
        w = pasa[q]
        muro[bf[w], bk[w]] = True
        lab, _ = ndimage.label(~muro)
        fuera = np.zeros(lab.max() + 1, bool)
        fuera[np.unique(lab[(techo < z) & ~muro])] = True
        fuera[0] = False
        i = np.flatnonzero(pasa)
        libre = fuera[lab[of[i], ok[i]]].any(1)
        cruza[i] = True
        ve[mu[i[libre]]] = True
        visto_bajo[i[libre]] = np.minimum(visto_bajo[i[libre]], z)
        tapado_bajo[i[~libre & np.isinf(visto_bajo[i])]] = True
        j = np.flatnonzero(cerca_h)
        ve[ho[j[fuera[lab[hf[j], hk[j]]]]]] = True
    # los muros bajos que no cruza ningun nivel se ven si por delante no hay techo encima
    delante = techo[of, ok]
    med = (z0 + z1)[mu] / 2
    ve[mu[~cruza & (delante < med[:, None]).any(1)]] = True
    # el pie visible de un muro que nace tras un cuerpo mas bajo es la cubierta de ese cuerpo
    bajo = z0.copy()
    corta = tapado_bajo & np.isfinite(visto_bajo)
    tope = np.where(np.isfinite(delante) & (delante < visto_bajo[:, None] + .05), delante, np.inf).min(1)
    corta &= np.isfinite(tope) & (tope > z0[mu] + .1)
    bajo[mu[corta]] = tope[corta]
    de_otro = (dueno[of, ok] != pieza[mu][:, None]) & (dueno[of, ok] >= 0)
    medianera = np.zeros(len(tipo), bool)
    medianera[mu[corta & (de_otro.sum(1) >= 2)]] = True
    return ve[mias], bajo[mias], medianera[mias]


def visibles(k: Caras, pieza: np.ndarray, suelo) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Tipo de cada cara, si se ve desde fuera, donde empieza a verse cada muro y si es medianera (la tapa por abajo otro edificio)."""
    nz = k.normal[:, 2]
    tipo = np.where(np.abs(nz) < .17, MURO, np.where(nz > 0, CUBIERTA, BAJO)).astype(np.uint8)
    u = np.einsum("ij,ij->i", k.xyz[:, :2] - k.centro[k.cara][:, :2], np.stack([-k.normal[k.cara, 1], k.normal[k.cara, 0]], 1))
    largo = np.maximum(np.linalg.norm(k.normal[:, :2], axis=1), 1e-9)
    u0, u1 = np.minimum.reduceat(u, k.ini) / largo, np.maximum.reduceat(u, k.ini) / largo
    a, b = np.minimum.reduceat(k.xyz[:, :2], k.ini), np.maximum.reduceat(k.xyz[:, :2], k.ini)
    base = np.floor(k.xyz[:, :2].min(0) / LOSA) * LOSA
    suya = np.floor((k.centro[:, :2] - base) / LOSA).astype(int)
    tareas, indices = [], []
    ancho = suya[:, 0].max() + 1
    clave = suya[:, 1] * ancho + suya[:, 0]
    arbol = shapely.STRtree(shapely.box(a[:, 0], a[:, 1], b[:, 0], b[:, 1]))
    for kk in np.unique(clave):
        x0, y0 = base + np.array([kk % ancho, kk // ancho]) * LOSA
        i = np.sort(arbol.query(shapely.box(x0 - SOLAPE, y0 - SOLAPE, x0 + LOSA + SOLAPE, y0 + LOSA + SOLAPE)))
        mias = np.flatnonzero(clave[i] == kk)
        tareas.append(((x0, y0), mias, {"tipo": tipo[i], "nor": k.normal[i], "cen": k.centro[i], "z0": k.z0[i], "z1": k.z1[i], "u0": u0[i], "u1": u1[i], "pieza": pieza[i],
                                        "anillos": [k.xyz[k.ini[j]:k.ini[j] + k.n[j], :2] if tipo[j] != MURO else None for j in i]}))
        indices.append(i[mias])
    ve, bajo, medianera = np.zeros(len(tipo), bool), k.z0.copy(), np.zeros(len(tipo), bool)
    orden = np.argsort([-len(x) for x in indices])
    with cf.ProcessPoolExecutor(10) as grupo:
        for o, r in zip(orden, grupo.map(_a_la_vista, [tareas[o] for o in orden], chunksize=2)):
            ve[indices[o]], bajo[indices[o]], medianera[indices[o]] = r
    # bajo techos y voladizos solo interesa lo que queda por encima del suelo
    m = np.flatnonzero(tipo == BAJO)
    ve[m[k.centro[m, 2] < suelo(k.centro[m, 0], k.centro[m, 1]) + .5]] = False
    return tipo, ve, bajo, medianera

# --- Fachadas ------------------------------------------------------------------------------------------------

def planos(k: Caras, muros: np.ndarray, pieza: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Agrupa los muros seguidos de un mismo plano. Devuelve, por muro, tangente, origen del plano y ancho total."""
    h = k.normal[muros, :2] / np.linalg.norm(k.normal[muros, :2], axis=1, keepdims=True)
    t = np.stack([-h[:, 1], h[:, 0]], 1)
    ref = np.array([435000.0, 4471000.0])
    d = np.einsum("ij,ij->i", k.centro[muros, :2] - ref, h)
    ang = np.arctan2(h[:, 1], h[:, 0])
    lugar = np.full(len(k.g), -1)
    lugar[muros] = np.arange(len(muros))
    de = lugar[k.cara]
    m = de >= 0
    us = np.einsum("ij,ij->i", k.xyz[m, :2] - ref, t[de[m]])
    u0, u1 = np.full(len(muros), np.inf), np.full(len(muros), -np.inf)
    np.minimum.at(u0, de[m], us)
    np.maximum.at(u1, de[m], us)
    o = np.lexsort((u0, np.round(d / .15), np.round(ang / .02), pieza[muros]))
    mismo = (pieza[muros][o][1:] == pieza[muros][o][:-1]) & (np.round(ang / .02)[o][1:] == np.round(ang / .02)[o][:-1]) & (np.round(d / .15)[o][1:] == np.round(d / .15)[o][:-1])
    lleg = u1[o].copy()
    grupo = np.zeros(len(o), np.int64)
    g = 0
    tope = lleg[0] if len(o) else 0
    for i in range(1, len(o)):                   # un hueco de mas de 15 cm corta el plano
        if mismo[i - 1] and u0[o[i]] <= tope + .15:
            tope = max(tope, lleg[i])
        else:
            g += 1
            tope = lleg[i]
        grupo[i] = g
    a, b = np.full(g + 1, np.inf), np.full(g + 1, -np.inf)
    np.minimum.at(a, grupo, u0[o])
    np.maximum.at(b, grupo, u1[o])
    origen, ancho = np.empty(len(o)), np.empty(len(o))
    origen[o], ancho[o] = a[grupo], (b - a)[grupo]
    return t, origen, ancho


def estilo(f: pd.DataFrame, semilla: np.ndarray) -> np.ndarray:
    a = f["anio_desde"].fillna(1968).values
    uso = f["uso"].fillna("").values
    r = (semilla * 7919 % 1000) / 1000
    e = np.full(len(f), EST["enfoscado"])
    e[(a >= 1955)] = np.where(r[(a >= 1955)] < .62, EST["ladrillo_rojo"], np.where(r[(a >= 1955)] < .85, EST["ladrillo_ocre"], EST["enfoscado"]))
    m = (a >= 1974) & (a < 1992)
    e[m] = np.where(r[m] < .5, EST["ladrillo_oscuro"], np.where(r[m] < .8, EST["ladrillo_rojo"], EST["ladrillo_ocre"]))
    e[a >= 1992] = EST["reciente"]
    e[uso == "4_3_publicServices"] = EST["equipamiento"]
    e[(uso == "3_industrial") | (uso == "4_2_retail")] = EST["nave"]
    return e


def principal() -> int:
    t0 = time.monotonic()
    aviso = lambda s: print(f"{s}   {time.monotonic() - t0:.0f} s", flush=True)
    with rasterio.open(c.PROCESADOS / "terreno_50cm.tif") as f:
        z, tr = f.read(1), f.transform

    def suelo(x, y):
        k, fi = ~tr * (np.asarray(x), np.asarray(y))
        return z[np.clip(fi.astype(int), 0, z.shape[0] - 1), np.clip(k.astype(int), 0, z.shape[1] - 1)]

    g, geo, pieza = lee_piezas()
    fichas = gpd.read_file(c.PROCESADOS / "fichas_edificios.gpkg", layer="fichas", ignore_geometry=True).set_index("id_3d")
    # edificios de la cartografia sin modelo 3D: se levantan con la altura oficial
    huecos = gpd.read_file(c.PROCESADOS / "edificios.gpkg", layer="alturas")
    carto = gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="01_edificio_p")
    carto.geometry = shapely.make_valid(shapely.force_2d(carto.geometry.values))
    arbol = shapely.STRtree(shapely.make_valid(shapely.force_2d(g.geometry.values)))
    p = shapely.point_on_surface(carto.geometry.values)
    con = np.zeros(len(carto), bool)
    con[arbol.query(p, predicate="intersects")[0]] = True
    sin = carto[~con & (carto.area > 4)].copy()
    i, j = shapely.STRtree(shapely.force_2d(huecos.geometry.values)).query(shapely.point_on_surface(sin.geometry.values), predicate="intersects")
    alto = pd.Series(huecos["z_cubierta"].values[j], index=sin.index[i]).groupby(level=0).max()
    q = shapely.get_coordinates(shapely.point_on_surface(sin.geometry.values))
    sin["z_cubierta"] = alto.reindex(sin.index).fillna(pd.Series(suelo(q[:, 0], q[:, 1]) + SIN_3D, index=sin.index)).values
    nuevas, quien = levanta(sin, suelo)
    piezas = pd.DataFrame({"id_3d": g.id_3d.astype(np.int64), "capa": g.capa, "zona": g.zona, "origen": "modelo_3d"})
    extra = pd.DataFrame({"id_3d": -np.arange(1, len(sin) + 1), "capa": EDIFICIO, "zona": c.marca_zona(sin, por_punto=True)["zona"].values, "origen": "altura_oficial"})
    piezas = pd.concat([piezas, extra], ignore_index=True)
    huella = np.concatenate([shapely.make_valid(shapely.force_2d(g.geometry.values)), sin.geometry.values])
    geo = np.concatenate([geo, np.array(nuevas, dtype=object)]) if nuevas else geo
    pieza = np.concatenate([pieza, np.array(quien, dtype=np.int64) + len(g)]) if nuevas else pieza
    aviso(f"{len(geo)} caras de {len(piezas)} piezas ({len(sin)} sin modelo 3D, levantadas con su altura oficial)")

    k = Caras(geo)
    m = k.area > 1e-3
    k, pieza = k.filtra(m), pieza[m]
    copia = repetidas(k)
    k, pieza = k.filtra(~copia), pieza[~copia]
    tipo, ve, bajo, medianera = visibles(k, pieza, suelo)
    total = {"caras": len(geo), "repetidas": int(copia.sum()), "tapadas": int((~ve).sum()), "a_la_vista": int(ve.sum()), "medianeras": int((medianera & ve).sum()),
             "m2_muro_modelo": round(float(k.area[tipo == MURO].sum())), "m2_muro_visto": None}
    k, pieza, tipo, bajo, medianera = k.filtra(ve), pieza[ve], tipo[ve], bajo[ve], medianera[ve]
    aviso(f"{total}")

    # --- Muros: recorte por abajo y por arriba, base hasta el suelo ---
    xyz = k.xyz.copy()
    muro = tipo == MURO
    de = k.cara
    pie = np.isclose(bajo, k.z0, atol=.01)       # el muro nace donde nacia: es la base del cuerpo
    terreno = suelo(xyz[:, 0], xyz[:, 1])
    minimo = np.minimum.reduceat(terreno, k.ini)
    vuela = k.z0 - minimo
    alarga = muro & pie & (vuela > -.25) & (vuela < 1.6)
    zmin = np.where(alarga, minimo - .3, bajo)
    en_base = np.abs(xyz[:, 2] - k.z0[de]) < .02
    m = muro[de]
    xyz[m & en_base, 2] = zmin[de][m & en_base]
    xyz[m, 2] = np.maximum(xyz[m, 2], zmin[de][m])
    total["bases_alargadas"] = int(np.unique(pieza[alarga & (vuela > .02)]).size)

    # --- Fachadas ---
    idx = np.flatnonzero(muro)
    t, origen, ancho = planos(k, idx, pieza)
    lugar = np.full(len(k.g), -1)
    lugar[idx] = np.arange(len(idx))
    ref = np.array([435000.0, 4471000.0])
    pz = pieza
    f = fichas.reindex(piezas.id_3d)
    semilla = np.abs(piezas.id_3d.values)
    est = estilo(f.reset_index(drop=True), semilla)
    # en escalones, para que el material lo recupere exacto aunque la tarjeta grafica lo interpole entre vertices
    azar = (np.floor((semilla * 2654435761 % 2 ** 32) / 2 ** 32 * AZARES) + .5) / AZARES
    tintes = np.array([v for _, v in ESTILOS], np.float32)
    tinte = tintes[est, (azar * 997).astype(int) % tintes.shape[1]] * (1 + (azar[:, None] - .5) * .10)
    q = shapely.get_coordinates(shapely.point_on_surface(huella))
    z_pie = f["z_suelo"].fillna(pd.Series(suelo(q[:, 0], q[:, 1]), index=f.index)).values
    cima = np.full(len(piezas), -np.inf)
    np.maximum.at(cima, pz, k.z1)
    altura = np.where(np.isfinite(f["altura_media"].values.astype(float)), f["altura_media"].values.astype(float), cima - z_pie)
    altura = np.clip(altura, 2.5, None)
    plantas = f["plantas_pred"].values.astype(float)
    tipica = np.where(est == EST["nave"], 4.8, np.where(est == EST["equipamiento"], 3.5, 3.0))
    hp = altura / np.maximum(plantas, 1)
    mal = ~np.isfinite(hp) | (hp < 2.6) | (hp > 4.6)
    hp = np.where(mal, altura / np.maximum(1, np.round(altura / tipica)), hp)
    total["planta_media_m"] = round(float(np.median(hp[(piezas.capa == EDIFICIO).values])), 2)
    aviso("fachadas repartidas")

    # --- Color de las cubiertas ---
    cub = np.flatnonzero(tipo == CUBIERTA)
    orden = cub[np.argsort(k.centro[cub, 2])]
    forma = z.shape
    marca = rasterio.features.rasterize(((s, n + 1) for n, s in enumerate(shapely.force_2d(k.g[orden]))), forma, transform=tr, dtype=np.int32)
    from clases_suelo import lee_orto
    rgb = lee_orto(forma, tr)
    luz = rgb.mean(0)
    s = (marca > 0) & (luz > 70)
    cuenta = np.bincount(marca[s], minlength=len(orden) + 1)
    col = np.stack([np.bincount(marca[s], weights=rgb[i][s], minlength=len(orden) + 1) for i in range(3)], 1) / np.maximum(cuenta, 1)[:, None]
    col[cuenta < 6] = np.nan
    tejado = np.full((len(k.g), 3), np.nan)
    tejado[orden] = col[1:]
    # las caras pequenas o en sombra toman el color medio del edificio, y si no hay, un gris claro
    sabe = np.isfinite(tejado[:, 0])
    medio = np.stack([np.bincount(pz[sabe], weights=tejado[sabe, i] * k.area[sabe], minlength=len(piezas)) for i in range(3)], 1) / np.maximum(np.bincount(pz[sabe], weights=k.area[sabe], minlength=len(piezas)), 1e-6)[:, None]
    medio[medio.sum(1) == 0] = (168, 160, 150)
    tejado[~sabe] = medio[pz[~sabe]]
    aviso("cubiertas con su color")

    # --- Triangulos ---
    v, uv0, uv1, uv2, color, normal, caras_t, mat, de_pieza = [], [], [], [], [], [], [], [], []
    n = 0
    ij = np.zeros((len(k.xyz), 2))
    m = muro[de]
    l = lugar[de[m]]
    ij[m, 0] = np.einsum("ij,ij->i", xyz[m, :2] - ref, t[l]) - origen[l]
    ij[m, 1] = xyz[m, 2]
    ij[~m] = xyz[~m, :2]
    huecos_int = shapely.get_num_interior_rings(k.g) > 0
    modulos = np.where(ancho >= 1.7, np.maximum(1, np.round(ancho / MODULO)), 0)
    num = k.n - 1
    simples = (num == 4) & muro
    # cuadrilateros de muro, de golpe
    qi = np.flatnonzero(simples)
    a = k.ini[qi][:, None] + np.arange(4)
    base_v = xyz[a]
    plano2 = ij[a]
    d1 = np.abs((plano2[:, 2, 0] - plano2[:, 0, 0]))
    tri = np.tile([[0, 2, 1], [0, 3, 2]], (len(qi), 1, 1)) + (np.arange(len(qi)) * 4)[:, None, None]
    P, I = [base_v.reshape(-1, 3)], [tri.reshape(-1, 3)]
    J = [np.repeat(qi, 4)]
    U = [plano2.reshape(-1, 2)]
    TC = [np.repeat(qi, 2)]
    n = len(qi) * 4
    del d1
    for i in np.flatnonzero(~simples):
        s = slice(k.ini[i], k.ini[i] + num[i])
        pts, pl = xyz[s], ij[s]
        cortes = [len(pts)]
        if huecos_int[i]:
            for r in k.g[i].interiors:
                e = shapely.get_coordinates(r, include_z=True)[:-1]
                if muro[i]:
                    e2 = np.column_stack([(e[:, :2] - ref) @ t[lugar[i]] - origen[lugar[i]], e[:, 2]])
                else:
                    e2 = e[:, :2]
                pts, pl = np.concatenate([pts, e]), np.concatenate([pl, e2])
                cortes.append(len(pts))
        w = mapbox_earcut.triangulate_float64(pl - pl.mean(0), np.array(cortes, np.uint32)).reshape(-1, 3).astype(np.int64)
        if not len(w):
            continue
        P.append(pts); U.append(pl); J.append(np.full(len(pts), i)); I.append(w + n); TC.append(np.full(len(w), i))
        n += len(pts)
    P, U, J, I, TC = (np.concatenate(x) for x in (P, U, J, I, TC))
    # el giro de cada triangulo tiene que seguir la normal de su cara
    nt = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
    area = np.linalg.norm(nt, axis=1) / 2
    al_reves = np.einsum("ij,ij->i", nt, k.normal[TC]) < 0
    I[al_reves] = I[al_reves][:, ::-1]
    vale = area > 1e-4
    I, TC, nt, area = I[vale], TC[vale], nt[vale], area[vale]
    usados, inv = np.unique(I, return_inverse=True)
    P, U, J, I = P[usados], U[usados], J[usados], inv.reshape(-1, 3)
    es_muro = muro[J]
    l = lugar[J]
    pj = pz[J]
    ciego = medianera[J] | np.where(es_muro, modulos[l] == 0, True)
    uv0 = np.where(es_muro[:, None], np.column_stack([U[:, 0], P[:, 2] - z_pie[pj]]), np.column_stack([P[:, 0] - ref[0], P[:, 1] - ref[1]]))
    # en cubiertas inclinadas el eje v sigue la pendiente, para que las tejas miren hacia abajo
    nj = k.normal[J]
    inclinada = ~es_muro & (nj[:, 2] < .985) & (nj[:, 2] > .17)
    hh = np.maximum(np.linalg.norm(nj[:, :2], axis=1), 1e-9)
    cx, cy = nj[:, 0] / hh, nj[:, 1] / hh
    rel = P[:, :2] - ref
    uv0[inclinada] = np.column_stack([-rel[:, 0] * cy + rel[:, 1] * cx, (rel[:, 0] * cx + rel[:, 1] * cy) / np.maximum(nj[:, 2], .2)])[inclinada]
    uv1 = np.where(es_muro[:, None], np.column_stack([U[:, 0] / np.maximum(ancho[l], .01) * modulos[l], (P[:, 2] - z_pie[pj]) / hp[pj]]), 0)
    cara_alto = (k.z1[J] - z_pie[pj]) / hp[pj]
    uv2 = np.column_stack([est[pj] + azar[pj], np.where(es_muro, cara_alto, 0)])
    color = np.where(es_muro[:, None], tinte[pj], tejado[J])
    alfa = np.where(es_muro, np.where(ciego, 0, 255), np.where(inclinada, 255, 0))
    color = np.column_stack([np.clip(color, 0, 255), alfa]).round().astype(np.uint8)
    # normales: la de la cara; en cubiertas alabeadas, la de cada triangulo pesa mas que un plano medio que no existe
    normal = nj.copy()
    total["m2_muro_visto"] = round(float(area[muro[TC]].sum()))
    total["triangulos"], total["vertices"] = len(I), len(P)
    aviso("triangulado")

    # --- Celda y baldosa de cada pieza, y orden por pieza ---
    e0, n0, _ = c.origen()
    ci, cj = np.floor((q[:, 0] - e0) / c.LADO_CELDA).astype(int), np.floor((n0 - q[:, 1]) / c.LADO_CELDA).astype(int)
    nombre = np.array([f"{'E' if a >= 0 else 'O'}{abs(a):02d}_{'S' if b >= 0 else 'N'}{abs(b):02d}" for a, b in zip(ci, cj)])
    g = c.celdas()
    for i in np.flatnonzero(~np.isin(nombre, g.celda)):          # con el centro fuera del mapa: va con la celda que mas pisa
        nombre[i] = g.celda.iloc[int(np.argmax(shapely.area(shapely.intersection(g.geometry.values, huella[i]))))]
    piezas["celda"] = nombre
    piezas["baldosa"] = (np.floor((q[:, 0] - e0 - ci * 256) / 64) + 4 * np.floor((n0 - cj * 256 - q[:, 1]) / 64)).astype(int)
    piezas["e"], piezas["n"], piezas["z_pie"], piezas["planta_m"] = q[:, 0].round(2), q[:, 1].round(2), z_pie.round(2), hp.round(3)
    piezas["estilo"] = [ESTILOS[i][0] for i in est]
    piezas["anio"], piezas["plantas"], piezas["uso"] = f["anio_desde"].values, f["plantas_pred"].values, f["uso"].fillna("").values
    piezas["z_max"] = cima.round(2)
    ot = np.argsort(pz[TC], kind="stable")
    I, TC = I[ot], TC[ot]
    ov = np.argsort(pj, kind="stable")
    inv = np.empty(len(ov), np.int64)
    inv[ov] = np.arange(len(ov))
    I = inv[I]
    corta = lambda a: np.searchsorted(a, np.arange(len(piezas) + 1))
    np.savez(c.PROCESADOS / "mallas_edificios.npz", vertices=P[ov], normales=normal[ov].astype(np.float32), uv0=uv0[ov].astype(np.float32), uv1=uv1[ov].astype(np.float32),
             uv2=uv2[ov].astype(np.float32), color=color[ov], caras=I.astype(np.int32), material=np.where(muro[TC], 0, 1).astype(np.uint8),
             pieza_v=corta(pj[ov]), pieza_t=corta(pz[TC]))
    piezas.to_csv(c.PROCESADOS / "piezas_malla.csv", index=False)
    e = piezas[(piezas.capa == EDIFICIO)]
    (c.PROYECTO / "Informes").mkdir(exist_ok=True)
    e.assign(estado="PENDIENTE DE FOTO")[["id_3d", "zona", "celda", "e", "n", "anio", "plantas", "uso", "estilo", "estado"]].to_csv(
        c.PROYECTO / "Informes" / "fachadas_pendientes.csv", index=False, encoding="utf-8")
    vacias = piezas[np.diff(corta(pz[TC])) == 0]
    total |= {"piezas": len(piezas), "edificios": len(e), "levantados_por_altura": len(sin), "sin_malla": vacias.id_3d.tolist(),
              "por_estilo": e.estilo.value_counts().to_dict()}
    c.guarda_resultado("mallas_edificios", total)
    print(*(f"  {a}: {b}" for a, b in total.items()), sep="\n")
    aviso("guardado")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
