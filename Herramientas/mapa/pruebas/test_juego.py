"""Lo que el juego pone encima del barrio: lugares de los encargos, rutas, avionetas, coches y sonidos."""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import shapely
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aerodromo
import comun as c
import hitos_3d
import malla_suelo as ms
import modelos_aviones
import modelos_coches
import modelos_juego
from clases_suelo import CLASES
from formas import Cuerpo
from modelos import MODELOS

DATOS = c.PROYECTO / "Content/LatinaSur/Generado/Datos"
CODIGO = c.PROYECTO / "Source/LatinaSur/Private/Juego"
SONIDO = c.PROCESADOS / "sonido"


def lugares() -> dict:
    return {f[0]: (f[1], *map(float, f[2:6])) for f in csv.reader(open(DATOS / "lugares.csv", encoding="utf-8"), delimiter=";") if f}


def rutas() -> dict:
    return {f[0]: np.array([[float(v) for v in p.split()] for p in f[1:]]) for f in csv.reader(open(DATOS / "rutas.csv", encoding="utf-8"), delimiter=";") if f}


def a_metros(p: np.ndarray) -> np.ndarray:
    cero = np.array(c.a_unreal(0.0, 0.0, 0.0), float)            # donde cae el origen de las coordenadas oficiales
    return np.column_stack([(p[:, 0] - cero[0]) / 100, (cero[1] - p[:, 1]) / 100, (p[:, 2] - cero[2]) / 100])


def clase_y_cota(p: np.ndarray):
    caja = (*(p[:, :2].min(0) - 5), *(p[:, :2].max(0) + 5))
    clases = ms.Raster("clases_50cm.tif", caja, 1)
    return clases, ms.Raster("alturas_suelo_50cm.tif", caja).del_suelo(clases, *p[:, :2].T)


def test_los_encargos_piden_lugares_y_rutas_que_existen():
    texto = (CODIGO / "LatinaSurHistoria.cpp").read_text(encoding="utf-8")
    pedidos = set(re.findall(r'TEXT\("(?:Ve |Lleva|Rearma|Quítate|Súbete|Coge|Recoge|Reparte|Haz|Pasa|Rodea|Da |Baja|Despega|Aterriza|Deja|Vuelve|Abre|Sigue)[^"]*"\), TEXT\("([a-z_0-9]+)"\)', texto))
    assert len(pedidos) > 20
    assert not pedidos - set(lugares()) - set(rutas())


def test_los_lugares_estan_en_el_suelo_y_dentro_del_mapa():
    l = lugares()
    p = a_metros(np.array([v[1:4] for v in l.values()]))
    assert shapely.contains_xy(shapely.union_all(c.celdas().geometry.values), *p[:, :2].T).all()
    clases, z = clase_y_cota(p)
    z = np.where([k == "cerca_aluche" for k in l], hitos_3d.cercanias.PISO, z)       # el vestibulo de Cercanias va bajo tierra
    malos = [k for k, a, b in zip(l, p[:, 2], z) if abs(a - b) > .35]
    assert not malos, malos


def test_nadie_empieza_dentro_de_un_edificio():
    """Salvo en los que tienen interior: la frutería de Loli está dentro del mercado."""
    l = lugares()
    p = a_metros(np.array([v[1:4] for v in l.values()]))
    clases, _ = clase_y_cota(p)
    abiertos = shapely.contains_xy(shapely.union_all(list(hitos_3d.interiores().values())), *p[:, :2].T)
    dentro = [k for k, x, bien in zip(l, clases.cerca(*p[:, :2].T), abiertos) if x == CLASES.index("edificio") and not bien]
    assert not dentro, dentro


def test_a_los_encargos_se_llega_desde_la_calle():
    """Ni el taller ni los puntos de partida pueden quedar en un jardin o un patio cerrado."""
    import lugares as l
    b = c.celdas().total_bounds
    clases = ms.Raster("clases_50cm.tif", tuple(b), 1)
    libre = l.de_la_calle(clases)
    q = {k: v[1:3] for k, v in lugares().items() if not k.startswith(("aerodromo_", "aparcamiento", "nave", "circuito")) and k not in ("aerodromo", "pista", "caja", "papeles", "azulejo11")}
    q |= {f[0]: tuple(map(float, f[1:3])) for f in csv.reader(open(DATOS / "sitios.csv", encoding="utf-8"), delimiter=";") if f and "Aeródromo" not in f[0]}
    fuera, abiertos = [], shapely.union_all(list(hitos_3d.interiores().values()))            # a los interiores se entra por su puerta
    for k, (x, y) in q.items():
        e, n, _ = c.a_utm(x, y, 0)
        if shapely.contains_xy(abiertos, e, n):
            continue
        i, j = int((clases.t.f - n) / .5), int((e - clases.t.c) / .5)
        if not libre[i - 3:i + 4, j - 3:j + 4].any():
            fuera.append(k)
    assert len(q) > 35 and not fuera, f"no se llega desde la calle: {fuera}"


