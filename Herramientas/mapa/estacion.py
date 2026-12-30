"""La estacion de Aluche, hecha a mano: tablero del metro, anden, marquesinas, vestibulo, torre, fuentes de la plaza y bajada a Cercanias.

Planta, cotas y marquesinas salen de la cartografia 1:1000 y del modelo municipal en 3D; el aspecto, de fotos con licencia abierta de Wikimedia
Commons (FUENTES.md), solo miradas. El vestibulo es interpretado: no es el plano real. Rotulos y emblema, inventados. Lo llama hitos_3d.py.

Se levanta en llano y al final se le da la pendiente de la via, que casi no se nota: 2 mm por metro. Coordenadas del viaducto (viaducto.py).
"""
from __future__ import annotations

import numpy as np
import shapely

import viaducto as v
from obra import Obra, Plano

PIEZAS = (12019628, 12019629, 12019630, 10000336, 10000337)              # lo que se quita del modelo municipal
VIGA, SUELO, AZUL, NOCHE, ROJO = (186, 178, 162), (112, 84, 62), (30, 74, 148), (16, 26, 48), (172, 24, 30)
CREMA, VERDE, AMARILLO, OSCURO = (243, 233, 220), (31, 91, 67), (242, 182, 50), (52, 54, 58)
CRISTAL = ((150, 176, 182, 46), "cristal")
CARRIL, ANDEN, BAJO, CALLE = v.CARRIL, v.CARRIL + v.ANDEN, v.CARRIL - .80, v.PLAZA + .02
TECHO, LINTERNA = 669.05, 669.75                 # cara de arriba de las marquesinas de los lados y de la del centro
SUR, NORTE = (lambda s: v.eje("sur", s)), (lambda s: v.eje("norte", s))
PELDANOS, HUELLA = 35, .285
SUBIDAS = ((86.0, -1), (92.0, 1))                # donde arranca cada escalera y hacia donde sube
ANCHO = (-1.5, 2.3)                              # de los dos huecos de escalera


def _prisma(m: Obra, s, d0, d1, z0, z1, color, mat: str, caras: str = "abid") -> None:
    """Pieza larga que sigue el viaducto. caras: arriba, abajo, izquierda (d menor), derecha."""
    s, d0, d1, z0, z1 = np.broadcast_arrays(*(np.atleast_1d(np.asarray(x, float)) for x in (s, d0, d1, z0, z1)))
    p = lambda d, z: np.column_stack([v.mundo(s, d), z])
    a, b, e, f = p(d0, z0), p(d1, z0), p(d1, z1), p(d0, z1)              # abajo izq, abajo der, arriba der, arriba izq
    u0, u1 = s[:-1], s[1:]
    def cara(p1, p2, w1, w2):                    # p1 y p2: las dos aristas largas, p1 la de abajo vista de frente
        q = np.stack([p1[:-1], p1[1:], p2[1:], p2[:-1]], 1)
        uv = np.stack([np.column_stack([u0, w1[:-1]]), np.column_stack([u1, w1[1:]]), np.column_stack([u1, w2[1:]]), np.column_stack([u0, w2[:-1]])], 1)
        m.cuadros(q, uv, color, mat)
    if "a" in caras:
        cara(f, e, d0, d1)
    if "b" in caras:
        cara(b, a, d1, d0)
    if "i" in caras:
        cara(a, f, -z0, -z1)
    if "d" in caras:
        m.cuadros(np.stack([b[1:], b[:-1], e[:-1], e[1:]], 1), np.stack([np.column_stack([u1, -z0[1:]]), np.column_stack([u0, -z0[:-1]]), np.column_stack([u0, -z1[:-1]]), np.column_stack([u1, -z1[1:]])], 1), color, mat)
    if len(caras) == 4:                          # las puntas
        for q in ([b[0], a[0], f[0], e[0]], [a[-1], b[-1], e[-1], f[-1]]):
            w = float(np.hypot(*(np.asarray(q[1]) - q[0])[:2]))
            h = float(q[2][2] - q[1][2])
            m.cuadros([q], [[(0, 0), (w, 0), (w, -h), (0, -h)]], color, mat)


def _linea(s0: float, s1: float, d) -> Plano:
    """Pared recta entre dos puntos del viaducto; el interior queda hacia las d mayores si s crece."""
    return Plano(v.mundo(s0, d(s0)), v.mundo(s1, d(s1)))


def _emblema(m: Obra, pl: Plano, s: float, z: float, r: float, d: float = -.05) -> None:
    """Disco amarillo con una M: el de los transportes del juego."""
    for radio, sale, color in ((r * 1.14, 0.0, NOCHE), (r, .02, AMARILLO)):
        a = np.linspace(0, 2 * np.pi, 33)[:-1]
        p = pl(s + radio * np.cos(a), d - sale, z + radio * np.sin(a))
        i = np.arange(1, 31)[:, None]
        m.mete(p, np.array([*(-pl.n), 0]), np.column_stack([np.cos(a), np.sin(a)]), color, np.concatenate([np.zeros_like(i), i, i + 1], 1), "pintura")
        o = pl(s + radio * np.cos(a), d + .05, z + radio * np.sin(a))
        m.cuadros(np.stack([o, np.roll(o, -1, 0), np.roll(p, -1, 0), p], 1), np.zeros((32, 4, 2)), color, "pintura")
    m.letras(pl, "M", s, z - r * .42, r * .84, d - .03, .015, NOCHE)


def _cartel(m: Obra, pl: Plano, s: float, z: float, ancho: float, alto: float, texto: str, d: float = 0.0, dos: bool = False, luce: bool = False) -> None:
    """Cartel de la estacion: noche, raya verde y letras crema, con el emblema a un lado."""
    for k, q in enumerate((pl, Plano(pl.q, pl.p)) if dos else (pl,)):
        x, e = (s, d) if k == 0 else (pl.largo - s, -d - .10 if dos else -d)
        if k == 0:
            m.bloque(q, (x - ancho / 2, e, z), (x + ancho / 2, e + .10, z + alto), NOCHE, "pintura")
        m.bloque(q, (x - ancho / 2, e - .012, z + alto * .10), (x + ancho / 2, e, z + alto * .20), VERDE, "pintura")
        _emblema(m, q, x - ancho / 2 + alto * .62, z + alto * .60, alto * .27, e - .012)
        m.letras(q, texto, x + alto * .42, z + alto * .40, alto * .40, e, .02, CREMA, "luz" if luce else "pintura", ancho=ancho - alto * 1.55)


