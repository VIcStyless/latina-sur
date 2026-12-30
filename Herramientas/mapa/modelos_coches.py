"""Los vehiculos del juego, dibujados por programa: utilitario, berlina, todocamino, furgoneta, taxi, patrulla y autobus. Ninguno copia un modelo real.

La carroceria es una piel lisa que pasa por secciones; lunas, faros, juntas de puertas y parrilla son parches pegados a esa piel, asi que
siguen sus curvas. Metros, frente a +x y origen en el suelo, en el centro. Cada uno sale entero, para los aparcados (coche_<cual>), y
sin ruedas, para los que se mueven (coche_<cual>_caja, con la rueda aparte y el origen de esta en su eje).
"""
from __future__ import annotations

import numpy as np
import shapely
from scipy.interpolate import PchipInterpolator

from formas import Cuerpo, unitario
from modelos import modelo

GOMA, NEGRO, LLANTA, CROMO = (24, 24, 25), (15, 15, 16), (158, 161, 165), (190, 193, 196)
LUNA, TINTE = (20, 25, 29), (200, 200, 200)
FARO, PILOTO, AMBAR, OPTICA = (238, 240, 244), (140, 14, 16), (214, 112, 20), (30, 33, 38)
PLACA = (228, 228, 224)


PUNTAS = np.array([.0015, .005, .011, .019, .03, .044, .062, .085, .115, .16, .21, .27])


class Piel:
    """Superficie de la carroceria. curvas: x -> valor de cada linea caracteristica, dadas por puntos (x medido desde el morro hacia atras)."""

    def __init__(self, largo, ancho, techo, cintura, bajo, planta, cabina, ejes, rueda, borde=.055):
        self.l, self.w, self.ejes, self.r = largo, ancho / 2, [largo / 2 - e for e in ejes], rueda
        f = lambda p: PchipInterpolator([largo / 2 - q[0] for q in p][::-1], [q[1] for q in p][::-1])
        self.zt, self.zs, self.zb0, self.pl, self.cab = f(techo), f(cintura), f(bajo), f(planta), f(cabina)
        self.borde = borde

    def zb(self, x):
        z = self.zb0(x)
        for e in self.ejes:
            r = self.r + self.borde
            z = np.maximum(z, np.where(np.abs(x - e) < r, np.sqrt(np.clip(r * r - (x - e) ** 2, 0, None)) + self.r * .98, 0))
        return z

    def anillo(self, x):
        """Media seccion en cada x: n x K x 2 (y, z), de abajo al centro del techo."""
        x = np.clip(np.atleast_1d(np.asarray(x, float)), -self.l / 2, self.l / 2)
        w, zb, zs, zt, wr = self.w * self.pl(x), self.zb(x), self.zs(x), self.zt(x), self.w * self.cab(x)
        zs = np.minimum(zs, zt - .012)
        zb = np.minimum(zb, zs - .10)
        a = zs - zb
        h = zt - zs
        g = np.clip(h / .30, 0, 1)                # cuanto hay de cabina en esta seccion
        base = w * (.955 - .035 * g)
        c = [(0 * x, zb), (w * .86, zb), (w * .965, zb + a * .06), (w * .992, zb + a * .24), (w, zb + a * .52), (w * .994, zb + a * .74), (w * .984, zb + a * .88), (w * .966, zb + a * .965),
             (base, zs), (base + (wr - base) * .30 * g, zs + h * .30), (base + (wr - base) * .62 * g, zs + h * .60), (np.where(g > .4, wr, base * .86), zs + h * .86), (np.where(g > .4, wr * .93, base * .70), zs + h * .962), (np.where(g > .4, wr * .70, base * .45), zt - .002), (0 * x, zt + .012 * (1 + g))]
        c = np.stack([np.stack(q, 1) for q in c], 1)
        # Se redondea con una curva que pasa por esos puntos
        n = c.shape[1]
        p = np.concatenate([2 * c[:, :1] - c[:, 1:2], c, 2 * c[:, -1:] - c[:, -2:-1]], 1)
        fuera = []
        for k in range(n - 1):
            p0, p1, p2, p3 = p[:, k], p[:, k + 1], p[:, k + 2], p[:, k + 3]
            m = 1 if k == 0 else 3
            tn = .5 if 0 < k else 0.0
            for i in range(m):
                t = i / m
                m1, m2 = (p2 - p0) * tn, (p3 - p1) * tn
                fuera.append((2 * t ** 3 - 3 * t ** 2 + 1) * p1 + (t ** 3 - 2 * t ** 2 + t) * m1 + (-2 * t ** 3 + 3 * t ** 2) * p2 + (t ** 3 - t ** 2) * m2)
        fuera.append(c[:, -1])
        return np.stack(fuera, 1)

    def lado(self, x, z):
        a = self.anillo(x)
        k = int(np.argmax(a[:, :, 0].mean(0))) + 1
        z_ = np.maximum.accumulate(a[:, :, 1] + np.arange(a.shape[1]) * 1e-7, 1)
        return np.array([np.interp(q, z_[i, 1:], a[i, 1:, 0]) for i, q in enumerate(np.atleast_1d(z))])

    def encima(self, x, y):
        a = self.anillo(x)[:, ::-1]
        y_ = np.maximum.accumulate(a[:, :-4, 0] + np.arange(a.shape[1] - 4) * 1e-7, 1)
        return np.array([np.interp(abs(q), y_[i], a[i, :-4, 1]) for i, q in enumerate(np.atleast_1d(y))])

    def punta(self, y, z, s):
        """x de la piel vista de frente (s = 1) o por detras (s = -1)."""
        xs = (self.l / 2 - .75 * np.linspace(1, 0, 90) ** 2.4) * s
        a = self.anillo(xs)
        z_ = np.maximum.accumulate(a[:, :, 1] + np.arange(a.shape[1]) * 1e-7, 1)
        fuera = np.empty(len(y))
        for i, (q, h) in enumerate(zip(np.abs(y), z)):
            ys = np.array([np.interp(h, z_[k, 1:], a[k, 1:, 0], right=0) for k in range(len(xs))])
            bien = np.flatnonzero(ys >= q)
            fuera[i] = xs[bien[-1]] if len(bien) else xs[0]
            if len(bien) and bien[-1] + 1 < len(xs):
                k = bien[-1]
                t = (ys[k] - q) / max(ys[k] - ys[k + 1], 1e-6)
                fuera[i] = xs[k] + (xs[k + 1] - xs[k]) * np.clip(t, 0, 1)
        return fuera


