"""Pruebas del mercado, la biblioteca y el colegio, del relieve de las fachadas y de lo que llega a sus celdas."""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import shapely

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI))

import comun as c
import hitos_3d as h
import relieve

CELDAS = c.PROCESADOS / "celdas"
pytestmark = pytest.mark.skipif(not (CELDAS / "O01_S03.lsc").exists(), reason="faltan los paquetes de celda")


def lee(celda: str) -> tuple[dict, bytes, int]:
    b = (CELDAS / f"{celda}.lsc").read_bytes()
    n = struct.unpack("<I", b[4:8])[0]
    return json.loads(b[8:8 + n].decode("utf-8")), b, (8 + n + 15) // 16 * 16


@pytest.fixture(scope="module", params=list(h.HITOS))
def hito(request):
    return request.param, h.construye(request.param)


def test_los_sitios_de_viaje_estan_libres():
    """A cada sitio del mapa se llega de pie y sin coches, arboles ni muebles encima."""
    import json
    filas = [x.split(";") for x in (c.PROYECTO / "Content/LatinaSur/Generado/Datos/sitios.csv").read_text(encoding="utf-8").splitlines()]
    assert len(filas) == 9
    p = np.array([[float(v) for v in f[1:4]] for f in filas])
    for celda in c.celdas().celda if "celda" in c.celdas().columns else c.celdas().index:
        for ruta in (c.PROCESADOS / "celdas").glob(f"{celda}*.lsc"):
            b = ruta.read_bytes()
            n = int(np.frombuffer(b, "<u4", 1, 4)[0])
            indice, inicio = json.loads(b[8:8 + n]), (8 + n + 15) // 16 * 16
            for x in indice["instancias"]:
                if x["tipo"] in ("Relieve", "Genero", "Vallas") or "suelo" in x["modelo"]:
                    continue
                q = np.frombuffer(b, "<f4", x["copias"] * 10, inicio + x["inicio"]).reshape(-1, 10)[:, :3]
                lejos = 260 if x["tipo"] == "Coches" else 55
                for f, a in zip(filas, p):
                    d = np.hypot(*(q[:, :2] - a[:2]).T)
                    assert not ((d < lejos) & (abs(q[:, 2] - a[2]) < 250)).any(), (f[0], celda, x["tipo"], x["modelo"], float(d.min()))


def test_el_interior_cabe_en_la_planta_oficial():
    for nombre, (i, _) in h.HITOS.items():
        assert shapely.difference(h.interiores()[nombre], shapely.buffer(h._planta(i), .05)).area < .5, nombre


def test_ocupa_su_sitio_y_no_pasa_de_la_altura_oficial(hito):
    nombre, o = hito
    v = o.funde()[0]
    planta = h._planta(h.HITOS[nombre][0])
    alto = pd.read_csv(c.PROCESADOS / "piezas_malla.csv").query("id_3d == @i", local_dict={"i": h.HITOS[nombre][0]}).z_max.max()
    cerca = v[shapely.distance(planta, shapely.points(v[:, :2])) < .05]
    assert np.ptp(cerca[:, 0]) > .9 * (planta.bounds[2] - planta.bounds[0]) or nombre == "colegio"
    assert v[:, 2].max() < alto + 1.0


def test_todo_el_mobiliario_existe(hito):
    nombre, o = hito
    modelos = {m["nombre"].removeprefix("SM_") for m in lee("modelos")[0]["mallas"]}
    assert {x[1] for x in o.muebles} <= modelos


def test_la_gente_y_los_muebles_estan_dentro(hito):
    nombre, o = hito
    zona = shapely.buffer(h._planta(h.HITOS[nombre][0]), .3)
    g = np.array([x[:2] for x in o.gente], float)
    assert shapely.contains(zona, shapely.points(g)).all()


def test_rotulos_inventados():
    """Ni el nombre real del colegio ni marcas conocidas."""
    sin_cabecera = lambda f: (AQUI / f).read_text(encoding="utf-8").split('"""', 2)[2]
    texto = " ".join(re.findall(r'"([^"]*)"', "".join(map(sin_cabecera, ("hitos_3d.py", "comercial.py", "estacion.py", "cercanias.py", "modelos_metro.py"))) + (AQUI / "modelos_fachada.py").read_text(encoding="utf-8"))).lower()
    for x in ("la salle", "lasalle", "mercadona", "carrefour", "ahorram", "lidl", "aldi", "supersol", "alcampo", "bbva", "santander", "caixa", "movistar", "vodafone", "coca-cola", "mahou", "renfe", "adif", "emt"):
        assert not re.search(rf"\b{x}", texto), x


