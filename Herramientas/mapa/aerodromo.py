"""Las pistas, las calles de rodaje y la plataforma del aerodromo de Cuatro Vientos, a partir de sus bordes oficiales.

La cartografia 1:1000 dibuja los bordes como lineas sueltas (03_PISTA_AEROPUERTO_L), no como superficies. Aqui se cierran los huecos entre
ellas (CIERRES, a mano, sobre la ortofoto) y se rellena desde un punto de cada superficie (PAVIMENTO).

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/aerodromo.py <imagen.jpg>      (para verlo sobre la ortofoto)
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio.features
import shapely
from scipy import ndimage

import comun as c

E, N, PASO = 432000.0, 4469000.0, .5
CIERRES = [                                      # en metros desde (E, N)
    [(606.5, 266.2), (604, 266.2), (602, 237), (598.5, 236)], [(2082, 155.4), (2086, 155), (2091, 125.5), (2091.6, 123)], [(1195, 104.6), (1195, -80)], [(2411, 3), (2411, -80)], [(601, 187), (601, 195)], [(569, 192), (570, 197)]]
CAMPO = [(700, 190), (1000, 170), (1350, 140), (1800, 110), (1740, 52), (1890, 41), (2015, 32), (2180, 20), (1500, 300), (900, 60), (2200, 100), (1623, 120), (2250, 400)]
# Lo que la cartografia no cierra, seguido sobre la ortofoto: la plataforma del norte, el rodaje que baja a la pista y el camino perimetral
PLATAFORMA = [(1180, 720), (1205, 665), (1310, 640), (1395, 625), (1505, 601), (1552, 578), (1660, 556), (1692, 548), (1705, 720)]
BAJADA, ANCHO_BAJADA = [(1700, 556), (1800, 533), (1880, 512), (1932, 489), (1970, 458), (1998, 412), (2021, 350), (2040, 280), (2059, 190), (2066, 150)], 21.0
PERIMETRO, ANCHO_PERIMETRO = [(1505, 601), (1424, 619), (1330, 629), (1210, 632), (1120, 625), (1060, 611), (985, 616), (850, 530), (720, 437), (620, 373), (612, 350), (609, 262)], 5.0


def lineas() -> np.ndarray:
    zona = c.AERODROMO.buffer(80)
    g = gpd.read_file(f"zip://{c.BRUTOS / 'ayuntamiento/cartografia/10.Latina.ZIP'}!03_PISTA_AEROPUERTO_L.shp", bbox=zona.bounds)
    return shapely.force_2d(g.geometry.values)


@lru_cache(1)
def superficies() -> tuple:
    """Poligonos de lo asfaltado, y el eje de la pista principal con su ancho."""
    x0, y0, x1, y1 = c.AERODROMO.buffer(60).bounds
    t = rasterio.Affine(PASO, 0, x0, 0, -PASO, y1)
    forma = (int((y1 - y0) / PASO), int((x1 - x0) / PASO))
    cierra = [shapely.LineString(np.array(p) + (E, N)) for p in CIERRES]
    barrera = rasterio.features.rasterize([*lineas(), *cierra], forma, transform=t, all_touched=True, dtype=np.uint8).astype(bool)
    trozo, _ = ndimage.label(~barrera)
    de = lambda p: trozo[int((y1 - N - p[1]) / PASO), int((p[0] + E - x0) / PASO)]
    campo = np.isin(trozo, list({de(p) for p in CAMPO} - {0}))
    if any(campo[int((y1 - N - v) / PASO), int((u + E - x0) / PASO)] for u, v in ((1000, 229), (1000, 215), (2000, 155), (1000, 121))):
        raise SystemExit("Los bordes de la pista no cierran")
    y, _ = np.mgrid[0:forma[0], 0:forma[1]]
    m = ~campo & (y1 - (y + .5) * PASO < N + 275)                         # al norte de la pista las lineas sueltas no encierran nada
    m = ndimage.binary_opening(m, iterations=3)                           # las lineas que cruzan el campo no son superficie
    p = [shapely.geometry.shape(g).buffer(.3) for g, v in rasterio.features.shapes(m.astype(np.uint8), m, transform=t) if v]
    linea = lambda q, ancho: shapely.LineString(np.array(q) + (E, N)).buffer(ancho / 2, cap_style="flat")
    p += [shapely.Polygon(np.array(PLATAFORMA) + (E, N)), linea(BAJADA, ANCHO_BAJADA), linea(PERIMETRO, ANCHO_PERIMETRO)]
    p = shapely.get_parts(shapely.simplify(shapely.union_all(p), .25))
    return tuple(q for q in p if q.area > 60)


# La pista principal, medida entre sus dos bordes: eje de oeste a este, ancho y numeros de cabecera (se leen al aterrizar)
EJE, ANCHO, NUMEROS = ((E + 603.5, N + 251.6), (E + 2082.5, N + 140.6)), 29.4, ("09", "27")
EJE_TIERRA, ANCHO_TIERRA = ((432860.0, 4469384.5), (433980.0, 4469295.0)), 36.0      # la de tierra, sobre la ortofoto


# Trazos de cada cifra en una caja de 3 x 9 m: rectangulos (x0, y0, x1, y1)
CIFRAS = {"0": [(0, 0, .8, 9), (2.2, 0, 3, 9), (.8, 0, 2.2, 1), (.8, 8, 2.2, 9)], "9": [(2.2, 0, 3, 9), (0, 4, .8, 9), (.8, 8, 2.2, 9), (.8, 4, 2.2, 5), (0, 0, 2.2, 1)],
          "2": [(0, 0, 3, 1), (0, 1, .8, 5), (.8, 4, 3, 5), (2.2, 5, 3, 9), (0, 8, 2.2, 9)], "7": [(2.2, 0, 3, 9), (0, 8, 2.2, 9)]}


@lru_cache(1)
def marcas() -> np.ndarray:
    """La pintura de la pista: umbrales, numeros, eje y zona de toma. Cuadros (n x 4 x 2) en EPSG:25830."""
    a, b = (np.array(p) for p in EJE)
    largo, u = np.linalg.norm(b - a), (b - a) / np.linalg.norm(b - a)
    n = np.array([-u[1], u[0]])
    r = []

    def pon(origen, sentido, x0, y0, x1, y1):    # x a la derecha del que aterriza, y pista adelante
        t, d = u * sentido, -n * sentido
        r.append([origen + d * x + t * y for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])

    for origen, sentido, numero in ((a, 1, NUMEROS[0]), (b, -1, NUMEROS[1])):
        for k in range(4):                       # umbral
            for s in (-1, 1):
                x = 1.7 + k * 3.2
                pon(origen, sentido, *(sorted((s * x, s * (x + 1.7)))[0], 6, sorted((s * x, s * (x + 1.7)))[1], 30))
        for k, cifra in enumerate(numero):
            for x0, y0, x1, y1 in CIFRAS[cifra]:
                pon(origen, sentido, -3.9 + 4.8 * k + x0, 42 + y0, -3.9 + 4.8 * k + x1, 42 + y1)
        for s in (-1, 1):                        # punto de visada
            pon(origen, sentido, *(sorted((s * 5.2, s * 9.2))[0], 260, sorted((s * 5.2, s * 9.2))[1], 300))
            pon(origen, sentido, *(sorted((s * 5.2, s * 8.0))[0], 150, sorted((s * 5.2, s * 8.0))[1], 172))
    for y in np.arange(66, largo - 90, 50):      # eje
        pon(a, 1, -.225, y, .225, y + 30)
    for s in (-1, 1):                            # bordes
        for y in np.arange(0, largo, 40):
            x = s * (ANCHO / 2 - .9)
            pon(a, 1, x - .225, y, x + .225, min(y + 40, largo))
    q = np.array(r)
    area = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 1, 1] - q[:, 0, 1]) * (q[:, 2, 0] - q[:, 0, 0])
    q[area < 0] = q[area < 0][:, ::-1]
    return q


def main() -> int:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x0, y0, x1, y1 = c.AERODROMO.bounds
    fig, ax = plt.subplots(figsize=(24, 9))
    with rasterio.open(c.BRUTOS / "ortofoto/madrid_2023_25cm.tif") as f:
        w = rasterio.windows.from_bounds(x0, y0, x1, y1, f.transform)
        im = f.read([1, 2, 3], window=w, out_shape=(3, int(y1 - y0), int(x1 - x0)), boundless=True)
    with rasterio.open(c.BRUTOS / "ortofoto/pnoa_2023_25cm.tif") as f:
        w = rasterio.windows.from_bounds(x0, y0, x1, y1, f.transform)
        im2 = f.read([1, 2, 3], window=w, out_shape=(3, int(y1 - y0), int(x1 - x0)), boundless=True)
    ax.imshow(np.where(im.sum(0) < 6, im2, im).transpose(1, 2, 0), extent=(x0, x1, y0, y1))
    for p in superficies():
        ax.fill(*p.exterior.xy, color="deepskyblue", alpha=.35)
        for h in p.interiors:
            ax.fill(*h.xy, color="lime", alpha=.25)
    for l in lineas():
        ax.plot(*l.xy, "r-", lw=.6)
    for (a, b), an in ((EJE, ANCHO), (EJE_TIERRA, ANCHO_TIERRA)):
        ax.plot([a[0], b[0]], [a[1], b[1]], "y--", lw=1)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    plt.tight_layout()
    plt.savefig(sys.argv[1], dpi=85)
    print(len(superficies()), "superficies,", round(sum(p.area for p in superficies())), "m2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
