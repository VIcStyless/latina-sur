"""Sitios trazados a mano sobre la ortofoto municipal de 2023, porque la cartografia 1:1000 no los dibuja: el circuito de pumptrack y
lo que rodea al lago, en el parque de las Cruces.

Pumptrack: El trazado de los carriles se ha seguido a ojo sobre la ortofoto; los
monticulos y los peraltes no: son los del modelo municipal de superficies de 2023, de 10 cm por pixel, que en esta zona esta despejada.

malla_suelo.py pide los parches de cada celda y dentro de ellos usa una rejilla fina, estas superficies y esta altura.
"""
from __future__ import annotations

import sys
from functools import cached_property, lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import rasterio
import rasterio.windows
import shapely
from scipy import ndimage
from scipy.interpolate import splev, splprep

import comun as c

# Puntos en pixeles de una vista de 20 por metro con la esquina noroeste en ESQUINA
ESQUINA, POR_METRO = (435218.0, 4469492.0), 20.0
CARRILES = {                                     # eje de cada carril y su ancho en metros
    "norte": ([(345, 268), (385, 238), (440, 222), (500, 208), (560, 196), (620, 196), (680, 210), (740, 230), (800, 252), (860, 264), (920, 273), (980, 281), (1040, 288),
               (1100, 296), (1160, 304), (1220, 313), (1290, 325), (1340, 342), (1372, 372), (1382, 410), (1370, 450), (1352, 490), (1340, 540), (1336, 600), (1334, 650),
               (1318, 695), (1285, 726), (1240, 728), (1200, 708), (1160, 672), (1120, 634), (1075, 602), (1020, 585)], 2.9),
    "centro": ([(345, 268), (312, 290), (302, 325), (320, 360), (360, 378), (420, 378), (500, 370), (580, 362), (660, 346), (740, 328), (820, 314), (880, 314), (940, 330),
                (1000, 352), (1060, 378), (1120, 400), (1180, 418), (1235, 440), (1262, 475), (1268, 515), (1248, 550), (1210, 566)], 3.0),
    "sur": ([(345, 556), (300, 545), (278, 510), (280, 465), (310, 432), (370, 416), (430, 411), (500, 413), (580, 408), (650, 410), (700, 436), (745, 470), (800, 492)], 2.9),
    "bajo": ([(345, 556), (420, 552), (500, 540), (580, 533), (660, 526), (740, 510), (800, 502), (860, 508), (920, 522), (1000, 540), (1080, 556), (1150, 566), (1210, 566)], 3.4)}
EXPLANADA = [(345, 215), (250, 245), (225, 290), (214, 380), (208, 480), (196, 530), (150, 585), (215, 575), (262, 560), (300, 560), (262, 520), (255, 480), (262, 430), (300, 400), (285, 360), (275, 320), (285, 280), (330, 250)]
# Lineas pintadas que se distinguen en la foto: carril, lado (1 = izquierda del sentido del trazado) y tramo, en tanto por uno de su largo
ROJAS = (("norte", 1, .05, .20), ("norte", 1, .42, .62), ("norte", 1, .80, .97), ("centro", 1, .20, .42), ("centro", -1, .50, .66), ("sur", 1, .16, .52), ("bajo", -1, .02, .30), ("bajo", 1, .50, .86))
BLANCAS = (("norte", .235), ("norte", .57), ("centro", .33), ("centro", .72), ("sur", .60), ("bajo", .20), ("bajo", .62))


def _metros(p) -> np.ndarray:
    p = np.asarray(p, float) / POR_METRO
    return np.column_stack([ESQUINA[0] + p[:, 0], ESQUINA[1] - p[:, 1]])


