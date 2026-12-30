"""Cruza los edificios de la cartografia, del modelo 3D, de ALTURAS y del Catastro, y contrasta sus alturas con el vuelo de 2023.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/edificios.py

Necesita lo que dejan recorta.py, catastro.py y rasters.py.
Salida: Datos/procesados/fichas_edificios.gpkg (fichas: un registro por edificio con ano, uso, plantas, cotas y dudas;
        otras_piezas: marquesinas, porches, ascensores y demas, con sus cotas)
        tejados_1m.tif (cota del tejado mas alto en cada metro, de todas las piezas del modelo 3D)
        y resultados/edificios.json (recuentos y listas de lo que no cuadra).

Como se mide la altura: en una malla de 1 m, a mas de 1 m del borde, se compara el tejado del modelo 3D con las
superficies de 2023 (MDS), que salen de otro vuelo. De cada edificio cuenta la mediana, para que un arbol o una antena no pesen.
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from osgeo import ogr

import comun as c

ogr.UseExceptions()
CAPAS_EDIFICIO = ("01_EDIFICIO_P", "01_EDIFICIO_EN_CONSTRUCCION_P")
LIMITE_ALTURA = 2.0             # metros de diferencia a partir de los que un edificio va a la lista
TORCIDO = 3.0                   # una cara de tejado con un vertice tan lejos de su plano es un error, no un tejado curvo
VUELO = "20230501"              # del vuelo de 2023; lo que se dio de alta despues puede no salir en el
PLANTA = (2.5, 5.0)             # metros por planta que se consideran normales
HOY = 2026


def lee(capa: str, fichero: str) -> gpd.GeoDataFrame:
    g = gpd.read_file(c.PROCESADOS / fichero, layer=capa)
    g.geometry = shapely.force_2d(g.geometry.values)
    return g


# --- Tejados del modelo 3D ------------------------------------------------------------------------------------

def plano(v: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Plano medio de una cara (normal y centro) y cuanto se separan de el sus vertices."""
    m = v.mean(axis=0)
    q = v - m
    n = np.cross(q, np.roll(q, -1, axis=0)).sum(axis=0)        # normal de Newell: sirve aunque la cara tenga mas de tres vertices
    d = q @ n / np.linalg.norm(n)
    return n, m, float(d.max() - d.min())


def tejados(tarea: tuple[str, list[int], list[str]]) -> list[tuple[str, np.ndarray, float]]:
    """Por pieza: cota del tejado (la cara mas alta) en cada metro de la huella y la torcedura mayor de sus caras.

    Las cotas van en columnas x, y, z e interior. Interior es a mas de 1 m del borde (en lo muy estrecho, a mas de 20 cm):
    solo esos puntos valen para comparar alturas. La cota sale del plano medio de cada cara: con las caras trianguladas,
    que es como las pinta el juego, el resultado es el mismo (98,0 % de los edificios a menos de 1 m en los dos casos)."""
    modelo, filas, ids = tarea
    ds = ogr.Open(c.vsi(f"edificios_3d/{modelo}.zip"))
    capa = ds.GetLayer(0)
    salida = []
    for fila, ident in zip(filas, ids):
        f = capa.GetFeature(fila)                  # la geometria vive mientras viva el elemento
        caras = shapely.get_parts(shapely.from_wkb(bytes(f.GetGeometryRef().ExportToWkb())))
        planta = shapely.force_2d(caras)
        util = shapely.area(planta) > 1e-3
        caras, planta = caras[util], shapely.make_valid(planta[util])
        huella = shapely.union_all(planta, grid_size=0.001)
        nucleo = huella.buffer(-1.0)
        if nucleo.is_empty:
            nucleo = huella.buffer(-0.2)
        if huella.is_empty:
            continue
        x0, y0, x1, y1 = huella.bounds
        x, y = np.meshgrid(np.arange(np.floor(x0) + .5, x1, 1.0), np.arange(np.floor(y0) + .5, y1, 1.0))
        x, y = x.ravel(), y.ravel()
        dentro = shapely.contains_xy(huella, x, y)
        x, y = x[dentro], y[dentro]
        interior = shapely.contains_xy(nucleo, x, y) if len(x) else np.zeros(0, bool)
        if not interior.any() and not nucleo.is_empty:
            q = nucleo.representative_point()
            x, y, interior = np.append(x, q.x), np.append(y, q.y), np.append(interior, True)
        if not len(x):
            continue
        ip, ic = shapely.STRtree(planta).query(shapely.points(x, y), predicate="intersects")
        z = np.full(len(x), -np.inf)
        planos = [plano(shapely.get_coordinates(g, include_z=True)[:-1]) for g in caras]
        n = np.array([planos[k][0] for k in ic]).reshape(-1, 3)
        m = np.array([planos[k][1] for k in ic]).reshape(-1, 3)
        np.maximum.at(z, ip, m[:, 2] - (n[:, 0] * (x[ip] - m[:, 0]) + n[:, 1] * (y[ip] - m[:, 1])) / n[:, 2])
        bien = np.isfinite(z)
        salida.append((ident, np.column_stack([x[bien], y[bien], z[bien], interior[bien]]), max(p[2] for p in planos)))
    return salida