def pega(m: Cuerpo, pol, sitio, color, material: str, alza=.004, paso=.09, espejo=True):
    """Pega un poligono plano a la piel. sitio: (u, v) -> puntos de la piel; se parte en cuadros para que siga la curva."""
    pol = shapely.make_valid(pol)
    if pol.is_empty:
        return
    u0, v0, u1, v1 = pol.bounds
    us, vs = np.arange(np.floor(u0 / paso), np.ceil(u1 / paso) + 1) * paso, np.arange(np.floor(v0 / paso), np.ceil(v1 / paso) + 1) * paso
    uu, vv = [q.ravel() for q in np.meshgrid(us[:-1], vs[:-1], indexing="ij")]
    r = shapely.intersection(shapely.box(uu, vv, uu + paso, vv + paso), pol)
    r = shapely.get_parts(r)
    r = r[(shapely.get_type_id(r) == 3) & (shapely.area(r) > 1e-7)]
    r = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.orient_polygons(r)))
    r = shapely.orient_polygons(r[shapely.area(r) > 1e-8])
    if not len(r):
        return
    q = shapely.get_coordinates(r).reshape(-1, 4, 2)[:, :3]
    f = q.reshape(-1, 2)
    e = .006
    p, pu, pv = sitio(f[:, 0], f[:, 1]), sitio(f[:, 0] + e, f[:, 1]) - sitio(f[:, 0] - e, f[:, 1]), sitio(f[:, 0], f[:, 1] + e) - sitio(f[:, 0], f[:, 1] - e)
    n = unitario(np.cross(pu, pv))
    centro = np.array([0, 0, .7])
    hacia = np.sign(((p - centro) * n).sum(1))
    hacia = np.where(np.median(hacia) < 0, -1.0, 1.0)
    n = n * hacia
    p = p + n * alza
    for lado in ((1, -1) if espejo else (1,)):
        a, b = p * (1, lado, 1), n * (1, lado, 1)
        t = a.reshape(-1, 3, 3)
        c = np.arange(len(a)).reshape(-1, 3)
        cara = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        mal = (cara * b.reshape(-1, 3, 3).mean(1)).sum(1) < 0
        c[mal] = c[mal][:, ::-1]
        m.mete(a, b, f, color, c, material)


