"""Lo que pone el juego encima del barrio: senales de los encargos, azulejos escondidos, particulas, lluvia, gorra y paracaidas. Todo propio.

Las senales salen de lo que hay por la calle: el azulejo de los portales y la placa esmaltada. Metros, frente a +x.
"""
from __future__ import annotations

import numpy as np

from formas import Cuerpo, unitario
from modelos import modelo

SUELTO = dict(sin_nanite=True, sin_choque=True, sin_sombra=True, sin_trazo=True)
CREMA, AZUL, AMARILLO, TEJA, NOCHE, TOLDO = (240, 232, 214), (38, 84, 150), (246, 186, 40), (186, 78, 52), (22, 34, 46), (34, 104, 76)


def _lamina(m: Cuerpo, y0, z0, y1, z1, color, material, x=0.0, dos=True) -> None:
    """Rectangulo de cara a +x, y por detras si 'dos'. La v de la textura baja."""
    q = [(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)]
    uv = [(0, 1), (1, 1), (1, 0), (0, 0)]
    m.cuadros([q], [uv], color, material, np.tile((1.0, 0, 0), (4, 1)))
    if dos:
        m.cuadros([q[::-1]], [uv[::-1]], color, material, np.tile((-1.0, 0, 0), (4, 1)))


# --- Senales --------------------------------------------------------------------------------------------------------

@modelo("marca", **SUELTO)
def marca(m: Cuerpo):
    """Cenefa de azulejo en el suelo, de 1 m de radio, con una luz baja que se apaga hacia arriba."""
    a = np.linspace(0, 2 * np.pi, 73)
    def corona(r0, r1, color, z, alfa=255):
        v = np.concatenate([np.stack([r * np.cos(a), r * np.sin(a), np.full(73, z)], 1) for r in (r0, r1)])
        k = np.arange(72)[:, None]
        m.mete(v, (0, 0, 1), np.zeros((146, 2)), (*color, alfa), np.concatenate([k + (0, 73, 74), k + (0, 74, 1)]), "senal")
    corona(.90, 1.0, AMARILLO, 0)
    corona(.72, .75, AMARILLO, 0, 190)
    for k in range(16):                                                     # rombos entre las dos rayas
        g = 2 * np.pi * k / 16
        r, t = np.array([np.cos(g), np.sin(g), 0]), np.array([-np.sin(g), np.cos(g), 0])
        c = r * .825
        m.cuadros([[c - t * .075, c + r * .05, c + t * .075, c - r * .05][::-1]], np.zeros((1, 4, 2)), (*(TEJA if k % 2 else CREMA), 235), "senal", np.tile((0, 0, 1.0), (4, 1)))
    v = np.concatenate([np.stack([np.cos(a), np.sin(a), np.full(73, z)], 1) for z in (0, .28, .75)])
    col = np.repeat([(*AMARILLO, 130), (*AMARILLO, 44), (*AMARILLO, 0)], 73, 0)
    k = np.concatenate([np.arange(72), np.arange(72) + 73])[:, None]
    n = np.tile(np.stack([np.cos(a), np.sin(a), 0 * a], 1), (3, 1))
    m.mete(v, n, np.zeros((219, 2)), col, np.concatenate([k + (0, 1, 74), k + (0, 74, 73)]), "senal")


@modelo("aro", **SUELTO)
def aro(m: Cuerpo):
    """Aro de 1 m de radio en el plano y-z, a gajos crema y teja, con un halo."""
    a = np.linspace(0, 2 * np.pi, 25)
    for k in range(24):
        t = np.linspace(a[k] + .012, a[k + 1] - .012, 5)
        p = np.stack([0 * t, np.cos(t), np.sin(t)], 1)
        m.tubo(p, .034, (*(TEJA if k % 2 else CREMA), 255), "senal", 8, True)
    b = np.linspace(0, 2 * np.pi, 73)
    for r0, r1, a0, a1 in ((.90, .97, 0, 120), (1.03, 1.10, 120, 0)):
        v = np.concatenate([np.stack([0 * b, r * np.cos(b), r * np.sin(b)], 1) for r in (r0, r1)])
        k = np.arange(72)[:, None]
        m.mete(v, (1, 0, 0), np.zeros((146, 2)), np.repeat([(*AMARILLO, a0), (*AMARILLO, a1)], 73, 0), np.concatenate([k + (0, 73, 74), k + (0, 74, 1)]), "senal")


def _placa(m: Cuerpo, fondo, filo, dibuja) -> None:
    n = 10
    c = []
    for g0, (cy, cz) in zip((0, 90, 180, 270), ((.13, .13), (-.13, .13), (-.13, -.13), (.13, -.13))):
        t = np.radians(np.linspace(g0, g0 + 90, n))
        c.append(np.stack([cy + .05 * np.cos(t), cz + .05 * np.sin(t)], 1))
    c = np.concatenate(c)
    k = len(c)
    for s in (1, -1):
        for esc, x, color in ((1.0, .012, filo), (.88, .016, fondo)):
            v = np.vstack([np.column_stack([np.full(k, x * s), c * esc]), (x * s, 0, 0)])
            i = np.arange(k)
            f = np.stack([np.full(k, k), i, (i + 1) % k], 1)
            m.mete(v, (s, 0, 0), np.zeros((k + 1, 2)), color, f if s > 0 else f[:, ::-1], "luz_suave")
        dibuja(s)
    i = np.arange(k)
    j = (i + 1) % k
    m.cuadros(np.stack([np.column_stack([np.full(k, -.012), c[i]]), np.column_stack([np.full(k, .012), c[i]]), np.column_stack([np.full(k, .012), c[j]]), np.column_stack([np.full(k, -.012), c[j]])], 1), np.zeros((k, 4, 2)), filo, "esmalte")


