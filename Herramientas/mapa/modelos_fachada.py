"""Relieve de las fachadas: lo que sobresale de un modulo de 3,2 x 3 m (balcones, toldos, terrazas cerradas, aires, rotulos...).

Cada modelo encaja con el dibujo de su hueco (HUECOS, en texturas.py). Ejes: x hacia la calle, y de izquierda a derecha visto desde la
calle, z desde el suelo de la planta. Los coloca relieve.py. Los rotulos son inventados.
"""
from __future__ import annotations

import numpy as np

from formas import Cuerpo
from modelos import modelo
from obra import Obra, Plano

LOSA, BLANCO, BRONCE, NEGRO, GRIS = (188, 178, 160), (226, 225, 220), (74, 56, 44), (40, 42, 44), (150, 152, 152)
FRENTE = Plano((0.0, 0.0), (0.0, 3.2))            # s = y; la calle esta en d negativa
TOLDOS = {"verde": (36, 92, 60), "ocre": (176, 122, 62), "azul": (44, 74, 116), "burdeos": (112, 34, 38)}
SIN = dict(sin_trazo=True)


def _barras(m: Cuerpo, x0, x1, y0, y1, z0, z1, color, paso=.11, r=.008):
    """Barandilla en U: frente en x1 y dos costados hasta la pared."""
    for y in np.arange(y0 + paso, y1 - paso * .5, paso):
        m.caja((x1 - r, y - r, z0), (x1 + r, y + r, z1), color, "pintura")
    for y in (y0, y1):
        for x in np.arange(x0 + .1, x1, paso):
            m.caja((x - r, y - r, z0), (x + r, y + r, z1), color, "pintura")
        for z in (z0 + .05, z1):
            m.caja((x0, y - .02, z - .035), (x1 + .02, y + .02, z), color, "pintura")
    for z in (z0 + .05, z1):
        m.caja((x1 - .02, y0, z - .035), (x1 + .02, y1, z), color, "pintura")


@modelo("rel_ventana", **SIN)
def ventana(m):
    m.caja((-.02, .89, .895), (.09, 2.41, .955), (186, 180, 168), "muro_piedra")
    m.caja((-.02, .90, 2.355), (.035, 2.40, 2.44), (176, 170, 158), "muro_revoco")


@modelo("rel_ventana_chica", **SIN)
def ventana_chica(m):
    m.caja((-.02, 1.08, 1.19), (.09, 2.12, 1.25), (186, 180, 168), "muro_piedra")


def _aire(m, y, z):
    m.caja((.10, y, z), (.40, y + .80, z + .56), (212, 212, 206), "pintura")
    for yy in (y + .08, y + .68):
        m.caja((-.02, yy, z - .05), (.40, yy + .04, z), GRIS, "galvanizado")
    p = np.arange(20) / 20 * 2 * np.pi
    for r, t, col in ((.235, .004, (70, 72, 74)), (.06, .010, (150, 150, 146))):
        m.tubo([(.40, y + .33, z + .28), (.40 + t, y + .33, z + .28)], r, col, "pintura", 18, True)
    for r in (.10, .16, .22):
        c = [(.408, y + .33 + r * np.cos(a), z + .28 + r * np.sin(a)) for a in np.r_[p, 0]]
        m.tubo(c, .004, (196, 196, 190), "pintura", 3)
    m.tubo([(.12, y + .80, z + .12), (.10, y + .92, z + .14), (.02, y + .95, z + .22), (.02, y + .95, z + .9)], .022, (206, 204, 196), "plastico", 6)


@modelo("rel_aire", **SIN)
def aire(m):
    _aire(m, 1.2, .20)


def _toldo(nombre, color, y0, y1, z, sale, cae):
    @modelo(nombre, **SIN)
    def f(m):
        o = Obra()
        o.toldo(FRENTE, y0, y1, z, sale, cae, color)
        # el reves de la lona, mas claro: deja pasar la luz
        m.trozos, m.materiales, m.n = o.trozos, o.materiales, o.n