def _hierro(m: Obra, pl: Plano, s0: float, s1: float, d: float, z: float, alto: float = 1.12, paso: float = 2.0, color=ROJO, barras: int = 4) -> None:
    """Barandilla de tubo."""
    for s in np.linspace(s0, s1, max(2, int(round((s1 - s0) / paso)) + 1)):
        m.bloque(pl, (s - .028, d - .028, z), (s + .028, d + .028, z + alto), color, "pintura")
    for k in range(1, barras + 1):
        m.bloque(pl, (s0, d - .02, z + alto * k / barras - .04), (s1, d + .02, z + alto * k / barras), color, "pintura")


def _tablero(m: Obra, suelo, azar) -> None:
    s = np.linspace(v.DESDE, v.HASTA, 36)
    n, u = NORTE(s), SUR(s)
    # La losa, con los dos huecos de las escaleras
    huecos = shapely.union_all([v.rectangulo(*sorted((a + g * 3.0, a + g * PELDANOS * HUELLA))[:1], ANCHO[0], sorted((a + g * 3.0, a + g * PELDANOS * HUELLA))[1], ANCHO[1]) for a, g in SUBIDAS])
    losa = shapely.difference(v.tablero(), huecos)
    m.planta(losa, CARRIL - .12, (120, 114, 106), "hormigon")
    m.planta(losa, BAJO, (128, 122, 114), "hormigon", True)
    for a, g in SUBIDAS:
        s0, s1 = sorted((a + g * 3.0, a + g * PELDANOS * HUELLA))
        pr = [Plano(v.mundo(s0, ANCHO[0]), v.mundo(s1, ANCHO[0])), Plano(v.mundo(s1, ANCHO[0]), v.mundo(s1, ANCHO[1])), Plano(v.mundo(s1, ANCHO[1]), v.mundo(s0, ANCHO[1])), Plano(v.mundo(s0, ANCHO[1]), v.mundo(s0, ANCHO[0]))]
        for q in pr:
            m.cara(q, 0, q.largo, BAJO, ANDEN, 0, (206, 204, 196), "azulejo", True)
    # Vigas de borde: hormigon de tablas, cada tabla de su tono
    for lado, eje in ((-1, NORTE), (1, SUR)):
        d1, d0 = (lambda x, e=eje, g=lado: e(x) + g * 2.65), (lambda x, e=eje, g=lado: e(x) + g * 2.30)
        dentro, fuera = (d1(s), d0(s)) if lado < 0 else (d0(s), d1(s))
        _prisma(m, s, dentro, fuera, BAJO - .02, ANDEN, VIGA, "hormigon", "ab" + ("d" if lado < 0 else "i"))
        largos = np.arange(v.DESDE, v.HASTA, 3.1)
        z = np.linspace(BAJO - .02, ANDEN, 8)
        q, uv, col = [], [], []
        for a in largos:
            b = min(a + 3.1, v.HASTA)
            for z0, z1 in zip(z[:-1], z[1:]):
                x, y = (a, b) if lado < 0 else (b, a)
                p0, p1 = v.mundo(x, d1(x)), v.mundo(y, d1(y))
                q.append([(*p0, z0), (*p1, z0), (*p1, z1), (*p0, z1)])
                uv.append([(x, -z0), (y, -z0), (y, -z1), (x, -z1)])
                col.append(np.array(VIGA) * azar.uniform(.86, 1.08))
        m.cuadros(q, uv, np.array(col), "hormigon")
        # Pasillo de servicio por fuera de la via, con su barandilla roja
        x0, x1 = eje(s) + lado * 1.45, eje(s) + lado * 2.31
        _prisma(m, s, np.minimum(x0, x1), np.maximum(x0, x1), ANDEN - .26, ANDEN, (206, 202, 192), "hormigon")
        x0, x1 = eje(s) + lado * 1.80, eje(s) + lado * 1.86
        _prisma(m, s, np.minimum(x0, x1), np.maximum(x0, x1), CARRIL - .12, ANDEN - .26, (92, 88, 82), "hormigon", "id")
        for a in np.linspace(v.DESDE, v.HASTA, 8)[:-1]:
            b = a + (v.HASTA - v.DESDE) / 7
            _hierro(m, _linea(a, b, lambda x: eje(x) + lado * 2.42), 0, (v.HASTA - v.DESDE) / 7, 0, ANDEN)
    # Pilares, con su dintel. Lejos de los carriles y, en el vestibulo, metidos en las fachadas
    for x in (2.5, 11.5, 28.5, 40, 52, 64, 75, 86.5, 98, 109, 121.8, 133, 145):
        a, b = float(NORTE(x)), float(SUR(x))
        pl = Plano(v.mundo(x, a), v.mundo(x, b))
        w = b - a
        m.bloque(pl, (-2.2, -.42, BAJO - .50), (w + 2.2, .42, BAJO), (150, 143, 132), "hormigon")
        libre = not v.VESTIBULO[0] - 1 < x < v.VESTIBULO[1] + 1
        for d in ((-.6, w / 3, 2 * w / 3, w + .6) if libre else (.6, w - .6)):
            pie = float(suelo(pl(d, 0, 0)[:2])[0]) - .4
            m.bloque(pl, (d - .30, -.48, pie), (d + .30, .48, BAJO - .45), (158, 151, 140), "hormigon")
    # Estribos y aletas
    for x, g in ((v.DESDE, 1), (v.HASTA, -1)):
        a, b = float(NORTE(x)) - 2.65, float(SUR(x)) + 2.65
        pl = Plano(v.mundo(x, -22), v.mundo(x, 22))                      # aqui 's' es la d del viaducto, desde -22
        for k in np.arange(0, 44, 1.0):
            d = k - 21.5
            abajo = float(suelo(v.mundo(x + g * 1.4, d))[0])
            arriba = ANDEN if a < d < b else float(suelo(v.mundo(x - g * 1.6, d))[0]) + .30
            if a < d < b or arriba > abajo + .55:
                m.bloque(pl, (k, -.30, min(abajo, arriba) - .6), (k + 1, .30, BAJO + .02 if a < d < b else arriba), (164, 157, 145), "hormigon")
    # Luces del paso inferior
    for x in (6, 17, 27, 38, 50, 58, 119, 128, 138):
        for d in (float(NORTE(x)) + 3.5, float(SUR(x)) - 3.5):
            m.bloque(_linea(x - .7, x + .7, lambda q, d=d: d), (0, -.07, BAJO - .09), (1.4, .07, BAJO - .02), (255, 246, 226), "luz")
        if x in (17, 38, 50, 128):
            m.luz((*v.mundo(x, (NORTE(x) + SUR(x)) / 2), BAJO - .12), 1.4, 6.0, 5200, 3900, 16)


