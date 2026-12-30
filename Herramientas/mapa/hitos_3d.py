"""Edificios hechos a mano: Mercado de Las Aguilas, biblioteca Antonio Mingote, colegio y el graderio del parque de las Cruces.
La estacion de Aluche y el centro comercial tambien se cuelgan de aqui, pero se dibujan en estacion.py y comercial.py.

La planta, la altura y los tejados son los del modelo municipal en 3D; la fachada se ha dibujado mirando fotos que aporto el usuario o con
licencia abierta (solo para consultarlas: ni se copian ni salen en el juego) y los interiores son interpretados: no son el plano real de
ninguno. Rotulos, puestos, nombre y escudo del colegio son inventados. Lo llama paquetes.py; la gente con sitio fijo la escribe este script:

  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/hitos_3d.py
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import shapely

import cercanias
import comercial
import comun as c
import estacion as aluche
from obra import Curva, Obra, Plano, huecos

MERCADO, BIBLIOTECA, COLEGIO = 10007113, 10007754, 10007544
A_MANO = (MERCADO, BIBLIOTECA, COLEGIO, comercial.EDIFICIO)      # del modelo municipal se usa lo que deja recorta()
QUIOSCO = 15000562                               # el de prensa, delante del mercado
QUIOSCO_ESTACION = 15000519                       # en la plaza de la estacion: el modelo municipal solo trae el techo
GRADAS = 16000355                                # auditorio al aire libre del Parque de las Cruces
FUERA = (QUIOSCO, QUIOSCO_ESTACION, GRADAS, *aluche.PIEZAS, *comercial.PIEZAS)        # piezas del modelo municipal que no se dibujan: van hechas aqui
BLANCO, NEGRO, ACERO = (238, 238, 234), (38, 40, 44), (186, 190, 192)
VIDRIO, CRISTAL = ((46, 60, 70), "vidrio"), ((150, 176, 182, 46), "cristal")


# --- Datos municipales de cada edificio ---------------------------------------------------------------------------

@lru_cache
def _planta(id_3d: int):
    """Contorno exacto del modelo municipal."""
    import geopandas as gpd
    g = gpd.read_file(c.PROCESADOS / "edificios.gpkg", layer="piezas_3d", where=f"id_3d = {id_3d}").geometry.values
    return max(shapely.get_parts(shapely.force_2d(g)), key=lambda x: x.area)


class Sitio:
    """Coordenadas locales redondeadas -> vertice exacto del modelo."""

    def __init__(self, id_3d: int, origen):
        self.o, self.v = np.array(origen, float), shapely.get_coordinates(_planta(id_3d))

    def __call__(self, x, y) -> np.ndarray:
        p = self.o + (x, y)
        d = np.linalg.norm(self.v - p, axis=1)
        return self.v[d.argmin()].copy() if d.min() < .4 else p


CERCA = ((694.39, 113.73), (686.4, 122.3), (683.5, 125.1), (681.3, 127.2), (678.9, 129.3), (677.7, 130.6), (676.8, 131.7), (676.1, 133), (675.5, 134.3), (675, 135.6), (674.5, 137.5), (674.3, 139), (674.3, 140.4),
         (674.4, 141.9), (674.6, 142.8), (675, 144.2), (675.5, 145.6), (676.3, 147.3), (677.6, 149.1), (679.49, 151.57), (680.99, 153.53), (692.3, 168.3))        # la de la biblioteca, de la cartografia municipal
M, B, C = ((434787.0, 4469980.0), (434702.0, 4470135.0), (434253.0, 4470047.0))


@lru_cache
def interiores() -> dict:
    """Plantas con interior: ahi no se dibuja el terreno, porque el edificio lleva su propio suelo."""
    m, b, k = Sitio(MERCADO, M), Sitio(BIBLIOTECA, B), Sitio(COLEGIO, C)
    r = {"mercado": [m(-31, 10.8), m(-21.8, -17.9), m(-9, -24.6), m(30, -11.9), m(18.1, 26.5)],
         "biblioteca": [b(*x) for x in ((-15.1, 21.8), (-19.2, 20.5), (-20.2, 12), (-19, 4.7), (-16, -2.1), (-11.4, -7.8), (-7.3, -6.6), (-1.7, -26.5), (27.1, -10.9), (-9.8, 26.6))],
         "colegio": [k(41.9, -31), C + np.array((-28.9, 23.3)), C + np.array((-34.6, 15.5)), k(-9.2, -3.8), k(-8.4, -2.8), k(-6.1, -4.6), k(-6.9, -5.6), k(-2.5, -9), k(-1.8, -8), k(.5, -9.8), k(-.2, -10.7), k(35.8, -38.2)]}
    return {n: shapely.buffer(shapely.Polygon(p), -.12, join_style="mitre") for n, p in r.items()}


@lru_cache
def sin_terreno() -> dict:
    """Todo lo que lleva su propio suelo: los interiores, el graderio y el patio de la estacion."""
    return {**interiores(), "gradas": shapely.buffer(_planta(GRADAS), -.12, join_style="mitre"), "estacion": aluche.patio()}


@lru_cache
def recintos() -> dict:
    """Donde la tapia se dibuja aqui y no con la corriente."""
    return {"colegio": shapely.Polygon(C + np.array([(-45, 74), (-24, 57), (0, 42), (26, 24), (50, 5), (62, -9), (68, -26), (60, -41), (80, -30), (84, -4), (60, 14), (20, 42), (-20, 68), (-40, 76)])),
            "biblioteca": shapely.buffer(shapely.LineString(np.array(CERCA) + (434000, 4470000)), .8, cap_style="flat")}


def de(caja) -> tuple[list, list]:
    """Interiores y recintos que tocan una caja."""
    b = shapely.box(*caja)
    return [g for g in sin_terreno().values() if shapely.intersects(g, b)], [g for g in recintos().values() if shapely.intersects(g, b)]


# --- Mercado de Las Aguilas -----------------------------------------------------------------------------------------

def _puesto(m: Obra, pl: Plano, s0: float, ancho: float, tipo: str, nombre: str, fondo_rotulo, letra, z: float, azar, fondo: float = 3.4, abierto: bool = True) -> None:
    """Un puesto del mercado. pl: linea del frente, con el puesto detras; s0: donde empieza."""
    s1, AZUL = s0 + ancho, (206, 222, 228)
    base = {"fruta": (84, 128, 70), "carne": (150, 38, 40), "pescado": (52, 104, 146), "pan": (168, 116, 66), "embutido": (132, 74, 40), "aceituna": (102, 112, 50), "flores": (120, 70, 120), "bar": (92, 40, 34), "queso": (206, 164, 74)}.get(tipo, (120, 120, 118))
    for s in (s0, s1 - .10):
        m.bloque(pl, (s, .05, z), (s + .10, fondo, z + 2.6), (240, 240, 236), "azulejo")
    m.bloque(pl, (s0, fondo - .10, z), (s1, fondo, z + 2.6), AZUL if tipo == "pescado" else (240, 238, 230), "azulejo")
    m.bloque(pl, (s0, 0, z + 2.5), (s1, fondo, z + 2.62), (246, 246, 242), "liso")
    m.bloque(pl, (s0, -.10, z + 2.5), (s1, .06, z + 3.16), fondo_rotulo, "pintura")
    m.bloque(pl, (s0 + .03, -.115, z + 2.52), (s1 - .03, -.09, z + 2.55), np.array(fondo_rotulo) * .6, "pintura")
    m.letras(pl, nombre, (s0 + s1) / 2, z + 2.69, .27, -.10, .03, letra, "pintura", "sans", True, ancho - .6)
    if not abierto:
        m.bloque(pl, (s0 + .1, .06, z), (s1 - .1, .10, z + 2.5), (150, 156, 160), "chapa")
        return
    m.bloque(pl, (s0 + .2, .16, z + 2.44), (s1 - .2, .26, z + 2.49), (255, 246, 230), "luz")
    m.bloque(pl, (s0 + .2, 1.9, z + 2.44), (s1 - .2, 2.0, z + 2.49), (255, 246, 230), "luz")
    ocupa = ancho - .4
    if tipo != "flores":                         # encimera y peto; se deja un paso a un lado para el tendero
        a, b = s0 + .15, s1 - (.85 if tipo in ("fruta", "aceituna", "pan") else .15)
        m.bloque(pl, (a, .12, z), (b, .78, z + (.52 if tipo == "fruta" else .92)), base, "azulejo")
        m.bloque(pl, (a - .03, .08, z + (.52 if tipo == "fruta" else .92)), (b + .03, .82, z + (.55 if tipo == "fruta" else .96)), ACERO, "acero")
        ocupa = b - a
    mira = pl.mira(0, -1)
    if tipo == "fruta":
        generos = ["caja_naranjas", "caja_manzanas", "caja_tomates", "caja_limones", "caja_lechugas", "caja_patatas", "caja_cebollas", "caja_pimientos", "caja_uvas", "caja_manzanas_verdes"]
        n = int(ocupa // .64)
        for f in range(3):
            m.bloque(pl, (a, .10 + f * .42, z + .40 + f * .22), (b, .52 + f * .42, z + .45 + f * .22), (196, 158, 104), "madera") if f else None
            for k in range(n):
                m.pone(str(azar.choice(generos)), pl(a + .34 + k * .64, .31 + f * .42, z + .56 + f * .20), mira + azar.uniform(-2, 2), 1, azar.uniform(.4, .6), "Genero")
    elif tipo in ("carne", "embutido", "queso", "pescado"):
        n = int(ocupa // .92)
        for k in range(n):
            q = pl(a + .48 + k * .92, .44, z + .97)
            m.pone("bandeja_pescado" if tipo == "pescado" else "bandeja_carne", q, mira, 1, .5, "Genero")
        m.cara(pl, a, b, z + .96, z + 1.34, .10, *CRISTAL)
        m.cara(pl, a, b, z + .96, z + 1.34, .108, *CRISTAL, dentro=True)
        m.bloque(pl, (a, .10, z + 1.34), (b, .46, z + 1.36), ACERO, "acero")
        for s in (a, b - .02):
            m.bloque(pl, (s, .10, z + .96), (s + .02, .46, z + 1.36), ACERO, "acero")
        if tipo != "pescado":
            for k in range(max(1, int(ancho // 2.2))):
                m.pone("jamones", pl(s0 + 1.2 + k * 2.2, 2.6, z), mira, 1, .5, "Genero")
    elif tipo == "pan":
        for k in range(int(ocupa // .66)):
            m.pone("cesta_pan", pl(a + .36 + k * .66, .42, z + .96), mira, 1, azar.uniform(.4, .6), "Genero")
        for k in range(int(ancho // 1.1)):
            for h in (.95, 1.35, 1.75):
                m.pone("cesta_pan", pl(s0 + .7 + k * 1.0, fondo - .42, z + h), mira, 1, azar.uniform(.4, .6), "Genero")
        for h in (.95, 1.35, 1.75):
            m.bloque(pl, (s0 + .2, fondo - .68, z + h - .03), (s1 - .2, fondo - .12, z + h), (196, 158, 104), "madera")
        m.pone("barras_pan", pl(b + .3, .35, z), mira, 1, .5, "Genero")
    elif tipo == "aceituna":
        for f in range(2):
            for k in range(int(ocupa // .64)):
                m.pone("caja_aceitunas", pl(a + .34 + k * .64, .28 + f * .36, z + .97 + f * .05), mira, 1, azar.uniform(.35, .65), "Genero")
    elif tipo == "flores":
        for f in range(3):
            for k in range(int(ancho // .62)):
                m.pone("flores_" + "abc"[azar.integers(0, 3)], pl(s0 + .42 + k * .6, .1 + f * .55, z + f * .22), azar.uniform(0, 360), azar.uniform(.9, 1.15), azar.uniform(.4, .6), "Genero")
            if f:
                m.bloque(pl, (s0 + .1, f * .55 - .17, z), (s1 - .1, .38 + f * .55, z + f * .22), (90, 92, 94), "pintura")
        m.pone("planta_maceta", pl(s1 - .5, 2.3, z), 0, 1.1, .5, "Genero")
    elif tipo == "bar":
        for k in range(int(ancho // .9)):
            m.pone("taburete", pl(s0 + .6 + k * .9, -.36, z), mira, 1, .5, "Interior")
        m.bloque(pl, (s0 + 1.0, .36, z + .96), (s0 + 1.8, .74, z + 1.42), ACERO, "acero")
        for h in (1.2, 1.55, 1.9):
            m.bloque(pl, (s0 + .4, fondo - .36, z + h - .03), (s1 - .4, fondo - .12, z + h), (150, 100, 60), "madera")
            for k in range(int((ancho - 1) // .13)):
                q, t = pl(s0 + .5 + k * .13, fondo - .24, z + h), azar.uniform(.24, .30)
                m.torno([(.034, q[2]), (.036, q[2] + t * .6), (.013, q[2] + t * .78), (.014, q[2] + t)], [(40, 82, 46), (120, 70, 28), (196, 190, 170), (92, 30, 30)][azar.integers(0, 4)], "vidrio", 8, q[:2])
    m.persona(pl(s0 + ancho * azar.uniform(.4, .6), 1.75 if tipo != "flores" else 2.2, z + .02), mira + azar.uniform(-25, 25), False, -1, int(azar.integers(0, 2)))


def _quiosco(m: Obra, id_3d: int, mira, suelo, azar, texto="PRENSA", color=(34, 74, 58), toldo=(40, 92, 70)) -> None:
    """Un quiosco en su sitio y con su planta oficial. Del modelo municipal a veces solo queda el techo. `mira` es un punto hacia el que abre."""
    k = shapely.get_coordinates(shapely.orient_polygons(shapely.minimum_rotated_rectangle(_planta(id_3d))))[:4]
    j = max(range(4), key=lambda i: np.linalg.norm(k[(i + 1) % 4] - k[i]) - np.linalg.norm((k[(i + 1) % 4] + k[i]) / 2 - np.asarray(mira)) * .01)
    zq, VERDE = float(suelo([k.mean(0)])[0]), color
    for i in range(4):
        pl = Plano(k[(j + i) % 4], k[(j + i + 1) % 4])
        w = pl.largo
        m.bloque(pl, (0, 0, zq - .3), (w, .08, zq + .75), VERDE, "pintura")
        m.bloque(pl, (0, 0, zq + 2.35), (w, .08, zq + 2.95), VERDE, "pintura")
        for s0 in (0, w - .10):
            m.bloque(pl, (s0, -.01, zq + .75), (s0 + .10, .09, zq + 2.35), VERDE, "pintura")
        if i == 0:                               # mostrador abierto, con revistas y golosinas
            m.bloque(pl, (.1, -.35, zq + .86), (w - .1, .5, zq + .92), (206, 200, 188), "acero")
            m.bloque(pl, (.1, .9, zq), (w - .1, .95, zq + 2.35), (232, 226, 210), "liso")
            for a in np.arange(.2, w - .4, .26):
                for h in (1.05, 1.42, 1.79):
                    m.bloque(pl, (a, .84, zq + h), (a + .21, .89, zq + h + .29), [(196, 48, 44), (40, 96, 160), (232, 190, 60), (70, 140, 90), (236, 232, 222), (150, 70, 130)][azar.integers(0, 6)], "pintura")
            m.letras(pl, texto, w / 2, zq + 2.52, .26, 0, .03, (246, 238, 214), "pintura", "serif", True, w - .3)
            m.toldo(pl, .05, w - .05, zq + 2.40, 1.1, .35, toldo)
        else:
            m.bloque(pl, (.1, .02, zq + .75), (w - .1, .06, zq + 2.35), (126, 136, 132), "chapa")
    q = shapely.Polygon(k)
    m.forjado(shapely.buffer(q, .28, join_style="mitre"), zq + 2.95, zq + 3.12, VERDE, "pintura")
    m.forjado(shapely.buffer(q, -.25, join_style="mitre"), zq + 3.12, zq + 3.5, VERDE, "pintura")


def mercado(suelo) -> Obra:
    m, z = Obra(), 671.62
    s = Sitio(MERCADO, M)
    P0, P1, P2, P3, P4 = s(-31, 10.8), s(18.1, 26.5), s(30, -11.9), s(-9, -24.6), s(-21.8, -17.9)
    frente, oeste, sur, este, norte = Plano(P4, P3), Plano(P0, P4), Plano(P3, P2), Plano(P2, P1), Plano(P1, P0)
    PIEDRA, YESO, CELESTE, MARINO = ((178, 160, 138), "aplacado"), ((228, 220, 204), "muro_revoco"), (118, 172, 214), (22, 34, 92)
    DENTRO = ((240, 240, 234), "azulejo")
    techo = z + 4.6
    azar = np.random.default_rng(50)

    # --- Cuatro lados corrientes: zocalo de piedra, revoco con ventanillas y peto de chapa azul ---
    def lado(pl, bajos, alto_ventanas=True):
        m.muro(pl, z - 1.9, z + 3.35, bajos, .3, PIEDRA, DENTRO, z0_dentro=z - .05)
        ventanas = huecos(1.0, pl.largo - 1.0, 2.6, 1.1, z + 4.75, z + 5.35) if alto_ventanas else []
        m.muro(pl, z + 3.35, z + 6.4, ventanas, .3, YESO, ((236, 234, 226), "liso"), z1_dentro=techo)
        for h in ventanas:
            m.ventana(pl, h, 2, (NEGRO, "pintura"), VIDRIO, hondo=.10)
        m.bloque(pl, (-.05, -.34, z + 3.32), (pl.largo + .05, 0, z + 3.62), (66, 68, 72), "pintura")
        m.bloque(pl, (-.06, -.07, z + 6.4), (pl.largo + .06, .24, z + 7.7), CELESTE, "chapa")
        m.bloque(pl, (-.08, -.10, z + 7.68), (pl.largo + .08, .27, z + 7.76), (210, 214, 216), "pintura")

    def cierre(pl, a, b, alto=2.75, color=(150, 156, 160)):
        m.bloque(pl, (a, .12, z - .3), (b, .17, z + alto), color, "chapa")
        m.bloque(pl, (a, .02, z + alto - .32), (b, .3, z + alto), np.array(color) * .85, "pintura")

    def tienda(pl, a, b, nombre, fondo, letra, toldo=None):
        m.cristalera(pl, a, b - 1.1, z - .1, z + 2.75, .12, 3, 1, .06, .08, (NEGRO, "pintura"), VIDRIO)
        m.cristalera(pl, b - 1.1, b, z - .1, z + 2.75, .16, 1, 1, .07, .08, (NEGRO, "pintura"), VIDRIO)
        m.bloque(pl, (a - .1, -.16, z + 2.72), (b + .1, .02, z + 3.30), fondo, "pintura")
        m.letras(pl, nombre, (a + b) / 2, z + 2.88, .26, -.16, .03, letra, "pintura", "sans", True, b - a - .5)
        if toldo:
            m.toldo(pl, a - .2, b + .2, z + 3.45, 2.3, .75, toldo)

    con = lambda *t: [(a, b, z - .3, z + 2.75) for a, b in t]
    lado(oeste, con((1.2, 4.6), (5.6, 9.2), (10.2, 13.6), (14.6, 18.0), (18.9, 23.4), (24.3, 28.9)))
    cierre(oeste, 1.2, 4.6), cierre(oeste, 10.2, 13.6)
    tienda(oeste, 5.6, 9.2, "FRUTOS SECOS NOGAL", (112, 74, 40), (246, 232, 200))
    tienda(oeste, 14.6, 18.0, "ARREGLOS HILO FINO", (68, 84, 110), (244, 240, 230))
    tienda(oeste, 18.9, 23.4, "CHURRERÍA LA ESPIGA", (150, 30, 32), (250, 236, 190), (168, 30, 34))
    tienda(oeste, 24.3, 28.9, "CHOCOLATE Y CAFÉ", (150, 30, 32), (250, 236, 190), (168, 30, 34))
    lado(sur, [(.6, 2.4, z - .3, z + 2.9)] + con((12, 16), (22, 26), (34, 35.4)))
    m.bloque(sur, (.6, .10, z - .3), (2.4, .16, z + 2.9), (20, 92, 170), "chapa")
    m.bloque(sur, (.5, -.05, z + 3.0), (2.5, .0, z + 3.28), (240, 240, 238), "pintura")
    cierre(sur, 12, 16), cierre(sur, 22, 26)
    m.bloque(sur, (34, .1, z - .3), (35.4, .15, z + 2.75), (160, 44, 40), "pintura")
    lado(este, con((6, 10), (18, 22), (32, 33.4)))
    cierre(este, 6, 10), cierre(este, 18, 22)
    m.bloque(este, (32, .1, z - .3), (33.4, .15, z + 2.75), (160, 44, 40), "pintura")
    lado(norte, con((8, 12), (30, 34)))
    cierre(norte, 8, 12), cierre(norte, 30, 34)

    # --- Fachada principal, en el chaflan ---
    f = frente
    puertas = [(2.9, 7.75), (8.1, 13.1)]
    m.muro(f, z - 1.6, z + 2.62, [(a, b, z - .02, z + 2.6) for a, b in puertas] + [(.55, 2.25, z + .25, z + 2.3)], .35, PIEDRA, DENTRO, z0_dentro=z - .05)
    m.muro(f, z + 2.62, z + 7.7, [], .35, YESO, ((236, 234, 226), "liso"), z1_dentro=techo)
    m.cristalera(f, .55, 2.25, z + .25, z + 2.3, .08, 1, 1, .07, .06, (NEGRO, "pintura"), ((206, 196, 170), "liso"))
    for a, b in puertas:
        w = (b - a) / 4
        for x in (a, a + .10 + w * .12, b - w, b - w * 1.12 - .10):         # las dos hojas del centro, recogidas detras de las fijas
            dentro = x not in (a, b - w)
            m.cristalera(f, x, x + w, z, z + 2.42, .24 if dentro else .12, 1, 1, .075, .06, (BLANCO, "pintura"), CRISTAL, True)
        m.bloque(f, (a, .10, z + 2.42), (b, .34, z + 2.6), BLANCO, "pintura")
        m.bloque(f, ((a + b) / 2 - .10, .08, z + 2.47), ((a + b) / 2 + .10, .10, z + 2.55), NEGRO, "plastico")
        for x in (a, b - w):
            m.bloque(f, (x + .10, .10, z + 1.05), (x + w - .10, .118, z + 1.22), (30, 92, 176), "pintura")
    m.bloque(f, (7.72, -.07, z - .1), (8.13, .36, z + 2.62), (26, 62, 160), "pintura")
    m.bloque(f, (2.5, -.32, z + 2.62), (13.5, 0, z + 3.32), MARINO, "pintura")
    m.letras(f, "BIENVENIDOS", 8.0, z + 2.88, .19, -.32, .02, (238, 206, 80), fuente="fina")
    for k in range(14):
        for x in (3.0 + k * .24, 10.0 + k * .24):
            t = m.n
            m.bloque(f, (x, -.332, z + 2.92), (x + .11, -.32, z + 3.03), [(238, 206, 80), (216, 60, 50), (120, 180, 220)][k % 3], "pintura")
    m.bloque(f, (1.7, -.66, z + 3.32), (14.75, -.30, z + 8.45), CELESTE, "chapa")
    for a, b in (((1.62, -.72, 3.30), (1.74, -.26, 8.5)), ((14.71, -.72, 3.30), (14.83, -.26, 8.5)), ((1.62, -.72, 8.42), (14.83, -.26, 8.54))):
        m.bloque(f, (a[0], a[1], z + a[2]), (b[0], b[1], z + b[2]), (84, 138, 182), "pintura")
    m.bloque(f, (1.74, -.78, z + 3.42), (14.71, -.66, z + 4.52), (16, 62, 152), "pintura")
    for h in (3.42, 4.46):
        m.bloque(f, (1.74, -.79, z + h), (14.71, -.66, z + h + .06), (92, 150, 210), "pintura")
    m.letras(f, "SUPERMERCADOS", 4.95, z + 3.74, .48, -.78, .05, (248, 248, 246), ancho=5.5)
    for k, col in enumerate(((120, 190, 236), (250, 224, 40), (120, 190, 236))):
        m.bloque(f, (8.15, -.83, z + 3.68 + k * .22), (8.33, -.78, z + 3.84 + k * .22), col, "pintura")
    m.letras(f, "La Alacena", 11.5, z + 3.68, .66, -.78, .05, (252, 226, 44), fuente="cursiva", ancho=5.4)
    for halo, col, d in ((.075, (250, 250, 248), -.66), (0, (202, 38, 46), -.72)):
        m.letras(f, "MERCADO", 8.2, z + 6.92, 1.08, d, .06, col, fuente="estrecha", ancho=6.4, halo=halo)
    for halo, col, d in ((.07, (18, 52, 122), -.66), (0, (250, 250, 248), -.72)):
        m.letras(f, "Las Águilas", 8.2, z + 4.98, .92, d, .06, col, fuente="cursiva", ancho=6.6, halo=halo)
    for a, b, h, g in ((2.5, 13.9, 6.34, .13), (3.3, 13.1, 6.56, .05), (3.3, 13.1, 6.23, .05)):
        m.bloque(f, (a, -.72, z + h), (b, -.66, z + h + g), (246, 212, 40), "pintura")
    for x in (3.4, 6.7, 9.9, 13.1):
        m.tubo([f(x, -.4, z + 8.5), f(x, -.6, z + 9.25), f(x, -1.6, z + 9.55), f(x, -2.1, z + 9.45)], .028, NEGRO, "pintura", 7)
        m.bloque(f, (x - .20, -2.35, z + 9.22), (x + .20, -2.0, z + 9.46), (60, 62, 64), "pintura")
    m.pone("papelera", f(7.95, -1.0, float(suelo([f(7.95, -1.0, 0)[:2]])[0])), f.mira(0, -1))

    _quiosco(m, QUIOSCO, f(8, 0, 0)[:2], suelo, azar)

    # --- Dentro ---
    g = sur                                      # (s, d) sirven de plano general: s hacia el este y d hacia el norte
    pol = shapely.buffer(shapely.Polygon([P0, P4, P3, P2, P1]), -.28, join_style="mitre")
    m.planta(shapely.buffer(pol, .2, join_style="mitre"), z, (206, 198, 184), "terrazo")
    m.planta(pol, techo, (240, 240, 236), "liso", True)
    for d in np.arange(2.5, 40, 5.2):            # cerchas del techo
        a = -9.7 if d > 10.4 else .2 - d * .98 + .5
        m.bloque(g, (a, d - .09, techo - .34), (40.9, d + .09, techo), (214, 218, 220), "pintura")
    MARCAS = {"fruta": ((44, 104, 58), (250, 246, 220)), "carne": ((158, 28, 34), (250, 244, 236)), "pescado": ((30, 84, 142), (246, 250, 252)), "pan": ((236, 214, 170), (112, 58, 28)), "embutido": ((92, 46, 28), (244, 220, 170)),
              "aceituna": ((104, 116, 44), (250, 246, 220)), "flores": ((236, 226, 238), (132, 52, 116)), "bar": ((60, 34, 30), (246, 196, 92)), "queso": ((240, 200, 84), (72, 48, 30)), "": ((120, 124, 128), (230, 230, 226))}
    en = lambda u, v: g(u, v, 0)[:2]
    filas = [  # frente (de, a) en planta y puestos que caben
        (Plano(en(1.2, 9.4), en(16.7, 9.4)), 5.1, [("fruta", "FRUTAS ENCINAR"), ("carne", "CARNES LA DEHESA"), ("aceituna", "VARIANTES OLMO")]),
        (Plano(en(16.7, 16.4), en(1.2, 16.4)), 5.1, [("pescado", "PESCADOS RÍA BAJA"), ("pan", "PAN Y MASA"), ("fruta", "HUERTA DEL SUR")]),
        (Plano(en(1.2, 22.2), en(16.7, 22.2)), 5.1, [("embutido", "EMBUTIDOS EL ROBLE"), ("queso", "QUESOS CUATRO VIENTOS"), ("flores", "FLORES JARA")]),
        (Plano(en(16.7, 29.2), en(1.2, 29.2)), 5.1, [("carne", "POLLERÍA CORRAL"), ("fruta", "FRUTAS LA NORIA"), ("", "ZAPATERO")]),
        (Plano(en(-6.2, 14.6), en(-6.2, 36.0)), 5.2, [("pan", "HORNO SANTA RITA"), ("", "MERCERÍA BOTÓN"), ("embutido", "CASQUERÍA TERESA"), ("bar", "BAR LA ESQUINA")]),
        (Plano(en(-4.4, 36.4), en(21.6, 36.4)), 5.1, [("fruta", "FRUTAS MANZANARES"), ("pescado", "MARISCOS LA LONJA"), ("carne", "CARNICERÍA ROMERO"), ("", "ULTRAMARINOS LEO"), ("queso", "LÁCTEOS EL PRADO")]),
        (Plano(en(21.4, 3.9), en(5.6, 3.9)), 5.1, [("", "CERRAJERÍA LLAVE"), ("pan", "DULCES CANELA"), ("aceituna", "LEGUMBRES A GRANEL")])]
    for pl, w, puestos in filas:
        for k, (tipo, nombre) in enumerate(puestos):
            _puesto(m, pl, k * (w + .02), w, tipo, nombre, *MARCAS[tipo], z, azar, abierto=tipo != "")
    for v0, v1, texto in ((9.4, 16.4, "PUESTOS 1 AL 6"), (22.2, 29.2, "PUESTOS 7 AL 12")):    # costados que se ven al entrar
        for pl in (Plano(en(1.19, v1), en(1.19, v0)), Plano(en(16.76, v0), en(16.76, v1))):
            w = pl.largo
            m.bloque(pl, (0, -.03, z), (w, 0, z + 1.1), (30, 84, 142), "azulejo")
            m.bloque(pl, (0, -.04, z + 1.1), (w, 0, z + 1.16), (238, 206, 80), "azulejo")
            m.bloque(pl, (0, -.04, z + 2.5), (w, .02, z + 3.16), (22, 34, 92), "pintura")
            m.letras(pl, texto, w / 2, z + 2.69, .27, -.04, .03, (248, 246, 236), "pintura")
            m.letras(pl, "Mercado Las Águilas", w / 2, z + 1.62, .42, -.0, .03, (22, 34, 92), "pintura", "cursiva", True, w - 1)
    for u, v in ((-2.6, 8.2), (18.6, 14.6), (18.6, 24.4)):
        m.pone("planta_maceta", g(u, v, z), 0, 1.15)
    for k in range(3):                           # mesas del bar
        q = g(-2.6, 30.8 + k * 1.9, z)
        m.pone("mesa_redonda", q, 0)
        for a in (20, 200):
            m.pone("silla", q + (.62 * np.cos(np.radians(a)), .62 * np.sin(np.radians(a)), 0), 180 - a)
    # supermercado, al fondo
    caja = Plano(en(23.4, 39.6), en(23.4, .6))   # se mira desde el oeste
    m.muro(caja, z, techo, [(6, 28, z, z + 2.9)], .2, ((236, 238, 240), "liso"), ((236, 238, 240), "liso"))
    m.bloque(caja, (5.6, -.12, z + 2.9), (28.4, 0, z + 3.75), (16, 62, 152), "pintura")
    m.letras(caja, "La Alacena", 17, z + 3.08, .46, -.12, .04, (252, 226, 44), fuente="cursiva")
    for k in range(4):
        q = caja(9.0 + k * 4.4, 1.6, z)
        m.pone("caja_cobro", q, caja.mira(0, -1))
        if k in (1, 2):
            m.persona(caja(9.0 + k * 4.4 - .3, 2.35, z), caja.mira(.3, -1), False, -1, 1)
    mira_e = g.mira(1, 0)
    for j, u in enumerate((28.4, 31.4, 34.4, 37.2)):
        for k in range(20):
            m.pone("gondola_" + "abcd"[(j + k) % 4], g(u, 7.4 + k * 1.2, z), mira_e + 180 * (k % 2), 1, azar.uniform(.42, .58), "Genero")
    for k in range(27):
        m.pone("nevera", g(40.45, 3.4 + k * 1.26, z), g.mira(-1, 0), 1, .5, "Genero")
    m.pone("cesta_apilada", caja(7.0, .6, z), 0), m.pone("cesta_apilada", caja(7.6, .6, z), 0)
    # clientes parados mirando genero
    for u, v, x, y in ((6.6, 8.3, 0, 1), (12.9, 8.2, .3, 1), (3.0, 17.6, 0, -1), (9.4, 17.8, .1, -1), (4.4, 21.0, 0, 1), (14.4, 20.9, -.2, 1), (6.0, 30.4, 0, -1), (-4.9, 17.0, -1, 0), (1.2, 35.2, 0, 1), (12.1, 35.0, .1, 1), (11.6, 5.2, 0, -1), (-3.2, 9.0, .6, .5),
                       (29.9, 12.0, -1, .1), (32.9, 20.4, 1, 0), (35.8, 27.0, 1, .2), (38.9, 15.0, 1, 0), (25.4, 20.0, -.6, .6)):
        m.persona(g(u, v, z), g.mira(x, y), False, -1, int(azar.integers(0, 2)))
    for v in (6.6, 19.3, 32.8):
        for u in (-1, 7.5, 16, 24.5 if v == 19.3 else 19.8):
            m.luz(g(u, v, techo - .4), 2.4, .4, 26000, 4200, 13, u == 7.5)
            m.pone("fluorescente", g(u, v, techo - .34), g.mira(1, 0))
    for u in (30, 36):
        for v in (8, 20, 32):
            m.luz(g(u, v, techo - .4), 2.4, .4, 30000, 5000, 14, v == 20)
        for v in np.arange(4, 38, 4.0):
            m.pone("fluorescente", g(u, v, techo - .34), g.mira(1, 0))
    return m


# --- Biblioteca Antonio Mingote ----------------------------------------------------------------------------------

def _curva(p, n: int):
    """Linea suave por unos puntos, con su normal hacia fuera (a la derecha del sentido de avance)."""
    from scipy.interpolate import splev, splprep
    k, _ = splprep(np.asarray(p, float).T, s=0, k=3)
    t = np.linspace(0, 1, n)
    q, d = np.array(splev(t, k)).T, np.array(splev(t, k, der=1)).T
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    return q, np.stack([d[:, 1], -d[:, 0]], 1)


def _tira(m: Obra, q, n, d0, d1, z0, z1, color, mat, techo=False) -> None:
    """Banda a lo largo de una curva. Vertical si d0 = d1; si no, horizontal (techo: mira hacia abajo)."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    a, b = q - n * d0, q - n * d1
    A, D = np.column_stack([a, np.full(len(q), z0)]), np.column_stack([b, np.full(len(q), z1)])
    c4 = np.stack([A[:-1], A[1:], D[1:], D[:-1]], 1)
    uv = np.stack([np.stack([s[:-1], s[1:], s[1:], s[:-1]], 1), np.stack([np.full(len(s) - 1, x) for x in ((-z0, -z0, -z1, -z1) if d0 == d1 else (d0, d0, d1, d1))], 1)], 2)
    if d0 == d1:
        nn = np.stack([n[:-1], n[1:], n[1:], n[:-1]], 1)
        normal = np.concatenate([nn, np.zeros((*nn.shape[:2], 1))], 2).reshape(-1, 3)
    else:
        normal = None
        if techo:
            c4, uv = c4[:, ::-1], uv[:, ::-1]
    m.cuadros(c4, uv, color, mat, normal)


