"""El tren del metro y el poste de las bocas, dibujados por programa. Diseno, colores y emblema propios: no copian los de ningun metro.

Metros, el tren hacia +x y el origen en la cabeza del carril. Las medidas (coche de 15 m, bogies a 5, puertas en -5, 0 y 5 y piso a 1,08) las
repite LatinaSurMetro.cpp: si se cambian aqui, hay que cambiarlas alli. Las puertas van aparte para que se abran: tren_hojas_a corre hacia -x
y tren_hojas_b hacia +x, las del lado derecho; para el izquierdo se giran media vuelta.
"""
from __future__ import annotations

from contextlib import contextmanager

import numpy as np

from formas import Cuerpo, unitario
from modelos import modelo
from obra import Obra, Plano

LARGO, MEDIO, PISO, ALTO, CURVA = 15.0, 1.17, 1.08, 3.22, .30
PUERTAS, HUECO = (-5.0, 0.0, 5.0), 1.30
CREMA, VERDE, NOCHE, TEJA, GRIS, NEGRO, AMARILLO = (236, 228, 212), (31, 91, 67), (20, 32, 43), (180, 82, 58), (126, 130, 134), (28, 30, 32), (242, 182, 50)
DESTINO, EMBLEMA = "LÍNEA 5", "M"


@contextmanager
def _librea(**cambia):
    """Mientras dura, el mismo tren con otros colores y otro letrero."""
    antes = {k: globals()[k] for k in cambia}
    globals().update(cambia)
    try:
        yield
    finally:
        globals().update(antes)


CERCANIAS = dict(CREMA=(240, 241, 238), VERDE=(36, 62, 112), TEJA=(52, 88, 146), DESTINO="CERCANÍAS", EMBLEMA="C")


def _lados(x0: float, x1: float):
    """Las dos paredes, con el interior a la izquierda; s empieza en x0 en la derecha y en x1 en la izquierda."""
    return ((Plano((x0, -MEDIO), (x1, -MEDIO)), lambda x: x - x0), (Plano((x1, MEDIO), (x0, MEDIO)), lambda x: x1 - x))


def _ventanas(x1: float) -> list:
    v = [(-4.12, -2.58), (-2.42, -.88), (.88, 2.42), (2.58, 4.12), (-7.20, -5.88)]
    return v + ([(5.88, 7.20)] if x1 > 7.3 else [])