def _anden(m: Obra, azar) -> None:
    A, B = 5.5, 149.4
    s = np.linspace(A, B, 30)
    a, b = NORTE(s) + 1.33, SUR(s) - 1.33
    huecos = shapely.union_all([v.rectangulo(min(x + g * 3.0, x + g * PELDANOS * HUELLA), ANCHO[0], max(x + g * 3.0, x + g * PELDANOS * HUELLA), ANCHO[1]) for x, g in SUBIDAS])
    piso = shapely.difference(shapely.Polygon(np.vstack([v.mundo(s, a), v.mundo(s, b)[::-1]])), huecos)
    m.planta(piso, ANDEN, SUELO, "azulejo")
    _prisma(m, s, a, b, ANDEN - .30, ANDEN, (206, 202, 192), "hormigon", "id")
    _prisma(m, s, a + .30, b - .30, CARRIL - .12, ANDEN - .28, (96, 92, 86), "hormigon", "id")
    _prisma(m, s, a, a + .30, ANDEN - .30, ANDEN - .30, (96, 92, 86), "hormigon", "b")
    _prisma(m, s, b - .30, b, ANDEN - .30, ANDEN - .30, (96, 92, 86), "hormigon", "b")
    for x, z in ((A, -1), (B, 1)):
        p = Plano(*((v.mundo(x, SUR(x) - 1.33), v.mundo(x, NORTE(x) + 1.33)) if z < 0 else (v.mundo(x, NORTE(x) + 1.33), v.mundo(x, SUR(x) - 1.33))))
        m.cara(p, 0, p.largo, CARRIL - .12, ANDEN, 0, (150, 144, 134), "hormigon")
        _hierro(m, p, .1, p.largo - .1, .06, ANDEN)
    for w0, w1, color, mat in ((0, .32, (214, 210, 200), "hormigon"), (.32, .74, (226, 190, 58), "azulejo"), (1.46, 1.72, (44, 42, 42), "chapa")):
        for q0, q1 in ((a + w0, a + w1), (b - w1, b - w0)):
            _prisma(m, s, q0, q1, ANDEN, ANDEN + .006, color, mat, "a")
    # Brocales de las escaleras
    for x, g in SUBIDAS:
        s0, s1 = sorted((x + g * 3.0, x + g * PELDANOS * HUELLA))
        for q in ((v.mundo(s0, ANCHO[0] - .06), v.mundo(s1, ANCHO[0] - .06)), (v.mundo(s1, ANCHO[1] + .06), v.mundo(s0, ANCHO[1] + .06)), *(((v.mundo(s0, ANCHO[1]), v.mundo(s0, ANCHO[0])),) if g > 0 else ((v.mundo(s1, ANCHO[0]), v.mundo(s1, ANCHO[1])),))):
            p = Plano(*q)
            m.bloque(p, (0, -.05, ANDEN), (p.largo, .05, ANDEN + .30), AZUL, "pintura")
            m.cristalera(p, 0, p.largo, ANDEN + .30, ANDEN + 1.15, -.03, max(1, int(p.largo / 1.6)), marco=(AZUL, "pintura"), cristal=CRISTAL, dos_caras=True)
        # el cartel de salida, sobre la boca
        y = x + g * (PELDANOS * HUELLA + .6)
        p = Plano(v.mundo(y, ANCHO[0]), v.mundo(y, ANCHO[1])) if g > 0 else Plano(v.mundo(y, ANCHO[1]), v.mundo(y, ANCHO[0]))
        m.bloque(p, (.5, -.05, ANDEN + 2.45), (p.largo - .5, .05, ANDEN + 2.85), VERDE, "pintura")
        for q in (p, Plano(p.q, p.p)):
            m.letras(q, "SALIDA", p.largo / 2, ANDEN + 2.56, .19, -.05, .015, CREMA)
        for k in (.7, p.largo - .7):
            m.bloque(p, (k - .015, -.015, ANDEN + 2.85), (k + .015, .015, TECHO - .2), OSCURO, "pintura")


