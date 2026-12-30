"""Modelos que se repiten por el mapa, dibujados por programa: vallas, mobiliario, vegetacion y vias. Ninguno copia un producto real.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/modelos.py

Escribe Datos/procesados/celdas/modelos.lsc, que mapa.py mete en Content/LatinaSur/Generado/Modelos. Metros; el origen de cada modelo
esta en el suelo y su frente mira a +x (este). Los que siguen una linea, como las vallas, van de x = 0 a x = su largo.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import cerramientos as ce
import comun as c
from formas import Cuerpo

VERDE, NEGRO, GRIS, ZINC, HORMIGON = (44, 74, 58), (38, 40, 42), (120, 124, 126), (150, 154, 156), (168, 164, 156)
MODELOS = {}


def modelo(nombre: str, **datos):
    """Registra una funcion que rellena un Cuerpo. datos: hojas, trazar, tronco (radio y altura en cm)."""
    def pone(f):
        MODELOS[nombre] = (f, datos)
        return f
    return pone


# --- Vallas ---------------------------------------------------------------------------------------------------

@modelo("valla_verja")
def verja(m: Cuerpo):
    l, h = ce.PANO["verja"]
    for x in (0, l):
        m.caja((x - .03, -.03, -.25), (x + .03, .03, h + .04), NEGRO, "pintura")
    for z in (.12, h - .14):
        m.caja((0, -.012, z), (l, .012, z + .04), NEGRO, "pintura")
    for x in np.arange(1, 16) * l / 16:
        m.caja((x - .008, -.008, .06), (x + .008, .008, h), NEGRO, "pintura")


@modelo("valla_valla")
def valla(m: Cuerpo):
    l, h = ce.PANO["valla"]
    for x in (0, l):
        m.caja((x - .025, -.025, -.25), (x + .025, .025, h), VERDE, "pintura")
    for z in (.12, h - .05):
        m.caja((0, -.015, z), (l, .015, z + .04), VERDE, "pintura")
    for x in np.arange(1, 14) * l / 14:
        m.caja((x - .007, -.007, .14), (x + .007, .007, h - .03), VERDE, "pintura")


@modelo("valla_alambrada", hojas=True)
def alambrada(m: Cuerpo):
    l, h = ce.PANO["alambrada"]
    for x in (0, l):
        m.tubo([(x, 0, -.25), (x, 0, h)], .024, ZINC, "galvanizado", 8, True)
    m.tubo([(0, 0, h - .03), (l, 0, h - .03)], .02, ZINC, "galvanizado", 6)
    # malla de simple torsion: hilos en diagonal cada 12 cm, el doble de lo real para que se lea a distancia
    paso, z0, z1 = .12, .04, h - .04
    for sentido in (1, -1):
        for x in np.arange(-(z1 - z0), l + (z1 - z0), paso):
            a, b = np.array([x, z0]), np.array([x + sentido * (z1 - z0), z1])
            t = [(q - a[0]) / (b[0] - a[0]) for q in (0, l)]
            u, v = max(0, min(t)), min(1, max(t))
            if v - u > .01:
                p, q = a + (b - a) * u, a + (b - a) * v
                m.tubo([(p[0], .003 * sentido, p[1]), (q[0], .003 * sentido, q[1])], .0022, ZINC, "galvanizado", 3)


@modelo("valla_barandilla")
def barandilla(m: Cuerpo):
    l, h = ce.PANO["barandilla"]
    for x in (0, l):
        m.tubo([(x, 0, -.2), (x, 0, h)], .025, GRIS, "pintura", 8)
    m.tubo([(0, 0, h), (l, 0, h)], .028, GRIS, "pintura", 8)
    for z in (h * .33, h * .66):
        m.tubo([(0, 0, z), (l, 0, z)], .016, GRIS, "pintura", 6)


# --- Arbolado -------------------------------------------------------------------------------------------------
# Un modelo por porte, no por especie: copias.py reparte las 240 especies del inventario entre estos y ajusta la altura de cada arbol

def _contorno(forma: str, h: np.ndarray) -> np.ndarray:
    """Radio de la copa (0 a 1) segun la altura dentro de ella (0 abajo, 1 arriba)."""
    h = np.clip(h, 0, 1)
    return {"redonda": lambda: np.sqrt(np.clip(1 - (2 * h - 1) ** 2, 0, 1)), "ancha": lambda: np.clip(np.sin(np.pi * h ** .72), 0, 1) ** .6,
            "columna": lambda: np.minimum(1, np.minimum(h / .12, (1 - h) / .35)) ** .7, "cono": lambda: (1 - h) ** .85 * np.minimum(1, h / .06) ** .5,
            "sombrilla": lambda: np.sqrt(np.clip(1 - h ** 2, 0, 1)) * np.minimum(1, h / .10) ** .5}[forma]()


# Hojas: puntos (a lo largo, a lo ancho, hacia arriba) en largos de hoja, y triangulos. Dobladas por el nervio, para que cojan luz como las de verdad
HOJA = {
    "oval": (np.array([(0, 0, 0), (.42, -.5, .09), (1, 0, -.10), (.42, .5, .09), (.46, 0, 0)]), np.array([(0, 3, 4), (3, 2, 4), (0, 4, 1), (4, 2, 1)])),
    "lobulada": (np.array([(.36, 0, 0), (0, 0, .02), (.10, .30, .02), (.34, .62, -.05), (.44, .26, .05), (.80, .46, -.06), (.70, .15, .04), (1.05, 0, -.12), (.70, -.15, .04), (.80, -.46, -.06), (.44, -.26, .05), (.34, -.62, -.05), (.10, -.30, .02)]),
                 np.array([(0, k + 1, k) for k in range(1, 12)] + [(0, 1, 12)])),
}


def _ramillas(az, centros, tam, fuera_c, hojas: int):
    """Ramillas que salen de cada grumo hacia la luz y, en ellas, las hojas alternas. Devuelve donde nace cada hoja, su direccion, su cara y su sitio en la ramilla."""
    por = 13                                     # hojas por ramilla
    n = max(4, hojas // por)
    k = np.repeat(np.arange(len(centros)), n)
    d = az.normal(size=(len(k), 3)) + fuera_c[k] * .95 + (0, 0, .30)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    largo = tam[k] * az.uniform(.70, 1.20, len(k))
    nace = centros[k] - d * (tam[k] * .18)[:, None] + az.normal(0, .34, (len(k), 3)) * tam[k][:, None]
    cae = az.uniform(.10, .42, len(k))
    r = np.repeat(np.arange(len(k)), por)
    s = (np.tile(np.arange(por), len(k)) + az.uniform(.1, .9, len(r))) / por
    p = nace[r] + d[r] * (largo[r] * s)[:, None] - np.array([0, 0, 1.0]) * (cae[r] * largo[r] * s ** 2)[:, None]
    t = d[r] - np.array([0, 0, 1.0]) * (2 * cae[r] * s)[:, None]
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    lado = np.cross(t, (0, 0, 1.0))
    lado /= np.maximum(np.linalg.norm(lado, axis=1, keepdims=True), 1e-3)
    lado *= np.where(np.arange(len(r)) % 2, 1, -1)[:, None]
    tallos = (nace, d, largo, cae)
    return p, t, lado, s, k[r], tallos


def arbol(m: Cuerpo, semilla: int, alto: float, base: float, radio: float, tronco: float, forma: str, verde, grumos: int, hojas: int, talla=(.20, .13), ramas: int = 9, corteza=(112, 98, 82), aguja: bool = False,
          hoja: str = "oval", piel: str = "corteza", tupido: float = 5.5):
    az = np.random.default_rng(semilla)
    copa = alto - base
    z = np.r_[-.3, .0, .25, np.linspace(.6, 1, 6) * max(base * 1.1, 1.0), np.linspace(base * 1.1 + copa * .2, base + copa * (.9 if forma in ("cono", "columna") else .62), 4)]
    z = np.maximum.accumulate(z + np.arange(len(z)) * .01)
    vaiven = np.cumsum(az.normal(0, .035, (len(z), 2)), 0) * (z > .3)[:, None]
    eje = np.column_stack([vaiven, z])
    grueso = tronco * np.interp(z / alto, (0, .02, .06, .5, 1), (1.45, 1.25, 1.0, .6, .16))
    m.tubo(eje, grueso, corteza, piel, 14)
    en_eje = lambda q: np.array([np.interp(q, z, eje[:, 0]), np.interp(q, z, eje[:, 1]), q])
    puntas = []
    for k in range(ramas):
        q = base * .92 + copa * (.05 + .62 * (k + .5) / ramas)
        a = k * 2.39996 + az.uniform(-.3, .3)
        h1 = np.clip((q - base) / copa + az.uniform(.10, .28), .08, .93)
        r1 = radio * _contorno(forma, h1) * az.uniform(.72, .92)
        p0, p2 = en_eje(q), np.array([np.cos(a) * r1, np.sin(a) * r1, base + h1 * copa])
        p1 = (p0 + p2) / 2 + (0, 0, -.06 * r1)
        t = np.linspace(0, 1, 7)[:, None]
        curva = (1 - t) ** 2 * p0 + 2 * t * (1 - t) * p1 + t * t * p2 + az.normal(0, .025 * r1, (7, 3)) * np.sin(np.pi * t)
        g0 = max(.02, np.interp(q, z, grueso) * .5)
        m.tubo(curva, np.linspace(g0, .014, 7), corteza, piel, 7)
        puntas.append(p2)
        for f in (.40, .60, .78):
            b = a + az.choice((-1, 1)) * az.uniform(.5, 1.1)
            s0 = curva[2] * (1 - f) + curva[6] * f
            s1 = s0 + np.array([np.cos(b), np.sin(b), az.uniform(.2, .8)]) * r1 * az.uniform(.28, .45)
            m.tubo([s0, (s0 + s1) / 2 + (0, 0, .03), s1], [g0 * .4, g0 * .25, .01], corteza, piel, 5)
            puntas.append(s1)
    # hojas: en grumos, casi todos cerca de la superficie de la copa
    n = max(0, int(grumos * 2.4) - len(puntas))
    h = az.beta(1.15, 1.15, n) if forma != "cono" else az.beta(1, 1.9, n)
    a = az.uniform(0, 2 * np.pi, n)
    r = radio * _contorno(forma, h) * az.uniform(.25, 1, n) ** .45
    centros = np.concatenate([np.array(puntas), np.column_stack([np.cos(a) * r, np.sin(a) * r, base + h * copa])])
    q = np.linspace(.01, .99, 60)
    volumen = np.pi * radio ** 2 * copa * np.mean(_contorno(forma, q) ** 2)
    tam = az.uniform(.75, 1.25, len(centros)) * .90 * (volumen / len(centros)) ** (1 / 3)
    medio = np.array([0, 0, base + copa * .45])
    fuera_c = (centros - medio) / (radio, radio, copa / 2)
    fuera_c /= np.maximum(np.linalg.norm(fuera_c, axis=1, keepdims=True), .25)
    # cuantas hojas: las que tapan la silueta de la copa tantas veces como en un arbol de verdad (tupido)
    silueta = max(np.pi * radio ** 2, 2 * radio * copa * np.mean(_contorno(forma, q)))
    una = talla[0] * talla[1] * TALLA ** 2 * (2.5 if aguja else .62 if hoja == "lobulada" else .52)
    p, t, lado, s, k, tallos = _ramillas(az, centros, tam, fuera_c, int(min(hojas * 11, tupido * silueta / una / len(centros))))
    vale = (p[:, 2] > base * .78) & (p[:, 2] < alto + .3)
    p, t, lado, s, k = p[vale], t[vale], lado[vale], s[vale], k[vale]
    fuera = (p - medio) / (radio, radio, copa / 2)
    hondo = np.clip(np.linalg.norm(fuera, axis=1), 0, 1.1)
    fuera /= np.maximum(np.linalg.norm(fuera, axis=1, keepdims=True), 1e-6)
    azul = az.normal(size=(len(p), 3))
    if aguja:                                    # mechones de aciculas alrededor de la ramilla
        eje_h = t * .75 + lado * az.uniform(.2, 1.0, (len(p), 1)) + azul * .45
        cara = np.array([0, 0, 1.0]) + azul[:, ::-1] * .6
    else:
        eje_h = t * .60 + lado * .85 + np.array([0, 0, -.30]) + azul * .22
        cara = np.array([0, 0, 1.0]) + fuera * .55 + azul[:, ::-1] * .33
    eje_h /= np.linalg.norm(eje_h, axis=1, keepdims=True)
    cara -= eje_h * (cara * eje_h).sum(1, keepdims=True)
    cara /= np.maximum(np.linalg.norm(cara, axis=1, keepdims=True), 1e-3)
    ancho = np.cross(cara, eje_h)
    e = az.uniform(.72, 1.22, len(p)) * (1.08 - .38 * s)
    l, w = (e * talla[0] * TALLA)[:, None, None], (e * talla[1] * TALLA)[:, None, None]
    # de noche en el fondo de la copa: la luz entra desde fuera y las puntas de las ramillas son mas tiernas
    luz = (.40 + .60 * hondo ** 1.4) * az.uniform(.84, 1.14, len(p)) * (.90 + .20 * s)
    grumo = az.normal(0, 1, len(centros))[k]
    color = np.asarray(verde, float) * luz[:, None] * (1 + .055 * grumo[:, None] * (1.3, .8, -.4)) + (az.normal(0, 4, (len(p), 1)) + 7 * (s[:, None] - .5)) * (1.2, .8, 0)
    seca = az.random(len(p)) < .012              # alguna hoja seca
    color[seca] = np.array((120, 96, 50)) * luz[seca, None]
    if aguja:
        por = 5                                  # aciculas por mechon, abiertas en abanico alrededor de su eje
        gira = np.arange(por) * 2 * np.pi / por + az.uniform(0, 6.28, (len(p), 1))
        abre = az.uniform(.25, .75, (len(p), por))
        u = eje_h[:, None] + (ancho[:, None] * np.cos(gira)[..., None] + cara[:, None] * np.sin(gira)[..., None]) * abre[..., None]
        u /= np.linalg.norm(u, axis=2, keepdims=True)
        plano = np.cross(u, az.normal(size=u.shape))
        plano /= np.maximum(np.linalg.norm(plano, axis=2, keepdims=True), 1e-3)
        v = np.stack([p[:, None] - plano * w / 2, p[:, None] + plano * w / 2, p[:, None] + u * l * az.uniform(.75, 1.1, (len(p), por, 1))], 2)
        suave = u * .25 + fuera[:, None] * .85 + np.array([0, 0, .25])
        suave /= np.linalg.norm(suave, axis=2, keepdims=True)
        tono = np.repeat(color, por, 0) * az.uniform(.86, 1.14, (len(p) * por, 1))
        m.mete(v.reshape(-1, 3), np.repeat(suave.reshape(-1, 3), 3, 0), np.tile([(0, 0), (0, 0), (.1, 0)], (len(p) * por, 1)), np.repeat(tono, 3, 0) * np.tile([.86, .86, 1.16], len(tono))[:, None], np.arange(v.size // 3).reshape(-1, 3), "hoja")
    else:
        pt, tri = HOJA[hoja]
        v = p[:, None] + eje_h[:, None] * pt[None, :, :1] * l + ancho[:, None] * pt[None, :, 1:2] * w + cara[:, None] * pt[None, :, 2:] * l
        dobla = cara[:, None] - ancho[:, None] * pt[None, :, 1:2] * .75
        suave = dobla * .62 + fuera[:, None] * .62
        suave /= np.linalg.norm(suave, axis=2, keepdims=True)
        claro = 1 + .16 * np.abs(pt[:, 1])[None, :, None]           # el nervio, mas oscuro que el borde
        m.mete(v.reshape(-1, 3), suave.reshape(-1, 3), np.tile(pt[:, :2] * .1, (len(p), 1)), (color[:, None] * claro).reshape(-1, 3), (tri[None] + (np.arange(len(p)) * len(pt))[:, None, None]).reshape(-1, 3), "hoja")
    # los tallos, una cinta fina que casi no se ve pero cose las hojas
    nace, d, largo, cae = (u[::2] for u in tallos)
    lejos = nace + d * largo[:, None] * .92 - np.array([0, 0, 1.0]) * (cae * largo * .85)[:, None]
    mitad = nace + d * largo[:, None] * .5 - np.array([0, 0, 1.0]) * (cae * largo * .25)[:, None]
    u = np.cross(d, (0, 0, 1.0)) * .006
    for i, j in ((nace, mitad), (mitad, lejos)):
        m.cuadros(np.stack([i - u, i + u, j + u * .6, j - u * .6], 1), np.tile([(0, 0), (.1, 0), (.1, .1), (0, .1)], (len(u), 1, 1)), np.array(corteza) * .7, "hoja", np.tile((0, 0, 1.0), (len(u) * 4, 1)))


TALLA = .85                                      # mas hojas y mas pequenas que en la tabla: de cerca se ven una a una
PORTES = {                                       # alto, base de copa, radio, tronco, forma, verde, grumos, hojas por grumo, lo demas
    "arbol_ancho_a": (12, 3.2, 4.3, .20, "ancha", (66, 80, 42), 96, 92, dict(talla=(.21, .20), ramas=10, corteza=(142, 134, 112), hoja="lobulada")),
    "arbol_ancho_b": (12, 3.4, 4.0, .19, "redonda", (60, 75, 40), 92, 90, dict(talla=(.20, .19), ramas=9, corteza=(120, 108, 90), hoja="lobulada")),
    "arbol_ligero_a": (10, 2.8, 3.6, .15, "ancha", (80, 92, 48), 84, 88, dict(talla=(.15, .085), ramas=10, corteza=(98, 86, 72), piel="corteza_oscura")),
    "arbol_ligero_b": (10, 2.6, 3.4, .15, "redonda", (74, 88, 46), 80, 88, dict(talla=(.14, .085), ramas=9, corteza=(104, 90, 74), piel="corteza_oscura")),
    "arbol_columna": (14, 1.8, 1.5, .16, "columna", (76, 90, 56), 84, 84, dict(talla=(.15, .12), ramas=14, corteza=(168, 164, 148))),
    "arbol_menudo": (5, 1.9, 1.7, .08, "redonda", (56, 72, 38), 52, 84, dict(talla=(.11, .065), ramas=8, corteza=(110, 98, 84), piel="corteza_oscura")),
    # los de calle recien plantados: poca copa y podada por encima de la cabeza
    "arbol_joven_a": (6.5, 2.75, 1.75, .085, "redonda", (66, 80, 42), 50, 84, dict(talla=(.19, .18), ramas=8, corteza=(138, 130, 108), hoja="lobulada")),
    "arbol_joven_b": (6.0, 2.65, 1.65, .080, "redonda", (76, 90, 47), 48, 84, dict(talla=(.13, .078), ramas=8, corteza=(100, 88, 74), piel="corteza_oscura")),
    "arbol_ciruelo": (5, 1.8, 1.8, .08, "redonda", (84, 42, 46), 54, 84, dict(talla=(.10, .06), ramas=8, corteza=(80, 62, 56), piel="corteza_oscura")),
    "arbol_cipres": (11, .5, 1.05, .13, "columna", (42, 60, 36), 96, 92, dict(talla=(.12, .018), ramas=10, corteza=(104, 82, 66), aguja=True, tupido=10, piel="corteza_oscura")),
    "arbol_pino_a": (12, 6.8, 4.6, .24, "sombrilla", (66, 86, 44), 104, 96, dict(talla=(.19, .011), ramas=11, corteza=(136, 96, 70), aguja=True, tupido=6.5, piel="corteza_pino")),
    "arbol_pino_b": (11, 4.2, 3.4, .19, "redonda", (74, 94, 50), 92, 96, dict(talla=(.18, .011), ramas=11, corteza=(124, 100, 80), aguja=True, tupido=6.0, piel="corteza_pino")),
    "arbol_cedro": (13, 1.4, 3.6, .22, "cono", (70, 90, 74), 112, 92, dict(talla=(.13, .013), ramas=18, corteza=(100, 88, 78), aguja=True, tupido=5.5, piel="corteza_oscura")),
}


def _registra_arboles():
    for k, (nombre, (alto, base, radio, tronco, forma, verde, grumos, hojas, extra)) in enumerate(PORTES.items()):
        modelo(nombre, hojas=True, trazar=.07, tronco=[round(tronco * 110, 1), round(base * 100, 1)])(
            lambda m, k=k, a=(alto, base, radio, tronco, forma, verde, grumos, hojas), e=extra: arbol(m, 40 + k, *a, **e))


_registra_arboles()


@modelo("seto_hojas", hojas=True, sin_trazo=True, sin_choque=True)
def seto_hojas(m: Cuerpo):
    """Un metro de seto de 1 m de alto: solo la piel de hojas, que cubre el cuerpo macizo de cerramientos.py. Se estira a lo largo y a lo alto."""
    az, w = np.random.default_rng(77), ce.SETO
    n = 15000
    corte = np.array([w * 2, 1.0, 1.0])
    que = az.choice(3, n, p=corte / corte.sum())
    x, s = az.uniform(-.53, .53, n), az.random(n)
    bulto = .025 * np.sin(x * 9 + 1.3 * que) + .02 * np.sin(s * 14 + x * 5)
    sale = az.uniform(-.07, .035, n) + bulto
    y = np.where(que == 0, (s * 2 - 1) * w, np.where(que == 1, w + sale, -w - sale))
    z = np.where(que == 0, 1 + sale * .8, s ** .9)
    hacia = np.where(que[:, None] == 0, (0, 0, 1.0), np.where(que[:, None] == 1, (0, 1.0, 0), (0, -1.0, 0)))
    p = np.column_stack([x, y, z])
    cara = hacia * .8 + (0, 0, .55) + az.normal(0, .42, (n, 3))
    cara /= np.linalg.norm(cara, axis=1, keepdims=True)
    eje = np.cross(cara, az.normal(size=(n, 3))) + hacia * .25
    eje -= cara * (eje * cara).sum(1, keepdims=True)
    eje /= np.maximum(np.linalg.norm(eje, axis=1, keepdims=True), 1e-3)
    ancho = np.cross(cara, eje)
    e = az.uniform(.7, 1.25, n)
    l, t = (e * .046)[:, None, None], (e * .026)[:, None, None]
    pt, tri = HOJA["oval"]
    v = p[:, None] + eje[:, None] * pt[None, :, :1] * l + ancho[:, None] * pt[None, :, 1:2] * t + cara[:, None] * pt[None, :, 2:] * l
    suave = cara[:, None] * .6 + hacia[:, None] * .6 - ancho[:, None] * pt[None, :, 1:2] * .5
    suave /= np.linalg.norm(suave, axis=2, keepdims=True)
    fondo = np.clip((sale + .07) / .10, 0, 1) * np.clip(.45 + z * .7, 0, 1)
    tierna = az.random(n) < .22 * fondo
    color = np.where(tierna[:, None], (86, 108, 44), (50, 70, 34)) * ((.42 + .62 * fondo) * az.uniform(.82, 1.18, n))[:, None]
    m.mete(v.reshape(-1, 3), suave.reshape(-1, 3), np.tile(pt[:, :2] * .1, (n, 1)), np.repeat(color, len(pt), 0), (tri[None] + (np.arange(n) * len(pt))[:, None, None]).reshape(-1, 3), "hoja")


def _hierba(m: Cuerpo, semilla: int, briznas: int, alto: float, radio: float):
    """Mata de cesped: briznas de tres tramos que se doblan. La u guarda lo que mide cada una, en metros, y la v va de la tierra a la punta."""
    az = np.random.default_rng(semilla)
    n = briznas
    r, a = radio * np.sqrt(az.random(n)), az.uniform(0, 6.283, n)
    pie = np.column_stack([r * np.cos(a), r * np.sin(a), np.full(n, -.012)])
    h = alto * az.lognormal(-.08, .34, n)
    b = az.uniform(0, 6.283, n)
    cae = np.column_stack([np.cos(b), np.sin(b)]) * (h * az.uniform(.15, .95, n))[:, None]
    lado = np.column_stack([-np.sin(b + az.normal(0, .5, n)), np.cos(b), np.zeros(n)]) * az.uniform(.0014, .0027, n)[:, None]
    pasos, anchos = np.array([0, .38, .72, 1.0]), np.array([1, .92, .62, 0])
    v, uv = [], []
    for t, w in zip(pasos, anchos):
        q = pie + np.column_stack([cae * t ** 1.9, h * (t - .26 * t ** 3 * np.linalg.norm(cae, axis=1) / h)])
        for s in ((-1, 1) if w else (0,)):
            v.append(q + lado * w * s)
            uv.append(np.column_stack([h, np.full(n, t)]))
    v, uv = np.stack(v, 1), np.stack(uv, 1)
    tri = np.array([(0, 1, 3), (0, 3, 2), (2, 3, 5), (2, 5, 4), (4, 5, 6)])
    m.mete(v.reshape(-1, 3), np.tile((0, 0, 1.0), (n * 7, 1)), uv.reshape(-1, 2), np.full((n * 7, 3), 255), (tri[None] + (np.arange(n) * 7)[:, None, None]).reshape(-1, 3), "hierba")


for _k, (_n, _alto) in enumerate(((210, .062), (170, .085), (120, .125))):
    modelo(f"hierba_{'abc'[_k]}", hojas=True, sin_trazo=True, sin_choque=True)(lambda m, k=_k, n=_n, h=_alto: _hierba(m, 300 + k, n, h, .30))


@modelo("arbol_palmera", hojas=True, trazar=.3, tronco=[20, 500])
def palmera(m: Cuerpo):
    az, h = np.random.default_rng(3), 7.0
    m.tubo([(0, 0, -.3), (0, 0, .2), (.05, 0, h * .5), (.02, .04, h)], [.30, .24, .19, .17], (126, 106, 84), "corteza", 12)
    q, col, nor = [], [], []
    for k in range(34):
        a, sube = k * 2.39996, np.interp(k, (0, 33), (1.25, -.55))
        d = np.array([np.cos(a), np.sin(a)])
        t = np.linspace(0, 1, 26)
        r = 2.1 * t * np.cos(sube * .6)
        z = h + 2.1 * t * np.sin(sube) - 1.5 * t ** 2.2
        eje = np.column_stack([r[:, None] * d, z])
        m.tubo(eje[::5], np.linspace(.022, .006, len(eje[::5])), (120, 124, 70), "hoja", 4)
        lado = np.array([-d[1], d[0], 0])
        for s in (-1, 1):
            p0 = eje[2:]
            punta = p0 + s * lado * (.46 * np.sin(np.pi * np.clip(t[2:] * .9 + .12, 0, 1)))[:, None] + np.array([*(d * .14), -.10])
            g = np.array([*(d * .028), 0])
            q.append(np.stack([p0 - g, p0 + g, punta + g * .2, punta - g * .2], 1))
            col.append(np.array((84, 104, 50)) * az.uniform(.8, 1.15, (len(p0), 1)))
    q = np.concatenate(q)
    m.cuadros(q, np.tile([(0, 0), (.1, 0), (.1, .1), (0, .1)], (len(q), 1, 1)), np.concatenate(col), "hoja", np.tile((0, 0, 1.0), (len(q) * 4, 1)))


# --- Los coches estan en modelos_coches.py y la moto en modelos_moto.py ------------------------------------------

GOMA, OSCURO, LLANTA = (26, 26, 27), (18, 18, 19), (150, 152, 155)


@modelo("valla_barandilla_madera")
def barandilla_madera(m: Cuerpo):
    """Rollizos de madera tratada, como la del mirador del lago del parque de las Cruces."""
    l, h = ce.PANO["barandilla"]
    for x in (0, l):
        m.tubo([(x, 0, -.25), (x, 0, h + .06), (x, 0, h + .10)], [.055, .055, .035], (98, 72, 48), "madera", 9, True)
    for z in (h - .06, h * .52):
        m.tubo([(0, 0, z), (l, 0, z)], .040, (110, 82, 56), "madera", 8, True)
    m.tubo([(.05, 0, .10), (l - .05, 0, h * .50)], .030, (104, 78, 52), "madera", 7)


def _roca(m: Cuerpo, semilla: int, color):
    """Bloque irregular de medio metro, para la orilla."""
    import shapely
    azar = np.random.default_rng(semilla)
    from scipy.spatial import ConvexHull
    p = azar.normal(size=(26, 3))
    p = p / np.linalg.norm(p, axis=1, keepdims=True) * azar.uniform(.80, 1.0, (26, 1)) * (.36, .29, .23) + (0, 0, .12)
    h = ConvexHull(p)
    q = p[h.simplices]
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    al_reves = (n * h.equations[:, :3]).sum(1) < 0
    q[al_reves] = q[al_reves][:, ::-1]
    n = h.equations[:, :3]
    v = q.reshape(-1, 3)
    m.mete(v, np.repeat(n, 3, 0), np.column_stack([v[:, 0] + v[:, 1] * .6, v[:, 2] + v[:, 1] * .8]) * 1.3, np.repeat(np.array(color)[None] * azar.uniform(.86, 1.1, (len(q), 1)), 3, 0), np.arange(len(v)).reshape(-1, 3), "muro_revoco")


@modelo("roca_a")
def roca_a(m: Cuerpo):
    _roca(m, 1, (164, 152, 134))


@modelo("roca_b")
def roca_b(m: Cuerpo):
    _roca(m, 5, (150, 142, 128))


@modelo("roca_c")
def roca_c(m: Cuerpo):
    _roca(m, 9, (176, 164, 144))


@modelo("surtidor", sin_nanite=True, sin_choque=True)
def surtidor(m: Cuerpo):
    """Chorro alto y la cortina que cae a un lado con el aire. El canal rojo lleva la velocidad y el alfa, lo tupido que es."""
    alto = 18.0
    def hebra(p, r, vel, tupido, lados=14):
        p = np.asarray(p, float)
        q = Cuerpo()
        q.tubo(p, r, (vel, 255, 255), "chorro", lados)
        v, n, uv, _, f, _ = q.funde()
        k = np.repeat(np.asarray(tupido, float), lados + 1)
        m.mete(v, n, uv, np.column_stack([np.full(len(v), vel), np.full(len(v), 255), np.full(len(v), 255), k]), f, "chorro")
    t = np.linspace(0, 1, 13)
    hebra(np.column_stack([.25 * t ** 2, 0 * t, alto * (1 - (1 - t) ** 1.6)]), .09 + .30 * t ** 1.4, 235, 255 * (1 - .35 * t))
    for k, (ang, ancho, cae) in enumerate(((0.1, 1.9, 1.0), (.9, 1.3, .9), (-.8, 1.4, .94), (2.6, .7, .84))):
        s = np.linspace(0, 1, 12)
        x = .25 + ancho * s ** .75
        z = alto * cae * (1 - .02) * (1 - s ** 1.9) + .35 * np.sin(s * np.pi)
        hebra(np.column_stack([x * np.cos(ang), x * np.sin(ang), z]), .22 + .75 * s ** .8, 110 + 8 * k, 175 * (1 - .55 * s) * (.6 + .4 * (k == 0)))
    for r0, r1, h in ((.5, 1.5, .55), (.2, .9, .9)):                                  # salpicadura
        hebra([(0, 0, 0), (0, 0, h * .6), (0, 0, h)], [r0, r1 * .8, r1], 40, (150, 90, 0), 18)


# --- Bici: el origen del cuadro esta en el suelo, a medio camino entre las ruedas (separadas 1,06 m). Las medidas las repite LatinaSurBici.cpp

EJE, RADIO_RUEDA, PEDALIER, CABEZA = .53, .33, (-.09, 0, .31), (.33, 0, .72)


def _bici_cuadro(m: Cuerpo, color):
    tubo = lambda a, b, r, s=8: m.tubo([a, b], r, color, "pintura", s, True)
    tubo((-.09, 0, .31), (-.275, 0, .70), .017)                                   # sillin
    tubo((-.265, 0, .665), (.285, 0, .80), .018)                                  # horizontal
    tubo((-.085, 0, .315), (.315, 0, .715), .022)                                 # diagonal
    tubo((.325, 0, .69), (.275, 0, .845), .023, 10)                               # direccion
    for y in (-.062, .062):
        m.tubo([(-.10, y * .5, .31), (-.22, y, .315), (-EJE, y, RADIO_RUEDA)], [.012, .011, .010], color, "pintura", 6, True)
        m.tubo([(-.255, y * .3, .64), (-.30, y, .59), (-EJE, y, RADIO_RUEDA)], [.010, .009, .009], color, "pintura", 6, True)
    m.tubo([(-.09, -.045, .31), (-.09, .045, .31)], .026, NEGRO, "pintura", 12, True)
    m.tubo([(-.27, 0, .69), (-.30, 0, .775)], .013, ZINC, "galvanizado", 8, True)
    perfil = [(-.135, .055, .800), (-.09, .072, .812), (-.02, .045, .808), (.06, .022, .800), (.13, .016, .796)]      # asiento
    for (x0, a0, z0), (x1, a1, z1) in zip(perfil[:-1], perfil[1:]):
        X = -.315
        m.cuadros([[(X + x0, -a0, z0), (X + x1, -a1, z1), (X + x1, a1, z1), (X + x0, a0, z0)], [(X + x0, -a0, z0 - .035), (X + x1, -a1, z1 - .028), (X + x1, -a1, z1), (X + x0, -a0, z0)],
                   [(X + x1, a1, z1 - .028), (X + x0, a0, z0 - .035), (X + x0, a0, z0), (X + x1, a1, z1)], [(X + x1, -a1, z1 - .028), (X + x0, -a0, z0 - .035), (X + x0, a0, z0 - .035), (X + x1, a1, z1 - .028)]],
                  np.tile([(0, 0), (1, 0), (1, 1), (0, 1)], (4, 1, 1)), OSCURO, "plastico")
    m.cuadros([[(-.45, .055, .765), (-.45, -.055, .765), (-.45, -.055, .800), (-.45, .055, .800)]], [[(0, 0), (1, 0), (1, 1), (0, 1)]], OSCURO, "plastico")
    for z in (.378, .254):                                                       # cadena
        m.tubo([(-.09, -.052, z - .004 * (z > .3)), (-EJE, -.052, .33 + (z - .316) * .55)], .005, ZINC, "galvanizado", 4)
    m.tubo([(-EJE, -.058, .33), (-EJE, -.046, .33)], .036, ZINC, "galvanizado", 14, True)


@modelo("bici_cuadro")
def bici_cuadro(m: Cuerpo):
    _bici_cuadro(m, (52, 128, 126))


@modelo("bici_cuadro_b")
def bici_cuadro_b(m: Cuerpo):
    _bici_cuadro(m, (176, 74, 44))


@modelo("bici_cuadro_c")
def bici_cuadro_c(m: Cuerpo):
    _bici_cuadro(m, (206, 160, 52))


@modelo("bici_manillar")
def bici_manillar(m: Cuerpo):
    """Horquilla, potencia y manillar. El origen es el giro de la direccion."""
    ex, ez = EJE - CABEZA[0], RADIO_RUEDA - CABEZA[2]
    m.tubo([(-.012, 0, -.03), (.012, 0, -.055)], .022, OSCURO, "plastico", 10, True)
    m.caja((-.012, -.075, -.075), (.045, .075, -.045), OSCURO, "plastico")
    for y in (-.066, .066):
        m.tubo([(.012, y, -.05), (.10, y, -.20), (ex, y, ez)], [.018, .017, .012], (62, 66, 70), "pintura", 8, True)
    m.tubo([(-.055, 0, .125), (-.062, 0, .160)], .018, OSCURO, "plastico", 8, True)
    m.tubo([(-.060, 0, .150), (.0, 0, .175)], .017, OSCURO, "plastico", 8, True)
    m.tubo([(.05, -.38, .31), (.045, -.20, .30), (.0, -.07, .178), (.0, .07, .178), (.045, .20, .30), (.05, .38, .31)], .0115, (62, 66, 70), "pintura", 8, True)
    for s in (-1, 1):
        m.tubo([(.05, s * .385, .310), (.048, s * .255, .303)], .0165, OSCURO, "plastico", 10, True)
        m.tubo([(.052, s * .245, .300), (.115, s * .30, .280)], .005, ZINC, "galvanizado", 5, True)
    m.tubo([(.10, 0, .205), (.115, 0, .205)], .022, (240, 236, 220), "vidrio_claro", 10, True)


@modelo("bici_rueda")
def bici_rueda(m: Cuerpo):
    """El origen es el eje; gira en el plano x-z."""
    a = np.linspace(0, 2 * np.pi, 37)
    aro = lambda r: [(r * np.cos(t), 0, r * np.sin(t)) for t in a]
    m.tubo(aro(RADIO_RUEDA - .026), .026, GOMA, "plastico", 10)
    m.tubo(aro(RADIO_RUEDA - .056), .010, (178, 182, 184), "galvanizado", 6)
    m.tubo([(0, -.05, 0), (0, .05, 0)], .018, ZINC, "galvanizado", 10, True)
    for k, t in enumerate(np.arange(24) * 2 * np.pi / 24):
        b, y = t + (.22 if k % 2 else -.22), .032 if k % 4 < 2 else -.032
        m.tubo([(.018 * np.cos(b), y, .018 * np.sin(b)), ((RADIO_RUEDA - .06) * np.cos(t), 0, (RADIO_RUEDA - .06) * np.sin(t))], .0016, (196, 200, 202), "galvanizado", 3)


@modelo("bici_biela")
def bici_biela(m: Cuerpo):
    """El origen es el pedalier; con el giro a cero, la biela derecha mira adelante."""
    m.tubo([(0, -.056, 0), (0, -.048, 0)], .074, (70, 74, 78), "pintura", 28, True)
    for s in (-1, 1):                                                            # -y es la derecha del ciclista
        m.tubo([(0, s * .065, 0), (-s * .17, s * .082, 0)], [.014, .011], (92, 96, 100), "pintura", 6, True)
    m.tubo([(0, -.075, 0), (0, .075, 0)], .013, ZINC, "galvanizado", 8, True)


@modelo("bici_pedal")
def bici_pedal(m: Cuerpo):
    m.caja((-.047, -.046, -.010), (.047, .046, .010), OSCURO, "plastico")


# --- Alumbrado, semaforos y mobiliario --------------------------------------------------------------------------

@modelo("farola_viaria", tronco=[11, 850])
def farola_viaria(m: Cuerpo):
    m.torno([(.16, -.1), (.16, .05), (.11, .30), (.085, 1.2), (.05, 8.4)], ZINC, "galvanizado", 12)
    m.tubo([(0, 0, 8.2), (.10, 0, 8.75), (.55, 0, 9.0), (1.35, 0, 9.05)], [.045, .042, .036, .03], ZINC, "galvanizado", 8, True)
    m.caja((1.20, -.13, 9.0), (1.82, .13, 9.09), (92, 96, 100), "pintura")
    m.caja((1.28, -.10, 8.985), (1.76, .10, 9.0), (238, 236, 226), "vidrio_claro")


@modelo("farola_villa", tronco=[10, 380])
def farola_villa(m: Cuerpo):
    m.torno([(.17, -.1), (.17, .10), (.12, .16), (.13, .55), (.085, .66), (.06, .9), (.045, 3.1), (.07, 3.16), (.03, 3.22), (.03, 3.35)], (40, 52, 46), "pintura", 12)
    m.torno([(.12, 3.35), (.19, 3.72)], (236, 232, 214), "vidrio_claro", 6)
    m.torno([(.22, 3.72), (.15, 3.86), (.04, 3.96), (.02, 4.05)], (40, 52, 46), "pintura", 6)


@modelo("farola_globo", tronco=[8, 400])
def farola_globo(m: Cuerpo):
    m.torno([(.13, -.1), (.13, .05), (.07, .25), (.05, 3.9), (.09, 3.95)], GRIS, "pintura", 12)
    a = np.linspace(-.42 * np.pi, .49 * np.pi, 9)
    m.torno(np.column_stack([np.cos(a) * .21, np.sin(a) * .21 + 4.13]), (236, 236, 230), "vidrio_claro", 14)


def _cabeza(m: Cuerpo, z, luces, x=.12, r=.10, visera=True):
    alto = len(luces) * .25
    m.caja((x, -.14, z), (x + .13, .14, z + alto + .04), (30, 32, 32), "plastico")
    for k, col in enumerate(luces):
        c_ = z + alto - .105 - k * .25
        m.tubo([(x + .125, 0, c_), (x + .137, 0, c_)], r, col, "vidrio_claro", 14, True)
        if visera:
            a = np.linspace(-.1, np.pi + .1, 9)
            p, q = (np.column_stack([np.full(9, x + d), np.cos(a) * (r + .012), c_ + np.sin(a) * (r + .012)]) for d in (.13, .30))
            m.cuadros(np.stack([p[:-1], q[:-1], q[1:], p[1:]], 1), np.zeros((8, 4, 2)), (30, 32, 32), "plastico")
            m.cuadros(np.stack([p[1:], q[1:], q[:-1], p[:-1]], 1), np.zeros((8, 4, 2)), (30, 32, 32), "plastico")


@modelo("semaforo_poste", tronco=[7, 330])
def semaforo_poste(m: Cuerpo):
    m.torno([(.13, -.1), (.13, .04), (.06, .10), (.055, 3.35)], (66, 74, 70), "pintura", 12)


@modelo("semaforo_coches")
def semaforo_coches(m: Cuerpo):
    _cabeza(m, 2.45, ((92, 20, 17), (92, 66, 18), (18, 72, 44)))      # apagadas: la encendida la pone el juego


@modelo("semaforo_peatones")
def semaforo_peatones(m: Cuerpo):
    _cabeza(m, 2.20, ((92, 20, 17), (18, 66, 42)))


@modelo("papelera", tronco=[20, 95])
def papelera(m: Cuerpo):
    m.torno([(.035, -.1), (.035, 1.05)], (70, 78, 74), "pintura", 8, centro=(-.24, 0))
    m.torno([(.17, .28), (.20, .34), (.215, .88), (.225, .90)], (74, 84, 80), "plastico", 16)
    m.torno([(.20, .885), (.0, .895)], OSCURO, "plastico", 16, tapas=False)


@modelo("banco_madera")
def banco_madera(m: Cuerpo):
    for y in (-.70, .70):
        m.tubo([(.40, y, -.05), (.36, y, .22), (.40, y, .43)], .026, (44, 56, 50), "pintura", 6)
        m.tubo([(-.10, y, -.05), (-.02, y, .22), (0, y, .43), (-.12, y, .86)], .026, (44, 56, 50), "pintura", 6)
        m.caja((-.01, y - .02, .40), (.43, y + .02, .435), (44, 56, 50), "pintura")
    for k in range(5):
        m.caja((.02 + k * .087, -.9, .437), (.092 + k * .087, .9, .470), (142, 96, 58), "madera")
    for k in range(4):
        z, x = .54 + k * .092, -.024 - k * .024
        m.caja((x, -.9, z), (x + .030, .9, z + .075), (142, 96, 58), "madera")


@modelo("banco_piedra")
def banco_piedra(m: Cuerpo):
    for y in (-.62, .62):
        m.caja((-.19, y - .10, -.05), (.19, y + .10, .36), HORMIGON, "hormigon")
    m.caja((-.24, -.92, .36), (.24, .92, .46), HORMIGON, "hormigon")


@modelo("mesa")
def mesa(m: Cuerpo):
    m.torno([(.16, -.05), (.14, .70)], HORMIGON, "hormigon", 10)
    m.torno([(.46, .70), (.46, .76)], HORMIGON, "hormigon", 20)


@modelo("fuente", tronco=[18, 90])
def fuente(m: Cuerpo):
    m.torno([(.20, -.1), (.20, .06), (.12, .12), (.11, .74), (.21, .84), (.21, .90)], (62, 76, 68), "pintura", 14)
    m.tubo([(0, 0, .88), (0, 0, 1.0), (.07, 0, 1.02)], .014, ZINC, "galvanizado", 6)


@modelo("bolardo", tronco=[6, 80])
def bolardo(m: Cuerpo):
    m.torno([(.055, -.1), (.055, .62), (.066, .64), (.066, .70), (.05, .74), (.02, .77)], (46, 54, 52), "pintura", 12)


def _contenedor(m: Cuerpo, tapa, iglu=False):
    cuerpo_ = (86, 92, 88) if not iglu else tapa
    a, b = np.array([(-.62, -.88), (.62, -.88), (.62, .88), (-.62, .88)]), np.array([(-.74, -.94), (.74, -.94), (.74, .94), (-.74, .94)])
    z0, z1 = .12, 1.32
    q = [[(*a[k], z0), (*a[(k + 1) % 4], z0), (*b[(k + 1) % 4], z1), (*b[k], z1)] for k in range(4)]
    m.cuadros(q, np.tile([(0, 0), (1, 0), (1, 1), (0, 1)], (4, 1, 1)), cuerpo_, "plastico")
    perfil = [(-.76, 1.32), (-.70, 1.50), (-.30, 1.64), (.30, 1.64), (.70, 1.50), (.76, 1.32)]
    m.cuadros([[(x0, -.96, z0_), (x1, -.96, z1_), (x1, .96, z1_), (x0, .96, z0_)][::-1] for (x0, z0_), (x1, z1_) in zip(perfil[:-1], perfil[1:])], np.tile([(0, 0), (1, 0), (1, 1), (0, 1)], (5, 1, 1)), tapa, "plastico")
    for y, s in ((-.96, 1), (.96, -1)):
        for k in range(1, 5):
            t = [(perfil[0][0], y, perfil[0][1]), (perfil[k + 1 if k < 5 else 5][0], y, perfil[k + 1 if k < 5 else 5][1]), (perfil[k][0], y, perfil[k][1])]
            m.mete(np.array(t)[::s], (0, -s, 0), np.zeros((3, 2)), tapa, [[0, 1, 2]], "plastico")
    m.caja((.60, -.55, 1.02), (.755, .55, 1.16), OSCURO, "plastico")
    for x in (-.45, .45):
        for y in (-.7, .7):
            m.caja((x - .07, y - .05, 0), (x + .07, y + .05, .14), GOMA, "plastico")


for _n, _c, _i in (("resto", (206, 110, 38), False), ("envases", (222, 186, 44), False), ("organica", (112, 74, 46), False), ("papel", (44, 92, 156), True), ("vidrio", (52, 112, 66), True)):
    modelo(f"contenedor_{_n}")(lambda m, c_=_c, i=_i: _contenedor(m, c_, i))


def _senal(m: Cuerpo, dibuja):
    m.tubo([(0, 0, -.2), (0, 0, 2.75)], .03, ZINC, "galvanizado", 8, True)
    dibuja(m)


def _disco(m, lados, r, x, color, giro=0.0, z=2.42):
    a = giro + np.arange(lados) * 2 * np.pi / lados
    p = np.column_stack([np.full(lados, x), np.cos(a) * r, z + np.sin(a) * r])
    j = np.arange(1, lados - 1)[:, None]
    m.mete(p, (1, 0, 0), np.zeros((lados, 2)), color, np.concatenate([np.zeros_like(j), j, j + 1], 1), "pintura")


@modelo("senal_paso", tronco=[4, 270])
def senal_paso(m: Cuerpo):
    def d(m):
        m.caja((.03, -.30, 2.12), (.045, .30, 2.72), (28, 74, 148), "pintura")
        _disco(m, 3, .28, .047, (240, 240, 238), np.pi / 2, 2.37)
        for k in range(4):
            m.caja((.0471, -.13 + k * .072, 2.25), (.049, -.095 + k * .072, 2.31), (24, 24, 26), "pintura")
        m.tubo([(.049, .02, 2.32), (.049, -.01, 2.43)], .022, (24, 24, 26), "pintura", 5)
        _disco(m, 10, .024, .052, (24, 24, 26), 0, 2.475)
    _senal(m, d)


@modelo("senal_ceda", tronco=[4, 270])
def senal_ceda(m: Cuerpo):
    _senal(m, lambda m: (_disco(m, 3, .42, .042, (178, 26, 30), -np.pi / 2, 2.46), _disco(m, 3, .27, .046, (242, 242, 240), -np.pi / 2, 2.46), _disco(m, 3, .42, .036, (120, 122, 124), -np.pi / 2, 2.46)))


@modelo("senal_stop", tronco=[4, 270])
def senal_stop(m: Cuerpo):
    _senal(m, lambda m: (_disco(m, 8, .33, .040, (240, 240, 238), np.pi / 8), _disco(m, 8, .305, .043, (172, 24, 28), np.pi / 8), m.caja((.043, -.21, 2.385), (.046, .21, 2.455), (240, 240, 238), "pintura")))


@modelo("senal_sin_dato", tronco=[4, 270])
def senal_sin_dato(m: Cuerpo):
    _senal(m, lambda m: m.caja((.03, -.22, 2.2), (.045, .22, 2.65), (176, 178, 178), "pintura"))


@modelo("parada_poste", tronco=[5, 280])
def parada_poste(m: Cuerpo):
    m.tubo([(0, 0, -.2), (0, 0, 2.9)], .04, (52, 60, 66), "pintura", 8, True)
    m.caja((-.02, .05, 2.05), (.02, .50, 2.85), (34, 84, 140), "pintura")
    m.caja((-.021, .09, 2.12), (.021, .46, 2.52), (236, 238, 238), "pintura")


@modelo("marquesina")
def marquesina(m: Cuerpo):
    for y in (-1.95, 1.95):
        m.caja((-.62, y - .03, -.05), (-.54, y + .03, 2.38), (58, 66, 72), "pintura")
        m.caja((-.56, y - .012, .28), (.46, y + .012, 2.12), (70, 84, 90), "vidrio")
        m.caja((.44, y - .03, -.05), (.50, y + .03, 2.38), (58, 66, 72), "pintura")
    m.caja((-.60, -1.93, .28), (-.576, 1.93, 2.12), (70, 84, 90), "vidrio")
    m.caja((-.70, -2.12, 2.38), (.78, 2.12, 2.50), (58, 66, 72), "pintura")
    m.caja((-.48, -1.5, .44), (-.12, 1.1, .49), (150, 152, 152), "galvanizado")
    for y in (-1.3, .9):
        m.caja((-.34, y - .03, -.02), (-.28, y + .03, .44), (58, 66, 72), "pintura")


# --- Via de tren ------------------------------------------------------------------------------------------------

@modelo("traviesa")
def traviesa(m: Cuerpo):
    m.caja((-.12, -1.30, -.06), (.12, 1.30, .10), HORMIGON, "hormigon")


@modelo("catenaria", tronco=[12, 700])
def catenaria(m: Cuerpo):
    m.caja((-.10, -.10, -.3), (.10, .10, 7.4), ZINC, "galvanizado")
    m.tubo([(0, 0, 6.6), (0, 2.9, 6.9)], .035, ZINC, "galvanizado", 6)
    m.tubo([(0, 0, 5.6), (0, 2.6, 5.75)], .028, ZINC, "galvanizado", 6)
    m.tubo([(0, 2.6, 5.75), (0, 2.75, 5.45)], .02, (90, 60, 48), "plastico", 6)


def _todos() -> dict:
    import modelos_aviones, modelos_coches, modelos_fachada, modelos_interior, modelos_juego, modelos_metro, modelos_moto      # noqa: F401  (se apuntan solos en MODELOS)
    from modelos import MODELOS
    return MODELOS


def _uno(nombre: str):
    m = Cuerpo()
    _todos()[nombre][0](m)
    return m.funde(), m.materiales


def main() -> int:
    import concurrent.futures as cf
    import modelos_coches
    from paquetes import Paquete
    MODELOS = _todos()
    t0 = time.monotonic()
    p = Paquete("modelos")
    # los de hojas tardan mas: van delante para que no quede uno solo al final
    orden = sorted(MODELOS, key=lambda q: "hojas" not in MODELOS[q][1])
    with cf.ProcessPoolExecutor(6) as grupo:
        hechos = dict(zip(orden, grupo.map(_uno, orden, chunksize=1)))
    for nombre, (_, datos) in MODELOS.items():
        (v, n, uv, color, caras, mat), materiales = hechos.pop(nombre)
        p.malla(f"SM_{nombre}", "modelo", v, n, [uv], color, caras, mat, materiales, origen=(0, 0, 0), datos=datos)
    ruta = p.guarda()
    (c.PROYECTO / "Content/LatinaSur/Generado/Datos/coches.csv").write_text("\n".join(modelos_coches.medidas()) + "\n", encoding="utf-8", newline="\n")
    c.guarda_resultado("modelos", {x["nombre"][3:]: x["triangulos"] for x in p.mallas})
    print(f"{len(p.mallas)} modelos, {sum(x['triangulos'] for x in p.mallas)} triangulos, {ruta.stat().st_size / 1e6:.1f} MB   {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
