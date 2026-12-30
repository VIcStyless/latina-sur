"""La moto del juego, dibujada por programa: una trail urbana de un cilindro que no copia ningun modelo real.

Va en piezas para que el juego la mueva: moto_cuadro (tres colores), moto_manillar (con su origen en el giro de la direccion), moto_rueda
(origen en el eje) y moto_casco (origen en el centro de la cabeza). "moto" es la misma, entera, para dejarla de adorno.
Metros, frente a +x y origen en el suelo, a medio camino entre las ruedas. Las medidas las repite LatinaSurBici.cpp.
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import PchipInterpolator

from formas import Cuerpo, unitario
from modelos import modelo
from modelos_coches import huevo

RADIO, MEDIA_BASE = .31, .69                      # rueda y mitad de la distancia entre ejes
GIRO = np.array([.40, 0, .84])                    # por donde pasa el eje de la direccion
LANZA = np.radians(25)
ARRIBA = np.array([-np.sin(LANZA), 0, np.cos(LANZA)])
GOMA, NEGRO, OSCURO, ACERO, ALUMINIO = (24, 24, 25), (17, 17, 18), (40, 42, 44), (176, 178, 180), (150, 153, 156)
LADRILLO, NOCHE, CREMA = (178, 62, 40), (30, 48, 74), (224, 208, 176)


def piel(m: Cuerpo, secciones, color, material: str, lados=28, pasos=34, cuadra=.72, tuerce=None):
    """Cuerpo liso que pasa por secciones (x, altura del centro, medio ancho, alto hacia arriba, alto hacia abajo)."""
    s = np.asarray(secciones, float)
    t = np.linspace(0, 1, len(s))
    u = np.unique(np.concatenate([np.linspace(0, 1, pasos), [.004, .012, .03, .97, .988, .996]]))
    x, zc, w, sube, baja = PchipInterpolator(t, s)(u).T
    a = np.linspace(-np.pi, np.pi, lados + 1)
    f = lambda q: np.sign(q) * np.abs(q) ** cuadra
    y = w[:, None] * f(np.cos(a))
    z = zc[:, None] + np.where(np.sin(a) > 0, sube[:, None], baja[:, None]) * f(np.sin(a))
    v = np.stack([np.broadcast_to(x[:, None], y.shape), y, z], -1)
    if tuerce is not None:
        v = tuerce(v)
    n = unitario(np.cross(np.gradient(v, axis=1), np.gradient(v, axis=0)))
    n[:, 0] = n[:, -1] = unitario(n[:, 0] + n[:, -1])
    centro = v.mean(1, keepdims=True)
    if ((v - centro) * n).sum(-1).mean() < 0:
        n = -n
    k = lados + 1
    i, j = np.meshgrid(np.arange(len(u) - 1), np.arange(lados), indexing="ij")
    q = (i * k + j).ravel()[:, None]
    c = np.concatenate([q + (0, 1, k + 1), q + (0, k + 1, k)])
    p, nn = v.reshape(-1, 3), n.reshape(-1, 3)
    tri = p[c]
    mal = (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) * nn[c].mean(1)).sum(1) < 0
    c[mal] = c[mal][:, ::-1]
    m.mete(p, nn, np.stack([p[:, 0], p[:, 2]], 1), color, c, material)


def revolucion(m: Cuerpo, perfil, color, material: str, centro=(0, 0, 0), n=56):
    """Perfil (radio, y) que gira alrededor de y, con la cara hacia fuera del perfil recorrido de y menor a mayor."""
    q = np.asarray(perfil, float)
    a = np.linspace(0, 2 * np.pi, n + 1)
    t = np.gradient(q, axis=0)
    nr = unitario(np.stack([t[:, 1], -t[:, 0]], 1))
    v = np.stack([q[:, None, 0] * np.cos(a), np.broadcast_to(q[:, None, 1], (len(q), n + 1)), q[:, None, 0] * np.sin(a)], -1) + centro
    nn = np.stack([nr[:, None, 0] * np.cos(a), np.broadcast_to(nr[:, None, 1], (len(q), n + 1)), nr[:, None, 0] * np.sin(a)], -1)
    i, j = np.meshgrid(np.arange(len(q) - 1), np.arange(n), indexing="ij")
    k = (i * (n + 1) + j).ravel()[:, None]
    c = np.concatenate([k + (0, 1, n + 2), k + (0, n + 2, n + 1)])
    p, nn = v.reshape(-1, 3), nn.reshape(-1, 3)
    tri = p[c]
    mal = (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) * nn[c].mean(1)).sum(1) < 0
    c[mal] = c[mal][:, ::-1]
    m.mete(p, nn, np.zeros((len(p), 2)), color, c, material)


def _rueda(m: Cuerpo, centro=(0, 0, 0)):
    r, h = RADIO, .066
    a = np.linspace(-1, 1, 15) * np.radians(80)
    corona = np.column_stack([r - .058 + .058 * np.cos(a), h * np.sin(a) / np.sin(np.radians(80))])
    perfil = np.concatenate([[(r - .092, -h * .80), (r - .075, -h * .97)], corona, [(r - .075, h * .97), (r - .092, h * .80)]])
    revolucion(m, perfil, GOMA, "plastico", centro)
    for k in range(36):                           # tacos cortos a los lados de la banda
        g = 2 * np.pi * k / 36
        for s in (-1, 1):
            u, w = np.array([np.cos(g), 0, np.sin(g)]), np.array([-np.sin(g), 0, np.cos(g)])
            q0 = np.asarray(centro) + u * (r - .0045) + np.array([0, s * .026, 0])
            e = [q0 + w * i * .017 + np.array([0, j * .013, 0]) - u * (.007 if j * s > 0 else 0) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            alto = [p + u * .0058 for p in e]
            caras = [alto, [e[0], e[1], alto[1], alto[0]], [e[1], e[2], alto[2], alto[1]], [e[2], e[3], alto[3], alto[2]], [e[3], e[0], alto[0], alto[3]]]
            medio = np.mean(e + alto, 0)
            for f in caras:
                f = np.array(f)
                nf = np.cross(f[2] - f[0], f[3] - f[1])
                m.cuadros([f if nf @ (f.mean(0) - medio) > 0 else f[::-1]], np.zeros((1, 4, 2)), (30, 30, 31), "plastico")
    R = r - .092
    revolucion(m, [(R - .022, -.040), (R + .004, -.055), (R + .004, .055), (R - .022, .040)], (62, 64, 67), "galvanizado", centro)
    revolucion(m, [(R - .022, .040), (R - .026, 0), (R - .022, -.040)], (54, 56, 59), "galvanizado", centro)
    c = np.asarray(centro, float)
    m.tubo([c - (0, .052, 0), c + (0, .052, 0)], .046, (70, 72, 75), "galvanizado", 20, True)
    m.tubo([c - (0, .085, 0), c + (0, .085, 0)], .013, ACERO, "acero", 12, True)
    for k in range(6):                            # seis radios dobles
        for d in (-.13, .13):
            g = 2 * np.pi * k / 6
            u, w = np.array([np.cos(g), 0, np.sin(g)]), np.array([np.cos(g + d), 0, np.sin(g + d)])
            m.tubo([c + u * .036 + (0, .012 * np.sign(d), 0), c + w * (R - .012)], [.013, .0095], (62, 64, 67), "galvanizado", 7)
    for y, rr in ((-.058, .128), (.058, .092)):   # disco de freno a la derecha; corona o buje a la izquierda
        revolucion(m, [(rr - .040, y - .0022), (rr, y - .0022), (rr, y + .0022), (rr - .040, y + .0022)], ACERO, "acero", centro, 40)
        for k in range(5):
            g = 2 * np.pi * (k + .5) / 5
            u = np.array([np.cos(g), 0, np.sin(g)])
            m.tubo([c + u * .040 + (0, y, 0), c + u * (rr - .036) + (0, y, 0)], .006, OSCURO, "pintura", 5)


def _cuadro(m: Cuerpo, color):
    lado = lambda f: [f(s) for s in (-1, 1)]
    tubo = lambda p, r, col=OSCURO, mat="pintura", n=10: m.tubo(p, r, col, mat, n, True)
    # Bastidor
    tubo([GIRO - ARRIBA * .085, GIRO + ARRIBA * .085], .034, OSCURO, "pintura", 16)
    lado(lambda s: tubo([(.375, s * .022, .865), (.25, s * .085, .80), (.02, s * .118, .70), (-.17, s * .122, .60), (-.235, s * .112, .47), (-.225, s * .105, .345)], [.018, .021, .022, .022, .023, .022]))
    lado(lambda s: tubo([(.385, s * .018, .775), (.315, s * .045, .58), (.245, s * .092, .335), (.14, s * .115, .235), (-.12, s * .115, .225), (-.225, s * .105, .345)], .0165))
    lado(lambda s: tubo([(-.165, s * .112, .645), (-.42, s * .098, .735), (-.68, s * .062, .80)], .0135))
    lado(lambda s: tubo([(-.235, s * .110, .44), (-.45, s * .100, .66), (-.56, s * .086, .765)], .012))
    # Basculante, amortiguador y cadena
    lado(lambda s: m.tubo([(-.205, s * .098, .365), (-.42, s * .108, .345), (-MEDIA_BASE - .02, s * .098, RADIO)], [.030, .026, .020], ALUMINIO, "galvanizado", 10, True))
    m.tubo([(-.205, -.10, .365), (-.205, .10, .365)], .026, OSCURO, "pintura", 12, True)
    lado(lambda s: m.tubo([(-MEDIA_BASE, s * .088, RADIO), (-MEDIA_BASE, s * .122, RADIO)], .021, ACERO, "acero", 8, True))
    p0, p1 = np.array([-.265, 0, .665]), np.array([-.345, 0, .37])
    m.tubo([p0, p0 + (p1 - p0) * .55], .021, OSCURO, "pintura", 12, True)
    m.tubo([p0 + (p1 - p0) * .5, p1], .012, ACERO, "acero", 10, True)
    t = np.linspace(0, 1, 110)
    eje, u = (p1 - p0) / np.linalg.norm(p1 - p0), np.array([0, 1.0, 0])
    w = np.cross(eje, u)
    g = t * 2 * np.pi * 7.5
    m.tubo(p0 + (p1 - p0) * (.08 + .84 * t)[:, None] + .036 * (np.cos(g)[:, None] * u + np.sin(g)[:, None] * w), .0058, (196, 60, 34), "esmalte", 7)
    for z0, z1 in ((.400, .398), (.300, .238)):
        m.tubo([(-.150, .073, z0 if z0 > .35 else .305), (-MEDIA_BASE, .073, z1)], .0075, (96, 92, 84), "galvanizado", 4)
    m.caja((-.40, .062, .405), (-.14, .088, .425), NEGRO, "plastico")
    # Motor: carter, tapas, cilindro con sus aletas y culata
    piel(m, [(-.205, .355, .02, .02, .02), (-.195, .36, .085, .075, .075), (-.10, .355, .112, .115, .105), (.06, .345, .116, .100, .105), (.17, .34, .098, .080, .085), (.205, .335, .03, .03, .03)], (92, 95, 98), "galvanizado", 24, 24, .55)
    for s, x, z, r, h in ((-1, .045, .345, .092, .158), (-1, -.115, .352, .060, .140), (1, .055, .345, .080, .150), (1, -.150, .352, .052, .136)):
        m.tubo([(x, s * .08, z), (x, s * (h - .012), z), (x, s * h, z)], [r, r, r * .86], ALUMINIO, "galvanizado", 28, True)
        for k in range(6):
            a = 2 * np.pi * k / 6 + .3
            m.tubo([(x + r * .93 * np.cos(a), s * (h - .03), z + r * .93 * np.sin(a)), (x + r * .93 * np.cos(a), s * (h + .001), z + r * .93 * np.sin(a))], .0062, ACERO, "acero", 6, True)
    e = np.array([.30, 0, .954])
    pie = np.array([.055, 0, .432])
    m.tubo([pie, pie + e * .155], .066, (70, 73, 76), "galvanizado", 20)
    for k in range(9):
        c = pie + e * (.012 + .0172 * k)
        m.tubo([c, c + e * .0055], .094 - .004 * abs(k - 4) / 4, (84, 87, 90), "galvanizado", 26, True)
    c = pie + e * .172
    m.tubo([c, c + e * .052, c + e * .068], [.090, .088, .070], ALUMINIO, "galvanizado", 26, True)
    m.tubo([c + (-.06, 0, .03), c + (-.145, 0, .055)], [.034, .029], NEGRO, "plastico", 12, True)              # admision
    m.caja((-.21, -.085, .565), (-.075, .085, .705), NEGRO, "plastico")                                        # filtro
    # Escape
    m.tubo([c + (.072, -.030, .020), c + (.135, -.036, -.005), (.292, -.050, .50), (.268, -.090, .34), (.17, -.128, .248), (-.02, -.142, .235), (-.20, -.152, .285), (-.30, -.160, .338)],
           [.021, .021, .0205, .0205, .0205, .021, .0215, .024], (168, 158, 146), "acero", 14)
    m.tubo([(-.285, -.160, .330), (-.33, -.165, .354), (-.66, -.176, .512), (-.695, -.177, .529)], [.028, .047, .050, .036], (150, 152, 155), "acero", 22, True)
    m.tubo([(-.688, -.177, .5255), (-.712, -.178, .537)], .020, NEGRO, "plastico", 14, True)
    m.tubo([(-.42, -.168, .398), (-.55, -.173, .460)], .0525, OSCURO, "pintura", 22, True)
    # Deposito, tapas laterales, asiento y colin
    piel(m, [(-.075, .765, .020, .020, .020), (-.065, .775, .085, .050, .050), (.03, .805, .118, .090, .085), (.15, .832, .148, .108, .105), (.27, .842, .146, .094, .100), (.355, .838, .110, .066, .082), (.392, .830, .030, .022, .030)], color, "esmalte", 40, 46, .74)
    m.tubo([(.20, 0, .925), (.20, 0, .946)], .034, OSCURO, "acero", 24, True)
    for s in (-1, 1):                             # franja y goma para las rodillas
        t = np.linspace(-1, 1, 9)
        piel(m, [(-.035, .80, .003, .02, .02), (.0, .802, .012, .046, .046), (.08, .815, .014, .052, .052), (.135, .822, .003, .03, .03)], NEGRO, "plastico", 16, 14, .8, lambda v, s=s: v + np.array([0, s * .128, 0]) - np.array([0, s * .014, 0]) * np.clip((.09 - v[..., :1]) / .12, 0, 1))
        m.cuadros([[(-.255, s * .118, .53), (-.055, s * .128, .545), (-.09, s * .124, .715), (-.33, s * .108, .738)][::s]], [[(0, 0), (1, 0), (1, 1), (0, 1)]], color, "esmalte")
        m.cuadros([[(-.255, s * .112, .53), (-.055, s * .122, .545), (-.09, s * .118, .715), (-.33, s * .102, .738)][::-s]], [[(0, 0), (1, 0), (1, 1), (0, 1)]], NEGRO, "plastico")
        m.cuadros([[(-.235, s * .1195, .60), (-.075, s * .1270, .612), (-.082, s * .1260, .648), (-.262, s * .1165, .640)][::s]], [[(0, 0), (1, 0), (1, 1), (0, 1)]], CREMA, "esmalte")
    piel(m, [(.005, .795, .020, .015, .02), (-.01, .795, .085, .030, .04), (-.12, .785, .128, .030, .045), (-.27, .785, .140, .032, .045), (-.38, .802, .132, .040, .05), (-.52, .826, .122, .036, .045), (-.68, .848, .098, .028, .035), (-.715, .846, .03, .010, .012)], NEGRO, "tela", 28, 40, .62)
    piel(m, [(-.30, .755, .02, .02, .02), (-.33, .755, .100, .035, .045), (-.52, .782, .100, .032, .045), (-.70, .815, .074, .028, .032), (-.775, .832, .020, .012, .012)], color, "esmalte", 26, 28, .7)
    lado(lambda s: m.tubo([(-.44, s * .118, .805), (-.52, s * .142, .842), (-.68, s * .128, .872), (-.775, s * .040, .872), (-.775, 0, .872)], .011, OSCURO, "pintura", 9, True))
    # Guardabarros trasero, piloto y placa sin numero
    m.tubo([(-.60, 0, .765), (-.755, 0, .765), (-.86, 0, .655), (-.905, 0, .545)], [.022, .026, .022, .014], NEGRO, "plastico", 10, True)
    m.caja((-.800, -.052, .775), (-.775, .052, .812), (120, 12, 14), "vidrio")
    m.caja((-.905, -.095, .560), (-.897, .095, .700), NEGRO, "plastico", 0)
    m.caja((-.909, -.088, .568), (-.905, .088, .692), (226, 226, 222), "plastico", 0)
    lado(lambda s: (m.tubo([(-.76, s * .03, .755), (-.79, s * .135, .752)], .006, NEGRO, "plastico", 6), huevo(m, (-.795, s * .148, .752), (.022, .017, .017), (206, 108, 22), "vidrio", .8, 8)))
    # Estribos, palancas y caballete
    lado(lambda s: (m.tubo([(-.16, s * .108, .335), (-.16, s * .140, .330)], .010, ACERO, "acero", 8, True), m.tubo([(-.16, s * .138, .330), (-.16, s * .232, .330)], .0125, GOMA, "plastico", 10, True)))
    m.tubo([(-.13, .150, .325), (.03, .162, .292), (.035, .195, .296)], .0065, ACERO, "acero", 6, True)
    m.tubo([(-.13, -.150, .325), (.0, -.166, .286), (.01, -.205, .290)], .0065, ACERO, "acero", 6, True)
    lado(lambda s: m.tubo([(-.46, s * .102, .52), (-.40, s * .215, .515)], .0105, GOMA, "plastico", 8, True))
    m.tubo([(-.06, .105, .235), (-.20, .150, .205), (-.30, .162, .195)], .010, OSCURO, "pintura", 8, True)


def _manillar(m: Cuerpo, color, en=(0.0, 0.0, 0.0)):
    o = np.asarray(en, float)
    P = lambda x, y, z: o + (x, y, z)
    eje = np.array([MEDIA_BASE, 0, RADIO]) - GIRO
    for s in (-1, 1):
        a = o + eje + (0, s * .098, 0)
        m.tubo([a - ARRIBA * .03, a + ARRIBA * .02, a + ARRIBA * .34, a + ARRIBA * .35], [.020, .029, .029, .025], (74, 77, 80), "galvanizado", 16, True)
        m.tubo([a + ARRIBA * .34, a + ARRIBA * .43], [.030, .026], NEGRO, "plastico", 14)
        m.tubo([a + ARRIBA * .33, a + ARRIBA * .675], .0205, ACERO, "acero", 16, True)
    adelante = np.array([np.cos(LANZA), 0, np.sin(LANZA)])
    for t, g in ((.445, .034), (.632, .028)):     # tijas
        c0 = o + eje + ARRIBA * t
        q = np.array([[-.062, -.128], [.030, -.128], [.030, .128], [-.062, .128]])
        abajo, arriba = [np.array([c0 + adelante * u + np.array([0, w, 0]) + ARRIBA * h for u, w in q]) for h in (-g / 2, g / 2)]
        medio = np.concatenate([abajo, arriba]).mean(0)
        for f in [arriba, abajo] + [np.array([abajo[i], abajo[(i + 1) % 4], arriba[(i + 1) % 4], arriba[i]]) for i in range(4)]:
            nf = np.cross(f[2] - f[0], f[3] - f[1])
            m.cuadros([f if nf @ (f.mean(0) - medio) > 0 else f[::-1]], np.zeros((1, 4, 2)), (58, 60, 63), "galvanizado")
    # Guardabarros delantero: una tira curva sobre la rueda
    g = np.radians(np.linspace(28, 158, 26))
    y = np.linspace(-1, 1, 9)
    R = RADIO + .034 - .020 * np.abs(y) ** 2.4
    v = np.stack([o[0] + eje[0] + R[None] * np.cos(g)[:, None], np.broadcast_to(o[1] + y * .074, (26, 9)), o[2] + eje[2] + R[None] * np.sin(g)[:, None]], -1)
    n = unitario(np.cross(np.gradient(v, axis=1), np.gradient(v, axis=0)))
    if (n[:, 4] * (v[:, 4] - (o + eje))).sum(-1).mean() < 0:
        n = -n
    i, j = np.meshgrid(np.arange(25), np.arange(8), indexing="ij")
    q = (i * 9 + j).ravel()[:, None]
    c = np.concatenate([q + (0, 1, 10), q + (0, 10, 9)])
    p, nn = v.reshape(-1, 3), n.reshape(-1, 3)
    tri = p[c]
    mal = (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) * nn[c].mean(1)).sum(1) < 0
    c[mal] = c[mal][:, ::-1]
    m.mete(p, nn, np.zeros((len(p), 2)), color, c, "esmalte")
    m.mete(p - nn * .003, -nn, np.zeros((len(p), 2)), NEGRO, c[:, ::-1], "plastico")
    # Faro redondo, cuadro de mandos y manillar
    huevo(m, P(.105, 0, -.015), (.088, .094, .094), NEGRO, "esmalte", .95, 18)
    m.tubo([P(.150, 0, -.015), P(.182, 0, -.015)], [.094, .096], ACERO, "acero", 34, True)
    m.tubo([P(.180, 0, -.015), P(.1905, 0, -.015), P(.194, 0, -.015)], [.086, .080, .050], (238, 240, 244), "vidrio_claro", 34, True)
    for s in (-1, 1):
        m.tubo([P(.095, s * .088, -.015), P(.060, s * .112, -.005)], .010, OSCURO, "pintura", 8)
        m.tubo([P(.075, s * .10, -.055), P(.080, s * .175, -.055)], .0065, NEGRO, "plastico", 6)
        huevo(m, P(.082, s * .190, -.055), (.024, .018, .018), (206, 108, 22), "vidrio", .8, 8)
    m.tubo([P(.040, 0, .090), P(.012, 0, .125)], [.050, .050], NEGRO, "plastico", 24, True)
    m.tubo([P(.013, 0, .1238), P(.0105, 0, .1268)], .043, (30, 34, 40), "vidrio", 24, True)
    m.tubo([P(-.078, -.385, .222), P(-.070, -.26, .222), P(-.035, -.13, .165), P(-.020, -.05, .150), P(-.020, .05, .150), P(-.035, .13, .165), P(-.070, .26, .222), P(-.078, .385, .222)], .0135, OSCURO, "pintura", 12, True)
    for s in (-1, 1):
        m.tubo([P(-.020, s * .045, .095), P(-.020, s * .045, .150)], .017, (58, 60, 63), "galvanizado", 10, True)
        m.tubo([P(-.0780, s * .392, .222), P(-.0710, s * .270, .222)], .0178, GOMA, "plastico", 14, True)
        m.tubo([P(-.0788, s * .392, .222), P(-.0796, s * .408, .222)], .0190, ACERO, "acero", 12, True)
        m.tubo([P(-.055, s * .245, .222), P(-.018, s * .270, .216), P(-.022, s * .390, .212)], [.008, .0062, .0052], ACERO, "acero", 7, True)
        m.caja(P(-.088, s * .222 if s > 0 else s * .258, .206), P(-.052, s * .258 if s > 0 else s * .222, .244), NEGRO, "plastico")
        m.tubo([P(-.062, s * .235, .235), P(-.050, s * .285, .335), P(-.052, s * .330, .372)], .0055, NEGRO, "plastico", 7)
        huevo(m, P(-.052, s * .352, .392), (.016, .068, .040), NEGRO, "plastico", .75, 12)
        m.cuadros([[P(-.0690, s * .352 + q[0] * .058, .392 + q[1] * .031) for q in ((1, -1), (-1, -1), (-1, 1), (1, 1))]], np.zeros((1, 4, 2)), (120, 128, 134), "acero")
    m.caja(P(-.045, -.175, .185), P(-.012, -.140, .225), OSCURO, "plastico")
    # Pinza y latiguillo
    a = o + eje + np.array([-.085, -.066, .085])
    m.caja(a - (.030, .020, .040), a + (.030, .020, .040), (62, 64, 68), "galvanizado")
    m.tubo([a + (0, -.012, .04), o + eje + ARRIBA * .30 + (-.045, -.10, 0), o + eje + ARRIBA * .62 + (-.05, -.09, 0), P(-.035, -.155, .195)], .0042, NEGRO, "plastico", 5)


for _n, _c in (("", LADRILLO), ("_b", NOCHE), ("_c", CREMA)):
    modelo("moto_cuadro" + _n, sin_choque=True)(lambda m, c=_c: _cuadro(m, c))
    modelo("moto_manillar" + _n, sin_choque=True)(lambda m, c=_c: _manillar(m, c))


@modelo("moto_rueda", sin_choque=True)
def moto_rueda(m: Cuerpo):
    _rueda(m)


@modelo("moto_casco", sin_choque=True)
def moto_casco(m: Cuerpo):
    """Casco abierto con pantalla. La cara mira a +x."""
    a, b = np.meshgrid(np.linspace(-np.pi * .36, np.pi / 2, 26), np.linspace(-np.pi, np.pi, 49), indexing="ij")
    r = np.array([.142, .124, .142])
    u = np.stack([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)], -1)
    abierto = (np.abs(b) < np.radians(74)) & (a < np.radians(24))
    v = u * r + (-.012, 0, .012)
    k = 49
    i, j = np.meshgrid(np.arange(25), np.arange(48), indexing="ij")
    q = (i * k + j).ravel()
    fuera = abierto[:-1, :-1] | abierto[1:, 1:] | abierto[1:, :-1] | abierto[:-1, 1:]
    q = q[~fuera.ravel()][:, None]
    c = np.concatenate([q + (0, 1, k + 1), q + (0, k + 1, k)])
    p, n = v.reshape(-1, 3), unitario(u / r).reshape(-1, 3)
    t = p[c]
    mal = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * n[c].mean(1)).sum(1) < 0
    c[mal] = c[mal][:, ::-1]
    m.mete(p, n, np.zeros((len(p), 2)), CREMA, c, "esmalte")
    m.mete(p - n * .010, -n, np.zeros((len(p), 2)), NEGRO, c[:, ::-1], "tela")
    for s in (-1, 1):                              # ribete de la abertura y bisagra de la pantalla
        m.tubo([(-.012 + .124 * np.cos(np.radians(74)), s * .122 * np.sin(np.radians(76)), z) for z in np.linspace(-.095, .06, 6)], .006, NEGRO, "plastico", 6, True)
        m.tubo([(.010, s * .112, .052), (.010, s * .128, .052)], .015, NEGRO, "plastico", 12, True)
    g = np.linspace(-76, 76, 21)
    m.tubo([(-.012 + .147 * np.cos(np.radians(x)) * np.cos(np.radians(24)), .129 * np.sin(np.radians(x)) * np.cos(np.radians(24)), .012 + .147 * np.sin(np.radians(24))) for x in g], .006, NEGRO, "plastico", 6, True)
    e, f = np.meshgrid(np.radians(np.linspace(-14, 27, 9)), np.radians(np.linspace(-74, 74, 25)), indexing="ij")
    w = np.stack([np.cos(e) * np.cos(f), np.cos(e) * np.sin(f), np.sin(e)], -1)
    p = (w * (.158, .136, .150) + (-.012, 0, .012)).reshape(-1, 3)
    n = unitario(w / (.158, .136, .150)).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(8), np.arange(24), indexing="ij")
    q = (i * 25 + j).ravel()[:, None]
    c = np.concatenate([q + (0, 1, 26), q + (0, 26, 25)])
    t = p[c]
    mal = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * n[c].mean(1)).sum(1) < 0
    c[mal] = c[mal][:, ::-1]
    m.mete(p, n, np.zeros((len(p), 2)), (26, 30, 34, 120), c, "cristal")
    m.tubo([(.02, s, z) for s, z in ((-.105, -.10), (-.06, -.135), (0, -.145), (.06, -.135), (.105, -.10))], .007, NEGRO, "tela", 6, True)


@modelo("moto", sin_choque=False)
def moto(m: Cuerpo):
    _cuadro(m, LADRILLO)
    _manillar(m, LADRILLO, GIRO)
    _rueda(m, (MEDIA_BASE, 0, RADIO))
    _rueda(m, (-MEDIA_BASE, 0, RADIO))