def _caja(m: Cuerpo, x0: float, x1: float) -> None:
    for pl, s in _lados(x0, x1):
        par = lambda a, b: tuple(sorted((s(a), s(b))))
        puertas = [par(p - HUECO / 2, p + HUECO / 2) for p in PUERTAS]
        lunas = [par(a, b) for a, b in _ventanas(x1)]
        forro = ((206, 210, 206), "liso")
        for z0, z1, color, con in ((.80, 1.50, VERDE, False), (1.50, 1.62, AMARILLO, False), (1.62, 2.84, CREMA, True), (2.84, ALTO, NOCHE, False)):
            h = [(a, b, PISO - .02, 3.10) for a, b in puertas] + ([(a, b, 1.72, 2.72) for a, b in lunas] if con else [])
            Obra.muro(m, pl, z0, z1, h, .06, (color, "esmalte"), forro, ((70, 74, 78), "pintura"))
    # Techo en arco y su forro
    a = np.linspace(0, np.pi, 17)
    y, z = -MEDIO * np.cos(a), ALTO + CURVA * np.sin(a) ** .8
    n = unitario(np.stack([0 * a, -np.cos(a) * .8, np.sin(a) + .15], 1))
    v = np.concatenate([np.column_stack([np.full(17, x), y, z]) for x in (x0, x1)])
    i = np.arange(16)[:, None]
    m.mete(v, np.concatenate([n, n]), np.column_stack([v[:, 0], v[:, 1]]), GRIS, np.concatenate([i + (0, 17, 18), i + (0, 18, 1)]), "pintura")
    eje = Plano((x0, 0), (x1, 0))
    L = x1 - x0
    Obra.bloque(m, eje, (0, -MEDIO + .05, ALTO - .04), (L, MEDIO - .05, ALTO), (226, 228, 224), "liso")
    Obra.bloque(m, eje, (0, -MEDIO + .05, PISO - .10), (L, MEDIO - .05, PISO), (74, 82, 86), "terrazo")
    for d in (-.42, .42):
        Obra.bloque(m, eje, (.3, d - .06, ALTO - .06), (L - .3, d + .06, ALTO - .04), (255, 250, 240), "luz")
    # Asientos corridos, barras y equipos del techo
    for a, b in ((-4.15, -.85), (.85, 4.15), (-7.25, -5.85), *(((5.85, 7.25),) if x1 > 7.3 else ())):
        for g in (-1, 1):
            Obra.bloque(m, eje, (a - x0, g * (MEDIO - .08), PISO + .30), (b - x0, g * (MEDIO - .52), PISO + .44), TEJA, "plastico")
            Obra.bloque(m, eje, (a - x0, g * (MEDIO - .08), PISO + .44), (b - x0, g * (MEDIO - .14), PISO + .60), TEJA, "plastico")
            Obra.bloque(m, eje, (a - x0 + .1, g * (MEDIO - .10), PISO), (b - x0 - .1, g * (MEDIO - .34), PISO + .30), (60, 64, 68), "pintura")
            for x in (a, b):
                m.tubo([(x, g * (MEDIO - .50), PISO), (x, g * (MEDIO - .50), ALTO - .04)], .017, AMARILLO, "pintura", 8)
    for x in PUERTAS:
        m.tubo([(x, 0, PISO), (x, 0, ALTO - .04)], .018, AMARILLO, "pintura", 8)
    for g in (-.62, .62):
        m.tubo([(x0 + .4, g, ALTO - .14), (x1 - .4, g, ALTO - .14)], .015, AMARILLO, "pintura", 6)      # por encima de la cabeza: la persona mide 1,84
    for x in (-3.4, 3.4):
        Obra.bloque(m, eje, (x - 1.3 - x0, -.72, ALTO + .22), (x + 1.3 - x0, .72, ALTO + .50), (150, 154, 156), "pintura")
        Obra.bloque(m, eje, (x - 1.1 - x0, -.50, ALTO + .50), (x + 1.1 - x0, .50, ALTO + .52), (64, 68, 70), "pintura")
    # Bajos y bogies
    Obra.bloque(m, eje, (.1, -MEDIO + .12, .72), (L - .1, MEDIO - .12, PISO - .10), NEGRO, "pintura")
    for a, b in ((-2.6, -.3), (.2, 2.5)):
        Obra.bloque(m, eje, (a - x0, -.98, .34), (b - x0, .98, .74), (52, 54, 56), "pintura")
    for x in (-5.0, 5.0):
        for g in (-1, 1):
            Obra.bloque(m, eje, (x - 1.35 - x0, g * .92, .36), (x + 1.35 - x0, g * .80, .62), (58, 60, 62), "pintura")
            for e in (-.95, .95):
                m.tubo([(x + e, g * .66, .42), (x + e, g * .79, .42)], .42, (120, 116, 110), "acero", 24, True)
        Obra.bloque(m, eje, (x - .35 - x0, -.80, .40), (x + .35 - x0, .80, .74), (46, 48, 50), "pintura")


def _testero(m: Cuerpo, x: float, fuera: int, puerta: bool = True) -> None:
    pl = Plano((x, -MEDIO), (x, MEDIO)) if fuera > 0 else Plano((x, MEDIO), (x, -MEDIO))
    h = [(MEDIO - .48, MEDIO + .48, PISO, 3.06)] if puerta else []
    Obra.muro(m, pl, .80, ALTO, h, .06, (NOCHE, "pintura"), ((206, 210, 206), "liso"), ((70, 74, 78), "pintura"))
    a = np.linspace(0, np.pi, 13)
    y, z = -MEDIO * np.cos(a) * fuera, ALTO + CURVA * np.sin(a) ** .8
    v = np.column_stack([np.full(13, x), y, z])
    k = np.arange(1, 12)[:, None]
    m.mete(v, (fuera, 0, 0), v[:, 1:], NOCHE, np.concatenate([np.zeros_like(k), k, k + 1], 1), "pintura")


def _fuelle(m: Cuerpo, x: float) -> None:
    """El paso entre coches, que cuelga del extremo delantero de cada uno."""
    eje = Plano((x, 0), (x + 1, 0))
    for k in range(5):
        q = k * .12
        r = .02 * (k % 2)
        for g in (-1, 1):
            Obra.bloque(m, eje, (q, g * (.52 + r), PISO - .06), (q + .12, g * .66, 3.12), (44, 46, 50), "tela")
        Obra.bloque(m, eje, (q, -.66, 3.06 - r), (q + .12, .66, 3.16), (44, 46, 50), "tela")
    Obra.bloque(m, eje, (0, -.52, PISO - .06), (.60, .52, PISO), (96, 98, 100), "acero")


@modelo("tren_coche")
def coche(m: Cuerpo):
    _caja(m, -LARGO / 2, LARGO / 2)
    _testero(m, LARGO / 2, 1)
    _testero(m, -LARGO / 2, -1)
    _fuelle(m, LARGO / 2)


