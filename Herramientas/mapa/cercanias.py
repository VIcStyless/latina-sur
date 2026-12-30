"""La estacion subterranea de Cercanias de Aluche: vestibulo, dos andenes a los lados de las vias y el tunel.

Donde caen las vias y los andenes sale de OpenStreetMap: por eso va en el paquete _osm de la celda y las vias en cercanias_osm.csv, aparte de
los datos municipales. La profundidad, el vestibulo, las escaleras y los acabados son interpretados: no son el plano real. Rotulos y emblema,
inventados. La bajada desde la plaza la dibuja estacion.py. Coordenadas del viaducto (viaducto.py): aqui las vias siguen casi la d.

  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/cercanias.py      escribe cercanias_osm.csv
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import shapely

import comun as c
import estacion as e
import viaducto as v
from obra import Obra, Plano

CELDA = "E01_S00"
PISO, TECHO = 656.62, 659.55                     # del vestibulo; encima queda la acera, a 659,7 en lo mas bajo
CARRIL = 651.25
ANDEN, TUNEL, SOLERA = CARRIL + 1.08, CARRIL + 4.95, CARRIL - .30
OESTE, ESTE = 132.2, 117.2                       # paredes largas del vestibulo
BOCA = (121.3, 29.8, 35.8)                       # el hueco por el que se entra: s, d y d
TORNOS, BORDE, PIE, FONDO = 37.0, 41.0, 48.6, 131.0      # d de la linea de tornos, del borde del vestibulo, del pie de las escaleras y del final del anden
NEGRO_N, NEGRO_S = -20.0, 190.0                  # donde acaba el tunel dibujado
PARADA = (PIE + FONDO) / 2
ESCALERAS = ((117.3, 119.9), (129.1, 131.9))
BLANCO, TEJA, PIEDRA, GRIS, NEGRO = (234, 235, 230), (180, 82, 58), (172, 168, 160), (150, 152, 150), (46, 46, 46)
M = v.mundo


@lru_cache
def ejes() -> tuple:
    """Los dos ejes de via, como (d, s): primero el que va hacia Laguna y despues el que va hacia Las Aguilas."""
    g = gpd.read_file(c.PROCESADOS / "osm" / "osm.gpkg", layer="ferrocarril", bbox=(435150, 4470700, 435560, 4471050))
    g = g[(g.railway == "rail") & (g.tunnel == "yes")]
    lineas = []
    for x in shapely.get_parts(shapely.line_merge(shapely.union_all(g.geometry.values))):
        s, d = v.local(*shapely.get_coordinates(x).T)
        k = np.argsort(d)
        if d.min() < NEGRO_N and d.max() > NEGRO_S - 5:
            lineas.append((d[k], s[k]))
    if len(lineas) != 2:
        raise SystemExit(f"se esperaban dos vias de Cercanias y hay {len(lineas)}")
    return tuple(sorted(lineas, key=lambda q: np.interp(PARADA, *q)))


def eje(via: int, d):
    return np.interp(d, *ejes()[via])


def pared(lado: int, d):
    """Las dos paredes largas: rectas junto a las escaleras y, desde su pie, paralelas a su via."""
    d = np.asarray(d, float)
    return (ESTE, OESTE)[lado] + eje(lado, np.maximum(d, PIE)) - eje(lado, PIE)


def filo(lado: int, d):
    """El canto del anden, a 1,30 m del eje de su via."""
    return eje(lado, d) + (-1.30, 1.30)[lado]


def _tira(m: Obra, d, a, b, color, mat: str) -> None:
    """Banda larga entre dos aristas (s, z). Vista de frente: en una pared del lado este, a abajo y b arriba; en la otra, al reves. Un suelo va de mas s a menos."""
    d = np.asarray(d, float)
    (sa, za), (sb, zb) = ((np.broadcast_to(np.asarray(q, float), d.shape) for q in x) for x in (a, b))
    pa, pb = np.column_stack([M(sa, d), za]), np.column_stack([M(sb, d), zb])
    w = float(np.hypot(np.mean(sb - sa), np.mean(zb - za)))
    uv = np.stack([np.column_stack([d[:-1], 0 * d[1:]]), np.column_stack([d[1:], 0 * d[1:]]), np.column_stack([d[1:], 0 * d[1:] - w]), np.column_stack([d[:-1], 0 * d[1:] - w])], 1)
    m.cuadros(np.stack([pa[:-1], pa[1:], pb[1:], pb[:-1]], 1), uv, color, mat)


def _barra(m: Obra, d, s0, s1, z0: float, z1: float, color, mat: str, caras: str = "aeo") -> None:
    """Pieza larga de seccion rectangular que sigue la via. caras: arriba, abajo, este (menos s) y oeste."""
    if "a" in caras:
        _tira(m, d, (s1, z1), (s0, z1), color, mat)
    if "b" in caras:
        _tira(m, d, (s0, z0), (s1, z0), color, mat)
    if "e" in caras:
        _tira(m, d, (s0, z1), (s0, z0), color, mat)
    if "o" in caras:
        _tira(m, d, (s1, z0), (s1, z1), color, mat)


def _tunel(m: Obra) -> None:
    for a, b in ((NEGRO_N, BORDE), (FONDO, NEGRO_S)):
        d = np.arange(a, b + .1, (b - a) / round((b - a) / 5))
        este, oeste = eje(0, d) - 2.25, eje(1, d) + 2.25
        _tira(m, d, (este, SOLERA), (este, TUNEL), (92, 90, 86), "hormigon")
        _tira(m, d, (oeste, TUNEL), (oeste, SOLERA), (92, 90, 86), "hormigon")
        _tira(m, d, (este, TUNEL), (oeste, TUNEL), (80, 78, 74), "hormigon")
        for lado, x in ((0, este), (1, oeste)):  # cables y pasarela
            g = 1 if lado == 0 else -1
            for z in (CARRIL + 1.9, CARRIL + 2.1, CARRIL + 2.3):
                q0, q1 = sorted((0, g * .07))
                _barra(m, d, x + q0, x + q1, z, z + .06, NEGRO, "plastico", "abeo")
        fin = Plano(M(eje(1, a) + 2.4, a), M(eje(0, a) - 2.4, a)) if a == NEGRO_N else Plano(M(eje(0, b) - 2.4, b), M(eje(1, b) + 2.4, b))
        for r in (fin, Plano(fin.q, fin.p)):
            m.cara(r, 0, r.largo, SOLERA, TUNEL, 0, (6, 6, 6), "tela")
    d = np.arange(NEGRO_N, NEGRO_S + .1, 5.0)
    _tira(m, d, (eje(1, d) + 2.3, SOLERA), (eje(0, d) - 2.3, SOLERA), (104, 100, 94), "hormigon")
    for via in (0, 1):
        x = eje(via, d)
        for g in (-.834, .834):
            _barra(m, d, x + g - .036, x + g + .036, SOLERA + .12, CARRIL, (128, 122, 114), "acero")
            _barra(m, d, x + g - .08, x + g + .08, SOLERA + .10, SOLERA + .13, (96, 76, 62), "acero")
        for k in np.arange(NEGRO_N + .4, NEGRO_S, 1.2):          # apoyos de hormigon bajo los carriles
            s = float(eje(via, k))
            p = Plano(M(s - 1.2, k - .13), M(s + 1.2, k - .13))
            m.bloque(p, (0, 0, SOLERA), (2.4, .26, SOLERA + .10), (142, 138, 130), "hormigon")
        _barra(m, d, x - .05, x + .05, CARRIL + 4.62, CARRIL + 4.74, (176, 180, 184), "acero", "abeo")        # catenaria rigida
        for k in np.arange(NEGRO_N + 3, NEGRO_S, 9.0):
            alto = TECHO if BORDE < k < FONDO else TUNEL
            m.tubo([(*M(eje(via, k), k), CARRIL + 4.72), (*M(eje(via, k), k), alto)], .035, (120, 124, 128), "acero", 6)


def _andenes(m: Obra) -> None:
    d = np.r_[np.arange(PIE, FONDO, 4.0), FONDO]
    todo = np.r_[np.arange(BORDE, PIE, 2.5), d]
    for lado, g in ((0, 1), (1, -1)):            # g: hacia donde queda la via
        muro, canto = pared(lado, d), filo(lado, d)
        entre = lambda a, b, z, col, mat, dd=d: _tira(m, dd, (np.maximum(a, b), z), (np.minimum(a, b), z), col, mat)
        entre(muro, canto, ANDEN, PIEDRA, "terrazo")
        corto = np.linspace(BORDE, PIE, 4)
        entre(np.full(4, ESCALERAS[lado][1 if g > 0 else 0] + g * .2), filo(lado, corto), ANDEN, PIEDRA, "terrazo", corto)
        x = filo(lado, todo)
        for a, b, color, mat in ((0, .30, (216, 212, 202), "hormigon"), (.34, .74, (226, 190, 58), "azulejo")):
            entre(x - g * a, x - g * b, ANDEN + .006, color, mat, todo)
        # canto del anden y hueco de debajo
        cara = lambda s, z0, z1, col: _tira(m, todo, (s, z0 if g > 0 else z1), (s, z1 if g > 0 else z0), col, "hormigon")
        cara(x, ANDEN - .22, ANDEN, (206, 202, 192))
        _tira(m, todo, (np.minimum(x, x - g * .35), ANDEN - .22), (np.maximum(x, x - g * .35), ANDEN - .22), (90, 88, 84), "hormigon")
        cara(x - g * .35, SOLERA, ANDEN - .22, (104, 100, 94))
        # Pared: azulejo claro, franja teja con el nombre y hormigon hasta el techo
        muro = pared(lado, todo)
        frente = lambda z0, z1, col, mat: _tira(m, todo, (muro, z0 if g > 0 else z1), (muro, z1 if g > 0 else z0), col, mat)
        frente(ANDEN - .1, ANDEN + .16, NEGRO, "terrazo")
        frente(ANDEN + .16, ANDEN + 2.55, BLANCO, "azulejo")
        frente(ANDEN + 2.55, ANDEN + 3.05, TEJA, "azulejo")
        frente(ANDEN + 3.05, TECHO, (188, 184, 176), "hormigon")
        for k in np.arange(PIE + 7, FONDO - 4, 13.0):
            a, b = M(pared(lado, k - 2), k - 2), M(pared(lado, k + 2), k + 2)
            p = Plano(b, a) if g > 0 else Plano(a, b)            # el interior, hacia la via
            r = Plano(p.q, p.p)                  # vista desde el anden
            m.letras(r, "Aluche", 2, ANDEN + 2.67, .27, -.03, .02, e.CREMA)
        for k in np.arange(PIE + 13.5, FONDO - 6, 26.0):         # bancos, plano de la linea y papelera
            a, b = M(pared(lado, k - 2), k - 2), M(pared(lado, k + 2), k + 2)
            r = Plano(a, b) if g > 0 else Plano(b, a)
            for x in (-3.0, 3.0):
                m.pone("banco_pasillo", (*r(2 + x, -.55, 0)[:2], ANDEN), r.mira(0, -1))
            m.pone("papelera", (*r(6.7, -.45, 0)[:2], ANDEN), 0, familia="Mobiliario")
            _plano_linea(m, r, 2.0, ANDEN)
        # Luminaria corrida, colgada sobre el anden
        s = (pared(lado, d) + filo(lado, d)) / 2
        _barra(m, d, s - .14, s + .14, ANDEN + 3.50, ANDEN + 3.62, (198, 200, 200), "pintura")
        _tira(m, d, (s - .10, ANDEN + 3.495), (s + .10, ANDEN + 3.495), (255, 250, 240), "luz")
        for k in np.arange(PIE + 3, FONDO, 6.0):
            x = float(np.interp(k, d, s))
            m.tubo([(*M(x, k), ANDEN + 3.6), (*M(x, k), TECHO)], .012, NEGRO, "acero", 5)
        for k in np.arange(PIE + 6, FONDO - 2, 12.4):
            m.luz((*M(np.interp(k, d, s), k), ANDEN + 3.42), .5, 9.0, 6200, 4200, 13)
        # Salida, sobre el pie de la escalera
        a, b = ESCALERAS[lado]
        p = Plano(M(b, PIE + .5), M(a, PIE + .5))
        m.bloque(p, (.2, -.05, ANDEN + 2.5), (p.largo - .2, .05, ANDEN + 2.9), e.VERDE, "pintura")
        for q in (p, Plano(p.q, p.p)):
            m.letras(q, "SALIDA   METRO   AUTOBUSES", p.largo / 2, ANDEN + 2.62, .15, -.05, .012, e.CREMA, ancho=2.0)
        for k in (.35, p.largo - .35):
            m.bloque(p, (k - .012, -.012, ANDEN + 2.9), (k + .012, .012, TECHO), NEGRO, "pintura")
        r = Plano(M(b, PIE + 14), M(a, PIE + 14))
        m.bloque(r, (.2, -.06, ANDEN + 2.55), (r.largo - .2, .06, ANDEN + 2.95), e.NOCHE, "pintura")     # a donde va cada via
        for y in (r, Plano(r.q, r.p)):
            m.letras(y, ("VÍA 1   LAGUNA", "VÍA 2   LAS ÁGUILAS")[lado], r.largo / 2, ANDEN + 2.68, .15, -.06, .012, (255, 200, 90), "luz", ancho=2.1)
        for k in (.35, r.largo - .35):
            m.bloque(r, (k - .012, -.012, ANDEN + 2.95), (k + .012, .012, TECHO), NEGRO, "pintura")
    # Techo con sus vigas, y el fondo del anden con la boca del tunel
    _tira(m, todo, (pared(0, todo), TECHO), (pared(1, todo), TECHO), (196, 192, 184), "hormigon")
    for k in np.arange(BORDE + 5.5, FONDO, 6.0):
        p = Plano(M(pared(0, k), k), M(pared(1, k), k))
        m.bloque(p, (0, -.22, TECHO - .50), (p.largo, .22, TECHO), (176, 172, 164), "hormigon")
    f = Plano(M(pared(1, FONDO), FONDO), M(pared(0, FONDO), FONDO))
    x = lambda s: float(pared(1, FONDO) - s)     # s del viaducto -> a lo largo de f
    a, b = x(eje(1, FONDO) + 2.25), x(eje(0, FONDO) - 2.25)
    m.muro(f, SOLERA, TECHO, [(a, b, SOLERA - 1, TUNEL)], .3, ((188, 184, 176), "hormigon"), ((188, 184, 176), "hormigon"))
    for s0, s1 in ((0, x(filo(1, FONDO))), (x(filo(0, FONDO)), f.largo)):                 # valla al final del anden
        e._hierro(m, f, s0 + .05, s1 - .05, .8, ANDEN, 1.15, 1.2, (190, 194, 196), 5)


def _plano_linea(m: Obra, r: Plano, s: float, z: float) -> None:
    """Panel con el plano de la linea, colgado en la pared; r: la pared vista desde el anden, de cara a quien mira."""
    m.bloque(r, (s - 1.7, -.07, z + 1.0), (s + 1.7, -.02, z + 2.1), e.CREMA, "pintura")
    m.letras(r, "CERCANÍAS", s - 1.55, z + 1.86, .13, -.07, .008, e.NOCHE, centro=False)
    m.bloque(r, (s - 1.4, -.082, z + 1.44), (s + 1.4, -.07, z + 1.50), (52, 86, 140), "pintura")
    for k, n in enumerate(("Las Águilas", "M. J. Freire", "Aluche", "Laguna")):
        x = s - 1.4 + k * 2.8 / 3
        m.bloque(r, (x - .05, -.092, z + 1.42), (x + .05, -.078, z + 1.52), TEJA if n == "Aluche" else e.NOCHE, "pintura")
        m.letras(r, n, x + (.12 if k == 0 else -.12 if k == 3 else 0), z + 1.24, .075, -.07, .006, e.NOCHE)


def _vestibulo(m: Obra) -> None:
    s0, d0, d1 = BOCA
    suelo = shapely.union_all([v.rectangulo(s0, d0, OESTE, TORNOS + .01), v.rectangulo(ESTE, TORNOS, OESTE, BORDE)])
    m.planta(suelo, PISO, (178, 174, 164), "terrazo")
    m.planta(suelo, TECHO, (206, 204, 198), "liso", True)
    # Los cuatro peldanos que bajan desde la entrada, con su pasamanos
    boca = Plano(M(s0, d1), M(s0, d0))           # interior hacia dentro del vestibulo (mas s)
    boca = boca if (boca.n @ v.T) > 0 else Plano(boca.q, boca.p)
    baja = (v.HONDO - PISO) / 4
    m.bloque(boca, (0, -.32, PISO - .1), (boca.largo, 0, v.HONDO), (200, 192, 178), "terrazo")
    for k in range(1, 4):
        m.bloque(boca, (0, (k - 1) * .32, PISO - .1), (boca.largo, k * .32, v.HONDO - k * baja), (200, 192, 178), "terrazo")
        m.bloque(boca, (0, k * .32 - .04, v.HONDO - k * baja), (boca.largo, k * .32, v.HONDO - k * baja + .004), (58, 56, 54), "pintura")
    for x in (.12, boca.largo / 2, boca.largo - .12):
        m.tubo([boca(x, -.25, v.HONDO + .92), boca(x, 1.35, PISO + .92)], .026, (200, 202, 204), "acero", 8)
        for y, z in ((-.2, v.HONDO), (1.25, PISO)):
            m.tubo([boca(x, y, z), boca(x, y, z + .95)], .02, (200, 202, 204), "acero", 6)
    # Paredes: azulejo hasta 2,10 m y teja encima
    puntos = [(s0, d1), (s0, TORNOS), (ESTE, TORNOS), (ESTE, BORDE)]
    otros = [(OESTE, BORDE), (OESTE, d0), (s0, d0)]
    for lista in (puntos, otros):
        for a, b in zip(lista[:-1], lista[1:]):
            p = Plano(M(*a), M(*b))
            p = p if shapely.contains(suelo, shapely.Point(p(p.largo / 2, .3, 0)[:2])) else Plano(p.q, p.p)
            for z0, z1, col, mat in ((PISO, PISO + .14, NEGRO, "terrazo"), (PISO + .14, PISO + 2.2, BLANCO, "azulejo"), (PISO + 2.2, TECHO, TEJA, "azulejo")):
                m.cara(p, 0, p.largo, z0, z1, 0, col, mat, True)
    m.muro(boca, PISO, TECHO + .3, [(.0, boca.largo, PISO - 1, 659.40)], .05, ((186, 190, 192), "liso"), (TEJA, "azulejo"))        # dintel de la entrada
    # Tornos
    t = Plano(M(s0, TORNOS), M(OESTE, TORNOS))   # interior hacia los andenes
    uno = 3.6 + np.arange(5) * 1.28
    for a, b in ((.02, uno[0] - .16), (uno[-1] + .16, t.largo - .02)):
        m.cristalera(t, a, b, PISO + .06, PISO + 1.15, -.02, max(1, int((b - a) / 1.8)), 1, .05, .04, ((190, 194, 198), "acero"), e.CRISTAL, True)
    for x in uno:
        m.bloque(t, (x - .13, -.65, PISO), (x + .13, .65, PISO + .98), (188, 192, 196), "acero")
        m.bloque(t, (x - .12, -.62, PISO + .98), (x + .12, .62, PISO + 1.02), (30, 32, 36), "plastico")
        for y in (-.56, .40):
            m.bloque(t, (x - .07, y, PISO + 1.02), (x + .07, y + .16, PISO + 1.03), (120, 226, 150), "luz")
    m.bloque(t, (uno[0] - .2, -.06, PISO + 2.42), (uno[-1] + .2, .06, PISO + 2.78), e.NOCHE, "pintura")
    for q, texto in ((t, "ANDENES   CERCANÍAS"), (Plano(t.q, t.p), "SALIDA   METRO   AUTOBUSES")):
        m.letras(q, texto, (uno[0] + uno[-1]) / 2 if q is t else t.largo - (uno[0] + uno[-1]) / 2, PISO + 2.52, .17, -.06, .012, e.CREMA)
    # Maquinas de billetes, en la pared del fondo, y plano de la linea
    p = Plano(M(OESTE, d0), M(s0, d0))
    p = p if (p.n @ v.N) > 0 else Plano(p.q, p.p)
    r = Plano(p.q, p.p)                          # la misma pared, de cara a quien mira
    for x in (2.2, 3.4, 4.6):
        m.bloque(r, (x - .4, -.62, PISO), (x + .4, -.02, PISO + 1.85), (40, 72, 128), "pintura")
        m.bloque(r, (x - .28, -.64, PISO + 1.05), (x + .28, -.62, PISO + 1.5), (170, 214, 236), "luz")
        m.bloque(r, (x - .28, -.64, PISO + .62), (x + .10, -.62, PISO + .92), (24, 26, 30), "plastico")
        m.letras(r, "BILLETES", x, PISO + 1.62, .10, -.62, .01, e.CREMA)
    _plano_linea(m, r, 7.6, PISO)
    m.pone("papelera", (*r(9.8, -.5, 0)[:2], PISO), 0, familia="Mobiliario")
    # Mirador sobre las vias, entre las dos escaleras, y frente del forjado
    b = Plano(M(ESTE, BORDE), M(OESTE, BORDE))   # interior hacia los andenes
    x0, x1 = ESCALERAS[0][1] - ESTE, ESCALERAS[1][0] - ESTE
    m.cara(b, x0, x1, TUNEL, PISO, 0, (176, 172, 164), "hormigon", True)
    m.bloque(b, (x0, -.10, PISO), (x1, 0, PISO + .12), (120, 124, 128), "acero")
    m.cristalera(b, x0, x1, PISO + .12, PISO + 1.12, -.08, 6, 1, .05, .05, ((120, 124, 128), "acero"), e.CRISTAL, True)
    for a, bb in ESCALERAS:
        m.escalera(b, a - ESTE, bb - ESTE, 0, PISO, ANDEN, (PIE - BORDE) / 26, (196, 190, 180), "terrazo")
        n = 26
        for k in range(n):                       # canto antideslizante
            y, z = (k + 1) * (PIE - BORDE) / n, PISO - k * (PISO - ANDEN) / n
            m.bloque(b, (a - ESTE, y - .035, z), (bb - ESTE, y, z + .004), (58, 56, 54), "pintura")
        for x in (a - ESTE + .07, bb - ESTE - .07):
            m.tubo([b(x, -.3, PISO + .92), b(x, .1, PISO + .92), b(x, PIE - BORDE, ANDEN + .92), b(x, PIE - BORDE + .35, ANDEN + .92)], .026, (200, 202, 204), "acero", 8)
    # Peto macizo entre cada escalera y la via; el murete de fuera, hasta la pared
    for s, t0 in ((ESCALERAS[0][1], .2), (ESCALERAS[1][0] - .2, .2)):
        q = [b(s - ESTE + k, y, z) for k, y, z in ((0, 0, SOLERA), (0, PIE - BORDE, SOLERA), (0, PIE - BORDE, ANDEN + 1.0), (0, 0, PISO + 1.0))]
        w = [np.asarray(x) + np.array([*(b.t * t0), 0.0]) for x in q]
        uv = [(0, 0), (PIE - BORDE, 0), (PIE - BORDE, -2), (0, -6.4)]
        m.cuadros([q, w[::-1]], [uv, uv[::-1]], (188, 184, 176), "hormigon")
        m.cuadros([q[::-1], w], [uv[::-1], uv], (188, 184, 176), "hormigon")
        m.cuadros([[q[3], q[2], w[2], w[3]], [w[3], w[2], q[2], q[3]], [q[1], w[1], w[2], q[2]], [q[2], w[2], w[1], q[1]]], np.zeros((4, 4, 2)), (206, 202, 192), "hormigon")
    # Lo que se ve por debajo del forjado, a los lados de la boca del tunel
    for a, bb in ((x0, eje(0, BORDE) - 2.25 - ESTE), (eje(1, BORDE) + 2.25 - ESTE, x1)):
        if bb > a + .01:
            m.cara(b, a, bb, SOLERA, TUNEL, 0, (150, 147, 140), "hormigon", True)
    # Luz
    for y in (31.6, 34.4, 39.0):
        for x in np.arange(122.6 if y < TORNOS else 118.8, 131.6, 2.4):
            q = Plano(M(x, y), M(x + 1.5, y))
            m.bloque(q, (0, -.09, TECHO - .07), (1.5, .09, TECHO), (255, 250, 240), "luz")
    for x, y in ((124.6, 33.0), (129.6, 33.0), (120.2, 39.4), (125.0, 39.4), (129.8, 39.4)):
        m.luz((*M(x, y), TECHO - .14), .6, 3.6, 5600, 4200, 11)
    for a, bb in ESCALERAS:
        m.luz((*M((a + bb) / 2, 45.0), TECHO - .6), .6, 3.6, 5200, 4200, 11)


@lru_cache
def obra() -> Obra:
    m = Obra()
    _vestibulo(m)
    _tunel(m)
    _andenes(m)
    for lado, d, lejos, giro in ((0, 62.0, 1.6, 60), (0, 83.0, 2.2, 200), (0, 104.0, 1.4, 90), (1, 58.0, 1.8, 250), (1, 76.0, 1.5, 30), (1, 97.0, 2.4, 160), (1, 118.0, 1.5, 300)):
        s = pared(lado, d) + (lejos if lado == 0 else -lejos)
        m.persona((*M(s, d), ANDEN + .01), float(giro))
    m.persona((*M(130.2, 34.6), PISO + .01), 200.0)
    return m


def maquinas() -> tuple:
    """Donde se saca el billete: este, norte, cota y hacia donde se mira."""
    p = Plano(M(BOCA[0], BOCA[1]), M(OESTE, BOCA[1]))
    return (*M(OESTE - 3.4, BOCA[1] + 1.5), PISO, p.mira(0, 1))


def main() -> int:
    filas = ["# Derivado de OpenStreetMap (ODbL): los ejes de via del tunel de Cercanias. La cota es interpretada."]
    for via, sentido in ((0, -1), (1, 1)):       # la primera sube hacia el nordeste (menos d); las dos llevan su anden a la derecha
        d = np.arange(NEGRO_N, NEGRO_S + .1, .5)[::sentido]
        l = shapely.LineString(M(eje(via, d), d))
        s = np.arange(0, l.length, 2.0)
        r = shapely.get_coordinates(shapely.line_interpolate_point(l, s))
        r[1:-1] = (r[:-2] + 2 * r[1:-1] + r[2:]) / 4
        x, y, h = c.a_unreal(r[:, 0], r[:, 1], np.full(len(r), CARRIL))
        filas += [f"{via + 2};{a:.0f};{b:.0f};{q:.0f}" for a, b, q in zip(x, y, h)]
        filas.append(f"para;{via + 2};{shapely.line_locate_point(l, shapely.Point(M(eje(via, PARADA), PARADA))):.0f}")
        print(f"via {via + 1}: {l.length:.0f} m, para a los {filas[-1].split(';')[2]} m")
    (c.PROYECTO / "Content/LatinaSur/Generado/Datos/cercanias_osm.csv").write_text("\n".join(filas) + "\n", encoding="utf-8", newline="\n")
    o = obra()
    print(f"estacion: {len(o.funde()[4])} triangulos, {len(o.muebles)} muebles, {len(o.luces)} luces, {len(o.gente)} personas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
