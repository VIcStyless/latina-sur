"""Baja por WMS las ortofotos del ambito que describe fuentes.yml y las deja como GeoTIFF de 25 cm.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/ortofoto.py [--otra-vez]

Salida: Datos/brutos/ortofoto/*.tif, apuntadas en Datos/manifiesto.json. Si ya estan, no se vuelven a pedir.
Solo se usan para medir: comparar el mapa con la foto aerea. No se calcan texturas de ellas.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import rasterio
import rasterio.windows
import requests
import shapely
import yaml
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.windows import Window
from shapely.geometry import box

import comun as c
import descarga as d

PASO = 0.25              # metros por pixel, la resolucion del PNOA
LADO = 2048              # pixeles por peticion; el servicio admite hasta 4096
CONEXIONES = 3           # por servicio


def bloques() -> tuple[int, int, int, int, list[tuple[int, int, tuple]]]:
    x0, y0, x1, y1 = c.ambito().bounds
    e0, n1, m = math.floor(x0), math.ceil(y1), LADO * PASO
    cols, filas = math.ceil((x1 - e0) / m), math.ceil((n1 - y0) / m)
    lista = []
    for f in range(filas):
        for k in range(cols):
            caja = (e0 + k * m, n1 - (f + 1) * m, e0 + (k + 1) * m, n1 - f * m)
            if shapely.intersects(c.ambito(), box(*caja)):
                lista.append((f, k, caja))
    return e0, n1, cols, filas, lista


def pide(o: dict, caja: tuple) -> np.ndarray:
    p = {"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": o["capa"], "STYLES": "", "CRS": f"EPSG:{c.EPSG}",
         "BBOX": ",".join(f"{v:.2f}" for v in caja), "WIDTH": LADO, "HEIGHT": LADO, "FORMAT": "image/jpeg"}
    for intento in range(4):
        try:
            r = requests.get(o["wms"], params=p, headers=d.AGENTE, timeout=(20, 90))
            r.raise_for_status()
            if not r.headers.get("Content-Type", "").startswith("image/"):
                raise RuntimeError(f"no es una imagen: {r.text[:200]}")
            with MemoryFile(r.content) as mem, mem.open() as im:
                img = im.read()
            if img.shape != (3, LADO, LADO):
                raise RuntimeError(f"tamano {img.shape}")
            return img
        except requests.RequestException as e:
            if intento == 3 or (e.response is not None and 400 <= e.response.status_code < 500):
                raise
            time.sleep(3 * (intento + 1))


def baja(o: dict) -> str:
    t = time.monotonic()
    e0, n1, cols, filas, lista = bloques()
    destino = c.BRUTOS / o["destino"]
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name("parcial_" + destino.name)
    perfil = dict(driver="GTiff", width=cols * LADO, height=filas * LADO, count=3, dtype="uint8", crs=c.EPSG,
                  transform=rasterio.transform.from_origin(e0, n1, PASO, PASO), tiled=True, blockxsize=512, blockysize=512,
                  compress="JPEG", photometric="YCBCR", jpeg_quality=92, sparse_ok=True)
    vacios = 0
    with rasterio.open(parcial, "w", **perfil) as sal, cf.ThreadPoolExecutor(CONEXIONES) as grupo:
        futuros = {grupo.submit(pide, o, caja): (f, k) for f, k, caja in lista}
        for futuro in cf.as_completed(futuros):
            f, k = futuros[futuro]
            img = futuro.result()
            vacios += bool(img.std() < 2)
            sal.write(img, window=Window(k * LADO, f * LADO, LADO, LADO))
    with rasterio.open(parcial, "r+") as sal:
        sal.build_overviews([2, 4, 8, 16, 32], Resampling.average)
    parcial.replace(destino)
    m = d.lee_manifiesto()
    m[o["destino"]] = {"id": o["id"], "url": f"{o['wms']}?LAYERS={o['capa']}", "bytes": destino.stat().st_size,
                       "sha256": d.sha256(destino), "modificado_en_origen": f"vuelo {o['vuelo']}",
                       "descargado": dt.date.today().isoformat(), "licencia": o["licencia"]}
    d.guarda_manifiesto(m)
    return f"{o['id']}: {len(lista)} bloques, {vacios} vacios, {destino.stat().st_size / 1e6:.0f} MB, {time.monotonic() - t:.0f} s"


def cubre(ruta: Path) -> bool:
    """Si la foto que hay llega a todo el ambito: al ampliarlo hay que volver a pedirla."""
    with rasterio.open(ruta) as f:
        return box(*f.bounds).covers(box(*c.ambito().bounds)) and all(f.read(1, window=rasterio.windows.from_bounds(*caja, f.transform), out_shape=(16, 16)).any()
                                                                     for *_, caja in bloques()[4])


def main() -> int:
    conf = yaml.safe_load((d.AQUI / "fuentes.yml").read_text(encoding="utf-8"))
    pendientes = [o for o in conf["ortofotos"] if "--otra-vez" in sys.argv or not (c.BRUTOS / o["destino"]).exists()
                  or o["destino"] not in d.lee_manifiesto() or not cubre(c.BRUTOS / o["destino"])]
    fallos = 0
    for o in pendientes:                       # de una en una: cada una ya usa varias conexiones
        try:
            print(baja(o), flush=True)
        except Exception as e:
            fallos += 1
            print(f"FALLO {o['id']}: {type(e).__name__}: {e}", flush=True)
    print(f"{len(pendientes) - fallos} bajadas, {len(conf['ortofotos']) - len(pendientes)} ya estaban, {fallos} fallos")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