for k, v in TOLDOS.items():
    _toldo(f"rel_toldo_ventana_{k}", v, .72, 2.48, 2.58, .62, .72)
    _toldo(f"rel_toldo_bajo_{k}", v, .72, 2.48, 2.58, .50, 1.18)
    _toldo(f"rel_toldo_terraza_{k}", v, .14, 3.06, 2.70, 1.25, .92)
    _toldo(f"rel_toldo_comercio_{k}", v, .08, 3.12, 2.40, 1.35, .42)


@modelo("rel_terraza_a", **SIN)
def terraza_a(m):
    m.caja((-.02, .06, -.02), (.92, 3.14, .13), LOSA, "muro_revoco")
    _barras(m, 0, .86, .10, 3.10, .13, 1.08, (52, 58, 56))


@modelo("rel_terraza_b", **SIN)
def terraza_b(m):
    """Con peto macizo y pasamanos, la mas corriente en los bloques de los sesenta."""
    m.caja((-.02, .06, -.02), (.92, 3.14, .13), LOSA, "muro_revoco")
    m.caja((.82, .06, .13), (.92, 3.14, .92), (206, 198, 182), "muro_revoco")
    for y in (.06, 3.06):
        m.caja((-.02, y, .13), (.82, y + .08, .92), (206, 198, 182), "muro_revoco")
    m.caja((.80, .04, .92), (.94, 3.16, .96), (172, 166, 154), "muro_piedra")
    for y in np.arange(.4, 3.0, .56):
        m.caja((.86, y - .012, .96), (.884, y + .012, 1.08), (60, 64, 64), "pintura")
    m.caja((.85, .06, 1.08), (.89, 3.14, 1.12), (60, 64, 64), "pintura")


@modelo("rel_terraza_c", **SIN)
def terraza_c(m):
    """Peto de ladrillo entre dos barras."""
    m.caja((-.02, .06, -.02), (.92, 3.14, .13), LOSA, "muro_revoco")
    m.caja((.80, .06, .13), (.92, 3.14, .72), (152, 88, 64), "ladrillo_visto")
    for y in (.06, 3.02):
        m.caja((-.02, y, .13), (.80, y + .12, .72), (152, 88, 64), "ladrillo_visto")
    _barras(m, 0, .86, .12, 3.08, .72, 1.08, (56, 50, 46), .22)


@modelo("rel_terraza_vidrio", **SIN)
def terraza_vidrio(m):
    m.caja((-.02, .06, -.02), (1.02, 3.14, .13), (206, 204, 198), "muro_revoco")
    m.caja((.97, .08, .16), (.985, 3.12, 1.05), (116, 134, 136), "vidrio")
    for y in (.08, 3.12):
        m.caja((0, y - .008, .16), (.98, y + .008, 1.05), (116, 134, 136), "vidrio")
    for a, b in (((.955, .06, 1.05), (1.0, 3.14, 1.09)), ((0, .06, 1.05), (.98, .10, 1.09)), ((0, 3.10, 1.05), (.98, 3.14, 1.09))):
        m.caja(a, b, GRIS, "galvanizado")


def _cerrada(m, color, persianas):
    m.caja((-.02, .06, -.02), (.92, 3.14, .13), LOSA, "muro_revoco")
    c = np.array(color)
    m.caja((-.02, .09, .13), (.88, 3.11, 1.02), c * .95, "chapa" if color == BLANCO else "pintura")
    m.caja((-.02, .09, 2.56), (.88, 3.11, 2.72), c, "pintura")
    m.caja((-.02, .115, 1.02), (.855, 3.085, 2.56), (58, 68, 74), "vidrio")
    for y in np.linspace(.09, 3.06, 5):
        m.caja((.84, y, 1.02), (.89, y + .05, 2.56), c, "pintura")
    for x in (0.0, .42, .84):
        for y in (.085, 3.075):
            m.caja((x, y, 1.02), (x + .05, y + .04, 2.56), c, "pintura")
    m.caja((-.02, .07, .98), (.91, 3.13, 1.04), c, "pintura")
    for k, h in persianas:
        m.caja((.858, .14 + k * .74, 2.56 - h), (.872, .84 + k * .74, 2.56), (206, 200, 184), "pintura")