def test_las_celdas_llevan_edificio_luces_y_hueco_en_el_suelo():
    for nombre, celda in h.celdas_de().items():
        d, b, i0 = lee(celda)
        nombres = {m["nombre"] for m in d["mallas"]}
        assert {f"SM_Hito_{nombre}", f"SM_Hito_{nombre}_Cristal", f"SM_Edif_{h.HITOS[nombre][0]}"} <= nombres
        assert d["luces"] and all(len(x) == 11 for x in d["luces"])
        zona = shapely.buffer(h.interiores()[nombre], -.5)
        x0, y0, x1, y1 = zona.bounds
        p = np.stack(np.meshgrid(np.arange(x0, x1, 1.0), np.arange(y0, y1, 1.0)), -1).reshape(-1, 2)
        p = p[shapely.contains(zona, shapely.points(p))]
        q = np.column_stack(c.a_unreal(p[:, 0], p[:, 1], np.zeros(len(p))))[:, :2]
        for m in d["mallas"]:
            if m["tipo"] == "suelo":
                v = np.frombuffer(b, "<f4", m["vertices"] * 3, i0 + m["inicio"]).reshape(-1, 3)[:, :2] + np.array(m["origen"])[:2]
                f = np.frombuffer(b, "<i4", m["triangulos"] * 3, i0 + m["inicio"] + m["vertices"] * (24 + 8 * m["uvs"] + 4)).reshape(-1, 3)
                t = shapely.STRtree(shapely.polygons(v[f]))
                assert not len(t.query(shapely.points(q), "within")[0]), (nombre, m["nombre"])


def _mallas(celdas, pasa=lambda m: True):
    """Triangulos de unas celdas ya empaquetadas, en metros."""
    for celda in celdas:
        for ruta in CELDAS.glob(f"{celda}*.lsc"):
            d, b, i0 = lee(ruta.stem)
            for m in filter(pasa, d["mallas"]):
                v = np.frombuffer(b, "<f4", m["vertices"] * 3, i0 + m["inicio"]).reshape(-1, 3) + np.array(m["origen"])
                f = np.frombuffer(b, "<i4", m["triangulos"] * 3, i0 + m["inicio"] + m["vertices"] * (24 + 8 * m["uvs"] + 4)).reshape(-1, 3)
                yield np.stack(c.a_utm(*v.T), 1)[f]


def anda(t: np.ndarray, camino, z: float, a_eje, paso: float = .12) -> float:
    """Una persona de 1,84 y 68 cm de ancho hace un camino, en los ejes que da a_eje: hay suelo bajo los pies y nada le corta el paso. Devuelve la altura final."""
    q = np.concatenate([a_eje(t[..., :2].reshape(-1, 2)).reshape(-1, 3, 2), t[..., 2:]], 2)
    lo, hi = q.min(1), q.max(1)
    plana = np.abs(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, 2]) > 1e-5
    p = np.concatenate([np.linspace(a, b, max(2, int(np.hypot(*np.subtract(b, a)) / paso))) for a, b in zip(camino[:-1], camino[1:])])
    for x in p:
        k = np.flatnonzero(plana & (lo[:, :2] <= x).all(1) & (hi[:, :2] >= x).all(1) & (lo[:, 2] < z + .5) & (hi[:, 2] > z - 1))
        a, b, d = q[k, 0], q[k, 1], q[k, 2]
        n = np.cross(b - a, d - a)
        cruz = lambda u, w: (w[:, 0] - u[:, 0]) * (x[1] - u[:, 1]) - (w[:, 1] - u[:, 1]) * (x[0] - u[:, 0])
        s = np.stack([cruz(a, b), cruz(b, d), cruz(d, a)], 1)
        en = (s >= -1e-9).all(1) | (s <= 1e-9).all(1)
        h = a[:, 2] - (n[:, 0] * (x[0] - a[:, 0]) + n[:, 1] * (x[1] - a[:, 1])) / n[:, 2]
        h = h[en & (h < z + .46) & (h > z - .8)]
        assert len(h), f"sin suelo en {x.round(2)}, a {z:.2f}"
        z = float(h.max())
        choca = (lo < (x[0] + .34, x[1] + .34, z + 1.84)).all(1) & (hi > (x[0] - .34, x[1] - .34, z + .47)).all(1)
        if choca.any():                          # de lo que cae cerca, lo que de verdad se le echa encima
            q1 = q[choca]
            toca = shapely.distance(shapely.convex_hull(shapely.multipoints([shapely.points(u[:, :2]) for u in q1])), shapely.Point(x)) < .34
            assert not toca.any(), f"tropieza en {x.round(2)}, a {z:.2f}: {q1[toca][0].round(2).tolist()}"
    return z


def test_el_centro_comercial_se_recorre():
    """De la plaza a la galeria por la calle cubierta, escaleras arriba y vuelta por la pasarela; y se entra en cuatro tiendas."""
    k = h.comercial
    t = np.concatenate(list(_mallas(("E00_S00", "E01_S00"))))
    eje = lambda p: np.stack([(p - k.CALLE.p) @ k.CALLE.t, (p - k.CALLE.p) @ k.CALLE.n], 1)
    m = eje(t.mean(1)[:, :2])
    t = t[(m[:, 0] > -20) & (m[:, 0] < 84) & (m[:, 1] > -8) & (m[:, 1] < 20)]
    medio = 11.86 / 2
    z = anda(t, [(-12, 5.8), (-1.5, 5.8), (1, 3.0), (49.5, 3.0), (51, medio), (54.5, medio), (57, 3.4), (67.5, 3.4), (69, medio), (78.5, medio), (78.5, 1.0), (54, 1.0)], 667.4, eje)
    assert abs(z - (k.SUELO + 4.55)) < .02


