"""El Madrid que se ve mas alla del mapa: relieve y foto aerea del IGN y volumenes de Catastro. Es fondo: ni se pisa ni lleva detalle.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/horizonte.py [baja]

Con "baja" pide al IGN el modelo del terreno de 25 m y dos ortofotos de los alrededores (CC BY 4.0 scne.es) y las deja en Datos/brutos/horizonte.
Los edificios salen del Catastro INSPIRE ya descargado: huella y plantas de cada parte; la altura es 3,05 m por planta. El color de los
tejados es el de la foto; el de las paredes es inventado por sorteo, porque ninguna fuente lo da.

Salida: Datos/procesados/celdas/horizonte.lsc, que importa mapa.py horizonte, y las dos fotos en Datos/procesados/texturas/lejos_*.png.
"""
from __future__ import annotations

import concurrent.futures as cf
import re
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import rasterio
import shapely
from PIL import Image
from scipy import ndimage

import comun as c
import malla_suelo as ms
from cerramientos import revuelto

CASA = c.BRUTOS / "horizonte"
LEJOS = (419000, 4455000, 451000, 4487000)       # 32 km de lado
CERCA = (429500, 4465500, 440500, 4476500)       # 11 km
MUNICIPIOS = ("28900", "28007", "28074", "28115", "28065", "28092", "28022")
PLANTA = 3.05
POS = re.compile(rb"<gml:posList[^>]*>([^<]+)</gml:posList>")
PLA = re.compile(rb"<bu-ext2d:numberOfFloorsAboveGround>(\d+)<")
# Paredes: ladrillo, crema, gris y blanco, en sRGB
PAREDES = np.array([(150, 98, 74), (163, 112, 86), (137, 84, 64), (176, 134, 104), (190, 176, 150), (201, 190, 168), (160, 156, 148), (208, 204, 196), (142, 138, 130)], np.uint8)
CRISTAL = np.array([(104, 116, 126), (88, 100, 112), (126, 134, 140)], np.uint8)


def baja() -> None:
    import requests
    from rasterio.io import MemoryFile
    from rasterio.windows import Window
    import descarga as d
    CASA.mkdir(parents=True, exist_ok=True)

    def pide(url, p):
        for k in range(4):
            r = requests.get(url, params=p, headers=d.AGENTE, timeout=(20, 120))
            if r.ok:
                return r.content
            time.sleep(4 * (k + 1))
        r.raise_for_status()

    (CASA / "mdt25.tif").write_bytes(pide("https://servicios.idee.es/wcs-inspire/mdt", {
        "SERVICE": "WCS", "VERSION": "2.0.1", "REQUEST": "GetCoverage", "COVERAGEID": "Elevacion25830_25", "FORMAT": "image/tiff",
        "SUBSET": [f"x({LEJOS[0]},{LEJOS[2]})", f"y({LEJOS[1]},{LEJOS[3]})"]}))
    for nombre, caja in (("orto_cerca.tif", CERCA), ("orto_lejos.tif", LEJOS)):
        lado, trozo = 8192, 2048
        n, m = lado // trozo, (caja[2] - caja[0]) * trozo / lado
        perfil = dict(driver="GTiff", width=lado, height=lado, count=3, dtype="uint8", crs=c.EPSG, transform=rasterio.transform.from_bounds(*caja, lado, lado), tiled=True,
                      blockxsize=512, blockysize=512, compress="JPEG", photometric="YCBCR", jpeg_quality=90)

        def uno(k):
            f, q = divmod(k, n)
            b = (caja[0] + q * m, caja[3] - (f + 1) * m, caja[0] + (q + 1) * m, caja[3] - f * m)
            x = pide("https://www.ign.es/wms-inspire/pnoa-ma", {"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": "OI.OrthoimageCoverage", "STYLES": "", "CRS": f"EPSG:{c.EPSG}",
                                                              "BBOX": ",".join(f"{v:.2f}" for v in b), "WIDTH": trozo, "HEIGHT": trozo, "FORMAT": "image/jpeg"})
            with MemoryFile(x) as mem, mem.open() as im:
                return f, q, im.read()
        with rasterio.open(CASA / nombre, "w", **perfil) as sal, cf.ThreadPoolExecutor(3) as g:
            for f, q, im in g.map(uno, range(n * n)):
                sal.write(im, window=Window(q * trozo, f * trozo, trozo, trozo))
    apunta()


