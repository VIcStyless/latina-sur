"""Texturas del mapa. Las superficies salen de fotos libres (Poly Haven, CC0) o se dibujan por programa; las fachadas se dibujan enteras.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/texturas.py [superficies|huecos]

Series de imagenes que Herramientas/unreal/materiales.py junta en Unreal:
  superficies_NN.png  se repiten sin costuras. R: claridad (0,5 = el tinte tal cual), G: rugosidad, B y A: normal
  tonos_NN.png        de la misma superficie. RGB: como se aparta el color de su media (0,5 = nada), A: altura
  huecos_NN.png       un modulo de fachada de 3,2 x 3 m. RGB: color, A: donde sustituye al muro
  huecosn_NN.png      del mismo modulo, R y G: normal, B: rugosidad, A: vidrio

Las normales siguen los ejes de la imagen: x hacia la derecha, y hacia abajo.
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from PIL import Image
from scipy import ndimage

import comun as c

CARPETA = c.PROCESADOS / "texturas"
N = 2048                                         # superficies
M = 1024                                         # huecos
FOTOS = c.BRUTOS / "polyhaven"

# (nombre, metros que cubre la imagen). El orden es el de las capas en Unreal: las nuevas, siempre al final
SUPERFICIES = (("asfalto", 2.0), ("baldosa", 1.6), ("losa", 2.0), ("granito", 1.7), ("cesped", 2.0), ("tierra", 2.5), ("balasto", 4.0), ("grano", 1.0),
               ("enfoscado", 2.0), ("ladrillo", 1.4), ("chapa", 2.0), ("teja", 2.2), ("grava", 1.9), ("agua", 6.0), ("hoja", 1.0), ("corteza", 1.8), ("madera", 1.0),
               ("mancha", 2.5), ("asfalto_roto", 3.0), ("hormigon", 2.7), ("ladrillo_fino", 2.7), ("cesped_seco", 2.0), ("corteza_pino", 1.6), ("corteza_oscura", 1.5),
               ("cemento", 3.0), ("persiana", 2.0), ("asfalto_viejo", 4.0))
# De que foto sale cada una: textura de Poly Haven, contraste de la claridad, fuerza del color propio, de la sombra y del relieve
DE_FOTO = {"asfalto": ("asphalt_pit_lane", .85, .5, .6, 1.0), "losa": ("granite_tile_04", 1.0, .6, .8, 1.0), "cesped": ("leafy_grass", 1.0, .75, 1.0, 1.0), "tierra": ("gravelly_sand", 1.0, .8, .8, 1.0),
           "balasto": ("gravel_stones", .8, .6, 1.0, 1.0), "enfoscado": ("painted_plaster_wall", 1.0, .6, .6, 1.0), "ladrillo": ("red_brick", 1.0, .9, .8, 1.0), "chapa": ("box_profile_metal_sheet", .7, .3, .6, 1.0),
           "teja": ("roof_09", 1.0, .9, .9, 1.0), "grava": ("bicolour_gravel", .8, .5, .8, 1.0), "corteza": ("japanese_zelkova_bark", 1.0, .8, .9, 1.0), "asfalto_roto": ("asphalt_02", 1.0, .5, .8, 1.0),
           "hormigon": ("concrete_wall_008", 1.2, .5, .7, 1.0), "ladrillo_fino": ("brick_wall_11", 1.0, .8, .8, 1.0), "cesped_seco": ("withered_grass", 1.0, .8, .8, 1.0), "corteza_pino": ("pine_bark", 1.0, .9, 1.0, 1.0),
           "corteza_oscura": ("bark_platanus", 1.0, .7, 1.0, 1.0), "cemento": ("concrete_floor_worn_001", 1.2, .5, .7, 1.0), "persiana": ("painted_metal_shutter", .8, .3, .8, 1.0), "asfalto_viejo": ("asphalt_04", 1.0, .5, .6, 1.0)}
HUECOS = ("nada", "ventana_0", "ventana_30", "ventana_60", "ventana_100", "ventana_cortina", "ventana_toldo", "ventana_toldo_bajo", "terraza", "terraza_toldo", "terraza_cerrada_blanca",
          "terraza_cerrada_bronce", "terraza_cerrada_persiana", "terraza_ropa", "ventana_chica", "ventana_chica_aire", "portal", "cierre", "comercio_a", "comercio_b", "ventana_reja", "garaje",
          "corrida", "aula", "nave_alta", "nave_puerta", "balcon", "terraza_vidrio", "ventana_nueva", "ventana_nueva_baja", "rejilla", "comercio_c")


# --- Ruido que se repite sin costuras ------------------------------------------------------------------------

def ruido(n: int, onda: float, semilla: int, caida: float = 1.0) -> np.ndarray:
    """Ruido suave de media 0 y desviacion 1. onda: tamano tipico de la mancha en pixeles."""
    r = np.random.default_rng(semilla)
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None])
    f0 = 1 / onda
    e = np.exp(-((f / f0) ** 2) / 2) if caida == 0 else 1 / (1 + (f / f0) ** 2) ** caida
    e[0, 0] = 0
    x = np.fft.irfft2(np.fft.rfft2(r.standard_normal((n, n))) * e, (n, n))
    return (x - x.mean()) / x.std()


def piedras(n: int, celdas: int, semilla: int, irregular: float = .9) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Voronoi que se repite: distancia al centro, distancia al borde y un valor por piedra."""
    r = np.random.default_rng(semilla)
    g = np.stack(np.meshgrid(np.arange(celdas), np.arange(celdas), indexing="ij"), -1).reshape(-1, 2)
    p = (g + .5 + (r.random(g.shape) - .5) * irregular) * n / celdas
    v = r.random(len(p))
    from scipy.spatial import cKDTree
    q = np.stack(np.meshgrid(np.arange(n), np.arange(n), indexing="ij"), -1).reshape(-1, 2).astype(float)
    d, i = cKDTree(p, boxsize=n).query(q, k=2)
    return d[:, 0].reshape(n, n), (d[:, 1] - d[:, 0]).reshape(n, n), v[i[:, 0]].reshape(n, n)