def _marquesinas(m: Obra, azar) -> None:
    s = np.linspace(6.7, 147.0, 40)
    for eje, g in ((SUR, -1), (NORTE, 1)):       # g: hacia donde queda el centro del anden
        fuera, dentro = (lambda x, e=eje: e(x) + g * 1.55), (lambda x, e=eje: e(x) + g * 5.95)
        a, b = np.minimum(fuera(s), dentro(s)), np.maximum(fuera(s), dentro(s))
        _prisma(m, s, a, b, TECHO - .06, TECHO, (112, 126, 142), "chapa")
        for x in np.arange(7.2, 147, 3.0):       # correas rojas
            p = Plano(v.mundo(x, min(fuera(x), dentro(x))), v.mundo(x, max(fuera(x), dentro(x))))
            m.bloque(p, (0, -.05, TECHO - .28), (p.largo, .05, TECHO - .06), ROJO, "pintura")
            m.bloque(p, (0, -.10, TECHO - .30), (p.largo, .10, TECHO - .28), ROJO, "pintura")
        for w, alto, color in ((0.06, .30, AZUL), (4.10, .34, ROJO)):
            _prisma(m, s, eje(s) + g * (1.55 + w) - .06, eje(s) + g * (1.55 + w) + .06, TECHO - .28 - alto + .1, TECHO - .06, color, "pintura")
        # Faldon azul de chapa perforada, con su marco
        x0 = eje(s) + g * 1.50
        for z0, z1, grueso, color in ((TECHO + .22, TECHO + .30, .10, AZUL), (TECHO - .70, TECHO - .62, .10, AZUL), (TECHO - .62, TECHO + .22, .03, NOCHE)):
            _prisma(m, s, x0 - grueso / 2, x0 + grueso / 2, z0, z1, color, "pintura")
        for x in np.arange(6.8, 147.05, 1.45):
            q = _linea(x - .045, x + .045, lambda y: eje(y) + g * 1.50)
            m.bloque(q, (0, -.055, TECHO - .66), (q.largo, .055, TECHO + .26), AZUL, "pintura")
        # Fluorescentes
        for x in np.arange(8.6, 146, 3.0):
            q = _linea(x, x + 2.5, lambda y: eje(y) + g * 3.55)
            m.bloque(q, (0, -.10, TECHO - .42), (q.largo, .10, TECHO - .36), (198, 200, 200), "pintura")
            m.bloque(q, (.03, -.05, TECHO - .45), (q.largo - .03, .05, TECHO - .42), (255, 249, 236), "luz")
        for x in np.arange(16, 146, 21.0):
            m.luz((*v.mundo(x, eje(x) + g * 3.55), TECHO - .5), .5, 8.0, 5600, 4000, 13)
        # Pilares rojos en doble T
        for x in np.arange(12, 146, 6.0):
            if 5 < x < 27 or 125 < x < 150 or not any(abs(x - y) < 1.7 for y in (118.5,)):
                q = _linea(x - .12, x + .12, lambda y: eje(y) + g * 5.70)
                for lado in (-.12, .10):
                    m.bloque(q, (0, lado, ANDEN), (q.largo, lado + .02, TECHO - .3), ROJO, "pintura")
                m.bloque(q, (q.largo / 2 - .01, -.10, ANDEN), (q.largo / 2 + .01, .10, TECHO - .3), ROJO, "pintura")
                m.bloque(q, (-.25, -.36, ANDEN), (q.largo + .25, .36, ANDEN + .008), (50, 38, 32), "hormigon")
    # La del centro, mas alta, y las ventanas corridas que deja a cada lado
    s = np.linspace(26, 126, 26)
    a, b = NORTE(s) + 5.95, SUR(s) - 5.95
    _prisma(m, s, a - .25, b + .25, LINTERNA - .06, LINTERNA, (112, 126, 142), "chapa")
    for x in np.arange(27, 126, 3.0):
        p = Plano(v.mundo(x, NORTE(x) + 5.95), v.mundo(x, SUR(x) - 5.95))
        m.bloque(p, (0, -.05, LINTERNA - .26), (p.largo, .05, LINTERNA - .06), ROJO, "pintura")
    for eje, g in ((SUR, -1), (NORTE, 1)):
        for x in np.arange(26, 126, 20.0):
            q = _linea(x, x + 20, lambda y: eje(y) + g * 5.97) if g > 0 else _linea(x + 20, x, lambda y: eje(y) + g * 5.97)
            m.cristalera(q, 0, q.largo, TECHO, LINTERNA - .06, 0, 14, grueso=.07, marco=(AZUL, "pintura"), cristal=CRISTAL, dos_caras=True)


def _cuartos(m: Obra, azar) -> None:
    """Las dos casetas de los extremos del anden, con la planta y la altura del modelo municipal."""
    for s0, s1, d0, d1, alto, pie in ((5.6, 26.0, lambda x: NORTE(x) + 5.95, lambda x: SUR(x) - 5.95, 669.35, ANDEN), (126.0, 157.0, lambda x: NORTE(x) + 5.9, lambda x: SUR(x) - 5.6, 670.05, CARRIL - .6)):
        esq = [v.mundo(s0, d0(s0)), v.mundo(s1, d0(s1)), v.mundo(s1, d1(s1)), v.mundo(s0, d1(s0))]
        for i in range(4):
            p = Plano(esq[i], esq[(i + 1) % 4])
            m.bloque(p, (0, 0, pie), (p.largo, .18, alto - .95), (142, 146, 148), "hormigon")
            m.bloque(p, (0, 0, alto - .22), (p.largo, .18, alto), AZUL, "pintura")
            n = max(1, int(p.largo / 1.5))
            m.cristalera(p, 0, p.largo, alto - .95, alto - .22, .04, n, marco=(AZUL, "pintura"), cristal=((40, 54, 66), "vidrio"))
            for k in np.arange(1.5, p.largo - 1, 6.0):
                if p.largo > 10:
                    m.bloque(p, (k, -.03, ANDEN), (k + .95, 0, ANDEN + 2.1), AZUL, "pintura")
                    m.bloque(p, (k + .78, -.07, ANDEN + 1.0), (k + .84, -.03, ANDEN + 1.12), (200, 200, 196), "acero")
        m.forjado(shapely.Polygon(esq).buffer(.25, join_style="mitre"), alto, alto + .16, (104, 112, 120), "chapa")