def apunta() -> None:
    """Deja en el manifiesto lo que se ha bajado, con su huella."""
    import datetime as dt
    import yaml
    import descarga as d
    m = d.lee_manifiesto()
    for f in yaml.safe_load((Path(__file__).parent / "fuentes.yml").read_text(encoding="utf-8"))["horizonte"]:
        r = c.BRUTOS / f["destino"]
        m[f["destino"]] = {"id": f["id"], "url": f["url"], "bytes": r.stat().st_size, "sha256": d.sha256(r), "modificado_en_origen": "",
                           "descargado": dt.date.fromtimestamp(r.stat().st_mtime).isoformat(), "licencia": f["licencia"]}
    d.guarda_manifiesto(m)


def partes() -> tuple[np.ndarray, np.ndarray]:
    """Huella (sin patios) y plantas de las partes de edificio que rodean el mapa."""
    k = c.celdas().total_bounds
    medio, semi = np.array([(k[0] + k[2]) / 2, (k[1] + k[3]) / 2]), np.array([(k[2] - k[0]) / 2, (k[3] - k[1]) / 2])
    xy, n, plantas = [], [], []
    for m in MUNICIPIOS:
        z = zipfile.ZipFile(c.BRUTOS / f"catastro/A.ES.SDGC.BU.{m}.zip")
        with z.open(f"A.ES.SDGC.BU.{m}.buildingpart.gml") as f:
            resto = b""
            while b := f.read(1 << 25):
                *trozos, resto = (resto + b).split(b"</bu-ext2d:BuildingPart>")
                for x in trozos:
                    p, a = PLA.search(x), POS.search(x)
                    if not p or not a or p.group(1) == b"0":
                        continue
                    i = a.group(1).split(None, 2)
                    d = max(abs(float(i[0]) - medio[0]) - semi[0], abs(float(i[1]) - medio[1]) - semi[1])
                    h = int(p.group(1))
                    if d > 14000 or (d > 4000 and h < 9) or (d > 2400 and h < 3):
                        continue
                    q = np.array(a.group(1).split(), float).reshape(-1, 2)
                    xy.append(q)
                    n.append(len(q))
                    plantas.append(h)
    g = shapely.polygons(shapely.linearrings(np.concatenate(xy), indices=np.repeat(np.arange(len(n)), n)))
    return g, np.array(plantas)


class Mapa:
    """Lee un raster suelto por coordenadas, con interpolacion."""

    def __init__(self, ruta, suave=0.0):
        with rasterio.open(ruta) as f:
            self.a = f.read().astype(np.float32)
            self.x0, self.y1, self.paso = f.bounds.left, f.bounds.top, f.res[0]
        if suave:
            self.a = np.stack([ndimage.gaussian_filter(b, suave) for b in self.a])

    def __call__(self, x, y):
        p = np.stack([(self.y1 - np.asarray(y)) / self.paso - .5, (np.asarray(x) - self.x0) / self.paso - .5])
        r = np.stack([ndimage.map_coordinates(b, p, order=1, mode="nearest") for b in self.a], -1)
        return r[..., 0] if len(self.a) == 1 else r


def curva(x, y, borde) -> np.ndarray:
    """Lo que baja el suelo por la redondez de la Tierra, contada la refraccion."""
    return shapely.distance(shapely.points(x, y), borde) ** 2 / 1.46e7


