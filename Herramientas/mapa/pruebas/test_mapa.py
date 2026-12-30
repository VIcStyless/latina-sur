"""Pruebas de los datos del mapa. Miran los ficheros, no los resumenes que escribe cada script.

Uso:  conda run -n latinasur --no-capture-output python -I -m pytest -q Herramientas/mapa/pruebas/test_mapa.py

Necesitan los datos ya procesados (procesa.py). Los SHA-256 de lo descargado los comprueba "descarga.py --verifica".
"""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
import shapely
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import comun as c
import descarga

FUENTES = yaml.safe_load((c.PROYECTO / "Herramientas" / "mapa" / "fuentes.yml").read_text(encoding="utf-8"))
MANIFIESTO = json.loads((c.PROYECTO / "Datos" / "manifiesto.json").read_text(encoding="utf-8"))
VECTORES = sorted(p.relative_to(c.PROCESADOS).as_posix() for p in c.PROCESADOS.rglob("*.gpkg"))
RASTERES = [c.PROCESADOS / n for n in ("mdt_50cm.tif", "mds_50cm.tif")] + [c.BRUTOS / o["destino"] for o in FUENTES["ortofotos"]]
GIT = r"C:\Program Files\Git\cmd\git.exe"


def capa(fichero: str, nombre: str) -> gpd.GeoDataFrame:
    return gpd.read_file(c.PROCESADOS / fichero, layer=nombre)


def tablas(fichero: str):
    """Capas de un GeoPackage leidas como lo que es, una base SQLite: con 196 capas es veinte veces mas rapido."""
    con = sqlite3.connect(f"file:{(c.PROCESADOS / fichero).as_posix()}?mode=ro", uri=True)
    for nombre, geometria, epsg in con.execute("SELECT table_name, column_name, srs_id FROM gpkg_geometry_columns").fetchall():
        yield con, nombre, geometria, epsg, {x[1].lower() for x in con.execute(f'PRAGMA table_info("{nombre}")')}
    con.close()


def en_raster(ruta: Path, x, y) -> np.ndarray:
    with rasterio.open(ruta) as d:
        return d.read(1)[np.floor((d.transform.f - np.asarray(y)) / d.transform.a).astype(int), np.floor((np.asarray(x) - d.transform.c) / d.transform.a).astype(int)]


@pytest.fixture(scope="session")
def fichas() -> gpd.GeoDataFrame:
    return capa("fichas_edificios.gpkg", "fichas")


@pytest.fixture(scope="session")
def rejilla() -> tuple[np.ndarray, np.ndarray]:
    """Un punto cada 4 m dentro del ambito: 640.000."""
    x0, y0, x1, y1 = c.ambito().bounds
    x, y = (v.ravel() for v in np.meshgrid(np.arange(x0 + 1.13, x1, 4.0), np.arange(y0 + 1.13, y1, 4.0)))
    dentro = shapely.contains_xy(c.ambito(), x, y)
    return x[dentro], y[dentro]


# --- Coordenadas y cuadriculas ---------------------------------------------------------------------------------

def test_ida_y_vuelta_de_coordenadas_en_menos_de_un_milimetro():
    x0, y0, x1, y1 = c.ambito().bounds
    azar = np.random.default_rng(104107)
    e, n, h = azar.uniform(x0, x1, 100_000), azar.uniform(y0, y1, 100_000), azar.uniform(600, 760, 100_000)
    e2, n2, h2 = c.a_utm(*c.a_unreal(e, n, h))
    assert max(np.abs(e2 - e).max(), np.abs(n2 - n).max(), np.abs(h2 - h).max()) < 0.001


def test_ejes_y_escala_de_unreal():
    e0, n0, h0 = c.origen()
    assert (e0, n0, h0) == (435000.0, 4471000.0, 600.0)
    assert [float(v) for v in c.a_unreal(e0 + 1, n0 + 2, h0 + 3)] == [100.0, -200.0, 300.0]      # este +X, norte -Y, 1 m = 100


def test_el_ambito_es_el_oficial_con_300_metros_y_el_aerodromo():
    b = c.barrios()
    assert dict(zip(b["codigo"], b["nombre"])) == {104: "Aluche", 107: "Las Águilas"}
    assert 6.4e6 < c.nucleo().area < 6.5e6
    borde = shapely.points(shapely.get_coordinates(shapely.segmentize(c.ambito().exterior, 5.0)))
    del_aerodromo = shapely.distance(borde, c.AERODROMO.exterior) < .01
    assert shapely.distance(borde[~del_aerodromo], c.nucleo()) == pytest.approx(300, abs=1.0)       # GEOS redondea el borde hasta 75 cm hacia fuera
    assert (shapely.distance(borde, c.nucleo()) > 299).all() and c.ambito().covers(c.AERODROMO.buffer(-.01))