@modelo("tren_cabina")
def cabina(m: Cuerpo):
    """El coche de los extremos: la cabina mira hacia +x."""
    X = 6.25
    _caja(m, -LARGO / 2, X)
    _testero(m, -LARGO / 2, -1)
    pl = Plano((X, -MEDIO), (X, MEDIO))
    Obra.muro(m, pl, PISO, ALTO, [], .05, (GRIS, "pintura"), ((206, 210, 206), "liso"))
    # El morro: una planta de cinco lados que se inclina hacia atras por encima del faro
    planta = np.array([(X, -MEDIO), (7.10, -1.12), (7.44, -.80), (7.50, 0), (7.44, .80), (7.10, 1.12), (X, MEDIO)])
    z = np.array([.62, .80, 1.50, 1.62, 1.86, 3.00, ALTO, ALTO + CURVA * .94])
    atras = np.array([.06, 0, 0, .01, .05, .40, .52, .95])
    tapa = lambda k: np.column_stack([np.maximum(X, planta[:, 0] - atras[k] * (planta[:, 0] - X) / 1.25), planta[:, 1] * (1 if k < 6 else 1 if k == 6 else .62), np.full(7, z[k])])
    capas = [tapa(k) for k in range(8)]
    colores = [(NEGRO, "pintura"), (VERDE, "esmalte"), (AMARILLO, "esmalte"), (CREMA, "esmalte"), None, (NOCHE, "esmalte"), (GRIS, "pintura")]
    for k in range(7):
        a, b = capas[k], capas[k + 1]
        for j in range(6):
            color = colores[k]
            if color is None:                    # la luna, partida en tres, y un poco de chapa a los lados
                color = ((18, 24, 30), "vidrio")
            m.cuadros([[a[j], a[j + 1], b[j + 1], b[j]]], np.zeros((1, 4, 2)), *color)
    t = capas[-1]
    m.mete(t, (0, 0, 1), t[:, :2], GRIS, [(0, j, j + 1) for j in range(1, 6)], "pintura")
    eje = Plano((X, 0), (X + 1, 0))
    for j in (2, 4):                             # montantes de la luna
        a, b = capas[4][j], capas[5][j]
        m.tubo([a, b], .035, NOCHE, "esmalte", 6)
    # Letrero de destino, enganche, limpiaparabrisas y emblema
    f = Plano((7.12, .62), (7.12, -.62))
    Obra.bloque(m, f, (.12, -.02, 3.05), (1.12, .10, 3.19), (12, 12, 12), "vidrio")
    Obra.letras(m, Plano((7.14, -.62), (7.14, .62)), DESTINO, .62, 3.075, .09, 0, .01, (255, 190, 70), "luz")
    m.tubo([(7.35, 0, .60), (7.95, 0, .60)], .09, (54, 56, 58), "pintura", 10, True)
    Obra.bloque(m, eje, (1.2, -.75, .40), (1.32, .75, .62), (54, 56, 58), "pintura")
    for g in (-.34, .34):
        m.tubo([(7.47, g, 1.84), (7.26, g * .6, 2.60)], .010, NEGRO, "plastico", 5)
    a = np.linspace(0, 2 * np.pi, 25)[:-1]
    d = np.column_stack([np.full(24, 7.515), .20 * np.cos(a), 1.16 + .20 * np.sin(a)])
    m.mete(d, (1, 0, 0), d[:, 1:], AMARILLO, [(0, j, j + 1) for j in range(1, 23)], "pintura")
    Obra.letras(m, Plano((7.52, -.5), (7.52, .5)), EMBLEMA, .5, 1.07, .18, 0, .01, NOCHE)
    # Pantografo plegado a medias
    x = -4.2
    Obra.bloque(m, Plano((x - .7, 0), (x + 1, 0)), (0, -.55, ALTO + .30), (1.4, .55, ALTO + .36), (70, 72, 74), "pintura")
    for g in (-.40, .40):
        m.tubo([(x + .5, g, ALTO + .36), (x - .75, g * .8, ALTO + .80), (x + .25, g * .6, ALTO + 1.30)], .02, (150, 60, 50), "pintura", 6)
    m.tubo([(x + .25, -.80, ALTO + 1.32), (x + .25, .80, ALTO + 1.32)], .025, (90, 92, 94), "acero", 6)


def _lunas(m: Cuerpo, x1: float) -> None:
    for pl, s in _lados(-LARGO / 2, LARGO / 2):
        for a, b in _ventanas(x1):
            a, b = sorted((s(a), s(b)))
            q = pl([a, b, b, a], [.03] * 4, [1.72, 1.72, 2.72, 2.72])
            for r in (q, q[::-1]):
                m.cuadros([r], np.zeros((1, 4, 2)), (150, 176, 182, 46), "cristal")