def _enseres(m: Obra, azar) -> None:
    """Refugios, bancos, carteles y maquinas del anden."""
    centro = lambda x: (NORTE(x) + SUR(x)) / 2
    for x in (38.0, 54.0, 110.0):                # refugios de cristal con marco azul
        p, q = Plano(v.mundo(x, centro(x) - .9), v.mundo(x + 4.6, centro(x + 4.6) - .9)), Plano(v.mundo(x + 4.6, centro(x + 4.6) + .9), v.mundo(x, centro(x) + .9))
        for r in (p, q):
            m.cristalera(r, 0, r.largo, ANDEN + .12, ANDEN + 2.25, 0, 3, 2, .07, marco=(AZUL, "pintura"), cristal=CRISTAL, dos_caras=True)
        r = Plano(p.p, q.q)
        m.cristalera(Plano(q.q, p.p), 0, 1.8, ANDEN + .12, ANDEN + 2.25, 0, 1, 2, .07, marco=(AZUL, "pintura"), cristal=CRISTAL, dos_caras=True)
        m.forjado(shapely.Polygon([p.p, p.q, q.p, q.q]).buffer(.12, join_style="mitre"), ANDEN + 2.25, ANDEN + 2.35, AZUL, "pintura")
        m.pone("banco_pasillo", (*v.mundo(x + 2.3, centro(x) + .35), ANDEN), p.mira(0, -1))
    for x in np.arange(33, 116, 13.0):
        for eje, g in ((SUR, -1), (NORTE, 1)):
            if not any(min(a, a + k * 10) - 1 < x < max(a, a + k * 10) + 1 for a, k in SUBIDAS) and not 113 < x < 123:
                p = _linea(x, x + 1.8, lambda y: eje(y) + g * 5.2)
                m.pone("banco_pasillo", (*p(.9, 0, 0)[:2], ANDEN), p.mira(0, g * -1))
    for x in (30.0, 48.0, 66.0, 106.0, 124.0):   # el nombre de la estacion, a los dos lados
        for eje, g in ((SUR, -1), (NORTE, 1)):
            p = _linea(x, x + 2.6, lambda y: eje(y) + g * 5.70)
            _cartel(m, p, 1.3, ANDEN + 1.15, 2.4, .95, "Aluche", -.05, dos=True)
            for k in (.12, 2.48):
                m.bloque(p, (k - .03, -.04, ANDEN), (k + .03, .04, ANDEN + 2.1), OSCURO, "pintura")
    for x in (45.0, 70.5, 107.0):                # papeleras y maquinas
        m.pone("papelera", (*v.mundo(x, centro(x) + 3.2), ANDEN), 0, familia="Mobiliario")
        m.pone("nevera", (*v.mundo(x + 1.2, centro(x) - .2), ANDEN), _linea(x, x + 1, centro).mira(0, -1))