@modelo("rel_cerrada_blanca", **SIN)
def cerrada_blanca(m):
    _cerrada(m, BLANCO, ((1, .5),))


@modelo("rel_cerrada_bronce", **SIN)
def cerrada_bronce(m):
    _cerrada(m, BRONCE, ((0, .9), (3, .4)))


@modelo("rel_cerrada_persiana", **SIN)
def cerrada_persiana(m):
    _cerrada(m, BLANCO, ((0, 1.1), (1, 1.1), (2, .6), (3, .6)))


@modelo("rel_ropa", **SIN)
def ropa(m):
    for z in (.98, .90):
        m.tubo([(1.06, .3, z), (1.06, 2.9, z)], .003, (200, 200, 196), "pintura", 3)
    for y in (.32, 2.88):
        m.caja((.86, y - .01, .88), (1.08, y + .01, .90), GRIS, "pintura")
    azar = np.random.default_rng(4)
    for k, col in enumerate(((176, 60, 52), (226, 224, 216), (70, 96, 138), (206, 178, 96), (60, 62, 66), (232, 230, 226))):
        y, l, h = .38 + k * .42, azar.uniform(.28, .38), azar.uniform(.36, .66)
        p = np.array([[1.062, y, .985], [1.062, y + l, .985], [1.075, y + l * .98, .985 - h], [1.072, y + .02, .985 - h * .97]])
        m.cuadros([p, p[::-1] - (.008, 0, 0)], [[(0, 0), (l, 0), (l, h), (0, h)]] * 2, col, "tela")


@modelo("rel_reja", **SIN)
def reja(m):
    ventana(m)
    _barras(m, 0, .13, .88, 2.42, .93, 2.40, NEGRO, .12, .007)


@modelo("rel_balcon", **SIN)
def balcon(m):
    m.caja((-.02, .68, .0), (.52, 2.52, .15), LOSA, "muro_piedra")
    _barras(m, 0, .47, .72, 2.48, .15, 1.10, NEGRO)


@modelo("rel_nueva", **SIN)
def nueva(m):
    for y in (.66, 1.66):
        m.caja((-.02, y, .29), (.08, y + .88, .345), (176, 176, 172), "muro_piedra")
        _barras(m, 0, .07, y + .02, y + .86, .36, 1.25, GRIS, .10, .007)


@modelo("rel_corrida", **SIN)
def corrida(m):
    m.caja((-.02, 0, .92), (.10, 3.2, 1.0), (176, 170, 160), "muro_piedra")
    m.caja((-.02, 0, 2.36), (.22, 3.2, 2.42), (150, 150, 146), "pintura")


@modelo("rel_aula", **SIN)
def aula(m):
    m.caja((-.02, .14, .83), (.10, 3.06, .90), (180, 174, 162), "muro_piedra")
    m.caja((-.02, .16, 2.60), (.06, 3.04, 2.72), (170, 164, 152), "muro_revoco")


@modelo("rel_portal", **SIN)
def portal(m):
    m.caja((-.02, .30, 2.80), (1.05, 2.90, 2.94), (206, 202, 194), "muro_revoco")
    m.caja((1.05, .28, 2.76), (1.08, 2.92, 2.97), (92, 94, 96), "pintura")
    for y in (.42, 2.68):
        m.caja((-.02, y - .06, -.05), (.10, y + .08, 2.80), (138, 128, 116), "aplacado")
    m.caja((-.02, .36, -.10), (.42, 2.84, .09), (168, 160, 148), "muro_piedra")
    m.caja((.35, 1.35, 2.765), (.65, 1.85, 2.80), (255, 244, 220), "luz")
    m.caja((-.02, 2.76, 1.12), (.035, 2.90, 1.62), (150, 150, 146), "acero")
    for z in np.arange(1.18, 1.58, .06):
        for y in (2.79, 2.84):
            m.caja((.035, y, z), (.040, y + .028, z + .03), (60, 60, 60), "plastico")


@modelo("rel_cierre", **SIN)
def cierre(m):
    m.caja((-.02, .08, 2.52), (.20, 3.12, 2.92), (132, 128, 122), "pintura")
    for y in (.12, 3.04):
        m.caja((-.02, y, 0), (.05, y + .05, 2.52), GRIS, "galvanizado")
    m.caja((-.02, .17, .02), (.045, 3.03, .10), (110, 112, 112), "galvanizado")