@modelo("tren_lunas", sin_nanite=True, sin_choque=True, sin_sombra=True)
def lunas(m: Cuerpo):
    _lunas(m, 0)


@modelo("tren_lunas_b", sin_nanite=True, sin_choque=True, sin_sombra=True)
def lunas_b(m: Cuerpo):
    _lunas(m, LARGO / 2)


def _hoja(m: Cuerpo, lado: int) -> None:
    pl = Plano((-LARGO / 2, -MEDIO - .03), (LARGO / 2, -MEDIO - .03))
    for x in PUERTAS:
        a, b = (x - HUECO / 2 - .02, x) if lado < 0 else (x, x + HUECO / 2 + .02)
        a, b = a + LARGO / 2, b + LARGO / 2
        Obra.muro(m, pl, PISO, 3.12, [(a + .14, b - .14, 1.66, 2.82)], .035, (TEJA, "esmalte"), ((190, 194, 192), "liso"), (NEGRO, "plastico"), s0=a, s1=b)
        c = b if lado < 0 else a
        Obra.bloque(m, pl, (c - .012, -.004, PISO), (c + .012, .04, 3.12), NEGRO, "plastico")
        Obra.bloque(m, pl, (a, 0, PISO), (b, .035, PISO + .01), NEGRO, "plastico")


@modelo("tren_hojas_a")
def hojas_a(m: Cuerpo):
    _hoja(m, -1)


@modelo("tren_hojas_b")
def hojas_b(m: Cuerpo):
    _hoja(m, 1)


def _pilotos(m: Cuerpo, color) -> None:
    for g in (-.78, .78):
        a = np.linspace(0, 2 * np.pi, 21)[:-1]
        d = np.column_stack([np.full(20, 7.47), g + .10 * np.cos(a), 1.33 + .10 * np.sin(a)])
        m.mete(d, (1, 0, 0), d[:, 1:], color, [(0, j, j + 1) for j in range(1, 19)], "luz")


@modelo("tren_faros", sin_choque=True, sin_sombra=True)
def faros(m: Cuerpo):
    _pilotos(m, (255, 250, 236))


@modelo("tren_colas", sin_choque=True, sin_sombra=True)
def colas(m: Cuerpo):
    _pilotos(m, (255, 40, 28))


def _con_librea(hace):
    def f(m: Cuerpo):
        with _librea(**CERCANIAS):
            hace(m)
    return f


for _n, _hace in (("coche", coche), ("cabina", cabina), ("hojas_a", hojas_a), ("hojas_b", hojas_b)):
    modelo(f"cerca_{_n}")(_con_librea(_hace))


@modelo("metro_poste")
def poste(m: Cuerpo):
    """Senala las bocas de las estaciones que no estan modeladas por dentro."""
    _poste(m, "METRO", VERDE)


@modelo("cerca_poste")
def poste_cercanias(m: Cuerpo):
    with _librea(**CERCANIAS):
        _poste(m, "CERCANÍAS", VERDE)


def _poste(m: Cuerpo, rotulo: str, fondo) -> None:
    m.torno([(.16, 0), (.16, .04), (.06, .06), (.055, 3.3)], NOCHE, "pintura", 14)
    for g in (1, -1):
        p = Plano((-.5 * g, 0), (.5 * g, 0))
        a = np.linspace(0, 2 * np.pi, 33)[:-1]
        for r, sale, color in ((.46, .05, NOCHE), (.40, .062, AMARILLO)):
            d = p(.5 + r * np.cos(a), -sale, 3.55 + r * np.sin(a))
            m.mete(d, np.array([*(-p.n), 0]), np.zeros((32, 2)), color, [(0, j, j + 1) for j in range(1, 31)], "esmalte")
        Obra.letras(m, p, EMBLEMA, .5, 3.55 - .17, .34, -.065, .012, NOCHE)
    a = np.linspace(0, 2 * np.pi, 33)
    q = lambda y: np.column_stack([.46 * np.cos(a), np.full(33, y), 3.55 + .46 * np.sin(a)])
    u, w = q(-.05), q(.05)
    m.cuadros(np.stack([u[:-1], w[:-1], w[1:], u[1:]], 1)[:, ::-1], np.zeros((32, 4, 2)), NOCHE, "pintura")
    Obra.bloque(m, Plano((-.45, 0), (.45, 0)), (0, -.05, 2.62), (.9, .05, 2.92), fondo, "esmalte")
    for g in (1, -1):
        Obra.letras(m, Plano((-.45 * g, 0), (.45 * g, 0)), rotulo, .45, 2.70, .14, -.05, .01, CREMA, ancho=.8)
