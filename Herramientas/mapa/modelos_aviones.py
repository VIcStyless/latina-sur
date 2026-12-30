"""Las avionetas del aerodromo, dibujadas por programa: una de escuela, una acrobatica y un biplano. Disenos propios: ninguna copia un avion real.

Metros, morro a +x, origen en el suelo bajo el centro y el avion nivelado. Las medidas (morro, eje de la helice, tren) las repite
LatinaSurAvion.cpp: si se cambian aqui, hay que cambiarlas alli. El cuerpo va en avion_<cual> y la helice, con el origen en su eje, en
avion_<cual>_helice.
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import PchipInterpolator

from formas import Cuerpo, unitario
from modelos import modelo
from modelos_coches import huevo, rueda

BLANCO, CREMA, TEJA, NOCHE, AMARILLO, TOLDO = (236, 234, 228), (238, 226, 204), (178, 74, 50), (24, 40, 66), (238, 178, 44), (36, 92, 70)
JUNTA, NEGRO, ACERO, LUNA, GOMA = (52, 54, 56), (20, 21, 22), (168, 171, 174), (20, 25, 29), (24, 24, 25)


def _mete(m: Cuerpo, v, n, tabla, clase) -> None:
    """Rejilla de vertices (a x b x 3) con un color y un material por cuadro. tabla: clase -> (color, material); clase -1 no se dibuja."""
    a, b = v.shape[:2]
    i, j = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij")
    q = np.stack([i * b + j, (i + 1) * b + j, (i + 1) * b + j + 1, i * b + j + 1], -1).reshape(-1, 4)
    p, nn, clase = v.reshape(-1, 3), n.reshape(-1, 3), np.broadcast_to(clase, (a - 1, b - 1)).ravel()
    cara = np.cross(p[q[:, 2]] - p[q[:, 0]], p[q[:, 3]] - p[q[:, 1]])
    vuelta = (cara * nn[q].mean(1)).sum(1) < 0
    q[vuelta] = q[vuelta][:, ::-1]
    for k, (color, material) in enumerate(tabla):
        r = q[clase == k]
        if len(r):
            usados, r = np.unique(r, return_inverse=True)
            r = r.reshape(-1, 4)
            m.mete(p[usados], nn[usados], np.zeros((len(usados), 2)), color, np.concatenate([r[:, [0, 1, 2]], r[:, [0, 2, 3]]]), material)


def fuselaje(m: Cuerpo, secciones, tabla, clase=lambda x, t: 0 * x, cortes=(), n=70, lados=56, y0=0.0) -> None:
    """Cuerpo que pasa por secciones (x, z del eje, medio ancho, alto por arriba, alto por abajo, cuadratura). t va de 0 (abajo) a 1 (arriba)."""
    s = np.array(sorted(secciones), float)
    f = PchipInterpolator(s[:, 0], s[:, 1:])
    x = np.unique(np.round(np.concatenate([np.linspace(s[0, 0], s[-1, 0], n), np.ravel([(c - .004, c + .004) for c in cortes]), s[0, 0] + np.array([.004, .012, .03, .06]), s[-1, 0] - np.array([.004, .012, .03, .06])]), 4))
    x = x[(x >= s[0, 0]) & (x <= s[-1, 0])]
    zc, w, hu, hd, e = f(x).T
    a = np.linspace(-np.pi / 2, 1.5 * np.pi, lados + 1)
    pot = lambda q: np.sign(q) * np.abs(q) ** (2 / e[:, None])
    y, z = w[:, None] * pot(np.cos(a)[None]), pot(np.sin(a)[None])
    v = np.stack([np.repeat(x[:, None], lados + 1, 1), y0 + y, zc[:, None] + z * np.where(z > 0, hu[:, None], hd[:, None])], -1)
    nor = unitario(np.cross(np.gradient(v, axis=0), np.gradient(v, axis=1)))
    fuera = v - np.stack([v[..., 0], np.full(v.shape[:2], y0), np.repeat(zc[:, None], lados + 1, 1)], -1)
    nor = np.where((nor * fuera).sum(-1, keepdims=True) < 0, -nor, nor)
    nor[:, 0] = nor[:, -1] = unitario(nor[:, 0] + nor[:, -1])
    xm, am = (x[1:] + x[:-1]) / 2, (a[1:] + a[:-1]) / 2
    t = (np.sin(am) + 1) / 2
    xx, tt = np.broadcast_arrays(xm[:, None], t[None])
    _mete(m, v, nor, tabla, clase(xx, tt).astype(int))
    for k, nx in ((0, -1.0), (-1, 1.0)):                                             # tapas de los extremos
        aro = v[k, :-1]
        c = aro.mean(0)
        i = np.arange(lados)
        cara = np.stack([np.full(lados, lados), i, (i + 1) % lados], 1)
        if (np.cross(aro[1] - c, aro[2] - c) * (nx, 0, 0)).sum() < 0:
            cara = cara[:, ::-1]
        color, material = tabla[int(clase(np.array([[xm[k]]]), np.array([[.5]]))[0, 0])]
        m.mete(np.vstack([aro, c]), (nx, 0, 0), np.zeros((lados + 1, 2)), color, cara, material)


def ala(m: Cuerpo, est, tabla, clase, pone, espejo=True, grueso=.13, comba=.02, lineas=(), cuerdas=(.75,)) -> None:
    """Ala por estaciones (envergadura s, x del borde de ataque, cuerda, altura). clase(s, u, arriba) y pone(x, s, t) -> punto."""
    e = np.array(est, float)
    f = PchipInterpolator(e[:, 0], e[:, 1:])
    s0, s1 = e[0, 0], e[-1, 0]
    punta = s1 - (s1 - s0) * .06 * (1 - np.sin(np.linspace(0, np.pi / 2, 7)))         # la punta se redondea
    s = np.unique(np.round(np.concatenate([np.linspace(s0, s1 - (s1 - s0) * .06, 26), punta, np.ravel([(q - .004, q + .004) for q in lineas])]), 4))
    mengua = np.sqrt(np.clip(1 - np.clip((s - (s1 - (s1 - s0) * .06)) / ((s1 - s0) * .06), 0, .985) ** 2, 0, 1))
    u = np.unique(np.concatenate([(1 - np.cos(np.linspace(0, np.pi, 22))) / 2, np.ravel([(q - .0035, q + .0035) for q in cuerdas])]))
    esp = 5 * grueso * (.2969 * np.sqrt(u) - .126 * u - .3516 * u ** 2 + .2843 * u ** 3 - .1036 * u ** 4)
    media = comba * 4 * u * (1 - u)
    uu = np.concatenate([u[::-1], u[1:]])
    tt = np.concatenate([(media + esp)[::-1], (media - esp)[1:]])
    arriba = np.concatenate([np.ones(len(u) - 1), np.zeros(len(u) - 1)])
    xa, cu, h = f(s).T
    c = cu * (.35 + .65 * mengua)
    xa = xa - (cu - c) * .45
    x = xa[:, None] - uu[None] * c[:, None]
    g = h[:, None] + tt[None] * c[:, None] * (.25 + .75 * mengua[:, None])
    for lado in ((1, -1) if espejo else (1,)):
        v = pone(x, np.repeat(s[:, None], len(uu), 1), g, lado)
        nor = unitario(np.cross(np.gradient(v, axis=0), np.gradient(v, axis=1)))
        medio = pone(xa[:, None] - .4 * c[:, None], s[:, None], h[:, None] + media.mean() * c[:, None], lado)
        d = v - np.broadcast_to(medio, v.shape)
        d = d - 0
        d[..., 0] *= .15
        nor = np.where((nor * d).sum(-1, keepdims=True) < 0, -nor, nor)
        sm, um = (s[1:] + s[:-1]) / 2, (uu[1:] + uu[:-1]) / 2
        ss, u2 = np.broadcast_arrays(sm[:, None], um[None])
        _mete(m, v, nor, tabla, clase(ss, u2, np.broadcast_to(arriba[None], ss.shape)).astype(int))
        q = v[-1]                                                                      # tapa de la punta
        k = len(uu) // 2
        pares = np.arange(k)
        b = np.stack([q[pares], q[pares + 1], q[-2 - pares], q[-1 - pares]], 1)
        n = np.cross(b[k // 2, 2] - b[k // 2, 0], b[k // 2, 3] - b[k // 2, 1])
        if n @ (v[-1].mean(0) - v[0].mean(0)) < 0:
            b = b[:, ::-1]
        m.cuadros(b, np.zeros((len(b), 4, 2)), tabla[0][0], tabla[0][1], np.tile(unitario(v[-1].mean(0) - v[0].mean(0)), (len(b) * 4, 1)))


def plana(dz=0.0, diedro=0.0):
    return lambda x, s, t, lado: np.stack(np.broadcast_arrays(x, s * lado, dz + s * diedro + t), -1)


def de_pie(dz=0.0, y=0.0):
    return lambda x, s, t, lado: np.stack(np.broadcast_arrays(x, y + t, dz + s), -1)


def helice(m: Cuerpo, r: float, palas: int, color, punta, cono, morro: float) -> None:
    """Origen en el eje. Cada pala nace gruesa y casi de canto y se afina y se tumba hacia la punta."""
    s = np.array([.09, .16, .26, .45, .65, .85, .95, 1.0]) * r
    cu = np.array([.055, .07, .115, .145, .135, .105, .075, .02]) * r / .95
    paso = np.radians([72, 62, 48, 33, 25, 20, 18, 17])
    gr = np.array([.040, .034, .024, .017, .012, .008, .006, .003])
    a = np.linspace(0, 2 * np.pi, 15)
    for k in range(palas):
        g = 2 * np.pi * k / palas
        rad, tan = np.array([0, np.sin(g), np.cos(g)]), np.array([0, np.cos(g), -np.sin(g)])
        eje = np.array([1.0, 0, 0])
        cuerda = np.sin(paso)[:, None] * eje + np.cos(paso)[:, None] * tan
        alto = np.cos(paso)[:, None] * eje - np.sin(paso)[:, None] * tan
        v = s[:, None, None] * rad + (np.cos(a)[None] * cu[:, None] / 2)[..., None] * cuerda[:, None] + (np.sin(a)[None] * gr[:, None])[..., None] * alto[:, None]
        n = unitario((np.cos(a)[None] / np.maximum(cu, .01)[:, None])[..., None] * cuerda[:, None] + (np.sin(a)[None] / np.maximum(gr, .004)[:, None])[..., None] * alto[:, None])
        _mete(m, v, n, ((color, "esmalte"), (punta, "esmalte")), np.repeat((np.arange(len(s) - 1) >= 5)[:, None], 14, 1).astype(int))
    q = np.linspace(0, 1, 9)
    m.tubo(np.column_stack([-.09 + (morro + .09) * q, 0 * q, 0 * q]), .155 * np.sqrt(np.clip(1 - q ** 2.4, .0004, 1)), cono, "esmalte", 24, True)


def _tren(m: Cuerpo, x, y, r, ancho, desde, carena=None, pata=BLANCO, espejo=True) -> None:
    for lado in ((1, -1) if espejo else (1,)):
        rueda(m, r, ancho, .52, 6, (x, y * lado, r), lado, ACERO)
        m.tubo([(desde[0], desde[1] * lado, desde[2]), (x + .02, (y - ancho * .9) * lado if y else 0, r + .06), (x, (y - ancho * .75) * lado if y else 0, r)], [.034, .026, .022], pata, "esmalte", 10, True)
        m.tubo([(x, (y - ancho * .8) * lado if y else -ancho, r), (x, (y + ancho * .55) * lado if y else ancho, r)], .020, ACERO, "galvanizado", 8, True)
        if carena:
            fuselaje(m, [(x - r * 2.5, r * 1.15, .012, .02, .02, 2), (x - r * 1.2, r * 1.15, ancho * .72, r * .55, r * .45, 2.2), (x, r * 1.12, ancho * .98, r * 1.16, r * .52, 2.4), (x + r * 1.0, r * 1.05, ancho * .84, r * .74, r * .45, 2.2), (x + r * 1.62, r * .98, .02, .03, .03, 2)],
                     ((carena, "esmalte"),), n=22, lados=22, y0=y * lado)


def _luces(m: Cuerpo, x, y, z, xc, zc) -> None:
    huevo(m, (x, y, z), (.05, .022, .02), (255, 24, 18), "vidrio_claro", 1.0, 6)            # babor, roja (la izquierda es +y)
    huevo(m, (x, -y, z), (.05, .022, .02), (16, 255, 110), "vidrio_claro", 1.0, 6)
    huevo(m, (xc, 0, zc), (.03, .02, .02), (240, 240, 236), "plastico", 1.0, 6)


# --- Cierzo: de escuela, ala baja, tren con rueda de morro ------------------------------------------------------------

@modelo("avion_cierzo")
def cierzo(m: Cuerpo):
    pintura = ((BLANCO, "esmalte"), (TEJA, "esmalte"), (JUNTA, "plastico"), (NOCHE, "esmalte"))

    def casco(x, t):
        c = np.where((t > .52) & (t < .64), 1, 0)
        c = np.where((t > .665) & (t < .695), 3, c)
        c = np.where((x > 1.25) & (x < 2.40) & (t > .93), 2, c)                                    # capo mate, para que no deslumbre
        return np.where((np.abs(x - 1.22) < .0045) | (np.abs(x - 2.42) < .0045) | (np.abs(x + 1.75) < .0045), 2, c)
    fuselaje(m, [(2.50, 1.34, .17, .16, .19, 2.0), (2.42, 1.33, .33, .25, .28, 2.3), (1.95, 1.30, .46, .33, .38, 2.7), (1.22, 1.24, .53, .38, .42, 3.0), (.45, 1.20, .57, .38, .44, 3.2), (-.60, 1.21, .54, .38, .40, 3.0),
                 (-1.75, 1.28, .36, .28, .32, 2.6), (-3.20, 1.38, .19, .19, .19, 2.3), (-4.55, 1.47, .055, .10, .09, 2.0)], pintura, casco, (1.22, 2.42, -1.75), 90)
    cabina = ((LUNA, "vidrio"), (BLANCO, "esmalte"))
    fuselaje(m, [(1.30, 1.46, .20, .13, .16, 2.4), (.85, 1.50, .43, .43, .20, 2.6), (.30, 1.50, .49, .60, .20, 2.7), (-.45, 1.50, .48, .60, .20, 2.7), (-1.20, 1.48, .38, .42, .20, 2.5), (-2.05, 1.46, .16, .15, .12, 2.2)], cabina,
             lambda x, t: np.where((np.abs(x - .62) < .030) | (np.abs(x + .42) < .035) | (x < -1.22) | (x > 1.24), 1, 0), (.592, .648, -.387, -.453, -1.22, 1.24), 60)
    ala_ = lambda s, u, a: np.where((np.abs(u - .75) < .0036) & (s > .75) & (s < 5.02) | (u > .75) & ((np.abs(s - 2.72) < .0045) | (np.abs(s - 5.02) < .0045) | (np.abs(s - .75) < .0045)), 2, np.where((s > 4.35) & (s < 4.9), 1, np.where((s < .95) & (u < .75) & (a > 0) & (u > .06), 2, 0)))
    ala(m, [(.30, .66, 1.52, 0), (1.0, .60, 1.42, 0), (3.2, .52, 1.28, 0), (5.30, .40, 1.05, 0)], pintura, ala_, plana(.93, .082), lineas=(.75, .95, 2.72, 4.35, 4.9, 5.02), grueso=.15)
    ala(m, [(.0, -3.72, .92, 0), (.9, -3.80, .80, 0), (1.72, -3.92, .62, 0)], pintura, lambda s, u, a: np.where(np.abs(u - .62) < .0036, 2, np.where(s > 1.45, 1, 0)), plana(1.50), comba=0, grueso=.10, lineas=(1.45,), cuerdas=(.62,))
    ala(m, [(.0, -3.28, 1.52, 0), (.45, -3.72, 1.10, 0), (1.35, -4.18, .70, 0)], pintura, lambda s, u, a: np.where(np.abs(u - .64) < .0036, 2, np.where(s > .82, 1, np.where((s > .70) & (s < .76), 3, 0))), de_pie(1.52), False, .10, 0, (.70, .76, .82), (.64,))
    for lado in (1, -1):                                                                        # tomas de aire, escape y estribo
        huevo(m, (2.425, .185 * lado, 1.38), (.05, .10, .062), NEGRO, "plastico", .8, 8)
        m.tubo([(1.75, .16 * lado, .96), (1.55, .17 * lado, .86), (1.28, .17 * lado, .82)], .030, (116, 108, 100), "galvanizado", 10, True)
        m.caja((-.62, lado * .60, .98), (-.80, lado * .74, 1.0), ACERO, "galvanizado")
    huevo(m, (2.44, 0, 1.13), (.04, .12, .05), NEGRO, "plastico", .8, 8)
    m.tubo([(-1.25, 0, 1.80), (-1.45, 0, 2.16)], [.012, .004], (230, 230, 226), "plastico", 6, True)
    m.tubo([(.42, 3.4, 1.12), (.42, 3.4, 1.03), (.72, 3.4, 1.03)], .009, ACERO, "galvanizado", 6, True)
    _tren(m, -.28, 1.18, .20, .15, (-.12, 1.10, .98), BLANCO)
    _tren(m, 1.52, 0, .175, .13, (1.62, 0, .98), BLANCO, espejo=False)
    _luces(m, .02, 5.28, 1.37, -4.62, 1.46)


@modelo("avion_cierzo_helice")
def cierzo_helice(m: Cuerpo):
    helice(m, .94, 2, (40, 42, 44), AMARILLO, TEJA, .25)


# --- Alcotan: acrobatica, ala media, patin de cola --------------------------------------------------------------------

@modelo("avion_alcotan")
def alcotan(m: Cuerpo):
    pintura = ((NOCHE, "esmalte"), (AMARILLO, "esmalte"), (JUNTA, "plastico"), (BLANCO, "esmalte"))

    def casco(x, t):
        # Tres galones en el costado, cada uno mas corto que el de abajo
        c = np.where((t > .44) & (t < .60) & (x < 1.9), 1, 0)
        c = np.where((t > .63) & (t < .70) & (x < 1.0), 3, c)
        c = np.where((t > .73) & (t < .77) & (x < .1), 1, c)
        return np.where((np.abs(x - 1.30) < .0045) | (np.abs(x - 2.46) < .0045), 2, c)
    fuselaje(m, [(2.58, 1.27, .17, .16, .17, 2.0), (2.46, 1.26, .36, .27, .29, 2.4), (1.95, 1.24, .43, .33, .38, 2.7), (1.30, 1.21, .43, .36, .42, 2.9), (.20, 1.19, .39, .36, .42, 2.9), (-.90, 1.22, .34, .32, .38, 2.7),
                 (-2.10, 1.27, .20, .24, .27, 2.4), (-3.45, 1.32, .05, .12, .12, 2.0)], pintura, casco, (1.30, 2.46, 1.9, 1.0, .1), 90, 72)
    fuselaje(m, [(.72, 1.50, .14, .06, .10, 2.4), (.35, 1.50, .27, .36, .12, 2.5), (-.25, 1.50, .30, .50, .12, 2.6), (-.95, 1.49, .24, .36, .12, 2.4), (-1.75, 1.46, .06, .07, .08, 2.0)], ((LUNA, "vidrio"), (NOCHE, "esmalte")),
             lambda x, t: np.where((np.abs(x - .30) < .024) | (x < -1.05) | (x > .66), 1, 0), (.276, .324, -1.05, .66), 46)
    # Por arriba, franjas amarillas que se ensanchan hacia la punta; por abajo, damero, para saber desde el suelo como va
    sol = lambda s, u, a: np.where((np.abs(u - .72) < .0036) & (s > .62) | (u > .72) & (np.abs(s - .62) < .0045), 2, np.where(a > 0, np.where((s > 1.26) & (s < 1.40) | (s > 1.68) & (s < 1.96) | (s > 2.24) & (s < 2.66) | (s > 2.94), 1, np.where((s > 1.40) & (s < 1.47), 3, 0)), np.where((np.floor(s / .42).astype(int) + (u > .4)) % 2 == 0, 3, 0)))
    ala(m, [(.20, .74, 1.42, 0), (1.0, .69, 1.30, 0), (2.4, .61, 1.08, 0), (3.90, .50, .84, 0)], pintura, sol, plana(1.12), lineas=(.42, .62, .84, 1.26, 1.40, 1.47, 1.68, 1.96, 2.1, 2.24, 2.52, 2.66, 2.94, 3.36, 3.78), grueso=.145, comba=0, cuerdas=(.72, .4))
    ala(m, [(.0, -2.66, .84, 0), (.8, -2.74, .72, 0), (1.42, -2.84, .54, 0)], pintura, lambda s, u, a: np.where(np.abs(u - .52) < .0036, 2, np.where(s > 1.12, 1, 0)), plana(1.36), comba=0, grueso=.09, lineas=(1.12,), cuerdas=(.52,))
    ala(m, [(.0, -2.40, 1.24, 0), (.40, -2.72, .95, 0), (1.15, -3.02, .60, 0)], pintura, lambda s, u, a: np.where(np.abs(u - .44) < .0036, 2, np.where((s > .55) & (s < .78), 3, np.where(s >= .78, 1, 0))), de_pie(1.38), False, .09, 0, (.55, .78), (.44,))
    for lado in (1, -1):
        huevo(m, (2.475, .19 * lado, 1.30), (.05, .10, .055), NEGRO, "plastico", .8, 8)
        m.tubo([(1.60, .20 * lado, .90), (1.38, .22 * lado, .80), (1.10, .22 * lado, .77)], .034, (116, 108, 100), "galvanizado", 10, True)
        # Paletas de mira en las puntas, como las que usan para medir los angulos
        for a, b in (((.55, 3.92, 1.12), (.55, 4.02, 1.46)), ((.55, 4.02, 1.46), (-.02, 4.02, 1.12)), ((-.02, 4.02, 1.12), (.55, 3.92, 1.12))):
            m.tubo([(a[0], a[1] * lado, a[2]), (b[0], b[1] * lado, b[2])], .007, ACERO, "galvanizado", 6, True)
    _tren(m, .58, 1.12, .19, .14, (.70, .30, .92), AMARILLO, NOCHE)
    rueda(m, .085, .07, .55, 5, (-3.30, 0, .52 + .085), 1, ACERO)
    m.tubo([(-3.02, 0, 1.16), (-3.18, 0, .84), (-3.30, 0, .62)], [.020, .016, .014], ACERO, "galvanizado", 8, True)
    _luces(m, .12, 3.90, 1.12, -3.60, 1.42)


@modelo("avion_alcotan_helice")
def alcotan_helice(m: Cuerpo):
    helice(m, .95, 3, (34, 35, 37), AMARILLO, AMARILLO, .28)


# --- Vencejo: biplano con motor en estrella ---------------------------------------------------------------------------

@modelo("avion_vencejo")
def vencejo(m: Cuerpo):
    pintura = ((TOLDO, "esmalte"), (CREMA, "esmalte"), (JUNTA, "plastico"), (TEJA, "esmalte"))
    casco = lambda x, t: np.where((np.abs(x - 1.45) < .0045) | (np.abs(x - .95) < .0045), 2, np.where((t > .55) & (t < .66), 1, np.where((x < -2.35) & (x > -2.75), 1, np.where((x < -2.83) & (x > -2.95), 1, 0))))
    fuselaje(m, [(1.72, 1.52, .30, .30, .30, 2.0), (1.45, 1.50, .45, .43, .45, 2.2), (.95, 1.46, .45, .42, .48, 2.5), (.10, 1.44, .42, .42, .46, 2.6), (-.90, 1.45, .36, .37, .40, 2.6), (-2.10, 1.50, .22, .24, .28, 2.4), (-3.55, 1.58, .05, .10, .12, 2.0)], pintura, casco, (1.45, .95, -2.35, -2.75, -2.83, -2.95), 90)
    # Cabina con montantes, tras el ala de arriba
    fuselaje(m, [(.42, 1.78, .20, .08, .16, 2.5), (.12, 1.78, .31, .40, .16, 2.7), (-.55, 1.77, .33, .47, .16, 2.8), (-1.05, 1.75, .28, .32, .16, 2.6), (-1.70, 1.72, .09, .08, .10, 2.0)], ((LUNA, "vidrio"), (TOLDO, "esmalte")),
             lambda x, t: np.where((np.abs(x - .10) < .020) | (np.abs(x + .28) < .018) | (np.abs(x + .66) < .018) | (x < -1.08) | (t > .955) | (x > .37), 1, 0), (.08, .12, -.262, -.298, -.642, -.678, -1.08, .37), 50)
    # Motor en estrella de siete cilindros, dentro de un anillo
    m.tubo([(1.70, 0, 1.54), (2.05, 0, 1.54), (2.20, 0, 1.54), (2.27, 0, 1.54)], [.19, .19, .15, .08], (96, 98, 100), "galvanizado", 24, True)
    for k in range(7):
        g = 2 * np.pi * k / 7
        d = np.array([0, np.sin(g), np.cos(g)])
        c = np.array([1.93, 0, 1.54])
        for q in np.linspace(.17, .43, 13):
            m.tubo([c + d * (q - .006), c + d * (q + .006)], .088 if q < .36 else .074, (64, 64, 66), "galvanizado", 14, True)
        m.tubo([c + d * .15, c + d * .455], .066, (88, 88, 90), "galvanizado", 12, True)
        for l in (-.045, .045):
            m.tubo([c + d * .16 + np.array([.105, 0, 0]) + np.cross(d, (1, 0, 0)) * l, c + d * .44 + np.array([.075, 0, 0]) + np.cross(d, (1, 0, 0)) * l], .008, ACERO, "galvanizado", 6, True)
    a = np.linspace(0, 2 * np.pi, 49)
    perfil = np.array([(1.70, .505), (1.78, .525), (1.95, .530), (2.08, .522), (2.13, .505), (2.12, .487), (2.05, .482), (1.78, .490)])
    v = np.stack([np.repeat(perfil[:, :1], 49, 1), perfil[:, 1:] * np.cos(a), 1.54 + perfil[:, 1:] * np.sin(a)], -1)
    n = unitario(np.cross(np.gradient(v, axis=0), np.gradient(v, axis=1)))
    rad = np.stack([0 * v[..., 0], np.repeat(np.cos(a)[None], 8, 0), np.repeat(np.sin(a)[None], 8, 0)], -1)
    n = np.where(((n * rad).sum(-1) < 0)[..., None] == (np.arange(8) < 5)[:, None, None], -n, n)
    _mete(m, v, n, ((TOLDO, "esmalte"), (CREMA, "esmalte")), np.repeat((np.arange(7) == 3)[:, None], 48, 1).astype(int))
    m.tubo([(1.55, -.30, 1.10), (1.30, -.32, 1.02), (.70, -.33, 1.00)], .040, (120, 96, 78), "galvanizado", 12, True)
    # Alas: la de arriba, adelantada; costillas marcadas en la tela
    tela = lambda lim: lambda s, u, x: np.where((np.abs(u - .74) < .0036) & (s > lim) | (u > .74) & (np.abs(s - lim) < .0045), 2, np.where((s > 3.30) & (s < 3.62), 3, 1))
    ala(m, [(.0, .82, 1.18, 0), (2.0, .82, 1.18, 0), (4.10, .74, 1.04, 0)], pintura, tela(1.7), plana(2.46, .02), lineas=(1.7, 3.30, 3.62), grueso=.115, comba=.035, cuerdas=(.74,))
    ala(m, [(.30, .34, 1.14, 0), (2.0, .34, 1.14, 0), (3.86, .27, 1.0, 0)], pintura, tela(1.5), plana(1.06, .035), lineas=(1.5, 3.30, 3.62), grueso=.115, comba=.035, cuerdas=(.74,))
    ala(m, [(.0, -2.74, .92, 0), (.8, -2.80, .82, 0), (1.45, -2.92, .58, 0)], pintura, lambda s, u, x: np.where(np.abs(u - .55) < .0036, 2, 1), plana(1.62), comba=0, grueso=.07, cuerdas=(.55,))
    ala(m, [(.0, -2.62, 1.22, 0), (.45, -2.92, .98, 0), (1.10, -3.10, .70, 0)], pintura, lambda s, u, x: np.where(np.abs(u - .48) < .0036, 2, np.where((s > .50) & (s < .72), 1, np.where((s > .78) & (s < .84), 1, 0))), de_pie(1.62), False, .07, 0, (.50, .72, .78, .84), (.48,))
    for lado in (1, -1):
        y = 2.75 * lado
        z0, z1 = 1.06 + 2.75 * .035 + .05, 2.46 + 2.75 * .02 - .03
        for (xa, xb) in ((.18, .62), (-.52, -.08), (-.52, .62)):                               # montantes en N
            m.tubo([(xa, y, z0), (xb, y, z1)], .020, CREMA, "esmalte", 10, True)
        for (xa, xb) in ((.70, .62), (.05, -.08)):                                             # los del centro
            m.tubo([(xa, .33 * lado, 1.80), (xb, .52 * lado, 2.44)], .018, CREMA, "esmalte", 10, True)
        for a_, b_ in (((.35, .40 * lado, 1.10), (.35, y, z1)), ((-.05, .40 * lado, 1.10), (-.02, y, z1)), ((.35, .52 * lado, 2.44), (.20, y, z0)), ((-.05, .52 * lado, 2.44), (-.35, y, z0))):
            m.tubo([a_, b_], .0045, ACERO, "galvanizado", 5)
        m.tubo([(-3.05, .04 * lado, 2.30), (-3.12, .95 * lado, 1.66)], .004, ACERO, "galvanizado", 5)
        m.tubo([(.20, .30 * lado, 1.04), (.58, .82 * lado, .27)], .020, TOLDO, "esmalte", 8, True)
    _tren(m, .58, .92, .27, .13, (.92, .34, 1.06), None, TOLDO)
    m.tubo([(.58, -.80, .27), (.58, .80, .27)], .016, ACERO, "galvanizado", 8, True)
    rueda(m, .10, .075, .55, 5, (-3.18, 0, .618 + .10), 1, ACERO)
    m.tubo([(-2.90, 0, 1.36), (-3.05, 0, 1.02), (-3.18, 0, .72)], [.020, .017, .014], ACERO, "galvanizado", 8, True)
    _luces(m, .42, 4.10, 2.55, -3.82, 1.70)


@modelo("avion_vencejo_helice")
def vencejo_helice(m: Cuerpo):
    helice(m, 1.06, 2, (118, 74, 44), AMARILLO, (150, 153, 156), .22)


@modelo("disco_helice", sin_nanite=True, sin_choque=True, sin_sombra=True, sin_trazo=True)
def disco_helice(m: Cuerpo):
    """La helice girando deprisa: un velo que se aclara hacia el centro, con el filo de las puntas."""
    r = np.array([.12, .35, .62, .84, .90, .95])
    alfa = np.array([14, 34, 40, 38, 62, 0])
    tono = np.array([[60, 60, 62], [70, 70, 72], [76, 76, 78], [80, 80, 80], [226, 178, 60], [226, 178, 60]])
    a = np.linspace(0, 2 * np.pi, 49)
    v = np.stack([np.zeros((6, 49)), r[:, None] * np.cos(a), r[:, None] * np.sin(a)], -1)
    col = np.repeat(np.column_stack([tono, alfa])[:, None], 49, 1).reshape(-1, 4)
    i, j = np.meshgrid(np.arange(5), np.arange(48), indexing="ij")
    q = (i * 49 + j).ravel()[:, None]
    c = np.concatenate([q + (0, 49, 50), q + (0, 50, 1)])
    m.mete(v.reshape(-1, 3), (1, 0, 0), np.zeros((6 * 49, 2)), col, c, "cristal")
    m.mete(v.reshape(-1, 3), (-1, 0, 0), np.zeros((6 * 49, 2)), col, c[:, ::-1], "cristal")
