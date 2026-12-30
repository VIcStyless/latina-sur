"""Muebles y genero para los interiores hechos a mano (hitos_3d.py). Frente hacia +x y origen en el suelo, como el resto de modelos."""
from __future__ import annotations

import numpy as np

from formas import Cuerpo, unitario
from modelos import modelo

PINO, ROBLE, BLANCO, ACERO, NEGRO = (214, 160, 92), (178, 124, 70), (236, 235, 230), (186, 190, 192), (36, 38, 40)
D = dict(sin_trazo=True)


def _esfera():
    f = (1 + 5 ** .5) / 2
    v = unitario(np.array([[-1, f, 0], [1, f, 0], [-1, -f, 0], [1, -f, 0], [0, -1, f], [0, 1, f], [0, -1, -f], [0, 1, -f], [f, 0, -1], [f, 0, 1], [-f, 0, -1], [-f, 0, 1]], float))
    t = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    ab, bc, ca = unitario(a + b), unitario(b + c), unitario(c + a)
    q = np.concatenate([np.stack(x, 1) for x in ((a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca))])
    u, k = np.unique(np.round(q.reshape(-1, 3), 6), axis=0, return_inverse=True)
    return u, k.reshape(-1, 3)


BOLA = _esfera()


def bolas(m: Cuerpo, centros, r, color, mat="plastico", aplasta=1.0) -> None:
    v, f = BOLA
    centros = np.asarray(centros, float).reshape(-1, 3)
    n = len(centros)
    r, e = np.broadcast_to(np.asarray(r, float), n), np.array([1, 1, aplasta])
    p = (v[None] * r[:, None, None] * e + centros[:, None]).reshape(-1, 3)
    c = np.broadcast_to(np.asarray(color, float), (n, 3))
    m.mete(p, np.tile(unitario(v / e), (n, 1)), np.tile(v[:, :2] * .1, (n, 1)), np.repeat(c, len(v), 0), (f[None] + np.arange(n)[:, None, None] * len(v)).reshape(-1, 3), mat)


def _caja_fruta(nombre, colores, r, capas=2, aplasta=1.0, mat="plastico", madera=True):
    @modelo(nombre, **D)
    def f(m):
        azar = np.random.default_rng(sum(map(ord, nombre)))
        col = (196, 158, 104) if madera else (40, 96, 60)
        for a, b in (((-.20, -.30, 0), (.20, .30, .012)), ((-.20, -.30, 0), (-.188, .30, .13)), ((.188, -.30, 0), (.20, .30, .13)), ((-.20, -.30, 0), (.20, -.288, .15)), ((-.20, .288, 0), (.20, .30, .15))):
            m.caja(a, b, col, "madera" if madera else "plastico")
        p = []
        for k in range(capas):
            x, y = np.meshgrid(np.arange(-.18 + r + (k % 2) * r * .6, .18 - r * .5, 2 * r), np.arange(-.28 + r + (k % 2) * r * .6, .28 - r * .5, 2 * r))
            p.append(np.column_stack([x.ravel(), y.ravel(), np.full(x.size, .05 + r * aplasta + k * r * 1.5 * aplasta)]))
        p = np.concatenate(p)
        p += azar.normal(0, r * .10, p.shape)
        c = np.array(colores, float)[azar.integers(0, len(colores), len(p))] * azar.uniform(.86, 1.08, (len(p), 1))
        bolas(m, p, r * azar.uniform(.9, 1.06, len(p)), c, mat, aplasta)


_caja_fruta("caja_naranjas", [(238, 132, 26), (244, 146, 34)], .040)
_caja_fruta("caja_manzanas", [(186, 30, 32), (204, 52, 40), (172, 24, 30)], .040)
_caja_fruta("caja_manzanas_verdes", [(140, 178, 56), (156, 188, 70)], .040)
_caja_fruta("caja_tomates", [(204, 34, 24), (214, 50, 30)], .038, madera=False)
_caja_fruta("caja_limones", [(244, 208, 48), (238, 214, 70)], .034, aplasta=.9)
_caja_fruta("caja_patatas", [(182, 144, 92), (168, 130, 82)], .042, aplasta=.75)
_caja_fruta("caja_lechugas", [(104, 152, 52), (130, 172, 74), (88, 136, 48)], .085, 1, .8, "seto", False)
_caja_fruta("caja_cebollas", [(192, 132, 66), (150, 44, 72)], .042, aplasta=.9)
_caja_fruta("caja_pimientos", [(190, 28, 26), (54, 118, 40), (232, 176, 30)], .046, 1, .9, madera=False)
_caja_fruta("caja_uvas", [(92, 40, 82), (152, 176, 80)], .017, 3)
_caja_fruta("caja_aceitunas", [(108, 116, 44), (62, 44, 48)], .014, 3, .9, madera=False)


