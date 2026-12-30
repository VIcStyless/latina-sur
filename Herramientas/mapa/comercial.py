"""Centro comercial de la plaza de Aluche: fachada de ladrillo a la plaza, galeria con soportal al norte, calle cubierta por la boveda y galeria.

La planta, las alturas y el resto del edificio son los del modelo municipal; la boveda sigue el modelo de superficies, porque el modelo
la trae plana. La fachada se ha dibujado mirando una foto de dominio publico de 2007 (Wikimedia Commons, 1876898), solo para consultarla.
Las tiendas, sus nombres y todo el interior son inventados: no son los del centro de verdad. Lo monta hitos_3d.py.
"""
from __future__ import annotations

import numpy as np
import shapely

from obra import Obra, Plano

EDIFICIO, PORCHE, MARQUESINA = 10013586, 11016200, 12006700
PIEZAS = (PORCHE, MARQUESINA)                    # se dibujan aqui
_V = {115: (142.13, 859.61), 113: (143.72, 852.95), 112: (145.96, 843.81), 111: (149.9, 844.7), 110: (151.7, 837.6), 109: (147.72, 836.6), 108: (149.54, 829.13), 107: (151.6, 820.7),
      116: (142.66, 859.74), 121: (218.92, 879.39), 130: (139.3, 870.9), 125: (190.4, 884.29), 124: (193.3, 872.8), 133: (78.0, 854.8)}
V = {k: np.array(v) + (435000, 4470000) for k, v in _V.items()}
CALLE = Plano(V[116], V[121])                    # s hacia el este por la calle cubierta, d hacia el norte
ANCHO, PUERTA, FIN, SUELO, ARRANQUE, CLAVE = 11.65, 52.3, 79.5, 666.34, 677.30, 680.0
LADRILLO, ZOCALO, PIZARRA = ((148, 86, 70), "ladrillo_visto"), ((176, 174, 168), "muro_piedra"), ((84, 90, 96), "aplacado")
MARCO, GRIS, BLANCO = ((46, 50, 54), "pintura"), ((150, 154, 156), "galvanizado"), (238, 238, 234)
VIDRIO, CRISTAL = ((46, 60, 70), "vidrio"), ((150, 176, 182, 46), "cristal")
NOMBRE = "LA BÓVEDA"

SOPORTAL = (("Churrería El Lazo", "cafe"), ("Ferretería Tornasol", "bazar"), ("Zapatos Paso a Paso", "zapatos"), ("Librería Entreplantas", "libros"), ("Mercería Hilo y Dedal", "ropa"), ("Óptica Ventanal", "optica"),
            ("Flores Maceta", "flores"), ("Juguetes Peonza", "juguetes"), ("Panadería La Miga", "pan"), ("Móviles Dos Tonos", "moviles"), ("Bazar Tres Patas", "bazar"))
NORTE = (("Camisería Ojal", "ropa"), ("Perfumes Azahar", "frascos"), ("Deportes Cuesta Arriba", "zapatos"), ("Relojes Las y Cuarto", "optica"), ("Papelería Cuadrícula", "libros"), ("Regalos Envuelto", "juguetes"),
         ("Golosinas Palo y Nube", "frascos"), ("Discos Cara B", "libros"), ("Infantil Patuco", "ropa"))
SUR = (("Bolsos Asa", "zapatos"), ("Electro Chispazo", "moviles"), ("Hogar Mullido", "bazar"), ("Joyería Quilate", "optica"), ("Café La Bóveda", "cafe"), ("Fotos Revelado", "moviles"), ("Sombreros Ala Ancha", "ropa"), ("Plantas Esqueje", "flores"))
DENTRO = (("Muebles Taburete", "bazar"), ("Sastrería Puntada", "ropa"), ("Viajes Maleta Rota", "moviles"), ("Tés y Especias Cazo", "frascos"),
          ("Mascotas Hocico", "bazar"), ("Cosmética Barro", "frascos"), ("Cómics Viñeta Suelta", "libros"), ("Heladería Cucurucho", "cafe"))
ARRIBA = ("Academia Pizarra", "Gimnasio Mancuerna", "Baile Zapateado", "Dentista Muela", "Recreativos Moneda", "Costura Dobladillo", "Yoga Esterilla", "Bolera Semipleno")
FONDOS = ((178, 58, 46), (31, 91, 67), (32, 58, 92), (242, 182, 50), (236, 232, 222), (92, 54, 96), (34, 38, 44), (196, 104, 44), (60, 130, 140))


# --- Lo que se quita del modelo municipal ------------------------------------------------------------------------------

def lineas() -> list:
    """Paredes que se vuelven a dibujar aqui."""
    return [shapely.LineString([V[k] for k in g]) for g in ((115, 113, 112, 111, 110, 109, 108, 107), (116, 121), (133, 130, 125), (125, 124))]


def hueco():
    """Tiendas, calle y galeria: donde no puede quedar ninguna pared del modelo por debajo de la boveda."""
    p = [(-.3, -.2), (2.3, -.2), (2.3, -4.9), (FIN + .1, -4.9), (FIN + .1, 16.8), (-63.4, 16.5), (-63.4, 11.7), (-.3, 11.75)]
    return shapely.Polygon([CALLE(s, d, 0)[:2] for s, d in p])