def _vestibulo(m: Obra, azar) -> None:
    s0, s1 = v.VESTIBULO
    m.planta(v.vestibulo(), CALLE, (170, 166, 158), "terrazo")
    alto = BAJO - CALLE
    fn, fs = _linea(s0, s1, lambda x: NORTE(x) + .6), _linea(s1, s0, lambda x: SUR(x) - .6)
    puertas = {0: ((s1 - s0) * .20, "norte"), 1: ((s1 - s0) * .28, "sur")}
    for k, p in enumerate((fn, fs)):
        c = puertas[k][0]
        for a, b in ((0, c - 1.9), (c + 1.9, p.largo)):
            n = max(1, int(round((b - a) / 2.5)))
            m.bloque(p, (a, 0, CALLE - .3), (b, .12, CALLE + 1.0), AZUL, "pintura")
            m.cristalera(p, a, b, CALLE + 1.0, CALLE + 2.95, .02, n, 2, .09, .10, (AZUL, "pintura"), CRISTAL, True)
            for w in np.linspace(a, b, n + 1)[1:-1]:
                m.bloque(p, (w - .02, -.012, CALLE), (w + .02, 0, CALLE + 1.0), (20, 52, 110), "pintura")
        m.bloque(p, (0, 0, CALLE + 2.95), (p.largo, .14, BAJO), AZUL, "pintura")
        for w in (c - 1.9, c + 1.78):
            m.bloque(p, (w, -.02, CALLE), (w + .12, .16, CALLE + 2.95), (20, 52, 110), "pintura")
        for w, g in ((c - 1.75, 1), (c + 1.75, -1)):                     # hojas abiertas hacia dentro
            q = p.gira(w, .14)
            m.cristalera(q, 0, 1.15, CALLE + .05, CALLE + 2.4, -.02, 1, 2, .06, .04, ((196, 198, 200), "acero"), CRISTAL, True)
        m.bloque(p, (c - 1.8, .02, CALLE + 2.42), (c + 1.8, .10, CALLE + 2.95), NOCHE, "pintura")
        m.letras(p, "METRO", c, CALLE + 2.56, .24, .02, .02, CREMA, "luz")
        # el cartel grande, sobre la viga del tablero
        v2 = _linea(s0, s1, lambda x: NORTE(x) - 2.65) if k == 0 else _linea(s1, s0, lambda x: SUR(x) + 2.65)
        _cartel(m, v2, c, BAJO + .62, 4.4, .95, "Aluche", -.10, luce=True)
    for a, b in ((v.mundo(s0, SUR(s0) - .6), v.mundo(s0, NORTE(s0) + .6)), (v.mundo(s1, NORTE(s1) + .6), v.mundo(s1, SUR(s1) - .6))):
        p = Plano(a, b)
        m.bloque(p, (0, 0, CALLE - .3), (p.largo, .2, BAJO), (150, 156, 164), "hormigon")
        m.cara(p, .1, p.largo - .1, CALLE, CALLE + 2.4, .205, (204, 208, 206), "azulejo", True)
        m.bloque(p, (.1, .2, CALLE + 2.4), (p.largo - .1, .215, CALLE + 2.55), AZUL, "pintura")
    # Escaleras y, a su lado, la mecanica
    sube = ANDEN - CALLE
    for x, g in SUBIDAS:
        a, b = ANCHO
        p = Plano(v.mundo(x, b), v.mundo(x, a)) if g > 0 else Plano(v.mundo(x, a), v.mundo(x, b))     # su interior, hacia donde sube
        w = p.largo
        lados = ((.10, 2.45), (2.62, 3.72)) if g < 0 else ((w - 2.45, w - .10), (w - 3.72, w - 2.62))
        m.escalera(p, *lados[0], 0, CALLE, ANDEN, HUELLA, (196, 190, 180), "terrazo")
        for k in range(PELDANOS):                # canto antideslizante
            z = CALLE + (k + 1) * sube / PELDANOS
            m.bloque(p, (lados[0][0], k * HUELLA, z), (lados[0][1], k * HUELLA + .035, z + .004), (58, 56, 54), "pintura")
        m.escalera(p, lados[1][0] + .2, lados[1][1] - .2, 0, CALLE, ANDEN - .01, HUELLA, (74, 76, 80), "acero")
        fin = PELDANOS * HUELLA
        for e, color in ((lados[0][0] - .05, None), (lados[0][1] + .05, None), (lados[1][0] + .12, 1), (lados[1][1] - .12, 1)):
            for zc in (.92,) if color is None else (.95,):
                m.tubo([p(e, -.35, CALLE + zc), p(e, .1, CALLE + zc), p(e, fin, ANDEN + zc), p(e, fin + .35, ANDEN + zc)], .026 if color is None else .04, (200, 202, 204) if color is None else (22, 22, 24), "acero" if color is None else "plastico", 8)
            if color:                            # petos de la mecanica
                q = p.gira(e, 0)
                for r, dentro in ((q, 1), (q, -1)):
                    t = r([0, fin, fin, 0], [0, 0, 0, 0], [CALLE - .1, ANDEN - .1, ANDEN + .9, CALLE + .9])
                    m.cuadros([t if dentro > 0 else t[::-1]], [[(0, 0), (fin, 0), (fin, 1), (0, 1)]], (176, 182, 188), "acero")
            else:
                for d in np.linspace(.4, fin - .3, 6):
                    z = CALLE + d / fin * sube
                    m.tubo([p(e, d, z), p(e, d, z + .92)], .016, (200, 202, 204), "acero", 6)
    # Linea de tornos
    for p, d, c in ((fn, 4.3, puertas[0][0] + 5), (fs, 4.0, puertas[1][0] + 5)):
        torno = c + np.arange(5) * 1.28
        for a, b in ((.25, torno[0] - .16), (torno[-1] + .16, p.largo - .25)):
            m.cristalera(p, a, b, CALLE + .06, CALLE + 1.15, d - .02, max(1, int((b - a) / 1.8)), 1, .05, .04, ((190, 194, 198), "acero"), CRISTAL, True)
        for t in torno:
            m.bloque(p, (t - .13, d - .65, CALLE), (t + .13, d + .65, CALLE + .98), (188, 192, 196), "acero")
            m.bloque(p, (t - .12, d - .62, CALLE + .98), (t + .12, d + .62, CALLE + 1.02), (30, 32, 36), "plastico")
            m.bloque(p, (t - .07, d - .56, CALLE + 1.02), (t + .07, d - .40, CALLE + 1.03), (120, 226, 150), "luz")
        m.bloque(p, (torno[0] - .2, d - .06, CALLE + 2.45), (torno[-1] + .2, d + .06, CALLE + 2.85), NOCHE, "pintura")
        m.letras(p, "ENTRADA   LÍNEA 5", (torno[0] + torno[-1]) / 2, CALLE + 2.56, .18, d - .06, .015, CREMA)
        for t in (torno[0], torno[-1]):
            m.bloque(p, (t - .015, d - .015, CALLE + 2.85), (t + .015, d + .015, BAJO), OSCURO, "pintura")
        # maquinas de billetes y plano de la linea en la fachada de enfrente a los tornos
        for t in (c - 9.5, c - 8.4, c + 9.0):
            if 1 < t < p.largo - 1:
                m.bloque(p, (t - .4, d - .62, CALLE), (t + .4, d - .08, CALLE + 1.85), (40, 72, 128), "pintura")
                m.bloque(p, (t - .28, d - .64, CALLE + 1.05), (t + .28, d - .62, CALLE + 1.5), (170, 214, 236), "luz")
                m.bloque(p, (t - .28, d - .64, CALLE + .62), (t + .10, d - .62, CALLE + .92), (24, 26, 30), "plastico")
                m.letras(p, "BILLETES", t, CALLE + 1.62, .10, d - .62, .01, CREMA)
    # Plano de la linea, en el testero
    p = Plano(v.mundo(s1, SUR(s1) - .6), v.mundo(s1, NORTE(s1) + .6))
    c = p.largo / 2
    m.bloque(p, (c - 2.4, -.26, CALLE + .9), (c + 2.4, -.22, CALLE + 2.3), CREMA, "pintura")
    m.letras(p, "LÍNEA 5", c - 2.2, CALLE + 1.98, .17, -.26, .01, NOCHE, centro=False)
    m.bloque(p, (c - 2.1, -.275, CALLE + 1.44), (c + 2.1, -.26, CALLE + 1.52), (112, 170, 62), "pintura")
    for k in range(12):
        t = c - 2.1 + k * 4.2 / 11
        m.bloque(p, (t - .05, -.285, CALLE + 1.43), (t + .05, -.27, CALLE + 1.53), NOCHE if k != 7 else (200, 40, 40), "pintura")
    # Luz: regletas y pocos focos
    for x in np.arange(s0 + 2.5, s1 - 2, 4.0):
        for d in (float(NORTE(x)) + 2.8, float(SUR(x)) - 2.8):
            m.bloque(_linea(x - .75, x + .75, lambda y, d=d: d), (0, -.09, BAJO - .08), (1.5, .09, BAJO - .01), (255, 250, 240), "luz")
    for x in (70, 80, 89, 98, 108):
        m.luz((*v.mundo(x, NORTE(x) + 3.4), BAJO - .15), .6, 5.0, 6400, 4200, 12)
        m.luz((*v.mundo(x, SUR(x) - 3.4), BAJO - .15), .6, 5.0, 6400, 4200, 12)
    # Quien esta alli
    for x, d, g in ((90.2, -4.6, 200), (71.0, 6.4, 20), (104.0, 6.9, 120)):
        m.persona((*v.mundo(x, d), CALLE), float(g))
    for x, d, g in ((47.0, 3.2, 40), (60.5, -5.0, 250), (112.5, 4.4, 60), (34.0, -4.6, 230)):
        m.persona((*v.mundo(x, d), ANDEN + .01), float(g))