@modelo("bandeja_pescado", **D)
def bandeja_pescado(m):
    azar = np.random.default_rng(3)
    m.caja((-.32, -.42, 0), (.32, .42, .05), (228, 236, 240), "vidrio")
    p = np.column_stack([azar.uniform(-.30, .30, 150), azar.uniform(-.40, .40, 150), azar.uniform(.045, .062, 150)])
    bolas(m, p, .018, (232, 242, 246), "vidrio", .7)
    for k in range(9):
        y, x = -.36 + k * .09, azar.uniform(-.03, .03)
        col = np.array([(150, 164, 176), (196, 92, 84), (120, 132, 140)][k % 3])
        t = np.linspace(-.22, .20, 7)
        m.tubo(np.column_stack([x + t, y + .012 * np.sin(t * 9), np.full(7, .088)]), [.004, .022, .034, .036, .028, .013, .008], col, "pintura", 8)
        m.cuadros([[(x + .20, y, .088), (x + .27, y - .035, .10), (x + .255, y, .088), (x + .27, y + .035, .076)]] * 1, np.zeros((1, 4, 2)), col * .8, "pintura")


@modelo("bandeja_carne", **D)
def bandeja_carne(m):
    azar = np.random.default_rng(8)
    for j, col in enumerate(((168, 38, 40), (206, 112, 100), (142, 30, 34))):
        y = -.42 + j * .29
        m.caja((-.30, y, 0), (.30, y + .26, .025), ACERO, "acero")
        for k in range(5):
            x = -.24 + k * .115
            m.caja((x, y + .02, .025 + azar.uniform(0, .01)), (x + .10, y + .24, .06 + azar.uniform(0, .02)), np.array(col) * azar.uniform(.9, 1.1), "plastico", azar.uniform(-8, 8), (x + .05, y + .13))
            m.caja((x, y + .02, .03), (x + .10, y + .036, .07), (236, 218, 206), "plastico", 0)


@modelo("jamones", **D)
def jamones(m):
    """Barra con jamones y embutidos colgados. Va de y = -1 a y = 1, a 2,3 m."""
    m.tubo([(0, -1, 2.3), (0, 1, 2.3)], .014, ACERO, "acero", 8)
    for k in range(6):
        y = -.85 + k * .34
        m.tubo([(0, y, 2.3), (0, y, 2.18), (.01, y, 2.05), (.02, y, 1.88), (.02, y, 1.72), (.0, y, 1.62)], [.004, .016, .032, .085, .11, .03], (146, 84, 46), "pintura", 10, True)
    for k in range(5):
        y = -.68 + k * .34
        m.tubo([(-.10, y, 2.28), (-.10, y, 2.2), (-.10, y, 1.8), (-.10, y, 1.74)], [.004, .022, .024, .006], (120, 38, 32), "pintura", 8)