class Malla:
    def __init__(self, nombre: str):
        with rasterio.open(c.PROCESADOS / nombre) as d:
            self.z, self.t = d.read(1), d.transform

    def __call__(self, x, y):
        f, k = np.floor((self.t.f - np.asarray(y)) / self.t.a).astype(int), np.floor((np.asarray(x) - self.t.c) / self.t.a).astype(int)
        en = (f >= 0) & (f < self.z.shape[0]) & (k >= 0) & (k < self.z.shape[1])
        return np.where(en, self.z[np.clip(f, 0, self.z.shape[0] - 1), np.clip(k, 0, self.z.shape[1] - 1)], np.nan)      # fuera de las hojas no se sabe


# --- Cruces ----------------------------------------------------------------------------------------------------

def solape(a: gpd.GeoDataFrame, b: gpd.GeoDataFrame) -> pd.DataFrame:
    """Pares (i, j) que se pisan, con su area."""
    b = b.set_geometry(shapely.make_valid(b.geometry.values))
    i, j = shapely.STRtree(b.geometry.values).query(a.geometry.values, predicate="intersects")
    d = pd.DataFrame({"i": i, "j": j, "m2": shapely.area(shapely.intersection(a.geometry.values[i], b.geometry.values[j]))})
    return d[d["m2"] > 0.01]


def cubierto(a: gpd.GeoDataFrame, b: gpd.GeoDataFrame) -> np.ndarray:
    """Fraccion de cada elemento de a que cubren los de b, que entre si no se pisan."""
    m2 = solape(a, b).groupby("i")["m2"].sum().reindex(range(len(a)), fill_value=0).values
    return np.minimum(m2 / a.area.values, 1.0)


def ubica(g: gpd.GeoDataFrame, **extra) -> list[dict]:
    p = g.representative_point()
    return [{"e": round(x, 1), "n": round(y, 1), "m2": round(m, 1), "zona": z} | {k: v[i] for k, v in extra.items()}
            for i, (x, y, m, z) in enumerate(zip(p.x, p.y, g.area, g["zona"]))]


