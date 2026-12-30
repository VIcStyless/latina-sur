"""Lo que comparten los scripts del mapa: rutas, origen local, ambito, hojas, celdas y lectura de los brutos.

Los scripts se lanzan con "python -I", que no pone su carpeta en sys.path: cada uno la anade antes de importar esto.
"""
from __future__ import annotations

import functools
import json
import re
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

PROYECTO = Path(__file__).resolve().parents[2]
BRUTOS = PROYECTO / "Datos" / "brutos"
AYTO = BRUTOS / "ayuntamiento"
PROCESADOS = PROYECTO / "Datos" / "procesados"
RESULTADOS = PROCESADOS / "resultados"           # un JSON por script; de ahi sale INFORME_DATOS.md
EPSG = 25830
MARGEN = 300.0                                   # metros alrededor de los barrios
BARRIOS = {104: "Aluche", 107: "Las Águilas"}    # COD_DISBAR del limite oficial
LADO_HOJA = 1000                                 # cuadricula de descarga del Ayuntamiento
LADO_CELDA = 256                                 # celdas de trabajo del juego

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# --- Coordenadas ---------------------------------------------------------------------------------------------

@functools.cache
def origen() -> tuple[float, float, float]:
    """Origen local (E, N, altitud) en metros. Vive en Config/DefaultGame.ini, que es de donde lo lee el juego."""
    texto = (PROYECTO / "Config" / "DefaultGame.ini").read_text(encoding="utf-8")
    seccion = re.search(r"^\[/Script/LatinaSur\.LatinaSurAjustes\]\s*$(.*?)(?=^\[|\Z)", texto, re.M | re.S).group(1)
    return tuple(float(re.search(rf"^{c}=(.+)$", seccion, re.M).group(1))
                 for c in ("OrigenEste", "OrigenNorte", "OrigenAltitud"))


def a_unreal(e, n, h):
    """EPSG:25830 en metros -> centimetros de Unreal. El norte es -Y."""
    e0, n0, h0 = origen()
    return (np.asarray(e) - e0) * 100.0, -(np.asarray(n) - n0) * 100.0, (np.asarray(h) - h0) * 100.0


def a_utm(x, y, z):
    e0, n0, h0 = origen()
    return np.asarray(x) / 100.0 + e0, n0 - np.asarray(y) / 100.0, np.asarray(z) / 100.0 + h0


# --- Ambito --------------------------------------------------------------------------------------------------

@functools.cache
def barrios() -> gpd.GeoDataFrame:
    g = gpd.read_file(vsi("limites/Barrios.zip")).to_crs(EPSG)
    g["codigo"] = g["COD_DISBAR"].astype(int)
    g = g[g["codigo"].isin(BARRIOS)]
    if set(g["codigo"]) != set(BARRIOS):
        raise SystemExit("Barrios.zip no trae los dos barrios")
    g["nombre"] = g["codigo"].map(BARRIOS)
    return g[["codigo", "nombre", "geometry"]].sort_values("codigo", ignore_index=True)


@functools.cache
def nucleo() -> BaseGeometry:
    return barrios().union_all()


# Las dos pistas del aerodromo de Cuatro Vientos y sus calles de rodaje, para poder volar. No es un limite oficial: es hasta donde se hace el mapa.
AERODROMO = box(432470, 4469010, 434420, 4469700)


@functools.cache
def ambito() -> BaseGeometry:
    return shapely.union_all([nucleo().buffer(MARGEN, quad_segs=30), AERODROMO])