def sin_techo():
    """La cubierta plana con que el modelo tapa la galeria: encima va la boveda."""
    return shapely.Polygon([CALLE(s, d, 0)[:2] for s, d in ((PUERTA, 0), (FIN + .4, 0), (FIN + .4, 12.0), (PUERTA, 12.0))])


# --- Tiendas -------------------------------------------------------------------------------------------------------------

def _genero(m: Obra, pl: Plano, a: float, b: float, z: float, fondo: float, tipo: str, azar) -> None:
    """Lo que vende la tienda: muebles repetidos y unas pocas piezas."""
    L, calle, medio = b - a, pl.mira(0, -1), (a + b) / 2
    pared = np.arange(a + .55, b - .45, 1.02)
    if tipo in ("libros", "bazar", "pan"):
        for k, s in enumerate(pared):
            m.pone({"libros": ("estanteria", "estanteria_b"), "bazar": ("gondola_a", "gondola_c"), "pan": ("estanteria_baja", "estanteria_b")}[tipo][k % 2], pl(s, fondo - .28, z), calle, 1, azar.uniform(.3, .7))
        for k in range(2):
            m.pone("expositor" if tipo != "bazar" else "gondola_b", pl(a + 1.0 + k * 1.3, 2.0, z), pl.mira(1, 0), 1, azar.uniform(.3, .7))
        if tipo == "pan":
            for k in range(3):
                m.pone(("barras_pan", "cesta_pan")[k % 2], pl(a + 1.2 + k * 1.1, 2.1, z + 1.02), calle)
    elif tipo == "flores":
        for k, s in enumerate(np.arange(a + .5, b - .4, .55)):
            m.pone(("flores_a", "flores_b", "flores_c", "planta_maceta")[k % 4], pl(s, fondo - .45 - .5 * (k % 2), z), azar.uniform(0, 360), azar.uniform(.8, 1.1), azar.uniform())
        for k in range(4):
            m.pone(("planta_maceta", "flores_b")[k % 2], pl(a + .5 + .5 * k, .75, z + .02), azar.uniform(0, 360), .8, azar.uniform())
    elif tipo == "cafe":
        m.bloque(pl, (a + .5, fondo - 1.25, z), (b - .7, fondo - .7, z + 1.08), (120, 74, 44), "madera")
        m.bloque(pl, (a + .42, fondo - 1.32, z + 1.08), (b - .62, fondo - .64, z + 1.13), (226, 220, 210), "muro_piedra")
        for k, s in enumerate(np.arange(a + .8, b - .9, .62)):
            m.pone("taburete", pl(s, fondo - 1.75, z), calle)
        for z0 in (1.5, 1.95, 2.4):
            m.bloque(pl, (a + .4, fondo - .28, z + z0), (b - .4, fondo - .03, z + z0 + .03), (120, 74, 44), "madera")
            for s in np.arange(a + .5, b - .5, .14):
                h = azar.uniform(.16, .30)
                m.torno([(.032, z + z0 + .03), (.032, z + z0 + .03 + h * .7), (.012, z + z0 + .03 + h)], FONDOS[azar.integers(0, len(FONDOS))], "vidrio", 7, pl(s, fondo - .15, 0)[:2])
        for s in (a + 1.0, b - 1.2):
            m.pone("mesa_redonda", pl(s, 1.2, z), 0)
            for g in (-.62, .62):
                m.pone("silla", pl(s + g, 1.2, z), pl.mira(-np.sign(g), 0))
        m.persona(pl(b - 1.2 - .62, 1.2, z), pl.mira(1, 0), True, -1, int(azar.integers(0, 2)))
    elif tipo in ("ropa", "zapatos"):
        for z0 in (1.05, 1.95):                                                          # barras con prendas, o baldas con pares
            m.bloque(pl, (a + .3, fondo - .34, z + z0 + (.62 if tipo == "ropa" else 0)), (b - .3, fondo - .30, z + z0 + (.66 if tipo == "ropa" else .03)), (190, 192, 194), "acero")
            for s in np.arange(a + .4, b - .4, .085 if tipo == "ropa" else .34):
                color = np.clip(np.array(FONDOS[azar.integers(0, len(FONDOS))]) * azar.uniform(.7, 1.2), 10, 245)
                if tipo == "ropa":
                    m.bloque(pl, (s, fondo - .52, z + z0 - azar.uniform(.12, .3)), (s + .05, fondo - .12, z + z0 + .62), color, "tela")
                else:
                    m.bloque(pl, (s, fondo - .36, z + z0 + .03), (s + .10, fondo - .10, z + z0 + .13), color, "tela")
                    m.bloque(pl, (s + .13, fondo - .36, z + z0 + .03), (s + .23, fondo - .10, z + z0 + .13), color, "tela")
        m.bloque(pl, (medio - .9, 2.1, z), (medio + .9, 2.7, z + .78), (222, 206, 180), "madera")
        for k in range(5):
            m.bloque(pl, (medio - .8 + k * .34, 2.2, z + .78), (medio - .54 + k * .34, 2.6, z + .78 + azar.uniform(.05, .2)), FONDOS[azar.integers(0, len(FONDOS))], "tela")
    else:                                                                                 # optica, frascos, juguetes, moviles: vitrinas con piezas pequenas
        for z0 in np.arange(.75, 2.5, .42):
            m.bloque(pl, (a + .3, fondo - .32, z + z0), (b - .3, fondo - .02, z + z0 + .025), (228, 224, 214), "liso")
            for s in np.arange(a + .4, b - .45, .20 if tipo != "juguetes" else .30):
                color, h = FONDOS[azar.integers(0, len(FONDOS))], azar.uniform(.08, .30)
                if tipo == "frascos":
                    m.torno([(.05, z + z0 + .025), (.05, z + z0 + .025 + h * .7), (.02, z + z0 + .025 + h * .8), (.02, z + z0 + .025 + h)], color, "vidrio", 8, pl(s, fondo - .17, 0)[:2])
                else:
                    m.bloque(pl, (s, fondo - .28, z + z0 + .025), (s + (.13 if tipo != "juguetes" else .22), fondo - .10, z + z0 + .025 + (h if tipo == "juguetes" else .07)), color, "pintura")
        for k in range(2):
            s = a + 1.1 + k * (L - 2.6)
            m.bloque(pl, (s - .55, 1.9, z), (s + .55, 2.45, z + .92), (236, 234, 228), "pintura")
            m.cara(pl, s - .5, s + .5, z + .5, z + .88, 1.895, (170, 196, 204), "vidrio")
            if tipo == "moviles":
                m.pone("ordenador", pl(s, 2.2, z + .22), calle)
    m.bloque(pl, (b - 1.7, 2.9, z), (b - .5, 3.35, z + 1.0), (120, 84, 56), "madera")      # mostrador y quien atiende
    m.pone("caja_cobro", pl(b - 1.1, 3.1, z), calle, .8) if tipo not in ("cafe",) else None


