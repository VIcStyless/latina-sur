"""Comprueba que cada calle lleva su codigo oficial y empareja con el callejero las vias de OpenStreetMap.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/calles.py

Necesita lo que dejan recorta.py y osm.py. Salida:
  Datos/procesados/calles.gpkg              ejes oficiales con portales, carriles municipales y ancho de calzada
  Datos/procesados/osm/correspondencia.gpkg via de OSM -> codigo oficial (ODbL, por eso va con lo de OSM)
  Datos/procesados/resultados/calles.json   recuentos y listas de lo que no casa
"""
from __future__ import annotations

import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

import comun as c

PASO = 5.0               # metros entre puntos de muestra a lo largo de cada via
RADIO = 15.0             # distancia maxima entre una via de OSM y su eje oficial
ANGULO = 25.0            # grados de diferencia de direccion admitidos
CERCA = 60.0             # si el nombre es el mismo, se acepta hasta aqui: calzadas dobles, laterales y plazas
MEDIO_ANCHO = 30.0       # hasta donde se busca la acera a cada lado del eje
RODADAS = ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street")
TIPOS = r"^(CALLE|AVENIDA|AVDA|PASEO|PLAZA|GLORIETA|CAMINO|CARRETERA|AUTOVIA|TRAVESIA|RONDA|COSTANILLA|PARQUE|PASAJE|CALLEJON|VIA|JARDIN|SENDA|CUESTA|PUENTE|COLONIA|PLAZUELA|PISTA|BULEVAR|ACCESO|ANILLO|ALAMEDA|ARROYO|CANADA)\b"


def llano(nombre) -> str:
    """Nombre sin tipo de via, particulas, tildes ni signos, para comparar el de OSM con el oficial."""
    if not isinstance(nombre, str):
        return ""
    t = "".join(x for x in unicodedata.normalize("NFD", nombre.upper()) if unicodedata.category(x) != "Mn")
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    t = re.sub(TIPOS, " ", re.sub(r"\s+", " ", t).strip())
    return " ".join(p for p in t.split() if p not in ("DE", "DEL", "LA", "LAS", "LOS", "EL", "Y", "E", "A"))