def test_los_aros_de_vuelo_quedan_en_el_aire():
    for clave in ("aros", "vuelo_mercancia", "acrobacia"):
        p = a_metros(rutas()[clave])
        dentro = shapely.contains_xy(shapely.union_all(c.celdas().geometry.values), *p[:, :2].T)
        assert dentro.sum() >= 3
        _, z = clase_y_cota(p[dentro])
        assert (p[dentro][:, 2] - z > 35).all(), clave


def test_las_luces_de_los_semaforos_van_con_su_cabeza_y_con_su_carril():
    """Cada luz mira hacia donde mira su cabeza, y su fase es la del carril que se para delante de ella."""
    b = (DATOS / "red_trafico.bin").read_bytes()
    n = np.frombuffer(b, "<i4", 6, 4)
    car = np.frombuffer(b, "<i4", n[0] * 12, 28).reshape(-1, 12)
    pun = np.frombuffer(b, "<f4", n[1] * 3, 28 + n[0] * 48).reshape(-1, 3)
    cab = np.frombuffer(b, "<f4", n[5] * 7, len(b) - n[5] * 28).reshape(-1, 7)
    cop = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    cop = cop[cop.modelo.isin(["semaforo_coches", "semaforo_peatones"])]
    x, y, _ = c.a_unreal(cop.e.to_numpy(), cop.n.to_numpy(), 0)
    arbol = shapely.STRtree(shapely.points(cab[:, :2]))
    for q, g, m in zip(np.column_stack([x, y]), cop.giro, cop.modelo):
        i = arbol.query(shapely.Point(q), predicate="dwithin", distance=3)
        assert any(abs((cab[k, 3] - g + 180) % 360 - 180) < 1 and (cab[k, 4] > .5) == (m == "semaforo_peatones") for k in i)
    # donde acaba cada carril con semaforo hay una cabeza de coches que mira al que llega, con su misma fase
    con = car[car[:, 8] >= 0]
    fin, antes = pun[con[:, 0] + con[:, 1] - 1], pun[con[:, 0] + con[:, 1] - 2]
    va = np.degrees(np.arctan2(*(fin - antes)[:, 1::-1].T))
    bien = mal = 0
    for f, v, cruce, grupo in zip(fin, va, con[:, 8], con[:, 9]):
        k = cab[(cab[:, 4] < .5) & (cab[:, 5] == cruce) & (np.hypot(*(cab[:, :2] - f[:2]).T) < 1500)]
        k = k[np.abs((k[:, 3] - v) % 360 - 180) < 30]                # la que mira de frente al que llega
        bien += int((k[:, 6] == grupo).sum())
        mal += int((k[:, 6] != grupo).sum())
    assert bien > 200 and mal < .05 * bien, (bien, mal)


def test_la_pista_mide_lo_suyo():
    a, b = map(np.asarray, aerodromo.EJE)
    assert 1400 < np.linalg.norm(b - a) < 1560
    giro = np.degrees(np.arctan2(*(b - a))) % 180
    assert abs(giro - 94) < 4                        # la 09-27, con su declinacion


@pytest.mark.parametrize("nombre, largo, ancho", [("cierzo", 7.8, 10.6), ("alcotan", 6.6, 8.0), ("vencejo", 6.4, 8.2)])
def test_avionetas(nombre, largo, ancho):
    m = Cuerpo()
    MODELOS[f"avion_{nombre}"][0](m)
    v, n, _, _, f, _ = m.funde()
    t = v.max(0) - v.min(0)
    assert abs(t[0] - largo) < .5 and abs(t[1] - ancho) < .3
    assert abs(v[:, 2].min()) < .01                  # apoya en el suelo
    assert abs(v[:, 1].max() + v[:, 1].min()) < .02  # simetrica
    cara = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    assert ((cara * n[f].mean(1)).sum(1) < -1e-9).mean() < .002
    assert len(f) < 70000


@pytest.mark.parametrize("nombre", ["marca", "aro", "letrero", "letrero_b", "azulejo", "traza", "mota_polvo", "mota_chispa", "mota_fuego", "lluvia", "gorra", "paracaidas", "disco_helice"])
def test_senales_y_particulas(nombre):
    m = Cuerpo()
    MODELOS[nombre][0](m)
    v, n, _, _, f, _ = m.funde()
    assert np.isfinite(v).all() and len(f)
    assert np.allclose(np.linalg.norm(n, axis=1), 1, atol=1e-3)


def test_todos_los_sonidos_que_pide_el_juego_existen():
    if not SONIDO.exists():
        pytest.skip("faltan los sonidos: Herramientas/audio/sonidos.py")
    texto = "\n".join(f.read_text(encoding="utf-8") for f in CODIGO.glob("*.cpp"))
    pedidos = set(re.findall(r'(?:Suena|Suena2D|Pega|Dame|Pon)\((?:[^;"]*?)TEXT\("([a-z_]+)"\)', texto)) & {f.stem for f in SONIDO.glob("*.wav")} | set(re.findall(r'TEXT\("((?:radio|ambiente)_[a-z]+)"\)', texto))
    assert len(pedidos) > 15
    assert not [p for p in pedidos if not (SONIDO / f"{p}.wav").exists()]