def _torre(m: Obra, suelo, azar) -> None:
    a, b, d0, d1 = 116.9, 120.1, -2.4, .9
    pie, alto = float(suelo(v.mundo(118.5, -.8))[0]) - .4, 683.3
    p = Plano(v.mundo(a, d0), v.mundo(b, d0))
    m.bloque(p, (.05, .05, pie), (b - a - .05, d1 - d0 - .05, alto - .02), (96, 90, 82), "hormigon")
    z = np.append(np.arange(pie, alto - .4, 1.22), alto)
    for z0, z1 in zip(z[:-1], z[1:]):
        t = np.clip((z0 - 671) / 4, 0, 1)
        color = (np.array((192, 187, 177)) * (1 - t) + np.array((158, 143, 126)) * t) * azar.uniform(.93, 1.05)
        m.bloque(p, (0, 0, z0 + .03), (b - a, d1 - d0, z1), color, "hormigon")
    esq = [v.mundo(a, d0), v.mundo(b, d0), v.mundo(b, d1), v.mundo(a, d1)]
    for i in range(4):
        q = Plano(esq[i], esq[(i + 1) % 4])
        c, r = q.largo / 2, 1.25
        for s0, s1, z0, z1 in ((c - r, c + r, 678.3, 678.45), (c - r, c + r, 680.65, 680.8), (c - r, c - r + .15, 678.3, 680.8), (c + r - .15, c + r, 678.3, 680.8)):
            m.bloque(q, (s0, -.10, z0), (s1, 0, z1), (54, 60, 70), "galvanizado")
        _emblema(m, q, c, 679.55, .84, -.10)


def _fuentes(m: Obra) -> None:
    """Vaso de los dos estanques y las esculturas de varillas."""
    for zona, cota in v.estanques():
        borde = shapely.difference(zona.buffer(.45), zona.buffer(-.05))
        m.forjado(borde, cota - .4, cota + .48, (188, 182, 170), "hormigon")
        s, d = v.local(*shapely.get_coordinates(shapely.centroid(zona))[0])
        g = 1 if d > 0 else -1
        base = lambda x, y, z: np.array([*v.mundo(s + x, d + y * g), cota + z])
        espina = lambda t: (1.5 * np.sin(np.pi * t * .8) - 2.2 * t * t + .6, 7.8 * t + .3)
        t = np.linspace(0, 1, 14)
        m.tubo([base(*(espina(k)[0], 0, espina(k)[1])) for k in t], np.linspace(.10, .02, 14), (196, 192, 180), "acero", 8)
        for k in np.linspace(.10, .985, 34):     # las varillas salen de la espina y se abren hacia fuera
            x, z = espina(k)
            largo = 4.3 * (1 - k) ** .42 * min(1, k * 3.2) + .25
            w = np.linspace(0, 1, 6)
            m.tubo([base(x - largo * q, .35 * largo * q * q, z + .34 * largo * q - .16 * largo * q * q) for q in w], np.linspace(.032, .014, 6), (208, 204, 192), "acero", 5)
        for k in range(10):                      # y el haz del pie
            x, z = espina(.10 + .03 * k)
            m.tubo([base(-.5 + .16 * k, 0, -.2), base(x * .6 - .1 + .05 * k, 0, z * .55), base(x, 0, z)], .024, (190, 170, 128), "acero", 5)


