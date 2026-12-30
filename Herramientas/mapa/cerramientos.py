"""Muros, vallas y setos: donde los dibuja la cartografia 1:1000 y con la altura que tienen.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/cerramientos.py

La cota de esas lineas va por arriba, asi que da la altura de los muros. La de los setos sale del vuelo de 2023 (cimas_50cm.tif),
que ademas dice cuales ya no estan. Cuando la cota de una valla no puede ser la de su remate se usa la altura corriente de su tipo y
queda anotada como supuesta. Los materiales son provisionales: ninguna fuente los da.

Salida en Datos/procesados: cerramientos.gpkg (muros con la cota de arriba; vallas; setos con su altura en la z) y
resultados/cerramientos.json. La funcion cerramientos() hace con eso las mallas y los panos de cada celda.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import a_mano
import comun as c
import hitos_3d as hitos
import viaducto
from clases_suelo import CARTO
from formas import Cuerpo, seguidas
from malla_suelo import BALDOSA, HOLGURA, Raster

SALIDA = "cerramientos.gpkg"
MACIZOS = {"01_muro_contencion_l": "contencion", "01_muro_pared_tapia_l": "tapia"}
# capa: modelo, altura corriente
VALLAS = {"01_verja_l": ("verja", 1.6), "01_valla_l": ("valla", 1.0), "01_alambrada_l": ("alambrada", 1.8), "01_barandilla_l": ("barandilla", 0.95),
          "01_cerramiento_sin_especificar_l": ("valla", 1.0)}
PANO = {"verja": (2.0, 1.6), "valla": (2.0, 1.0), "alambrada": (3.0, 1.8), "barandilla": (2.0, 0.95)}      # largo y alto del modelo
GRUESO, REMATE = 0.13, 0.16                      # medio grueso del muro y de su remate; tapan el escalon del terreno, que mide 0,12
SETO = 0.40                                      # medio grueso de un seto: 0,8 m es lo que da el perfil medio del vuelo
LADRILLOS = ((146, 98, 80), (136, 90, 74), (170, 142, 112), (128, 86, 74))


def lineas(capa: str) -> np.ndarray:
    """Lineas sueltas con su cota, sin las que vienen repetidas en dos hojas."""
    g = shapely.get_parts(gpd.read_file(c.PROCESADOS / CARTO, layer=capa).geometry.values)
    g = g[(shapely.get_dimensions(g) == 1) & (shapely.length(g) > .3)]
    _, i = np.unique(shapely.to_wkb(shapely.normalize(shapely.set_precision(shapely.force_2d(g), .02, mode="pointwise"))), return_index=True)
    return g[np.sort(i)]


def a_los_lados(p: np.ndarray, q: np.ndarray, m: float) -> tuple[np.ndarray, np.ndarray]:
    """Puntos a m metros a izquierda y derecha de cada vertice. q: a que linea pertenece."""
    igual = np.r_[q[1:] == q[:-1], False]
    d = np.zeros((len(p), 2))
    d[:-1] = p[1:, :2] - p[:-1, :2]
    d[~igual] = 0
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    antes = np.roll(d, 1, 0)
    antes[np.r_[True, q[1:] != q[:-1]]] = 0
    t = d + antes
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    n = np.stack([-t[:, 1], t[:, 0]], 1) * m
    return p[:, :2] + n, p[:, :2] - n


def grupos(g: np.ndarray, junto: float = .3) -> np.ndarray:
    """Numero de grupo de cada linea; las que se tocan van en el mismo, para que un muro no cambie de color a la mitad."""
    i, j = shapely.STRtree(g).query(g, predicate="dwithin", distance=junto)
    return connected_components(coo_matrix((np.ones(len(i), bool), (i, j)), (len(g), len(g))), directed=False)[1]


def con_z(g: np.ndarray, p: np.ndarray, z: np.ndarray) -> np.ndarray:
    return shapely.set_coordinates(g.copy(), np.column_stack([p[:, :2], z]))


def main() -> int:
    t0 = time.monotonic()
    caja = c.celdas().total_bounds
    clases, alturas, cimas = Raster("clases_50cm.tif", caja, 1, np.uint8), Raster("alturas_suelo_50cm.tif", caja, None, np.float32), Raster("cimas_50cm.tif", caja, 1, np.float32)
    suelo = lambda xy: alturas.del_suelo(clases, xy[:, 0], xy[:, 1])
    print(f"alturas leidas   {time.monotonic() - t0:.0f} s", flush=True)
    c.empieza_gpkg(SALIDA)
    r = {}

    tabla = []
    solo_xy = {capa: shapely.force_2d(lineas(capa)) for capa in MACIZOS}
    grupo = grupos(np.concatenate(list(solo_xy.values())))
    azar = np.random.default_rng(7).integers(0, len(LADRILLOS), grupo.max() + 1)[grupo]
    tono = dict(zip(MACIZOS, np.split(azar, np.cumsum([len(x) for x in solo_xy.values()])[:-1])))
    for capa, clase in MACIZOS.items():
        g = shapely.segmentize(lineas(capa), 2.0)
        p, q = shapely.get_coordinates(g, include_z=True, return_index=True)
        izq, der = (suelo(x) for x in a_los_lados(p, q, .75))
        alto = np.maximum(izq, der)
        bien = (p[:, 2] > alto + .15) & (p[:, 2] < alto + 3.5)
        z = np.clip(p[:, 2], alto + .15, alto + 3.5)
        tabla.append(gpd.GeoDataFrame({"clase": clase, "tono": tono[capa]}, geometry=con_z(g, p, z), crs=c.EPSG))
        largo = shapely.length(g)
        r[clase] = {"lineas": len(g), "km": round(largo.sum() / 1000, 1), "altura_sobre_el_lado_bajo_m": {f"p{k}": round(float(np.percentile(z - np.minimum(izq, der), k)), 2) for k in (10, 50, 90)},
                    "cota_fuera_de_lugar_pct": round(float(100 * (1 - bien.mean())), 1)}
    c.guarda(c.marca_zona(viaducto.sin_petos(pd.concat(tabla, ignore_index=True))), SALIDA, "muros")

    tabla = []
    for capa, (modelo, corriente) in VALLAS.items():
        g = lineas(capa)
        p, q = shapely.get_coordinates(g, include_z=True, return_index=True)
        h = p[:, 2] - np.maximum(*(suelo(x) for x in a_los_lados(p, q, .4)))
        m = pd.Series(h).groupby(q).median().reindex(range(len(g))).to_numpy()
        vale = (m >= .5 * corriente) & (m <= 2.2 * corriente)
        d = gpd.GeoDataFrame({"modelo": modelo, "alto_m": np.where(vale, m, corriente).round(2), "supuesta": ~vale}, geometry=shapely.simplify(shapely.force_2d(g), .1), crs=c.EPSG)
        tabla.append(d)
        largo = shapely.length(g)
        r[capa[3:-2]] = {"lineas": len(g), "km": round(largo.sum() / 1000, 1), "km_con_altura_supuesta": round(largo[~vale].sum() / 1000, 1), "altura_medida_mediana_m": round(float(np.median(m[vale])), 2)}
    c.guarda(c.marca_zona(pd.concat(tabla, ignore_index=True)), SALIDA, "vallas")

    g = shapely.segmentize(lineas("07_seto_l"), 1.0)
    p, q = shapely.get_coordinates(g, include_z=True, return_index=True)
    piso = np.mean([suelo(x) for x in a_los_lados(p, q, .7)], 0)
    a, b = a_los_lados(p, q, .25)
    h = np.maximum.reduce([cimas.cerca(x[:, 0], x[:, 1]) for x in (a, p, b)]) - piso
    s = pd.DataFrame({"q": q, "h": np.where((h > .3) & (h < 2.6), h, np.nan), "raso": h < .2, "cota": p[:, 2] - piso})
    por = s.groupby("q").agg(h=("h", "median"), raso=("raso", "mean"), cota=("cota", "median")).reindex(range(len(g)))
    ya_no = (por.raso > .6).to_numpy()
    medido = por.h.notna().to_numpy()
    linea = por.h.where(por.h.notna(), por.cota.where(por.cota.between(.35, 2.0), 1.0)).to_numpy()
    # un seto se recorta parejo: lo que sube mucho mas es la copa de un arbol que tiene encima
    baja = s.groupby("q").h.quantile(.35).reindex(range(len(g))).fillna(pd.Series(linea)).to_numpy()
    v = np.clip(s.h.where(s.h.notna(), pd.Series(linea[q])).to_numpy(), .8 * baja[q], 1.18 * baja[q])
    iguales = lambda k: np.r_[q[k:] == q[:-k], np.zeros(k, bool)]
    for _ in range(2):                           # suaviza a lo largo sin salirse de cada seto
        delante, detras = np.where(iguales(1), np.roll(v, -1), v), np.where(np.roll(iguales(1), 1), np.roll(v, 1), v)
        v = (detras + 2 * v + delante) / 4
    largo = shapely.length(g)
    d = gpd.GeoDataFrame({"medido": medido}, geometry=con_z(g, p, np.clip(v, .35, 2.5)), crs=c.EPSG)[~ya_no]
    c.guarda(c.marca_zona(d.reset_index(drop=True)), SALIDA, "setos")
    r["seto"] = {"lineas": int((~ya_no).sum()), "km": round(largo[~ya_no].sum() / 1000, 1), "km_que_ya_no_estan_en_2023": round(largo[ya_no].sum() / 1000, 1),
                 "km_sin_medida_del_vuelo": round(largo[~ya_no & ~medido].sum() / 1000, 1), "altura_mediana_m": round(float(np.median(linea[~ya_no])), 2)}
    c.guarda_resultado("cerramientos", r)
    for k, x in r.items():
        print(k, x)
    print(f"cerramientos.gpkg escrito   {time.monotonic() - t0:.0f} s")
    return 0


# --- Mallas de una celda --------------------------------------------------------------------------------------

def _lee(capa: str, caja) -> gpd.GeoDataFrame:
    g = gpd.read_file(c.PROCESADOS / SALIDA, layer=capa, bbox=caja)
    for p in a_mano.de(caja):                    # la cartografia dibuja los peraltes del pumptrack como muros
        g.geometry = shapely.difference(g.geometry.values, p.zona if capa == "muros" else shapely.buffer(p.asfalto, 1))
        g = g[~g.is_empty].explode(ignore_index=True)
        g = g[g.geom_type == "LineString"].reset_index(drop=True)
    for zona in hitos.de(caja)[1] if capa == "muros" else ():                      # tapias que dibuja hitos_3d.py
        g.geometry = shapely.difference(g.geometry.values, zona)
        g = g[~g.is_empty].explode(ignore_index=True)
        g = g[g.geom_type == "LineString"].reset_index(drop=True)
    return g


def _trocea(g: np.ndarray, cajas: np.ndarray):
    """Trozos de linea que caen en cada baldosa: indice de la baldosa, indice de la linea y trozo."""
    k, i = shapely.STRtree(g).query(cajas, predicate="intersects")
    x = shapely.intersection(g[i], cajas[k])
    x, j = shapely.get_parts(shapely.line_merge(x), return_index=True)
    ok = (shapely.get_dimensions(x) == 1) & (shapely.length(x) > .03)
    return k[j[ok]], i[j[ok]], x[ok]


def revuelto(xy: np.ndarray, semilla: int) -> np.ndarray:
    """Numero de 0 a 1 que depende solo del sitio, con 1 cm de detalle."""
    e = np.round(np.asarray(xy)[:, :2] * 100).astype(np.int64)
    n = (e[:, 0] * 73856093 ^ e[:, 1] * 19349663 ^ semilla * 83492791) & 0xFFFFFFFF
    n = ((n ^ (n >> 15)) * 2654435761) & 0xFFFFFFFF
    return ((n ^ (n >> 13)) & 0xFFFFFF) / 0x1000000


def cerramientos(celda: str) -> tuple[list[tuple[str, Cuerpo]], list[tuple]]:
    """Mallas de muros y setos por baldosas de 64 m, y panos de valla: (modelo, posicion, giro, cabeceo, escalas, datos)."""
    x0, y0, x1, y1 = caja = c.celdas().set_index("celda").loc[celda].geometry.bounds
    amplia = (x0 - HOLGURA, y0 - HOLGURA, x1 + HOLGURA, y1 + HOLGURA)
    clases, alturas = Raster("clases_50cm.tif", amplia, 1), Raster("alturas_suelo_50cm.tif", amplia)
    suelo = lambda xy: alturas.del_suelo(clases, xy[:, 0], xy[:, 1])
    lado = round(c.LADO_CELDA / BALDOSA)
    cajas = np.array([shapely.box(x0 + (k % lado) * BALDOSA, y1 - (k // lado + 1) * BALDOSA, x0 + (k % lado + 1) * BALDOSA, y1 - (k // lado) * BALDOSA) for k in range(lado * lado)])
    cuerpos = [Cuerpo() for _ in cajas]

    muros = _lee("muros", caja)
    if len(muros):
        k, i, g = _trocea(muros.geometry.values, cajas)
        for (b, clase), j in pd.Series(range(len(g))).groupby([k, muros.clase.to_numpy()[i]]).groups.items():
            p, ini = seguidas(g[j])
            if len(ini) < 2:
                continue
            q = np.repeat(np.arange(len(ini) - 1), np.diff(ini))
            izq, der = (suelo(x) for x in a_los_lados(p, q, .75))
            pie, z = np.minimum(izq, der) - .3, p[:, 2]
            corona = z - .05
            w = np.ones(len(p))
            perfil = np.stack([np.stack([w * a, h], 1) for a, h in ((GRUESO, pie), (GRUESO, corona), (REMATE, corona), (REMATE, z), (-REMATE, z), (-REMATE, corona), (-GRUESO, corona), (-GRUESO, pie))], 1)
            if clase == "tapia":
                largas = shapely.get_num_coordinates(g[j]) >= 2
                tono = np.array(LADRILLOS)[muros.tono.to_numpy()[i[j]][largas]][q]
                pared = "muro_ladrillo"
            else:
                tono, pared = np.full((len(p), 3), (164, 160, 152)), "muro_revoco"
            piedra = "muro_piedra"
            # el remate lleva su color en el material; el del vertice es el de la pared
            cuerpos[b].extruye(p, ini, perfil, (pared, piedra, piedra, piedra, piedra, piedra, pared), tono)

    setos = _lee("setos", caja)
    if len(setos):
        k, i, g = _trocea(setos.geometry.values, cajas)
        for b, j in pd.Series(range(len(g))).groupby(k).groups.items():
            p, ini = seguidas(g[j])
            if len(ini) < 2:
                continue
            q = np.repeat(np.arange(len(ini) - 1), np.diff(ini))
            izq, der = (suelo(x) for x in a_los_lados(p, q, SETO))
            z = np.maximum(izq, der) + p[:, 2]
            v = [revuelto(p, s) * .10 - .05 for s in range(6)]
            alto = p[:, 2]
            perfil = np.stack([np.stack([a + d, h], 1) for a, d, h in (
                (SETO * .92, v[0], izq - .15), (SETO, v[1], izq + alto * .72), (SETO * .62, v[2], z + v[3]), (-SETO * .62, v[4], z + v[5]), (-SETO, v[0], der + alto * .72), (-SETO * .92, v[1], der - .15))], 1)
            m = revuelto(p[ini[:-1]], 9)[q, None]
            tono = np.array((50, 66, 36)) * (1 - m) + np.array((66, 82, 44)) * m
            cuerpos[b].extruye(p, ini, perfil, ("seto",) * 5, tono, suave=True, tapa=(0, 1, -2, -1))

    copias = []
    if len(setos):                               # encima del cuerpo macizo, metros de hojas de verdad
        p, q = shapely.get_coordinates(setos.geometry.values, include_z=True, return_index=True)
        i = np.flatnonzero(q[1:] == q[:-1])
        a, d, alto = p[i, :2], (p[i + 1] - p[i])[:, :2], (p[i, 2] + p[i + 1, 2]) / 2
        largo = np.linalg.norm(d, axis=1)
        i = largo > .08
        a, d, alto, largo = a[i], d[i], alto[i], largo[i]
        n = np.maximum(1, np.round(largo).astype(int))
        j = np.repeat(np.arange(len(a)), n)
        f = np.concatenate([(np.arange(x) + .5) / x for x in n]) if len(n) else np.zeros(0)
        m = a[j] + d[j] * f[:, None]
        ok = (m[:, 0] >= x0) & (m[:, 0] < x1) & (m[:, 1] >= y0) & (m[:, 1] < y1) & (alto[j] > .15)
        m, j = m[ok], j[ok]
        if len(m):
            u = d[j] / largo[j, None]
            nor = np.stack([-u[:, 1], u[:, 0]], 1) * SETO
            pie = np.minimum(suelo(m + nor), suelo(m - nor)) - .04
            delante, detras = suelo(m + u * .5), suelo(m - u * .5)
            vuelta = np.where(revuelto(m, 21) < .5, 0, 180)
            cabeceo = np.clip(np.degrees(np.arctan2(delante - detras, 1.0)), -30, 30) * np.where(vuelta == 0, 1, -1)
            copias.append(("seto_hojas", np.column_stack([m, pie]), -np.degrees(np.arctan2(u[:, 1], u[:, 0])) + vuelta, cabeceo,
                           np.column_stack([largo[j] / n[j] * 1.06, np.ones(len(m)), alto[j] + .06]), np.column_stack([.30 + .4 * revuelto(m, 22), np.zeros(len(m))])))
    vallas = _lee("vallas", caja)
    if len(vallas):
        p, q = shapely.get_coordinates(vallas.geometry.values, return_index=True)
        i = np.flatnonzero(q[1:] == q[:-1])
        a, d, q = p[i], p[i + 1] - p[i], q[i]
        largo = np.linalg.norm(d, axis=1)
        i = largo > .05
        a, d, q, largo = a[i], d[i], q[i], largo[i]
        modelo = vallas.modelo.to_numpy()[q].astype(object)
        mide = np.array([PANO[m] for m in modelo])
        # junto al lago del parque de las Cruces la barandilla es de rollizos de madera
        modelo[(modelo == "barandilla") & (shapely.distance(shapely.points(a), a_mano.lago()) < 14)] = "barandilla_madera"
        n = np.maximum(1, np.round(largo / mide[:, 0]).astype(int))
        j = np.repeat(np.arange(len(a)), n)
        f = np.concatenate([np.arange(x) for x in n]) / n[j]
        ini, fin = a[j] + d[j] * f[:, None], a[j] + d[j] * (f + 1 / n[j])[:, None]
        m = (ini + fin) / 2
        ok = (m[:, 0] >= x0) & (m[:, 0] < x1) & (m[:, 1] >= y0) & (m[:, 1] < y1)
        ini, fin, j = ini[ok], fin[ok], j[ok]
        if len(j):
            topes = muros.geometry.values if len(muros) else np.array([], dtype=object)
            arbol = shapely.STRtree(shapely.force_2d(topes))
            u = d[j] / largo[j, None]
            nor = np.stack([-u[:, 1], u[:, 0]], 1) * .4

            def pie(x):
                z = np.maximum(suelo(x + nor), suelo(x - nor))
                if len(topes):                   # sobre un muro, la valla arranca de su remate
                    k, t = arbol.query_nearest(shapely.points(x), max_distance=.3, all_matches=False)
                    if len(k):
                        s = shapely.line_locate_point(topes[t], shapely.points(x[k]))
                        z[k] = np.maximum(z[k], shapely.get_coordinates(shapely.line_interpolate_point(topes[t], s), include_z=True)[:, 2])
                return z
            za, zb = pie(ini), pie(fin)
            plano = np.linalg.norm(fin - ini, axis=1)
            giro = -np.degrees(np.arctan2(u[:, 1], u[:, 0]))
            cabeceo = np.clip(np.degrees(np.arctan2(zb - za, plano)), -45, 45)
            escala = np.stack([np.hypot(plano, zb - za) / mide[j, 0], np.ones(len(j)), vallas.alto_m.to_numpy()[q[j]] / mide[j, 1]], 1)
            for x in np.unique(modelo[j]):
                w = modelo[j] == x
                copias.append((f"valla_{x}", np.column_stack([ini[w], za[w]]), giro[w], cabeceo[w], escala[w], np.stack([np.full(w.sum(), .5), vallas.supuesta.to_numpy()[q[j[w]]].astype(float)], 1)))
    return [(f"SM_Cerramientos_{celda}_{b:02d}", x) for b, x in enumerate(cuerpos) if x.n], copias


if __name__ == "__main__":
    raise SystemExit(main())
