"""Revisa a resolucion completa los modelos del terreno (MDT) y de superficies (MDS) de 10 cm y saca versiones de 50 cm.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/rasters.py

  mdt      terreno de 2023, el que se usa para el juego
  mds      superficies de 2023: tejados, arboles, coches
  mdt_act  terreno actualizado en marzo de 2026, solo de contraste: peor en parques y patios, mejor en calles en sombra

Salida en Datos/procesados: <modelo>.vrt (mosaico de 10 cm que apunta a los ZIP originales), <modelo>_50cm.tif (media)
y resultados/rasters.json: pixeles sin dato, cotas extremas, escalones entre hojas y error frente a la cartografia.

El de 2023 sale de un vuelo: en calles estrechas en sombra y bajo arboles densos se equivoca hasta 2 m. Por eso se mide tambien
cuanto mejora al corregirlo con las cotas oficiales, que es lo que hara el terreno del juego en la fase 2.
"""
from __future__ import annotations

import concurrent.futures as cf
import os
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
import rasterio.features
import shapely
from osgeo import gdal
from scipy.spatial import cKDTree
from shapely.geometry import box

import comun as c

gdal.UseExceptions()
MODELOS = {"mdt": "mdt2023", "mds": "mds2023", "mdt_act": "mdt"}
FRANJA, PASO, LADO = 1000, 0.5, 2000          # filas por lectura; malla de salida en metros y pixeles por hoja
PROCESOS = 6
RADIO = 25.0                                  # metros hasta los que influye una cota oficial al corregir el terreno


def ruta(modelo: str, hoja: str) -> str:
    rel = f"{MODELOS[modelo]}/{hoja}.zip"
    with zipfile.ZipFile(c.AYTO / rel) as z:
        return c.vsi(rel, next(n for n in z.namelist() if n.lower().endswith((".tif", ".tiff"))))


def revisa(tarea: tuple[str, str]) -> dict:
    """Lee una hoja entera donde toca el ambito, cuenta los pixeles sin dato y saca la media de 50 cm."""
    modelo, hoja = tarea
    gdal.SetCacheMax(512 << 20)
    ds = gdal.Open(ruta(modelo, hoja))
    b = ds.GetRasterBand(1)
    nodata, (gx, px, _, gy, _, _) = b.GetNoDataValue(), ds.GetGeoTransform()
    ancho, alto = ds.RasterXSize, ds.RasterYSize
    util = shapely.intersection(c.ambito(), c.caja_hoja(hoja))
    dentro = sin_dato = 0
    minimo, maximo = np.inf, -np.inf
    for f in range(0, alto, FRANJA):
        filas = min(FRANJA, alto - f)
        trozo = shapely.intersection(util, box(gx, gy - (f + filas) * px, gx + ancho * px, gy - f * px))
        if trozo.is_empty or trozo.area == 0:
            continue
        x0, _, x1, _ = trozo.bounds
        k0, k1 = max(0, int((x0 - gx) / px)), min(ancho, int((x1 - gx) / px) + 1)
        a = b.ReadAsArray(k0, f, k1 - k0, filas)
        m = rasterio.features.geometry_mask([trozo], a.shape, rasterio.transform.from_origin(gx + k0 * px, gy - f * px, px, px), invert=True)
        v = a[m]
        bien = np.isfinite(v) & (v != nodata)
        dentro += v.size
        sin_dato += int((~bien).sum())
        if bien.any():
            minimo, maximo = min(minimo, float(v[bien].min())), max(maximo, float(v[bien].max()))
    media = gdal.Warp("", ds, format="MEM", outputBounds=c.caja_hoja(hoja).bounds, xRes=PASO, yRes=PASO, resampleAlg="average",
                      dstNodata=float("nan"), outputType=gdal.GDT_Float32).ReadAsArray()
    return {"modelo": modelo, "hoja": hoja, "m2": dentro * px * px, "sin_dato_m2": sin_dato * px * px, "min": round(minimo, 2),
            "max": round(maximo, 2), "media": media}


def guarda_50cm(modelo: str, hojas: list[dict]) -> tuple[np.ndarray, float, float]:
    e = [int(h["hoja"].split("-")[0]) for h in hojas]
    n = [int(h["hoja"].split("-")[1]) for h in hojas]
    e0, n1 = min(e), max(n)
    z = np.full(((n1 - min(n) + 1) * LADO, (max(e) - e0 + 1) * LADO), np.nan, np.float32)
    for h, he, hn in zip(hojas, e, n):
        z[(n1 - hn) * LADO:(n1 - hn + 1) * LADO, (he - e0) * LADO:(he - e0 + 1) * LADO] = h["media"]
    with rasterio.open(c.PROCESADOS / f"{modelo}_50cm.tif", "w", driver="GTiff", width=z.shape[1], height=z.shape[0], count=1,
                       dtype="float32", nodata=np.nan, crs=c.EPSG, transform=rasterio.transform.from_origin(e0 * 1000, n1 * 1000, PASO, PASO),
                       tiled=True, compress="DEFLATE", predictor=3, num_threads="ALL_CPUS") as sal:
        sal.write(z, 1)
    # las hojas pueden venir corridas hasta 5 cm entre si: menos de un pixel
    gdal.BuildVRT(str(c.PROCESADOS / f"{modelo}.vrt"), [ruta(modelo, h["hoja"]) for h in hojas], resolution="user", xRes=0.1, yRes=0.1).FlushCache()
    return z, e0 * 1000.0, n1 * 1000.0


