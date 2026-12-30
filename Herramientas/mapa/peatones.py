"""Red por la que andan los peatones: aceras, paseos y caminos de parque, unidos por los pasos de cebra.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/peatones.py

El suelo que se puede pisar sale de las superficies de la cartografia (clases_50cm.tif), menos edificios, muros, vallas, arboles y
mobiliario. Su eje medio es la red: un punto cada 2-3 m con el hueco libre que tiene a los lados. Los pasos de peatones son de
OpenStreetMap, asi que los enlaces que cruzan la calzada van en un fichero aparte (ODbL).

Salida en Content/LatinaSur/Generado/Datos: red_peatonal.bin (puntos, enlaces y bancos) y red_peatonal_osm.bin (cruces). Los lee LatinaSurGente.
Formato: "LSP1", numero de puntos, de enlaces y de bancos (int32); puntos (x, y, z en cm, hueco en cm, ambiente: 5 x float32);
enlaces (2 x int32); bancos (x, y, z, giro: 4 x float32). El de cruces: "LSX1", numero (int32) y (a, b: 2 x int32) por cruce.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.features
import shapely
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from skimage.morphology import skeletonize

import comun as c
from clases_suelo import CARTO, COD, GRUPO

SALE = c.PROYECTO / "Content/LatinaSur/Generado/Datos"
PISABLE = ("acera", "isleta", "vado", "pavimento", "bordillo", "escalon", "tierra")
VALLAS = ("01_muro_contencion_l", "01_muro_pared_tapia_l", "01_alambrada_l", "01_verja_l", "01_valla_l", "01_barandilla_l", "07_seto_l", "01_edificio_fachada_l")
HUECO = .45                                      # lo minimo a cada lado del eje, en metros
RESPIRO = {"Arbolado": .3, "Alumbrado": .2, "Bancos": .7, "Bolardos": .15, "Contenedores": 1.1, "Fuentes": .7, "Marquesinas": 1.3, "Mesas": 1.2, "Papeleras": .3, "Paradas": .2, "Semaforos": .2, "Senales": .2}
MINIMO = 60.0                                    # metros: los trozos de red mas cortos no llevan a ningun sitio


def pisable() -> tuple[np.ndarray, rasterio.Affine]:
    with rasterio.open(c.PROCESADOS / "clases_50cm.tif") as f:
        clases, tr = f.read(1), f.transform
    m = np.isin(clases, [COD[k] for k in PISABLE])
    lineas = np.concatenate([gpd.read_file(c.PROCESADOS / CARTO, layer=k).geometry.values for k in VALLAS])
    m &= rasterio.features.rasterize(((g, 1) for g in shapely.force_2d(lineas)), m.shape, transform=tr, all_touched=True, dtype="uint8") == 0
    t = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    t = t[t.tipo.isin(RESPIRO)]
    bultos = shapely.buffer(shapely.points(t.e, t.n), t.tipo.map(RESPIRO).to_numpy())
    m &= rasterio.features.rasterize(((g, 1) for g in bultos), m.shape, transform=tr, all_touched=False, dtype="uint8") == 0
    return m, tr


def red(m: np.ndarray, tr) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Puntos (este, norte), enlaces y hueco libre de cada punto."""
    # dos pixeles por metro son pocos para una acera de 1,5 m: se afina antes de sacar el eje
    libre = ndimage.distance_transform_edt(m) * tr.a
    eje = skeletonize(ndimage.binary_closing(libre >= HUECO, iterations=1))
    f, k = np.nonzero(eje)
    n = len(f)
    lugar = np.full(m.shape, -1, np.int32)
    lugar[f, k] = np.arange(n)
    pares = []
    for df, dk in ((0, 1), (1, 0), (1, 1), (1, -1)):
        f2, k2 = f + df, k + dk
        ok = (f2 < m.shape[0]) & (k2 >= 0) & (k2 < m.shape[1])
        v = np.where(ok, lugar[np.minimum(f2, m.shape[0] - 1), np.clip(k2, 0, m.shape[1] - 1)], -1)
        if df and dk:                            # en diagonal, solo si no hay camino recto
            recto = (lugar[f, np.clip(k2, 0, m.shape[1] - 1)] >= 0) | (lugar[np.minimum(f2, m.shape[0] - 1), k] >= 0)
            v = np.where(recto, -1, v)
        i = np.flatnonzero(v >= 0)
        pares.append(np.column_stack([i, v[i]]))
    pares = np.concatenate(pares)
    xy = np.column_stack([tr.c + (k + .5) * tr.a, tr.f - (f + .5) * tr.a])
    hueco = libre[f, k]
    grado = np.bincount(pares.ravel(), minlength=n)
    # de cada cadena de pixeles quedan los extremos y un punto cada 2,5 m
    vec = [[] for _ in range(n)]
    for a, b in pares:
        vec[a].append(b)
        vec[b].append(a)
    fijo = grado != 2
    visto = np.zeros(n, bool)
    enlaces, usados = [], np.zeros(n, bool)

    def sigue(a, b):
        cadena = [a, b]
        while not fijo[cadena[-1]]:
            visto[cadena[-1]] = True
            s = [q for q in vec[cadena[-1]] if q != cadena[-2]]
            if not s or s[0] == a:
                break
            cadena.append(s[0])
        return cadena

    for a in np.flatnonzero(fijo):
        for b in vec[a]:
            if visto[b] or (fijo[b] and b < a):
                continue
            q = np.array(sigue(a, b))
            largo = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy[q], axis=0), axis=1))]
            if (grado[q[-1]] == 1 or grado[a] == 1) and largo[-1] < max(4.0, 1.6 * hueco[q].max()):
                continue                         # puntas que solo van hacia una esquina
            pasos = max(1, round(largo[-1] / 2.5))
            q = q[np.unique(np.searchsorted(largo, np.linspace(0, largo[-1], pasos + 1) - 1e-6))]
            enlaces.append(np.column_stack([q[:-1], q[1:]]))
            usados[q] = True
    e = np.concatenate(enlaces)
    e = e[e[:, 0] != e[:, 1]]
    # solo trozos con recorrido
    _, grupo = connected_components(coo_matrix((np.ones(len(e)), e.T), (n, n)), directed=False)
    d = np.linalg.norm(xy[e[:, 0]] - xy[e[:, 1]], axis=1)
    bien = np.bincount(grupo[e[:, 0]], d, minlength=grupo.max() + 1) >= MINIMO
    e = e[bien[grupo[e[:, 0]]]]
    quedan, i = np.unique(e, return_inverse=True)
    e = np.unique(np.sort(i.reshape(-1, 2), axis=1), axis=0)
    xy, hueco = xy[quedan], hueco[quedan]
    for _ in range(3):                           # fuera el escalonado de los pixeles
        s, g = np.zeros_like(xy), np.bincount(e.ravel(), minlength=len(xy))
        np.add.at(s, e[:, 0], xy[e[:, 1]])
        np.add.at(s, e[:, 1], xy[e[:, 0]])
        nuevo = np.where((g == 2)[:, None], .5 * xy + .5 * s / np.maximum(g, 1)[:, None], xy)
        xy = nuevo
    return xy, e, hueco