@modelo("letrero", **SUELTO)
def letrero(m: Cuerpo):
    """Placa de los encargos de la historia: una admiracion sobre amarillo."""
    def dibuja(s):
        m.caja((.018 * s, -.022, -.035), (.024 * s, .022, .115), NOCHE, "esmalte")
        m.caja((.018 * s, -.024, -.110), (.024 * s, .024, -.064), NOCHE, "esmalte")
    _placa(m, AMARILLO, NOCHE, dibuja)


@modelo("letrero_b", **SUELTO)
def letrero_b(m: Cuerpo):
    """Placa de los encargos sueltos: un punto y una flecha, azul de calle."""
    def dibuja(s):
        for z in (-.055, .025):
            m.cuadros([np.array([(.02 * s, -.09, z), (.02 * s, 0, z + .075), (.02 * s, .09, z), (.02 * s, 0, z + .035)])[:: s]], np.zeros((1, 4, 2)), CREMA, "luz_suave", np.tile((float(s), 0, 0), (4, 1)))
    _placa(m, AZUL, CREMA, dibuja)


@modelo("azulejo", sin_nanite=True, sin_choque=True)
def azulejo(m: Cuerpo):
    """Azulejo de 24 cm con una estrella de ocho puntas. Hay doce por el barrio."""
    h = .12
    m.caja((-.012, -h, -h), (.012, h, h), CREMA, "esmalte")
    for s in (1, -1):
        x = .0135 * s
        def pinta(p, color, mas=0.0, material="esmalte"):
            q = np.column_stack([np.full(len(p), x + mas * s), np.asarray(p, float)])
            k = np.arange(1, len(p) - 1)
            f = np.stack([0 * k, k, k + 1], 1)
            m.mete(q, (s, 0, 0), np.zeros((len(q), 2)), color, f if s > 0 else f[:, ::-1], material)
        for g in range(4):                                                  # esquinas en cuarto de circulo
            t = np.radians(np.linspace(0, 90, 9) + 90 * g)
            e = np.array([np.sign(np.cos(np.radians(45 + 90 * g))), np.sign(np.sin(np.radians(45 + 90 * g)))]) * -h
            pinta(np.vstack([e, e + .055 * np.stack([np.cos(t), np.sin(t)], 1)]), TOLDO)
        for g, color, d in ((0, AZUL, 0), (45, (52, 120, 190), .0008)):
            t = np.radians(np.arange(4) * 90 + 45 + g)
            pinta(.098 * np.stack([np.cos(t), np.sin(t)], 1), color, d)
        t = np.linspace(0, 2 * np.pi, 21)[:-1]
        pinta(.040 * np.stack([np.cos(t), np.sin(t)], 1), AMARILLO, .0018, "luz_suave")


# --- Particulas -----------------------------------------------------------------------------------------------------

@modelo("traza", **SUELTO)
def traza(m: Cuerpo):
    m.tubo([(0, 0, 0), (.5, 0, 0), (1, 0, 0)], [.002, .010, .014], (255, 214, 130), "chispa", 6, True)


@modelo("mota_polvo", **SUELTO)
def mota_polvo(m: Cuerpo):
    _lamina(m, -.5, -.5, .5, .5, (255, 255, 255), "humo", dos=False)


@modelo("mota_chispa", **SUELTO)
def mota_chispa(m: Cuerpo):
    m.cuadros([[(0, -.5, 0), (0, 0, -.5), (0, .5, 0), (0, 0, .5)]], np.zeros((1, 4, 2)), (255, 196, 96), "chispa", np.tile((1.0, 0, 0), (4, 1)))


@modelo("mota_fuego", **SUELTO)
def mota_fuego(m: Cuerpo):
    _lamina(m, -.5, -.5, .5, .5, (255, 150, 48), "fuego", dos=False)


LLUVIA = 1000.0        # lado del cubo de lluvia, en cm; lo repite HLSL_LLUVIA