def saltos(z: np.ndarray) -> dict:
    """Escalon entre las dos filas (o columnas) que se tocan en cada costura, frente al escalon normal un metro al lado."""
    junta, normal = [], []
    for a in (z, z.T):
        for i in range(LADO, a.shape[0], LADO):
            junta.append(np.abs(a[i] - a[i - 1]))
            normal.append(np.abs(a[i - 2] - a[i - 3]))
    r = {}
    for nombre, v in (("costura", np.concatenate(junta)), ("a_un_metro", np.concatenate(normal))):
        v = v[~np.isnan(v)]
        r[nombre] = {"p99_cm": round(float(np.percentile(v, 99)) * 100, 1), "max_m": round(float(v.max()), 2)}
    return r


def cotas_oficiales() -> dict[str, np.ndarray]:
    """Cotas medidas de la cartografia 1:1000. Los puntos de campo son levantamientos topograficos de zonas concretas."""
    r = {}
    for nombre, capa in (("puntos_acotados", "04_punto_acotado_pt"), ("puntos_de_campo", "04_punto_campo_pt"), ("bordillos", "03_bordillo_l"), ("curvas_de_nivel", "04_curva_nivel_l")):
        g = shapely.get_parts(gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer=capa).geometry.values)
        if capa.endswith("_l"):           # un punto cada 5 m
            g = np.concatenate([shapely.line_interpolate_point(x, np.linspace(0, x.length, max(2, int(x.length // 5)))) for x in g])
        p = shapely.get_coordinates(g, include_z=True)
        r[nombre] = p[p[:, 2] > 500]        # cota 0 = sin medir
    return r


def error(z: np.ndarray, e0: float, n1: float, p: np.ndarray) -> np.ndarray:
    return z[np.floor((n1 - p[:, 1]) / PASO).astype(int), np.floor((p[:, 0] - e0) / PASO).astype(int)] - p[:, 2]


def resume(d: np.ndarray) -> dict:
    d = d[np.isfinite(d)]
    a = np.abs(d)
    return {"puntos": int(d.size), "mediana_m": round(float(np.median(d)), 3), "p95_abs_m": round(float(np.percentile(a, 95)), 2),
            "a_menos_de_25cm_pct": round(float((a < .25).mean() * 100), 1), "a_mas_de_1m_pct": round(float((a > 1).mean() * 100), 1)}


def correccion(z: np.ndarray, e0: float, n1: float, cotas: dict[str, np.ndarray]) -> dict:
    """Validacion cruzada: corrige con el 90 % de las cotas y mide en el otro 10 %, apartado por bloques de 10 m."""
    p = np.concatenate([cotas[k] for k in ("puntos_acotados", "puntos_de_campo", "bordillos")])
    d = error(z, e0, n1, p)
    p, d = p[np.isfinite(d)], d[np.isfinite(d)]
    bloque = np.floor(p[:, 0] / 10).astype(int) * 1_000_003 + np.floor(p[:, 1] / 10).astype(int)
    unicos = np.unique(bloque)
    prueba = np.isin(bloque, np.random.default_rng(1).choice(unicos, len(unicos) // 10, replace=False))
    dist, i = cKDTree(p[~prueba, :2]).query(p[prueba, :2], 12, distance_upper_bound=RADIO)
    peso = np.where(np.isfinite(dist), np.maximum(0, 1 - dist / RADIO) ** 2 / (dist + .5) ** 2, 0)
    vecino = np.append(d[~prueba], 0)[i]
    return {"sin_corregir": resume(d[prueba]), "corregido": resume(d[prueba] - (peso * vecino).sum(1) / (peso.sum(1) + .02))}


def main() -> int:
    t = time.monotonic()
    tareas = [(m, h) for h in c.hojas() for m in MODELOS]
    with cf.ProcessPoolExecutor(min(PROCESOS, os.cpu_count() or 1)) as grupo:
        hechas = list(grupo.map(revisa, tareas))
    termino = gpd.read_file(c.vsi("limites/Termino_municipal.zip")).to_crs(c.EPSG).union_all()
    cotas = cotas_oficiales()
    r = {"ambito_km2": round(c.ambito().area / 1e6, 3), "ambito_fuera_de_madrid_m2": round(c.ambito().difference(termino).area, 1),
         "altitud_del_origen": c.origen()[2]}
    for modelo in MODELOS:
        hs = [h for h in hechas if h["modelo"] == modelo]
        z, e0, n1 = guarda_50cm(modelo, hs)
        r[modelo] = {"hojas": len(hs), "km2": round(sum(h["m2"] for h in hs) / 1e6, 3), "sin_dato_m2": round(sum(h["sin_dato_m2"] for h in hs), 2),
                     "cota_min": min(h["min"] for h in hs), "cota_max": max(h["max"] for h in hs), "escalones_entre_hojas": saltos(z)}
        if modelo != "mds":
            r[modelo]["frente_a_la_cartografia"] = {k: resume(error(z, e0, n1, p)) for k, p in cotas.items()}
        if modelo == "mdt":
            r[modelo]["corregido_con_cotas"] = correccion(z, e0, n1, cotas)
        r[modelo]["por_hoja"] = {h["hoja"]: {"sin_dato_m2": round(h["sin_dato_m2"], 2), "min": h["min"], "max": h["max"]} for h in hs}
        print(modelo, {k: v for k, v in r[modelo].items() if k != "por_hoja"}, flush=True)
    c.guarda_resultado("rasters", r)
    print(f"ambito {r['ambito_km2']} km2, fuera del termino municipal {r['ambito_fuera_de_madrid_m2']} m2; {time.monotonic() - t:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
