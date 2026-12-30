"""El viaducto del metro en Aluche: ejes y cota de las vias, y el suelo que hay debajo.

El modelo del terreno mezcla el tablero con la plaza y deja un monticulo donde se pasa andando y en coche. Aqui se sustituye por la plaza de
verdad, de un lado al otro, y las vias toman la cota de la cartografia 1:1000. Lo usan terreno.py, clases_suelo.py, malla_suelo.py,
copias.py y hitos_3d.py. Todo en coordenadas del viaducto: s, metros a lo largo (hacia el noroeste); d, metros a la izquierda (suroeste).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import shapely
from scipy import ndimage

import comun as c

P, Q = np.array([435476.0, 4470780.0]), np.array([435405.0, 4470874.0])
T = (Q - P) / np.linalg.norm(Q - P)
N = np.array([-T[1], T[0]])
DESDE, HASTA = -20.5, 150.0                      # de estribo a estribo
LADOS = (-20.5, 20.5)                            # hasta donde llega el monticulo
CARRIL, SUBE, ANDEN = 664.34, .30 / 145, 1.10    # cota del carril en s = 0, lo que gana por metro y lo que levanta el anden sobre el
PLAZA, LOSA, HONDO = 659.45, 660.25, 657.30      # suelo del vestibulo, de la losa que tapa la entrada de Cercanias y de su patio
VESTIBULO = (64.0, 114.0)
PATIO = (97.4, 20.9, 113.0, 36.4)                # la escalera hundida: s, d y s, d
CALLES = (31.0, 119.0)                           # a menos y a mas de aqui, por debajo pasa la calzada; en medio, la plaza


def local(e, n) -> tuple[np.ndarray, np.ndarray]:
    x, y = np.asarray(e, float) - P[0], np.asarray(n, float) - P[1]
    return x * T[0] + y * T[1], x * N[0] + y * N[1]


def mundo(s, d) -> np.ndarray:
    s, d = np.broadcast_arrays(np.asarray(s, float), np.asarray(d, float))
    return P + s[..., None] * T + d[..., None] * N


@lru_cache
def _vias():
    import geopandas as gpd
    g = gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="03_eje_ferrocarril_l", bbox=(435360, 4470740, 435520, 4470930)).geometry.values
    q = np.concatenate([shapely.get_coordinates(x) for x in shapely.get_parts(g)])
    s, d = local(q[:, 0], q[:, 1])
    r = {}
    for lado, m in (("sur", (d > 7) & (d < 16)), ("norte", (d < -2.4) & (d > -14))):
        k = np.flatnonzero(m & (s > -24) & (s < 156))
        k = k[s[k].argsort()]
        r[lado] = (s[k], d[k])
    return r


@lru_cache
def estanques() -> list:
    """Las dos fuentes de la plaza, con la cota que se da a la plaza a su alrededor."""
    import geopandas as gpd
    g = gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="05_estanque_p", bbox=(435360, 4470740, 435520, 4470930)).geometry.values
    r = []
    for x in shapely.get_parts(shapely.force_2d(g)):
        s, d = local(*shapely.get_coordinates(shapely.centroid(x))[0])
        if 60 < s < 95 and abs(d) < 40:
            r.append((x, 659.25 if d < 0 else PLAZA))
    return r


def rectangulo(s0, d0, s1, d1):
    return shapely.Polygon(mundo([s0, s1, s1, s0], [d0, d0, d1, d1]))


def vestibulo():
    s = np.linspace(*VESTIBULO, 9)
    return shapely.Polygon(np.vstack([mundo(s, eje("norte", s) + .6), mundo(s, eje("sur", s) - .6)[::-1]]))


def eje(lado: str, s) -> np.ndarray:
    """d de la via "sur" (la de la plaza de los autobuses) o "norte" a esa altura del viaducto."""
    return np.interp(s, *_vias()[lado])


def cota(s) -> np.ndarray:
    """El carril. En los estribos baja a encontrarse con el balasto."""
    return np.interp(s, [-32, DESDE, HASTA, 163], [663.98, CARRIL + DESDE * SUBE, CARRIL + HASTA * SUBE, 664.2])


def encima(s, d, margen: float = 2.65) -> np.ndarray:
    return (s > DESDE) & (s < HASTA) & (d < eje("sur", s) + margen) & (d > eje("norte", s) - margen)


def tablero():
    s = np.linspace(DESDE, HASTA, 60)
    return shapely.Polygon(np.vstack([mundo(s, eje("norte", s) - 2.65), mundo(s, eje("sur", s) + 2.65)[::-1]]))


def sin_petos(g):
    """Fuera los muros que la cartografia dibuja en el tablero: son sus petos y los andenes, y llegarian hasta el suelo. Los pone estacion.py."""
    g = g.copy()
    g.geometry = shapely.difference(g.geometry.values, tablero().buffer(1.2))
    g = g[~g.is_empty].explode(ignore_index=True)
    return g[g.geom_type == "LineString"].reset_index(drop=True)


def plaza(clase: np.ndarray, t, cod: dict) -> np.ndarray:
    """El suelo de ladrillo de la plaza: lo pisable entre las dos calles, menos el borde. Devuelve donde esta, para tenirlo."""
    donde = np.zeros(clase.shape, bool)
    w = _ventana(clase.shape, t, 34)
    if w is not None:
        v, s, d = w
        anda = np.isin(clase[v], [cod[k] for k in ("acera", "isleta", "pavimento")])
        m = ndimage.binary_erosion(anda, iterations=3) & (s > CALLES[0]) & (s < CALLES[1]) & (np.abs(d) < 50)
        clase[v][m] = cod["pavimento"]
        donde[v] = m
    return donde


def _ventana(forma, t, mas: float = 0):
    q = mundo(np.array([DESDE, HASTA, HASTA, DESDE]) + (-4, 4, 4, -4), np.array([LADOS[0], LADOS[0], LADOS[1], LADOS[1]]) + (-4 - mas, -4 - mas, 4 + mas, 4 + mas))
    j, i = (q[:, 0] - t.c) / t.a, (q[:, 1] - t.f) / t.e
    v = slice(max(0, int(i.min())), min(forma[0], int(i.max()) + 2)), slice(max(0, int(j.min())), min(forma[1], int(j.max()) + 2))
    if v[0].start >= v[0].stop or v[1].start >= v[1].stop:
        return None
    f, k = np.mgrid[v]
    return v, *local(t.c + (k + .5) * t.a, t.f + (f + .5) * t.e)


def _plancha(z: np.ndarray, t, zona, cota: float, funde: float) -> None:
    """Deja una zona a su cota y la une con lo de alrededor en unos metros."""
    x0, y0, x1, y1 = zona.buffer(funde + 1).bounds
    j0, j1, i0, i1 = (int(k) for k in ((x0 - t.c) / t.a, (x1 - t.c) / t.a, (y1 - t.f) / t.e, (y0 - t.f) / t.e))
    if j0 < 0 or i0 < 0 or j1 >= z.shape[1] or i1 >= z.shape[0]:
        return
    f, k = np.mgrid[i0:i1, j0:j1]
    r = shapely.distance(zona, shapely.points(t.c + (k + .5) * t.a, t.f + (f + .5) * t.e))
    w = np.clip(1 - r / funde, 0, 1)
    w = w * w * (3 - 2 * w)
    z[i0:i1, j0:j1] = z[i0:i1, j0:j1] * (1 - w) + cota * w


def allana(z: np.ndarray, t) -> None:
    """Quita el monticulo del terreno: entre los dos lados del viaducto, la plaza va de una cota a la otra. Tambien los estanques y el patio."""
    w = _ventana(z.shape, t)
    if w is None:
        return
    v, s, d = w
    largo = np.arange(DESDE - 2, HASTA - 1, .5)
    cotas = []
    for b, signo in zip(LADOS, (-1, 1)):
        m = []
        for k in (0, .6, 1.2):
            q = mundo(largo, b + signo * k)
            m.append(z[((q[:, 1] - t.f) / t.e).astype(int), ((q[:, 0] - t.c) / t.a).astype(int)])
        cotas.append(ndimage.gaussian_filter1d(ndimage.median_filter(np.median(m, 0), 11, mode="nearest"), 3, mode="nearest"))
    a, b = (np.interp(s, largo, x) for x in cotas)
    r = np.clip((d - LADOS[0]) / (LADOS[1] - LADOS[0]), 0, 1)
    funde = np.clip(np.minimum(d - LADOS[0], LADOS[1] - d) / 1.5, 0, 1) * ((s > DESDE) & (s < HASTA - 2.5))
    z[v] = z[v] * (1 - funde) + (a * (1 - r) + b * r) * funde
    for zona, h in estanques():
        _plancha(z, t, zona.buffer(2.0), h, 5.0)
    _plancha(z, t, shapely.union_all([vestibulo().buffer(1.6), rectangulo(*PATIO).buffer(1.2)]), PLAZA, 4.0)
    _plancha(z, t, rectangulo(PATIO[2] - .4, 22.0, 124.0, 37.5), LOSA, 2.5)


def clase_debajo(clase: np.ndarray, s: np.ndarray, d: np.ndarray, cod: dict) -> np.ndarray:
    """Lo que hay bajo el tablero: calzada donde pasan las calles y plaza en medio, sin balasto ni taludes."""
    m = encima(s, d, 3.2) & np.isin(clase, [cod[k] for k in ("balasto", "tierra", "edificio", "jardin", "pavimento")])
    r = clase.copy()
    r[m] = np.select([s[m] < -17, s[m] < -14.5, s[m] < 8, (s[m] < CALLES[0]) | (s[m] > CALLES[1])], [cod["bici"], cod["acera"], cod["asfalto"], cod["calzada"]], cod["pavimento"])
    return r


def limpia(clase: np.ndarray, t, cod: dict) -> None:
    w = _ventana(clase.shape, t)
    if w is not None:
        clase[w[0]] = clase_debajo(clase[w[0]], w[1], w[2], cod)