class Parche:
    """Zona con rejilla fina, superficies propias y altura propia."""
    paso = .4
    borde = 2.0                                  # metros en que su altura se funde con la del terreno de alrededor

    @cached_property
    def ejes(self) -> dict:
        r = {}
        for n, (p, ancho) in CARRILES.items():
            t, _ = splprep((_metros(p) - ESQUINA).T, s=.25, k=3)
            r[n] = (np.column_stack(splev(np.linspace(0, 1, 260), t)) + ESQUINA, ancho)
        return r

    @cached_property
    def asfalto(self):
        g = [shapely.buffer(shapely.LineString(q), a / 2) for q, a in self.ejes.values()] + [shapely.buffer(shapely.Polygon(_metros(EXPLANADA)), .2)]
        return shapely.simplify(shapely.buffer(shapely.buffer(shapely.union_all(g), .5), -.5), .02)

    @cached_property
    def zona(self):
        return shapely.simplify(shapely.buffer(shapely.convex_hull(self.asfalto), self.borde + .8), .05)

    def _linea(self, carril: str, lado: float, a: float, b: float, ancho: float):
        q, w = self.ejes[carril]
        k = slice(int(a * len(q)), max(int(b * len(q)), int(a * len(q)) + 2))
        t = np.gradient(q, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        p = (q + np.stack([-t[:, 1], t[:, 0]], 1) * lado * (w / 2 - .22))[k]
        return shapely.buffer(shapely.LineString(p), ancho / 2, cap_style="flat")

    @cached_property
    def superficies(self) -> list:
        """(clase, poligono) de menos a mas prioridad."""
        rojas = shapely.union_all([self._linea(n, s, a, b, .13) for n, s, a, b in ROJAS])
        blancas = []
        for n, s in BLANCAS:                     # rayas cruzadas de un borde a otro
            q, w = self.ejes[n]
            i = int(s * len(q))
            t = (q[i + 1] - q[i - 1]) / np.linalg.norm(q[i + 1] - q[i - 1])
            m = np.array([-t[1], t[0]]) * (w / 2 - .3)
            blancas.append(shapely.buffer(shapely.LineString([q[i] - m, q[i] + m]), .06, cap_style="flat"))
        return [("jardin", shapely.buffer(self.zona, -.4)), ("circuito", self.asfalto), ("raya_roja", shapely.intersection(rojas, self.asfalto)), ("raya_blanca", shapely.intersection(shapely.union_all(blancas), self.asfalto))]

    @cached_property
    def _relieve(self):
        x0, y0, x1, y1 = np.round(np.array(self.zona.bounds) + (-3, -3, 3, 3))
        with rasterio.open(c.PROCESADOS / "mds.vrt") as f:
            z = f.read(1, window=rasterio.windows.from_bounds(x0, y0, x1, y1, f.transform)).astype(float)
            paso = f.res[0]
        # personas, farolas y matas sueltas fuera: lo que sobresale en menos de 2 m de ancho
        base = ndimage.grey_opening(ndimage.median_filter(z, 5), size=(21, 21))
        z = np.where(z - base > .45, base, z)
        return ndimage.gaussian_filter(z, 2.2), paso, x0, y1

    def altura(self, x, y, fuera) -> np.ndarray:
        """Altura en cada punto; 'fuera' es la del terreno normal, con la que se funde en el borde."""
        z, paso, x0, y1 = self._relieve
        dentro = ndimage.map_coordinates(z, [(y1 - np.asarray(y)) / paso - .5, (np.asarray(x) - x0) / paso - .5], order=1, mode="nearest")
        d = shapely.distance(shapely.points(x, y), self.zona.exterior) * shapely.contains_xy(self.zona, x, y)
        w = np.clip(d / self.borde, 0, 1)
        w = w * w * (3 - 2 * w)
        return dentro * w + np.asarray(fuera) * (1 - w)

    def rejilla(self, caja) -> np.ndarray:
        x0, y0, x1, y1 = shapely.intersection(self.zona, shapely.box(*caja)).bounds
        xs, ys = (np.arange(np.floor(a / self.paso), np.ceil(b / self.paso) + 1) * self.paso for a, b in ((x0, x1), (y0, y1)))
        v = np.stack([np.stack([xs, np.full_like(xs, ys[0])], 1), np.stack([xs, np.full_like(xs, ys[-1])], 1)], 1)
        h = np.stack([np.stack([np.full_like(ys, xs[0]), ys], 1), np.stack([np.full_like(ys, xs[-1]), ys], 1)], 1)
        return shapely.intersection(shapely.linestrings(np.concatenate([v, h])), self.zona)


    def aparta(self, xy: np.ndarray) -> np.ndarray:
        """Saca del asfalto lo que el inventario situa encima: el circuito es posterior."""
        g = shapely.buffer(self.asfalto, .5)
        p = shapely.points(xy)
        k = shapely.contains(g, p)
        if k.any():
            xy = xy.copy()
            xy[k] = shapely.get_coordinates(shapely.line_interpolate_point(g.exterior, shapely.line_locate_point(g.exterior, p[k])))
        return xy


@lru_cache
def parches() -> tuple:
    return (Parche(),)


def de(caja) -> list:
    """Parches que tocan una celda."""
    return [p for p in parches() if shapely.intersects(p.zona, shapely.box(*caja))]


def sin_lineas(g: np.ndarray, caja) -> np.ndarray:
    """Quita de unas lineas lo que cae en un sitio trazado a mano: la cartografia dibuja los peraltes como si fueran muros."""
    for p in de(caja):
        g = shapely.get_parts(shapely.difference(g, p.zona))
        g = g[(shapely.get_dimensions(g) == 1) & (shapely.length(g) > .2)]
    return g


# --- Lago del parque de las Cruces ------------------------------------------------------------------------------
# La lamina y la barandilla son de la cartografia. El surtidor se ha situado en la ortofoto; su altura es una estimacion sacada de una
# foto tomada desde el auditorio. Las piedras de la orilla y los bolardos del mirador son aproximados.

LAGO, SURTIDOR = (435575.0, 4469960.0), (435578.0, 4469961.5)
BOLARDOS = [(435546.5 + 4.1 * k, 4470002.6 + .05 * (k - 3.5) ** 2) for k in range(8)] + [(435550.0 + 4.1 * k, 4470007.4 + .05 * (k - 3) ** 2) for k in range(7)]


@lru_cache
def lago():
    import geopandas as gpd
    g = gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="05_estanque_p", bbox=(*LAGO, *LAGO)).geometry.values
    return shapely.force_2d(max(shapely.get_parts(g), key=lambda x: x.area))