@functools.cache
def hojas() -> tuple[str, ...]:
    """Hojas de 1 km que tocan el ambito, con el nombre del Ayuntamiento: la esquina noroeste en kilometros."""
    x0, y0, x1, y1 = ambito().bounds
    return tuple(f"{e}-{n + 1}" for e in range(int(x0 // LADO_HOJA), int(x1 // LADO_HOJA) + 1)
                 for n in range(int(y0 // LADO_HOJA), int(y1 // LADO_HOJA) + 1)
                 if ambito().intersects(caja_hoja(f"{e}-{n + 1}")))


def caja_hoja(nombre: str) -> BaseGeometry:
    e, n = (int(v) * LADO_HOJA for v in nombre.split("-"))
    return box(e, n - LADO_HOJA, e + LADO_HOJA, n)


@functools.cache
def celdas() -> gpd.GeoDataFrame:
    """Celdas de 256 m alineadas con el origen local. Nombre: E/O y S/N respecto al origen, como los ejes de Unreal."""
    e0, n0, _ = origen()
    x0, y0, x1, y1 = ambito().bounds
    filas = []
    for i in range(int((x0 - e0) // LADO_CELDA), int((x1 - e0) // LADO_CELDA) + 1):
        for j in range(int((n0 - y1) // LADO_CELDA), int((n0 - y0) // LADO_CELDA) + 1):      # j crece hacia el sur
            g = box(e0 + i * LADO_CELDA, n0 - (j + 1) * LADO_CELDA, e0 + (i + 1) * LADO_CELDA, n0 - j * LADO_CELDA)
            if g.intersection(ambito()).area > 0:
                nombre = f"{'E' if i >= 0 else 'O'}{i if i >= 0 else -i:02d}_{'S' if j >= 0 else 'N'}{j if j >= 0 else -j:02d}"
                filas.append({"celda": nombre, "i": i, "j": j, "geometry": g,
                              "zona": "nucleo" if g.intersection(nucleo()).area > 0 else "margen"})
    return gpd.GeoDataFrame(filas, crs=EPSG)


def marca_zona(g: gpd.GeoDataFrame, por_punto: bool = False) -> gpd.GeoDataFrame:
    """Anade 'zona': nucleo (los barrios) o margen. Con por_punto decide un punto interior; si no, basta con tocarlo."""
    prueba = g.representative_point() if por_punto else g.geometry
    shapely.prepare(nucleo())
    g["zona"] = np.where(shapely.intersects(nucleo(), prueba.values), "nucleo", "margen")
    return g


def recorta(g: gpd.GeoDataFrame, corta: bool = True) -> gpd.GeoDataFrame:
    """Deja lo que cae en el ambito. Con corta=False los elementos que lo cruzan se conservan enteros."""
    shapely.prepare(ambito())
    g = g[shapely.intersects(ambito(), g.geometry.values)].copy()
    if not corta or g.empty:
        return g
    fuera = ~shapely.covers(ambito(), g.geometry.values)
    if fuera.any():
        dim = shapely.get_dimensions(g.geometry.values)
        cortadas = shapely.intersection(g.geometry.values[fuera], ambito())
        # al cortar pueden quedar puntos o lineas sueltos: solo interesa la misma dimension que el original
        cortadas = [_solo_dimension(c, d) for c, d in zip(cortadas, dim[fuera])]
        nuevas = g.geometry.values.copy()
        nuevas[fuera] = cortadas
        g = g.set_geometry(gpd.GeoSeries(nuevas, index=g.index, crs=g.crs))
        g = g[~g.geometry.is_empty & g.geometry.notna()].copy()
    return g


def _solo_dimension(g: BaseGeometry, dim: int) -> BaseGeometry:
    if g.geom_type != "GeometryCollection":
        return g if shapely.get_dimensions(g) == dim else shapely.from_wkt("GEOMETRYCOLLECTION EMPTY")
    partes = [p for p in g.geoms if shapely.get_dimensions(p) == dim]
    return shapely.union_all(partes) if partes else shapely.from_wkt("GEOMETRYCOLLECTION EMPTY")


# --- Lectura y escritura -------------------------------------------------------------------------------------

def vsi(zip_rel: str | Path, dentro: str = "") -> str:
    """Ruta de GDAL a un fichero dentro de un ZIP de Datos/brutos/ayuntamiento."""
    return f"/vsizip/{(AYTO / zip_rel).as_posix()}" + (f"/{dentro}" if dentro else "")


def capas_shp(zip_rel: str | Path) -> list[str]:
    with zipfile.ZipFile(AYTO / zip_rel) as z:
        return sorted(n for n in z.namelist() if n.lower().endswith(".shp"))


def lee_shp(zip_rel: str | Path, capa: str = "", columnas: list[str] | None = None) -> gpd.GeoDataFrame:
    """Lee una capa ya filtrada por la envolvente del ambito y en EPSG:25830."""
    caja = gpd.GeoSeries([box(*ambito().bounds)], crs=EPSG)
    g = gpd.read_file(vsi(zip_rel, capa), columns=columnas, bbox=caja, engine="pyogrio")
    return g if g.crs.to_epsg() == EPSG else g.to_crs(EPSG)


def lee_csv(rel: str, x: str, y: str, columnas: dict[str, str] | None = None, **opciones) -> gpd.GeoDataFrame:
    """CSV municipal con coordenadas ETRS89 -> puntos dentro del ambito. columnas: nombre original -> nombre nuestro."""
    ruta = AYTO / rel
    try:
        ruta.read_text(encoding="utf-8")
        codigo = "utf-8-sig"
    except UnicodeDecodeError:
        codigo = "cp1252"
    d = pd.read_csv(ruta, sep=";", encoding=codigo, dtype=str, **opciones)
    d.columns = [c.strip().strip('"') for c in d.columns]
    coord = [pd.to_numeric(d[c].str.strip().str.replace(",", ".", regex=False), errors="coerce") for c in (x, y)]
    d = d[list(columnas)].rename(columns=columnas) if columnas else d
    g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(*coord), crs=EPSG)
    return recorta(g[coord[0].notna() & coord[1].notna()])


def guarda(g: gpd.GeoDataFrame, fichero: str, capa: str) -> int:
    ruta = PROCESADOS / fichero
    ruta.parent.mkdir(parents=True, exist_ok=True)
    g.to_file(ruta, layer=capa, driver="GPKG", engine="pyogrio")
    return len(g)


def empieza_gpkg(fichero: str) -> None:
    """Borra el GeoPackage que este script vuelve a generar entero."""
    for sufijo in ("", "-wal", "-shm"):
        (PROCESADOS / (fichero + sufijo)).unlink(missing_ok=True)


def guarda_resultado(nombre: str, datos: dict) -> None:
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    (RESULTADOS / f"{nombre}.json").write_text(
        json.dumps(sin_nan(datos), ensure_ascii=False, indent=1, default=_a_json, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def sin_nan(v):
    """NaN no existe en JSON: se guarda como null."""
    if isinstance(v, dict):
        return {k: sin_nan(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [sin_nan(x) for x in v]
    return None if isinstance(v, (float, np.floating)) and not np.isfinite(v) else v


def lee_resultado(nombre: str) -> dict:
    return json.loads((RESULTADOS / f"{nombre}.json").read_text(encoding="utf-8"))


def _a_json(v):
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, (np.ndarray, tuple, set)):
        return list(v)
    raise TypeError(f"no se como guardar {type(v)}")