def normal(h: np.ndarray, metros: float, repite: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Normal de un relieve en metros, como pendiente recortada a -1..1."""
    paso = metros / h.shape[1]
    dif = (lambda e: (np.roll(h, -1, e) - np.roll(h, 1, e)) / (2 * paso)) if repite else (lambda e: np.gradient(h, paso, axis=e))
    x, y = -dif(1), -dif(0)
    l = np.sqrt(x * x + y * y + 1)
    return x / l, y / l


def a8(x: np.ndarray) -> np.ndarray:
    return (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8)


# --- Superficies de foto -------------------------------------------------------------------------------------

def lee(textura: str, mapa: str) -> np.ndarray:
    """Un mapa de una textura, de 0 a 1. El color, en lineal."""
    im = Image.open(FOTOS / textura / f"{mapa}.jpg")
    a = np.asarray(im.convert("RGB" if mapa in ("diff", "nor_dx") else "L"), np.float32) / 255
    if a.shape[0] != N:
        raise SystemExit(f"{textura}/{mapa} no mide {N}")
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4) if mapa == "diff" else a


def reparte(mapas: list[np.ndarray], caja: tuple, lado: int, semilla: int) -> list[np.ndarray]:
    """Llena el lienzo con recortes de una zona sin juntas, fundidos por los bordes y sin perder contraste. Todos los mapas, con los mismos recortes."""
    x0, y0, x1, y1 = caja
    r = np.random.default_rng(semilla)
    t = np.clip(np.minimum(np.arange(lado) + .5, lado - np.arange(lado) - .5) / (lado * .28), 0, 1)
    peso = (t * t * (3 - 2 * t))[:, None] * (t * t * (3 - 2 * t))[None]
    planos = [m if m.ndim == 3 else m[..., None] for m in mapas]
    medias = [p[y0:y1, x0:x1].mean((0, 1)) for p in planos]
    suma, w1, w2 = [np.zeros((N, N, p.shape[2]), np.float32) for p in planos], np.zeros((N, N, 1), np.float32), np.zeros((N, N, 1), np.float32)
    paso = int(lado * .5)
    for fy in range(0, N, paso):
        for fx in range(0, N, paso):
            a, b = r.integers(y0, y1 - lado), r.integers(x0, x1 - lado)
            f, g = (np.arange(lado) + fy + r.integers(0, paso // 3)) % N, (np.arange(lado) + fx + r.integers(0, paso // 3)) % N
            for s, p, m in zip(suma, planos, medias):
                s[np.ix_(f, g)] += peso[..., None] * (p[a:a + lado, b:b + lado] - m)
            w1[np.ix_(f, g)] += peso[..., None]
            w2[np.ix_(f, g)] += peso[..., None] ** 2
    return [np.clip(m + s / np.sqrt(np.maximum(w2, 1e-6)), .004, 1).reshape(o.shape) for m, s, o in zip(medias, suma, mapas)]


def empaqueta(color, aspereza, normal_, sombra, alto, contraste=1.0, fuerza=1.0, de_sombra=.8, relieve=1.0) -> tuple[np.ndarray, np.ndarray]:
    """De los mapas de una foto a las dos imagenes del juego: claridad y color se guardan respecto a su media, para que mande el tinte."""
    luz = color @ np.array((.2126, .7152, .0722), np.float32)
    propio = color / np.maximum(luz, 1e-4)[..., None]
    propio /= propio.reshape(-1, 3).mean(0)
    luz = luz * (1 - de_sombra * (1 - sombra))
    luz = (luz / luz.mean()) ** contraste
    luz /= luz.mean()
    n = (normal_[..., :2] * 2 - 1) * relieve
    lejos = ndimage.uniform_filter(alto, 9, mode="wrap")
    alto = (lejos - np.percentile(lejos, 1)) / max(np.ptp(np.percentile(lejos, (1, 99))), 1e-6)
    a = np.dstack([a8(luz * .5), a8(aspereza), a8(n[..., 0] * .5 + .5), a8(n[..., 1] * .5 + .5)])
    b = np.dstack([a8((1 + (propio - 1) * fuerza) * .5), a8(alto)])
    return a, (b.reshape(N // 2, 2, N // 2, 2, 4).astype(np.float32).mean((1, 3)) + .5).astype(np.uint8)      # canal a canal: con PIL, una altura 0 borraria el color


def de_foto(nombre: str) -> tuple[np.ndarray, np.ndarray]:
    textura, *mas = DE_FOTO[nombre]
    color, rug, nor, som, alt = (lee(textura, k) for k in ("diff", "rough", "nor_dx", "ao", "disp"))
    return empaqueta(color, rug, nor, som, alt, *mas)


def granito() -> tuple[np.ndarray, np.ndarray]:
    """Bordillos y placas: el grano de una losa de granito, sin sus juntas."""
    m = [lee("granite_tile_03", k) for k in ("diff", "rough", "nor_dx", "ao", "disp")]
    return empaqueta(*reparte(m, (int(.355 * N), int(.03 * N), int(.645 * N), int(.47 * N)), 380, 5), .8, .5, .5, .8)


def baldosa(metros: float) -> tuple[np.ndarray, np.ndarray]:
    """La baldosa hidraulica de las aceras de Madrid, 20 x 20 cm con nueve tacos: el dibujo es propio y el cemento, de foto."""
    color, rug, nor, som, alt = reparte([lee("gravel_concrete", k) for k in ("diff", "rough", "nor_dx", "ao", "disp")], (0, 0, N, N), 700, 9)
    px = N / metros
    x, y = np.meshgrid((np.arange(N) + .5) / px, (np.arange(N) + .5) / px)
    lado, junta, s = .2, .0045, 77
    r = np.random.default_rng(s)
    u, w = x % lado, y % lado
    borde = np.minimum(np.minimum(u, lado - u), np.minimum(w, lado - w))
    f, g = (y // lado).astype(int), (x // lado).astype(int)
    t = lado / 3
    taco = np.minimum(np.minimum(u % t, t - u % t), np.minimum(w % t, t - w % t))
    gasto = np.clip(.62 + .22 * ruido(N, 260, s, 1.5) + .10 * r.normal(size=(16, 16))[f, g], .15, 1)            # donde se pisa mas, los tacos estan comidos
    h = np.minimum(.0042 * np.clip((borde - junta / 2) / .003, 0, 1), .0008 + .0034 * np.clip((taco - .003) / .005, 0, 1) * gasto + .0012 * (1 - gasto))
    h += (.0007 * r.normal(size=(16, 16)) + 0)[f, g] * (borde > junta) + (x % lado - lado / 2) * (.006 * r.normal(size=(16, 16)))[f, g]            # cada una, asentada a su manera
    nx, ny = normal(ndimage.gaussian_filter(h, 1.2, mode="wrap"), metros)
    hondo = np.clip(1 - h / .0036, 0, 1)
    sucio = np.clip(.5 + .5 * ruido(N, 120, s + 3, 1.2), 0, 1.4)
    tono = 1 + .085 * r.normal(size=(16, 16))[f, g]
    color = color * (tono * (1 - (.38 * np.clip(1 - borde / junta, 0, 1) + .20 * hondo) * np.minimum(1, sucio + .3)))[..., None]
    for _ in range(26):                          # chicles pisados
        a, b, k = r.random() * metros, r.random() * metros, r.uniform(.007, .014)
        d = np.hypot((x - a + metros / 2) % metros - metros / 2, (y - b + metros / 2) % metros - metros / 2)
        color *= (1 - .42 * np.clip((k - d) / .003, 0, 1))[..., None]
    nor = np.dstack([np.clip((nor[..., 0] * 2 - 1) * .7 + nx, -1, 1) * .5 + .5, np.clip((nor[..., 1] * 2 - 1) * .7 + ny, -1, 1) * .5 + .5, nor[..., 2]])
    return empaqueta(color, np.clip(rug + .05 * hondo, 0, 1), nor, som, h.astype(np.float32), .9, .5, .5, 1.0)


# --- Superficies dibujadas -----------------------------------------------------------------------------------

def superficie(nombre: str, metros: float) -> np.ndarray:
    n, px = N, N / metros                        # pixeles por metro
    x, y = np.meshgrid((np.arange(n) + .5) / px, (np.arange(n) + .5) / px)
    s = sum(map(ord, nombre))
    q = n / 1024                                 # los tamanos se pensaron para imagenes de 1024
    fino, medio, grande = ruido(n, 1.2 * q, s, 0), ruido(n, 9 * q, s + 1), ruido(n, 90 * q, s + 2, 1.5)
    if nombre == "grano":
        h = .0008 * medio + .0005 * fino
        luz, rug = .5 + .03 * medio + .03 * fino + .02 * grande, np.full((n, n), .78)
    elif nombre == "mancha":                      # solo para romper la repeticion de lejos y para los churretes
        h = .0012 * medio + .0006 * fino
        luz, rug = .5 + .018 * medio + .035 * grande + .012 * fino, np.full((n, n), .9)
    elif nombre == "agua":
        h = .012 * ruido(n, 40 * q, s, 1.6) + .003 * ruido(n, 12 * q, s + 5, 1.6)
        luz, rug = np.full((n, n), .5), np.full((n, n), .06)
    elif nombre == "hoja":                       # hojas sueltas unas encima de otras
        r = np.random.default_rng(s)
        h, luz = np.zeros((n, n)), np.full((n, n), .12)
        cuantas, largo, ancho = 4200, .045 * px, .021 * px
        k = int(largo) + 2
        yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
        for i in range(cuantas):
            a, (cx, cy) = r.random() * 2 * np.pi, r.integers(0, n, 2)
            u, w = xx * np.cos(a) + yy * np.sin(a), -xx * np.sin(a) + yy * np.cos(a)
            t = u / largo * 1.0
            dentro = (np.abs(t) < 1) & (np.abs(w) < ancho * (1 - t * t) * (1 - .25 * t))
            f, g = (yy[dentro] + cy) % n, (xx[dentro] + cx) % n
            hondo = i / cuantas
            h[f, g] = .030 * hondo + .004 * (1 - np.abs(w[dentro]) / ancho) + .006 * r.normal() * t[dentro]
            luz[f, g] = (.20 + .42 * hondo) * (1 + .22 * r.normal() * .6) * np.where(np.abs(w[dentro]) < ancho * .07, 1.25, 1)
        rug = np.full((n, n), .62)
    elif nombre == "madera":
        veta = np.real(np.fft.ifft2(np.fft.fft2(np.random.default_rng(s).standard_normal((n, n))) * np.exp(-((np.fft.fftfreq(n)[None] * 420) ** 2 + (np.fft.fftfreq(n)[:, None] * 7) ** 2) / 2)))
        veta /= veta.std()
        h = .0006 * veta
        luz, rug = .5 + .06 * veta + .03 * grande, .68 + .03 * veta
    else:
        raise ValueError(nombre)
    nx, ny = normal(h, metros)
    alto = (h - h.min()) / max(np.ptp(h), 1e-9)
    tono = np.dstack([np.full((n // 2, n // 2, 3), 128, np.uint8), a8(alto[::2, ::2])])
    return np.dstack([a8(luz), a8(rug), a8(nx * .5 + .5), a8(ny * .5 + .5)]), tono


# --- Huecos de fachada ---------------------------------------------------------------------------------------

ANCHO, ALTO = 3.2, 3.0
VERDE, BLANCO, BRONCE, GRIS, NEGRO = (38, 88, 58), (222, 222, 216), (74, 56, 44), (150, 152, 152), (28, 30, 32)
VIDRIO, PERSIANA, MADERA = (40, 48, 54), (196, 188, 168), (112, 74, 48)


class Lienzo:
    """Un modulo de fachada en metros, con el origen abajo a la izquierda."""

    def __init__(self, semilla: int):
        self.r = np.random.default_rng(semilla)
        self.color = np.zeros((M, M, 3), np.float64)
        self.mascara, self.h, self.vid = (np.zeros((M, M)) for _ in range(3))
        self.rug = np.full((M, M), .6)
        self.x, self.y = np.meshgrid((np.arange(M) + .5) / M * ANCHO, (1 - (np.arange(M) + .5) / M) * ALTO)

    def caja(self, x0, y0, x1, y1, color=None, h=None, rug=None, vid=0.0, sube=False):
        m = (self.x >= x0) & (self.x < x1) & (self.y >= y0) & (self.y < y1)
        if color is not None:
            self.color[m] = color
            self.mascara[m] = 1
            self.vid[m] = vid
        if h is not None:
            self.h[m] = np.maximum(self.h[m], h) if sube else h
        if rug is not None:
            self.rug[m] = rug
        return m

    def vidrio(self, x0, y0, x1, y1, h, tono=VIDRIO):
        m = self.caja(x0, y0, x1, y1, tono, h, .07, 1)
        t = (self.y - y0) / (y1 - y0)
        self.color[m] *= (.75 + .6 * t)[m][:, None]

    def persiana(self, x0, y0, x1, y1, h, color=PERSIANA):
        m = self.caja(x0, y0, x1, y1, color, h, .55)
        t = (self.y % .045) / .045
        self.color[m] *= (.80 + .26 * np.clip(t * 3, 0, 1))[m][:, None]
        self.h[m] += .006 * np.sin(np.pi * t[m])

    def cerco(self, x0, y0, x1, y1, g, color, h, hojas=2):
        for a in (self.caja(x0, y0, x1, y0 + g, color, h, .4), self.caja(x0, y1 - g, x1, y1, color, h, .4)):
            pass
        for k in range(hojas + 1):
            x = x0 + (x1 - x0) * k / hojas
            self.caja(max(x0, x - g / 2 - (g / 2 if k == hojas else 0)), y0, min(x1, x + g / 2 + (g / 2 if k == 0 else 0)), y1, color, h, .4)

    def ventana(self, x0, y0, x1, y1, baja=0.0, cerco=BLANCO, hojas=2, cortina=False, fondo=-.12, alfeizar=True, tono=PERSIANA):
        self.caja(x0, y0, x1, y1, (90, 84, 78), fondo)
        self.vidrio(x0 + .04, y0 + .04, x1 - .04, y1 - .04, fondo)
        if cortina:
            m = (self.x > x0 + .05) & (self.x < x1 - .05) & (self.y > y0 + .05) & (self.y < y1 - .05)
            t = .5 + .5 * np.sin(self.x * 55)
            self.color[m] = (np.array((168, 164, 154)) * (.72 + .2 * t[..., None]))[m]
        self.cerco(x0 + .02, y0 + .02, x1 - .02, y1 - .02, .055, cerco, fondo + .03, hojas)
        if baja > 0:
            self.persiana(x0 + .03, y1 - .03 - (y1 - y0 - .06) * baja, x1 - .03, y1 - .03, fondo + .05, tono)
        if alfeizar:
            self.caja(x0 - .06, y0 - .06, x1 + .06, y0, (186, 180, 168), .04, .7)

    def toldo(self, x0, y1, x1, cae, sale, color=VERDE):
        """Toldo desplegado, visto de frente: la lona cae hacia fuera."""
        m = (self.x >= x0) & (self.x < x1) & (self.y >= y1 - cae) & (self.y < y1)
        t = (y1 - self.y) / cae
        raya = 1 + .07 * np.sign(np.sin(self.x * 2 * np.pi / .32))
        self.color[m] = (np.array(color) * ((1.12 - .22 * t) * raya)[..., None])[m]
        self.mascara[m], self.vid[m], self.rug[m] = 1, 0, .85
        self.h[m] = (sale * t)[m]
        f = (self.x >= x0) & (self.x < x1) & (self.y >= y1 - cae - .10 - .02 * np.cos(self.x * 2 * np.pi / .16)) & (self.y < y1 - cae)
        self.color[f] = np.array(color) * .82
        self.mascara[f], self.vid[f], self.rug[f], self.h[f] = 1, 0, .85, sale

    def barandilla(self, x0, y0, x1, alto, color, paso=.11, h=.06):
        m = (self.x >= x0) & (self.x < x1) & (self.y >= y0) & (self.y < y0 + alto) & ((self.x - x0) % paso < .018)
        for q in (m, (self.x >= x0) & (self.x < x1) & (((self.y >= y0 + alto - .045) & (self.y < y0 + alto)) | ((self.y >= y0 + .03) & (self.y < y0 + .06)))):
            self.color[q], self.mascara[q], self.h[q], self.rug[q], self.vid[q] = color, 1, h, .5, 0

    def hondo(self, x0, y0, x1, y1, color=(70, 62, 56), h=-.5):
        """Terraza abierta: el fondo queda en sombra, mas cuanto mas arriba."""
        m = self.caja(x0, y0, x1, y1, color, h, .85)
        t = (self.y - y0) / (y1 - y0)
        self.color[m] *= (1.0 - .55 * t)[m][:, None]

    def acaba(self) -> tuple[np.ndarray, np.ndarray]:
        s = 7 * M // 512
        # sombra de contacto: lo que queda por debajo de su entorno se oscurece, sobre todo bajo los salientes
        entorno = ndimage.gaussian_filter(np.vstack([np.zeros((10 * M // 512, M)), self.h[:-10 * M // 512]]), s, mode="nearest")
        sombra = np.clip(1 - 2.2 * np.clip(entorno - self.h, 0, .28), .42, 1)
        muro = self.mascara < .5
        mas = ndimage.gaussian_filter(self.r.standard_normal((M, M)), 40 * M / 512)
        color = self.color * (1 + .10 * mas / max(mas.std(), 1e-9) * .3)[..., None]
        color = np.where(muro[..., None], 0, color * sombra[..., None])
        # alrededor de un saliente el muro tambien recibe sombra: se guarda como velo oscuro semitransparente
        velo = np.where(muro, np.clip(1 - sombra, 0, .6), 1)
        # el color se extiende bajo el borde para que los niveles lejanos no tiren a negro
        i = ndimage.distance_transform_edt(muro, return_distances=False, return_indices=True)
        cerca = ndimage.binary_dilation(~muro, iterations=3 * M // 512) & muro & (velo < .02)
        color[cerca] = color[i[0], i[1]][cerca]
        nx, ny = normal(ndimage.gaussian_filter(np.clip(self.h, -.12, .12), .8 * M / 512), ANCHO, False)
        return np.dstack([a8(color / 255), a8(velo)]), np.dstack([a8(nx * .5 + .5), a8(ny * .5 + .5), a8(self.rug), a8(self.vid)])


def hueco(nombre: str) -> tuple[np.ndarray, np.ndarray]:
    l = Lienzo(sum(map(ord, nombre)))
    v = (.85, .95, 2.35, 2.35)                   # ventana corriente de salon o dormitorio
    if nombre.startswith("ventana_nueva"):
        l.ventana(.7, .35, 1.5, 2.4, .5 if nombre.endswith("baja") else 0, GRIS, 1, tono=GRIS)
        l.ventana(1.7, .35, 2.5, 2.4, .5 if nombre.endswith("baja") else .15, GRIS, 1, tono=GRIS)
        l.barandilla(.66, .35, 1.54, .9, GRIS), l.barandilla(1.66, .35, 2.54, .9, GRIS)
    elif nombre.startswith("ventana_chica"):
        l.ventana(1.15, 1.25, 2.05, 2.35, .35)
        if nombre.endswith("aire"):
            l.caja(1.2, .42, 2.0, .98, (206, 206, 200), .3, .5)
            m = (np.hypot(l.x - 1.75, l.y - .7) < .2)
            l.color[m] = np.array((96, 98, 100)) * (.8 + .3 * (np.hypot(l.x - 1.75, l.y - .7)[m] * 60 % 1))[:, None]
    elif nombre == "ventana_reja":
        l.ventana(*v, .3)
        l.barandilla(v[0] - .05, v[1] - .02, v[2] + .05, v[3] - v[1] + .05, NEGRO, .12, .07)
    elif nombre.startswith("ventana_toldo"):
        l.ventana(*v, .1 if nombre.endswith("bajo") else 0)
        l.toldo(.72, 2.55, 2.48, 1.15 if nombre.endswith("bajo") else .7, .11)
    elif nombre.startswith("ventana"):
        q = nombre.split("_")[1]
        l.ventana(*v, 0 if q == "cortina" else int(q) / 100, cortina=q in ("cortina", "30"))
    elif nombre in ("terraza", "terraza_toldo", "terraza_ropa", "terraza_vidrio"):
        l.hondo(.12, .12, 3.08, 2.62)
        l.vidrio(.95, .15, 2.35, 2.25, -.5, (30, 36, 42))
        l.cerco(.95, .15, 2.35, 2.25, .05, BLANCO, -.47, 2)
        if nombre == "terraza_ropa":
            for k, t in enumerate(((176, 60, 52), (220, 218, 210), (70, 96, 138), (206, 178, 96))):
                l.caja(.45 + k * .58, 1.18, .45 + k * .58 + .42, 1.78 - .08 * (k % 2), t, -.1, .9)
        if nombre == "terraza_vidrio":
            m = l.caja(.1, .12, 3.1, 1.05, (112, 132, 134), .05, .08, .6)
            l.caja(.1, 1.05, 3.1, 1.10, GRIS, .06, .35)
        else:
            l.barandilla(.1, .1, 3.1, 1.0, (52, 58, 56))
        l.caja(.08, .0, 3.12, .13, (188, 178, 160), .08, .8)
        if nombre == "terraza_toldo":
            l.toldo(.16, 2.62, 3.04, 1.05, .12)
    elif nombre.startswith("terraza_cerrada"):
        tono = BRONCE if nombre.endswith("bronce") else BLANCO
        l.caja(.08, .0, 3.12, .13, (188, 178, 160), .08, .8)
        l.caja(.1, .13, 3.1, 2.62, tono, .02, .45)
        l.caja(.16, .2, 3.04, 1.0, np.array(tono) * .93, .01, .5)
        l.vidrio(.16, 1.06, 3.04, 2.56, -.03)
        if nombre.endswith("persiana"):
            l.persiana(.16, 1.5, 1.6, 2.56, -.01)
            l.persiana(1.6, 1.95, 3.04, 2.56, -.01)
        l.cerco(.14, 1.02, 3.06, 2.6, .05, tono, .02, 4)
    elif nombre == "balcon":
        l.ventana(1.0, .16, 2.2, 2.35, .25, BLANCO, 2, alfeizar=False)
        l.caja(.7, .02, 2.5, .15, (186, 178, 162), .3, .8)
        l.barandilla(.72, .15, 2.48, .95, NEGRO, .1, .28)
    elif nombre == "portal":
        l.caja(.55, 0, 2.65, 2.75, (120, 112, 104), -.25, .5)
        l.vidrio(.65, .06, 2.55, 2.2, -.25, (52, 56, 58))
        l.vidrio(.65, 2.25, 2.55, 2.68, -.25, (60, 64, 66))
        l.cerco(.6, .0, 2.6, 2.22, .07, BRONCE, -.2, 2)
        l.caja(1.68, .95, 1.72, 1.35, (206, 196, 160), -.12, .25)
        l.caja(2.72, 1.15, 2.9, 1.6, (172, 170, 164), .02, .3)
    elif nombre in ("cierre", "garaje", "nave_puerta"):
        x0, y1 = {"cierre": (.2, 2.55), "garaje": (.12, 2.45), "nave_puerta": (.1, 2.85)}[nombre]
        m = l.caja(x0, 0, ANCHO - x0, y1, {"cierre": (138, 142, 144), "garaje": (92, 104, 98), "nave_puerta": (112, 130, 150)}[nombre], -.08, .42)
        t = l.y % (.085 if nombre == "cierre" else .5) / (.085 if nombre == "cierre" else .5)
        l.h[m] += (.012 * np.sin(np.pi * t))[m]
        l.color[m] *= (.86 + .2 * np.sin(np.pi * t))[m][:, None]
        if nombre == "cierre":
            l.caja(.1, 2.55, 3.1, 2.92, (118, 112, 104), .05, .6)
    elif nombre.startswith("comercio"):
        banda = {"a": (122, 46, 42), "b": (36, 74, 104), "c": (196, 158, 74)}[nombre[-1]]
        l.caja(.06, 2.32, 3.14, 2.9, banda, .08, .5)      # banda del rotulo, sin texto: los nombres son de la fase 3
        l.caja(.1, 0, 3.1, 2.32, (92, 90, 86), -.06, .5)
        l.vidrio(.18, .45, 2.05, 2.25, -.06, (62, 66, 66))
        l.vidrio(2.15, .06, 3.02, 2.25, -.12, (50, 54, 56))
        l.cerco(.16, .42, 2.07, 2.27, .05, GRIS, -.03, 1)
        l.cerco(2.13, .03, 3.04, 2.27, .06, GRIS, -.09, 1)
        m = (l.x > .25) & (l.x < 1.98) & (l.y > .5) & (l.y < 1.35)
        t = l.r.random((9, 12))[np.clip(((l.y - .5) / .1).astype(int), 0, 8), np.clip(((l.x - .25) / .15).astype(int), 0, 11)]
        l.color[m] = (np.array((150, 132, 108)) * (.35 + .6 * t[..., None]))[m]
        if nombre.endswith("c"):
            l.toldo(.1, 2.34, 3.1, .5, .12, (150, 44, 40))
    elif nombre == "corrida":
        l.ventana(.03, 1.0, 3.17, 2.35, .2, GRIS, 3, alfeizar=False)
        l.caja(0, .92, 3.2, 1.0, (176, 170, 160), .04, .7)
    elif nombre == "aula":
        l.ventana(.2, .9, 3.0, 2.6, .25, (110, 128, 112), 3)
        l.caja(.2, 2.05, 3.0, 2.1, (110, 128, 112), -.08, .4)
    elif nombre == "nave_alta":
        l.ventana(.1, 1.9, 3.1, 2.65, 0, GRIS, 4, alfeizar=False)
    elif nombre == "rejilla":
        m = l.caja(1.2, 2.1, 2.0, 2.45, (120, 120, 116), -.02, .5)
        l.color[m] *= (.6 + .5 * (l.y % .05 > .02))[m][:, None]
    return l.acaba()


def _una(t):
    tipo, k, nombre = t
    if tipo == "superficies":
        metros = dict(SUPERFICIES)[nombre]
        a, b = de_foto(nombre) if nombre in DE_FOTO else granito() if nombre == "granito" else baldosa(metros) if nombre == "baldosa" else superficie(nombre, metros)
        Image.fromarray(a, "RGBA").save(CARPETA / f"superficies_{k:02d}.png", compress_level=1)
        Image.fromarray(b, "RGBA").save(CARPETA / f"tonos_{k:02d}.png", compress_level=1)
    else:
        a, b = hueco(nombre)
        Image.fromarray(a, "RGBA").save(CARPETA / f"huecos_{k:02d}.png", compress_level=1)
        Image.fromarray(b, "RGBA").save(CARPETA / f"huecosn_{k:02d}.png", compress_level=1)
    return nombre


def main() -> int:
    t0 = time.monotonic()
    CARPETA.mkdir(parents=True, exist_ok=True)
    tareas = [("superficies", k, n) for k, (n, _) in enumerate(SUPERFICIES)] + [("huecos", k, n) for k, n in enumerate(HUECOS)]
    tareas = [t for t in tareas if not sys.argv[1:] or t[0] in sys.argv[1:] or t[2] in sys.argv[1:]]
    with cf.ProcessPoolExecutor(6) as grupo:
        hechas = list(grupo.map(_una, tareas))
    print(f"{len(hechas)} imagenes en {CARPETA}   {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