def sueltos(caja, suelo) -> list:
    """Piezas que van con el lago: (familia, modelo, posicion, giro, escala, datos). 'suelo' da la altura en unos puntos."""
    x0, y0, x1, y1 = caja
    if not shapely.intersects(shapely.buffer(lago(), 40), shapely.box(*caja)):
        return []
    r = []
    dentro = lambda p: (p[:, 0] >= x0) & (p[:, 0] < x1) & (p[:, 1] >= y0) & (p[:, 1] < y1)
    azar = np.random.default_rng(11)
    borde = shapely.buffer(lago(), .30).exterior
    s = np.cumsum(azar.uniform(.45, 1.15, 900))
    s = s[s < borde.length]
    p = shapely.get_coordinates(shapely.line_interpolate_point(borde, s)) + azar.normal(0, .14, (len(s), 2))
    giro, esc, cual, tono = azar.uniform(0, 360, len(s)), azar.uniform(.55, 1.35, (len(s), 3)), azar.integers(0, 3, len(s)), azar.uniform(.3, .75, len(s))
    k = dentro(p)
    if k.any():
        r.append(("Piedras", np.array(["roca_a", "roca_b", "roca_c"])[cual[k]], np.column_stack([p[k], suelo(p[k]) - .10]), giro[k], esc[k], np.column_stack([tono[k], 0 * tono[k]])))
    b = np.array(BOLARDOS)
    b = b[dentro(b)]
    if len(b):
        r.append(("Bolardos", "bolardo", np.column_stack([b, suelo(b)]), 0.0, 1.0, (.5, 0.0)))
    f = np.array([SURTIDOR])
    if dentro(f)[0]:
        orilla = np.percentile(suelo(shapely.get_coordinates(shapely.segmentize(lago().exterior, 1.0))), 20) - .12
        r.append(("Surtidores", "surtidor", np.array([[*SURTIDOR, orilla]]), 0.0, 1.0, (.5, 0.0)))
    return r