def main() -> int:
    if "baja" in sys.argv[1:]:
        baja()
    from paquetes import Paquete
    t0 = time.monotonic()
    p = Paquete("horizonte")
    borde = c.celdas().union_all()
    alto = Mapa(CASA / "mdt25.tif")
    k = borde.bounds
    terreno = ms.Raster("terreno_50cm.tif", (k[0] - 1, k[1] - 1, k[2] + 1, k[3] + 1), 1, np.float32)
    orilla = shapely.get_coordinates(shapely.segmentize(borde.buffer(-.4, join_style="mitre").exterior, 8))
    z_orilla, arbol = terreno.lee(*orilla.T, 0), shapely.STRtree(shapely.points(orilla))

    def cota(x, y):
        """MDT de 25 m, cosido en 150 m con el suelo del juego."""
        q = shapely.points(x, y)
        d = shapely.distance(q, borde)
        m = np.clip(d / 150, 0, 1)
        m = m * m * (3 - 2 * m)
        suyo = z_orilla[arbol.nearest(q)] - .05
        return suyo * (1 - m) + (alto(x, y) - .6 * np.clip(d / 60, 0, 1)) * m - d ** 2 / 1.46e7

    def terrenos(nombre, caja, paso, hueco, material):
        x, y = np.arange(caja[0], caja[2] + 1, paso), np.arange(caja[1], caja[3] + 1, paso)
        gx, gy = np.meshgrid(x, y)
        z = cota(gx.ravel(), gy.ravel()).reshape(gx.shape)
        cuadro = shapely.box(gx[:-1, :-1], gy[:-1, :-1], gx[1:, 1:], gy[1:, 1:])
        fuera = ~shapely.intersects(cuadro, hueco)
        i = np.arange(gx.size).reshape(gx.shape)
        a, b, d, e = (u[fuera] for u in (i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]))
        caras = np.concatenate([np.stack([a, b, d], 1), np.stack([a, d, e], 1)])
        v = np.column_stack([gx.ravel(), gy.ravel(), z.ravel()])
        dy, dx = np.gradient(z, paso)
        nor = np.dstack([-dx, -dy, np.ones_like(z)]).reshape(-1, 3)
        # el borde que no encaja en la cuadricula, con triangulos a medida
        franja = shapely.difference(shapely.union_all(cuadro[shapely.intersects(cuadro, hueco) & ~shapely.contains(hueco, cuadro)]), hueco)
        t = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.segmentize(franja, 8 if paso < 50 else paso)))
        q = shapely.get_coordinates(shapely.orient_polygons(t)).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
        w = np.column_stack([q, cota(*q.T)])
        caras = np.concatenate([caras, np.arange(len(q)).reshape(-1, 3) + len(v)])
        v, nor = np.concatenate([v, w]), np.concatenate([nor, np.tile((0, 0, 1.0), (len(w), 1))])
        usa, caras = np.unique(caras, return_inverse=True)
        v, nor = v[usa], nor[usa] / np.linalg.norm(nor[usa], axis=1, keepdims=True)
        uv = np.column_stack([(v[:, 0] - caja[0]) / (caja[2] - caja[0]), (caja[3] - v[:, 1]) / (caja[3] - caja[1])])
        p.malla(nombre, "horizonte", v, nor, [uv], np.full((len(v), 4), 255, np.uint8), caras.reshape(-1, 3), np.zeros(caras.size // 3, int), [material], origen=c.origen(), datos={"sin_campo": True, "sin_trazo": True})

    terrenos("SM_Horizonte", CERCA, 25, borde.buffer(-.4, join_style="mitre"), "lejos_cerca")
    terrenos("SM_Lejos_Terreno", LEJOS, 125, shapely.box(CERCA[0] + 60, CERCA[1] + 60, CERCA[2] - 60, CERCA[3] - 60), "lejos_lejos")
    print(f"terreno  {time.monotonic() - t0:.0f} s", flush=True)

    # --- Edificios -------------------------------------------------------------------------------------------------
    g, plantas = partes()
    total = len(g)
    d = shapely.distance(g, borde)
    area = shapely.area(g)
    vale = shapely.is_valid(g) & ~shapely.intersects(shapely.centroid(g), borde) & (area > np.interp(d, (0, 800, 2500), (14, 35, 90)))
    g, plantas, d = g[vale], plantas[vale], d[vale]
    g = shapely.orient_polygons(np.where(d < 1200, shapely.simplify(g, .4), shapely.simplify(g, 1.1)))
    ok = (shapely.get_type_id(g) == 3) & ~shapely.is_empty(g)
    g, plantas, d = g[ok], plantas[ok], d[ok]
    q, w = shapely.get_coordinates(g, return_index=True)
    n = np.bincount(w, minlength=len(g))
    ini = np.r_[0, np.cumsum(n)[:-1]]
    zq = cota(*q.T)
    suelo = np.minimum.reduceat(zq, ini)
    azar = [revuelto(q[ini], s) for s in (3, 4, 5)]
    alturas = plantas * PLANTA + .6 + azar[0] * 1.2
    techo = np.maximum.reduceat(zq, ini) * .3 + suelo * .7 + alturas
    muro = PAREDES[(azar[1] * len(PAREDES)).astype(int)].astype(float) * (.85 + .3 * azar[2])[:, None]
    torre = (plantas >= 17) & (azar[2] < .7)
    muro[torre] = CRISTAL[(azar[1][torre] * 3).astype(int)]
    foto = Mapa(CASA / "orto_cerca.tif", 1.5)
    centro = shapely.get_coordinates(shapely.point_on_surface(g))
    dentro = (centro[:, 0] > CERCA[0]) & (centro[:, 0] < CERCA[2]) & (centro[:, 1] > CERCA[1]) & (centro[:, 1] < CERCA[3])
    tejado = np.tile((150.0, 130, 115), (len(g), 1))
    tejado[dentro] = foto(*centro[dentro].T)
    # paredes: cada lado, un cuadro; la u corre por el perimetro y la v sube, en metros
    lado = np.flatnonzero(np.r_[w[1:] == w[:-1], False])
    a, b, de = q[lado], q[lado + 1], w[lado]
    largo = np.linalg.norm(b - a, axis=1)
    sirve = largo > .3
    a, b, de, largo = a[sirve], b[sirve], de[sirve], largo[sirve]
    corre = np.cumsum(largo) - largo
    nor = np.column_stack([(b - a)[:, 1], -(b - a)[:, 0], np.zeros(len(a))]) / largo[:, None]
    z0, z1 = suelo[de] - 1.5, techo[de]
    pared = np.stack([np.column_stack([a, z0]), np.column_stack([b, z0]), np.column_stack([b, z1]), np.column_stack([a, z1])], 1)
    uv = np.stack([np.column_stack([corre % 512, 0 * z0 - 1.5]), np.column_stack([corre % 512 + largo, 0 * z0 - 1.5]), np.column_stack([corre % 512 + largo, z1 - z0 - 1.5]), np.column_stack([corre % 512, z1 - z0 - 1.5])], 1)
    # tejados
    t = shapely.constrained_delaunay_triangles(g)
    tri, cual = shapely.get_parts(t, return_index=True)
    qt = shapely.get_coordinates(shapely.orient_polygons(tri)).reshape(-1, 4, 2)[:, :3]
    # en paquetes por zonas: Nanite trabaja mejor con trozos compactos
    zona = np.where(d < 1500, 0, np.where(d < 4100, 1, 2)) * 4 + (centro[:, 0] > 435000) + 2 * (centro[:, 1] > 4471100)
    zona[zona >= 8] = 8
    caras_total = 0
    for z in np.unique(zona):
        m, r = zona[de] == z, zona[cual] == z
        v = np.concatenate([pared[m].reshape(-1, 3), np.column_stack([qt[r].reshape(-1, 2), np.repeat(techo[cual[r]], 3)])])
        nn = np.concatenate([np.repeat(nor[m], 4, 0), np.tile((0, 0, 1.0), (int(r.sum()) * 3, 1))])
        u = np.concatenate([uv[m].reshape(-1, 2), qt[r].reshape(-1, 2) % 512])
        col = np.concatenate([np.repeat(np.column_stack([muro[de[m]], np.where(torre[de[m]], 200, 255)]), 4, 0), np.repeat(np.column_stack([tejado[cual[r]], np.zeros(int(r.sum()))]), 3, 0)])
        k = np.arange(int(m.sum()))[:, None] * 4
        f = np.concatenate([np.concatenate([k + (0, 1, 2), k + (0, 2, 3)]), np.arange(int(r.sum()) * 3).reshape(-1, 3) + int(m.sum()) * 4])
        caras_total += len(f)
        p.malla(f"SM_Lejos_Casas_{z}", "horizonte", v, nn, [u], np.clip(col, 0, 255).astype(np.uint8), f, np.zeros(len(f), int), ["lejos_casa"], origen=c.origen(), datos={"sin_campo": True, "sin_trazo": True})
    ruta = p.guarda()
    for nombre, sale in (("orto_cerca.tif", "lejos_cerca.png"), ("orto_lejos.tif", "lejos_lejos.png")):
        with rasterio.open(CASA / nombre) as f:
            im = np.moveaxis(f.read(), 0, 2)
        # la foto lleva dentro la luz del dia del vuelo: se aplana un poco para que sirva de color
        x = im.astype(np.float32)
        x = x.mean((0, 1)) + (x - x.mean((0, 1))) * .88
        Image.fromarray(np.clip(x, 0, 255).astype(np.uint8)).save(c.PROCESADOS / "texturas" / sale, compress_level=1)
    c.guarda_resultado("horizonte", {"partes_leidas": total, "edificios": int(len(g)), "triangulos_de_edificios": int(caras_total), "mas_alto_plantas": int(plantas.max())})
    print(f"{total} partes, {len(g)} edificios, {caras_total} triangulos; {ruta.stat().st_size / 1e6:.0f} MB   {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