def huevo(m: Cuerpo, centro, radios, color, material: str, e=.6, n=14):
    """Cuerpo redondeado: esfera estirada con las caras algo planas."""
    a, b = np.meshgrid(np.linspace(-np.pi / 2, np.pi / 2, n), np.linspace(-np.pi, np.pi, 2 * n), indexing="ij")
    s = lambda t: np.sign(np.sin(t)) * np.abs(np.sin(t)) ** e
    k = lambda t: np.sign(np.cos(t)) * np.abs(np.cos(t)) ** e
    p = np.stack([k(a) * k(b), k(a) * s(b), s(a)], -1)
    nor = unitario(np.sign(p) * np.abs(p) ** (2 / e - 1) / np.array(radios))
    v = p * radios + centro
    i, j = np.meshgrid(np.arange(n - 1), np.arange(2 * n - 1), indexing="ij")
    q = (i * 2 * n + j).ravel()[:, None]
    m.mete(v.reshape(-1, 3), nor.reshape(-1, 3), np.zeros((v.size // 3, 2)), color, np.concatenate([q + (0, 1, 2 * n + 1), q + (0, 2 * n + 1, 2 * n)]), material)


def rueda(m: Cuerpo, r: float, ancho: float, llanta=.66, radios=5, centro=(0.0, 0.0, 0.0), fuera=1, color=LLANTA):
    """Neumatico con flancos redondos, llanta de radios y disco de freno. El eje va en y; 'fuera' es el lado que se ve."""
    x0, y0, z0 = centro
    h = ancho / 2
    perfil = np.array([(r * llanta, -h * .86), (r * .80, -h), (r * .93, -h * .94), (r * .985, -h * .72), (r, -h * .4), (r, h * .4), (r * .985, h * .72), (r * .93, h * .94), (r * .80, h), (r * llanta, h * .86)])
    n = 30
    a = np.linspace(0, 2 * np.pi, n + 1)

    def gira(perf, col, mat, vuelta=False):
        t = np.gradient(perf, axis=0)
        nr = unitario(np.stack([t[:, 1], -t[:, 0]], 1))
        v = np.stack([x0 + perf[:, None, 0] * np.cos(a), np.broadcast_to(y0 + perf[:, None, 1], (len(perf), n + 1)), z0 + perf[:, None, 0] * np.sin(a)], -1)
        nn = np.stack([nr[:, None, 0] * np.cos(a), np.broadcast_to(nr[:, None, 1], (len(perf), n + 1)), nr[:, None, 0] * np.sin(a)], -1)
        i, j = np.meshgrid(np.arange(len(perf) - 1), np.arange(n), indexing="ij")
        q = (i * (n + 1) + j).ravel()[:, None]
        c = np.concatenate([q + (0, n + 2, 1), q + (0, n + 1, n + 2)])
        tri = v.reshape(-1, 3)[c]
        mal = (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) * nn.reshape(-1, 3)[c].mean(1)).sum(1) < 0
        c[mal] = c[mal][:, ::-1]
        if vuelta:
            nn, c = -nn, c[:, ::-1]
        m.mete(v.reshape(-1, 3), nn.reshape(-1, 3), np.zeros((v.size // 3, 2)), col, c, mat)

    gira(perfil, GOMA, "plastico")
    R = r * llanta
    s = fuera
    gira(np.array([(R, -s * h * .8), (R * .97, -s * h * .2), (R * .97, s * h * .62), (R * 1.03, s * h * .88)]), color, "galvanizado", True)
    gira(np.array([(R * 1.03, s * h * .90), (R * .955, s * h * .84)]), color, "galvanizado")
    disco = lambda q, y, col, mat, lados=26: m.tubo([(x0, y0 + min(y, y - s * .012), z0), (x0, y0 + max(y, y - s * .012), z0)], q, col, mat, lados, True)
    disco(R * .97, -s * h * .15, NEGRO, "plastico")
    disco(R * .62, s * h * .12, (120, 122, 125), "galvanizado")
    disco(R * .23, s * h * .74, color, "galvanizado", 16)
    disco(R * .11, s * h * .80, NEGRO, "plastico", 12)
    for k in range(radios):                       # cada radio, una barra que se ensancha hacia fuera
        g = 2 * np.pi * k / radios + .31
        rad, tan = np.array([np.cos(g), 0, np.sin(g)]), np.array([-np.sin(g), 0, np.cos(g)])
        ej = np.array([0, 1.0, 0])
        c = np.array([x0, y0, z0])
        an = (.17 if radios <= 6 else .10) * R
        q = []
        for u, wd, y in ((R * .16, an * 1.15, s * h * .72), (R * .97, an * .82, s * h * .80)):
            q.append([c + rad * u + tan * wd / 2 * i + ej * (y + j) for i, j in ((-1, 0), (1, 0), (1, -s * .03), (-1, -s * .03))])
        q = np.array(q)
        caras = [[q[0, i], q[0, (i + 1) % 4], q[1, (i + 1) % 4], q[1, i]] for i in range(4)]
        for f in caras:
            f = np.array(f)
            nf = np.cross(f[2] - f[0], f[3] - f[1])
            if nf @ (f.mean(0) - q.reshape(-1, 3).mean(0)) < 0:
                f = f[::-1]
            m.cuadros([f], np.zeros((1, 4, 2)), color, "galvanizado")


def carroceria(m: Cuerpo, p: Piel, color=TINTE, material="coche", bajos=.12):
    """La piel entera, sin parches."""
    L = p.l / 2
    x = np.unique(np.round(np.concatenate([np.linspace(-L, L, 120), *(e + (p.r + p.borde) * np.cos(np.linspace(0, np.pi, 25)) for e in p.ejes), L - PUNTAS, -L + PUNTAS]), 4))
    a = p.anillo(x)
    n, k = a.shape[:2]
    v = np.concatenate([np.repeat(x[:, None], k, 1)[..., None], a], 2)
    du, dv = np.gradient(v, axis=0), np.gradient(v, axis=1)
    nor = unitario(np.cross(du, dv))
    nor = np.where((nor * np.stack([0 * v[..., 0], np.maximum(v[..., 1], .02), v[..., 2] - .55], -1)).sum(-1, keepdims=True) < 0, -nor, nor)
    nor[:, 0], nor[:, -1] = (0, 0, -1), unitario(nor[:, -1] * (1, 0, 1))
    i, j = np.meshgrid(np.arange(n - 1), np.arange(k - 1), indexing="ij")
    q = (i * k + j).ravel()[:, None]
    c = np.concatenate([q + (0, k, k + 1), q + (0, k + 1, 1)])
    bajo = np.tile((j < 1).ravel(), 2)
    negro = np.tile((j < 4).ravel(), 2) & ~bajo if bajos else np.zeros(len(c), bool)
    for lado in (1, -1):
        w, nn = v.reshape(-1, 3) * (1, lado, 1), nor.reshape(-1, 3) * (1, lado, 1)
        t = w[c]
        cara = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        d = c.copy()
        mal = (cara * nn[c].mean(1)).sum(1) < 0
        d[mal] = d[mal][:, ::-1]
        for cual, col, mat in ((bajo | negro, NEGRO, "plastico"), (~bajo & ~negro, color, material)):
            m.mete(w, nn, np.zeros((len(w), 2)), col, d[cual], mat)


def raya(puntos, grueso=.0045):
    return shapely.LineString(puntos).buffer(grueso, cap_style="flat")


def redondo(puntos, r=.03):
    g = shapely.Polygon(puntos)
    return g.buffer(-r).buffer(r * 1.0).intersection(g.buffer(1e-4)) if g.buffer(-r).area > 0 else g


def optica(p: Piel, f):
    """Lo que lleva dentro el faro de contorno f: la tira de luz de dia, los aros y los dos focos."""
    dentro = f.buffer(-.013)
    centros = [shapely.Point(p.w * u, f.centroid.y + z) for u, z in ((.62, .006), (.76, .016))]
    corta = lambda r: shapely.union_all([q.buffer(r) for q in centros]).intersection(dentro)
    return dentro.difference(shapely.transform(dentro, lambda q: q + [0, .011])), corta(.037).difference(corta(.029)), corta(.028)


def enciende(m: Cuerpo, p: Piel, cual: str):
    """Solo el cristal encendido de los faros o de los pilotos, con su forma y pegado por fuera: el juego lo ensena de noche."""
    delante = lambda u, v: np.stack([p.punta(u, v, 1), u, v], 1)
    detras = lambda u, v: np.stack([p.punta(u, v, -1), u, v], 1)
    if cual == "faro":
        tira, _, focos = optica(p, p.luces["faro"])
        pega(m, tira.union(focos), delante, (225, 236, 255), "luz", .015, .05)
    else:
        g = p.luces["piloto"]
        pega(m, g.buffer(-.012).difference(g.buffer(-.034)).union(g.buffer(-.012).intersection(shapely.box(0, g.centroid.y - .012, 9, g.centroid.y + .012))), detras, (255, 18, 14), "vidrio_claro", .012, .05)


def viste(m: Cuerpo, p: Piel, luna, techo, luneta, puertas, faro, piloto, rejilla, cinta=.035, traseras=True, tirador=True, ancho_luna=.87, pinta=TINTE, cromo=False, rieles=False, ciega=None, barniz="coche"):
    """Lunas, juntas, faros, parrilla, espejos y matriculas (en blanco). Las x, medidas desde el morro hacia atras."""
    L = p.l / 2
    X = lambda q: L - q
    lado = lambda u, v: np.stack([u, p.lado(u, v), v], 1)
    arriba = lambda u, v: np.stack([u, v, p.encima(u, v)], 1)
    delante = lambda u, v: np.stack([p.punta(u, v, 1), u, v], 1)
    detras = lambda u, v: np.stack([p.punta(u, v, -1), u, v], 1)
    # Parabrisas y luneta
    for (a, b), curva in ((luna, .10), (luneta, -.07)):
        if a is None:
            continue
        ya, yb = p.w * p.pl(X(a)) * .955 * ancho_luna, p.w * p.cab(X(b)) * .875
        t = np.linspace(-1, 1, 15)
        g = shapely.Polygon(np.concatenate([np.column_stack([X(a) - curva * (t ** 2 - 1) * .0 - curva * t ** 2, t * ya]), np.column_stack([X(b) - curva * .35 * t[::-1] ** 2, t[::-1] * yb])]))
        pega(m, g.buffer(.022, join_style="round"), arriba, NEGRO, "plastico", .004, .06, False)
        pega(m, g.buffer(-.012).buffer(.012), arriba, LUNA, "vidrio", .009, .06, False)
    # Ventanillas: una por puerta, entre la cintura y el techo
    xs = [X(q) for q in puertas]
    def alto(x):
        return p.zt(x) - .105
    d = np.linspace(X(luna[0]) - .30, X(techo[1]) , 40)
    marco = [(X(luna[0]) - .30, p.zs(X(luna[0]) - .30) + cinta)] + [(x, alto(x)) for x in np.linspace(X(techo[0]) - .10, X(techo[1]) + .06, 24)] + [(X(techo[1]) - .10 if traseras else X(techo[1]), p.zs(X(techo[1])) + cinta)]
    base = [(x, p.zs(x) + cinta) for x in np.linspace(marco[-1][0], marco[0][0], 24)[1:-1]]
    ventana = shapely.Polygon(marco + base).buffer(0)
    pega(m, ventana.buffer(.016), lado, NEGRO if not cromo else NEGRO, "plastico", .002)
    cortes = shapely.union_all([shapely.LineString([(x + .012, 0), (x - .035, 3)]).buffer(.028) for x in xs[1:-1]])
    for g in shapely.get_parts(ventana.difference(cortes)):
        if ciega is not None and g.centroid.x < X(ciega):
            pega(m, g.buffer(.012), lado, pinta, barniz, .006)
            continue
        pega(m, g.buffer(-.022).buffer(.016), lado, LUNA, "vidrio", .005)
    # Juntas de puertas, capo y maletero
    for x in xs:
        zb = float(p.zb(np.array([x]))[0]) + .12
        pega(m, raya([(x, zb), (x, p.zs(x) - .06), (x - .008, p.zs(x) + cinta - .01)]), lado, NEGRO, "plastico", .0015, .05)
    pega(m, raya([(xs[0], float(p.zb(np.array([xs[0]]))[0]) + .12), (xs[-1], float(p.zb0(xs[-1])) + .12)]).intersection(shapely.box(xs[-1], 0, xs[0], 3)), lado, NEGRO, "plastico", .0015, .06)
    cap = np.linspace(0, 1, 20)
    pega(m, raya([(X(.16) - .05 * (1 - np.sin(np.pi * .5 * t)), y) for t, y in zip(np.abs(np.linspace(-1, 1, 24))[::-1], np.linspace(-1, 1, 24) * p.w * .74)]), arriba, NEGRO, "plastico", .0015, .06, False)
    pega(m, raya([(X(.20), p.w * .755), (X(luna[0]) + .07, p.w * p.pl(X(luna[0])) * .84)]), arriba, NEGRO, "plastico", .0015, .06)
    if tirador:
        for x in xs[1:]:
            z = float(p.zs(x)) - .115
            g = shapely.box(x + .035, z - .013, x + .195, z + .013)
            pega(m, g.buffer(.010), lado, NEGRO, "plastico", .001, .05)
            y = float(p.lado(np.array([x + .11]), np.array([z]))[0])
            for s in (1, -1):
                m.caja((x + .04, s * (y + .012), z - .011), (x + .19, s * (y + .030), z + .011), CROMO if cromo else pinta, "galvanizado" if cromo else barniz)
    # Faros, pilotos y parrilla
    f = redondo([(p.w * u, z) for u, z in faro], .012)
    pega(m, f.buffer(.010), delante, NEGRO, "plastico", .003, .05)
    # Optica oscura con dos focos de aro cromado y, por debajo, la tira de luz de dia
    pega(m, f.buffer(-.006), delante, OPTICA, "vidrio", .007, .05)
    tira, aros, focos = optica(p, f)
    pega(m, tira, delante, FARO, "vidrio_claro", .010, .05)
    pega(m, aros, delante, CROMO, "galvanizado", .010, .05)
    pega(m, focos, delante, FARO, "vidrio_claro", .012, .05)
    g = redondo([(p.w * u, z) for u, z in piloto], .012)
    pega(m, g.buffer(.008), detras, NEGRO, "plastico", .003, .05)
    pega(m, g, detras, PILOTO, "vidrio_claro", .007, .05)
    u0, v0, u1, v1 = g.bounds
    pega(m, g.intersection(shapely.box(u0, v0 + (v1 - v0) * .30, u1, v0 + (v1 - v0) * .46)), detras, FARO, "vidrio_claro", .009, .05)
    p.luces = dict(faro=f, piloto=g)
    for q, col, mat in rejilla:                  # en trozos pequenos: con grandes, la chapa curva asomaba por el centro de la parrilla
        pega(m, redondo([(p.w * u, z) for u, z in q], .015), delante, col, mat, .010, .03, False)
    zb = float(p.zb0(-L))
    pega(m, shapely.box(-p.w * .74, zb + .03, p.w * .74, zb + .15), detras, NEGRO, "plastico", .004, .06, False)
    m.tubo([(-L + .30, p.w * .52, zb + .01), (-L + .03, p.w * .52, zb + .01)], .027, CROMO, "galvanizado", 12, True)
    # Matriculas sin numero
    for sitio, z in ((delante, .40), (detras, float(p.zs(-L + .1)) - .30 if traseras else .52)):
        pega(m, shapely.box(-.265, z - .058, .265, z + .058), sitio, NEGRO, "plastico", .015, .08, False)
        pega(m, shapely.box(-.255, z - .050, .255, z + .050), sitio, PLACA, "plastico", .019, .08, False)
    # Espejos
    xe = X(luna[0]) - .22
    ye = float(p.lado(np.array([xe]), np.array([p.zs(xe) + .03]))[0])
    for s in (1, -1):
        c = (xe + .01, s * (ye + .125), float(p.zs(xe)) + .085)
        huevo(m, c, (.075, .098, .068), pinta, barniz, .72, 10)
        m.caja((xe - .068, s * (ye + .045), c[2] - .048), (xe - .058, s * (ye + .205), c[2] + .048), LUNA, "vidrio")
        m.tubo([(xe + .02, s * (ye - .02), c[2] - .06), (xe + .01, s * (ye + .08), c[2] - .035)], [.026, .022], NEGRO, "plastico", 8)
    # Limpiaparabrisas y antena
    if luna[0] is not None:
        for y0, y1 in ((-.10, -.66), (.36, -.12)):
            t = np.linspace(0, 1, 7)
            xx, yy = X(luna[0] + .015 + .13 * t), (y0 + (y1 - y0) * t) * p.w / .9
            m.tubo(np.column_stack([xx, yy, p.encima(xx, yy) + .016]), .007, NEGRO, "plastico", 5)
    xa = X(techo[1]) + .12
    za = float(p.zt(xa))
    m.cuadros([[(xa + .07, .012 * s, za), (xa - .06, .016 * s, za), (xa - .06, 0, za + .065), (xa - .045, 0, za + .065)][::s] for s in (1, -1)], np.zeros((2, 4, 2)), pinta, barniz)
    if rieles:
        xr = np.linspace(X(techo[0]) - .12, X(techo[1]) + .10, 12)
        yr = p.w * p.cab(xr) * .86
        for s in (1, -1):
            m.tubo(np.column_stack([xr, s * yr, p.encima(xr, yr) + .032 * np.sin(np.linspace(0, np.pi, 12)) ** .25]), .014, NEGRO, "plastico", 7)


def ruedas(m: Cuerpo, p: Piel, ancho, **k):
    for e in p.ejes:
        for s in (1, -1):
            rueda(m, p.r, ancho, centro=(e, s * (p.w * float(p.pl(e)) - ancho / 2 - .012), p.r), fuera=s, **k)


FICHAS = {}


def ficha(nombre):
    def pone(f):
        FICHAS[nombre] = f
        return f
    return pone


@ficha("utilitario")
def utilitario(m, pinta=TINTE):
    p = Piel(4.02, 1.78, [(0, .66), (.06, .73), (.35, .84), (1.02, .955), (1.35, 1.17), (1.72, 1.40), (2.25, 1.475), (2.9, 1.455), (3.40, 1.36), (3.74, 1.10), (3.92, .97), (4.02, .86)],
             [(0, .60), (.3, .76), (1.0, .895), (2.2, .935), (3.4, .975), (3.85, .95), (4.02, .82)], [(0, .27), (.25, .20), (2, .19), (3.7, .23), (4.02, .33)],
             [(0, 0), (0.006, 0.3), (0.018, 0.5), (0.04, 0.66), (0.075, 0.79), (0.13, 0.885), (0.22, 0.94), (0.5, 0.965), (1.2, 0.995), (2.4, 1), (3.3, 0.985), (3.76, 0.955), (3.87, 0.915), (3.94, 0.84), (3.98, 0.73), (4.004, 0.56), (4.015, 0.34), (4.02, 0)], [(0, .6), (1.0, .80), (1.7, .735), (2.6, .725), (3.4, .69), (4.02, .62)], (.80, 3.36), .315)
    carroceria(m, p, pinta)
    viste(m, p, (1.04, 1.72), (1.74, 3.42), (3.80, 3.42), (1.22, 2.18, 3.08), [(.46, .60), (.88, .64), (.925, .73), (.89, .765), (.52, .70)], [(.62, .74), (.93, .72), (.95, .90), (.88, .985), (.76, .97), (.70, .84)],
          [([(-.62, .30), (.62, .30), (.54, .50), (-.54, .50)], NEGRO, "plastico"), ([(-.40, .625), (.40, .625), (.42, .665), (-.42, .665)], NEGRO, "plastico")], pinta=pinta)
    return p, .20, dict(radios=5)


@ficha("berlina")
def berlina(m, pinta=TINTE, barniz="coche"):
    p = Piel(4.62, 1.84, [(0, .64), (.06, .72), (.4, .83), (1.22, .945), (1.62, 1.16), (2.06, 1.375), (2.6, 1.445), (3.1, 1.425), (3.55, 1.31), (4.0, 1.095), (4.35, 1.045), (4.56, .99), (4.62, .90)],
             [(0, .59), (.3, .75), (1.2, .885), (2.5, .925), (3.6, .965), (4.4, .965), (4.62, .84)], [(0, .26), (.25, .19), (2.3, .175), (4.3, .22), (4.62, .33)],
             [(0, 0), (0.006, 0.3), (0.018, 0.5), (0.04, 0.66), (0.075, 0.79), (0.13, 0.885), (0.22, 0.94), (0.5, 0.97), (1.3, 0.995), (2.6, 1), (3.8, 0.985), (4.36, 0.955), (4.47, 0.915), (4.54, 0.84), (4.58, 0.73), (4.604, 0.56), (4.615, 0.34), (4.62, 0)], [(0, .6), (1.2, .80), (2.0, .715), (3.0, .70), (3.6, .69), (4.2, .74), (4.62, .66)], (.88, 3.66), .325)
    carroceria(m, p, pinta, barniz)
    viste(m, p, (1.24, 2.02), (2.06, 3.42), (4.04, 3.42), (1.42, 2.46, 3.38), [(.44, .60), (.88, .635), (.925, .71), (.89, .735), (.50, .675)], [(.44, .76), (.93, .74), (.95, .90), (.86, .925), (.46, .85)],
          [([(-.60, .28), (.60, .28), (.52, .47), (-.52, .47)], NEGRO, "plastico"), ([(-.38, .565), (.38, .565), (.40, .675), (-.40, .675)], NEGRO, "plastico")], pinta=pinta, cromo=True, barniz=barniz)
    return p, .215, dict(radios=10)


@ficha("todocamino")
def todocamino(m, pinta=TINTE):
    p = Piel(4.46, 1.87, [(0, .78), (.06, .87), (.35, .98), (1.12, 1.075), (1.45, 1.30), (1.82, 1.545), (2.4, 1.635), (3.2, 1.615), (3.8, 1.51), (4.12, 1.24), (4.36, 1.09), (4.46, .94)],
             [(0, .70), (.3, .87), (1.1, 1.0), (2.4, 1.04), (3.8, 1.085), (4.3, 1.06), (4.46, .90)], [(0, .34), (.25, .27), (2.3, .25), (4.2, .30), (4.46, .42)],
             [(0, 0), (0.006, 0.3), (0.018, 0.5), (0.04, 0.66), (0.075, 0.79), (0.13, 0.885), (0.22, 0.94), (0.5, 0.97), (1.2, 0.995), (2.5, 1), (3.7, 0.985), (4.2, 0.955), (4.31, 0.915), (4.38, 0.84), (4.42, 0.73), (4.444, 0.56), (4.455, 0.34), (4.46, 0)], [(0, .6), (1.1, .82), (1.8, .75), (2.8, .74), (3.8, .70), (4.46, .64)], (.88, 3.60), .355, .07)
    carroceria(m, p, pinta)
    viste(m, p, (1.14, 1.80), (1.84, 3.82), (4.18, 3.84), (1.34, 2.34, 3.30), [(.50, .74), (.89, .77), (.925, .845), (.52, .81)], [(.58, .86), (.94, .84), (.96, 1.02), (.60, .99)],
          [([(-.62, .38), (.62, .38), (.56, .58), (-.56, .58)], NEGRO, "plastico"), ([(-.42, .69), (.42, .69), (.44, .83), (-.44, .83)], NEGRO, "plastico"), ([(-.50, .355), (.50, .355), (.50, .385), (-.50, .385)], CROMO, "galvanizado")], pinta=pinta, rieles=True)
    return p, .23, dict(radios=5)


@ficha("furgoneta")
def furgoneta(m, pinta=TINTE):
    p = Piel(4.72, 1.92, [(0, .80), (.05, .90), (.35, 1.0), (.92, 1.10), (1.22, 1.40), (1.62, 1.77), (2.1, 1.885), (3.4, 1.90), (4.45, 1.875), (4.64, 1.80), (4.72, 1.70)],
             [(0, .70), (.3, .90), (.95, 1.03), (2.4, 1.07), (4.5, 1.08), (4.72, 1.05)], [(0, .30), (.25, .22), (2.3, .20), (4.4, .24), (4.72, .34)],
             [(0, 0), (0.006, 0.3), (0.018, 0.5), (0.04, 0.66), (0.075, 0.79), (0.13, 0.885), (0.22, 0.94), (0.5, 0.975), (1.2, 0.995), (2.5, 1), (4.46, 0.955), (4.57, 0.915), (4.64, 0.84), (4.68, 0.73), (4.704, 0.56), (4.715, 0.34), (4.72, 0)], [(0, .62), (.95, .86), (1.6, .82), (2.8, .84), (4.5, .85), (4.72, .84)], (.86, 3.82), .325)
    carroceria(m, p, pinta)
    viste(m, p, (.94, 1.60), (1.66, 4.40), (None, None), (1.16, 2.20, 3.30), [(.54, .72), (.89, .75), (.925, .90), (.86, .935), (.56, .82)], [(.80, .78), (.955, .78), (.955, 1.22), (.84, 1.22)],
          [([(-.60, .34), (.60, .34), (.54, .52), (-.54, .52)], NEGRO, "plastico"), ([(-.44, .64), (.44, .64), (.46, .78), (-.46, .78)], NEGRO, "plastico")], traseras=False, pinta=pinta, ciega=2.2)
    L = p.l / 2                                   # puertas de carga con sus dos lunas
    detras = lambda u, v: np.stack([p.punta(u, v, -1), u, v], 1)
    pega(m, redondo([(.05, 1.16), (p.w * .80, 1.16), (p.w * .78, 1.62), (.05, 1.62)], .04), detras, LUNA, "vidrio", .006, .1)
    pega(m, raya([(0, .45), (0, 1.80)], .005), detras, NEGRO, "plastico", .003, .1, False)
    return p, .215, dict(radios=8, llanta=.62)


@ficha("taxi")
def taxi(m, pinta=None):
    """Blanco con una franja roja en diagonal por puerta, a la manera de los de Madrid, sin escudos ni numeros."""
    b = (236, 236, 232)
    p, a, k = berlina(m, b, "esmalte")
    X = lambda q: p.l / 2 - q
    lado = lambda u, v: np.stack([u, p.lado(u, v), v], 1)
    pega(m, shapely.Polygon([(X(1.62), .30), (X(1.90), .30), (X(2.40), .88), (X(2.12), .88)]), lado, (170, 22, 26), "plastico", .003, .08)
    m.caja((X(2.52), -.24, 1.45), (X(2.40), .24, 1.60), (244, 244, 240), "plastico")
    m.caja((X(2.405), -.20, 1.475), (X(2.395), .20, 1.58), (60, 200, 90), "vidrio_claro")
    return p, a, k


@ficha("patrulla")
def patrulla(m, pinta=None):
    """La Policia Vecinal del juego, que no existe: blanco, faja verde azulada y puente de luces."""
    b = (238, 240, 242)
    p, a, k = berlina(m, b, "esmalte")
    X = lambda q: p.l / 2 - q
    lado = lambda u, v: np.stack([u, p.lado(u, v), v], 1)
    arriba = lambda u, v: np.stack([u, v, p.encima(u, v)], 1)
    arcos = shapely.union_all([shapely.Point(e, p.r).buffer(p.r + .10) for e in p.ejes])
    franja = shapely.box(X(4.30), .52, X(.55), .74).difference(arcos)
    pega(m, franja, lado, (8, 92, 104), "plastico", .003, .08)
    pega(m, shapely.box(X(4.30), .755, X(.55), .785), lado, (236, 178, 30), "plastico", .003, .08)
    for x in np.arange(X(4.2), X(.7), .44):
        pega(m, shapely.Polygon([(x, .52), (x + .14, .52), (x + .25, .74), (x + .11, .74)]).difference(arcos), lado, (240, 242, 244), "plastico", .004, .08)
    pega(m, shapely.box(X(.95), -.52, X(.35), .52), arriba, (8, 92, 104), "plastico", .003, .08, False)
    m.caja((X(2.50), -.60, 1.455), (X(2.28), .60, 1.485), NEGRO, "plastico")
    for s, col in ((1, (34, 62, 150)), (-1, (34, 62, 150))):
        m.caja((X(2.48), s * .12, 1.485), (X(2.30), s * .60, 1.575), col, "vidrio_claro")
    m.caja((X(2.47), -.11, 1.485), (X(2.31), .11, 1.57), (228, 230, 234), "plastico")
    return p, a, k


@ficha("autobus")
def autobus(m, pinta=None):
    """Autobus urbano de 12 m, azul y con piso bajo, sin compania ni numero de linea."""
    az, L, W, H = (24, 84, 158), 6.0, 1.27, 3.08
    ejes, r = (3.35, -2.55), .48
    x = np.unique(np.round(np.concatenate([np.linspace(-L, L, 40), *(e + (r + .10) * np.cos(np.linspace(0, np.pi, 21)) for e in ejes)]), 4))
    zb = np.full(len(x), .30)
    for e in ejes:
        zb = np.maximum(zb, np.where(np.abs(x - e) < r + .10, np.sqrt(np.clip((r + .10) ** 2 - (x - e) ** 2, 0, None)) + r, 0))
    pl = np.interp(x, (-L, -L + .12, L - .30, L - .08, L), (.955, 1, 1, .95, .86))
    ani = np.stack([np.stack(q, 1) for q in ((0 * x, zb), (W * pl, zb), (W * pl, zb * 0 + 1.18), (W * pl, zb * 0 + H - .24), (W * pl * .975, zb * 0 + H - .09), (W * pl * .90, zb * 0 + H), (0 * x, zb * 0 + H + .03))], 1)
    v = np.concatenate([np.repeat(x[:, None], ani.shape[1], 1)[..., None], ani], 2)
    for s in (1, -1):
        w = v * (1, s, 1)
        q = np.stack([w[:-1, :-1], w[1:, :-1], w[1:, 1:], w[:-1, 1:]], 2)
        if s > 0:
            q = q[:, :, ::-1]
        for j in range(q.shape[1]):
            m.cuadros(q[:, j], np.zeros((len(q), 4, 2)), NEGRO if j == 0 else az if j < 5 else (214, 220, 226), "plastico" if j == 0 else "esmalte")
        for z0, z1, a, b in ((1.24, 2.50, -L + .35, L - .55),):
            m.cuadros(np.array([[(a, s * (W + .006), z0), (b, s * (W + .006), z0), (b, s * (W + .006), z1), (a, s * (W + .006), z1)][::-s]]), np.zeros((1, 4, 2)), LUNA, "vidrio")
        for xj in np.arange(-L + 1.6, L - .8, 1.42):
            m.caja((xj - .02, s * (W + .004), 1.24), (xj + .02, s * (W + .012), 2.50), NEGRO, "plastico")
        m.cuadros(np.array([[(-L + .3, s * (W + .005), .86), (L - .5, s * (W + .005), .86), (L - .5, s * (W + .005), .98), (-L + .3, s * (W + .005), .98)][::-s]]), np.zeros((1, 4, 2)), (232, 236, 238), "esmalte")
        for xe in (L - .02,):
            m.tubo([(xe, s * (W - .12), 2.62), (xe + .28, s * (W + .10), 2.55), (xe + .30, s * (W + .12), 2.20)], .022, NEGRO, "plastico", 7, True)
            huevo(m, (xe + .30, s * (W + .12), 2.02), (.07, .12, .20), NEGRO, "plastico", .6, 9)
    for xp in (L - 1.05, .35):                    # puertas, solo a la derecha del sentido de la marcha
        m.cuadros(np.array([[(xp - .62, -W - .014, .34), (xp + .62, -W - .014, .34), (xp + .62, -W - .014, 2.52), (xp - .62, -W - .014, 2.52)]]), np.zeros((1, 4, 2)), LUNA, "vidrio")
        for q in (-.64, 0, .64):
            m.caja((xp + q - .03, -W - .022, .34), (xp + q + .03, -W - .004, 2.55), NEGRO, "plastico")
    for s, z0, z1 in ((1, 1.02, 2.66), (-1, 1.70, 2.45)):
        k = W * (.86 if s > 0 else .955)
        yy, zz = [np.concatenate([a, -a[::-1]]) for a in (ani[-1 if s > 0 else 0][1:, 0],)][0], np.concatenate([ani[0][1:, 1], ani[0][1:, 1][::-1]])
        tapa = np.column_stack([np.full(len(yy), s * L), yy, zz])
        t = np.stack([np.zeros(len(yy) - 2, int), np.arange(1, len(yy) - 1), np.arange(2, len(yy))], 1)
        m.mete(tapa, (s, 0, 0), np.zeros((len(tapa), 2)), az, t if s > 0 else t[:, ::-1], "esmalte")
        c = lambda y0, z0, y1, z1, col, mat, d=.008: m.caja((s * L - .01, y0, z0), (s * (L + d), y1, z1), col, mat)
        c(-k + .06, z0, k - .06, z1, LUNA, "vidrio")
        c(-k + .20, 2.72, k - .20, 2.96, NEGRO, "plastico")
        c(-k + .26, 2.76, k - .26, 2.92, (236, 150, 30), "vidrio_claro", .012)
        c(-k + .05, .34, k - .05, .62, NEGRO, "plastico", .03)
        c(-.27, .44, .27, .55, PLACA, "plastico", .04)
        for q in (1, -1):
            c(q * (k - .36), .70, q * (k - .08), .86, FARO if s > 0 else PILOTO, "vidrio_claro", .014)
    m.caja((-3.4, -.85, H), (-.6, .85, H + .24), (206, 212, 218), "esmalte")

    class Q:
        pass
    p = Q()
    p.l, p.w, p.ejes, p.r = 2 * L, W, list(ejes), r
    p.pl = lambda e: 1.0
    return p, .30, dict(radios=10, llanta=.60, color=(120, 124, 128))


def _registra(nombre):
    def entero(m):
        p, ancho, k = FICHAS[nombre](m)
        ruedas(m, p, ancho, **k)

    def caja(m):
        FICHAS[nombre](m)

    def suelta(m):
        p, ancho, k = FICHAS[nombre](Cuerpo())
        rueda(m, p.r, ancho, **k)

    modelo(f"coche_{nombre}")(entero)
    modelo(f"coche_{nombre}_caja")(caja)
    modelo(f"coche_{nombre}_rueda")(suelta)
    if nombre != "autobus":                      # el autobus lleva las luces sueltas, en su sitio
        modelo(f"coche_{nombre}_faros", sin_choque=True, sin_sombra=True)(lambda m: enciende(m, FICHAS[nombre](Cuerpo())[0], "faro"))
        modelo(f"coche_{nombre}_pilotos", sin_choque=True, sin_sombra=True)(lambda m: enciende(m, FICHAS[nombre](Cuerpo())[0], "piloto"))


for _n in list(FICHAS):
    _registra(_n)


@modelo("luz_faro", sin_choque=True, sin_sombra=True)
def luz_faro(m: Cuerpo):
    huevo(m, (0, 0, 0), (.012, .085, .032), (225, 236, 255), "luz", 1.0, 8)


@modelo("luz_freno", sin_choque=True, sin_sombra=True)
def luz_freno(m: Cuerpo):
    huevo(m, (0, 0, 0), (.012, .12, .030), (255, 18, 14), "vidrio_claro", 1.0, 8)


@modelo("destello_azul", sin_choque=True, sin_sombra=True)
def destello_azul(m: Cuerpo):
    m.caja((-.085, -.245, -.047), (.085, .245, .047), (20, 70, 255), "vidrio_claro")


@modelo("semaforo_luz_roja", sin_choque=True, sin_sombra=True)
def luz_roja(m: Cuerpo):
    m.tubo([(0, 0, 0), (.012, 0, 0)], .098, (255, 22, 16), "vidrio_claro", 16, True)


@modelo("semaforo_luz_ambar", sin_choque=True, sin_sombra=True)
def luz_ambar(m: Cuerpo):
    m.tubo([(0, 0, 0), (.012, 0, 0)], .098, (255, 150, 10), "vidrio_claro", 16, True)


@modelo("semaforo_luz_verde", sin_choque=True, sin_sombra=True)
def luz_verde(m: Cuerpo):
    m.tubo([(0, 0, 0), (.012, 0, 0)], .098, (10, 255, 120), "vidrio_claro", 16, True)


def medidas() -> list[str]:
    """nombre; largo; ancho; ejes desde el centro (delante, detras); via; radio de rueda. Lo lee el juego."""
    filas = []
    for n in FICHAS:
        p, a, _ = FICHAS[n](Cuerpo())
        filas.append(f"{n};{p.l * 100:.1f};{p.w * 200:.1f};{p.ejes[0] * 100:.1f};{p.ejes[1] * 100:.1f};{(p.w - a / 2 - .012) * 100:.1f};{p.r * 100:.1f}")
    return filas
