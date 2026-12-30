"""Malla del suelo de una celda: cada superficie con su borde exacto, bordillos verticales y muros sin rampas.

Se cruzan todos los limites de la cartografia con una rejilla de 2 m y salen caras pequenas que no se solapan ni dejan huecos.
Cada cara toma su clase (clases_suelo.py) y cada vertice, la altura de su tipo de superficie. Donde dos superficies vecinas no estan a
la misma altura se levanta una cara vertical: el bordillo. Las celdas vecinas calculan lo mismo en el borde comun, asi que casan.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import mapbox_earcut
import numpy as np
import rasterio
import rasterio.windows
import shapely
from scipy import ndimage

import a_mano
import aerodromo
import comun as c
import viaducto
import hitos_3d as hitos
from clases_suelo import ACERA, CARTO, CLASES, COD, GRUPO, POLIGONOS, RESTO, VIA, VIA_ANCHO

REJILLA = 2.0                                    # metros entre vertices en el interior de una superficie
BALDOSA = 64.0                                   # lado de cada malla; una celda son 16
TOPE = 0.15                                      # ancho de la piedra del bordillo
MURO = 0.12                                      # medio grueso de los muros con desnivel
AL_LADO = 0.75                                   # a que distancia de un muro se lee la altura de cada lado: mas cerca, los pixeles mezclan los dos
HOLGURA = 4.0                                    # lo que se lee alrededor de la celda
SOLDAR = 0.015                                   # diferencias de altura menores se igualan
AGUA_BAJO = 0.12                                 # lamina de agua por debajo del borde
FONDO = 1.05                                     # hondura mayor de un estanque; no es un dato
ESCALA = 100                                     # coordenadas enteras en centimetros para casar vertices


@dataclass
class Malla:
    """Triangulos de una pieza en metros EPSG:25830, con un tramo por material."""
    nombre: str
    vertices: np.ndarray                         # n x 3
    normales: np.ndarray                         # n x 3
    uv: np.ndarray                               # n x 2, metros
    color: np.ndarray                            # n x 4, uint8
    caras: np.ndarray                            # m x 3
    material: np.ndarray                         # m, indice en CLASES
    datos: dict = field(default_factory=dict)


def _lee(fichero, capa, caja):
    g = gpd.read_file(c.PROCESADOS / fichero, layer=capa, bbox=caja).geometry.values
    return shapely.make_valid(shapely.force_2d(g)) if len(g) else np.array([], dtype=object)


def _anillos(g):
    return shapely.get_rings(shapely.get_parts(g)) if len(g) else g


class Raster:
    """Ventana de un raster con lectura bilineal en coordenadas EPSG:25830."""

    def __init__(self, nombre: str, caja, bandas=None, tipo=np.float64):
        with rasterio.open(c.PROCESADOS / nombre) as f:
            w = rasterio.windows.from_bounds(*caja, f.transform).round_offsets().round_lengths()
            f0, k0, f1, k1 = int(w.row_off), int(w.col_off), int(w.row_off + w.height), int(w.col_off + w.width)
            dentro = rasterio.windows.Window.from_slices((max(f0, 0), min(f1, f.height)), (max(k0, 0), min(k1, f.width)))
            self.m = f.read(bandas, window=dentro).astype(tipo, copy=False)
            self.t = f.window_transform(w)
        if self.m.ndim == 2:
            self.m = self.m[None]
        falta = ((0, 0), (max(-f0, 0), max(f1 - f.height, 0)), (max(-k0, 0), max(k1 - f.width, 0)))
        if any(map(any, falta)):                 # fuera del mapa sigue lo que hay en su borde, no ceros
            self.m = np.pad(self.m, falta, mode="edge")

    def cerca(self, x, y, banda=0):
        k, f = ~self.t * (x, y)
        return self.m[banda, np.clip(f.astype(int), 0, self.m.shape[1] - 1), np.clip(k.astype(int), 0, self.m.shape[2] - 1)]

    def lee(self, x, y, banda):
        """banda puede ser un entero o un vector con la banda de cada punto."""
        k, f = ~self.t * (np.asarray(x), np.asarray(y))
        k, f = np.clip(k - .5, 0, self.m.shape[2] - 1.001), np.clip(f - .5, 0, self.m.shape[1] - 1.001)
        k0, f0 = k.astype(int), f.astype(int)
        a, b = k - k0, f - f0
        m = self.m
        return ((m[banda, f0, k0] * (1 - a) + m[banda, f0, k0 + 1] * a) * (1 - b) + (m[banda, f0 + 1, k0] * (1 - a) + m[banda, f0 + 1, k0 + 1] * a) * b)

    def del_suelo(self, clases: "Raster", x, y):
        """Altura de la superficie que hay en cada punto, segun su clase."""
        return self.lee(x, y, GRUPO[clases.cerca(x, y).astype(np.int64)].astype(np.int64))


def _rejilla(caja, extra=0):
    x0, y0, x1, y1 = caja
    xs, ys = np.arange(x0 - extra, x1 + extra + .01, REJILLA), np.arange(y0 - extra, y1 + extra + .01, REJILLA)
    v = np.stack([np.stack([xs, np.full_like(xs, ys[0])], 1), np.stack([xs, np.full_like(xs, ys[-1])], 1)], 1)
    h = np.stack([np.stack([np.full_like(ys, xs[0]), ys], 1), np.stack([np.full_like(ys, xs[-1]), ys], 1)], 1)
    return shapely.linestrings(np.concatenate([v, h]))


def _rejilla_a_medida(caja, alturas: "Raster", clases: "Raster", firme=.13, campo=.32):
    """La rejilla ancha de la version web, partida en cuatro las veces que haga falta alli donde el terreno no es liso (hasta 2 m).
    Con la ancha a secas, un talud junto a una calle levantaba en ella escalones de 35 cm."""
    x0, y0, x1, y1 = caja
    paso, lado = .5, REJILLA
    n = int(round((x1 - x0) / paso))
    X, Y = np.meshgrid(x0 + np.arange(n + 1) * paso, y0 + np.arange(n + 1) * paso)
    g = GRUPO[clases.cerca(X.ravel(), Y.ravel()).astype(np.int64)].reshape(X.shape)
    H = [alturas.lee(X.ravel(), Y.ravel(), np.full(X.size, k, np.int64)).reshape(X.shape) for k in range(3)]
    vivo, seg = np.ones((int(n * paso / lado),) * 2, bool), []
    while True:
        j, i = np.nonzero(vivo)
        a, b = i * lado, j * lado
        for u0, v0, u1, v1 in ((0, 0, 1, 0), (0, 1, 1, 1), (0, 0, 0, 1), (1, 0, 1, 1)):
            seg.append(np.column_stack([a + u0 * lado, b + v0 * lado, a + u1 * lado, b + v1 * lado]))
        if lado <= 2:
            break
        p = int(round(lado / paso))
        m, u, falla = n // p, np.arange(p) / p, np.zeros_like(vivo)
        cu, cv = u[None, None, None, :], u[None, :, None, None]
        for k in range(3):
            q = H[k][::p, ::p]
            llano = (q[:-1, None, :-1, None] * (1 - cu) + q[:-1, None, 1:, None] * cu) * (1 - cv) + (q[1:, None, :-1, None] * (1 - cu) + q[1:, None, 1:, None] * cu) * cv
            d = np.abs(H[k][:n, :n].reshape(m, p, m, p) - llano) * (g[:n, :n].reshape(m, p, m, p) == k)
            falla |= (d > (campo if k == RESTO else firme)).sum((1, 3)) > 10           # mas de dos metros cuadrados fuera de sitio
        vivo = (vivo & falla).repeat(2, 0).repeat(2, 1)
        lado /= 2
    seg = np.unique(np.concatenate(seg), axis=0)
    return shapely.linestrings(seg.reshape(-1, 2, 2) + (x0, y0))


@lru_cache(1)
def _del_aerodromo():
    """Todo lo asfaltado del aerodromo en una pieza, sin los dientes de medio metro con que sale de la imagen."""
    return shapely.simplify(shapely.union_all(list(aerodromo.superficies())), .45)


def _muros_con_desnivel(caja, alturas: Raster, clases: Raster):
    """Muros cuyo terreno cambia de altura de un lado a otro: el escalon se esconde bajo el muro en vez de hacer una rampa."""
    g = np.concatenate([_lee(CARTO, k, caja) for k in ("01_muro_contencion_l", "01_muro_pared_tapia_l")])
    g = shapely.get_parts(g)
    g = g[(shapely.get_dimensions(g) == 1) & (shapely.length(g) > .5)]
    if not len(g):
        return g
    n = np.maximum(2, (shapely.length(g) / 1.5).astype(int))
    quien = np.repeat(np.arange(len(g)), n)
    s = np.concatenate([(np.arange(k) + .5) / k for k in n])
    p, q = (shapely.get_coordinates(shapely.line_interpolate_point(g[quien], np.clip(s + d, 0, 1), normalized=True)) for d in (-.01, .01))
    t = q - p
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    m = (p + q) / 2
    lados = [alturas.del_suelo(clases, m[:, 0] - k * AL_LADO * t[:, 1], m[:, 1] + k * AL_LADO * t[:, 0]) for k in (1, -1)]
    salto = np.abs(lados[0] - lados[1])
    return g[np.maximum.reduceat(salto, np.r_[0, np.cumsum(n)[:-1]]) > .2]


def aparta(xy: np.ndarray, muros: np.ndarray, desde: float, hasta: float) -> np.ndarray:
    """Separa 'hasta' metros, en su mismo lado, los puntos que estan a menos de eso de un muro. Los que estan sobre su eje no tienen lado."""
    xy = xy.copy()
    if not len(muros):
        return xy
    arbol = shapely.STRtree(muros)
    for _ in range(2):                           # dos veces: en una esquina hay dos muros
        i, j = arbol.query_nearest(shapely.points(xy), max_distance=hasta - .01, all_matches=False)
        cercano = shapely.get_coordinates(shapely.line_interpolate_point(muros[j], shapely.line_locate_point(muros[j], shapely.points(xy[i]))))
        d = xy[i] - cercano
        r = np.linalg.norm(d, axis=1)
        ok = r > desde
        xy[i[ok]] = cercano[ok] + d[ok] / r[ok, None] * hasta
    return xy


def cruz(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def triangula(poligonos: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vertices (sin repetir por cara), triangulos y a que poligono pertenece cada triangulo. Los cuadrados van directos."""
    n = shapely.get_num_coordinates(poligonos)
    simple = (n == 5) & (shapely.get_num_interior_rings(poligonos) == 0)
    xy = shapely.get_coordinates(poligonos)
    ini = np.r_[0, np.cumsum(n)[:-1]]
    v, t, quien = [], [], []
    base = 0
    if simple.any():
        q = xy[(ini[simple][:, None] + np.arange(4)).ravel()].reshape(-1, 4, 2)
        a = q[:, [1, 2, 3, 0]] - q
        giro = cruz(a, np.roll(a, -1, 1))
        convexo = (giro > 0).all(1) | (giro < 0).all(1)
        idx = np.flatnonzero(simple)
        simple[idx[~convexo]] = False
        q = q[convexo]
        # diagonal corta: triangulos menos afilados
        d = np.linalg.norm(q[:, 0] - q[:, 2], axis=1) <= np.linalg.norm(q[:, 1] - q[:, 3], axis=1)
        tri = np.where(d[:, None, None], np.array([[0, 1, 2], [0, 2, 3]]), np.array([[0, 1, 3], [1, 2, 3]]))
        v.append(q.reshape(-1, 2))
        t.append((tri + np.arange(len(q))[:, None, None] * 4).reshape(-1, 3))
        quien.append(np.repeat(idx[convexo], 2))
        base = len(q) * 4
    for i in np.flatnonzero(~simple):
        p = poligonos[i]
        anillos = [np.asarray(p.exterior.coords)[:-1, :2]] + [np.asarray(r.coords)[:-1, :2] for r in p.interiors]
        pts = np.concatenate(anillos)
        tri = mapbox_earcut.triangulate_float64(pts - pts[0], np.cumsum([len(r) for r in anillos]).astype(np.uint32)).reshape(-1, 3)
        v.append(pts)
        t.append(tri.astype(np.int64) + base)
        quien.append(np.full(len(tri), i))
        base += len(pts)
    v, t, quien = np.concatenate(v), np.concatenate(t), np.concatenate(quien)
    a, b, d = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    area = cruz(b - a, d - a)
    t[area < 0] = t[area < 0][:, ::-1]
    vale = np.abs(area) > 1e-6
    return v, t[vale], quien[vale]