def muestras(geoms, paso: float) -> pd.DataFrame:
    """Puntos cada 'paso' metros con la direccion de la linea en cada uno."""
    trozos = []
    for i, g in enumerate(geoms):
        for linea in shapely.get_parts(g):
            n = max(1, int(linea.length // paso))
            s = (np.arange(n) + 0.5) * linea.length / n
            p = shapely.get_coordinates(shapely.line_interpolate_point(linea, s))
            a = shapely.get_coordinates(shapely.line_interpolate_point(linea, np.maximum(s - 1, 0)))
            b = shapely.get_coordinates(shapely.line_interpolate_point(linea, np.minimum(s + 1, linea.length)))
            d = b - a
            largo = np.hypot(d[:, 0], d[:, 1])
            d = d / np.where(largo > 0, largo, 1)[:, None]
            trozos.append(np.column_stack([np.full(n, i), p, d, np.full(n, linea.length / n)]))
    m = pd.DataFrame(np.concatenate(trozos), columns=["i", "x", "y", "dx", "dy", "m"])
    m["i"] = m["i"].astype(int)
    return m


def tramos(geoms) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Parte las lineas en segmentos rectos: geometria, indice de la linea y direccion unitaria."""
    seg, dueno = [], []
    for i, g in enumerate(geoms):
        for linea in shapely.get_parts(g):
            v = shapely.get_coordinates(linea)
            seg.append(np.stack([v[:-1], v[1:]], axis=1))
            dueno.append(np.full(len(v) - 1, i))
    seg, dueno = np.concatenate(seg), np.concatenate(dueno)
    d = seg[:, 1] - seg[:, 0]
    largo = np.hypot(d[:, 0], d[:, 1])
    ok = largo > 0
    return shapely.linestrings(seg[ok]), dueno[ok], (d[ok] / largo[ok, None])


def empareja(m: pd.DataFrame, ejes, radio: float) -> pd.DataFrame:
    """Para cada punto, el eje mas cercano que ademas lleva la misma direccion."""
    seg, dueno, dire = tramos(ejes)
    p = shapely.points(m["x"], m["y"])
    a, b = shapely.STRtree(seg).query(p, predicate="dwithin", distance=radio)
    coseno = np.abs(m["dx"].values[a] * dire[b, 0] + m["dy"].values[a] * dire[b, 1])
    ok = coseno >= np.cos(np.radians(ANGULO))
    d = pd.DataFrame({"k": a[ok], "eje": dueno[b[ok]], "dist": shapely.distance(p[a[ok]], seg[b[ok]])})
    d = d.sort_values("dist").drop_duplicates("k").set_index("k")
    m["eje"] = d["eje"].reindex(range(len(m))).values
    m["dist"] = d["dist"].reindex(range(len(m))).values
    return m


def entre_aceras(ejes: gpd.GeoDataFrame, aceras) -> pd.DataFrame:
    """Distancia del eje a la acera o isleta de cada lado, en perpendicular, cada 5 m."""
    m = muestras(ejes.geometry.values, PASO)
    arbol = shapely.STRtree(shapely.get_parts(shapely.boundary(shapely.get_parts(shapely.force_2d(aceras)))))
    p = shapely.points(m["x"], m["y"])
    for lado, s in (("izq", 1), ("der", -1)):
        rayo = shapely.linestrings(np.stack([m[["x", "y"]].values, np.column_stack([m["x"] - s * m["dy"] * MEDIO_ANCHO, m["y"] + s * m["dx"] * MEDIO_ANCHO])], axis=1))
        a, b = arbol.query(rayo, predicate="intersects")
        d = shapely.distance(p[a], shapely.intersection(rayo[a], arbol.geometries[b]))
        m[lado] = pd.Series(d).groupby(a).min().reindex(range(len(m))).values
    m["ancho"], m["desvio"] = m["izq"] + m["der"], (m["izq"] - m["der"]) / 2
    return m


def main() -> int:
    t = time.monotonic()
    capa = lambda n, f="callejero.gpkg": gpd.read_file(c.PROCESADOS / f, layer=n)
    ejes, viales, portales, carriles = (capa(n) for n in ("ejes", "viales", "portales", "carriles"))
    ejes.geometry = shapely.force_2d(ejes.geometry.values)
    registro = pd.read_csv(c.AYTO / "callejero" / "viales_vigentes.csv", sep=";", encoding="cp1252", dtype=str)
    registro["cod_via"] = registro["COD_VIA"].astype(int)
    oficial = registro.set_index("cod_via")[["VIA_CLASE", "VIA_PAR", "VIA_NOMBRE_ACENTOS"]].fillna("").agg(" ".join, axis=1).str.replace(r"\s+", " ", regex=True)
    nombre = lambda k: oficial.get(k, "")
    r = {"ejes": {"total": len(ejes), "nucleo": int((ejes["zona"] == "nucleo").sum()), "km": round(float(shapely.length(shapely.intersection(ejes.geometry.values, c.ambito())).sum()) / 1000, 1),
                  "km_nucleo": round(float(shapely.length(shapely.intersection(ejes.geometry.values, c.nucleo())).sum()) / 1000, 1)},
         "ejes_con_codigo_vigente": int(ejes["cod_via"].isin(oficial.index).sum()),
         "ejes_con_codigo_no_vigente": ejes.loc[~ejes["cod_via"].isin(oficial.index), ["cod_via", "nombre", "zona"]].to_dict("records")}
    distinto = [{"cod_via": int(k), "eje": n, "registro": nombre(k)} for k, n in zip(ejes["cod_via"], ejes["nombre"]) if k in oficial.index and llano(n) != llano(nombre(k))]
    r["ejes_con_otro_nombre_en_el_registro"] = distinto
    r["viales_sin_eje"] = [{"cod_via": int(k), "nombre": n, "zona": z, "m2": round(a)} for k, n, z, a in
                           zip(viales["cod_via"], viales["nombre"], viales["zona"], viales.area) if k not in set(ejes["cod_via"])]
    r["ejes_sin_recinto"] = ejes.loc[~ejes["cod_via"].isin(viales["cod_via"]), ["cod_via", "nombre", "zona"]].to_dict("records")
    sin = portales[~portales["cod_via"].isin(ejes["cod_via"])]
    r["portales"] = {"total": len(portales), "nucleo": int((portales["zona"] == "nucleo").sum()), "con_eje": int(portales["cod_via"].isin(ejes["cod_via"]).sum()),
                     "calles_sin_eje": {f"{k} {nombre(k)}": int(n) for k, n in sin["cod_via"].value_counts().items()}}

    # Ficha de cada eje: portales, carriles municipales y ancho de calzada, aparcamiento incluido
    b = entre_aceras(ejes, np.concatenate([capa(x, "cartografia.gpkg").geometry.values for x in ("03_acera_p", "03_isleta_p")]))
    con = b[b["ancho"].notna()]
    r["eje_entre_aceras"] = {"puntos": len(b), "con_acera_a_ambos_lados_pct": round(len(con) / len(b) * 100, 1),
                             "desvio_mediano_m": round(float(con["desvio"].median()), 2), "desvio_abs_mediano_m": round(float(con["desvio"].abs().median()), 2),
                             "a_menos_de_50cm_pct": round(float((con["desvio"].abs() < .5).mean() * 100), 1),
                             "ancho_mediano_m": round(float(con["ancho"].median()), 1)}
    g = con.groupby("i")
    ejes["ancho_m"] = g["ancho"].median().reindex(range(len(ejes))).round(2).values
    ejes["desvio_m"] = g["desvio"].median().reindex(range(len(ejes))).round(2).values
    mc = empareja(muestras(carriles.geometry.values, PASO), ejes.geometry.values, RADIO)
    mc["n"] = pd.to_numeric(carriles["n_carriles"], errors="coerce").values[mc["i"]]
    por = mc.dropna(subset=["eje", "n"]).groupby("eje")
    ejes["carriles_2021"] = por["n"].agg(lambda v: v.mode().iloc[0]).reindex(range(len(ejes))).values
    ejes["m_con_carriles_2021"] = por["m"].sum().reindex(range(len(ejes))).round(1).values
    ejes["portales"] = ejes["cod_via"].map(portales["cod_via"].value_counts()).fillna(0).astype(int)
    ejes["longitud_m"] = ejes.length.round(1)
    c.empieza_gpkg("calles.gpkg")
    c.guarda(ejes, "calles.gpkg", "ejes")
    nuc = ejes["zona"] == "nucleo"
    r["carriles_municipales"] = {"ejes_del_nucleo_con_dato": int(ejes.loc[nuc, "carriles_2021"].notna().sum()), "de": int(nuc.sum()),
                                 "km_emparejados": round(float(mc.loc[mc["eje"].notna(), "m"].sum()) / 1000, 1), "km": round(float(carriles.length.sum()) / 1000, 1)}
    print(f"callejero oficial   {time.monotonic() - t:.0f} s", flush=True)

    # Correspondencia con OpenStreetMap
    osm = capa("viario", "osm/osm.gpkg")
    osm = osm[osm["highway"].isin([x + s for x in RODADAS for s in ("", "_link")] + ["service", "pedestrian", "construction"])].reset_index(drop=True)
    mo = empareja(muestras(osm.geometry.values, PASO), ejes.geometry.values, RADIO)
    entero = osm.length.values
    largo = shapely.length(shapely.intersection(osm.geometry.values, c.ambito()))        # solo lo que cae dentro
    corr = osm[["osm_id", "highway", "name", "zona", "geometry"]].copy()
    # 1) por nombre: la calle oficial con el mismo nombre, si esta al lado. Vale tambien para plazas, que no tienen eje
    oficiales = pd.concat([viales[["cod_via", "nombre", "geometry"]], ejes[["cod_via", "nombre", "geometry"]]], ignore_index=True)
    por_nombre = oficiales.groupby(oficiales["nombre"].map(llano)).indices
    codigo, dist, metodo = [None] * len(osm), [None] * len(osm), [None] * len(osm)
    for i, (n, g) in enumerate(zip(osm["name"].map(llano), osm.geometry.values)):
        if n and n in por_nombre:
            k = por_nombre[n]
            d = shapely.distance(oficiales.geometry.values[k], g)
            if d.min() <= CERCA:
                codigo[i], dist[i], metodo[i] = int(oficiales["cod_via"].iat[k[d.argmin()]]), float(d.min()), "nombre"
    # 2) por trazado: el eje que la acompana en mas de la mitad del recorrido
    v = mo.dropna(subset=["eje"]).groupby(["i", "eje"]).agg(m=("m", "sum"), dist=("dist", "median")).reset_index().sort_values("m").groupby("i").tail(1)
    for i, k, m_, d in zip(v["i"], v["eje"].astype(int), v["m"], v["dist"]):
        if codigo[i] is None and m_ >= 0.5 * entero[i]:
            codigo[i], dist[i], metodo[i] = int(ejes["cod_via"].iat[k]), float(d), "trazado"
    corr["cod_via"], corr["distancia_m"], corr["metodo"] = pd.array(codigo, dtype="Int64"), pd.array(dist, dtype="Float64").round(2), metodo
    corr["nombre_oficial"] = corr["cod_via"].map(oficiales.drop_duplicates("cod_via").set_index("cod_via")["nombre"])
    c.empieza_gpkg("osm/correspondencia.gpkg")
    c.guarda(corr, "osm/correspondencia.gpkg", "viario")

    rod = corr["highway"].isin([x + s for x in RODADAS for s in ("", "_link")])
    km = lambda m: round(float(largo[np.asarray(m, dtype=bool)].sum()) / 1000, 1)
    casa, en_n = corr["cod_via"].notna(), corr["zona"] == "nucleo"
    r["osm"] = {"rodado_km": km(rod), "con_codigo_km": km(rod & casa), "por_nombre_km": km(rod & (corr["metodo"] == "nombre")), "por_trazado_km": km(rod & (corr["metodo"] == "trazado")),
                "nucleo_rodado_km": km(rod & en_n), "nucleo_con_codigo_km": km(rod & en_n & casa),
                "distancia_mediana_al_eje_oficial_m": round(float(mo.loc[mo["eje"].notna() & rod.values[mo["i"]], "dist"].median()), 2)}
    falta = corr[rod & ~casa].assign(m=largo[rod & ~casa])
    r["osm"]["sin_codigo_por_nombre"] = {str(k): round(float(x)) for k, x in falta.assign(n=falta["name"].fillna("(sin nombre: " + falta["highway"] + ")")).groupby("n")["m"].sum().sort_values(ascending=False).items()}
    otro = corr[rod & (corr["metodo"] == "trazado") & corr["name"].notna()]
    r["osm"]["codigo_con_otro_nombre"] = [{"osm": a, "oficial": b, "m": round(float(x))} for (a, b), x in
                                          otro.assign(m=largo[otro.index]).groupby(["name", "nombre_oficial"])["m"].sum().sort_values(ascending=False).items()]
    hay = set(corr.loc[casa, "cod_via"].astype(int))
    r["osm"]["calles_oficiales_del_nucleo_sin_via_en_osm"] = [{"cod_via": int(k), "nombre": n, "m": round(m)} for k, n, m, z in
                                                              zip(ejes["cod_via"], ejes["nombre"], ejes.length, ejes["zona"]) if z == "nucleo" and k not in hay]
    obra = corr["highway"] == "construction"
    r["osm"]["en_obras"] = {str(k): round(float(x)) for k, x in corr[obra].assign(m=largo[obra], n=corr.loc[obra, "name"].fillna("(sin nombre)")).groupby("n")["m"].sum().sort_values(ascending=False).items()}

    # Semaforos: los municipales y los de OSM senalan los mismos cruces?
    cruces, nodos = capa("cruces_semaforizados", "mobiliario.gpkg"), capa("nodos", "osm/osm.gpkg")
    sem = nodos[(nodos["highway"] == "traffic_signals") | (nodos["crossing"] == "traffic_signals")]
    d = shapely.distance(cruces.geometry.values, shapely.union_all(sem.geometry.values))
    r["cruces_semaforizados"] = {"municipales": len(cruces), "con_semaforo_de_osm_a_menos_de_40_m": int((d < 40).sum())}
    pasos = nodos[nodos["highway"] == "crossing"]
    r["pasos_de_peatones_osm"] = {"total": len(pasos), "nucleo": int((pasos["zona"] == "nucleo").sum())}
    c.guarda_resultado("calles", r)
    for k, x in r.items():
        print(k, x if not isinstance(x, list) or len(x) < 12 else f"{len(x)}: {x[:12]}")
    print(f"{time.monotonic() - t:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