def _patio(m: Obra, suelo, azar) -> None:
    """La bajada a Cercanias: escalera en L, patio hundido y entrada bajo la losa. El vestibulo y los andenes estan en cercanias.py."""
    s0, d0, s1, d1 = v.PATIO
    alto, bajo = v.PLAZA, v.HONDO
    n = 13
    h, ps, pd = (alto - bajo) / n, (102.0 - s0) / (n - 1), (25.3 - d0) / (n - 1)
    for k in range(n - 1):
        x0, x1, y0, y1 = s0 + k * ps, s0 + (k + 1) * ps, d0 + k * pd, d0 + (k + 1) * pd
        ele = shapely.Polygon(v.mundo([x0, s1, s1, x1, x1, x0], [y0, y0, y1, y1, d1, d1]))
        m.forjado(ele, bajo - .2, alto - (k + 1) * h, (206, 200, 186), "hormigon", ((214, 208, 194), "hormigon"))
    x, y = s0 + (n - 1) * ps, d0 + (n - 1) * pd
    m.planta(v.rectangulo(x, y, 121.0, d1), bajo, (158, 154, 144), "terrazo")
    # Muros: el del fondo, los de la entrada y el canto de la losa
    piedra = ((186, 190, 192), "liso")
    for a, b, z1 in (((s0, d1), (121.0, d1), None), ((121.0, d1), (121.0, 35.8), v.LOSA - .35), ((121.0, 29.8), (121.0, 22.4), v.LOSA - .35), ((121.0, 22.4), (s1, 22.4), v.LOSA - .35)):
        p = Plano(v.mundo(*b), v.mundo(*a))
        if z1 is None:
            fuera = Plano(v.mundo(*a), v.mundo(s1, d1))
            m.bloque(fuera, (0, 0, bajo - .2), (fuera.largo, .3, alto + .55), (196, 192, 182), "hormigon")
            q = Plano(v.mundo(s1, d1), v.mundo(121.0, d1))
            m.bloque(q, (0, 0, bajo - .2), (q.largo, .3, v.LOSA - .3), *piedra)
            _hierro(m, fuera, .1, fuera.largo - .1, .15, alto + .55, .75, 2.4, (190, 194, 196), 2)
        else:
            m.bloque(p, (0, -.3, bajo - .2), (p.largo, 0, z1), *piedra)
    # costado de la escalera que da a la losa, entre la plaza y el patio
    p = Plano(v.mundo(s1, 22.4), v.mundo(s1, d0))
    m.bloque(p, (0, 0, bajo - .2), (p.largo, .3, v.LOSA + .1), (196, 192, 182), "hormigon")
    losa = v.rectangulo(s1 - .5, d0 + .0, 116.4, d1 + .3)
    m.forjado(losa, v.LOSA - .42, v.LOSA + .005, (188, 190, 190), "hormigon", ((150, 128, 110), "azulejo"))
    m.planta(v.rectangulo(116.4, 22.0, 121.3, d1 + .3), v.LOSA - .42, (188, 190, 190), "liso", True)
    canto = Plano(v.mundo(s1 - .5, d1 + .3), v.mundo(s1 - .5, d0))       # de cara al patio
    m.bloque(canto, (0, -.06, v.LOSA - .60), (canto.largo, .10, v.LOSA + .42), (182, 192, 200), "liso")
    _hierro(m, canto, .2, canto.largo - .2, .06, v.LOSA + .42, .72, 2.2, (190, 194, 196), 3)
    c = canto.largo * .42
    m.bloque(canto, (c - 2.6, -.14, v.LOSA - .42), (c + 2.6, -.06, v.LOSA + .34), CREMA, "pintura")
    m.letras(canto, "Aluche", c - .55, v.LOSA - .10, .30, -.14, .02, NOCHE)
    m.bloque(canto, (c - 2.6, -.15, v.LOSA - .42), (c + 2.6, -.14, v.LOSA - .24), NOCHE, "pintura")
    m.letras(canto, "Trenes de cercanías", c, v.LOSA - .385, .10, -.15, .008, CREMA)
    _emblema(m, canto, c + 1.7, v.LOSA + .04, .22, -.14)
    # Pilares redondos y cristalera del fondo, con las puertas abiertas
    for d in (25.6, 31.0):
        m.torno([(.21, bajo), (.21, v.LOSA - .42)], (150, 160, 170), "pintura", 16, v.mundo(s1 + .5, d))
    p = Plano(v.mundo(118.0, d1), v.mundo(118.0, 22.4))
    a, b, marco = 1.9, 5.5, ((60, 64, 70), "pintura")
    for q0, q1 in ((0, a), (b, p.largo)):
        m.cristalera(p, q0, q1, bajo, v.LOSA - .42, 0, max(1, round((q1 - q0) / 1.7)), 2, .08, marco=marco, cristal=CRISTAL, dos_caras=True)
    for w, g in ((a + .05, 1), (b - .05, -1)):   # hojas abiertas hacia dentro
        m.cristalera(p.gira(w, .08), 0, 1.25, bajo + .02, bajo + 2.12, -.02, 1, 2, .06, .04, ((196, 198, 200), "acero"), CRISTAL, True)
    m.bloque(p, (a, -.03, bajo + 2.15), (b, .07, v.LOSA - .42), NOCHE, "pintura")
    for q in (p, Plano(p.q, p.p)):
        m.letras(q, "CERCANÍAS" if q is p else "SALIDA", (a + b) / 2 if q is p else p.largo - (a + b) / 2, bajo + 2.25, .18, -.03 if q is p else -.07, .012, CREMA, "luz")
    for d in (25.5, 31.5):
        m.bloque(_linea(s1 + 1.0, s1 + 4.2, lambda y, d=d: d), (0, -.08, v.LOSA - .50), (3.2, .08, v.LOSA - .43), (255, 248, 236), "luz")
    m.luz((*v.mundo(s1 + 2.6, 28.5), v.LOSA - .6), 1.5, 5.0, 5200, 4000, 11)
    m.luz((*v.mundo(119.6, 32.6), v.LOSA - .5), .6, 3.0, 4200, 4200, 9)
    # Pasamanos de acero por la escalera
    for q0, q1 in (((s0 + .2, 28.5), (102.2, 28.5)), ((s0 + .2, 33.5), (102.2, 33.5)), ((105.5, d0 + .2), (105.5, 25.5)), ((110.0, d0 + .2), (110.0, 25.5))):
        a, b = v.mundo(*q0), v.mundo(*q1)
        t = (b - a) / np.linalg.norm(b - a)
        m.tubo([(*(a - t * .35), alto + .92), (*a, alto + .92), (*b, bajo + .92), (*(b + t * .35), bajo + .92)], .026, (204, 206, 208), "acero", 8)
        for k in np.linspace(0, 1, 5):
            z = alto + (bajo - alto) * k
            m.tubo([(*(a + (b - a) * k), z - .1), (*(a + (b - a) * k), z + .92)], .021, (204, 206, 208), "acero", 6)


def patio():
    """El hueco que hay que dejar en el terreno para la escalera hundida y la losa."""
    s0, d0, s1, d1 = v.PATIO
    return v.rectangulo(s0, d0, 116.3, d1)


def estacion(suelo) -> Obra:
    m, azar = Obra(), np.random.default_rng(5)
    _tablero(m, suelo, azar)
    _anden(m, azar)
    _marquesinas(m, azar)
    _cuartos(m, azar)
    _enseres(m, azar)
    _vestibulo(m, azar)
    # Todo lo de arriba toma la pendiente de la via; lo que apoya en la calle, no
    def inclina(q):
        q = np.array(q, float)
        s, _ = v.local(q[..., 0], q[..., 1])
        q[..., 2] += s * v.SUBE * np.clip((q[..., 2] - CALLE) / (BAJO - CALLE), 0, 1)
        return q
    m.trozos = [(inclina(x[0]), *x[1:]) for x in m.trozos]
    m.luces = [(*inclina(np.array(x[:3])), *x[3:]) for x in m.luces]
    m.muebles = [(*x[:2], *inclina(np.array(x[2:5])), *x[5:]) for x in m.muebles]
    m.gente = [(*inclina(np.array(x[:3])), *x[3:]) for x in m.gente]
    _torre(m, suelo, azar)
    _fuentes(m)
    _patio(m, suelo, azar)
    return m
