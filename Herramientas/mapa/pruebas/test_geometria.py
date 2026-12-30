"""Pruebas de la geometria del juego: terreno, muros, calles pintadas, copias y paquetes de las celdas.

Uso:  conda run -n latinasur --no-capture-output python -I -m pytest -q -p no:cacheprovider Herramientas/mapa/pruebas/test_geometria.py

Miran los ficheros que Unreal va a leer, no los resumenes que escribe cada script. Lo que ya esta dentro de Unreal lo mide mide_mapa.py.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import comun as c
import cercanias
import estacion
import hitos_3d
import viaducto
from clases_suelo import CARTO, CLASES
from malla_suelo import Raster
from membrana import superficie

CELDAS = c.celdas().set_index("celda")
CARPETA = c.PROCESADOS / "celdas"
DE_OSM = {"Semaforos", "Senales", "Paradas", "Vias"}


def abre(ruta: Path) -> tuple[dict, bytes]:
    b = ruta.read_bytes()
    assert b[:4] == b"LSC1", ruta.name
    n = int(np.frombuffer(b, "<u4", 1, 4)[0])
    return json.loads(b[8:8 + n]), b[-(-(8 + n) // 16) * 16:]


DE_EDIFICIO = {"Relieve", "Interior", "Genero"}      # siguen a su edificio, que puede salirse de la celda, y no se apoyan en la calle


def repasa(celda: str) -> dict:
    """Todo lo que se puede comprobar de una celda leyendo sus dos paquetes."""
    x0, y0, x1, y1 = CELDAS.geometry.loc[celda].bounds
    fallos, nombres, ids, cuenta, modelos, copias, suelo, triangulos, pintura = [], [], [], {}, set(), [], 0.0, 0, np.zeros(2, int)
    amplia = (x0 - 4, y0 - 4, x1 + 4, y1 + 4)
    clases, alturas = Raster("clases_50cm.tif", amplia, 1), Raster("alturas_suelo_50cm.tif", amplia)
    clase = lambda e, n: np.array(CLASES)[clases.cerca(np.asarray(e, float), np.asarray(n, float)).astype(int)]
    tipos = {}
    for sufijo in ("", "_osm"):
        indice, datos = abre(CARPETA / f"{celda}{sufijo}.lsc")
        tipos[sufijo] = {x["tipo"] for x in indice["instancias"]}
        if indice["celda"] != celda:
            fallos.append("el paquete es de otra celda")
        for m in indice["mallas"]:
            i, nv, nt = m["inicio"], m["vertices"], m["triangulos"]
            v = np.frombuffer(datos, "<f4", nv * 3, i).reshape(-1, 3).astype(float) + m["origen"]
            normal = np.frombuffer(datos, "<f4", nv * 3, i + nv * 12).reshape(-1, 3)
            uv = np.frombuffer(datos, "<f4", nv * 2 * m["uvs"], i + nv * 24)
            k = i + nv * (24 + 8 * m["uvs"]) + nv * 4
            caras = np.frombuffer(datos, "<i4", nt * 3, k).reshape(-1, 3)
            material = np.frombuffer(datos, "u1", nt, k + nt * 12)
            nombres.append(m["nombre"])
            ids += m["datos"].get("ids", [])
            triangulos += nt
            if not (np.isfinite(v).all() and np.isfinite(normal).all() and np.isfinite(uv).all()):
                fallos.append(f"{m['nombre']}: valores que no son numeros")
            if caras.min() < 0 or caras.max() >= nv or material.max() >= len(m["materiales"]):
                fallos.append(f"{m['nombre']}: indices fuera de sitio")
            if abs(np.linalg.norm(normal, axis=1) - 1).max() > .01:
                fallos.append(f"{m['nombre']}: normales sin normalizar")
            e, n, h = c.a_utm(*v.T)
            # un edificio va entero en la celda de su centro y puede salirse; el suelo, no
            holgura = .02 if m["tipo"] == "suelo" else 200 if m["tipo"] in ("edificio", "margen", "piezas", "hito") else 1.5
            if e.min() < x0 - holgura or e.max() > x1 + holgura or n.min() < y0 - holgura or n.max() > y1 + holgura or h.min() < 560 or h.max() > 860:
                fallos.append(f"{m['nombre']}: se sale de su celda")
            if m["tipo"] == "suelo":
                t = np.stack([e, n], 1)[caras]
                area = ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 1, 1] - t[:, 0, 1]) * (t[:, 2, 0] - t[:, 0, 0])) / 2
                suelo += area.sum()
            if m["tipo"] == "marcas":
                k = np.isin(clase(e[caras].mean(1), n[caras].mean(1)), ["calzada", "asfalto", "bici", "vado"])
                pintura += (k.sum(), len(k))
        for x in indice["instancias"]:
            f = np.frombuffer(datos, "<f4", x["copias"] * 10, x["inicio"]).reshape(-1, 10).astype(float)
            modelos.add(x["modelo"])
            cuenta[x["tipo"]] = cuenta.get(x["tipo"], 0) + x["copias"]
            if not np.isfinite(f).all() or (np.abs(f[:, 5:8]) < .015).any() or (np.abs(f[:, 5:8]) > 12).any():
                fallos.append(f"{x['modelo']}: copia con tamano imposible")
            e, n, h = c.a_utm(*f[:, :3].T)
            holgura = 200 if x["tipo"] in DE_EDIFICIO else 3
            if e.min() < x0 - holgura or e.max() > x1 + holgura or n.min() < y0 - holgura or n.max() > y1 + holgura:
                fallos.append(f"{x['modelo']}: copia fuera de su celda")
            copias.append(pd.DataFrame({"tipo": x["tipo"], "modelo": x["modelo"], "e": e, "n": n, "h": h}))
    copias = pd.concat(copias, ignore_index=True) if copias else pd.DataFrame(columns=["tipo", "modelo", "e", "n", "h"])
    if len(copias):
        copias["sobre"] = copias.h - alturas.del_suelo(clases, copias.e.to_numpy(float), copias.n.to_numpy(float))
        copias["clase"] = clase(copias.e, copias.n)
    return {"celda": celda, "fallos": fallos, "nombres": nombres, "ids": ids, "pintura": pintura, "cuenta": cuenta, "modelos": modelos, "copias": copias, "suelo": suelo, "tipos": tipos, "triangulos": triangulos}


@pytest.fixture(scope="session")
def paquetes() -> list[dict]:
    with cf.ThreadPoolExecutor(6) as grupo:
        return list(grupo.map(repasa, CELDAS.index))


@pytest.fixture(scope="session")
def copias(paquetes) -> pd.DataFrame:
    return pd.concat([x["copias"] for x in paquetes if len(x["copias"])], ignore_index=True)


# --- Terreno --------------------------------------------------------------------------------------------------

def test_la_membrana_respeta_lo_medido_y_no_cruza_los_muros():
    """Dos bancales separados por un muro: cada lado se queda con su altura aunque solo se conozca un punto."""
    v, peso = np.full((64, 64), np.nan, np.float32), np.zeros((64, 64), np.float32)
    v[10, 10], v[50, 50], peso[10, 10], peso[50, 50] = 600, 604, 100, 100
    der, aba = np.zeros((64, 64), bool), np.zeros((64, 64), bool)
    aba[31, :] = True
    fuera, todo = np.zeros((64, 64), bool), np.ones((64, 64), bool)
    with cf.ProcessPoolExecutor(1) as grupo:
        z = superficie(grupo, np.full((64, 64), 602, np.float32), v, peso, der, aba, fuera, todo)
    assert np.abs(z[:31] - 600).max() < .05 and np.abs(z[33:] - 604).max() < .05


def test_el_terreno_pasa_por_los_puntos_de_campo():
    p = shapely.get_coordinates(gpd.read_file(c.PROCESADOS / CARTO, layer="04_punto_campo_pt").geometry.values, include_z=True)
    caja = (p[:, 0].min() - 2, p[:, 1].min() - 2, p[:, 0].max() + 2, p[:, 1].max() + 2)
    d = np.abs(Raster("terreno_50cm.tif", caja, 1, np.float32).lee(p[:, 0], p[:, 1], 0) - p[:, 2])
    visto = Raster("suelo_visto_50cm.tif", caja, 1, np.uint8).cerca(p[:, 0], p[:, 1]) > 0
    assert np.percentile(d[visto], 95) < .30 and np.percentile(d, 95) < .50
    assert (d[visto] > 1).mean() < .002


def test_los_muros_son_todos_los_de_la_cartografia():
    m = gpd.read_file(c.PROCESADOS / "cerramientos.gpkg", layer="muros")
    for capa, clase in (("01_muro_contencion_l", "contencion"), ("01_muro_pared_tapia_l", "tapia")):
        g = shapely.force_2d(gpd.read_file(c.PROCESADOS / CARTO, layer=capa).geometry.values)
        mios = shapely.force_2d(m[m.clase == clase].geometry.values)
        # las lineas que vienen repetidas en dos hojas cuentan una vez: se compara lo que tapan, no los metros
        tapan = [shapely.union_all(shapely.buffer(x, .3)) for x in (mios, g[shapely.length(g) > .3])]
        # los petos y los andenes del viaducto de Aluche estan dibujados como muros, pero no bajan a la plaza: los pone estacion.py
        assert shapely.intersection(tapan[0], viaducto.tablero()).area < 1
        a, b = (shapely.difference(x, viaducto.tablero().buffer(1.6)).area for x in tapan)
        assert a == pytest.approx(b, rel=.002), capa
    z = shapely.get_coordinates(m.geometry.values, include_z=True)[:, 2]
    assert np.isfinite(z).all() and z.min() > 560


# --- Paquetes ---------------------------------------------------------------------------------------------------

def test_estan_todas_las_celdas_y_sus_datos_son_sanos(paquetes):
    assert len(paquetes) == len(CELDAS) == 206
    assert not [f"{x['celda']}: {f}" for x in paquetes for f in x["fallos"]]


def test_ninguna_malla_se_repite(paquetes):
    n = pd.Series([n for x in paquetes for n in x["nombres"]])
    assert not n[n.duplicated()].tolist()


def test_el_suelo_no_tiene_agujeros_ni_se_solapa(paquetes):
    """En planta, los triangulos del suelo suman justo la superficie de la celda, menos los edificios con interior, que llevan su propio suelo.
    Lo de debajo de los puentes se mide en Unreal."""
    dentro = {k: sum(shapely.intersection(g, CELDAS.geometry.loc[k]).area for g in hitos_3d.sin_terreno().values()) for k in CELDAS.index}
    mal = {x["celda"]: round(x["suelo"] - c.LADO_CELDA ** 2 + dentro[x["celda"]], 1) for x in paquetes if abs(x["suelo"] - c.LADO_CELDA ** 2 + dentro[x["celda"]]) > 2}
    assert not mal


def test_cada_edificio_esta_una_vez(paquetes):
    """Los de los barrios, cada uno en su malla; los del margen y los que estaban en obras, fundidos por baldosas."""
    fichas = gpd.read_file(c.PROCESADOS / "fichas_edificios.gpkg", layer="fichas")
    solos = [int(n.removeprefix("SM_Edif_")) for x in paquetes for n in x["nombres"] if re.fullmatch(r"SM_Edif_\d+", n)]
    juntos = [i for x in paquetes for i in x["ids"] if i > 0]
    assert len(solos) == len(set(solos)) and not set(solos) & set(juntos)
    aparte = set(estacion.PIEZAS)             # el modelo municipal trae la estacion deformada: va hecha entera en estacion.py
    assert set(fichas.id_3d.astype(int)) - aparte <= set(solos) | set(juntos)
    assert set(fichas[(fichas.zona == "nucleo") & ~fichas.capa.str.contains("CONSTRUCCION")].id_3d.astype(int)) - aparte <= set(solos)


def test_lo_de_openstreetmap_va_en_su_paquete(paquetes):
    for x in paquetes:
        muebles = {"Interior", "Mobiliario"} if x["celda"] == cercanias.CELDA else set()       # los de la estacion de Cercanias, que va donde dice OpenStreetMap
        assert x["tipos"]["_osm"] <= DE_OSM | muebles and not x["tipos"][""] & DE_OSM, x["celda"]


def test_todo_modelo_que_se_usa_existe(paquetes):
    indice, _ = abre(CARPETA / "modelos.lsc")
    hay = {m["nombre"].removeprefix("SM_") for m in indice["mallas"]}
    assert set().union(*(x["modelos"] for x in paquetes)) <= hay


# Piezas de coches y avionetas, particulas y senales: el juego las coloca, no apoyan en el suelo
SUELTAS = r"SM_(coche_\w+_(caja|volante|rueda\w*|puerta\w*|faros|pilotos)|rueda\w*|avion_\w+_helice|disco_helice|luz_\w+|traza|mota_\w+|tren_\w+|cerca_(?!poste)\w+|lluvia|aro|letrero\w*|azulejo|marca|gorra|paracaidas|humo|sirena\w*)"


def test_los_modelos_apoyan_en_el_suelo(copias):
    indice, datos = abre(CARPETA / "modelos.lsc")
    colgados = {"SM_" + x for x in copias.modelo[copias.tipo.isin(DE_EDIFICIO)].unique()} | {"SM_Horizonte", "SM_semaforo_coches", "SM_semaforo_peatones"}      # los semaforos cuelgan de su poste
    for m in indice["mallas"]:
        if m["nombre"] in colgados or m["nombre"].startswith(("SM_bici_", "SM_moto_", "SM_rel_")) or re.fullmatch(SUELTAS, m["nombre"]):          # las piezas de la bici y de la moto se montan en el juego
            continue
        z = np.frombuffer(datos, "<f4", m["vertices"] * 3, m["inicio"]).reshape(-1, 3)[:, 2]
        assert -120 < z.min() < 12 and 4 < z.max() < 1900, m["nombre"]


def test_los_faros_y_los_pilotos_van_en_su_coche():
    """El cristal encendido se pone encima del coche: tiene que caer dentro de su caja, delante el de los faros y detras el de los pilotos."""
    indice, datos = abre(CARPETA / "modelos.lsc")
    malla = {m["nombre"]: np.frombuffer(datos, "<f4", m["vertices"] * 3, m["inicio"]).reshape(-1, 3) for m in indice["mallas"] if m["nombre"].startswith("SM_coche_")}
    con = [n.removesuffix("_faros") for n in malla if n.endswith("_faros")]
    assert len(con) == 6                                                        # todos menos el autobus, que lleva los suyos
    for n in con:
        coche = malla[n]
        for pieza, lado in (("_faros", 1), ("_pilotos", -1)):
            p = malla[n + pieza]
            assert (p.min(0) > coche.min(0) - 3).all() and (p.max(0) < coche.max(0) + 3).all(), n + pieza
            assert (p[:, 0] * lado > coche[:, 0].max() * .5).all(), n + pieza
            assert p[:, 1].min() < -20 and p[:, 1].max() > 20, n + pieza          # uno a cada lado


# --- Lo que hay en la calle ---------------------------------------------------------------------------------------

def en_la_calzada(p: np.ndarray, tope: float) -> tuple[np.ndarray, np.ndarray]:
    """Que puntos del inventario pisan la calzada, y cuales a mas de 'tope' metros de su borde: luces colgadas de un tablero o puntos mal situados."""
    s = Raster("clases_50cm.tif", (*(p.min(0) - 5), *(p.max(0) + 5)), 1)
    clase, via = s.cerca(*p.T), [k for k, v in enumerate(CLASES) if v in ("calzada", "asfalto", "vado", "bordillo")]
    s.m = (ndimage.distance_transform_edt(np.isin(s.m[0], via)) * .5)[None]
    return np.isin(clase, via), (clase == CLASES.index("calzada")) & (s.cerca(*p.T) > tope)


@pytest.mark.parametrize("capa,tipo,tope", [("farolas", "Alumbrado", 1.5), ("bancos", "Bancos", 1.5), ("papeleras", "Papeleras", 1.5), ("mesas", "Mesas", 1.5), ("fuentes_beber", "Fuentes", 99), ("contenedores", "Contenedores", 3.0), ("arbolado", "Arbolado", 1.5)])
def test_estan_todos_los_del_inventario(paquetes, copias, capa, tipo, tope):
    p = shapely.get_coordinates(gpd.read_file(c.PROCESADOS / "mobiliario.gpkg", layer=capa).geometry.values)
    mios = copias[copias.tipo == tipo]
    assert sum(x["cuenta"].get(tipo, 0) for x in paquetes) == len(mios)
    d = shapely.STRtree(shapely.points(mios.e.to_numpy(float), mios.n.to_numpy(float))).query_nearest(shapely.points(p), return_distance=True, all_matches=False)[1]
    # Solo falta lo que caeria en plena calzada, que es donde no puede estar. Lo que la pisa se arrima a la acera de al lado, a 6 m como mucho. El resto esta en su punto,
    # menos los contenedores que se solapaban y las papeleras de la estacion, que se separan un poco
    pisa, medio = en_la_calzada(p, tope)
    assert d[~medio].max() < 6.2 and (d[~pisa] < .05).mean() > (.5 if capa == "contenedores" else .998) and d[~pisa].max() < 3.5
    assert len(p) - len(mios) <= medio.sum() < .025 * len(p) + 1


def test_los_arboles_son_los_del_inventario_y_los_de_la_cartografia(copias):
    a = gpd.read_file(c.PROCESADOS / "mobiliario.gpkg", layer="arbolado")
    assert (copias.tipo == "Arbolado").sum() > len(a)          # los de los parques y patios solo salen en la cartografia


def test_las_copias_apoyan_en_el_suelo(copias):
    d = copias[~copias.tipo.isin(["Vias", "Coches", "Vallas", "Piedras", "Surtidores", *DE_EDIFICIO])]
    s, lado = viaducto.local(d.e.astype(float), d.n.astype(float))
    anden = viaducto.encima(s, lado) & (np.abs(d.h.astype(float) - viaducto.cota(s) - viaducto.ANDEN) < .02)          # las papeleras del anden de Aluche estan en alto
    assert 0 < anden.sum() < 12
    abajo = (d.h.astype(float) < cercanias.TECHO) & np.asarray((s > 110) & (s < 136) & (lado > 28) & (lado < cercanias.FONDO))              # y los muebles de Cercanias, bajo tierra
    assert 4 < abajo.sum() < 40
    d = d[~anden & ~abajo].sobre.astype(float)
    assert np.abs(d).max() < .15 and (np.abs(d) > .02).mean() < .001
    # las piedras del lago van un poco enterradas y el chorro sale de la lamina de agua, por debajo de la orilla
    assert copias[copias.tipo == "Piedras"].sobre.astype(float).between(-.15, 0).all()
    assert copias[copias.tipo == "Surtidores"].sobre.astype(float).between(-1.2, 0).all()
    # los coches se asientan sobre la pendiente media de sus dos ejes y las vallas, sobre su muro si lo hay
    assert np.abs(copias[copias.tipo == "Coches"].sobre.astype(float)).quantile(.99) < .25
    assert copias[copias.tipo == "Vallas"].sobre.astype(float).between(-.6, 4).mean() > .99


def test_los_coches_aparcados_estan_en_la_calzada(copias):
    k = copias[copias.tipo == "Coches"]
    assert len(k) > 5000 and k.clase.isin(["calzada", "asfalto"]).mean() > .98


def test_las_marcas_viales_estan_en_la_calzada(paquetes):
    bien, todas = sum(x["pintura"] for x in paquetes)
    assert todas > 50000 and bien / todas > .97


def test_la_ruta_pisa_siempre_suelo_transitable():
    for f, km in (("ruta.csv", 15), ("ruta_hitos.csv", 2.5)):
        r = np.loadtxt(c.PROCESADOS / "osm" / f, delimiter=",")
        e, n, h = c.a_utm(*r[:, :3].T)
        caja = (e.min() - 2, n.min() - 2, e.max() + 2, n.max() + 2)
        clases, alturas = Raster("clases_50cm.tif", caja, 1, np.uint8), Raster("alturas_suelo_50cm.tif", caja, None, np.float32)
        assert np.hypot(np.diff(e), np.diff(n)).sum() > km * 1000 and np.hypot(np.diff(e), np.diff(n)).max() < 60
        assert (np.abs(h - alturas.del_suelo(clases, e, n)) > .5).mean() < .002        # la ruta va suavizada y cruza bajo la estacion
        assert (np.array(CLASES)[clases.cerca(e, n).astype(int)] == "edificio").mean() < .001


def test_el_origen_de_las_fotos_es_el_del_juego():
    t = (c.PROYECTO / "Herramientas" / "unreal" / "fotos.py").read_text(encoding="utf-8")
    assert tuple(float(x) for x in re.search(r"^E0, N0, H0 = ([\d.]+), ([\d.]+), ([\d.]+)", t, re.M).groups()) == c.origen()