@modelo("cesta_pan", **D)
def cesta_pan(m):
    azar = np.random.default_rng(5)
    m.caja((-.22, -.30, 0), (.22, .30, .04), (160, 112, 62), "madera")
    for a, b in (((-.22, -.30, 0), (-.20, .30, .16)), ((.20, -.30, 0), (.22, .30, .12)), ((-.22, -.30, 0), (.22, -.28, .16)), ((-.22, .28, 0), (.22, .30, .16))):
        m.caja(a, b, (160, 112, 62), "madera")
    for k in range(9):
        y, z = -.24 + (k % 5) * .12, .08 + .07 * (k // 5)
        g = azar.uniform(-.02, .02)
        m.tubo([(-.21, y, z), (-.16, y, z), (0, y + g, z + .015), (.16, y, z), (.21, y, z)], [.008, .034, .040, .034, .008], np.array((206, 142, 70)) * azar.uniform(.86, 1.08), "corteza", 9)


@modelo("barras_pan", **D)
def barras_pan(m):
    azar = np.random.default_rng(6)
    m.torno([(.14, 0), (.17, .35), (.175, .36)], (150, 104, 58), "madera", 14)
    for k in range(11):
        a, r = k * 2.4, .11 * (k / 11) ** .5
        x, y, i = r * np.cos(a), r * np.sin(a), azar.uniform(-.06, .06, 2)
        m.tubo([(x, y, .1), (x + i[0] * .5, y + i[1] * .5, .4), (x + i[0], y + i[1], .68), (x + i[0], y + i[1], .72)], [.028, .032, .028, .008], np.array((204, 140, 70)) * azar.uniform(.86, 1.08), "corteza", 8)


def _flores(nombre, colores):
    @modelo(nombre, **D)
    def f(m):
        azar = np.random.default_rng(sum(map(ord, nombre)))
        m.torno([(.10, 0), (.13, .28), (.135, .30)], (70, 74, 78), "acero", 14)
        for k in range(26):
            a, r = k * 2.4, .20 * (k / 26) ** .5
            p = np.array([r * np.cos(a), r * np.sin(a), .52 + .12 * (1 - r / .2) + azar.uniform(-.03, .03)])
            m.tubo([(p[0] * .3, p[1] * .3, .2), p], .004, (64, 104, 48), "seto", 4)
            bolas(m, [p], .034, np.array(colores[k % len(colores)]) * azar.uniform(.9, 1.1), "seto", .7)
        bolas(m, np.column_stack([azar.uniform(-.13, .13, 14), azar.uniform(-.13, .13, 14), azar.uniform(.34, .46, 14)]), .05, (58, 98, 44), "seto", .6)


_flores("flores_a", ((214, 44, 58), (240, 236, 228)))
_flores("flores_b", ((246, 200, 48), (238, 130, 40)))
_flores("flores_c", ((214, 120, 176), (140, 86, 178), (244, 226, 236)))


@modelo("planta_maceta", **D)
def planta_maceta(m):
    azar = np.random.default_rng(2)
    m.torno([(.15, 0), (.20, .36), (.21, .38)], (168, 96, 64), "muro_revoco", 16)
    m.torno([(.198, .345), (.02, .35)], (58, 44, 34), "muro_revoco", 16)
    # Hojas de cinta con nervio: planas, dobladas por el medio y cada vez mas caidas las de fuera
    for k in range(46):
        a, l, i = 2.4 * k + azar.uniform(-.3, .3), azar.uniform(.55, 1.05), .16 + .62 * (k / 46) + azar.uniform(-.06, .06)
        t = np.linspace(0, 1, 9)
        r = i * t ** 1.7 * l
        z = .35 + l * (t * (1 - .22 * i) - .62 * i * t ** 2.8)
        w = np.array([.010, .019, .025, .027, .026, .022, .016, .009, .001]) * azar.uniform(.85, 1.2)
        u, v = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        eje = np.column_stack([r[:, None] * u, z])
        lado = np.column_stack([w[:, None] * v, w * .45])
        tono = np.array((58, 78, 38)) * azar.uniform(.72, 1.12) + np.array((26, 14, 0)) * (k / 46) * azar.uniform(0, 1)
        for s in (1, -1):
            otro = lado * (s, s, 1)
            q = np.stack([eje[:-1], eje[:-1] + otro[:-1], eje[1:] + otro[1:], eje[1:]], 1)
            q = q if s > 0 else q[:, ::-1]
            m.cuadros(q, np.tile([(0, 0), (.1, 0), (.1, .1), (0, .1)], (len(q), 1, 1)), tono * (1.0 if s > 0 else .9), "hoja", np.tile((-.35 * u[0], -.35 * u[1], .94), (len(q) * 4, 1)))


# --- Biblioteca ---------------------------------------------------------------------------------------------------

LOMOS = np.array([(176, 42, 40), (36, 78, 130), (232, 226, 210), (42, 102, 72), (222, 158, 42), (70, 48, 92), (40, 42, 46), (206, 98, 50), (120, 156, 178), (150, 34, 66), (240, 238, 232), (88, 120, 60)], float)


def _balda(m, x0, x1, y0, y1, z, alto, azar, lleno=.92):
    """Fila de libros con el lomo hacia x1."""
    y = y0
    while y < y1 - .02:
        g = azar.uniform(.014, .045)
        if y + g > y1:
            break
        if azar.random() < lleno:
            h, f = alto * azar.uniform(.68, .97), azar.uniform(.02, .05)
            m.caja((x0, y, z), (x1 - f, y + g * .94, z + h), LOMOS[azar.integers(0, len(LOMOS))] * azar.uniform(.8, 1.05), "pintura")
        else:
            g *= 3
        y += g


def _estanteria(m, alto, baldas, fondo=.30, ancho=1.0, color=PINO, doble=False, semilla=1):
    azar = np.random.default_rng(semilla)
    w = ancho / 2
    caras = ((0, fondo),) if not doble else ((0, fondo), (0, -fondo))
    for y in (-w, w - .025):
        m.caja((min(0, *(f for _, f in caras)), y, 0), (fondo, y + .025, alto), color, "madera")
    m.caja((-.012, -w, 0), (.012, w, alto), np.array(color) * .92, "madera")
    for k in range(baldas + 1):
        z = .08 + (alto - .10) * k / baldas
        for a, b in caras:
            m.caja((min(a, b), -w, z - .022), (max(a, b), w, z), color, "madera")
    for k in range(baldas):
        z, h = .08 + (alto - .10) * k / baldas, (alto - .10) / baldas - .03
        for s in ((1, -1) if doble else (1,)):
            r = Cuerpo()
            _balda(r, .02, fondo - .01, -w + .03, w - .03, z, h, azar)
            if r.trozos:
                v, n, uv, col, f, _ = r.funde()
                m.mete(v * (s, s, 1), n * (s, s, 1), uv, col, f, "pintura")


@modelo("estanteria", **D)
def estanteria(m):
    _estanteria(m, 2.05, 5)


@modelo("estanteria_b", **D)
def estanteria_b(m):
    _estanteria(m, 2.05, 5, semilla=9)


@modelo("estanteria_doble", **D)
def estanteria_doble(m):
    _estanteria(m, 1.62, 4, doble=True, semilla=4)


@modelo("estanteria_baja", **D)
def estanteria_baja(m):
    _estanteria(m, .82, 2, semilla=6)


@modelo("expositor", **D)
def expositor(m):
    """Atril de cuentos: portadas de frente en dos filas."""
    azar = np.random.default_rng(12)
    m.caja((-.20, -.5, 0), (.20, .5, .55), PINO, "madera")
    for f in range(2):
        for k in range(4):
            y, z, x = -.47 + k * .24, .57 + f * .27, .10 - f * .14
            col = LOMOS[azar.integers(0, len(LOMOS))]
            q = np.array([[x, y, z], [x, y + .20, z], [x - .07, y + .20, z + .25], [x - .07, y, z + .25]])
            m.cuadros([q, q[::-1] - (.012, 0, 0)], np.zeros((2, 4, 2)), col, "pintura")
            q2 = q * (1, 1, 1) + (.002, 0, 0)
            c = q2.mean(0)
            m.cuadros([c + (q2 - c) * (.7, .66, .45) + (.0, 0, .02)], np.zeros((1, 4, 2)), LOMOS[azar.integers(0, len(LOMOS))], "pintura")
    m.caja((-.20, -.5, .55), (.20, .5, .575), PINO, "madera")
    m.caja((-.20, -.5, .82), (-.02, .5, .845), PINO, "madera")


for n, col in (("rojo", (196, 34, 36)), ("azul", (28, 74, 160)), ("verde", (60, 150, 52)), ("amarillo", (244, 190, 32))):
    @modelo(f"puf_{n}", **D)
    def puf(m, col=col):
        m.torno([(.22, 0), (.25, .03), (.26, .20), (.25, .38), (.21, .42)], col, "tela", 20)


@modelo("silla", **D)
def silla(m):
    for x in (-.19, .17):
        for y in (-.19, .17):
            m.tubo([(x + (.02 if x < 0 else 0), y + .01, .44), (x + (-.03 if x < 0 else .02), y + .01, 0)], .011, ACERO, "acero", 6)
    m.caja((-.21, -.21, .44), (.21, .21, .465), PINO, "madera")
    for y in (-.18, .18):
        m.tubo([(-.17, y, .45), (-.22, y, .82)], .011, ACERO, "acero", 6)
    q = np.array([[-.205, -.20, .60], [-.205, .20, .60], [-.23, .20, .82], [-.23, -.20, .82]])
    m.cuadros([q, q[::-1] - (.014, 0, 0)], [[(0, 0), (.4, 0), (.4, .2), (0, .2)]] * 2, PINO, "madera")


@modelo("mesa", **D)
def mesa(m):
    """Mesa de lectura de 1,6 x 0,8 m."""
    m.caja((-.40, -.80, .71), (.40, .80, .74), PINO, "madera")
    for x in (-.34, .34):
        for y in (-.74, .74):
            m.tubo([(x, y, .71), (x, y, 0)], .02, ACERO, "acero", 8)


@modelo("mesa_redonda", **D)
def mesa_redonda(m):
    m.torno([(.24, 0), (.24, .02), (.03, .04), (.03, .70), (.40, .705), (.40, .735)], ACERO, "acero", 24)


@modelo("ordenador", **D)
def ordenador(m):
    """Pantalla y teclado, sobre una mesa de 0,74 m."""
    m.caja((-.20, -.27, .86), (-.17, .27, 1.18), NEGRO, "plastico")
    m.caja((-.168, -.255, .875), (-.166, .255, 1.165), (90, 160, 220), "luz_suave")
    m.caja((-.24, -.03, .74), (-.19, .03, .95), NEGRO, "plastico")
    m.caja((-.27, -.12, .74), (-.10, .12, .752), NEGRO, "plastico")
    m.caja((.04, -.22, .74), (.18, .22, .76), (60, 62, 64), "plastico")


@modelo("fluorescente", **D)
def fluorescente(m):
    """Regleta de 1,5 m a lo largo de y; cuelga de z = 0."""
    m.caja((-.08, -.75, -.07), (.08, .75, 0), BLANCO, "pintura")
    m.caja((-.06, -.73, -.082), (.06, .73, -.07), (255, 250, 240), "luz")


# --- Colegio ------------------------------------------------------------------------------------------------------

@modelo("pupitre", **D)
def pupitre(m):
    """Mesa y silla de alumno; el alumno mira hacia -x."""
    m.caja((-.25, -.35, .70), (.25, .35, .725), (222, 196, 150), "madera")
    m.caja((-.22, -.30, .58), (.20, .30, .60), ACERO, "acero")
    for y in (-.31, .31):
        m.tubo([(-.20, y, .70), (-.20, y, .02), (.20, y, .02), (.20, y, .70)], .014, (62, 110, 90), "pintura", 6)
    x = .52
    for y in (-.17, .17):
        m.tubo([(x - .16, y, 0), (x - .14, y, .42), (x + .16, y, .42), (x + .21, y, 0)], .012, (62, 110, 90), "pintura", 6)
        m.tubo([(x + .16, y, .42), (x + .21, y, .80)], .012, (62, 110, 90), "pintura", 6)
    m.caja((x - .19, -.19, .42), (x + .19, .19, .44), (222, 196, 150), "madera")
    m.caja((x + .185, -.18, .60), (x + .20, .18, .79), (222, 196, 150), "madera")


@modelo("mesa_profesor", **D)
def mesa_profesor(m):
    m.caja((-.40, -.80, .73), (.40, .80, .76), (196, 160, 112), "madera")
    m.caja((-.36, -.76, .10), (.30, -.36, .73), (206, 206, 200), "pintura")
    m.caja((-.38, -.76, .30), (-.36, .76, .73), (206, 206, 200), "pintura")
    m.caja((-.36, .74, 0), (.36, .76, .73), (206, 206, 200), "pintura")


@modelo("pizarra", **D)
def pizarra(m):
    """Pizarra de 3 m con su marco y su cajetin; se cuelga en una pared que mira a +x."""
    m.caja((0, -1.5, .95), (.03, 1.5, 2.15), (30, 62, 48), "liso")
    for a, b in (((0, -1.54, .91), (.045, 1.54, .95)), ((0, -1.54, 2.15), (.045, 1.54, 2.19)), ((0, -1.54, .91), (.045, -1.5, 2.19)), ((0, 1.5, .91), (.045, 1.54, 2.19)), ((0, -.9, .88), (.11, .9, .905))):
        m.caja(a, b, (188, 188, 182), "acero")
    for k in range(4):
        m.caja((.05, -.3 + k * .13, .905), (.06, -.23 + k * .13, .915), (244, 244, 240), "liso")


@modelo("taquillas", **D)
def taquillas(m):
    """Tramo de 1,2 m de taquillas de dos alturas, contra la pared."""
    m.caja((0, -.6, 0), (.42, .6, 1.84), (70, 110, 128), "pintura")
    for k in range(4):
        for f in range(2):
            y, z = -.59 + k * .298, .08 + f * .88
            m.caja((.42, y, z), (.432, y + .284, z + .86), np.array((84, 134, 152)) * (1 + .05 * ((k + f) % 2)), "pintura")
            for j in range(3):
                m.caja((.432, y + .08, z + .70 + j * .03), (.434, y + .20, z + .712 + j * .03), (40, 60, 70), "pintura")
            m.caja((.432, y + .24, z + .40), (.445, y + .262, z + .46), ACERO, "acero")


@modelo("corcho", **D)
def corcho(m):
    """Tablon con trabajos y avisos sin texto; 1,8 m."""
    azar = np.random.default_rng(7)
    m.caja((0, -.9, 1.0), (.02, .9, 2.0), (178, 134, 86), "liso")
    for a, b in (((0, -.93, .97), (.03, .93, 1.0)), ((0, -.93, 2.0), (.03, .93, 2.03)), ((0, -.93, .97), (.03, -.9, 2.03)), ((0, .9, .97), (.03, .93, 2.03))):
        m.caja(a, b, ROBLE, "madera")
    for k in range(14):
        y, z = -.84 + (k % 7) * .245, 1.06 + (k // 7) * .46
        w, h = azar.uniform(.16, .21), azar.uniform(.24, .32)
        m.caja((.02, y, z), (.023, y + w, z + h), (244, 243, 238), "liso")
        m.caja((.023, y + .02, z + h * .35), (.024, y + w - .02, z + h * .85), LOMOS[azar.integers(0, len(LOMOS))] * .6 + 100, "liso")


@modelo("banco_pasillo", **D)
def banco_pasillo(m):
    m.caja((-.18, -.9, .41), (.18, .9, .45), PINO, "madera")
    for y in (-.75, .75):
        m.caja((-.16, y - .02, 0), (.16, y + .02, .41), (70, 74, 78), "pintura")


@modelo("puerta_aula", **D)
def puerta_aula(m):
    """Hoja de 0,92 x 2,08 abierta contra la pared, con mirilla. Gira en y = 0 y se extiende hacia +x."""
    m.caja((0, -.02, .01), (.92, .02, 2.08), (92, 140, 156), "pintura")
    m.caja((.30, -.024, 1.35), (.62, .024, 1.80), (120, 140, 146), "vidrio")
    for y in (-.05, .035):
        m.caja((.80, y, 1.0), (.90, y + .015, 1.03), ACERO, "acero")


# --- Mercado y supermercado ------------------------------------------------------------------------------------

def _gondola(nombre, semilla, alto=1.75):
    @modelo(nombre, **D)
    def f(m):
        azar = np.random.default_rng(semilla)
        m.caja((-.40, -.6, 0), (.40, .6, .14), (206, 208, 206), "pintura")
        m.caja((-.02, -.6, 0), (.02, .6, alto), (224, 224, 220), "pintura")
        for k in range(5):
            z = .16 + k * (alto - .16) / 5
            m.caja((-.38, -.6, z - .02), (.38, .6, z), (226, 226, 222), "pintura")
            for s in (1, -1):
                m.caja((s * .38, -.6, z - .035), (s * .392, .6, z + .005), [(200, 40, 36), (244, 200, 40), (240, 240, 236)][azar.integers(0, 3)], "pintura")
                y = -.58
                while y < .52:
                    w, h, col, n = azar.uniform(.06, .13), azar.uniform(.12, (alto - .16) / 5 - .04), LOMOS[azar.integers(0, len(LOMOS))], azar.integers(1, 4)
                    redondo = azar.random() < .35
                    for _ in range(n):
                        if y + w > .59:
                            break
                        if redondo:
                            r = w * .46
                            m.tubo([(s * (.36 - r), y + w / 2, z), (s * (.36 - r), y + w / 2, z + h * .72), (s * (.36 - r), y + w / 2, z + h * .82), (s * (.36 - r), y + w / 2, z + h)], [r, r, r * .45, r * .42], col, "pintura", 10, True)
                        else:
                            m.caja((s * .12, y, z), (s * .36, y + w * .95, z + h), col, "pintura")
                            m.caja((s * .36, y + w * .15, z + h * .35), (s * .362, y + w * .8, z + h * .75), np.minimum(col * .4 + 150, 255), "pintura")
                        y += w
                    y += .01


for k in range(4):
    _gondola(f"gondola_{'abcd'[k]}", 21 + k)


@modelo("nevera", **D)
def nevera(m):
    """Mural de frio de 1,25 m, abierto por delante."""
    azar = np.random.default_rng(31)
    m.caja((-.40, -.625, 0), (-.34, .625, 2.05), BLANCO, "pintura")
    m.caja((-.40, -.625, 0), (.40, .625, .42), BLANCO, "pintura")
    m.caja((-.40, -.625, 1.88), (.30, .625, 2.10), (28, 84, 150), "pintura")
    m.caja((.05, -.60, 1.865), (.12, .60, 1.88), (240, 248, 255), "luz")
    for y in (-.625, .605):
        m.caja((-.40, y, .42), (.34, y + .02, 1.90), BLANCO, "pintura")
    for k in range(4):
        z = .46 + k * .36
        m.caja((-.34, -.60, z - .02), (.30 - .05 * k, .60, z), (230, 232, 232), "pintura")
        y = -.58
        while y < .50:
            w, h = azar.uniform(.07, .12), azar.uniform(.12, .28)
            m.caja((-.10, y, z), (.27 - .05 * k, y + w * .95, z + h), np.minimum(LOMOS[azar.integers(0, len(LOMOS))] * .6 + 90, 255), "pintura")
            y += w + .008


@modelo("caja_cobro", **D)
def caja_cobro(m):
    m.caja((-.35, -1.1, 0), (.35, 1.1, .86), (28, 84, 150), "pintura")
    m.caja((-.32, -1.05, .86), (.32, .35, .885), (40, 42, 44), "plastico")
    m.caja((-.34, .35, .86), (.34, 1.1, .90), ACERO, "acero")
    m.caja((-.55, -.25, .95), (-.30, .10, 1.25), NEGRO, "plastico")
    m.caja((-.30, -.22, .99), (-.298, .07, 1.22), (120, 190, 230), "luz_suave")
    m.tubo([(.30, 1.0, .86), (.30, 1.0, 2.3)], .02, ACERO, "acero", 6)
    m.caja((.10, .97, 2.05), (.50, 1.03, 2.30), (244, 200, 40), "pintura")


@modelo("taburete", **D)
def taburete(m):
    m.torno([(.20, 0), (.20, .02), (.03, .035), (.03, .70), (.17, .72), (.18, .76), (.16, .78)], (150, 40, 36), "tela", 18)


@modelo("cesta_apilada", **D)
def cesta_apilada(m):
    for k in range(7):
        z = k * .075
        for a, b in (((-.15, -.22, z), (.15, .22, z + .02)), ((-.17, -.24, z + .16), (.17, .24, z + .20))):
            m.caja(a, b, (196, 40, 36), "plastico")