def _tienda(m: Obra, pl: Plano, a: float, b: float, z: float, nombre: str, tipo: str, k: int, azar, fondo: float = 4.5, abierta: bool = True, calle: float | None = None) -> None:
    """Escaparate, puerta, rotulo y un interior de verdad. z: suelo de la tienda; calle: el de fuera, si es mas bajo."""
    calle = z if calle is None else calle
    color, L, puerta = FONDOS[k % len(FONDOS)], b - a, 1.5
    letra = (34, 36, 40) if sum(color) > 480 else (250, 246, 236)
    p0 = a + .25 if k % 2 else b - .25 - puerta                                            # la puerta, a un lado o al otro
    pared = ((238, 234, 224), (226, 232, 230), (240, 226, 206), (232, 228, 236))[k % 4]
    suelo = shapely.Polygon([pl(s, d, 0)[:2] for s, d in ((a, .02), (b, .02), (b, fondo), (a, fondo))])
    m.planta(suelo, z, ((196, 188, 172), (170, 128, 86), (208, 206, 200))[k % 3], ("terrazo", "madera", "terrazo")[k % 3])
    m.planta(suelo, z + 3.05, (242, 242, 238), "liso", True)
    m.cara(pl, a, b, z, z + 3.05, fondo, pared, "liso")
    for s, dentro in ((a, True), (b, False)):
        g = pl.gira(s, 0)
        m.cara(g, .1, fondo, z, z + 3.05, 0, pared, "liso", dentro=not dentro)
    for s in np.linspace(a + L / 4, b - L / 4, 2):
        m.tubos_luz(Plano(pl(s, .8, 0)[:2], pl(s, fondo - .6, 0)[:2]), 0, fondo - 1.4, 0, z + 3.05, .14)
    # frente: zocalo, lunas, puerta y rotulo
    for s0, s1 in ((a, p0), (p0 + puerta, b)):
        if s1 - s0 > .3:
            m.bloque(pl, (s0, .06, calle - .35), (s1, .30, z + .38), *ZOCALO)
            m.cristalera(pl, s0, s1, z + .38, z + 2.62, .12, max(1, round((s1 - s0) / 1.7)), 1, .05, .07, MARCO, CRISTAL, True)
    m.cristalera(pl, p0, p0 + puerta, z + 2.2, z + 2.62, .12, 1, 1, .05, .07, MARCO, CRISTAL, True)
    if abierta:
        g = pl.gira(p0 + .04, .16)
        m.cristalera(g, 0, .72, z + .02, z + 2.16, 0, 1, 1, .06, .05, MARCO, CRISTAL, True)
        g = pl.gira(p0 + puerta - .09, .16)
        m.cristalera(g, 0, .72, z + .02, z + 2.16, 0, 1, 1, .06, .05, MARCO, CRISTAL, True)
        if z - calle > .02:
            m.cuadros([pl([p0, p0 + puerta, p0 + puerta, p0], [-.45, -.45, .05, .05], [calle, calle, z + .004, z + .004])], [[(0, 0), (1.5, 0), (1.5, .5), (0, .5)]], *ZOCALO)
    else:
        m.cristalera(pl, p0, p0 + puerta, z + .02, z + 2.2, .14, 2, 1, .06, .05, MARCO, CRISTAL, True)
        m.bloque(pl, (p0, .02, calle - .3), (p0 + puerta, .3, z + .02), *ZOCALO)
    m.bloque(pl, (a - .02, -.10, z + 2.62), (b + .02, .14, z + 3.36), color, "pintura")
    m.letras(pl, nombre, (a + b) / 2, z + 2.80, .36, -.10, .03, letra, "luz_suave", ("sans", "serif")[k % 3 == 1], True, L - .5)
    if abierta or tipo != "cafe":
        _genero(m, pl, a, b, z, fondo, tipo, azar)
    if abierta and k % 2 == 0:
        m.persona(pl(b - 1.1, 3.75, z), pl.mira(0, -1), False, -1, int(azar.integers(0, 2)))


