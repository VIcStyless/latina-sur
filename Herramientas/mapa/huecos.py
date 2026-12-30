"""Busca lo que falta o no encaja en los datos ya recortados, y dice donde esta.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/huecos.py

  cartografia   zonas de mas de 1 ha sin un solo elemento dibujado
  costuras      metros de junta entre hojas del MDT 2023 con un escalon de mas de 30 cm
  terrenos      calles donde el terreno actualizado difiere mas de 50 cm del de 2023, y cual acierta segun las cotas oficiales
  ortofotos     desplazamiento entre la ortofoto PNOA y la municipal, celda a celda

Salida: Datos/procesados/huecos.gpkg y resultados/huecos.json
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pyogrio
import rasterio
import rasterio.features
import shapely
from rasterio.windows import from_bounds
from scipy import ndimage
from shapely.geometry import LineString, shape

import comun as c

MALLA = 5.0                    # metros por pixel al buscar vacios en la cartografia
VACIO_HA = 1.0
ESCALON, DIFERENCIA = 0.30, 0.50
PNOA, MUNICIPAL = (c.BRUTOS / "ortofoto" / f for f in ("pnoa_2023_25cm.tif", "madrid_2023_25cm.tif"))


def _capa(nombre: str) -> np.ndarray:
    g = pyogrio.read_dataframe(c.PROCESADOS / "cartografia.gpkg", layer=nombre, columns=[]).geometry.values
    return shapely.force_2d(g[~shapely.is_empty(g)])


def cartografia() -> tuple[dict, gpd.GeoDataFrame]:
    x0, y0, x1, y1 = c.ambito().bounds
    alto, ancho = int(np.ceil((y1 - y0) / MALLA)), int(np.ceil((x1 - x0) / MALLA))
    tr = rasterio.transform.from_origin(x0, y1, MALLA, MALLA)
    # las curvas de nivel y los puntos del terreno no cuentan: dicen como es el suelo, no que hay en el
    capas = [n for n, _ in pyogrio.list_layers(c.PROCESADOS / "cartografia.gpkg") if not n.startswith("04_")]
    with cf.ThreadPoolExecutor(8) as grupo:
        geoms = np.concatenate([g for g in grupo.map(_capa, capas) if len(g)])
    hay = rasterio.features.rasterize(((g, 1) for g in geoms), (alto, ancho), transform=tr, all_touched=True, dtype="uint8")
    dentro = rasterio.features.geometry_mask([c.ambito()], (alto, ancho), tr, invert=True)
    # un claro cuenta si cabe en el un circulo de 25 m de radio: asi no salen los pasillos entre edificios
    lejos = ndimage.distance_transform_edt(np.pad(hay == 0, 1))[1:-1, 1:-1] * MALLA
    etiquetas, n = ndimage.label((hay == 0) & dentro)
    filas = []
    for i, corte in enumerate(ndimage.find_objects(etiquetas), 1):
        m = etiquetas[corte] == i
        ha = m.sum() * MALLA ** 2 / 1e4
        if ha >= VACIO_HA and lejos[corte][m].max() >= 25:
            g = shapely.union_all([shape(s) for s, v in rasterio.features.shapes(m.astype("uint8"), m, transform=tr * rasterio.Affine.translation(corte[1].start, corte[0].start)) if v])
            p = shapely.point_on_surface(g)
            filas.append({"que": "cartografía sin elementos", "ha": round(float(ha), 2), "radio_libre_m": round(float(lejos[corte][m].max())), "e": round(p.x), "n": round(p.y), "geometry": g})
    g = gpd.GeoDataFrame(filas, columns=["que", "ha", "radio_libre_m", "e", "n", "geometry"], crs=c.EPSG).sort_values("ha", ascending=False, ignore_index=True)
    g = c.marca_zona(g, por_punto=True)
    celdas = c.celdas()
    arbol = shapely.STRtree(geoms)
    llenas = np.unique(arbol.query(celdas.geometry.values, predicate="intersects")[0])
    return {"capas": len(capas), "elementos": len(geoms), "celdas_sin_nada": sorted(set(celdas["celda"]) - set(celdas["celda"].iloc[llenas])),
            "vacios_de_mas_de_1_ha": g.drop(columns=["geometry", "que"]).to_dict("records"), "ha_vacias": round(float(g["ha"].sum()), 1)}, g


def _abre(nombre: str) -> tuple[np.ndarray, rasterio.Affine]:
    with rasterio.open(c.PROCESADOS / f"{nombre}_50cm.tif") as d:
        return d.read(1), d.transform


def costuras(z: np.ndarray, tr) -> tuple[dict, gpd.GeoDataFrame]:
    """Escalon de cada junta menos la pendiente natural que hay a cada lado."""
    lado, filas = int(c.LADO_HOJA / tr.a), []
    for eje, a in (("horizontal", z), ("vertical", z.T)):
        for i in range(lado, a.shape[0], lado):
            pendiente = (a[i - 1] - a[i - 3] + a[i + 2] - a[i]) / 4             # subida media por pixel a los dos lados
            exceso = np.abs(a[i] - a[i - 1] - pendiente)
            malos = np.flatnonzero(exceso > ESCALON)
            for grupo in np.split(malos, np.flatnonzero(np.diff(malos) > 4) + 1) if len(malos) else []:
                k = np.array([grupo[0], grupo[-1] + 1]) * tr.a
                linea = LineString([(tr.c + k[0], tr.f - i * tr.a), (tr.c + k[1], tr.f - i * tr.a)] if eje == "horizontal" else [(tr.c + i * tr.a, tr.f - k[0]), (tr.c + i * tr.a, tr.f - k[1])])
                if shapely.intersects(linea, c.ambito()):
                    filas.append({"que": "escalón entre hojas", "metros": len(grupo) * tr.a, "escalon_max_m": round(float(exceso[grupo].max()), 2), "geometry": linea})
    g = c.marca_zona(gpd.GeoDataFrame(filas, columns=["que", "metros", "escalon_max_m", "geometry"], crs=c.EPSG))
    nuc = g[g["zona"] == "nucleo"]
    total = sum(shapely.length(shapely.intersection(c.nucleo(), shapely.boundary(c.caja_hoja(h)))) for h in c.hojas()) / 2
    peores = nuc.sort_values("metros", ascending=False).head(8)
    return {"m_de_junta_nucleo": round(total), "m_con_escalon_nucleo": round(float(nuc["metros"].sum())), "tramos_nucleo": len(nuc),
            "tramos_de_mas_de_5_m_nucleo": int((nuc["metros"] > 5).sum()), "escalon_max_nucleo_m": float(nuc["escalon_max_m"].max()) if len(nuc) else 0.0,
            "peores": [{"e": round(f.geometry.centroid.x), "n": round(f.geometry.centroid.y), "m": f.metros, "max_m": f.escalon_max_m} for f in peores.itertuples()]}, g


def terrenos(z: np.ndarray, act: np.ndarray, tr) -> tuple[dict, gpd.GeoDataFrame]:
    viales = gpd.read_file(c.PROCESADOS / "callejero.gpkg", layer="viales")
    calle = rasterio.features.geometry_mask(viales.geometry, z.shape, tr, invert=True) & rasterio.features.geometry_mask([c.ambito()], z.shape, tr, invert=True)
    d = act - z
    mal = ndimage.binary_opening(calle & (np.abs(d) > DIFERENCIA), iterations=2)       # fuera el ruido de los bordes
    etiquetas, n = ndimage.label(mal, structure=np.ones((3, 3)))
    cotas = np.concatenate([shapely.get_coordinates(pyogrio.read_dataframe(c.PROCESADOS / "cartografia.gpkg", layer=k, columns=[]).geometry.values, include_z=True)
                            for k in ("04_punto_acotado_pt", "04_punto_campo_pt")])
    cotas = cotas[cotas[:, 2] > 500]
    arbol = shapely.STRtree(shapely.points(cotas[:, :2]))
    en = lambda m, p: float(np.nanmedian(np.abs(m[((tr.f - p[:, 1]) / tr.a).astype(int), ((p[:, 0] - tr.c) / tr.a).astype(int)] - p[:, 2])))
    filas = []
    for i, corte in enumerate(ndimage.find_objects(etiquetas), 1):
        m = etiquetas[corte] == i
        m2 = m.sum() * tr.a ** 2
        if m2 < 100:
            continue
        g = shapely.union_all([shape(s) for s, v in rasterio.features.shapes(m.astype("uint8"), m, transform=tr * rasterio.Affine.translation(corte[1].start, corte[0].start)) if v])
        p = shapely.point_on_surface(g)
        k = shapely.STRtree(viales.geometry.values).nearest(p)
        q = cotas[arbol.query(shapely.buffer(g, 1.0), predicate="contains")]
        filas.append({"que": "calle distinta en el terreno actualizado", "cotas": len(q), "error_2023_m": round(en(z, q), 2) if len(q) else None,
                      "error_actualizado_m": round(en(act, q), 2) if len(q) else None, "m2": round(float(m2)), "dif_mediana_m": round(float(np.median(d[corte][m])), 2),
                      "calle": viales["nombre"].iat[int(k)], "e": round(p.x), "n": round(p.y), "geometry": g})
    g = c.marca_zona(gpd.GeoDataFrame(filas, columns=["que", "cotas", "error_2023_m", "error_actualizado_m", "m2", "dif_mediana_m", "calle", "e", "n", "geometry"], crs=c.EPSG), por_punto=True)
    nuc = g[g["zona"] == "nucleo"].sort_values("m2", ascending=False)
    con = nuc[nuc["cotas"] >= 3]
    return {"m2_de_calle": round(float(calle.sum() * tr.a ** 2)), "m2_con_mas_de_50_cm": round(float((calle & (np.abs(d) > DIFERENCIA)).sum() * tr.a ** 2)),
            "zonas_de_mas_de_100_m2": len(g), "nucleo": len(nuc), "nucleo_con_cotas": len(con), "acierta_2023": int((con["error_2023_m"] < con["error_actualizado_m"]).sum()),
            "acierta_actualizado": int((con["error_2023_m"] >= con["error_actualizado_m"]).sum()), "mayores_nucleo": nuc.drop(columns=["geometry", "que", "zona"]).head(12).to_dict("records")}, g


def _desfase(caja) -> tuple[float, float, float]:
    """Correlacion de fase sobre el relieve de la imagen: desplazamiento (este, norte) en metros y nitidez del pico."""
    im = []
    for f in (MUNICIPAL, PNOA):
        with rasterio.open(f) as d:
            a = d.read((1, 2, 3), window=from_bounds(*caja, d.transform), out_shape=(3, 1024, 1024), boundless=True, fill_value=0).mean(axis=0)
        gy, gx = np.gradient(ndimage.gaussian_filter(a, 1.0))
        v = np.hypot(gx, gy)
        im.append(np.fft.rfft2((v - v.mean()) * np.outer(np.hanning(1024), np.hanning(1024))))
    r = im[1] * np.conj(im[0])
    corr = np.fft.fftshift(np.fft.irfft2(r / np.maximum(np.abs(r), 1e-9)))
    k = 40                                                      # hasta 10 m de desfase
    v = ndimage.gaussian_filter(corr, 1.0)[512 - k:512 + k + 1, 512 - k:512 + k + 1]
    i, j = np.unravel_index(v.argmax(), v.shape)
    if not (0 < i < 2 * k and 0 < j < 2 * k):
        return np.nan, np.nan, 0.0
    sub = lambda a, b, q: 0.5 * (a - q) / (a - 2 * b + q)       # vertice de la parabola por tres puntos
    di, dj = i - k + sub(v[i - 1, j], v[i, j], v[i + 1, j]), j - k + sub(v[i, j - 1], v[i, j], v[i, j + 1])
    return dj * 0.25, -di * 0.25, float((v[i, j] - v.mean()) / v.std())


def ortofotos() -> tuple[dict, gpd.GeoDataFrame]:
    celdas = c.celdas()
    celdas = celdas[shapely.area(shapely.intersection(celdas.geometry.values, c.ambito())) > 0.9 * c.LADO_CELDA ** 2].reset_index(drop=True)
    with cf.ThreadPoolExecutor(6) as grupo:
        d = np.array(list(grupo.map(_desfase, [g.bounds for g in celdas.geometry])))
    celdas["dif_este_m"], celdas["dif_norte_m"], celdas["nitidez"] = d.T
    bien = celdas[celdas["nitidez"] > 8]
    modulo = np.hypot(bien["dif_este_m"], bien["dif_norte_m"])
    return {"celdas": len(celdas), "celdas_fiables": len(bien), "este_mediana_m": round(float(bien["dif_este_m"].median()), 2), "norte_mediana_m": round(float(bien["dif_norte_m"].median()), 2),
            "desfase_mediano_m": round(float(modulo.median()), 2), "desfase_p95_m": round(float(np.percentile(modulo, 95)), 2), "desfase_max_m": round(float(modulo.max()), 2)}, celdas


def main() -> int:
    t = time.monotonic()
    z, tr = _abre("mdt")
    act, _ = _abre("mdt_act")
    c.empieza_gpkg("huecos.gpkg")
    r = {}
    with cf.ThreadPoolExecutor(4) as grupo:
        tareas = {"cartografia": grupo.submit(cartografia), "costuras": grupo.submit(costuras, z, tr), "terrenos": grupo.submit(terrenos, z, act, tr), "ortofotos": grupo.submit(ortofotos)}
        for nombre, f in tareas.items():
            r[nombre], g = f.result()
            c.guarda(g, "huecos.gpkg", nombre)
            print(nombre, r[nombre], flush=True)
    c.guarda_resultado("huecos", r)
    print(f"{time.monotonic() - t:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