def test_las_hojas_de_1_km_son_las_justas():
    assert sorted(FUENTES["hojas"]) == sorted(c.hojas())
    assert shapely.union_all([c.caja_hoja(h) for h in FUENTES["hojas"]]).covers(c.ambito())


def test_las_celdas_cubren_el_ambito_sin_pisarse():
    g = c.celdas()
    e0, n0, _ = c.origen()
    assert g["celda"].is_unique
    assert shapely.union_all(g.geometry.values).buffer(0.001).covers(c.ambito())
    assert g.area.sum() == pytest.approx(shapely.union_all(g.geometry.values).area)
    esquinas = shapely.bounds(g.geometry.values)
    assert not ((esquinas[:, 0] - e0) % c.LADO_CELDA).any() and not ((esquinas[:, 1] - n0) % c.LADO_CELDA).any()


# --- Descarga y licencias --------------------------------------------------------------------------------------

def test_todo_lo_previsto_esta_descargado_y_con_licencia():
    previstos = {f["destino"]: f["licencia"] for f in descarga.lee_fuentes()[0] + FUENTES["ortofotos"] + FUENTES["horizonte"]}
    assert set(previstos) == set(MANIFIESTO)
    for destino, licencia in previstos.items():
        ficha, ruta = MANIFIESTO[destino], c.BRUTOS / destino
        assert ruta.stat().st_size == ficha["bytes"] > 0, destino
        assert re.fullmatch(r"[0-9A-F]{64}", ficha["sha256"]), destino
        assert ficha["licencia"] == licencia and licencia in FUENTES["licencias"], destino
        assert ficha["url"].startswith("https://") and ficha["descargado"] >= "2026-12-24", destino


def test_no_queda_nada_a_medias_ni_sin_registrar():
    en_disco = {p.relative_to(c.BRUTOS).as_posix() for p in c.BRUTOS.rglob("*") if p.is_file()}
    assert en_disco == set(MANIFIESTO)


def test_git_no_versiona_datos_descargados():
    """La licencia del Catastro no deja redistribuir los originales."""
    r = subprocess.run([GIT, "-C", str(c.PROYECTO), "check-ignore", "Datos/brutos/catastro/x.zip", "Datos/procesados/catastro.gpkg", "Datos/procesados/osm/osm.gpkg"],
                       capture_output=True, text=True)
    assert len(r.stdout.split()) == 3
    r = subprocess.run([GIT, "-C", str(c.PROYECTO), "ls-files", "Datos/brutos", "Datos/procesados", "Referencias"], capture_output=True, text=True)
    assert r.returncode == 0 and set(r.stdout.split()) <= {"Referencias/LEEME.md"}


# --- Capas y rasteres ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fichero", VECTORES)
def test_capas_en_su_sitio(fichero):
    """Cada capa: EPSG:25830, todo marcado como nucleo o margen y ningun elemento lejos del ambito."""
    x0, y0, x1, y1 = c.ambito().bounds
    vistas = 0
    for con, nombre, geometria, epsg, campos in tablas(fichero):
        vistas += 1
        assert epsg == c.EPSG, nombre
        if con.execute(f'SELECT count(*) FROM "{nombre}"').fetchone()[0] == 0:
            continue
        assert "zona" in campos, nombre
        assert {z for z, in con.execute(f'SELECT DISTINCT zona FROM "{nombre}"')} <= {"nucleo", "margen"}, nombre
        lejos = con.execute(f'SELECT count(*) FROM "rtree_{nombre}_{geometria}" WHERE maxx < ? OR minx > ? OR maxy < ? OR miny > ?', (x0, x1, y0, y1)).fetchone()[0]
        assert lejos == 0, nombre
    assert vistas


@pytest.mark.parametrize("fichero, nombre", [("fichas_edificios.gpkg", "fichas"), ("callejero.gpkg", "portales"), ("mobiliario.gpkg", "arbolado"), ("osm/osm.gpkg", "nodos")])
def test_la_marca_de_zona_es_cierta(fichero, nombre):
    g = capa(fichero, nombre)
    p = g.representative_point()
    dentro = shapely.contains_xy(c.nucleo(), p.x, p.y)
    assert (dentro == (g["zona"] == "nucleo")).mean() > 0.999

