"""Recorta OpenStreetMap al ambito: viario con carriles y sentidos, cruces, semaforos, paradas y vias de tren.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/osm.py

Entrada: Datos/brutos/osm/madrid-latest.osm.pbf (Geofabrik)
Salida:  Datos/procesados/osm/osm.gpkg (viario, ferrocarril, nodos, areas)

(c) Colaboradores de OpenStreetMap, ODbL 1.0. Todo lo que sale de aqui se guarda en la carpeta osm/, sin
mezclarlo con los datos municipales: lo que se una con ellos queda como tabla de correspondencia en esa carpeta.
Los giros prohibidos son relaciones y GDAL pierde el papel de cada miembro: haran falta aparte para el trafico.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import pandas as pd
import shapely
from osgeo import gdal

import comun as c

gdal.UseExceptions()
PBF = c.BRUTOS / "osm" / "madrid-latest.osm.pbf"

ESCALERA = "level|step_count|handrail|incline|conveying"
VIARIO = ("highway|name|ref|oneway|lanes|lanes:forward|lanes:backward|lanes:psv|turn:lanes|turn:lanes:forward|turn:lanes:backward|"
          "maxspeed|junction|bridge|tunnel|layer|covered|surface|width|sidewalk|sidewalk:left|sidewalk:right|sidewalk:both|"
          "parking:left|parking:right|parking:both|parking:left:orientation|parking:right:orientation|parking:both:orientation|"
          "parking:lane:left|parking:lane:right|parking:lane:both|cycleway|cycleway:left|cycleway:right|busway|bus|psv|access|"
          "service|foot|bicycle|segregated|lit|footway|crossing|" + ESCALERA).split("|")
FERRO = "railway|name|ref|operator|network|usage|service|gauge|electrified|voltage|frequency|tracks|bridge|tunnel|layer|maxspeed|proposed|construction".split("|")
NODOS = ("highway|railway|public_transport|amenity|entrance|barrier|crossing|crossing:markings|crossing:island|crossing:signals|button_operated|"
         "tactile_paving|kerb|traffic_signals|traffic_signals:direction|direction|name|ref|local_ref|route_ref|operator|network|shelter|bench|"
         "bus|subway|train|wheelchair|level|layer").split("|")
AREAS = ("leisure|landuse|natural|water|amenity|shop|building|public_transport|railway|man_made|highway|area:highway|name|operator|"
         "surface|sport|building:levels|start_date|addr:street|addr:housenumber|level|layer|covered").split("|")


def _etiquetas(g: gpd.GeoDataFrame, claves: list[str]) -> gpd.GeoDataFrame:
    """Pasa a columnas las etiquetas pedidas, vengan como campo propio de GDAL o dentro de other_tags."""
    otras = [t if isinstance(t, dict) else json.loads(t) if isinstance(t, str) and t else {} for t in g["other_tags"]]
    d = {"osm_id": g["osm_id"].values}
    for k in claves:
        propio = g[k].tolist() if k in g.columns else [None] * len(g)
        d[k.replace(":", "_")] = [a if isinstance(a, str) and a else o.get(k) for a, o in zip(propio, otras)]
    r = gpd.GeoDataFrame(d, geometry=g.geometry.values, crs=g.crs)
    return r.drop(columns=[x for x in r.columns[1:-1] if r[x].isna().all()])


def main() -> int:
    t = time.monotonic()
    caja = gpd.GeoSeries([c.ambito().buffer(50)], crs=c.EPSG).to_crs(4326).total_bounds
    # se convierte todo de una pasada: el controlador OSM no deja leer las capas por separado sin releer el fichero
    ds = gdal.OpenEx(str(PBF), gdal.OF_VECTOR, open_options=["TAGS_FORMAT=JSON"])
    gdal.VectorTranslate("/vsimem/osm.gpkg", ds, format="GPKG", spatFilter=list(map(float, caja)),
                         layers=["points", "lines", "multipolygons"], skipFailures=False)
    del ds
    crudo = c.PROCESADOS / "osm" / "crudo.gpkg"
    crudo.parent.mkdir(parents=True, exist_ok=True)
    f = gdal.VSIFOpenL("/vsimem/osm.gpkg", "rb")
    tamano = gdal.VSIStatL("/vsimem/osm.gpkg").size
    crudo.write_bytes(gdal.VSIFReadL(1, tamano, f))
    gdal.VSIFCloseL(f)
    gdal.Unlink("/vsimem/osm.gpkg")
    leidas = {k: gpd.read_file(crudo, layer=k, on_invalid="fix").to_crs(c.EPSG) for k in ("points", "lines", "multipolygons")}
    crudo.unlink()

    c.empieza_gpkg("osm/osm.gpkg")
    r = {"fecha_fichero": time.strftime("%Y-%m-%d", time.localtime(PBF.stat().st_mtime))}

    def pon(nombre, g, corta):
        g = c.marca_zona(c.recorta(g, corta=corta))
        c.guarda(g, "osm/osm.gpkg", nombre)
        r[nombre] = {"total": len(g)} | {z: int((g["zona"] == z).sum()) for z in ("nucleo", "margen")}
        return g

    lineas = leidas["lines"]
    viario = pon("viario", _etiquetas(lineas[lineas["highway"].notna()], VIARIO), corta=False)
    ferro = _etiquetas(lineas, FERRO)
    ferro = pon("ferrocarril", ferro[ferro["railway"].notna()], corta=False)
    puntos = _etiquetas(leidas["points"], NODOS)
    utiles = puntos[[x for x in ("highway", "railway", "public_transport", "entrance", "barrier") if x in puntos]].notna().any(axis=1)
    nodos = pon("nodos", puntos[utiles], corta=True)
    pol = leidas["multipolygons"]
    pol["osm_id"] = pol["osm_id"].fillna("w" + pol["osm_way_id"].fillna(""))      # w = la superficie viene de una via cerrada
    areas = _etiquetas(pol, AREAS)
    utiles = areas[[x for x in ("leisure", "landuse", "natural", "water", "amenity", "shop", "public_transport", "railway", "man_made", "highway") if x in areas]].notna().any(axis=1)
    areas = areas[utiles]
    areas.geometry = shapely.make_valid(areas.geometry.values)
    pon("areas", areas, corta=False)

    coches = ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street")
    rod = viario[viario["highway"].isin([x + s for x in coches for s in ("", "_link")])]
    km = rod.length.sum() / 1000
    r["rodado"] = {"tramos": len(rod), "km": round(km, 1),
                   "km_con_carriles": round(rod[rod["lanes"].notna()].length.sum() / 1000, 1),
                   "km_con_sentido": round(rod[rod["oneway"].notna()].length.sum() / 1000, 1),
                   "km_con_velocidad": round(rod[rod["maxspeed"].notna()].length.sum() / 1000, 1),
                   "km_con_nombre": round(rod[rod["name"].notna()].length.sum() / 1000, 1)}
    aparca = [x for x in rod.columns if x.startswith("parking")]
    r["rodado"]["km_con_aparcamiento"] = round(rod[rod[aparca].notna().any(axis=1)].length.sum() / 1000, 1)
    r["viario_por_tipo"] = viario["highway"].value_counts().to_dict()
    r["ferrocarril_por_tipo"] = {k: {"tramos": len(g), "km": round(g.length.sum() / 1000, 2)} for k, g in ferro.groupby("railway")}
    r["nodos_highway"] = nodos["highway"].value_counts().to_dict()
    r["nodos_railway"] = nodos["railway"].value_counts().to_dict() if "railway" in nodos else {}
    c.guarda_resultado("recorte_osm", r)
    print(json.dumps({k: v for k, v in r.items() if k not in ("viario_por_tipo", "nodos_highway")}, ensure_ascii=False, indent=1))
    print(f"{time.monotonic() - t:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