@pytest.mark.parametrize("lado", [0, 1])
def test_a_los_andenes_de_cercanias_se_baja_desde_la_plaza(lado):
    """Escalera de la plaza, puertas, vestibulo, tornos, escalera y anden entero, hasta el final."""
    k, v = h.cercanias, h.aluche.v
    eje = lambda p: np.stack(v.local(*p.T), 1)
    t = np.concatenate(list(_mallas(("E01_S00",))))
    m = eje(t.mean(1)[:, :2])
    t = t[(m[:, 0] > 90) & (m[:, 0] < 138) & (m[:, 1] > 15) & (m[:, 1] < 136)]
    x = sum(k.ESCALERAS[lado]) / 2
    anden = lambda d: (float(k.pared(lado, d) + (2.4, -2.4)[lado]), d)
    z = anda(t, [(95.5, 31), (103.5, 31), (116.8, 32.7), (119.9, 31.6), (124, 31.6), (126.82, 34.5), (126.82, 39.4), (x, 39.4), (x, 49.6), anden(56), anden(90), anden(129)], v.PLAZA, eje)
    assert abs(z - k.ANDEN) < .02


def test_la_estacion_de_cercanias_no_asoma_a_la_calle():
    """Todo queda por debajo de la acera, salvo la bajada, que es de estacion.py."""
    import malla_suelo as ms
    p = h.cercanias.obra().funde()[0]
    caja = (*(p[:, :2].min(0) - 2), *(p[:, :2].max(0) + 2))
    z = ms.Raster("alturas_suelo_50cm.tif", caja).del_suelo(ms.Raster("clases_50cm.tif", caja, 1), *p[:, :2].T)
    assert (z - p[:, 2]).min() > .05


def test_los_rotulos_del_centro_comercial_no_se_repiten():
    k = h.comercial
    nombres = [x[0] for g in (k.SOPORTAL, k.NORTE, k.SUR, k.DENTRO) for x in g] + list(k.ARRIBA)
    assert len(set(nombres)) == len(nombres) == 44


def test_la_biblioteca_se_cruza_de_puerta_a_puerta():
    """Se entra por la puerta del norte, se cruza el vestibulo curvo, se baja a la sala y se sale por el sur."""
    v = h.construye("biblioteca").funde()
    t = v[0][v[4]]
    o = np.array(h.B) + (-8.2, -3.5)
    ll, ff = np.array((-.701, .713)), np.array((.713, .701))
    eje = lambda p: np.stack([(p - o) @ -ll + 12, (p - o) @ ff], 1)
    utm = lambda *q: eje(np.array(q, float) + (434000, 4470000))
    cama = utm((684.50, 155.55), (684.74, 154.75), (686.0, 147.5), (686.1, 137.4), (689.4, 134.2), (694.4, 132.0))
    z = anda(t, [*cama, (12, 5), (12, 8)], 674.1, eje)
    assert abs(z - (673.95 - .78)) < .02
    z = anda(t, [(9.5, 1.0), (10.4, -1.6), *utm((692.3, 130.8), (692.95, 128.7), (693.2, 127.75))], 673.95, eje)
    assert abs(z - 673.95) < .2


def test_sorteo_de_32_bits():
    """El mismo pcg3d, hecho con enteros de Python."""
    M = 0xFFFFFFFF
    def uno(*v):
        v = [(a * 1664525 + 1013904223) & M for a in v]
        for k in range(2):
            v[0] = (v[0] + v[1] * v[2]) & M
            v[1] = (v[1] + v[2] * v[0]) & M
            v[2] = (v[2] + v[0] * v[1]) & M
            if k == 0:
                v = [a ^ (a >> 16) for a in v]
        return [(a & 0xFFFF) / 65536 for a in v]
    r = np.random.default_rng(1).integers(0, 5000, (200, 3))
    assert np.array_equal(np.array([uno(*map(int, x)) for x in r]).T, relieve.sorteo(*r.T))


def test_el_relieve_esta_pegado_a_las_fachadas():
    t = pd.read_pickle(relieve.SALIDA).sample(4000, random_state=3)
    import geopandas as gpd
    g = gpd.read_file(c.PROCESADOS / "edificios.gpkg", columns=[]).geometry.values
    bordes = shapely.STRtree(shapely.boundary(shapely.force_2d(shapely.get_parts(g))))
    _, d = bordes.query_nearest(shapely.points(t.e, t.n), return_distance=True, all_matches=False)
    assert (d < .15).mean() > .97
    todo = pd.read_pickle(relieve.SALIDA)
    for i in h.A_MANO:                           # y ninguno en las paredes hechas a mano
        cerca = todo[(shapely.distance(h.rehechas(i)[0], shapely.points(todo.e, todo.n)) < .05)]
        assert len(cerca) < 6, i