@pytest.mark.parametrize("ruta", RASTERES, ids=lambda p: p.stem)
def test_rasteres_sin_huecos(ruta, rejilla):
    x, y = rejilla
    with rasterio.open(ruta) as d:
        assert d.crs.to_epsg() == c.EPSG
        assert d.transform.b == d.transform.d == 0 and d.transform.a == -d.transform.e
        fila, col = np.floor((d.transform.f - y) / d.transform.a).astype(int), np.floor((x - d.transform.c) / d.transform.a).astype(int)
        assert min(fila.min(), col.min()) >= 0 and fila.max() < d.height and col.max() < d.width
        v = d.read()[:, fila, col]
    if v.dtype == np.uint8:
        assert (v[:3] == 0).all(axis=0).mean() < 0.0005          # negro puro: no habria imagen
    else:
        assert np.isfinite(v).all()
        assert 600 < v.min() and v.max() < 800                    # altitudes posibles en estos barrios


def test_el_terreno_cuadra_con_las_cotas_oficiales():
    p = shapely.get_coordinates(capa("cartografia.gpkg", "04_punto_acotado_pt").geometry.values, include_z=True)
    p = p[p[:, 2] > 500]
    e = np.abs(en_raster(c.PROCESADOS / "mdt_50cm.tif", p[:, 0], p[:, 1]) - p[:, 2])
    assert len(p) > 14_000 and np.median(e) < 0.05 and (e < 0.25).mean() > 0.9


def test_los_edificios_sobresalen_del_terreno(fichas):
    """El vuelo ve cada edificio donde lo pone el modelo. Fuera de ellos no se exige: en agua y arboles la superficie falla."""
    g = fichas[(fichas.area >= 50) & (fichas["alto_m"] > 3) & (fichas["fecha"].astype(str) < "2023") & fichas.representative_point().within(c.ambito())]
    p = g.representative_point()
    alto = en_raster(c.PROCESADOS / "mds_50cm.tif", p.x, p.y) - en_raster(c.PROCESADOS / "mdt_50cm.tif", p.x, p.y)
    assert (alto > 2).mean() > 0.985

# --- Edificios -------------------------------------------------------------------------------------------------

def test_ningun_edificio_de_la_cartografia_se_pierde(fichas):
    """El modelo 3D cubre cada edificio oficial, o el edificio sale en la lista de los que faltan."""
    huellas = shapely.make_valid(shapely.force_2d(capa("cartografia.gpkg", "01_edificio_p").geometry.values))
    modelo = shapely.union_all(shapely.make_valid(fichas.geometry.values), grid_size=0.001)
    partes = shapely.get_parts(modelo)
    i, j = shapely.STRtree(partes).query(huellas, predicate="intersects")
    cubierto = np.bincount(i, shapely.area(shapely.intersection(huellas[i], partes[j])), len(huellas)) / shapely.area(huellas)
    faltan = shapely.points([(x["e"], x["n"]) for k in ("sin_modelo_3d", "modelo_3d_parcial") for x in c.lee_resultado("edificios")[k]])
    assert len(huellas) > 5_800
    for g in huellas[cubierto < 0.8]:
        assert shapely.distance(g, faltan).min() < 0.1, shapely.centroid(g).wkt

def test_fichas_de_edificios(fichas):
    assert fichas["id_3d"].is_unique
    raros = {x["id_3d"] for x in c.lee_resultado("edificios")["altura_declarada_imposible"]}
    assert (fichas["altura"] > 0)[~fichas["id_3d"].isin(raros)].all() and (fichas["alto_m"] > 0).mean() > 0.999
    assert (fichas["z_tejado"] > fichas["z_min"]).all()
    nuc = fichas[(fichas["zona"] == "nucleo") & (fichas.area >= 50)]
    assert (nuc["dif_mds"].abs() < 1).mean() > 0.95                                  # tejado municipal frente al vuelo de 2023
    con = nuc[nuc["catastro_pct"] >= 20]
    assert (con["anio_desde"].between(1900, 2026)).mean() > 0.99 and (con["plantas_max"] > 0).mean() > 0.99


