"""Piezas para levantar edificios a mano: muros con huecos, carpinterias, suelos, escaleras, rotulos y mostradores.

Todo en metros y EPSG:25830, como el resto de la geometria. Una pared se describe con un Plano: s a lo largo (de izquierda a derecha visto
desde la calle), d hacia dentro y z hacia arriba. Los edificios que usan esto estan en hitos_3d.py.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import shapely

from formas import Cuerpo

CARAS = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7], [3, 2, 1, 0]])


class Plano:
    """Pared entre dos puntos de la planta, con el interior a la izquierda segun se va de p a q."""

    def __init__(self, p, q):
        self.p, self.q = np.asarray(p, float)[:2], np.asarray(q, float)[:2]
        self.largo = float(np.hypot(*(self.q - self.p)))
        self.t = (self.q - self.p) / self.largo
        self.n = np.array([-self.t[1], self.t[0]])

    def __call__(self, s, d, z) -> np.ndarray:
        s, d, z = np.broadcast_arrays(np.asarray(s, float), np.asarray(d, float), np.asarray(z, float))
        xy = self.p + s[..., None] * self.t + d[..., None] * self.n
        return np.concatenate([xy, z[..., None]], -1)

    def mira(self, s: float, d: float) -> float:
        """Rumbo del juego, en grados, de una direccion dada en el plano: (0, 1) mira hacia dentro y (0, -1) a la calle."""
        x, y = s * self.t + d * self.n
        return float(-np.degrees(np.arctan2(y, x)))

    def gira(self, s: float, d: float, largo: float = 1.0) -> "Plano":
        """La pared perpendicular que arranca en (s, d) y va hacia dentro: su 's' es la 'd' de esta y su interior queda a la izquierda."""
        a = self(s, d, 0)[:2]
        return Plano(a, a + self.n * largo)


class Curva:
    """Pared curva por unos puntos, con el interior a la izquierda. Se dibuja a tramos rectos cortos, que comparten la normal en las juntas."""

    def __init__(self, puntos, n: int = 200):
        from scipy.interpolate import splev, splprep
        p = np.asarray(puntos, float)[:, :2]
        k, _ = splprep(p.T, s=0, k=min(3, len(p) - 1))
        self.xy = np.array(splev(np.linspace(0, 1, n), k)).T
        self.s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(self.xy, axis=0), axis=1))]
        self.largo = float(self.s[-1])
        t = np.gradient(self.xy, self.s, axis=0)
        self.nn = np.stack([-t[:, 1], t[:, 0]], 1) / np.linalg.norm(t, axis=1, keepdims=True)

    def punto(self, s, d=0.0) -> np.ndarray:
        s = np.asarray(s, float)
        n = np.stack([np.interp(s, self.s, self.nn[:, k]) for k in (0, 1)], -1)
        return np.stack([np.interp(s, self.s, self.xy[:, k]) for k in (0, 1)], -1) + n * np.asarray(d, float)[..., None]

    def tramo(self, s0: float, s1: float) -> Plano:
        pl = Plano(self.punto(s0), self.punto(s1))
        pl.puntas = [np.array([np.interp(s, self.s, self.nn[:, k]) for k in (0, 1)]) for s in (s0, s1)]
        return pl


class Obra(Cuerpo):
    """Un edificio o una parte de el. Ademas de la malla lleva las luces, los muebles repetidos y la gente que tiene sitio fijo."""

    def __init__(self):
        super().__init__()
        self.luces, self.muebles, self.gente = [], [], []

    # --- Volumenes ---
    def bloque(self, pl: Plano, a, b, color, mat: str) -> None:
        """Caja entre dos esquinas (s, d, z)."""
        (s0, d0, z0), (s1, d1, z1) = np.minimum(a, b), np.maximum(a, b)
        p = pl([s0, s1, s1, s0] * 2, [d0, d0, d1, d1] * 2, [z0] * 4 + [z1] * 4)
        ds, dd = s1 - s0, d1 - d0
        uv = [[(s0, -z0), (s0 + w, -z0), (s0 + w, -z1), (s0, -z1)] for w in (ds, dd, ds, dd)] + [[(s0, d0), (s1, d0), (s1, d1), (s0, d1)]] * 2
        self.cuadros(p[CARAS], uv, color, mat)

    def cara(self, pl: Plano, s0, s1, z0, z1, d, color, mat: str, dentro: bool = False) -> None:
        """Un pano vertical. dentro: se ve desde el interior."""
        q = pl([s0, s1, s1, s0], [d] * 4, [z0, z0, z1, z1])
        uv = np.array([(s0, -z0), (s1, -z0), (s1, -z1), (s0, -z1)], float)
        self.cuadros((q[::-1] if dentro else q)[None], (uv[::-1] if dentro else uv)[None], color, mat)

    def muro(self, pl: Plano, z0: float, z1: float, huecos=(), grosor: float = .30, fuera=((190, 180, 165), "muro_revoco"), dentro=((232, 228, 218), "liso"), canto=None,
             s0: float = 0.0, s1: float | None = None, z0_dentro: float | None = None, z1_dentro: float | None = None) -> None:
        """Muro con huecos rectangulares (s0, s1, z0, z1). Lleva las dos caras y el grueso de cada hueco; los remates de los lados, no."""
        s1 = pl.largo if s1 is None else s1
        h = np.array([x[:4] for x in huecos], float).reshape(-1, 4)
        ss = np.unique(np.round(np.r_[s0, s1, np.clip(h[:, :2], s0, s1).ravel()], 4))
        zz = np.unique(np.round(np.r_[z0, z1, np.clip(h[:, 2:], z0, z1).ravel()], 4))
        S, Z = (x.ravel() for x in np.meshgrid(np.arange(len(ss) - 1), np.arange(len(zz) - 1)))
        cs, cz = (ss[S] + ss[S + 1]) / 2, (zz[Z] + zz[Z + 1]) / 2
        lleno = np.ones(len(S), bool)
        for a, b, c, d in h:
            lleno &= ~((cs > a) & (cs < b) & (cz > c) & (cz < d))
        S, Z = S[lleno], Z[lleno]
        a, b, c, d = ss[S], ss[S + 1], zz[Z], zz[Z + 1]
        uv = np.stack([np.stack([a, b, b, a], 1), -np.stack([c, c, d, d], 1)], 2)
        self.cuadros(pl(np.stack([a, b, b, a], 1), 0.0, np.stack([c, c, d, d], 1)), uv, fuera[0], fuera[1])
        if dentro:
            lo, hi = z0 if z0_dentro is None else z0_dentro, z1 if z1_dentro is None else z1_dentro
            c, d = np.clip(c, lo, hi), np.clip(d, lo, hi)
            k = d - c > 1e-4
            a, b, c, d = a[k], b[k], c[k], d[k]
            uv = np.stack([np.stack([b, a, a, b], 1), -np.stack([c, c, d, d], 1)], 2)
            self.cuadros(pl(np.stack([b, a, a, b], 1), grosor, np.stack([c, c, d, d], 1)), uv, dentro[0], dentro[1])
        col, mat = canto or fuera
        for a, b, c, d in h:
            sigue = (a < s0 - 1e-4, b > s1 + 1e-4, d > z1 + 1e-4, c < z0 - 1e-4)      # el hueco pasa al tramo o a la franja de al lado: ahi no hay canto que lo cruce
            a, b, c, d = max(a, s0), min(b, s1), max(c, z0), min(d, z1)
            if d - c < 1e-4 or b - a < 1e-4:
                continue
            g = grosor
            q = [pl([a, a, a, a], [0, g, g, 0], [c, c, d, d]), pl([b, b, b, b], [g, 0, 0, g], [c, c, d, d]), pl([a, b, b, a], [g, g, 0, 0], [d, d, d, d]), pl([a, b, b, a], [0, 0, g, g], [c, c, c, c])]
            uv = [[(0, -c), (g, -c), (g, -d), (0, -d)]] * 2 + [[(a, 0), (b, 0), (b, g), (a, g)]] * 2
            k = [i for i in range(4) if not sigue[i]]
            self.cuadros([q[i] for i in k], [uv[i] for i in k], col, mat)

    def redondea(self, desde: int, pl: Plano) -> None:
        """Da a la cara de fuera de un tramo de Curva, dibujado a partir del trozo 'desde', la normal de la curva: asi no se notan las juntas."""
        for i in range(desde, len(self.trozos)):
            v, n, *resto = self.trozos[i]
            k = n[:, :2] @ -pl.n > .9995
            if k.any():
                f = np.clip((v[k, :2] - pl.p) @ pl.t / pl.largo, 0, 1)[:, None]
                q = -(pl.puntas[0] * (1 - f) + pl.puntas[1] * f)
                n = np.array(n)
                n[k, :2] = q / np.linalg.norm(q, axis=1, keepdims=True)
                self.trozos[i] = (v, n, *resto)

    def planta(self, pol, z: float, color, mat: str, abajo: bool = False) -> None:
        """Suelo de un poligono de la planta o, con abajo=True, el techo que se ve desde dentro."""
        pol = shapely.force_2d(pol)
        t = shapely.get_parts(shapely.constrained_delaunay_triangles(pol))
        if not len(t):
            return
        q = shapely.get_coordinates(shapely.orient_polygons(t)).reshape(-1, 4, 2)[:, :3]
        if abajo:
            q = q[:, ::-1]
        v = q.reshape(-1, 2)
        self.mete(np.column_stack([v, np.full(len(v), z)]), (0, 0, -1.0 if abajo else 1.0), (v - v.min(0)), color, np.arange(len(v)).reshape(-1, 3), mat)

    def forjado(self, pol, z0: float, z1: float, color, mat: str, arriba=None) -> None:
        """Losa con su canto. arriba: (color, material) de la cara de encima, si es otro."""
        pol = shapely.orient_polygons(shapely.force_2d(pol))
        self.planta(pol, z1, *(arriba or (color, mat)))
        self.planta(pol, z0, color, mat, True)
        for x in shapely.get_parts(pol):
            for anillo in (x.exterior, *x.interiors) if x.geom_type == "Polygon" else ():
                p = shapely.get_coordinates(anillo)
                for a, b in zip(p[:-1], p[1:]):
                    if np.hypot(*(b - a)) > .02:
                        self.cara(Plano(a, b), 0, float(np.hypot(*(b - a))), z0, z1, 0, color, mat)

    def escalera(self, pl: Plano, s0: float, s1: float, d0: float, z0: float, z1: float, huella: float = .30, color=(200, 192, 178), mat: str = "terrazo", hasta: float | None = None) -> float:
        """Peldanos que suben de z0 a z1 alejandose de la pared. Devuelve la d donde acaban."""
        n = max(1, int(np.ceil(abs(z1 - z0) / .17)))
        sube = (z1 - z0) / n
        for k in range(n):
            self.bloque(pl, (s0, d0 + k * huella, min(z0, z1) - .05), (s1, d0 + (k + 1) * huella if hasta is None else hasta, z0 + (k + 1) * sube if z1 > z0 else z0 + k * sube), color, mat)
        return d0 + n * huella

    # --- Carpinteria ---
    def cristalera(self, pl: Plano, s0, s1, z0, z1, d: float, columnas: int, filas: int = 1, grueso: float = .05, fondo: float = .07, marco=((235, 235, 232), "pintura"), cristal=((52, 66, 74), "vidrio"),
                   dos_caras: bool = False) -> None:
        """Cerco, travesanos y vidrio. columnas y filas: panos en cada sentido."""
        for k in range(columnas + 1):
            s = s0 + (s1 - s0) * k / columnas
            a, b = (s, s + grueso) if k == 0 else (s - grueso, s) if k == columnas else (s - grueso / 2, s + grueso / 2)
            self.bloque(pl, (a, d, z0), (b, d + fondo, z1), *marco)
        for k in range(filas + 1):
            z = z0 + (z1 - z0) * k / filas
            a, b = (z, z + grueso) if k == 0 else (z - grueso, z) if k == filas else (z - grueso / 2, z + grueso / 2)
            self.bloque(pl, (s0, d + .004, a), (s1, d + fondo - .004, b), *marco)
        if cristal:
            self.cara(pl, s0, s1, z0, z1, d + fondo / 2, *cristal)
            if dos_caras:
                self.cara(pl, s0, s1, z0, z1, d + fondo / 2 + .008, *cristal, dentro=True)

    def ventana(self, pl: Plano, h, columnas: int = 2, marco=((235, 235, 232), "pintura"), cristal=((52, 66, 74), "vidrio"), persiana: float = 0.0, color_persiana=(226, 222, 210), hondo: float = .14,
                alfeizar=((196, 188, 172), "muro_piedra"), dos_caras: bool = False, filas: int = 1) -> None:
        a, b, c, d = h[:4]
        self.cristalera(pl, a, b, c, d, hondo, columnas, filas, .05, .06, marco, cristal, dos_caras)
        if persiana > 0:
            self.bloque(pl, (a + .02, hondo - .045, d - (d - c) * persiana), (b - .02, hondo - .012, d), color_persiana, "pintura")
        if alfeizar:
            self.bloque(pl, (a - .04, -.045, c - .05), (b + .04, hondo, c + .005), *alfeizar)

    def barandilla(self, pl: Plano, s0, s1, d, z, alto=1.0, color=(70, 72, 74), paso=.12, mat="pintura") -> None:
        for s in np.arange(s0, s1 + .01, paso):
            self.bloque(pl, (s - .008, d - .008, z), (s + .008, d + .008, z + alto - .03), color, mat)
        for h in (.08, alto):
            self.bloque(pl, (s0 - .02, d - .022, z + h - .035), (s1 + .02, d + .022, z + h), color, mat)

    def toldo(self, pl: Plano, s0, s1, z, sale, cae, color, vuelo: float = .22) -> None:
        """Toldo de brazos, con su faldon."""
        g = .02
        q = [pl([s0, s1, s1, s0], [-sale, -sale, 0, 0], [z - cae, z - cae, z, z]), pl([s0, s1, s1, s0], [0, 0, -sale, -sale], [z - g, z - g, z - cae - g, z - cae - g]),
             pl([s0, s1, s1, s0], [-sale] * 4, [z - cae - vuelo, z - cae - vuelo, z - cae, z - cae]), pl([s1, s0, s0, s1], [-sale + g] * 4, [z - cae - vuelo, z - cae - vuelo, z - cae, z - cae])]
        w = s1 - s0
        self.cuadros(q, [[(0, 0), (w, 0), (w, sale), (0, sale)]] * 2 + [[(0, 0), (w, 0), (w, vuelo), (0, vuelo)]] * 2, color, "tela")
        for s in (s0 + .15, s1 - .15):
            self.tubo([pl(s, 0, z - .25), pl(s, -sale * .55, z - .25 - cae * .55), pl(s, -sale + .03, z - cae - .03)], .018, (210, 210, 208), "pintura", 6)
        self.bloque(pl, (s0 - .05, -.12, z - .06), (s1 + .05, 0, z + .08), (222, 220, 214), "pintura")

    # --- Rotulos ---
    def letras(self, pl: Plano, texto: str, s: float, z: float, alto: float, d: float = 0.0, hondo: float = .06, color=(240, 240, 236), mat: str = "pintura", fuente: str = "sans", centro: bool = True,
               ancho: float | None = None, canto=None, halo: float = 0.0) -> tuple[float, float]:
        """Texto en relieve sobre la pared. s: centro del texto (o su izquierda). ancho: si se pasa de ahi, se encoge. halo: engorda el trazo esos metros, para poner detras
        otro color. Devuelve donde empieza y acaba."""
        g = _trazo(texto, fuente)
        x0, _, x1, _ = shapely.bounds(g)
        g = shapely.buffer(g, halo / alto) if halo else g
        kx = ky = alto
        if ancho and (x1 - x0) * kx > ancho:
            kx = ancho / (x1 - x0)
            ky = max(kx, alto * .72)
        ini = s - (x1 - x0) * kx / 2 if centro else s
        pon = lambda p: (ini + (p[:, 0] - x0) * kx, z + p[:, 1] * ky)
        for pol in shapely.get_parts(g):
            t = shapely.get_coordinates(shapely.orient_polygons(shapely.get_parts(shapely.constrained_delaunay_triangles(pol)))).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
            a, b = pon(t)
            self.mete(pl(a, d - hondo, b), np.array([*(-pl.n), 0]), np.column_stack([a, -b]), color, np.arange(len(t)).reshape(-1, 3), mat)
            for anillo in (pol.exterior, *pol.interiors):
                p = shapely.get_coordinates(anillo)
                a, b = pon(p)
                q = np.stack([pl(a[:-1], d, b[:-1]), pl(a[1:], d, b[1:]), pl(a[1:], d - hondo, b[1:]), pl(a[:-1], d - hondo, b[:-1])], 1)
                self.cuadros(q, np.zeros((len(q), 4, 2)), canto or np.asarray(color) * .8, mat)
        return ini, ini + (x1 - x0) * kx

    # --- Lo que va suelto ---
    def luz(self, xyz, ancho=.6, alto=1.2, lumenes=6000, kelvin=4000, alcance=12.0, sombra=False, giro=0.0, cabeceo=-90.0) -> None:
        """Un foco hace de varias luminarias, para que haya pocos: por eso alumbra mas que una de verdad."""
        self.luces.append((*map(float, xyz), giro, cabeceo, ancho, alto, lumenes * 2.4, kelvin + 500, alcance * 1.15, int(sombra)))

    def tubos_luz(self, pl: Plano, s0, s1, d, z, ancho=.12, color=(255, 250, 240)) -> None:
        """Regleta encendida pegada al techo."""
        self.bloque(pl, (s0, d - ancho / 2, z - .05), (s1, d + ancho / 2, z), color, "luz")

    def pone(self, modelo: str, xyz, giro: float = 0.0, escala=1.0, tono: float = .5, familia: str = "Interior") -> None:
        e = np.broadcast_to(np.asarray(escala, float), 3)
        self.muebles.append((familia, modelo, *map(float, xyz), float(giro), *e, float(tono)))

    def persona(self, xyz, giro: float, sentada: bool = False, quien: int = -1, ropa: int = 0) -> None:
        self.gente.append((*map(float, xyz), float(giro), int(sentada), quien, ropa))


FUENTES = {"sans": dict(family="DejaVu Sans", weight="bold"), "cursiva": dict(family="DejaVu Sans", weight="bold", style="oblique"), "serif": dict(family="DejaVu Serif", weight="bold"),
           "fina": dict(family="DejaVu Sans"), "estrecha": dict(family="DejaVu Sans", weight="bold", stretch="condensed")}


@lru_cache(maxsize=512)
def _trazo(texto: str, fuente: str):
    """Contorno del texto con letras de altura 1 (la de la H). Fuente DejaVu, libre, la que trae matplotlib."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    f = FontProperties(**FUENTES[fuente])
    alto = TextPath((0, 0), "H", size=100, prop=f).get_extents().height
    g = shapely.MultiPolygon()
    for p in TextPath((0, 0), texto, size=100 / alto, prop=f).to_polygons():
        if len(p) > 3:
            g = shapely.symmetric_difference(g, shapely.make_valid(shapely.Polygon(p)))
    return shapely.simplify(g, .006)


def huecos(desde: float, hasta: float, paso: float, ancho: float, z0: float, z1: float) -> list:
    """Huecos iguales repartidos en un tramo de pared."""
    n = max(1, int(round((hasta - desde) / paso)))
    c = desde + (np.arange(n) + .5) * (hasta - desde) / n
    return [(x - ancho / 2, x + ancho / 2, z0, z1) for x in c]