def con_catastro(e: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    fincas, partes = lee("edificios", "catastro.gpkg"), lee("partes", "catastro.gpkg")
    fincas.geometry, partes.geometry = shapely.make_valid(fincas.geometry.values), shapely.make_valid(partes.geometry.values)
    area = e.area.values
    d = solape(e, fincas)
    e["catastro_pct"] = d.groupby("i")["m2"].sum().reindex(range(len(e)), fill_value=0).values / area * 100
    mejor = d.sort_values("m2").groupby("i").tail(1).set_index("i")["j"]
    for campo in ("ref", "anio_desde", "anio_hasta", "uso", "viviendas", "m2_construidos"):
        e[campo] = pd.Series(fincas[campo].values[mejor.values], index=mejor.index).reindex(range(len(e))).values
    p = solape(e, partes)
    p["plantas"], p["sotanos"] = partes["plantas"].values[p["j"]], partes["sotanos"].values[p["j"]]
    p = p[(p["m2"] >= 20) | (p["m2"] >= 0.1 * area[p["i"]])]          # trozos con peso, no el roce con la finca de al lado
    e["plantas_max"] = p.groupby("i")["plantas"].max().reindex(range(len(e))).values
    e["sotanos"] = p.groupby("i")["sotanos"].max().reindex(range(len(e))).values
    por = p.groupby(["i", "plantas"])["m2"].sum().reset_index().sort_values("m2").groupby("i").tail(1).set_index("i")["plantas"]
    e["plantas_pred"] = por.reindex(range(len(e))).values
    return e


def guarda_tejados(q: np.ndarray) -> None:
    with rasterio.open(c.PROCESADOS / "mdt_50cm.tif") as d:
        x0, y1, ancho, alto = d.transform.c, d.transform.f, d.width // 2, d.height // 2
    z = np.full((alto, ancho), -np.inf, np.float32)
    f, k = np.floor(y1 - q[:, 1]).astype(int), np.floor(q[:, 0] - x0).astype(int)
    en = (f >= 0) & (f < alto) & (k >= 0) & (k < ancho)               # un edificio del borde puede salirse de las hojas
    np.maximum.at(z, (f[en], k[en]), q[en, 2].astype(np.float32))
    z[~np.isfinite(z)] = np.nan
    with rasterio.open(c.PROCESADOS / "tejados_1m.tif", "w", driver="GTiff", width=ancho, height=alto, count=1, dtype="float32", nodata=np.nan, crs=c.EPSG,
                       transform=rasterio.transform.from_origin(x0, y1, 1.0, 1.0), tiled=True, compress="DEFLATE", predictor=3) as sal:
        sal.write(z, 1)


def con_alturas(piezas: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Anade a cada pieza las cotas de tejado y suelo y su diferencia con el vuelo. Devuelve tambien los puntos medidos."""
    grupos = {m: (g["fila"].tolist(), g["id_3d"].tolist()) for m, g in piezas.groupby("modelo")}
    tareas = []
    for m, (filas, ids) in grupos.items():                     # trozos parejos para repartir entre procesos
        tareas += [(m, filas[k:k + 600], ids[k:k + 600]) for k in range(0, len(filas), 600)]
    with cf.ProcessPoolExecutor(6) as grupo:
        puntos = [x for lote in grupo.map(tejados, tareas) for x in lote]
    mdt, mds = Malla("mdt_50cm.tif"), Malla("mds_50cm.tif")
    guarda_tejados(np.concatenate([v for _, v, _ in puntos]))
    torcedura = pd.Series({i: a for i, _, a in puntos}, name="torcedura_m").round(2)
    puntos = [(i, v[v[:, 3] > 0]) for i, v, _ in puntos]
    q = np.concatenate([v for _, v in puntos])
    d = pd.DataFrame({"id_3d": np.repeat([i for i, _ in puntos], [len(v) for _, v in puntos]), "tejado": q[:, 2], "mds": mds(q[:, 0], q[:, 1])}).dropna()
    d["dif"] = d["mds"] - d["tejado"]
    g = d.groupby("id_3d")
    r = pd.DataFrame({"puntos": g.size(), "z_tejado": g["tejado"].median(), "z_mds": g["mds"].median(), "dif_mds": g["dif"].median(),
                      "bien_pct": g["dif"].agg(lambda v: float((v.abs() < 1).mean() * 100))})
    e = piezas.join(r, on="id_3d").join(torcedura, on="id_3d")

    def suelo(huella):
        """Cota del terreno en 40 puntos a 1 m de la fachada."""
        anillo = max(shapely.get_parts(huella), key=shapely.area).buffer(1.0).exterior
        v = shapely.get_coordinates(shapely.line_interpolate_point(anillo, np.linspace(0, 1, 40, endpoint=False), normalized=True))
        z = mdt(v[:, 0], v[:, 1])
        return np.nanmin(z), np.nanmedian(z), np.nanmax(z)
    e[["z_suelo_min", "z_suelo", "z_suelo_max"]] = [suelo(h) for h in e.geometry]
    e["altura_media"] = e["z_tejado"] - e["z_suelo"]
    e["alto_m"] = (e["z_max"] - e["z_suelo_min"]).round(2)          # desde el punto mas bajo del suelo, como el dato municipal
    return e, d


def resumen(v: pd.Series) -> dict:
    v = v.dropna()
    a = v.abs()
    return {"edificios": len(v), "mediana_m": round(float(v.median()), 2), "mediana_abs_m": round(float(a.median()), 2),
            "p95_abs_m": round(float(a.quantile(.95)), 2), "a_menos_de_1m_pct": round(float((a < 1).mean() * 100), 1),
            "a_mas_de_2m": int((a > LIMITE_ALTURA).sum())}


def main() -> int:
    t = time.monotonic()
    piezas = lee("piezas_3d", "edificios.gpkg")
    carto = lee("01_edificio_p", "cartografia.gpkg")
    alturas = lee("alturas", "edificios.gpkg")
    es_edificio = piezas["capa"].isin(CAPAS_EDIFICIO)
    e = piezas[es_edificio].reset_index(drop=True)
    r = {"cartografia": {"total": len(carto), "nucleo": int((carto["zona"] == "nucleo").sum())},
         "modelo_3d": {"total": len(e), "nucleo": int((e["zona"] == "nucleo").sum())}}

    # Edificios que estan en una fuente y no en la otra
    carto["en_3d"] = cubierto(carto, e)
    carto["en_alturas"] = cubierto(carto, alturas)
    sin3d = carto[carto["en_3d"] < 0.1]
    r["sin_modelo_3d"] = ubica(sin3d, con_alturas=(sin3d["en_alturas"] > 0.9).tolist())
    r["modelo_3d_parcial"] = ubica(carto[carto["en_3d"].between(0.1, 0.8)], cubierto=carto.loc[carto["en_3d"].between(0.1, 0.8), "en_3d"].round(2).tolist())
    en_carto = cubierto(e, carto)
    r["solo_en_3d"] = ubica(e[en_carto < 0.1], id_3d=e.loc[en_carto < 0.1, "id_3d"].tolist(), capa=e.loc[en_carto < 0.1, "capa"].tolist())
    otras = {}
    for capa in sorted(set(piezas["capa"]) - set(CAPAS_EDIFICIO)):
        try:
            g = lee(capa.lower(), "cartografia.gpkg")
        except Exception:                                   # capa que solo existe en el modelo 3D
            otras[capa] = {"cartografia": 0, "modelo_3d": int((piezas["capa"] == capa).sum())}
            continue
        falta = cubierto(g, piezas) < 0.1
        otras[capa] = {"cartografia": len(g), "modelo_3d": int((piezas["capa"] == capa).sum()), "sin_modelo_3d": int(falta.sum()),
                       "sin_modelo_3d_nucleo": int((falta & (g["zona"] == "nucleo")).sum()), "lista": ubica(g[falta])}
    r["otras_piezas"] = otras
    print(f"cruce con la cartografia: {len(sin3d)} sin modelo 3D, {len(r['solo_en_3d'])} solo en 3D   {time.monotonic() - t:.0f} s", flush=True)

    con_cotas, puntos = con_alturas(piezas)
    e, otras_piezas = con_catastro(con_cotas[es_edificio].reset_index(drop=True)), con_cotas[~es_edificio].reset_index(drop=True)
    print(f"Catastro y alturas   {time.monotonic() - t:.0f} s", flush=True)

    # Dudas, edificio a edificio
    dudas = [[] for _ in range(len(e))]

    def duda(mascara, texto):
        for k in np.flatnonzero(np.asarray(mascara, dtype=bool)):
            dudas[k].append(texto)
        return int(np.asarray(mascara, dtype=bool).sum())
    nuc, m2 = (e["zona"] == "nucleo").values, e.area.values
    anio, plantas = e["anio_desde"].astype(float), e["plantas_max"].astype(float)
    por_planta = e["altura_media"] / e["plantas_pred"].astype(float).where(lambda v: v > 0)
    r["recuento_de_dudas"] = {
        "altura distinta de la de 2023": duda(e["dif_mds"].abs() > LIMITE_ALTURA, "altura distinta de la de 2023"),
        "sin Catastro": duda(e["catastro_pct"] < 20, "sin Catastro"),
        "sin año fiable": duda((e["catastro_pct"] >= 20) & (anio.isna() | (anio < 1900) | (anio > HOY)), "sin año fiable"),
        "sin plantas": duda((e["catastro_pct"] >= 20) & ~(plantas > 0), "sin plantas"),
        "altura por planta rara": duda((por_planta < PLANTA[0]) | (por_planta > PLANTA[1]), "altura por planta rara"),
        "base por encima del suelo": duda(e["z_min"] > e["z_suelo_min"] + 0.05, "base por encima del suelo"),
        "tejado torcido": duda(e["torcedura_m"] > TORCIDO, "tejado torcido"),
        "minúsculo": duda(m2 < 4, "minúsculo")}
    e["dudas"] = ["; ".join(x) for x in dudas]
    r["recuento_de_dudas_nucleo"] = {k: int(sum(k in x for x, n in zip(dudas, nuc) if n)) for k in r["recuento_de_dudas"]}
    r["nucleo_sin_dudas"] = int(((e["dudas"] == "").values & nuc).sum())

    r["altura_frente_a_mds_2023"] = {z: resumen(e.loc[m, "dif_mds"]) for z, m in (("total", nuc | ~nuc), ("nucleo", nuc))}
    grandes = nuc & (m2 >= 50)
    r["altura_frente_a_mds_2023"]["nucleo_de_mas_de_50_m2"] = resumen(e.loc[grandes, "dif_mds"])
    suyos = puntos.loc[puntos["id_3d"].isin(e.loc[grandes, "id_3d"]), "dif"].abs()
    r["altura_frente_a_mds_2023"]["nucleo_de_mas_de_50_m2"] |= {"puntos": len(suyos), "puntos_a_menos_de_50cm_pct": round(float((suyos < .5).mean() * 100), 1),
                                                                 "puntos_a_menos_de_1m_pct": round(float((suyos < 1).mean() * 100), 1)}

    # Marquesinas, porches y demas: el vuelo ve a menudo el arbol que tienen encima, asi que solo preocupa lo que queda por debajo
    o = otras_piezas[otras_piezas["zona"] == "nucleo"]
    baja, vieja = o["dif_mds"] < -LIMITE_ALTURA, o["fecha"].astype(str) < VUELO
    falta = o[baja & vieja & (o["torcedura_m"] <= TORCIDO)]
    r["otras_piezas_frente_a_mds_2023"] = resumen(o["dif_mds"]) | {
        "tapadas_por_algo_mas_alto": int((o["dif_mds"] > LIMITE_ALTURA).sum()), "posteriores_al_vuelo": int((baja & ~vieja).sum()),
        "no_estan_en_el_vuelo": ubica(falta, id_3d=falta["id_3d"].tolist(), dif_m=falta["dif_mds"].round(1).tolist())}
    todas = con_cotas[con_cotas["zona"] == "nucleo"]
    peores = todas[todas["torcedura_m"] > TORCIDO].sort_values("torcedura_m", ascending=False)
    r["tejados_torcidos_nucleo"] = {"piezas": len(todas)} | {f"mas_de_{k}": int((todas["torcedura_m"] > v).sum()) for k, v in (("20cm", .2), ("50cm", .5), ("1m", 1), ("3m", 3))} | {
        "lista": ubica(peores, id_3d=peores["id_3d"].tolist(), capa=peores["capa"].tolist(), torcedura_m=peores["torcedura_m"].tolist())}
    raras = con_cotas[con_cotas["altura"] <= 0]
    r["altura_declarada_imposible"] = ubica(raras, id_3d=raras["id_3d"].tolist(), capa=raras["capa"].tolist(), declarada=raras["altura"].tolist(), medida=raras["alto_m"].tolist())
    # Plantas de Catastro: en viviendas de cierto tamano la altura por planta tiene que ser normal; en naves, iglesias o locales no
    con_plantas, viviendas = nuc & por_planta.notna().values, e["uso"].eq("1_residential").values & (m2 >= 50)
    normal = por_planta.between(*PLANTA).values
    r["altura_y_plantas_nucleo"] = {k: {"edificios": int((con_plantas & m).sum()), "normales": int((con_plantas & m & normal).sum())} for k, m in (("viviendas", viviendas), ("resto", ~viviendas))}
    r["base_bajo_el_suelo_m"] = {k: round(float((e["z_suelo_min"] - e["z_min"])[nuc].quantile(v)), 2) for k, v in (("p5", .05), ("mediana", .5), ("p95", .95))}
    malos = e[(e["dif_mds"].abs() > LIMITE_ALTURA) & nuc].copy()
    malos["m2"] = malos.area
    malos = malos.sort_values("m2", ascending=False)
    pc = malos.representative_point()
    r["alturas_por_revisar_nucleo"] = [{"id_3d": a, "e": round(x, 1), "n": round(y, 1), "m2": round(s), "dif_m": round(d, 1), "anio": None if pd.isna(an) else int(an),
                                        "captura": str(f)[:4]} for a, x, y, s, d, an, f in
                                       zip(malos["id_3d"], pc.x, pc.y, malos["m2"], malos["dif_mds"], malos["anio_desde"], malos["fecha"])]
    vale = con_plantas & viviendas
    r["metros_por_planta_viviendas"] = {k: round(float(por_planta[vale].quantile(v)), 2) for k, v in (("p5", .05), ("mediana", .5), ("p95", .95))}
    r["decadas_nucleo"] = {str(int(k)): int(v) for k, v in (anio[nuc].dropna() // 10 * 10).value_counts().sort_index().items()}
    r["usos_nucleo"] = e.loc[nuc, "uso"].fillna("sin dato").value_counts().to_dict()
    r["plantas_nucleo"] = {str(int(k)): int(v) for k, v in plantas[nuc].dropna().value_counts().sort_index().items()}

    for col in ("anio_desde", "anio_hasta", "viviendas", "m2_construidos", "plantas_max", "plantas_pred", "sotanos", "puntos"):
        e[col] = pd.to_numeric(e[col], errors="coerce").astype("Int64")
    c.empieza_gpkg("fichas_edificios.gpkg")
    c.guarda(e, "fichas_edificios.gpkg", "fichas")
    otras_piezas["puntos"] = otras_piezas["puntos"].astype("Int64")
    c.guarda(otras_piezas, "fichas_edificios.gpkg", "otras_piezas")
    c.guarda_resultado("edificios", r)
    for k in ("altura_frente_a_mds_2023", "otras_piezas_frente_a_mds_2023", "tejados_torcidos_nucleo", "altura_y_plantas_nucleo", "recuento_de_dudas_nucleo", "nucleo_sin_dudas",
              "base_bajo_el_suelo_m", "metros_por_planta_viviendas"):
        print(k, {a: b for a, b in r[k].items() if a not in ("lista", "no_estan_en_el_vuelo")} if isinstance(r[k], dict) else r[k])
    print(f"{time.monotonic() - t:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