@modelo("rel_garaje", **SIN)
def garaje(m):
    m.caja((-.02, .04, 2.45), (.10, 3.16, 2.62), (150, 146, 138), "muro_revoco")
    m.caja((.0, 1.45, 2.68), (.10, 1.75, 2.80), (214, 150, 40), "plastico")


# --- Comercios: rotulo en relieve con su luz. Nombres inventados ---------------------------------------------
ROTULOS = (("PANADERÍA ENCINAR", (242, 232, 210), (120, 62, 30), "serif"), ("FRUTERÍA EL CAMPILLO", (46, 104, 58), (248, 244, 220), "sans"), ("BAR LA PARADA", (128, 28, 30), (250, 232, 180), "serif"),
           ("FARMACIA", (238, 242, 240), (22, 128, 72), "sans"), ("PELUQUERÍA ALMA", (34, 34, 38), (232, 198, 160), "fina"), ("FERRETERÍA OLMO", (228, 172, 40), (30, 34, 40), "sans"),
           ("BAZAR SOL DEL SUR", (196, 40, 36), (252, 226, 70), "sans"), ("ÓPTICA VISTA ALTA", (28, 74, 126), (244, 246, 248), "sans"), ("CAFETERÍA EL RINCÓN", (72, 46, 34), (244, 226, 196), "cursiva"),
           ("PAPELERÍA TINTA", (30, 110, 126), (250, 246, 232), "sans"), ("ZAPATERÍA PASOS", (222, 214, 200), (92, 42, 34), "serif"), ("LAVANDERÍA CLARA", (214, 234, 240), (24, 92, 140), "cursiva"),
           ("CARNICERÍA LA DEHESA", (242, 238, 232), (170, 28, 34), "sans"), ("MODAS CANDELA", (52, 30, 52), (240, 218, 226), "fina"), ("TALLER MOTOSUR", (40, 44, 50), (238, 120, 32), "sans"),
           ("INMOBILIARIA TEJAS", (236, 238, 240), (196, 84, 40), "sans"))


def _rotulo(k, texto, fondo, letra, fuente):
    @modelo(f"rel_rotulo_{k:02d}", **SIN)
    def f(m):
        o = Obra()
        o.bloque(FRENTE, (.05, -.19, 2.34), (3.15, .02, 2.92), fondo, "pintura")
        for z in (2.34, 2.90):
            o.bloque(FRENTE, (.03, -.205, z), (3.17, 0, z + .025), np.array(fondo) * .7, "pintura")
        o.letras(FRENTE, texto, 1.6, 2.34 + .17, .24, -.19, .035, letra, "pintura", fuente, True, 2.75)
        for s in (.7, 2.5):
            o.tubo([FRENTE(s, -.02, 3.02), FRENTE(s, -.42, 3.10), FRENTE(s, -.50, 3.04)], .012, NEGRO, "pintura", 6)
            o.bloque(FRENTE, (s - .13, -.58, 3.0), (s + .13, -.44, 3.05), NEGRO, "pintura")
        for s in (.10, 3.02):
            o.bloque(FRENTE, (s, -.06, 0), (s + .08, 0, 2.34), (128, 124, 118), "aplacado")
        if texto == "FARMACIA":
            for a, b in (((.02, -.62, 3.12), (.10, -.26, 3.60)), ((-.02, 0, 0), (0, 0, 0))):
                pass
            c = (60, 220, 110)
            o.bloque(FRENTE, (2.9, -.80, 3.24), (2.98, -.24, 3.42), c, "luz")
            o.bloque(FRENTE, (2.9, -.61, 3.05), (2.98, -.43, 3.61), c, "luz")
            o.bloque(FRENTE, (2.92, -.24, 3.30), (2.96, 0, 3.36), NEGRO, "pintura")
        m.trozos, m.materiales, m.n = o.trozos, o.materiales, o.n


for k, x in enumerate(ROTULOS):
    _rotulo(k, *x)
