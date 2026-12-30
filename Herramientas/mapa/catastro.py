"""Saca del Catastro INSPIRE los edificios del ambito: huella, ano, uso, viviendas y plantas de cada parte.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/catastro.py

Entrada: Datos/brutos/catastro/A.ES.SDGC.BU.28900.zip. Son 2,7 GB de GML; se leen por trozos sin extraerlos.
Salida:  Datos/procesados/catastro.gpkg (edificios, partes, otras).
Los datos originales del Catastro no se pueden redistribuir: el GeoPackage no sale de este PC.
"""
from __future__ import annotations

import concurrent.futures as cf
import re
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import shapely

import comun as c

ZIP = c.BRUTOS / "catastro" / "A.ES.SDGC.BU.28900.zip"
PREFIJO = "A.ES.SDGC.BU.28900."
CAPAS = {"edificios": "building.gml", "partes": "buildingpart.gml", "otras": "otherconstruction.gml"}
FIN = b"</gml:featureMember>"
HOLGURA = 500.0          # una finca grande puede empezar fuera de la envolvente y entrar en ella

PATCH = re.compile(rb"<gml:Polygon(?:Patch)?(?:\s[^>]*)?>(.*?)</gml:Polygon(?:Patch)?>", re.S)   # las piscinas usan Polygon
ANILLO = re.compile(rb"<gml:posList[^>]*>([^<]*)</gml:posList>")


def _campo(nombre: bytes, trozo: bytes) -> str | None:
    m = re.search(rb"<[\w-]+:" + nombre + rb"(?:\s[^>]*)?>([^<]*)<", trozo)
    texto = m.group(1).decode("latin-1").strip() if m else ""
    return texto or None


def _entero(nombre: bytes, trozo: bytes) -> int | None:
    v = _campo(nombre, trozo)
    return int(v) if v and re.fullmatch(r"-?\d+", v) else None


def _anio(nombre: bytes, trozo: bytes) -> int | None:
    m = re.search(rb"<bu-core2d:" + nombre + rb">(\d{4})-", trozo)
    return int(m.group(1)) if m else None


def _geometria(trozo: bytes):
    """Un poligono por PolygonPatch. El primer anillo es el exterior y los demas, los patios."""
    partes = []
    for m in PATCH.finditer(trozo):
        anillos = [np.array(a.split(), dtype=float).reshape(-1, 2) for a in ANILLO.findall(m.group(1))]
        if anillos and len(anillos[0]) >= 4:
            partes.append(shapely.Polygon(anillos[0], [a for a in anillos[1:] if len(a) >= 4]))
    if not partes:
        return None
    g = shapely.make_valid(shapely.MultiPolygon(partes) if len(partes) > 1 else partes[0])
    return c._solo_dimension(g, 2)


def _elementos(gml: str):
    """Devuelve cada elemento cuyo primer vertice cae cerca del ambito, sin cargar el fichero entero."""
    x0, y0, x1, y1 = c.ambito().buffer(HOLGURA).bounds
    with zipfile.ZipFile(ZIP) as z, z.open(gml) as f:
        resto = b""
        while bloque := f.read(1 << 24):
            *trozos, resto = (resto + bloque).split(FIN)
            for t in trozos:
                i = t.find(b"<gml:posList")
                i = t.find(b">", i) + 1 if i >= 0 else 0
                if i:
                    x, y = t[i:i + 80].split(maxsplit=2)[:2]
                    if x0 <= float(x) <= x1 and y0 <= float(y) <= y1:
                        yield t


def lee(capa: str) -> tuple[str, gpd.GeoDataFrame, float]:
    t0 = time.monotonic()
    filas, geoms = [], []
    shapely.prepare(c.ambito())
    for t in _elementos(PREFIJO + CAPAS[capa]):
        g = _geometria(t)
        if g is None or g.is_empty or not shapely.intersects(c.ambito(), g):
            continue
        ref = _campo(b"localId", t)
        if capa == "edificios":
            fila = {"ref": ref, "anio_desde": _anio(b"beginning", t), "anio_hasta": _anio(b"end", t),
                    "uso": _campo(b"currentUse", t), "estado": _campo(b"conditionOfConstruction", t),
                    "viviendas": _entero(b"numberOfDwellings", t), "inmuebles": _entero(b"numberOfBuildingUnits", t),
                    "m2_construidos": _entero(b"value", t)}
        elif capa == "partes":
            fila = {"ref": ref.split("_part")[0], "parte": ref, "plantas": _entero(b"numberOfFloorsAboveGround", t),
                    "sotanos": _entero(b"numberOfFloorsBelowGround", t)}
        else:
            fila = {"ref": ref, "tipo": _campo(b"constructionNature", t)}
        filas.append(fila)
        geoms.append(g)
    g = gpd.GeoDataFrame(filas, geometry=geoms, crs=c.EPSG)
    for col in g.columns.drop("geometry"):
        if col not in ("ref", "parte", "uso", "estado", "tipo"):
            g[col] = g[col].astype("Int64")
    return capa, c.marca_zona(g, por_punto=True), time.monotonic() - t0


def main() -> int:
    c.empieza_gpkg("catastro.gpkg")
    with cf.ProcessPoolExecutor(len(CAPAS)) as grupo:
        leidas = {capa: (g, s) for capa, g, s in grupo.map(lee, CAPAS)}
    r = {}
    for capa, (g, s) in leidas.items():
        c.guarda(g, "catastro.gpkg", capa)
        r[capa] = {"total": len(g)} | {z: int((g["zona"] == z).sum()) for z in ("nucleo", "margen")}
        r[capa]["refs_repetidas"] = int(g["parte" if capa == "partes" else "ref"].duplicated().sum())
        print(f"{capa:10} {s:5.1f} s   {r[capa]}", flush=True)
    e, p = leidas["edificios"][0], leidas["partes"][0]
    n = e[e["zona"] == "nucleo"]
    r["usos_nucleo"] = n["uso"].fillna("sin dato").value_counts().to_dict()
    r["sin_anio_nucleo"] = int(n["anio_desde"].isna().sum())
    r["decadas_nucleo"] = {str(int(k)): int(v) for k, v in (n["anio_desde"].dropna() // 10 * 10).value_counts().sort_index().items()}
    r["plantas_nucleo"] = {str(int(k)): int(v) for k, v in p.loc[p["zona"] == "nucleo", "plantas"].dropna().value_counts().sort_index().items()}
    r["edificios_sin_partes"] = int((~e["ref"].isin(p["ref"])).sum())
    c.guarda_resultado("recorte_catastro", r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