def test_sonidos_sin_recortes_ni_costuras():
    if not SONIDO.exists():
        pytest.skip("faltan los sonidos: Herramientas/audio/sonidos.py")
    bucles = set((SONIDO / "bucles.txt").read_text(encoding="utf-8").split())
    for f in SONIDO.glob("*.wav"):
        hz, x = wavfile.read(f)
        x = x.astype(float) / 32768
        assert hz == 48000 and np.abs(x).max() < .99, f.stem
        assert np.sqrt((x ** 2).mean()) > .02, f.stem
        if f.stem in bucles:
            y = x if x.ndim == 1 else x.mean(1)
            salto = abs(y[0] - y[-1])
            paso = np.abs(np.diff(y))
            assert salto < max(paso.max() * 1.05, .02), f"{f.stem}: se nota la costura ({salto:.3f})"


# --- Metro ------------------------------------------------------------------------------------------------------

def _triangulos(nombre: str) -> np.ndarray:
    import formas
    import modelos_metro
    m = formas.Cuerpo()
    getattr(modelos_metro, nombre)(m)
    v = np.concatenate([t[0] for t in m.trozos])
    return v[np.concatenate([t[4] for t in m.trozos])]


@pytest.mark.parametrize("nombre", ["coche", "cabina"])
def test_al_tren_se_sube_y_se_anda_por_dentro(nombre):
    """Una persona de 1,84 y 72 cm de ancho cruza cada puerta y recorre el pasillo sin tocar nada, ni a la vista ni invisible."""
    import modelos_metro as mm
    t = _triangulos(nombre)
    lo, hi = t.min(1), t.max(1)
    choca = lambda a, b: int(((lo < b) & (hi > a)).all(1).sum())            # por la caja de cada triangulo: peca de prudente
    suelo, cabeza = mm.PISO + .10, mm.PISO + 1.90
    for x in mm.PUERTAS:
        assert not choca((x - .40, -1.60, suelo), (x + .40, -.10, cabeza)), f"puerta en {x}"
    huecos = [(-4.5, -.5), (.5, 4.5)]                                         # entre las barras del centro, que se rodean
    for a, b in huecos:
        assert not choca((a, -.40, suelo), (b, .40, cabeza)), f"pasillo de {a} a {b}"


@pytest.mark.parametrize("fichero, metros", [("metro.csv", 1200), ("cercanias_osm.csv", 200)])
def test_las_vias_del_metro_no_dan_saltos(fichero, metros):
    v = pd.read_csv(DATOS / fichero, sep=";", header=None, names=list("abcd"), comment="#")
    para = v[v.a == "para"]
    assert len(para) == 2
    for k, g in v[v.a != "para"].astype(float).groupby("a"):
        p = g[list("bcd")].to_numpy() / 100
        d = np.diff(p, axis=0)
        largo = np.linalg.norm(d, axis=1)
        assert np.abs(largo[5:-5] - 2).max() < .05 and largo.max() < 2.05 and largo.min() > 1 and len(p) * 2 > metros      # en las puntas, dentro del tunel, van algo mas juntos
        assert np.abs(d[:, 2] / largo).max() < .05
        rumbo = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
        assert np.abs(np.diff(rumbo)).max() < .06, "una curva imposible para un tren"


def test_el_tren_de_cercanias_queda_pegado_a_su_anden():
    """El anden, a la derecha segun se avanza, a ras del piso y a un palmo de la chapa; y el tren cabe entero en el."""
    import cercanias as k
    import modelos_metro as mm
    import viaducto as v
    f = pd.read_csv(DATOS / "cercanias_osm.csv", sep=";", header=None, names=list("abcd"), comment="#")
    for via, lado in ((2, 0), (3, 1)):
        p = a_metros(f[f.a == str(via)][list("bcd")].astype(float).to_numpy())
        para = float(f[(f.a == "para") & (f.b == via)].c.iloc[0])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))]
        coches = np.stack([np.interp(para + x, s, p[:, j]) for x in np.linspace(-31, 31, 25) for j in (0, 1)]).reshape(-1, 2)
        a, d = v.local(*coches.T)
        assert d.min() > k.PIE + 4 and d.max() < k.FONDO - 4
        hueco = np.abs(k.filo(lado, d) - a) - mm.MEDIO
        assert hueco.min() > .06 and hueco.max() < .22, hueco.round(2)
        avanza = coches[-1] - coches[0]
        al_anden = v.mundo(k.filo(lado, d[:1]), d[:1])[0] - coches[0]
        assert avanza[0] * al_anden[1] - avanza[1] * al_anden[0] < 0, "el anden tiene que quedar a la derecha"
        assert abs(p[:, 2] + mm.PISO - k.ANDEN).max() < .02