def _frente(m: Obra, pl: Plano, z0: float, z1: float, huecos, dentro=None) -> None:
    m.muro(pl, z0, z1, huecos, .35, LADRILLO, dentro)


# --- El conjunto -----------------------------------------------------------------------------------------------------------

def centro(suelo) -> Obra:
    m, azar = Obra(), np.random.default_rng(58)
    alto = lambda q: suelo(np.asarray(q, float).reshape(-1, 2))
    zp = 667.33                                                                           # la plaza es llana

    # === Fachada de ladrillo a la plaza ===
    F = Plano(V[115], V[107])
    bajos = [(.95, 3.2), (4.6, 6.9), (8.35, 10.7), (12.2, 14.7), (25.05, 27.4), (28.8, 31.2), (32.75, 35.1), (36.5, 38.9)]
    lemas = ("HOGAR", "MODA", "DEPORTE", "CINE", "JUGUETES", "LIBROS", "MÚSICA", "REGALOS")
    for a, b, techo in ((0, 6.85, 675.95), (6.85, 16.26, 676.98), (23.68, 31.36, 676.98), (31.36, F.largo, 673.13)):
        suyos = [k for k, h in enumerate(bajos) if a <= h[0] and h[1] <= b + .1]
        doble = techo > 675
        m.muro(F, zp - 1.6, techo, [(*bajos[k], zp - .05, zp + 2.35) for k in suyos] + [(*bajos[k], zp + 5.55, zp + 7.95) for k in suyos if doble], .35, LADRILLO, None, s0=a, s1=b)
        m.bloque(F, (a, -.05, techo - .02), (b, .40, techo + .05), (150, 146, 138), "hormigon")
        corte = [a, *[x for k in suyos for x in bajos[k]], b]
        for s0, s1 in zip(corte[::2], corte[1::2]):                                          # zocalo claro entre los huecos
            m.bloque(F, (s0, -.04, zp - .6), (s1, 0, zp + 1.0), (190, 188, 182), "muro_piedra")
        for k in suyos:
            s0, s1 = bajos[k]
            m.cristalera(F, s0, s1, zp, zp + 2.35, .22, 2, 1, .06, .07, MARCO, VIDRIO)
            m.bloque(F, (s0 - .05, -.02, zp + 3.75), (s1 + .05, .01, zp + 4.5), *PIZARRA)
            q = F([s0 - .1, s1 + .1, s1 + .1, s0 - .1], [-.55, -.55, -.12, -.12], [zp + 2.3, zp + 2.3, zp + 3.7, zp + 3.7])      # cartel inclinado, con marco
            m.cuadros([q, q[::-1] + (*(F.n * .05), 0)], np.zeros((2, 4, 2)), BLANCO, "pintura")
            c0, c1 = F((s0 + s1) / 2, 0, 0)[:2], 0
            m.letras(F, lemas[k], (s0 + s1) / 2, zp + 2.78, .42, -.42, .02, FONDOS[k % 4], "pintura", "sans", True, s1 - s0 - .3)
            for x, y in ((s0 - .1, s0 - .04), (s1 + .04, s1 + .1)):
                m.tubo([F((x + y) / 2, -.56, zp + 2.3), F((x + y) / 2, -.12, zp + 3.72)], .035, (120, 124, 126), "pintura", 6)
                m.tubo([F((x + y) / 2, -.56, zp + 2.3), F((x + y) / 2, 0, zp + 2.36)], .02, (120, 124, 126), "pintura", 6)
            if doble:
                m.ventana(F, (s0, s1, zp + 5.55, zp + 7.95), 3, MARCO, VIDRIO, hondo=.22, alfeizar=((190, 188, 182), "muro_piedra"))
                if k % 3 != 1:
                    for h in (.25, .50, .75, 1.0):
                        m.bloque(F, (s0, .02, zp + 5.6 + h), (s1, .05, zp + 5.63 + h), *GRIS)
    # el entrante con la puerta del bloque sur
    R1, R2, R3 = Plano(V[112], V[111]), Plano(V[111], V[110]), Plano(V[110], V[109])
    for r in (R1, R3):
        m.muro(r, zp - 1.6, 676.98, [], .35, LADRILLO, None)
    L = R2.largo
    m.muro(R2, zp - 1.6, zp + 2.45, [(.3, L - .3, zp - .05, zp + 2.45)], .35, LADRILLO, None)
    m.cristalera(R2, .3, L - .3, zp, zp + 2.45, .2, 6, 1, .06, .07, MARCO, VIDRIO)
    m.bloque(R2, (.05, -.35, zp + 2.45), (L - .05, .02, zp + 4.65), BLANCO, "pintura")
    m.letras(R2, NOMBRE, L / 2, zp + 3.35, .95, -.35, .05, (178, 58, 46), "pintura", "sans", True, L - .8)
    m.letras(R2, "CENTRO COMERCIAL", L / 2, zp + 2.72, .36, -.35, .04, (34, 38, 44), "pintura", "sans", True, L - .8)
    m.muro(R2, zp + 4.65, 676.98, [], .35, PIZARRA, None)
    m.bloque(R2, (0, -.75, zp + 4.65), (L, .02, zp + 4.8), (150, 146, 138), "hormigon")
    m.barandilla(R2, .05, L - .05, -.68, zp + 4.8, 1.0, (150, 154, 156), .13, "galvanizado")
    for h in np.arange(zp + 5.4, 676.8, .75):
        m.bloque(R2, (0, -.012, h), (L, 0, h + .02), (60, 64, 70), "pintura")
    # alero fino sobre puntales en uve
    m.bloque(F, (6.9, -.35, 677.40), (31.3, 2.6, 677.47), *GRIS)
    for s in np.arange(8.2, 31, 2.9):
        if not 15.6 < s < 24.3:
            for g in (-.5, .5):
                m.tubo([F(s, .18, 677.0), F(s + g, .5, 677.41)], .028, (120, 124, 126), "galvanizado", 6)

    # === Galeria del soportal y calle cubierta ===
    m1 = Plano(V[133], V[130])
    n = len(SOPORTAL)
    w = m1.largo / n
    arriba = zp + 3.9
    vanos = [(i * w + .28, (i + 1) * w - .28) for i in range(n)]
    ventanas = [(i * w / 2 + .75, (i + 1) * w / 2 - .75, arriba + .95, arriba + 2.75) for i in range(2 * n)]
    m.muro(m1, zp - 1.6, 675.94, [(a, b, zp - .2, zp + 3.0) for a, b in vanos] + ventanas, .35, LADRILLO, None)
    for h in ventanas:
        m.ventana(m1, h, 2, MARCO, VIDRIO, hondo=.16)
    for k, ((a, b), (nombre, tipo)) in enumerate(zip(vanos, SOPORTAL)):
        q = m1([a, b, b, a], [0, 0, 4.4, 4.4], 0)[:, :2]
        z = float(alto(q).max()) + .035
        _tienda(m, m1, a, b, z, nombre, tipo, k, azar, abierta=k % 4 != 3, calle=float(alto(m1((a + b) / 2, -.4, 0)[:2])[0]))
        t = m1([a - .1, b + .1, b + .1, a - .1], [-1.75, -1.75, -.10, -.10], [z + 3.12, z + 3.12, z + 3.88, z + 3.88])       # toldos blancos grandes
        m.cuadros([t, t[::-1] - (0, 0, .02)], np.zeros((2, 4, 2)), (240, 240, 236), "tela")
        for s in (a - .1, b + .1):
            m.tubo([m1(s, -.05, z + 3.05), m1(s, -1.75, z + 3.12)], .02, (150, 154, 156), "galvanizado", 6)
    m.bloque(m1, (-.4, -2.62, 676.20), (m1.largo + .2, .35, 676.43), (206, 208, 208), "pintura")                               # alero y sus columnas finas
    m.bloque(m1, (-.4, -2.66, 676.10), (m1.largo + .2, -2.56, 676.46), *GRIS)
    for i in range(n + 1):
        s = min(max(i * w, .15), m1.largo - .15)
        x = m1(s, -2.3, 0)[:2]
        m.torno([(.11, float(alto(x)[0]) - .1), (.11, 676.2)], (150, 154, 158), "pintura", 16, x, False)

    PN = Plano(CALLE(-.47, ANCHO, 0)[:2], CALLE(PUERTA, 11.86, 0)[:2])
    PS = Plano(CALLE(PUERTA, 0, 0)[:2], CALLE(0, 0, 0)[:2])
    for pl, tiendas, ini, fin, base in ((PN, NORTE, .4, PN.largo - .2, 0), (PS, SUR, .2, PS.largo - 2.7, 20)):
        n = len(tiendas)
        w = (fin - ini) / n
        vanos = [(ini + i * w + .25, ini + (i + 1) * w - .25) for i in range(n)]
        datos = []
        for a, b in vanos:
            q = pl([a, b, b, a], [0, 0, 4.4, 4.4], 0)[:, :2]
            datos.append((max(float(alto(q).max()) + .035, SUELO if CALLE.t @ (pl((a + b) / 2, 0, 0)[:2] - CALLE.p) > 47 else 0), float(alto(pl((a + b) / 2, -.4, 0)[:2])[0]) + .03))
        altas = [(ini + (i + .22) * w / 1.0, ini + (i + .78) * w, 672.4, 674.8) for i in range(n)]
        m.muro(pl, 664.4, ARRANQUE + .1, [(a, b, z - .25, z + 3.0) for (a, b), (z, _) in zip(vanos, datos)] + altas, .35, LADRILLO, None)
        for h in altas:
            m.ventana(pl, h, 3, MARCO, VIDRIO, hondo=.2)
            m.bloque(pl, (h[0] - .05, -.02, h[2] - 1.0), (h[1] + .05, .01, h[2] - .3), *PIZARRA)
        for k, ((a, b), (z, calle), (nombre, tipo)) in enumerate(zip(vanos, datos, tiendas)):
            _tienda(m, pl, a, b, z, nombre, tipo, base + k + 3, azar, abierta=k % 5 != 4, calle=calle)
        for k in range(0, n, 2):
            s = min(ini + (k + 1) * w, fin - .3)
            m.luz(pl(s, 2.4, datos[k][0] + 2.9), 1.0, 2.4, 5200, 4000, 6.5)
    for k in range(0, len(SOPORTAL), 2):
        m.luz(m1(min((k + 1) * m1.largo / len(SOPORTAL), m1.largo - .5), 2.4, zp + 2.95), 1.0, 2.4, 5200, 4000, 6.5)

    # suelo de la calle: baldosa clara con fajas, sobre el terreno
    ss = np.arange(-1.0, PUERTA + .01, 1.45)
    ss[-1] = PUERTA
    dd = np.linspace(-.02, ANCHO + .25, 9)
    zz = np.maximum(alto(CALLE(ss[:, None], dd[None], 0)[..., :2].reshape(-1, 2)).reshape(len(ss), len(dd)) + .03, SUELO - 40 * (ss[:, None] < 44) + 0 * dd)
    P = CALLE(ss[:, None], dd[None], zz)
    i, j = (x.ravel() for x in np.meshgrid(np.arange(len(ss) - 1), np.arange(len(dd) - 1), indexing="ij"))
    q = np.stack([P[i, j], P[i + 1, j], P[i + 1, j + 1], P[i, j + 1]], 1)
    uv = np.stack([np.stack([ss[a], dd[b]], 1) for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))], 1)
    faja = (i % 4 == 0) | (j == 0) | (j == len(dd) - 2)
    m.cuadros(q, uv, np.where(faja[:, None], (150, 92, 74), (206, 200, 188)), "terrazo")
    for s in np.arange(6, 46, 11.0):                                                          # bancos y macetas por el medio
        z = float(alto(CALLE(s, ANCHO / 2, 0)[:2])[0]) + .03
        m.pone("banco_madera", CALLE(s, ANCHO / 2 - .5, z), CALLE.mira(0, -1))
        m.pone("banco_madera", CALLE(s, ANCHO / 2 + .5, z), CALLE.mira(0, 1))
        for g in (-1.5, 1.5):
            m.pone("planta_maceta", CALLE(s + g, ANCHO / 2, z), azar.uniform(0, 360), 1.5)
    m.persona(CALLE(6.4, ANCHO / 2 - .62, float(alto(CALLE(6, ANCHO / 2, 0)[:2])[0]) + .03), CALLE.mira(0, -1), True, -1, 1)
    m.persona(CALLE(27.6, ANCHO / 2 + .62, float(alto(CALLE(28, ANCHO / 2, 0)[:2])[0]) + .03), CALLE.mira(0, 1), True, -1, 0)

    # === Boveda ===
    n = 20
    ang = np.linspace(0, 1, n + 1)
    dv = -.15 + ang * (ANCHO + .5)
    f, c2 = CLAVE - ARRANQUE, ANCHO + .5
    R = (c2 ** 2 / 4 + f ** 2) / (2 * f)
    zv = CLAVE - R + np.sqrt(np.maximum(R ** 2 - (dv + .15 - c2 / 2) ** 2, 0))
    sv = np.linspace(-1.1, FIN, 29)
    for s0, s1 in zip(sv[:-1], sv[1:]):                                                       # planchas translucidas, por dentro y por fuera
        q = np.stack([CALLE(s0, dv[:-1], zv[:-1]), CALLE(s1, dv[:-1], zv[:-1]), CALLE(s1, dv[1:], zv[1:]), CALLE(s0, dv[1:], zv[1:])], 1)
        m.cuadros(q, np.zeros((n, 4, 2)), (234, 238, 236, 150), "cristal")
        m.cuadros(q[:, ::-1] - (0, 0, .02), np.zeros((n, 4, 2)), (234, 238, 236, 150), "cristal")
    for k, s in enumerate(sv):
        m.tubo(CALLE(s, dv, zv - .07), .055 if k % 2 else .085, (236, 236, 232), "pintura", 6)
        if k % 2 == 0:
            m.tubo([CALLE(s, dv[0], ARRANQUE + .1), CALLE(s, dv[-1], ARRANQUE + .1)], .03, (236, 236, 232), "pintura", 6)
    for j in (0, 4, 7, 10, 13, 16, 20):
        m.tubo([CALLE(sv[0], dv[j], zv[j] - .07), CALLE(sv[-1], dv[j], zv[j] - .07)], .04, (236, 236, 232), "pintura", 6)
    for s, g in ((sv[0], 1), (sv[-1], -1)):                                                   # canto blanco del arco
        a, b = CALLE(s, dv, zv + .08), CALLE(s, dv, zv - .42)
        q = np.stack([a[1:], a[:-1], b[:-1], b[1:]], 1)
        m.cuadros(q, np.zeros((n, 4, 2)), BLANCO, "pintura")
        m.cuadros(q[:, ::-1] + (*(CALLE.t * .12 * g), 0), np.zeros((n, 4, 2)), BLANCO, "pintura")
    m.letras(Plano(CALLE(sv[0], ANCHO + .3, 0)[:2], CALLE(sv[0], -.3, 0)[:2]), NOMBRE, ANCHO / 2 + .3, ARRANQUE + .55, 1.15, -.02, .08, (178, 58, 46), "luz_suave", "sans", True, 7.4)
    m.tubo([CALLE(sv[0], -.1, ARRANQUE + .35), CALLE(sv[0], ANCHO + .3, ARRANQUE + .35)], .06, (236, 236, 232), "pintura", 6)
    for s in (4, 16, 28, 40, 49.5):
        m.luz(CALLE(s, ANCHO / 2, 676.9), 2.0, 5.0, 11000, 4000, 13)
        m.bloque(CALLE, (s - .7, ANCHO / 2 - .12, 676.95), (s + .7, ANCHO / 2 + .12, 677.05), (255, 250, 240), "luz")

    # === Pantalla de vidrio y puertas de la galeria ===
    D = Plano(CALLE(PUERTA, 11.86, 0)[:2], CALLE(PUERTA, 0, 0)[:2])                             # se ve desde la calle: de izquierda (norte) a derecha
    L, paso = D.largo, D.largo / 8
    for k in range(8):
        if k in (3, 4):                                                                       # el paso del medio, abierto
            continue
        m.cristalera(D, k * paso, (k + 1) * paso, SUELO, SUELO + 2.6, .05, 1, 1, .07, .08, MARCO, CRISTAL, True)
    m.cristalera(D, 0, L, SUELO + 2.6, SUELO + 3.0, .05, 8, 1, .07, .08, MARCO, CRISTAL, True)
    m.bloque(D, (.2, -.2, SUELO + 3.0), (L - .2, .12, SUELO + 4.2), (34, 38, 44), "pintura")
    m.letras(D, f"{NOMBRE} · GALERÍA", L / 2, SUELO + 3.3, .62, -.2, .04, (242, 182, 50), "luz_suave", "sans", True, L - 1.5)
    m.cristalera(D, 0, L, SUELO + 4.2, ARRANQUE, .05, 8, 4, .07, .08, MARCO, CRISTAL, True)
    for j in range(4, 17, 4):
        m.bloque(D, (L * (1 - j / n) - .03, .05, ARRANQUE), (L * (1 - j / n) + .03, .13, zv[j] - .1), *MARCO)

    # === Galeria interior: dos plantas de tiendas, pasarelas y escalera al fondo (interpretada) ===
    piso, sale, z = SUELO + 4.55, 1.9, SUELO
    todo = shapely.Polygon([CALLE(s, d, 0)[:2] for s, d in ((PUERTA, 0), (FIN, 0), (FIN, 11.9), (PUERTA, 11.9))])
    m.planta(todo, z, (206, 200, 188), "terrazo")
    for s in np.arange(PUERTA + 2, FIN - 1, 5.8):
        m.planta(shapely.Polygon([CALLE(a, d, 0)[:2] for a, d in ((s, .3), (s + .6, .3), (s + .6, 11.6), (s, 11.6))]), z + .006, (150, 92, 74), "terrazo")
    GN = Plano(CALLE(PUERTA, 11.86, 0)[:2], CALLE(FIN, 11.86, 0)[:2])
    GS = Plano(CALLE(FIN, 0, 0)[:2], CALLE(PUERTA, 0, 0)[:2])
    for g, (pl, base) in enumerate(((GN, 0), (GS, 4))):
        w = pl.largo / 4
        vanos = [(i * w + .3, (i + 1) * w - .3) for i in range(4)]
        m.muro(pl, z - 1.5, piso - .35, [(a, b, z - .02, z + 3.0) for a, b in vanos], .35, ((226, 220, 208), "liso"), None)
        m.muro(pl, piso - .35, ARRANQUE + .1, [(a, b, piso, piso + 2.9) for a, b in vanos], .35, ((226, 220, 208), "liso"), None)
        for k, (a, b) in enumerate(vanos):
            nombre, tipo = DENTRO[base + k]
            _tienda(m, pl, a, b, z, nombre, tipo, base + k + 5, azar, abierta=True)
            m.cara(pl, a, b, piso, piso + 2.9, .9, (58, 62, 70), "liso")                      # arriba, locales cerrados con la luz dada
            m.cristalera(pl, a, b, piso, piso + 2.5, .2, 4, 1, .05, .07, MARCO, ((120, 132, 138), "vidrio"))
            m.bloque(pl, (a, -.06, piso + 2.5), (b, .12, piso + 3.1), FONDOS[(base + 2 * k + 1) % len(FONDOS)], "pintura")
            m.letras(pl, ARRIBA[base + k], (a + b) / 2, piso + 2.66, .3, -.06, .03, (250, 246, 236) if sum(FONDOS[(base + 2 * k + 1) % len(FONDOS)]) < 480 else (34, 36, 40), "luz_suave", "sans", True, b - a - .5)
            m.luz(pl(b if k % 2 == 0 else a, 2.2, z + 2.9), 1.0, 2.4, 5200, 4000, 6.5) if k % 2 == 0 else None
        m.bloque(pl, (0, -sale, piso - .35), (pl.largo, 0, piso), (214, 208, 196), "terrazo")   # pasarela, su barandilla y las columnas
        lo, hi = (0, pl.largo - sale) if pl is GN else (sale, pl.largo)                       # sin barandilla donde se une a la meseta
        for i in range(8):
            a, b = max(i * w / 2, lo), min((i + 1) * w / 2, hi)
            m.cristalera(pl, a, b, piso + .02, piso + 1.05, -sale + .04, 1, 1, .05, .05, ((190, 192, 194), "acero"), CRISTAL, True)
            if i % 2 == 0 and i:
                m.torno([(.16, z), (.16, piso - .35)], (236, 234, 226), "pintura", 18, pl(a, -sale + .3, 0)[:2], False)
    fondo = Plano(CALLE(FIN, 11.9, 0)[:2], CALLE(FIN, -.05, 0)[:2])                             # pared del fondo y la meseta que une las dos pasarelas
    m.muro(fondo, z - 1.5, ARRANQUE, [], .3, ((214, 104, 74), "liso"), None)
    for j in range(n):
        m.bloque(fondo, (fondo.largo - dv[j + 1], 0, ARRANQUE - .05), (fondo.largo - dv[j], .1, (zv[j] + zv[j + 1]) / 2 - .1), (214, 104, 74), "liso")
    m.letras(fondo, "QUEDAMOS EN LA BÓVEDA", fondo.largo / 2, piso + 3.6, .7, 0, .05, (250, 246, 236), "luz_suave", "sans", True, 9.0)
    m.bloque(CALLE, (FIN - sale, sale, piso - .35), (FIN, 11.86 - sale, piso), (214, 208, 196), "terrazo")
    medio, ancho, pasos = 11.86 / 2, 1.6, 27
    s1 = FIN - sale
    s0 = s1 - pasos * .29
    for k in range(pasos):
        m.bloque(CALLE, (s0 + k * .29, medio - ancho, z), (s0 + (k + 1) * .29 if k < pasos - 1 else s1, medio + ancho, z + (k + 1) * (piso - z) / pasos), (200, 192, 178), "terrazo")
    for d in (medio - ancho, medio + ancho):
        m.tubo([CALLE(s0 - .1, d, z + .95), CALLE(s1, d, piso + .95)], .03, (190, 192, 194), "acero", 8)
        for k in range(0, pasos + 1, 3):
            h = z + k * (piso - z) / pasos
            m.tubo([CALLE(s0 + k * .29, d, h), CALLE(s0 + k * .29, d, h + .95)], .018, (190, 192, 194), "acero", 6)
    for a, b in ((sale, medio - ancho), (medio + ancho, 11.86 - sale)):
        m.cristalera(Plano(CALLE(s1, a, 0)[:2], CALLE(s1, b, 0)[:2]), 0, b - a, piso + .02, piso + 1.05, 0, 1, 1, .05, .05, ((190, 192, 194), "acero"), CRISTAL, True)
    for s in (PUERTA + 6, PUERTA + 13):
        for g in (-1, 1):
            m.pone("banco_madera", CALLE(s, medio + .5 * g, z), CALLE.mira(0, g))
            m.pone("planta_maceta", CALLE(s + 1.6 * g, medio, z), azar.uniform(0, 360), 1.6)
    for s, d, u, v in ((PUERTA + 3.5, 4.2, 1, .2), (PUERTA + 9.5, 8.2, -1, 0), (PUERTA + 6.3, medio - .62, 0, -1)):
        m.persona(CALLE(s, d, z), CALLE.mira(u, v), abs(d - medio) < .7, -1, int(azar.integers(0, 2)))
    for s in (PUERTA + 5, PUERTA + 14, PUERTA + 22):
        m.luz(CALLE(s, medio, 676.9), 2.0, 5.0, 11000, 4200, 13)
        m.bloque(CALLE, (s - .7, medio - .12, 676.95), (s + .7, medio + .12, 677.05), (255, 250, 240), "luz")
    return m