def cruces(xy: np.ndarray) -> tuple[np.ndarray, int]:
    """Enlaces de acera a acera por los pasos de peatones."""
    p = gpd.read_file(c.PROCESADOS / "osm" / "viario.gpkg", layer="pasos")
    t = gpd.read_file(c.PROCESADOS / "osm" / "viario.gpkg", layer="tramos").geometry.values
    q = p.geometry.values
    j = shapely.STRtree(t).query_nearest(q, all_matches=False)[1]
    s = shapely.line_locate_point(t[j], q)
    a, b = (shapely.get_coordinates(shapely.line_interpolate_point(t[j], np.clip(s + d, 0, shapely.length(t[j])))) for d in (-1.5, 1.5))
    u = (b - a) / np.maximum(np.linalg.norm(b - a, axis=1, keepdims=True), 1e-6)
    m = np.stack([-u[:, 1], u[:, 0]], 1)
    centro = shapely.get_coordinates(q)
    arbol = shapely.STRtree(shapely.points(xy))
    fin = []
    for lado in (1, -1):
        borde = centro + lado * m * p.ancho_m.to_numpy()[:, None] / 2
        i, k = arbol.query(shapely.points(borde), predicate="dwithin", distance=11.0)
        fuera = ((xy[k] - borde[i]) * lado * m[i]).sum(1)          # metros mas alla del bordillo
        de_lado = np.abs(((xy[k] - borde[i]) * u[i]).sum(1))
        bien = fuera > .2
        i, k, coste = i[bien], k[bien], fuera[bien] + 1.6 * de_lado[bien]
        o = np.lexsort((coste, i))
        i, k = i[o], k[o]
        r = np.full(len(q), -1)
        r[i[::-1]] = k[::-1]
        fin.append(r)
    ok = (fin[0] >= 0) & (fin[1] >= 0) & (fin[0] != fin[1])
    return np.unique(np.sort(np.column_stack(fin)[ok], axis=1), axis=0), int((~ok).sum())