def test_el_mapa_de_tejados_cuadra_con_el_modelo_3d(fichas):
    """En el centro de cada edificio, el raster cae entre la base y el punto mas alto del modelo."""
    z_max = capa("edificios.gpkg", "piezas_3d").set_index("id_3d")["z_max"]
    g = fichas[(fichas.area >= 50) & fichas.representative_point().within(c.ambito())]
    p = g.representative_point()
    z = en_raster(c.PROCESADOS / "tejados_1m.tif", p.x, p.y)
    vale = np.isfinite(z)
    assert vale.mean() > 0.99
    arriba = z_max.reindex(g["id_3d"]).values
    assert ((z > g["z_min"].values) & (z <= arriba + 0.05))[vale].mean() > 0.98         # el resto, piezas que montan unas sobre otras


# --- Calles ----------------------------------------------------------------------------------------------------

def test_cada_calle_lleva_un_codigo_vigente():
    registro = set(pd.read_csv(c.AYTO / "callejero" / "viales_vigentes.csv", sep=";", encoding="cp1252", dtype=str)["COD_VIA"].astype(int))
    ejes, portales = capa("calles.gpkg", "ejes"), capa("callejero.gpkg", "portales")
    assert ejes["cod_via"].is_unique and set(ejes["cod_via"]) <= registro
    assert set(portales["cod_via"]) <= registro
    assert (ejes.length > 0).all()


def test_los_portales_caen_junto_a_su_calle():
    """Que codigo y posicion casen: el portal esta cerca del eje que dice."""
    ejes, portales = capa("calles.gpkg", "ejes").set_index("cod_via").geometry, capa("callejero.gpkg", "portales")
    portales = portales[portales["cod_via"].isin(ejes.index)]
    d = shapely.distance(portales.geometry.values, ejes.loc[portales["cod_via"]].values)
    assert np.median(d) < 25 and np.quantile(d, 0.95) < 100


# --- Hitos -----------------------------------------------------------------------------------------------------

def test_hitos(fichas):
    hitos = {h["id"]: h for h in json.loads((c.PROYECTO / "Datos" / "hitos.json").read_text(encoding="utf-8"), parse_constant=lambda v: pytest.fail(f"{v} en hitos.json"))["hitos"]}
    assert set(hitos) == {"intercambiador_aluche", "plaza_aluche", "mercado_las_aguilas", "rafael_finat", "colegio", "parque_aluche", "parque_las_cruces", "a5"}
    portales = capa("callejero.gpkg", "portales")
    piezas = set(capa("edificios.gpkg", "piezas_3d")["id_3d"].astype(str))
    for h in hitos.values():
        e, n, z = h["centro_utm"]
        assert shapely.contains_xy(c.nucleo(), e, n), h["id"]
        assert np.allclose(c.a_unreal(e, n, z), h["centro_unreal_cm"], atol=11), h["id"]                # redondeo a 10 cm
        assert {x["id_3d"] for x in h["edificios"]} <= piezas, h["id"]
        d = h["direccion"]
        if d:
            suyo = portales[(portales["cod_via"] == d["cod_via"]) & (portales["numero"] == d["numero"])]
            assert shapely.distance(suyo.geometry.values, shapely.Point(d["portal_utm"])).min() < 0.1, h["id"]
    assert (hitos["colegio"]["direccion"]["cod_via"], hitos["colegio"]["direccion"]["numero"], hitos["colegio"]["direccion"]["cp"]) == (333000, 50, "28044")
    assert {"12019628", "12019629", "12019630"} <= {x["id_3d"] for x in hitos["intercambiador_aluche"]["edificios"]}      # las marquesinas de los andenes


# --- Licencias de lo que se genera -----------------------------------------------------------------------------

def test_lo_de_openstreetmap_va_aparte():
    """ODbL: ninguna capa municipal lleva datos de OSM y todo lo de OSM esta en su carpeta."""
    for fichero in VECTORES:
        for _, nombre, _, _, campos in tablas(fichero):
            assert ("osm_id" in campos) == fichero.startswith("osm/"), f"{fichero}:{nombre}"
            assert fichero.startswith("osm/") or not any("osm" in x for x in campos), f"{fichero}:{nombre}"
    versionado = (c.PROYECTO / "Datos" / "hitos.json").read_text(encoding="utf-8").lower()
    assert "osm" not in versionado and "openstreetmap" not in versionado and "catastro" not in versionado


def test_resultados_en_json_estricto():
    for p in c.RESULTADOS.glob("*.json"):
        json.loads(p.read_text(encoding="utf-8"), parse_constant=lambda v: pytest.fail(f"{v} en {p.name}"))
