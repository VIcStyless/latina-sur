"""Dibuja el mapa que se ve dentro del juego (el grande y el redondo de la esquina) y el rotulo del titulo.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/mapa_juego.py

Todo sale de la cartografia municipal, con un estilo propio: noche azulada, calles crema, parques verde toldo y sitios en teja.
Salida: Datos/procesados/interfaz/T_Mapa.png (8192 x 8192) y T_Rotulo.png, que mete en Unreal Herramientas/unreal/interfaz.py,
y Content/LatinaSur/Generado/Datos/mapa.csv con la esquina noroeste y el lado, en cm del juego.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
import rasterio.features
import shapely
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

import comun as c
from clases_suelo import CARTO, COD

SALE = c.PROCESADOS / "interfaz"
LADO, PIXELES = 5632.0, 8192
FUENTES = c.PROYECTO / "Content/LatinaSur/Interfaz/Fuentes"
HITOS = {"10007113", "10007754", "10007544"}
rgb = lambda x: np.array([int(x[i:i + 2], 16) for i in (0, 2, 4)], np.float32)
FONDO, SUELO, MANZANA, ACERA, CALLE, PARQUE, TIERRA, AGUA, PISTA, EDIF, BORDE, VIAS, TEJA = map(rgb, (
    "141c26", "222d39", "273340", "44515f", "b9b09f", "2c5a43", "33473f", "2f78a8", "3d7a5c", "56677a", "7b8ea3", "0e141b", "c4573a"))


def suave(m: np.ndarray, borra: float = .75) -> np.ndarray:
    """Borde limpio de una mascara dibujada a cuadros."""
    f = ndimage.gaussian_filter(m.astype(np.float32), borra)
    return np.clip((f - .5) * 2.6 + .5, 0, 1)


def mapa() -> None:
    x0, y0, x1, y1 = c.celdas().total_bounds
    cx, cy = round((x0 + x1) / 2 / 256) * 256, round((y0 + y1) / 2 / 256) * 256
    este, norte = cx - LADO / 2, cy + LADO / 2
    paso = LADO / PIXELES
    t = rasterio.Affine(paso, 0, este, 0, -paso, norte)
    with rasterio.open(c.PROCESADOS / "clases_50cm.tif") as f:
        w = rasterio.windows.from_bounds(este, norte - LADO, este + LADO, norte, f.transform)
        clases = f.read(1, window=w, out_shape=(PIXELES, PIXELES), boundless=True, fill_value=0, resampling=rasterio.enums.Resampling.nearest)
    im = np.empty((PIXELES, PIXELES, 3), np.float32)
    im[:] = FONDO

    def pinta(m, color, cuanto=1.0):
        a = (suave(m) if m.dtype == bool else m) * cuanto
        filas = np.flatnonzero(a.max(1) > 0)
        if len(filas):
            i, j = filas[0], filas[-1] + 1
            im[i:j] += (color - im[i:j]) * a[i:j, :, None]

    de = lambda *n: np.isin(clases, [COD[k] for k in n])
    pinta(clases > 0, SUELO)
    pinta(de("pavimento", "edificio"), MANZANA)
    pinta(de("tierra", "huerto"), TIERRA, .75)
    pinta(de("jardin"), PARQUE)
    pinta(de("acera", "isleta", "vado", "bici", "bordillo", "escalon"), ACERA)
    pinta(de("asfalto"), CALLE, .55)
    pinta(de("pista", "juegos"), PISTA)
    pinta(de("calzada", "circuito", "raya_roja", "raya_blanca"), CALLE)
    pinta(de("agua"), AGUA)
    quema = lambda g, todo=False: rasterio.features.rasterize([x for x in g if x is not None and not x.is_empty], (PIXELES, PIXELES), transform=t, all_touched=todo, dtype="uint8").astype(bool)
    e = gpd.read_file(c.PROCESADOS / "edificios.gpkg", layer="piezas_3d")
    col = next(k for k in e.columns if k.lower() in ("id_3d", "id3d", "edificio"))
    pisa = quema(shapely.force_2d(e.geometry.values))
    pinta(pisa, EDIF)
    dentro = suave(pisa, 1.0)
    pinta(np.clip(dentro - suave(ndimage.binary_erosion(pisa, iterations=1), 1.0), 0, 1), BORDE, .8)
    es = e[col].astype(str).isin(HITOS).to_numpy()
    if es.any():
        pinta(quema(shapely.force_2d(e.geometry.values[es])), TEJA)
    via = gpd.read_file(c.PROCESADOS / CARTO, layer="03_eje_ferrocarril_l").geometry.values
    pinta(quema(shapely.buffer(shapely.force_2d(via), 1.3)), VIAS, .9)
    # Fuera de los dos barrios, mas apagado; y su limite, en teja
    nucleo = quema([c.nucleo()])
    im[~nucleo] = im[~nucleo] * .72 + FONDO * .28
    pinta(quema(shapely.get_parts(shapely.boundary(c.nucleo()).buffer(3.2))), TEJA, .85)
    SALE.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(SALE / "T_Mapa.png")
    x, y, _ = c.a_unreal(este, norte, 0)
    (c.PROYECTO / "Content/LatinaSur/Generado/Datos/mapa.csv").write_text(f"{float(x):.0f};{float(y):.0f};{LADO * 100:.0f}\n", encoding="utf-8", newline="\n")


def rotulo() -> None:
    """El titulo, como una placa de calle esmaltada con su toldo verde encima."""
    E = 3
    w, h = 1500, 640
    im = Image.new("RGBA", (w * E, h * E))
    d = ImageDraw.Draw(im)
    f = lambda n, s: ImageFont.truetype(str(FUENTES / f"BarlowCondensed-{n}.ttf"), s * E)
    caja = lambda a, b, x, y: [a * E, b * E, x * E, y * E]
    # placa
    d.rounded_rectangle(caja(60, 150, 1440, 560), 34 * E, fill=(16, 44, 92, 255))
    d.rounded_rectangle(caja(78, 168, 1422, 542), 24 * E, outline=(244, 240, 228, 255), width=7 * E)
    texto, fuente = "LATINA SUR", f("ExtraBold", 268)
    a = d.textbbox((0, 0), texto, font=fuente)
    d.text(((w * E - (a[2] - a[0])) / 2 - a[0], 200 * E - a[1]), texto, font=fuente, fill=(246, 242, 230, 255))
    s, fuente = "LAS ÁGUILAS  ·  ALUCHE  ·  MADRID", f("SemiBold", 62)
    a = d.textbbox((0, 0), s, font=fuente)
    d.text(((w * E - (a[2] - a[0])) / 2 - a[0], 452 * E - a[1]), s, font=fuente, fill=(246, 188, 74, 255))
    # brillo del esmalte
    g = np.asarray(im).astype(np.float32).copy()
    yy = np.linspace(0, 1, g.shape[0])[:, None]
    esmalte = (np.abs(g[..., 2] - 92) < 2) & (np.abs(g[..., 0] - 16) < 2)
    g[..., :3] = np.where(esmalte[..., None], g[..., :3] * (1.35 - .6 * yy[..., None]), g[..., :3])
    im = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    # toldo a rayas con su faldon ondulado
    n, x0, x1 = 23, 40, 1460
    paso = (x1 - x0) / n
    for k in range(n):
        color = (24, 104, 70, 255) if k % 2 == 0 else (240, 236, 222, 255)
        a, b = x0 + k * paso, x0 + (k + 1) * paso
        u, v = 90 + (a - 40) * (1320 / 1420), 90 + (b - 40) * (1320 / 1420)
        d.polygon([(u * E, 40 * E), (v * E, 40 * E), (b * E, 128 * E), (a * E, 128 * E)], fill=color)
        d.rectangle(caja(a, 126, b, 150), fill=color)
        d.ellipse(caja(a, 136, b, 164 + paso * .1), fill=color)
    d.line([(x0 * E, 127 * E), (x1 * E, 127 * E)], fill=(0, 0, 0, 90), width=2 * E)
    sombra = Image.new("RGBA", im.size)
    sombra.putalpha(im.getchannel("A").point(lambda v: v * .55))
    sombra = sombra.filter(ImageFilter.GaussianBlur(11 * E))
    fin = Image.new("RGBA", im.size)
    fin.alpha_composite(sombra, (0, 10 * E))
    fin.alpha_composite(im)
    fin.resize((w, h), Image.LANCZOS).save(SALE / "T_Rotulo.png")


def main() -> int:
    t0 = time.monotonic()
    mapa()
    rotulo()
    print(f"{(SALE / 'T_Mapa.png').stat().st_size / 1e6:.1f} MB  {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