@modelo("lluvia", **SUELTO)
def lluvia(m: Cuerpo):
    """Un cubo de gotas alrededor de la camara. El color lleva de donde sale cada una: el material las mueve y las recoloca."""
    r = np.random.default_rng(7)
    k = r.integers(0, 256, (2600, 3))
    p = (k / 255 - .5) * LLUVIA / 100
    g = r.uniform(0, np.pi, len(p))
    d = np.stack([np.cos(g), np.sin(g), 0 * g], 1) * .0022
    alto = np.array([0, 0, .30])
    q = np.stack([p - d, p + d, p + d + alto, p - d + alto], 1)
    n = np.stack([-np.sin(g), np.cos(g), 0 * g], 1)
    uv = np.tile([(0, 0), (1, 0), (1, 1), (0, 1)], (len(p), 1, 1)).astype(float)
    # el eje norte del juego va al reves: se guarda ya la posicion que vera el material
    col = np.column_stack([k[:, 0], 255 - k[:, 1], k[:, 2], np.full(len(k), 255)])
    m.cuadros(q, uv, col, "lluvia", np.repeat(n, 4, 0))


# --- Ropa y tela ----------------------------------------------------------------------------------------------------

@modelo("gorra", sin_nanite=True, sin_choque=True)
def gorra(m: Cuerpo):
    """Gorra de plato baja, sin escudo. Origen en el centro de la cabeza, a la altura de la banda; la visera mira a +x."""
    a = np.linspace(0, 2 * np.pi, 33)
    ovalo = lambda rx, ry, z, cx=0.0: np.stack([cx + rx * np.cos(a), ry * np.sin(a), np.full(33, z)], 1)
    aros = [ovalo(.103, .083, -.012), ovalo(.105, .085, .034), ovalo(.124, .104, .052, .004), ovalo(.126, .106, .062, .004), ovalo(.095, .078, .074), ovalo(.004, .004, .078)]
    tinta = [(26, 40, 58), (26, 40, 58), (26, 40, 58), (26, 40, 58), (26, 40, 58)]
    v = np.stack(aros)
    for i, c in enumerate(tinta):
        q = np.stack([v[i, :-1], v[i, 1:], v[i + 1, 1:], v[i + 1, :-1]], 1)
        m.cuadros(q, np.zeros((32, 4, 2)), c, "tela")
    b = ovalo(.1062, .0862, .004), ovalo(.1066, .0866, .022)                   # banda clara
    m.cuadros(np.stack([b[0][:-1], b[0][1:], b[1][1:], b[1][:-1]], 1), np.zeros((32, 4, 2)), (206, 212, 216), "tela")
    t = np.linspace(-1.05, 1.05, 15)
    d = np.stack([.100 * np.cos(t), .081 * np.sin(t), np.full(15, -.008)], 1)
    f = np.stack([.100 * np.cos(t) + .062 * np.cos(t) ** .6, .084 * np.sin(t), -.018 - .020 * np.cos(t)], 1)
    q = np.stack([d[:-1], f[:-1], f[1:], d[1:]], 1)
    m.cuadros(q, np.zeros((14, 4, 2)), (18, 20, 22), "esmalte")
    m.cuadros(q[:, ::-1] - (0, 0, .003), np.zeros((14, 4, 2)), (18, 20, 22), "esmalte")


@modelo("paracaidas", sin_nanite=True, sin_choque=True)
def paracaidas(m: Cuerpo):
    """Cupula de dieciseis gajos, teja y crema, con sus cordones, las bandas de los hombros y la mochila. El origen queda 8 cm por debajo de los hombros."""
    n, k = 16, 5
    for g in range(n):
        a = np.linspace(2 * np.pi * g / n, 2 * np.pi * (g + 1) / n, k)
        u = (a - a[0]) / (a[-1] - a[0])
        filas = []
        for t in np.linspace(0, 1, 10):
            r = 2.9 * np.sin(np.pi / 2 * (.06 + .94 * t)) * (1 + .035 * np.sin(np.pi * u) * t)   # cada gajo se hincha entre cordones
            z = 4.3 + 1.75 * np.cos(np.pi / 2 * (.06 + .94 * t)) + .10 * np.sin(np.pi * u) * t
            filas.append(np.stack([r * np.cos(a), r * np.sin(a), z], 1))
        v = np.stack(filas)
        nor = unitario(np.cross(np.gradient(v, axis=0), np.gradient(v, axis=1)))
        nor = np.where((nor * (v - (0, 0, 3.6))).sum(-1, keepdims=True) < 0, -nor, nor)
        i, j = np.meshgrid(np.arange(9), np.arange(k - 1), indexing="ij")
        q = (i * k + j).ravel()[:, None]
        c = np.concatenate([q + (0, k, k + 1), q + (0, k + 1, 1)])
        color = TEJA if g % 2 else CREMA
        for s in (1, -1):
            m.mete(v.reshape(-1, 3), s * nor.reshape(-1, 3), np.zeros((10 * k, 2)), color, c if s > 0 else c[:, ::-1], "tela")
        p = v[-1, 0]
        m.tubo([p, (-.02, np.sign(np.sin(a[0]) + 1e-6) * .25, .66)], .005, (210, 206, 196), "plastico", 4)
    for s in (1, -1):
        m.tubo([(-.02, s * .25, .66), (-.05, s * .16, .11), (-.15, s * .12, .02)], .013, (52, 54, 50), "tela", 6)
    m.caja((-.29, -.15, -.44), (-.14, .15, .05), NOCHE, "tela")
    m.caja((-.32, -.11, -.38), (-.29, .11, -.12), (28, 44, 58), "tela")