def ambiente(xy: np.ndarray) -> np.ndarray:
    """Cuanta gente corresponde a cada punto: mas cerca de comercios, estaciones y paradas; menos en el margen."""
    ed = pd.read_csv(c.PROCESADOS / "piezas_malla.csv")
    r = np.full(len(xy), .35)
    s = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    focos = [(s[s.tipo == "Marquesinas"][["e", "n"]].to_numpy(), 30, .5)]
    comercio = ed[ed.uso.astype(str).str.contains("omerc")][["e", "n"]].to_numpy()
    if len(comercio):
        focos.append((comercio, 45, .8))
    import json
    for h in json.loads((c.PROYECTO / "Datos/hitos.json").read_text(encoding="utf-8"))["hitos"]:
        if h["id"] in ("intercambiador_aluche", "plaza_aluche", "mercado_las_aguilas"):
            focos.append((np.array([h["centro_utm"][:2]]), 110, 1.6))
    for p, radio, peso in focos:
        i, d = shapely.STRtree(shapely.points(p)).query_nearest(shapely.points(xy), return_distance=True, all_matches=False)
        v = np.zeros(len(xy))
        v[i[0]] = d
        r += peso * np.exp(-(v / radio) ** 2)
    calle = gpd.read_file(c.PROCESADOS / "callejero.gpkg", layer="viales")
    rf = calle[calle["nombre"].astype(str).str.contains("Rafael Finat|RAFAEL FINAT")].geometry.values
    if len(rf):
        d = shapely.distance(shapely.union_all(rf), shapely.points(xy))
        r += 1.4 * np.exp(-(d / 12) ** 2)
    return np.where(shapely.contains_xy(c.nucleo(), xy), r, r * .5)


def main() -> int:
    t0 = time.monotonic()
    m, tr = pisable()
    xy, e, hueco = red(m, tr)
    x, dentro = cruces(xy), None
    x, sin = x
    with rasterio.open(c.PROCESADOS / "alturas_suelo_50cm.tif") as f, rasterio.open(c.PROCESADOS / "clases_50cm.tif") as g:
        alt, cl = f.read(), g.read(1)
    fi, k = ((tr.f - xy[:, 1]) / tr.a).astype(int), ((xy[:, 0] - tr.c) / tr.a).astype(int)
    z = alt[GRUPO[cl[fi, k]], fi, k]
    vida = ambiente(xy)
    b = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    b = b[b.modelo == "banco_madera"]
    fi, k = ((tr.f - b.n.to_numpy()) / tr.a).astype(int), ((b.e.to_numpy() - tr.c) / tr.a).astype(int)
    zb = alt[GRUPO[cl[fi, k]], fi, k] + b.dz.to_numpy()
    SALE.mkdir(parents=True, exist_ok=True)
    pts = np.column_stack([*c.a_unreal(*xy.T, z), hueco * 100, vida]).astype("<f4")
    bancos = np.column_stack([*c.a_unreal(b.e.to_numpy(), b.n.to_numpy(), zb), b.giro.to_numpy()]).astype("<f4")
    with open(SALE / "red_peatonal.bin", "wb") as s:
        s.write(b"LSP1" + np.array([len(pts), len(e), len(bancos)], "<i4").tobytes() + pts.tobytes() + e.astype("<i4").tobytes() + bancos.tobytes())
    with open(SALE / "red_peatonal_osm.bin", "wb") as s:
        s.write(b"LSX1" + np.array([len(x)], "<i4").tobytes() + x.astype("<i4").tobytes())
    d = np.linalg.norm(xy[e[:, 0]] - xy[e[:, 1]], axis=1)
    todo = np.concatenate([e, x])
    _, grupo = connected_components(coo_matrix((np.ones(len(todo)), todo.T), (len(xy), len(xy))), directed=False)
    mayor = np.bincount(grupo).argmax()
    r = {"puntos": len(xy), "enlaces": len(e), "km": round(float(d.sum()) / 1000, 1), "pasos_unidos": len(x), "pasos_sin_acera_a_los_dos_lados": sin, "enlace_max_m": round(float(d.max()), 1),
         "en_la_red_mayor": round(float((grupo == mayor).mean()), 3), "trozos": int(grupo.max() + 1), "bancos": len(bancos), "hueco_mediano_m": round(float(np.median(hueco)), 2)}
    np.savez_compressed(c.PROCESADOS / "red_peatonal.npz", xy=xy, e=e, x=x, hueco=hueco, vida=vida)
    c.guarda_resultado("peatones", r)
    print(r, f"{time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