def suelo(celda: str) -> list[Malla]:
    fila = c.celdas().set_index("celda").loc[celda]
    caja = fila.geometry.bounds
    x0, y0, x1, y1 = caja
    amplia = (x0 - HOLGURA, y0 - HOLGURA, x1 + HOLGURA, y1 + HOLGURA)
    marco = shapely.box(*amplia)
    clases, alturas, color = Raster("clases_50cm.tif", amplia, 1), Raster("alturas_suelo_50cm.tif", amplia), Raster("color_suelo_1m.tif", amplia)

    # --- Limites ---
    pol = [(nombre, _lee(f, k, amplia)) for nombre, f, k in POLIGONOS]
    parches = a_mano.de(caja)
    viales = _lee("callejero.gpkg", "viales", amplia)
    vias = _lee(CARTO, "03_eje_ferrocarril_l", amplia)
    vias = shapely.difference(shapely.buffer(vias, VIA_ANCHO), viaducto.tablero()) if len(vias) else vias
    muros = a_mano.sin_lineas(_muros_con_desnivel(amplia, alturas, clases), caja)
    huella_muro = shapely.buffer(muros, MURO, cap_style="flat", join_style="mitre") if len(muros) else muros
    acera = shapely.union_all(np.concatenate([g for n, g in pol if n in ("acera", "isleta")] or [np.array([], dtype=object)]))
    # Piedra del bordillo: el borde de la acera que da a la calzada
    corte = shapely.intersection(shapely.union_all(np.concatenate([g for n, g in pol if n in ("acera", "isleta")])), marco)
    borde = shapely.get_parts(shapely.segmentize(corte.boundary, 1.0)) if not corte.is_empty else np.array([], dtype=object)
    piedra = shapely.Polygon()
    if len(borde):
        p = np.concatenate([np.stack([x[:-1], x[1:]], 1) for x in (shapely.get_coordinates(b) for b in borde)])
        t = p[:, 1] - p[:, 0]
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
        m = p.mean(1)
        via = np.zeros(len(m), bool)
        for k in (.4, -.4):
            via |= np.isin(clases.cerca(m[:, 0] - k * t[:, 1], m[:, 1] + k * t[:, 0]), (COD["calzada"], COD["asfalto"]))
        if via.any():
            piedra = shapely.intersection(shapely.buffer(shapely.union_all(shapely.linestrings(p[via])), TOPE, cap_style="flat", join_style="mitre", mitre_limit=2), corte)
    lineas = [_anillos(g) for _, g in pol] + [_anillos(viales), _anillos(vias), _anillos(huella_muro), _anillos(np.array([piedra], dtype=object)), np.array([shapely.box(*caja).exterior], dtype=object), _rejilla(caja) if REJILLA <= 2 else _rejilla_a_medida(caja, alturas, clases)]
    for p in parches:                            # trazado a mano: rejilla fina y sus propios bordes
        lineas[:0] = [p.rejilla(caja), _anillos(np.array([p.zona] + [g for _, g in p.superficies], dtype=object))]
    asfalto = _del_aerodromo()                   # sus bordes no son poligonos de la cartografia: sin ellos saldrian a escalones
    if asfalto.intersects(marco):
        lineas[:0] = [_anillos(shapely.get_parts(shapely.intersection(asfalto, marco)))]
    plantas = hitos.de(caja)[0]                  # edificios con interior: llevan su propio suelo
    if plantas:
        lineas[:0] = [_anillos(np.array(plantas, dtype=object))]
    # Las lineas de la cartografia que separan dos clases y no son borde de ningun poligono
    sep = np.concatenate([_lee(CARTO, k, amplia) for k in ("01_muro_contencion_l", "01_muro_pared_tapia_l", "01_alambrada_l", "01_verja_l", "01_valla_l", "03_bordillo_l", "01_edificio_fachada_l")])
    sep = shapely.get_parts(sep)
    sep = sep[shapely.get_dimensions(sep) == 1]
    if len(sep):
        seg = np.concatenate([np.stack([x[:-1], x[1:]], 1) for x in (shapely.get_coordinates(b) for b in shapely.segmentize(sep, 2.0))])
        t = seg[:, 1] - seg[:, 0]
        largo = np.linalg.norm(t, axis=1)
        seg, t, largo = seg[largo > .02], t[largo > .02], largo[largo > .02]
        t /= largo[:, None]
        m = seg.mean(1)
        a, b = (clases.cerca(m[:, 0] - k * t[:, 1], m[:, 1] + k * t[:, 0]) for k in (.6, -.6))
        distinto = a != b
        ya = shapely.STRtree(np.concatenate([x for x in lineas[:-1] if len(x)]))
        if distinto.any():
            pts = shapely.points(m[distinto])
            cerca = np.zeros(len(pts), bool)
            cerca[ya.query(pts, predicate="dwithin", distance=.2)[0]] = True
            lineas.append(shapely.linestrings(seg[distinto][~cerca]))
    lineas = np.concatenate([x for x in lineas if len(x)])
    lineas = shapely.intersection(lineas, shapely.box(*caja))
    red = shapely.unary_union(shapely.multilinestrings([x for x in shapely.get_parts(lineas) if x.geom_type == "LineString"]), grid_size=1 / ESCALA)
    caras = shapely.get_parts(shapely.polygonize(shapely.get_parts(red)))
    caras = caras[shapely.area(caras) > 1e-4]
    for g in plantas:
        caras = caras[~shapely.contains(g, shapely.point_on_surface(caras))]

    # --- Clase de cada cara ---
    dentro = shapely.get_coordinates(shapely.point_on_surface(caras))
    px, py = dentro[:, 0], dentro[:, 1]
    clase = np.zeros(len(caras), np.uint8)
    declarada = np.zeros(len(caras), bool)
    for nombre, g in pol:
        if len(g):
            u = shapely.union_all(g)
            shapely.prepare(u)
            m = shapely.contains_xy(u, px, py)
            clase[m], declarada[m] = COD[nombre], True
    clase[~declarada] = clases.cerca(px[~declarada], py[~declarada]).astype(np.uint8)
    clase = viaducto.clase_debajo(clase, *viaducto.local(px, py), COD)
    # junto a un borde el pixel puede ser del vecino: si dice algo que la cara no es, manda lo mas cercano que si pueda ser
    propias = np.isin(clase, [COD[n] for n, *_ in POLIGONOS if n not in ("jardin", "tierra")]) & ~declarada
    if propias.any():
        libre = ~np.isin(clases.m[0], [COD[n] for n, *_ in POLIGONOS if n not in ("jardin", "tierra")])
        i = ndimage.distance_transform_edt(~libre, return_distances=False, return_indices=True)
        k, f = ~clases.t * (px[propias], py[propias])
        f, k = np.clip(f.astype(int), 0, libre.shape[0] - 1), np.clip(k.astype(int), 0, libre.shape[1] - 1)
        clase[propias] = clases.m[0][i[0][f, k], i[1][f, k]]
    if not piedra.is_empty:
        shapely.prepare(piedra)
        clase[shapely.contains_xy(piedra, px, py) & np.isin(clase, (COD["acera"], COD["isleta"]))] = COD["bordillo"]
    for p in parches:
        for nombre, g in p.superficies:
            shapely.prepare(g)
            clase[shapely.contains_xy(g, px, py)] = COD[nombre]
    # las tiras finisimas que dejan dos limites casi iguales toman la clase del vecino con el que mas borde comparten
    grupo = np.where(clase == COD["bordillo"], ACERA, GRUPO[clase]).astype(np.int8)
    agua = clase == COD["agua"]

    # --- Triangulos y vertices ---
    v2, tri, cara = triangula(caras)
    gv = grupo[cara]
    # vertice unico por posicion y superficie; el agua lleva la suya
    lamina = np.zeros(len(caras), np.int64)
    if agua.any():
        estanques = shapely.union_all(np.concatenate([g for n, g in pol if n == "agua"]))
        partes = shapely.get_parts(estanques)
        arbol = shapely.STRtree(partes)
        i, j = arbol.query(shapely.points(px[agua], py[agua]), predicate="intersects")
        quien = np.zeros(agua.sum(), np.int64)
        quien[i] = j + 1
        lamina[agua] = quien
        orilla = [float(np.percentile(alturas.lee(*shapely.get_coordinates(shapely.segmentize(p.exterior, 1.0)).T, RESTO), 20)) - AGUA_BAJO for p in partes]
    capa = np.where(agua, 10 + lamina, grupo)[cara]
    e = np.round((v2[tri.ravel()] - (x0, y0)) * ESCALA).astype(np.int64)
    clave = (e[:, 0] + 1000) * 100_000_000 + (e[:, 1] + 1000) * 1000 + np.repeat(capa, 3)
    u, primero, idx = np.unique(clave, return_index=True, return_inverse=True)
    xy = e[primero] / ESCALA + (x0, y0)
    cv = np.repeat(capa, 3)[primero]
    tri = idx.reshape(-1, 3)
    vivo = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])
    tri, cara = tri[vivo], cara[vivo]
    # junto a un muro se lee la altura mas alla, en el lado de cada vertice
    lx, ly = aparta(xy, muros, MURO * .7, AL_LADO).T
    banda = np.where(cv >= 10, RESTO, cv)
    z = alturas.lee(lx, ly, banda)
    if agua.any():
        m = cv >= 10
        z[m] = np.array([z[m].mean()] + orilla)[cv[m] - 10]
    for p in parches:
        z = p.altura(lx, ly, z)
    # soldar: en el mismo punto, dos superficies casi a ras se igualan a la mas baja del grupo (calzada antes que acera, acera antes que resto)
    sitio = u // 1000
    ini = np.flatnonzero(np.r_[True, sitio[1:] != sitio[:-1]])
    num = np.diff(np.r_[ini, len(sitio)])
    for k in (2, 3):
        for a in range(k - 1):
            s = ini[num == k]
            if len(s):
                m = np.abs(z[s + a + 1] - z[s + a]) < SOLDAR
                z[s[m] + a + 1] = z[s[m] + a]
    # normales a partir de la propia superficie, no de los triangulos
    h = .75
    gx = (alturas.lee(lx + h, ly, banda) - alturas.lee(lx - h, ly, banda)) / (2 * h)
    gy = (alturas.lee(lx, ly + h, banda) - alturas.lee(lx, ly - h, banda)) / (2 * h)
    for p in parches:
        k = shapely.contains_xy(p.zona, xy[:, 0], xy[:, 1]) & (cv < 10)
        a, b, h2 = xy[k, 0], xy[k, 1], .2
        en = lambda dx, dy: p.altura(a + dx, b + dy, alturas.lee(a + dx, b + dy, banda[k]))
        gx[k], gy[k] = (en(h2, 0) - en(-h2, 0)) / (2 * h2), (en(0, h2) - en(0, -h2)) / (2 * h2)
    # junto a un escalon de verdad la pendiente leida no vale: se recorta a la del terreno transitable
    p = np.hypot(gx, gy)
    f = np.minimum(1, .6 / np.maximum(p, 1e-6))
    normal = np.stack([-gx * f, -gy * f, np.ones(len(z))], 1)
    normal[cv >= 10] = (0, 0, 1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    vertices = np.column_stack([xy, z])

    # --- Caras verticales entre superficies a distinta altura ---
    ar = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    dueno = np.tile(np.arange(len(tri)), 3)
    s0, s1 = sitio[ar[:, 0]], sitio[ar[:, 1]]
    _, si = np.unique(sitio, return_inverse=True)
    a, b = si[ar[:, 0]], si[ar[:, 1]]
    par = np.minimum(a, b) * (si.max() + 1) + np.maximum(a, b)
    orden = np.argsort(par, kind="stable")
    ig = np.flatnonzero(par[orden][1:] == par[orden][:-1])
    e1, e2 = orden[ig], orden[ig + 1]
    distinto = cv[ar[e1, 0]] != cv[ar[e2, 0]]
    e1, e2 = e1[distinto], e2[distinto]
    # e1 recorre la arista de p a q con su cara a la izquierda; e2 al reves
    p1, q1 = ar[e1, 0], ar[e1, 1]
    p2, q2 = ar[e2, 1], ar[e2, 0]
    alto1 = (z[p1] + z[q1]) > (z[p2] + z[q2])
    A = np.where(alto1, p1, q2)
    B = np.where(alto1, q1, p2)                  # arriba, con la cara alta a la izquierda
    Cc = np.where(alto1, q2, p1)
    D = np.where(alto1, p2, q1)                  # abajo
    abajoA, abajoB = np.where(alto1, p2, q1), np.where(alto1, q2, p1)
    hay = (np.abs(z[A] - z[abajoA]) > .002) | (np.abs(z[B] - z[abajoB]) > .002)
    A, B, abajoA, abajoB = A[hay], B[hay], abajoA[hay], abajoB[hay]
    gr = np.stack([cv[A], cv[abajoA]], 1)
    curb = ((gr[:, 0] == ACERA) & (gr[:, 1] == VIA))
    mat_v = np.where(curb, COD["bordillo"], COD["escalon"])
    d = vertices[B, :2] - vertices[A, :2]
    largo = np.maximum(np.linalg.norm(d, axis=1), 1e-9)
    nor = np.stack([d[:, 1] / largo, -d[:, 0] / largo, np.zeros(len(d))], 1)

    # --- Agua: la lamina va aparte, sin choque, y debajo queda un fondo por el que se puede entrar y salir andando ---
    lamina_agua = None
    moja = clase[cara] == COD["agua"]
    if moja.any():
        usados, inv = np.unique(tri[moja], return_inverse=True)
        lamina_agua = vertices[usados], inv.reshape(-1, 3)
        hondo = np.minimum(FONDO, .26 + .22 * shapely.distance(shapely.points(vertices[usados, :2]), shapely.union_all(partes).boundary))
        tri = tri.copy()
        tri[moja] = inv.reshape(-1, 3) + len(vertices)
        vertices = np.concatenate([vertices, vertices[usados] - np.column_stack([0 * hondo, 0 * hondo, hondo])])
        normal, xy = np.concatenate([normal, normal[usados]]), vertices[:, :2]
        clase = clase.copy()
        clase[clase == COD["agua"]] = COD["tierra"]

    # --- Reparto en baldosas de 64 m ---
    col = np.stack([color.lee(xy[:, 0], xy[:, 1], b) for b in range(3)], 1)
    col = np.column_stack([np.clip(col + .5, 0, 255), np.full(len(col), 255)]).astype(np.uint8)
    centro = vertices[tri][:, :, :2].mean(1)
    lado = round(c.LADO_CELDA / BALDOSA)
    cual = lambda p: np.clip(((p[:, 0] - x0) // BALDOSA).astype(int), 0, lado - 1) + lado * np.clip(((y1 - p[:, 1]) // BALDOSA).astype(int), 0, lado - 1)
    bt = cual(centro)
    bv = cual((vertices[A, :2] + vertices[B, :2]) / 2) if len(A) else np.zeros(0, int)
    mt = clase[cara].astype(np.int64)
    mallas = []
    for k in range(lado * lado):
        esq = np.array([x0 + (k % lado) * BALDOSA, y1 - (k // lado) * BALDOSA])
        t = tri[bt == k]
        usados, inv = np.unique(t, return_inverse=True)
        w = bv == k
        n = int(w.sum())
        quad = np.stack([vertices[A[w]], vertices[B[w]], vertices[abajoB[w]], vertices[abajoA[w]]], 1).reshape(-1, 3)
        u_l = np.repeat(largo[w], 4) * np.tile([0, 1, 1, 0], n)
        ini_u = np.repeat((vertices[A[w]][:, 0] + vertices[A[w]][:, 1]) % 8, 4)
        uvq = np.stack([ini_u + u_l, quad[:, 2] % 8], 1) if n else np.zeros((0, 2))
        iq = (np.arange(n) * 4)[:, None] + np.array([[0, 2, 1, 0, 3, 2]])
        mallas.append(Malla(
            nombre=f"SM_Suelo_{celda}_{k:02d}",
            vertices=np.concatenate([vertices[usados], quad]), normales=np.concatenate([normal[usados], np.repeat(nor[w], 4, 0)]),
            uv=np.concatenate([(vertices[usados, :2] - esq) * (1, -1), uvq]), color=np.concatenate([col[usados], np.repeat(col[A[w]], 4, 0)]),
            caras=np.concatenate([inv.reshape(-1, 3), iq.reshape(-1, 3) + len(usados)]), material=np.concatenate([mt[bt == k], np.repeat(mat_v[w], 2)]),
            datos={"centro": [float(esq[0] + BALDOSA / 2), float(esq[1] - BALDOSA / 2)]}))
    if lamina_agua:
        v, t = lamina_agua
        mallas.append(Malla(nombre=f"SM_Agua_{celda}", vertices=v, normales=np.tile((0, 0, 1.0), (len(v), 1)), uv=(v[:, :2] - (x0, y1)) * (1, -1), color=np.tile(np.array([60, 76, 64, 255], np.uint8), (len(v), 1)),
                            caras=t, material=np.full(len(t), COD["agua"], np.int64), datos={"centro": [float(v[:, 0].mean()), float(v[:, 1].mean())], "agua": True}))
    return mallas


if __name__ == "__main__":
    import time
    for celda in sys.argv[1:] or ["E01_S00"]:
        t = time.monotonic()
        m = suelo(celda)
        area = {}
        for x in m:
            p = x.vertices[x.caras]
            a = np.abs(cruz(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])) / 2
            for k in np.unique(x.material):
                area[CLASES[k]] = area.get(CLASES[k], 0) + float(a[x.material == k].sum())
        print(celda, f"{time.monotonic() - t:.1f} s", "triangulos", sum(len(x.caras) for x in m), "vertices", sum(len(x.vertices) for x in m), "area", round(sum(area.values()), 2))
        print("  ", {k: round(v) for k, v in area.items()})