def biblioteca(suelo) -> Obra:
    m, z = Obra(), 673.95
    b = Sitio(BIBLIOTECA, B)
    LADRILLO, PIEDRA, MARCO, AZUL = ((170, 106, 80), "ladrillo_visto"), ((214, 208, 196), "aplacado"), ((34, 40, 50), "pintura"), ((44, 78, 112), "vidrio")
    p8, p7, p6, p5, p4, p3, p2, p1, p0 = (b(*x) for x in ((-11.4, -7.8), (-7.3, -6.6), (-1.7, -26.5), (27.1, -10.9), (-9.8, 26.6), (-11.8, 27.3), (-14.4, 26.3), (-15.5, 24.1), (-15.1, 21.8)))
    cima = 685.75
    azar = np.random.default_rng(23)
    PARED = ((236, 234, 228), "liso")

    # --- Media luna de ladrillo, hacia la calle: 16 columnas de ventanucos cuadrados, en grupos de dos y de tres por planta ---
    v = shapely.get_coordinates(shapely.orient_polygons(_planta(BIBLIOTECA)).exterior)[:-1]
    ini, fin = (int(np.linalg.norm(v - k, axis=1).argmin()) for k in (b(-19.2, 20.5), p8))
    media = np.array([v[k % len(v)] for k in range(ini, fin + (len(v) if fin < ini else 0) + 1)])
    media = media[np.r_[True, np.linalg.norm(np.diff(media, axis=0), axis=1) > .4]]
    cu = Curva(media)
    filas, paso, lado = (1.55, 2.65, 4.35, 5.40, 6.45, 7.95, 9.00, 10.05), 1.75, .125
    s0 = (cu.largo - 15 * paso) / 2
    cortes = np.r_[0, s0 + (np.arange(15) + .5) * paso, cu.largo]
    for k, (a, d) in enumerate(zip(cortes[:-1], cortes[1:])):
        pl, desde = cu.tramo(a, d), len(m.trozos)
        s = s0 + k * paso - a
        chicos = [] if k == 7 else [(s - lado, s + lado, z + h - lado, z + h + lado) for h in filas]      # detras del rotulo no hay
        m.muro(pl, z - 1.4, cima + .5, chicos, .3, LADRILLO, PARED, z0_dentro=z, z1_dentro=z + 3.6)
        m.redondea(desde, pl)
        for h in chicos:
            m.cara(pl, *h, .10, (112, 138, 150), "vidrio")
            m.cara(pl, *h, .14, (214, 230, 238), "luz_suave", True)
            m.bloque(pl, (h[0] - .015, .05, h[2]), (h[1] + .015, .09, h[2] + .02), (70, 74, 78), "acero")
        m.bloque(pl, (-.01, -.03, cima + .5), (pl.largo + .01, .33, cima + .56), (150, 146, 138), "galvanizado")
    pl = cu.tramo(s0 + 5.55 * paso, s0 + 8.45 * paso)
    m.letras(pl, "Biblioteca Pública", pl.largo / 2, z + 7.0, .56, -.13, .06, (242, 242, 240), "pintura", "sans", True, 4.7)
    m.letras(pl, "Latina", pl.largo / 2, z + 6.25, .56, -.13, .06, (242, 242, 240), "pintura", "sans", True, 4.7)

    # --- Cuerpo de piedra clara, de punta redonda: dos bandas de ventanas metidas, con lamas y columnas ---
    tiras = ((z + 3.7, z + 5.45), (z + 7.6, z + 9.35))
    def piedra(pl, a0, a1, curva=False):
        """Un pano de piedra con sus dos bandas de a0 a a1; en la punta, cada pano es un tramo y las bandas siguen en el de al lado."""
        L, desde = pl.largo, len(m.trozos)
        m.muro(pl, z - 1.4, cima + .55, [(a0, a1, *t) for t in tiras], .70, PIEDRA, None)
        for f, h in enumerate(np.arange(z - 1.2, cima + .4, .6)):                         # juntas del aplacado
            corta = [t for t in tiras if t[0] < h + .6 and t[1] > h]
            if not any(t[0] < h < t[1] for t in tiras):
                m.cara(pl, 0, L, h - .006, h + .006, -.003, (120, 114, 104), "liso")
            if not corta:
                for x in np.arange(.4 + .6 * (f % 2), L, 1.2):
                    m.cara(pl, x - .006, x + .006, h, h + .6, -.003, (120, 114, 104), "liso")
        if curva:
            m.redondea(desde, pl)
        u, w = max(a0, 0), min(a1, L)
        n = 1 if curva else max(1, round((w - u) / 2.4))
        for z0, z1 in tiras:
            m.cara(pl, u, w, z0, z1, .69, (62, 78, 88), "vidrio")
            for i in range(n):
                x0, x1 = u + (w - u) * i / n, u + (w - u) * (i + 1) / n
                m.cristalera(pl, x0, x1, z0, z1, .58, 1 if curva else 2, 2, .06, .08, MARCO, None)
                if (i + round(pl.p[1])) % 4 != 3:                                         # lamas abatidas de la mitad de arriba
                    for j in range(6):
                        zz = z1 - .10 - j * .13
                        q = pl([x0 + .03, x1 - .03, x1 - .03, x0 + .03], [.06, .06, .16, .16], [zz - .08, zz - .08, zz, zz])
                        m.cuadros([q, q[::-1] - (0, 0, .012)], np.zeros((2, 4, 2)), (96, 100, 106), "acero")
                if i and i % 2 == 0:
                    m.torno([(.24, z0), (.24, z1)], (206, 200, 188), "liso", 20, pl(x0, .36, 0)[:2], False)
        m.bloque(pl, (-.02, -.09, cima + .43), (L + .02, .3, cima + .62), (228, 224, 214), "muro_piedra")
    piedra(Plano(p7, p6), 1.1, np.linalg.norm(p6 - p7) - 1.1)
    piedra(Plano(p6, p5), 1.1, np.linalg.norm(p5 - p6) - 1.1)
    piedra(Plano(p5, p4), 1.1, np.linalg.norm(p4 - p5) - .7)
    ini, fin = (int(np.linalg.norm(v - k, axis=1).argmin()) for k in (p4, p0))
    punta = np.array([v[k % len(v)] for k in range(ini, fin + (len(v) if fin < ini else 0) + 1)])
    cp = Curva(punta[np.r_[True, np.linalg.norm(np.diff(punta, axis=0), axis=1) > .4]], 120)
    n = round(cp.largo / 1.2)
    for k in range(n):
        a, d = cp.largo * k / n, cp.largo * (k + 1) / n
        piedra(cp.tramo(a, d), .6 if k == 0 else -1, d - a - .6 if k == n - 1 else 99, True)
        if k and k % 3 == 0:
            for z0, z1 in tiras:
                m.torno([(.24, z0), (.24, z1)], (206, 200, 188), "liso", 20, cp.punto(a, .36), False)
    m.planta(shapely.Polygon(cp.punto(np.linspace(0, cp.largo, 40), .02)), cima + .1, (150, 146, 138), "hormigon")

    def paso_de_cristal(e, abiertas):
        """Entre los dos cuerpos: puertas de vidrio metidas y muro cortina azul encima. Devuelve donde empieza el hueco de las puertas."""
        L, hondo, a = e.largo, 1.3, 1.05
        m.muro(e, z - .3, z + 3.7, [(a, L + 1, z - 1, z + 2.85)], hondo, LADRILLO, PARED, z1_dentro=z + 3.6)
        m.cristalera(e, 0, L, z + 3.7, cima + .3, .12, 3, 13, .045, .10, ((30, 38, 50), "pintura"), AZUL)
        m.bloque(e, (-.1, 0, cima + .3), (L + .1, .5, cima + .6), (60, 64, 70), "pintura")
        m.cara(e.gira(L, 0, hondo), 0, hondo, z - .3, z + 2.85, 0, *LADRILLO)
        fuera = float(suelo([e((a + L) / 2, -.4, 0)[:2]])[0]) + .02                        # el suelo de dentro queda algo mas bajo: rampa corta
        q = e([a, L, L, a], [-.35, -.35, .95, .95], [fuera, fuera, z + .004, z + .004])
        m.cuadros([q], [[(0, 0), (L - a, 0), (L - a, 1.3), (0, 1.3)]], (150, 146, 140), "terrazo")
        m.planta(shapely.Polygon([e(*k, 0)[:2] for k in ((0, .2), (L, .2), (L, hondo + .35), (0, hondo + .35))]), z, *TERRAZO)
        w = (L - a) / 4
        for k in range(4):
            medio = k in (1, 2)
            o = 0 if not medio or not abiertas else (-w if k == 1 else w) * .97            # las de en medio estan abiertas
            m.cristalera(e, a + k * w + o + .01, a + (k + 1) * w + o - .01, z, z + 2.35, hondo + (.09 if medio else 0), 1, 1, .07, .06, ((206, 210, 212), "acero"), CRISTAL, True)
        m.cristalera(e, a, L, z + 2.35, z + 2.85, hondo, 3, 1, .06, .08, ((206, 210, 212), "acero"), CRISTAL, True)
        m.luz(e((a + L) / 2, .5, z + 2.7), 1.2, .5, 5000, 3600, 7)
        return a

    TERRAZO = ((214, 204, 186), "terrazo")
    # --- Entrada principal, al norte: marquesina en cuna, de canto blanco y vientre rojo oscuro ---
    e = Plano(p0, b(-19.2, 20.5))
    L, z0, z1 = e.largo, z + 2.95, z + 3.52
    paso_de_cristal(e, True)
    pico = [(-.02, .02), (-.33, -2.3), (-.95, -3.0), (L + .55, -2.45), (L + .55, .1)]
    base = shapely.Polygon([e(*x, 0)[:2] for x in pico])
    m.forjado(base, z0, z1, (240, 238, 232), "pintura")
    m.planta(shapely.buffer(base, -.05, join_style="mitre"), z0 - .012, (112, 26, 32), "pintura", True)
    fr = Plano(e(*pico[2], 0)[:2], e(*pico[3], 0)[:2])
    m.letras(fr, "BIBLIOTECA PÚBLICA", fr.largo / 2 + .15, z0 + .17, .25, 0, .03, (150, 116, 54), "acero", "serif", True, fr.largo - 1.0)
    for x in (.6, 1.7, 2.8, 3.9):
        m.torno([(.10, z0 - .03), (.10, z0 - .013)], (255, 244, 220), "luz", 14, e(x, -1.4, 0)[:2])
    # --- Salida al sur, con su marquesina roja pequena ---
    e2 = Plano(p8, p7)
    paso_de_cristal(e2, True)
    m.bloque(e2, (.1, -1.25, z + 2.95), (e2.largo - .05, .02, z + 3.12), (112, 26, 32), "pintura")
    salidas = [shapely.LineString([k(0, 0, 0)[:2], k(k.largo, 0, 0)[:2]]) for k in (e, e2)]

    # --- Terraza de ladrillo y cerca de malla sobre un murete, siguiendo la linea de la cartografia ---
    cerca = shapely.LineString(np.array(CERCA) + (434000, 4470000))
    corte = shapely.union_all([shapely.Point(434689.4, 4470119.1).buffer(1.7), shapely.buffer(shapely.LineString([(434681.9, 4470154.7), (434687.3, 4470161.7)]), .3, cap_style="flat")])
    for g in shapely.get_parts(shapely.difference(cerca, corte)):
        if g.length < .5:
            continue
        n = max(1, round(g.length / 2.9))
        pts = shapely.get_coordinates(shapely.line_interpolate_point(g, np.linspace(0, g.length, n + 1)))
        zz = suelo(pts)
        rejas = shapely.get_coordinates(shapely.centroid(g))[0][1] > 4470160                # la de la punta es de barrotes; la otra, de malla
        for (a, d), (ha, hd) in zip(zip(pts[:-1], pts[1:]), zip(zz[:-1], zz[1:])):
            pl, base_z = Plano(a, d), float(max(ha, hd)) + .42
            m.bloque(pl, (0, -.11, float(min(ha, hd)) - .3), (pl.largo, .11, base_z), (186, 182, 172), "hormigon")
            for x in (.03, pl.largo - .03):
                m.bloque(pl, (x - .03, -.03, base_z - .02), (x + .03, .03, base_z + 1.62), (150, 154, 156), "galvanizado")
            m.barandilla(pl, .06, pl.largo - .06, 0, base_z + .02, 1.56, (150, 154, 156), .12 if rejas else .085, "galvanizado")
            if not rejas:
                for h in (.42, .80, 1.18):
                    m.bloque(pl, (.03, -.006, base_z + h), (pl.largo - .03, .006, base_z + h + .012), (150, 154, 156), "galvanizado")
    patio = shapely.difference(shapely.Polygon([*shapely.get_coordinates(cerca)[:-1], *shapely.get_coordinates(cerca)[-1:], p1, p0, *cu.xy[::6], cu.xy[-1], (434692.6, 4470124.6)]).buffer(0),
                               shapely.union_all([shapely.buffer(_planta(BIBLIOTECA), .02), shapely.buffer(shapely.Polygon(cu.xy), .02), shapely.buffer(cerca, .1)]))
    patio = max(shapely.get_parts(patio), key=lambda x: x.area)
    malla = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.segmentize(patio, 1.2)))
    q = shapely.get_coordinates(shapely.orient_polygons(malla)).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    m.mete(np.column_stack([q, suelo(q) + .03]), (0, 0, 1.0), q - q.min(0), (166, 96, 74), np.arange(len(q)).reshape(-1, 3), "terrazo")

    # --- Sala: ejes propios, con el fondo en el lado largo ---
    o, ff, ll = np.array(B) + (-8.2, -3.5), np.array((.713, .701)), np.array((-.701, .713))
    r = Plano(o + ll * 12, o - ll * 12)          # s: 0 a la izquierda, 24 a la derecha; d: hacia el fondo
    S = lambda lat: 12 - lat                     # lateral positivo a la izquierda, visto desde la entrada
    MADERA, alto, hoyo = ((208, 146, 74), "madera"), z + 3.55, z - .78
    fuera = shapely.Polygon([p7, p6, p5, p4, p0, *cu.xy]).buffer(-.28, join_style="mitre")
    sala = shapely.Polygon([r(x, y, 0)[:2] for x, y in ((0, 0), (24, 0), (24, 19.7), (0, 19.7))])
    luna = shapely.Polygon([p0, *cu.xy, p7]).buffer(-.28, join_style="mitre")                      # el vestibulo: la media luna, de una puerta a la otra
    luna = shapely.difference(luna, shapely.union_all([shapely.Polygon([k(-1, -1, 0)[:2], k(9, -1, 0)[:2], k(9, 1.33, 0)[:2], k(-1, 1.33, 0)[:2]]) for k in (e, e2)]))
    libre = shapely.intersection(fuera, shapely.union_all([sala, luna]))
    libre = max(shapely.get_parts(libre), key=lambda x: x.area)
    baja = shapely.Polygon([r(S(x), y, 0)[:2] for x, y in ((4.6, 2.5), (-4.6, 2.5), (-4.6, 14), (4.6, 14))])
    m.planta(shapely.difference(libre, baja), z, *TERRAZO)
    m.planta(baja, hoyo, *TERRAZO)
    m.planta(libre, alto, (242, 242, 238), "liso", True)
    # tabiques que cierran la sala por donde no hay fachada
    for a, d in zip(shapely.get_coordinates(shapely.orient_polygons(libre).exterior)[:-1], shapely.get_coordinates(shapely.orient_polygons(libre).exterior)[1:]):
        medio = shapely.Point((a + d) / 2)
        if np.linalg.norm(d - a) > .05 and shapely.distance(salidas, medio).min() > 1.45 and shapely.distance(shapely.LineString(cu.xy), medio) > .4:
            pl = Plano(a, d)
            m.cara(pl, 0, pl.largo, z - .8, alto, 0, *PARED, dentro=True)
    # escalones anchos y poco altos, con una linea oscura en cada borde
    for k in range(6):
        y0, zz = 2.5 + k * 1.0, z - .13 * (k + 1)
        m.bloque(r, (S(4.6), y0, hoyo - .05), (S(-4.6), y0 + 1.0, zz), *TERRAZO)
        for x in (4.55, 2.9, 1.2, -.5, -2.2, -3.9):
            m.bloque(r, (S(x), y0 + .03, zz), (S(x - (1.55 if x > -3.9 else .65)), y0 + .10, zz + .003), (70, 60, 54), "liso")
    m.cara(r, S(4.6), S(-4.6), z - .13, z, 2.5, *TERRAZO, dentro=True)
    # petos de madera a los dos lados, y tarima del fondo con sus escaleras
    for lat in (4.6, -4.6):
        a, d = (S(lat) - .06, S(lat) + .06)
        m.bloque(r, (a, 2.4, hoyo - .1), (d, 14, z + 1.02), *MADERA)
        m.bloque(r, (a - .20, 2.4, z + 1.0), (d + .20, 14, z + 1.05), (222, 164, 92), "madera")
        for k in range(11):
            m.pone("expositor", r(S(lat), 3.0 + k * 1.02, z + 1.05 - .55), r.mira(1 if lat > 0 else -1, 0), (.8, 1, 1), azar.uniform(.42, .58))
    m.cara(r, S(4.6), S(-4.6), hoyo, z, 14.0, *MADERA)
    for lat in (3.6, -3.6):
        for k in range(4):
            m.bloque(r, (S(lat + .9), 14 - (4 - k) * .34, hoyo - .02), (S(lat - .9), 14.0, z - .156 * (4 - k)), *TERRAZO)
    for k in range(5):
        m.pone("estanteria_baja", r(S(2.1 - k * 1.03), 13.9, hoyo), r.mira(0, -1), 1, azar.uniform(.45, .55))
    for k, col in enumerate(("azul", "verde", "rojo", "rojo", "azul", "amarillo", "verde")):
        m.pone(f"puf_{col}", r(S(1.9 - k * .62), 13.05 - .12 * (k % 2), hoyo), 0)
    for x, y in ((.6, 11.6), (-.6, 11.7)):
        m.pone("expositor", r(S(x), y, hoyo), r.mira(0, -1))
    for x, y, col, zz in ((0, 15.0, (206, 30, 36), z), (5.5, 9.2, (96, 184, 44), z), (-5.5, 9.2, (96, 184, 44), z), (3.1, 17.0, (62, 148, 196), z), (-3.1, 17.0, (62, 148, 196), z), (7.2, 17.4, (62, 148, 196), z), (-7.2, 17.4, (62, 148, 196), z)):
        m.torno([(.26, zz), (.26, alto)], col, "pintura", 28, r(S(x), y, 0)[:2], False)
    # fondo: panel azul verdoso con el teatrillo, y tablones
    m.bloque(r, (S(3.0), 19.45, z), (S(-3.0), 19.62, z + 2.9), (70, 178, 196), "pintura")
    m.bloque(r, (S(1.35), 18.9, z), (S(-1.35), 19.45, z + 2.35), (238, 190, 44), "pintura")
    m.bloque(r, (S(.85), 18.88, z + 1.05), (S(-.85), 18.905, z + 1.95), (96, 24, 30), "tela")
    for x in (-5.2, 5.2):
        m.pone("corcho", r(S(x), 19.62, z), r.mira(0, -1))
    # estanterias pegadas a las paredes de los lados y otras dobles en las dos galerias
    for k in range(17):
        for lat in (11.75, -11.75):
            q2 = r(S(lat), 1.4 + k * 1.02, z)
            if lat > 0 and k < 6:                # por ahi se entra desde el vestibulo
                continue
            if shapely.contains(shapely.buffer(libre, -.25), shapely.Point(q2[:2])):
                m.pone("estanteria" if k % 2 else "estanteria_b", q2, r.mira(1 if lat > 0 else -1, 0), 1, azar.uniform(.45, .55))
    for lat in (8.6, -8.6):
        for k in range(4):
            m.pone("estanteria_doble", r(S(lat) - .5 + (k % 2) * 1.0, 3.2 + (k // 2) * 2.2, z), r.mira(0, 1), 1, azar.uniform(.45, .55))
        for k in range(3):                       # mesas de lectura, con gente
            y = 9.4 + k * 2.7
            m.pone("mesa", r(S(lat), y, z), r.mira(0, 1))
            for u in (-.42, .42):
                for lado in (1, -1):
                    m.pone("silla", r(S(lat) + u, y - lado * .62, z), r.mira(0, lado))
            if azar.random() < .8:
                u, lado = (-.42, .42)[azar.integers(0, 2)], (1, -1)[azar.integers(0, 2)]
                m.persona(r(S(lat) + u, y - lado * .66, z), r.mira(0, lado), True, -1, int(azar.integers(0, 2)))
            if k == 2:
                m.pone("ordenador", r(S(lat) + .4, y, z), r.mira(0, -1))
    for h in (.62, 1.0):                         # luz alta por encima de las estanterias
        for lat in (11.93, -11.93):
            y0 = 1.0 if lat < 0 else 7.0
            m.bloque(r, (S(lat) - .02, y0, z + 2.55), (S(lat) + .02, 18.8, z + 3.15), (214, 232, 246), "luz_suave")
            for y in np.arange(y0, 18.9, 1.0):
                m.bloque(r, (S(lat) - .05, y - .03, z + 2.52), (S(lat) + .05, y + .03, z + 3.18), (30, 62, 128), "pintura")
        break
    # mostrador junto a la entrada
    k0 = r(S(7.2), 1.1, z)
    m.bloque(r, (S(9.0), .7, z), (S(5.6), 1.25, z + 1.02), *MADERA)
    m.bloque(r, (S(9.05), .62, z + 1.02), (S(5.55), 1.33, z + 1.06), (244, 242, 236), "pintura")
    m.pone("ordenador", r(S(7.8), .95, z + .32), r.mira(0, 1))
    m.persona(r(S(6.9), 1.75, z), r.mira(0, -1), False, -1, 1)
    m.letras(Plano(r(S(9.0), .7, 0)[:2], r(S(5.6), .7, 0)[:2]), "INFORMACIÓN", 1.7, z + .45, .18, 0, .015, (110, 60, 24), "pintura")
    for x, y, u, w in ((2.2, 11.2, .4, 1), (-2.6, 12.0, 0, 1), (6.4, 4.0, 1, 0), (-7.0, 5.6, -1, .2)):
        m.persona(r(S(x), y, hoyo if abs(x) < 4.6 else z), r.mira(-u, w), False, -1, int(azar.integers(0, 2)))
    for x in (1.7, -1.7, 6.0, -6.0, 9.8, -9.8):
        m.tubos_luz(Plano(r(S(x), 1.2, 0)[:2], r(S(x) + 1e-3 * 0, 18.8, 0)[:2]), 0, 17.6, 0, alto, .16)
    for x in (0, 7.6, -7.6):
        for y in (4.5, 10.5, 16.5):
            m.luz(r(S(x), y, alto - .1), 1.2, 3.0, 9000, 4000, 9.5, x == 0)
    # --- Vestibulo: tablones, novedades y bancos a lo largo de la curva ---
    eje = Plano(p0, p7)                                                                   # la pared recta de la media luna
    for s in (5.0, 11.0):
        m.pone("corcho", eje(s, -.30, z), eje.mira(0, -1))
        m.pone("banco_pasillo", eje(s + 2.4, -.62, z), eje.mira(0, -1))
    m.pone("planta_maceta", eje(2.2, -.75, z), 40)
    m.pone("planta_maceta", eje(9.0, -.70, z), 160)
    for s in (9.5, 11.6):
        c0 = cu.punto(s, .85)
        t = cu.tramo(s - .5, s + .5)
        m.pone("expositor", (*c0, z), t.mira(0, 1), 1, azar.uniform(.42, .58))
    m.letras(Plano(eje(3.2, -.29, 0)[:2], eje(8.4, -.29, 0)[:2]), "SALA DE LECTURA", 2.6, z + 2.75, .22, 0, .02, (44, 78, 112), "pintura")
    m.persona((*cu.punto(13.2, 1.9), z), eje.mira(0, 1), False, -1, 0)
    for s in (4.5, 10.0, 15.5):
        c0 = (cu.punto(s, 0) + eje(min(s, eje.largo - 1), 0, 0)[:2]) / 2
        m.luz((*c0, alto - .1), 1.2, 2.4, 8000, 4000, 8.5)
    m.tubos_luz(Plano((cu.punto(3.2, 0) + eje(3.2, 0, 0)[:2]) / 2, (cu.punto(17.0, 0) + eje(17.0, 0, 0)[:2]) / 2), 0, 13.0, 0, alto, .16)
    return m


# --- Colegio (en el juego, "Colegio Valdelarca") ---------------------------------------------------------------------

def _aula(m: Obra, pl: Plano, a: float, b: float, d0: float, d1: float, z: float, alto: float, azar, tipo: str) -> None:
    """Un aula entre s = a y s = b. La pizarra va en la pared de s = b, y la puerta, cerca de ella."""
    mira = pl.mira(-1, 0)
    cen = (d0 + d1) / 2 + .1
    m.pone("pizarra", pl(b - .02, cen, z), mira)
    m.pone("corcho", pl(a + .02, cen, z), pl.mira(1, 0))
    m.pone("mesa_profesor", pl(b - 1.35, cen + 1.3, z), pl.mira(1, 0))
    m.pone("silla", pl(b - .72, cen + 1.3, z), mira)
    for f in range(3):
        for k in range(4):
            q = pl(b - 3.0 - f * 1.55 + azar.uniform(-.05, .05), d0 + 1.15 + k * 1.42, z)
            if tipo == "informatica":
                m.pone("mesa", q, mira, (1, .82, 1))
                m.pone("ordenador", q, mira + 180)
                m.pone("silla", q + (*(-.62 * pl.t), 0), pl.mira(1, 0) + azar.uniform(-15, 15))
            else:
                m.pone("pupitre", q, pl.mira(-1, 0) + azar.uniform(-2, 2), 1, azar.uniform(.44, .56))
    for k in range(3):
        m.pone("estanteria_baja", pl(a + .9 + k * 1.02, d0 + .05, z), pl.mira(0, 1), 1, azar.uniform(.45, .55))
    for s in (a + (b - a) * .3, a + (b - a) * .72):
        for d in (d0 + 1.7, d1 - 1.7):
            m.pone("fluorescente", pl(s, d, alto - .02), pl.mira(0, 1))
    m.luz(pl((a + b) / 2, cen, alto - .15), 4.0, 2.0, 15000, 4300, 8.0)


def colegio(suelo) -> Obra:
    m, z = Obra(), 679.03
    k = Sitio(COLEGIO, C)
    LADRILLO, CREMA, MARCO = ((160, 92, 72), "ladrillo_visto"), ((226, 212, 184), "muro_revoco"), ((24, 44, 104), "pintura")
    PARED, FRISO, TERRAZO = ((240, 236, 224), "liso"), ((122, 170, 160), "azulejo"), ((204, 194, 176), "terrazo")
    H, cima, azar = 3.48, 696.42, np.random.default_rng(62)
    ne = Plano(k(41.9, -31), k(-34.6, 27.7))
    FIN = 89.0
    piso = [z + H * i for i in range(6)]
    piso[5] = cima
    entrada = (39.0, 43.0)

    # --- Fachada a la calle Blas Cabrera ---
    vent = []
    for i in range(5):
        for a, b, *_ in huecos(.6, FIN - .4, 2.95, 1.9, 0, 1):
            if not (i == 0 and b > entrada[0] - .5 and a < entrada[1] + .5):
                vent.append((a, b, piso[i] + .95, piso[i] + 2.65, i))
    m.muro(ne, z - 1.2, piso[1] - .10, [v for v in vent if v[4] == 0] + [(*entrada, z - .02, z + 2.55)], .3, LADRILLO, PARED, s1=FIN, z0_dentro=z, z1_dentro=z + 3.1)
    m.muro(ne, piso[1] - .10, piso[2] - .10, [v for v in vent if v[4] == 1], .3, CREMA, PARED, s1=FIN, z0_dentro=piso[1], z1_dentro=piso[1] + 3.1)
    m.muro(ne, piso[2] - .10, cima + .35, [v for v in vent if v[4] > 1], .3, CREMA, None, s1=FIN)
    traseras = []
    for v in vent:
        m.ventana(ne, v, 2, MARCO, CRISTAL if v[4] < 2 else VIDRIO, float(azar.choice([0, 0, .25, .5])) if v[4] > 1 else 0, hondo=.13, dos_caras=v[4] < 2)
        m.bloque(ne, (v[0] - .02, -.02, v[2] - .72), (v[1] + .02, 0, v[2] - .06), (168, 104, 82), "ladrillo_visto") if v[4] else None
    for i in range(1, 5):
        m.bloque(ne, (0, -.05, piso[i] - .22), (FIN, 0, piso[i] - .02), (204, 190, 164), "muro_revoco")
    m.bloque(ne, (-.1, -.12, cima + .30), (FIN + .1, .3, cima + .42), (196, 184, 160), "muro_piedra")
    # --- Lado del patio, con los dos entrantes de los nucleos de escalera ---
    pts = [C + np.array((-34.6, 15.5)), k(-9.2, -3.8), k(-8.4, -2.8), k(-6.1, -4.6), k(-6.9, -5.6), k(-2.5, -9), k(-1.8, -8), k(.5, -9.8), k(-.2, -10.7), k(35.8, -38.2)]
    for a, b in zip(pts[:-1], pts[1:]):
        pl = Plano(a, b)
        v = []
        for i in range(5):
            if pl.largo > 10:
                v += [(x0, x1, piso[i] + .95, piso[i] + 2.75, i) for x0, x1, *_ in huecos(3.0 if a is pts[0] else .5, pl.largo - .5, 2.85, 2.2, 0, 1)]
            elif pl.largo > 5:
                v += [(x0, x1, piso[i] + 1.9, piso[i] + 3.1, i) for x0, x1, *_ in huecos(.6, pl.largo - .6, 2.2, 1.3, 0, 1)]
        for i in range(3):
            z0, z1 = (z - 1.2, piso[1] - .1) if i == 0 else (piso[1] - .1, piso[2] - .1) if i == 1 else (piso[2] - .1, cima + .35)
            m.muro(pl, z0, z1, [x for x in v if min(x[4], 2) == i], .3, LADRILLO if i == 0 else CREMA, PARED if i < 2 else None, z0_dentro=max(z0, piso[i]), z1_dentro=min(z1, piso[i] + 3.1))
        for x in v:
            m.ventana(pl, x, 3 if pl.largo > 10 else 2, MARCO, CRISTAL if x[4] < 2 else VIDRIO, float(azar.choice([0, 0, .3, .6])) if x[4] > 1 else 0, hondo=.13, dos_caras=x[4] < 2)
        m.bloque(pl, (-.05, -.10, cima + .30), (pl.largo + .05, .3, cima + .42), (196, 184, 160), "muro_piedra")

    # --- Puerta principal, con marquesina, nombre y escudo inventados ---
    a, b = entrada
    zf = float(suelo([ne((a + b) / 2, -1.5, 0)[:2]])[0])
    for x0, x1 in ((a, a + .95), (b - .95, b)):
        m.cristalera(ne, x0, x1, z, z + 2.5, .16, 1, 2, .07, .07, MARCO, CRISTAL, True)
    for x in (a + 1.02, b - 1.02):                                                          # las dos hojas centrales, abiertas hacia dentro
        g = ne.gira(x, .2)
        m.cristalera(g, 0, .92, z + .01, z + 2.42, -.03, 1, 2, .08, .06, MARCO, CRISTAL, True)
    m.forjado(shapely.Polygon([ne(x, d, 0)[:2] for x, d in ((a - 1, -2.4), (b + 1, -2.4), (b + 1, .1), (a - 1, .1))]), z + 2.75, z + 3.02, (236, 232, 222), "muro_revoco")
    for x in (a - .7, b + .7):
        m.tubo([ne(x, -2.1, zf - .2), ne(x, -2.1, z + 2.76)], .07, MARCO[0], "pintura", 12)
    m.letras(ne, "COLEGIO VALDELARCA", (a + b) / 2, z + 3.18, .36, 0, .05, (28, 58, 132), "pintura", "sans", True, 6.4)
    m.bloque(ne, (a - .6, -1.6, min(zf, z) - .2), (b + .6, 0, z - .005), (176, 168, 156), "muro_piedra")
    m.luz(ne((a + b) / 2, -1.2, z + 2.7), 1.5, .5, 3500, 3600, 6)

    # --- Dentro: pasillo del lado de la calle y aulas al patio, en la baja y la primera ---
    dentro = shapely.buffer(shapely.Polygon([k(41.9, -31), ne(FIN, 0, 0)[:2], *pts]), -.28, join_style="mitre")
    P0, P1 = 2.95, 3.07                          # tabique del pasillo
    escalera = (48.9, 54.0)
    hueco_esc = shapely.Polygon([ne(s, d, 0)[:2] for s, d in ((escalera[0], P1 + .5), (escalera[1], P1 + .5), (escalera[1], 9.1), (escalera[0], 9.1))])
    m.planta(shapely.buffer(dentro, .2, join_style="mitre"), z, *TERRAZO)
    m.forjado(shapely.difference(dentro, hueco_esc), z + 3.1, piso[1], (244, 243, 238), "liso", TERRAZO)
    m.planta(dentro, piso[1] + 3.1, (244, 243, 238), "liso", True)
    baja = [(.35, 9.4), (9.5, 18.0), (18.1, 26.7), (26.8, 35.7), (57.3, 65.4), (65.5, 73.6), (73.7, 81.7), (81.8, 88.6)]
    vestibulo = (35.8, 45.7)
    for i in range(2):
        zz, alto = piso[i], piso[i] + 3.1
        cuartos = baja if i == 0 else baja[:3] + [(26.8, 35.7), (35.8, 45.7)] + baja[4:]
        puertas = [(b - 1.25, b - .30, zz, zz + 2.1) for a, b in cuartos]
        pasos = puertas + [(escalera[0], escalera[1], zz, zz + 2.6)] + ([(vestibulo[0] + .5, vestibulo[1] - .5, zz, zz + 2.7)] if i == 0 else [])
        t = Plano(ne(0, P0, 0)[:2], ne(FIN, P0, 0)[:2])
        m.muro(t, zz, alto, pasos, P1 - P0, PARED, PARED, ((214, 208, 194), "liso"), .3, FIN - .3)
        for x0, x1, *_ in puertas:
            for xx in (x0 - .05, x1):
                m.bloque(t, (xx, -.02, zz), (xx + .05, P1 - P0 + .02, zz + 2.15), (70, 118, 134), "pintura")
            m.bloque(t, (x0 - .05, -.02, zz + 2.10), (x1 + .05, P1 - P0 + .02, zz + 2.16), (70, 118, 134), "pintura")
            m.pone("puerta_aula", t(x1 - .02, P1 - P0 + .04, zz), t.mira(-.12, 1))
        # friso de azulejo en el pasillo, a los dos lados
        libres, x = [], .3
        for x0, x1, *_ in sorted(pasos):
            libres.append((x, x0 - .05))
            x = x1 + .05
        for x0, x1 in libres + [(x, FIN - .3)]:
            if x1 - x0 > .1:
                m.bloque(t, (x0, -.015, zz), (x1, 0, zz + .92), *FRISO)
        for x0, x1 in (((.3, entrada[0] - .05), (entrada[1] + .05, FIN - .3)) if i == 0 else ((.3, FIN - .3),)):
            m.bloque(ne, (x0, .30, zz), (x1, .315, zz + .92), *FRISO)
        # tabiques entre cuartos
        cortes = sorted({a for a, _ in cuartos} | {b for _, b in cuartos} | {escalera[0] - .1, escalera[1] + .1} | set(vestibulo))
        for s in cortes:
            if .5 < s < FIN - .5 and not (i == 0 and False):
                fondo = 8.1 if 45.7 < s < 48.6 or 54.15 < s < 57.2 else 9.4
                m.bloque(ne, (s - .05, P1, zz), (s + .05, fondo, alto), *PARED)
        for j, (a, b) in enumerate(cuartos):
            _aula(m, ne, a + .06, b - .06, P1, 9.35, zz, alto, azar, "informatica" if (i, j) in ((1, 1), (1, 5)) else "aula")
        for s in np.arange(2.5, FIN, 4.2):
            m.pone("fluorescente", ne(s, 1.62, alto - .02), ne.mira(1, 0))
        for s in np.arange(6, FIN, 11.5):
            m.luz(ne(s, 1.62, alto - .15), 6.0, .5, 9000, 4300, 8.5)
        for s in (5.0, 13.6, 22.0, 60.4, 68.6, 77.0):
            m.pone("taquillas", ne(s, P0 - .02, zz), ne.mira(0, -1), 1, azar.uniform(.45, .55))
            m.pone("taquillas", ne(s + 1.2, P0 - .02, zz), ne.mira(0, -1), 1, azar.uniform(.45, .55))
        for s in (10.8, 30.0, 58.6, 75.2):
            m.pone("corcho", ne(s, P0 - .02, zz), ne.mira(0, -1))
            m.pone("banco_pasillo", ne(s, P0 - .35, zz), ne.mira(0, -1))
    for a, b in ((.24, .32), (FIN - .32, FIN - .24)):                                       # los dos extremos, contra las alas
        m.bloque(ne, (a, .2, z), (b, 9.5, piso[1] + 3.1), *PARED)
    m.pone("planta_maceta", ne(FIN - .9, 1.5, z), 0, 1.2), m.pone("planta_maceta", ne(.9, 1.5, z), 0, 1.2)
    # vestibulo
    m.pone("planta_maceta", ne(36.5, 8.4, z), 0, 1.2), m.pone("planta_maceta", ne(45.0, 7.6, z), 90, 1.15)
    m.bloque(ne, (36.0, 5.4, z), (36.7, 8.0, z + 1.05), (206, 150, 84), "madera")
    m.letras(Plano(ne(45.6, 9.36, 0)[:2], ne(35.9, 9.36, 0)[:2]), "COLEGIO VALDELARCA", 6.6, z + 2.72, .16, 0, .02, (28, 58, 132), "pintura", "sans", True, 3.4)
    for s in (38.4, 43.2):
        m.pone("banco_pasillo", ne(s, 5.2, z), ne.mira(1, 0))
    m.luz(ne(40.8, 6.0, z + 2.95), 4, 2, 15000, 4000, 9, True)
    for s in (38.2, 40.8, 43.4):
        m.pone("fluorescente", ne(s, 5.6, z + 3.08), ne.mira(1, 0))
    m.persona(ne(36.35 + .75, 6.7, z), ne.mira(1, -.2), False, -1, 1)                       # conserje; adulto, como todos
    # escalera de dos tramos hasta la primera planta; el arranque a la segunda esta cerrado
    s0, s1 = escalera
    med, medio = (s0 + s1) / 2, z + H / 2
    g = Plano(ne(s0, P1 + .55, 0)[:2], ne(s1, P1 + .55, 0)[:2])
    fin = m.escalera(g, .10, med - s0 - .12, 0, z, medio, .29)
    m.bloque(g, (.05, fin, medio - .18), (s1 - s0 - .05, 9.1 - P1 - .55, medio), *TERRAZO)
    n = int(np.ceil((H / 2) / .17))
    for j in range(n):                           # segundo tramo: vuelve hacia el pasillo
        y = fin - (j + 1) * (fin / n)
        m.bloque(g, (med - s0 + .12, y, medio + j * (H / 2) / n - .05), (s1 - s0 - .10, y + fin / n + .02, medio + (j + 1) * (H / 2) / n), *TERRAZO)
    for x, a, b in ((med - s0 - .10, z, medio), (med - s0 + .10, piso[1], medio)):
        m.tubo([g(x, 0, a + .95), g(x, fin, b + .95)], .025, (70, 118, 134), "pintura", 8)
        for u in np.linspace(0, 1, 9):
            p = g(x, fin * u, a + (b - a) * u)
            m.tubo([p, p + (0, 0, .95)], .010, (70, 118, 134), "pintura", 5)
    m.barandilla(Plano(ne(s0, P1 + .52, 0)[:2], ne(s1, P1 + .52, 0)[:2]), .1, med - s0 - .1, 0, piso[1], 1.0, (70, 118, 134))
    m.luz(ne(med, 6.4, piso[1] + 2.95), 2, 1, 9000, 4200, 9)

    # --- Ala de la calle de Valle Inclan: el testero de ladrillo con el rotulo ---
    te = Plano(k(67.8, -10.3), k(61.4, -5.4))
    zt = float(suelo([te(4, -1.0, 0)[:2]])[0])
    W, alero, cumbre = te.largo, 687.35, 688.55
    m.muro(te, zt - 1.2, alero, [(.7, 1.7, zt + 1.0, zt + 2.2)], .3, LADRILLO, None)
    q = te([0, W, W, W / 2, 0], [0] * 5, [alero, alero, alero + .02, cumbre, alero + .02])
    m.mete(q, (*(-te.n), 0), np.column_stack([[0, W, W, W / 2, 0], -q[:, 2]]), LADRILLO[0], [(0, 1, 2), (0, 2, 3), (0, 3, 4)], LADRILLO[1])
    m.cristalera(te, .7, 1.7, zt + 1.0, zt + 2.2, .12, 1, 1, .05, .06, MARCO, VIDRIO)
    for s0_, s1_ in ((0, W / 2), (W / 2, W)):
        a, b = (alero, cumbre) if s0_ == 0 else (cumbre, alero)
        v = te([s0_, s1_, s1_, s0_] * 2, [-.10] * 4 + [.25] * 4, [a, b, b + .14, a + .14] * 2)
        m.cuadros([v[[0, 1, 2, 3]], v[[3, 2, 6, 7]], v[[1, 0, 4, 5]]], np.zeros((3, 4, 2)), (206, 196, 178), "muro_piedra")
    m.letras(te, "VALDELARCA", W / 2 + .1, zt + 6.35, .82, 0, .10, (26, 52, 136), "pintura", "sans", True, 6.4)
    m.letras(te, "Centro educativo", W / 2 + 1.2, zt + 5.75, .26, 0, .06, (26, 52, 136), "pintura", "sans", True, 3.4)
    # emblema inventado: un arco de puente con tres hojas encima
    arco = lambda r, n=18: [te(W / 2 - 2.0 + r * np.cos(t), -.05, zt + 7.55 + r * np.sin(t)) for t in np.linspace(0, np.pi, n)]
    for r_ in (.62, .42):
        m.tubo(arco(r_), .045, (240, 178, 36), "pintura", 8, True)
    for x in (-.24, 0, .24):
        m.tubo([te(W / 2 - 2.0 + x, -.05, zt + 7.60), te(W / 2 - 2.0 + x * 1.5, -.05, zt + 7.84), te(W / 2 - 2.0 + x * 1.7, -.05, zt + 8.02)], [.02, .07, .01], (240, 178, 36), "pintura", 7, True)
    m.bloque(te, (1.4, -.05, zt + 3.45), (6.4, .0, zt + 5.05), (246, 246, 244), "pintura")
    m.bloque(te, (1.4, -.06, zt + 3.45), (6.4, -.05, zt + 3.80), (38, 104, 180), "pintura")
    m.letras(te, "Abierto al barrio", 4.3, zt + 4.42, .28, -.05, .01, (38, 104, 180), "pintura", "cursiva", True, 3.6)
    m.letras(te, "jornada de puertas abiertas", 4.3, zt + 4.06, .15, -.05, .01, (90, 92, 98), "pintura", "fina", True, 3.6)
    m.torno([(.0, 0)], BLANCO, "pintura") if False else None
    la = Plano(k(48.5, -36), k(67.8, -10.3))     # costado largo, con terrazas
    v = [(x0, x1, zt + .9 + 2.95 * i, zt + 2.3 + 2.95 * i, i) for i in range(3) for x0, x1, *_ in huecos(.8, la.largo - .8, 3.4, 1.5, 0, 1)]
    m.muro(la, zt - 1.2, 687.35, v, .3, ((218, 198, 168), "muro_revoco"), None)
    for j, x in enumerate(v):
        m.ventana(la, x, 2, (BLANCO, "pintura"), VIDRIO, float(azar.choice([0, .3, .6])), hondo=.13)
        if x[4] and (j % 9) in (2, 6):
            m.bloque(la, (x[0] - .5, -1.0, x[2] - 1.02), (x[1] + .5, 0, x[2] - .88), (206, 196, 178), "muro_revoco")
            m.bloque(la, (x[0] - .5, -1.0, x[2] - .88), (x[1] + .5, -.88, x[2] + .10), *LADRILLO)
            for sx in (x[0] - .5, x[1] + .38):
                m.bloque(la, (sx, -.88, x[2] - .88), (sx + .12, 0, x[2] + .10), *LADRILLO)
    m.bloque(la, (-.05, -.14, 687.27), (la.largo + .05, .25, 687.42), (196, 184, 160), "muro_piedra")

    # --- Tapia: panos blancos entre pilares de ladrillo, con su puerta en Blas Cabrera ---
    import geopandas as gpd
    zona = recintos()["colegio"]
    g = gpd.read_file(c.PROCESADOS / "cerramientos.gpkg", layer="muros", bbox=zona.bounds)
    lineas = shapely.line_merge(shapely.union_all(shapely.intersection(shapely.force_2d(g.geometry.values), zona)))
    porton = shapely.Point(*(C + np.array((58.4, 4.1)))).buffer(2.3)
    for l in shapely.get_parts(shapely.difference(lineas, porton)):
        if l.geom_type != "LineString" or l.length < 1.2:
            continue
        n = max(1, int(round(l.length / 3.9)))
        p = shapely.get_coordinates(shapely.line_interpolate_point(l, np.linspace(0, 1, n + 1), normalized=True))
        h = suelo(p)
        for a, b, ha, hb in zip(p[:-1], p[1:], h[:-1], h[1:]):
            pl = Plano(a, b)
            lo, hi = min(ha, hb), max(ha, hb)
            m.bloque(pl, (.2, -.09, lo - .5), (pl.largo - .2, .09, hi + 1.95), (238, 236, 230), "muro_revoco")
            m.bloque(pl, (.2, -.13, hi + 1.95), (pl.largo - .2, .13, hi + 2.02), (190, 184, 172), "muro_piedra")
        for a, ha in zip(p, h):
            pl = Plano(a - (.24, 0), a + (.24, 0)) if n < 1 else Plano(a, a + (p[-1] - p[0]) / max(np.linalg.norm(p[-1] - p[0]), 1e-6))
            m.bloque(pl, (-.24, -.24, ha - .5), (.24, .24, ha + 2.32), (156, 84, 68), "ladrillo_visto")
            m.bloque(pl, (-.28, -.28, ha + 2.32), (.28, .28, ha + 2.40), (150, 52, 42), "muro_piedra")
    c0 = C + np.array((58.4, 4.1))
    d = np.array((.787, -.617))
    for lado in (-1, 1):                         # hojas de la puerta, abiertas
        a = c0 + d * lado * 2.1
        zz = float(suelo([a])[0])
        pl = Plano(a, a + np.array((-d[1], d[0])) * -1.0)
        m.barandilla(pl, .1, 2.0, 0, zz + .05, 2.1, (28, 70, 54), .12)
    return m


# --- Auditorio del Parque de las Cruces -------------------------------------------------------------------------------

@lru_cache
def _gradas_oficiales():
    """Las lineas de la cartografia 1:1000: el borde de delante y los escalones de los lados, con su cota."""
    import geopandas as gpd
    caja = tuple(_planta(GRADAS).buffer(1).bounds)
    lee = lambda capa: [shapely.get_coordinates(x, include_z=True) for x in shapely.get_parts(gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer=capa, bbox=caja).geometry.values)]
    return lee("01_gradas_l"), lee("01_escalera_l")


def gradas(suelo) -> Obra:
    """El graderio frente al lago. Contorno, escaleras de los lados y cotas, de la cartografia; las 13 filas y los dos pasillos, contados en la ortofoto."""
    FILAS, COLOR = 13, ((198, 190, 176), "hormigon")
    PINTURA = ((176, 104, 78), (196, 140, 112), (212, 176, 150))          # pintura gastada, del teja de arriba al claro de abajo
    m = Obra()
    lineas, escalones = _gradas_oficiales()
    borde = shapely.boundary(_planta(GRADAS))
    delante = max((x for x in lineas if len(x) > 8 and np.ptp(x[:, 0]) > 30), key=len)
    pl = Plano(*sorted((delante[0, :2], delante[-1, :2]), key=lambda p: p[0]))
    a_local = lambda q: np.column_stack([(q[:, :2] - pl.p) @ pl.t, (q[:, :2] - pl.p) @ pl.n])
    f = a_local(delante)
    f = f[f[:, 0].argsort()]
    frente = lambda s: np.interp(s, f[:, 0], f[:, 1])
    # Los escalones de cada lado, de izquierda a derecha: (dentro, fuera, cota)
    centro = np.array([pl.largo / 2, -6.0])                              # por delante de todo, para ordenar los lados por angulo
    lados = []
    for q in [*escalones, *(x for x in lineas if len(x) == 2)]:
        p = a_local(q)
        fuera = shapely.distance(borde, shapely.points(q[:, :2])) < .06
        if len(p) > 1 and fuera[[0, -1]].sum() == 1 and np.linalg.norm(p[-1] - p[0]) > 1.4:
            i, o = (p[0], p[-1]) if fuera[-1] else (p[-1], p[0])
            lados.append((*i, *o, float(np.nanmean(q[:, 2]))))
    lados = np.array(sorted(lados, key=lambda x: np.arctan2(x[1] - centro[1], centro[0] - x[0])))
    cota = lados[:, 4]
    alto_fila = cota[len(cota) // 2 - 2:len(cota) // 2 + 2].min()
    bajo = min(float(np.min(suelo(pl([0, pl.largo / 2, pl.largo], [-2, 2, -2], 0)[:, :2]))), alto_fila - 3) - .5
    pon = lambda poligono, z, color, lado=None: [m.forjado(shapely.Polygon(pl(*shapely.get_coordinates(g.exterior).T, 0)[:, :2]), bajo, z, *(lado or color), arriba=color)
                                                 for g in shapely.get_parts(poligono) if g.geom_type == "Polygon" and g.area > .02]
    # Filas: siguen la curva de delante; la primera, a la altura de sentarse
    dentro = shapely.make_valid(shapely.Polygon(np.vstack([lados[:, :2], f[::-1]])))
    fondo = float(lados[:, 1].max() - frente(centro[0]))
    ancho, s = fondo / FILAS, np.linspace(-4, pl.largo + 4, 60)
    z0 = alto_fila - (FILAS - 1) * .285
    pasillo = shapely.union_all([shapely.Polygon([(a - .65, -3), (a + .65, -3), (b + .65, 30), (b - .65, 30)]) for a, b in ((15.4, 11.6), (30.1, 33.4))])
    for k in range(FILAS):
        franja = shapely.Polygon(np.vstack([np.column_stack([s, frente(s) + k * ancho]), np.column_stack([s, frente(s) + (k + 1) * ancho if k < FILAS - 1 else frente(s) + 60])[::-1]]))
        fila, z = shapely.intersection(dentro, franja), z0 + k * .285
        pon(shapely.difference(fila, pasillo), z, COLOR, (PINTURA[min(2, (FILAS - 1 - k) * 3 // FILAS)], "hormigon"))
        paso = shapely.intersection(fila, pasillo)
        pon(paso, z, ((176, 170, 158), "hormigon"))
        if k < FILAS - 1:
            medio = shapely.Polygon(np.vstack([np.column_stack([s, frente(s) + (k + .62) * ancho]), np.column_stack([s, frente(s) + (k + 1) * ancho])[::-1]]))
            pon(shapely.intersection(paso, medio), z + .1425, ((206, 200, 188), "hormigon"))
    # Las escaleras de los lados, con su murete por fuera
    for a, b in zip(lados[:-1], lados[1:]):
        z = min(a[4], b[4])
        pon(shapely.make_valid(shapely.Polygon([a[:2], b[:2], b[2:4], a[2:4]])), z, ((206, 200, 188), "hormigon"))
        t, u = (a[2:4] - a[:2]) / np.linalg.norm(a[2:4] - a[:2]), (b[2:4] - b[:2]) / np.linalg.norm(b[2:4] - b[:2])
        pon(shapely.make_valid(shapely.Polygon([a[2:4] - t * .32, b[2:4] - u * .32, b[2:4], a[2:4]])), max(a[4], b[4]) + .42, ((222, 217, 206), "hormigon"))
    # De la explanada al primer escalon de cada lado
    for x, signo in ((lados[0], -1), (lados[-1], 1)):
        i, o = x[:2], x[2:4]
        t = (o - i) / np.linalg.norm(o - i)
        baja = np.array([t[1], -t[0]]) * (1 if (np.array([t[1], -t[0]]) @ (0, -1)) > 0 else -1)
        pie = float(np.min(suelo(pl(*(np.array([i, o]) + baja * 2.4).T, 0)[:, :2])))
        n = int(np.ceil(max(0, x[4] - pie - .02) / .17))
        for k in range(1, n):
            q = [i + baja * (k - 1) * .32, o + baja * (k - 1) * .32, o + baja * k * .32, i + baja * k * .32]
            pon(shapely.make_valid(shapely.Polygon(q)), x[4] - k * (x[4] - pie) / n, ((206, 200, 188), "hormigon"))
    return m


def quiosco(suelo) -> Obra:
    """El de la plaza de la estacion, abierto hacia el viaducto."""
    m = Obra()
    _quiosco(m, QUIOSCO_ESTACION, (435438.0, 4470839.0), suelo, np.random.default_rng(15), "EL ANDÉN", (30, 52, 92), (180, 82, 58))
    return m


HITOS = {"mercado": (MERCADO, mercado), "biblioteca": (BIBLIOTECA, biblioteca), "colegio": (COLEGIO, colegio)}
AL_AIRE = {"gradas": (GRADAS, gradas), "estacion": (aluche.PIEZAS[2], aluche.estacion),           # lo que va sobre el terreno, sin quitarlo
           "comercial": (comercial.EDIFICIO, comercial.centro), "quiosco": (QUIOSCO_ESTACION, quiosco)}


@lru_cache
def rehechas(id_3d: int):
    """La linea en planta de las paredes que se dibujan aqui y la altura hasta la que llegan."""
    m, b, k = Sitio(MERCADO, M), Sitio(BIBLIOTECA, B), Sitio(COLEGIO, C)
    if id_3d == comercial.EDIFICIO:
        return shapely.union_all(comercial.lineas()), 9999
    if id_3d == MERCADO:
        lineas, techo = [shapely.Polygon([m(-31, 10.8), m(-21.8, -17.9), m(-9, -24.6), m(30, -11.9), m(18.1, 26.5)]).exterior], 678.4
    elif id_3d == BIBLIOTECA:
        lineas, techo = [shapely.buffer(_planta(BIBLIOTECA), 0).exterior], 686.0
    else:
        ne = Plano(k(41.9, -31), k(-34.6, 27.7))
        lineas, techo = [shapely.LineString([ne.p, ne(89, 0, 0)[:2]]), shapely.LineString([k(-32, 13.5), k(-9.2, -3.8), k(-8.4, -2.8), k(-6.1, -4.6), k(-6.9, -5.6), k(-2.5, -9), k(-1.8, -8), k(.5, -9.8), k(-.2, -10.7), k(35.8, -38.2)]),
                         shapely.LineString([k(48.5, -36), k(67.8, -10.3), k(61.4, -5.4)])], 9999
    return shapely.union_all([shapely.LineString(shapely.get_coordinates(x)) for x in lineas]), techo


def recorta(id_3d: int, v: np.ndarray, caras: np.ndarray, material: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Lo que se queda del modelo municipal: los tejados y las paredes que aqui no se han vuelto a hacer. Las que cruzan por dentro del interior se
    cortan a la altura del techo. Devuelve los vertices y que triangulos se usan."""
    linea, techo = rehechas(id_3d)
    t = v[caras]
    lejos = np.max([shapely.distance(linea, shapely.points(t[:, j, :2])) for j in range(3)], axis=0)
    fuera = (material == 0) & (lejos < .32) & (t[:, :, 2].min(1) < techo - .5)
    if id_3d == comercial.EDIFICIO:
        medio = shapely.points(t.mean(1)[:, :2])
        fuera |= (material == 0) & shapely.contains(comercial.hueco(), medio) & (t[:, :, 2].min(1) < 676.5)
        return v, ~(fuera | (material == 1) & shapely.contains(comercial.sin_techo(), medio))
    nombre, corte = {MERCADO: ("mercado", 677.6), BIBLIOTECA: ("biblioteca", 685.3), COLEGIO: ("colegio", 686.3)}[id_3d]
    cruza = (material == 0) & shapely.contains(shapely.buffer(interiores()[nombre], -.05), shapely.points(t.mean(1)[:, :2])) & (t[:, :, 2].min(1) < corte)
    fuera |= cruza & (t[:, :, 2].max(1) < corte + .5)
    v = v.copy()
    toca = np.unique(caras[cruza & ~fuera])
    v[toca, 2] = np.maximum(v[toca, 2], corte)
    return v, ~fuera


def _alturas(caja):
    import malla_suelo as ms
    clases, alturas = ms.Raster("clases_50cm.tif", caja, 1), ms.Raster("alturas_suelo_50cm.tif", caja)
    return lambda q: alturas.del_suelo(clases, *np.asarray(q, float).reshape(-1, 2).T)


@lru_cache
def celdas_de() -> dict:
    p = pd.read_csv(c.PROCESADOS / "piezas_malla.csv").drop_duplicates("id_3d").set_index("id_3d").celda
    return {n: p[i] for n, (i, _) in HITOS.items()}


def celdas_al_aire() -> dict:
    p = pd.read_csv(c.PROCESADOS / "piezas_malla.csv").drop_duplicates("id_3d").set_index("id_3d").celda
    return {n: p[i] for n, (i, _) in AL_AIRE.items()}


def construye(nombre: str) -> Obra:
    i, hace = {**HITOS, **AL_AIRE}[nombre]
    b = _planta(i).bounds
    return hace(_alturas((b[0] - 60, b[1] - 60, b[2] + 60, b[3] + 60)))


def mete(p, celda: str) -> None:
    """Anade a un paquete de celda los edificios a mano que le tocan."""
    for nombre, suya in {**celdas_de(), **celdas_al_aire()}.items():
        if suya != celda:
            continue
        mete_obra(p, nombre, construye(nombre))


def mete_obra(p, nombre: str, o: Obra) -> None:
    v, n, uv, color, caras, mat = o.funde()
    ver = np.isin(mat, [i for i, x in enumerate(o.materiales) if x == "cristal"])
    origen = (*((v[:, :2].min(0) + v[:, :2].max(0)) / 2), v[:, 2].min())
    for sufijo, k, datos in (("", ~ver, {"hito": nombre}), ("_Cristal", ver, {"hito": nombre, "sin_nanite": True, "sin_sombra": True})):
        if k.any():
            usa, f = np.unique(caras[k], return_inverse=True)
            p.malla(f"SM_Hito_{nombre}{sufijo}", "hito", v[usa], n[usa], [uv[usa]], color[usa], f.reshape(-1, 3), mat[k], o.materiales, origen=origen, datos=datos)
    t = pd.DataFrame(o.muebles, columns=["familia", "modelo", "e", "n", "h", "giro", "ex", "ey", "ez", "tono"])
    for (familia, modelo), g in t.groupby(["familia", "modelo"]):
        p.pone(familia, modelo, g[["e", "n", "h"]].to_numpy(), g.giro.to_numpy(), 0.0, g[["ex", "ey", "ez"]].to_numpy(), np.column_stack([g.tono, 0 * g.tono]))
    for x in o.luces:
        p.luz(*x)


def main() -> int:
    sale = c.PROYECTO / "Content/LatinaSur/Generado/Datos"
    sale.mkdir(parents=True, exist_ok=True)
    filas = []
    for nombre in (*HITOS, *AL_AIRE, "cercanias"):
        o = cercanias.obra() if nombre == "cercanias" else construye(nombre)
        v, *_, caras, _ = o.funde()
        print(f"{nombre}: {len(caras)} triangulos, {len(o.muebles)} muebles, {len(o.luces)} luces, {len(o.gente)} personas")
        filas += o.gente
    with open(sale / "gente_fija.csv", "w", encoding="utf-8", newline="\n") as f:
        f.write("x,y,z,giro,sentado,quien,ropa\n")
        for e, n, h, giro, sentada, quien, ropa in filas:
            f.write("{:.0f},{:.0f},{:.0f},{:.0f},{},{},{}\n".format(*c.a_unreal(e, n, h), giro, sentada, quien, ropa))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
