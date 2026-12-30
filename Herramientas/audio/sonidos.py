"""Todos los sonidos y la musica del juego, sintetizados desde cero. No hay ni una muestra ajena: solo osciladores, ruido y cuerdas calculadas.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/audio/sonidos.py [nombres]

Escribe Datos/procesados/sonido/<nombre>.wav (48 kHz, 16 bits); Herramientas/unreal/interfaz.py los mete en el juego. Las piezas salen de
un generador con semilla fija: siempre son las mismas.
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, lfilter, sosfilt, sosfiltfilt

F = 48000
SALE = Path(__file__).resolve().parents[2] / "Datos/procesados/sonido"
HECHOS = {}


def sonido(nombre, bucle=False):
    def pone(f):
        HECHOS[nombre] = (f, bucle)
        return f
    return pone


# --- Ayudas ---------------------------------------------------------------------------------------------------------

azar = lambda s: np.random.default_rng(s)
t_ = lambda d: np.arange(int(d * F)) / F
hz = lambda midi: 440.0 * 2 ** ((np.asarray(midi, float) - 69) / 12)


def filtro(x, bajo=None, alto=None, orden=2, cero=False):
    if bajo and alto:
        s = butter(orden, [bajo, min(alto, F * .49)], "band", fs=F, output="sos")
    elif bajo:
        s = butter(orden, bajo, "high", fs=F, output="sos")
    else:
        s = butter(orden, min(alto, F * .49), "low", fs=F, output="sos")
    return (sosfiltfilt if cero else sosfilt)(s, x, axis=0)


def sobre(n, a=.005, d=.1, s=.0, r=.05, dura=None):
    """Ataque, caida, sostenido y suelta, en segundos."""
    t = np.arange(n) / F
    dura = n / F - r if dura is None else dura
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    return e * np.clip((dura + r - t) / max(r, 1e-4), 0, 1)


def cierra(x, segundos=.25):
    """Funde el final con el principio para que el bucle no se note."""
    k = int(segundos * F)
    w = np.linspace(0, 1, k) if x.ndim == 1 else np.linspace(0, 1, k)[:, None]
    y = x[:-k].copy()
    y[:k] = y[:k] * np.sqrt(w) + x[-k:] * np.sqrt(1 - w)
    return y


def sala(x, dura=1.2, mezcla=.2, brillo=5000, semilla=1):
    r = azar(semilla)
    n = int(dura * F)
    cola = r.standard_normal((n, 2)) * np.exp(-np.arange(n) / F * 6.9 / dura)[:, None]
    cola = filtro(cola, 180, brillo)
    cola /= np.sqrt((cola ** 2).sum(0))
    e = x if x.ndim == 2 else np.stack([x, x], 1)
    return e * (1 - mezcla * .4) + np.stack([fftconvolve(e[:, k], cola[:, k])[:len(e)] for k in (0, 1)], 1) * mezcla


def satura(x, g=1.0):
    return np.tanh(x * g) / np.tanh(g)


def nivela(x, pico=.89):
    return x / max(np.abs(x).max(), 1e-9) * pico


class Pista:
    """Mezcla en estereo de un bucle: lo que se pasa del final vuelve al principio."""

    def __init__(self, dura):
        self.n = int(round(dura * F))
        self.x = np.zeros((self.n, 2))

    def pon(self, donde, y, vol=1.0, lado=0.0):
        i = int(round(donde * F)) % self.n
        e = y if y.ndim == 2 else np.stack([y * np.cos((lado + 1) * np.pi / 4), y * np.sin((lado + 1) * np.pi / 4)], 1) * 1.414
        while len(e):
            k = min(len(e), self.n - i)
            self.x[i:i + k] += e[:k] * vol
            e, i = e[k:], 0


# --- Instrumentos ---------------------------------------------------------------------------------------------------

_cuerdas = {}


def cuerda(midi, dura=1.6, brillo=.55, dureza=.5, semilla=0):
    """Cuerda pulsada: una linea de retardo que se va apagando (Karplus-Strong)."""
    clave = (round(float(midi), 2), round(dura, 2), brillo, dureza, semilla)
    if clave not in _cuerdas:
        f = hz(midi)
        n = F / f - .5
        k = int(n)
        frac = n - k
        r = azar(int(midi * 100) + semilla)
        e = np.zeros(int(dura * F))
        golpe = filtro(r.uniform(-1, 1, k + 40), None, 900 + 9000 * dureza)[40:]
        p = max(1, int(k * .18))                                          # donde se pulsa la cuerda
        golpe = golpe - np.roll(golpe, p) * .85
        e[:k] = golpe
        g = .9965 - .0022 * max(0, (midi - 52) / 24)
        b = brillo * .5
        a = np.zeros(k + 3)
        a[0] = 1
        for j, w in ((0, (1 - b) * (1 - frac)), (1, b * (1 - frac) + (1 - b) * frac), (2, b * frac)):
            a[k + j] -= g * w
        y = lfilter([1.0], a, e)
        y *= np.clip((dura - np.arange(len(y)) / F) / .06, 0, 1)
        _cuerdas[clave] = y / max(np.abs(y).max(), 1e-9)
    return _cuerdas[clave]


def caja_guitarra(x):
    """Lo que anade la madera."""
    y = x * .7
    for f, g, q in ((104, 1.4, 14), (212, 1.0, 26), (410, .5, 60)):
        y = y + filtro(x, f - q, f + q, 1) * g
    return y


def bombo(f0=150, f1=46, d=.32, clic=.4):
    t = t_(d + .1)
    fase = 2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t / .028)) / F
    return satura(np.sin(fase) * np.exp(-t / (d * .42)) + clic * filtro(azar(3).standard_normal(len(t)), 1800, 7000) * np.exp(-t / .004), 1.6)


def caja_r(tono=190, d=.18, aire=1.0, s=4):
    t = t_(d + .1)
    r = filtro(azar(s).standard_normal(len(t)), 1300, 9500)
    return satura(aire * r * np.exp(-t / (d * .38)) * .8 + np.sin(2 * np.pi * tono * t * (1 + .3 * np.exp(-t / .01))) * np.exp(-t / .05) * .7, 1.3)


def platillo(d=.05, s=5, bajo=7000):
    t = t_(d + .05)
    m = sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (3211, 4177, 5419, 6271, 7919, 8311))
    return filtro(m * .1 + azar(s).standard_normal(len(t)) * .5, bajo, 16000) * np.exp(-t / d)


def palma(s=0, seca=True):
    r = azar(40 + s)
    t = t_(.13)
    y = sum(filtro(r.standard_normal(len(t)), 900 + 130 * (s % 4), 3200 + 300 * (s % 3)) * np.exp(-np.maximum(t - q, 0) / (.010 if seca else .018)) * (t >= q) for q in (0, .006 + .002 * (s % 3), .013))
    return y * np.exp(-t / .035)


def cajon(grave=True, s=0):
    t = t_(.28)
    r = azar(60 + s).standard_normal(len(t))
    if grave:
        return np.sin(2 * np.pi * (72 + 40 * np.exp(-t / .02)) * t) * np.exp(-t / .075) + filtro(r, 200, 900) * np.exp(-t / .02) * .35
    return filtro(r, 700, 5200) * np.exp(-t / .032) * .9 + np.sin(2 * np.pi * 230 * t) * np.exp(-t / .03) * .4


def sierra(f, t, voces=1, des=.004, s=0):
    r = azar(s)
    y = np.zeros(len(t))
    for v in range(voces):
        q = f * (1 + des * (v - (voces - 1) / 2) / max(voces - 1, 1) * 2)
        n = min(60, int(F * .45 / np.max(q)))
        fase = 2 * np.pi * q * t + r.uniform(0, 6.28)
        y += sum(np.sin(fase * k) / k * (1 - k / (n + 1)) for k in range(1, n + 1))
    return y / max(voces, 1) * .7


def colchon(notas, dura, corte=1200, s=0, abre=0.0):
    """Acorde largo de sierras desafinadas, con el filtro que se abre despacio."""
    t = t_(dura + 1.2)
    e = np.clip(t / .7, 0, 1) * np.clip((dura + 1.2 - t) / 1.2, 0, 1)
    izq = sum(sierra(hz(n), t, 3, .006, s + 7 * k) for k, n in enumerate(notas)) / len(notas)
    der = sum(sierra(hz(n), t, 3, .007, s + 90 + 7 * k) for k, n in enumerate(notas)) / len(notas)
    x = np.stack([izq, der], 1)
    a = filtro(x, None, corte)
    if abre:
        w = np.clip(t / dura, 0, 1)[:, None] ** 2
        a = a * (1 - w) + filtro(x, None, corte * (1 + abre)) * w
    return a * e[:, None]


def bajo(midi, dura, corte=520, mugre=1.4, s=0):
    t = t_(dura + .04)
    y = sierra(hz(midi), t, 1, 0, s) * .7 + np.sin(2 * np.pi * hz(midi) * t) * .8
    y = filtro(y, None, corte)
    return satura(y * sobre(len(t), .004, dura * .7, .45, .035), mugre)


def teclas(midi, dura, fuerza=.7):
    """Piano electrico: dos operadores en FM y un poco de campana."""
    t = t_(dura + .5)
    f = hz(midi)
    m = np.sin(2 * np.pi * f * t) * np.exp(-t / .45) * (.6 + 1.7 * fuerza)
    y = np.sin(2 * np.pi * f * t + m) + .18 * fuerza * np.sin(2 * np.pi * f * 7.02 * t) * np.exp(-t / .09)
    return y * np.exp(-t / (1.5 * 220 / (f + 90))) * np.clip(t / .003, 0, 1) * np.clip((dura + .5 - t) / .4, 0, 1)


def silba(midis, tiempos, dura, vib=5.2, aspero=.10, s=0, corte=2600):
    """Voz solista: una linea que se desliza de nota en nota, entre silbido y clarinete."""
    t = t_(dura)
    f = np.interp(t, np.ravel([(a, b - .045) for a, b in tiempos]), np.repeat(midis, 2))
    amp = np.zeros(len(t))
    for a, b in tiempos:
        amp = np.maximum(amp, np.clip((t - a) / .04, 0, 1) * np.clip((b - t) / .06, 0, 1))
    f = f + .16 * np.sin(2 * np.pi * vib * t) * filtro(amp, None, 3)
    fase = 2 * np.pi * np.cumsum(hz(f)) / F
    y = np.sin(fase) + .33 * np.sin(3 * fase) + .13 * np.sin(5 * fase) + .10 * np.sin(2 * fase)
    y += aspero * filtro(azar(s).standard_normal(len(t)), 1200, 5200)
    return filtro(y, None, corte) * filtro(amp, None, 40)


# --- Musica ---------------------------------------------------------------------------------------------------------

def melodia(r, acordes, escala, base, compases, por_compas=8, denso=.62):
    """Frase por pasos dentro de la escala que cae en notas del acorde en los tiempos fuertes. Devuelve (corchea, nota, largo)."""
    notas = []
    ahora = base + 7
    motivo = [r.choice([-2, -1, -1, 1, 1, 2, 3]) for _ in range(6)]
    grados = [n for n in range(base - 5, base + 20) if (n - escala[0]) % 12 in escala[1]]
    k = 0
    while k < compases * por_compas:
        acorde = [n for n in grados if (n % 12) in acordes[(k // por_compas) % len(acordes)]]
        descansa = (k // por_compas) % 4 == 3 and k % por_compas >= por_compas // 2
        if r.random() > (0.2 if descansa else denso):
            k += 1
            continue
        if k % (por_compas // 2) == 0:
            ahora = min(acorde, key=lambda n: abs(n - ahora) + r.random())
        else:
            i = min(range(len(grados)), key=lambda q: abs(grados[q] - ahora))
            ahora = grados[int(np.clip(i + motivo[k % 6], 0, len(grados) - 1))]
        largo = int(r.choice([1, 1, 2, 2, 3]))
        notas.append((k, ahora, largo))
        k += largo
    return notas


@sonido("radio_toldo", True)
def radio_toldo():
    """Rumba de sobremesa: guitarra con ventilador, cajon, palmas y un clarinete perezoso. La menor con cadencia andaluza."""
    bpm, compases = 106, 32
    neg = 60 / bpm
    p, seco = Pista(compases * 4 * neg), Pista(compases * 4 * neg)
    r = azar(2104)
    formas = {"Am": (45, 52, 57, 60, 64, 69), "G": (43, 50, 55, 59, 62, 67), "F": (41, 48, 53, 57, 60, 65), "E": (40, 47, 52, 56, 59, 64), "Dm": (38, 45, 50, 57, 62, 65), "C": (43, 48, 52, 55, 60, 64), "Bb": (41, 46, 53, 58, 62, 65)}
    vuelta = ["Am", "Am", "G", "G", "F", "F", "E", "E"] * 2 + ["Dm", "Am", "E", "Am", "Dm", "C", "Bb", "E"] * 2
    for c in range(compases):
        a, t0 = formas[vuelta[c]], c * 4 * neg
        for k, (g, abajo) in enumerate(((1.0, 1), (0, 0), (.35, 0), (.75, 1), (0, 0), (.4, 1), (.85, 0), (.35, 1), (.9, 1), (0, 0), (.35, 0), (.7, 1), (.3, 0), (.85, 1), (.4, 0), (.6, 1))):
            if g:
                apaga = k in (2, 7, 10, 14)
                for j, n in enumerate(a if abajo else a[::-1][:4]):
                    y = cuerda(n, .16 if apaga else 1.1, .5, .35 + .4 * g, k % 3)
                    seco.pon(t0 + k * neg / 4 + j * (.006 if abajo else .005) + r.normal(0, .002), y, .10 * g * (.55 if apaga else 1), -.28)
        for k, n in ((0, a[0]), (1.5, a[0] + 7), (2, a[0]), (3, a[0] + 12), (3.5, a[0] + 7)):
            p.pon(t0 + k * neg, bajo(n - 12 if n > 47 else n, neg * .5, 420, 1.1), .30)
        for k, g, h in ((0, 1, 1), (1.5, .6, 1), (2, .9, 1), (1, .8, 0), (3, .9, 0), (2.75, .35, 0), (3.5, .45, 0), (.75, .3, 0)):
            p.pon(t0 + k * neg + r.normal(0, .003), cajon(h == 1, int(k * 4) % 5), .34 * g, .1)
        if c >= 4:
            for k in (1, 1.5, 3, 3.5, 2.75) if c % 2 else (1, 3, 3.5):
                for q in range(2):
                    p.pon(t0 + k * neg + r.normal(0, .005), palma(int(k * 4) + q * 3 + c % 3), .16, .55 - 1.0 * q)
    tonos = {"Am": (9, 0, 4), "G": (7, 11, 2), "F": (5, 9, 0), "E": (4, 8, 11), "Dm": (2, 5, 9), "C": (0, 4, 7), "Bb": (10, 2, 5)}
    for ini, sem in ((4, 5), (16, 11), (24, 12)):
        fr = melodia(azar(sem), [tonos[x] for x in vuelta[ini:ini + 8]], (57, (0, 2, 3, 5, 7, 8, 11)), 57, 8, 8, .55)
        y = silba([n + 12 for _, n, _ in fr], [(k * neg / 2 + .02, (k + g) * neg / 2) for k, _, g in fr], 8 * 4 * neg, 5.0, .06, sem)
        p.pon(ini * 4 * neg, sala(y, 1.6, .35), .13, .22)
    seco.x = np.stack([caja_guitarra(seco.x[:, 0]), caja_guitarra(seco.x[:, 1])], 1)
    return satura(np.roll(sala(np.vstack([p.x + seco.x * 1.1] * 2), 1.1, .16), 0, 0)[p.n:], 1.1)


@sonido("radio_suburbana", True)
def radio_suburbana():
    """Electronica de extrarradio a 124: bombo recto, bajo que insiste y un arpegio que se abre y se cierra. Re menor."""
    bpm, compases = 124, 32
    neg = 60 / bpm
    p, aire = Pista(compases * 4 * neg), Pista(compases * 4 * neg)
    acordes = [(50, 57, 60, 65), (46, 53, 57, 62), (53, 57, 60, 64), (48, 55, 58, 64)]
    r = azar(873)
    for c in range(compases):
        t0, a = c * 4 * neg, acordes[(c // 2) % 4]
        lleno = c >= 8 and not 20 <= c < 24
        for k in range(4):
            if c >= 4 and not 22 <= c < 24:
                p.pon(t0 + k * neg, bombo(170, 47, .30, .5), .62)
            p.pon(t0 + (k + .5) * neg, platillo(.045, 5 + k), .20 if lleno else .10, .15)
            if lleno:
                for q in (.25, .75):
                    p.pon(t0 + (k + q) * neg, platillo(.018, 9 + k, 8500), .10, -.3)
        if lleno:
            for k in (1, 3):
                p.pon(t0 + k * neg, sala(np.r_[palma(1, False) + palma(6, False), np.zeros(9000)], .5, .4), .30)
        for k in range(16):
            if k % 4 == 0 and c >= 4:
                continue
            n = a[0] - 12 + (12 if k in (3, 11) else 0) + (7 if k == 14 else 0)
            abre = 300 + 900 * (.5 - .5 * np.cos(2 * np.pi * (c * 16 + k) / (16 * 16)))
            p.pon(t0 + k * neg / 4, bajo(n, neg * .20, round(abre, -1), 1.8), .27)
        abre = 700 + 3600 * (.5 - .5 * np.cos(2 * np.pi * c / 16))
        for k in range(16):
            n = (a + tuple(x + 12 for x in a))[(k * 3 + c % 2) % 8] + 12
            if k % 8 == 7 and r.random() < .5:
                continue
            t = t_(.32)
            y = filtro(sierra(hz(n), t, 2, .005, k), None, round(abre, -1)) * sobre(len(t), .003, .09, .0, .05)
            for eco, g in ((0, 1), (3, .42), (6, .2)):
                aire.pon(t0 + (k + eco) * neg / 4, y, .16 * g * (1 if lleno else .7), -.6 if (k + eco) % 2 else .6)
        if c % 2 == 0:
            aire.pon(t0, colchon([x + 12 for x in a], 8 * neg, 900, c, 1.4), .30)
    t = np.arange(p.n) / F
    hunde = 1 - .62 * np.exp(-((t % neg) / .11)) * ((t // (4 * neg)) >= 4)
    x = p.x + sala(np.vstack([aire.x] * 2), 1.8, .30)[p.n:] * hunde[:, None]
    return satura(x, 1.25)


@sonido("radio_azotea", True)
def radio_azotea():
    """Noche en la azotea a 82: piano electrico, bateria blanda, bajo redondo y polvo de vinilo. Fa mayor con septimas."""
    bpm, compases = 82, 24
    neg = 60 / bpm
    p = Pista(compases * 4 * neg)
    r = azar(58)
    vuelta = [(41, 57, 60, 64, 67), (40, 55, 59, 62, 67), (45, 55, 60, 64, 67), (38, 53, 57, 60, 64), (43, 53, 58, 62, 69), (48, 52, 58, 62, 69), (41, 57, 60, 64, 67), (48, 53, 58, 62, 67)]
    for c in range(compases):
        t0, a = c * 4 * neg, vuelta[c % 8]
        for k, g in ((0, 1), (1.66, .6), (2.5, .75)):
            for j, n in enumerate(a[1:]):
                p.pon(t0 + k * neg + j * .012 + r.normal(0, .004), teclas(n, neg * 1.3, .5 * g), .115 * g, -.35 + .22 * j)
        for k, n, d in ((0, a[0], 1.4), (1.66, a[0] + 7, .5), (2.5, a[0] + 12, .9), (3.66, a[0] + 7, .3)):
            t = t_(d * neg + .1)
            p.pon(t0 + k * neg, np.sin(2 * np.pi * hz(n) * t + .5 * np.sin(2 * np.pi * hz(n) * t)) * sobre(len(t), .01, .8, .4, .09), .34)
        if c >= 2:
            for k, g in ((0, 1), (2.5, .7), (1.66, .35)):
                p.pon(t0 + k * neg, bombo(120, 50, .24, .12), .50 * g)
            for k in (1, 3):
                p.pon(t0 + k * neg + .012, filtro(caja_r(180, .16, .8), None, 5200), .26, .08)
            for k in range(8):
                p.pon(t0 + (k / 2 + (.09 if k % 2 else 0)) * neg, platillo(.03, k, 6500), .055 if k % 2 else .085, .3)
    tonos = [(5, 9, 0, 4), (4, 7, 11, 2), (9, 0, 4, 7), (2, 5, 9, 0), (7, 10, 2, 5), (0, 4, 7, 10), (5, 9, 0, 4), (0, 5, 7, 10)]
    for ini, sem in ((8, 31), (16, 44)):
        fr = melodia(azar(sem), tonos, (53, (0, 2, 4, 5, 7, 9, 11)), 60, 8, 8, .48)
        y = silba([n + 12 for _, n, _ in fr], [(k * neg / 2 + .05, (k + g) * neg / 2 + .02) for k, _, g in fr], 8 * 4 * neg, 4.6, .14, sem, 1900)
        p.pon(ini * 4 * neg, sala(y, 2.4, .5), .105, -.15)
    polvo = filtro((r.random(p.n) > .99985) * r.uniform(-1, 1, p.n), 900, 6000) * 1.6 + filtro(r.standard_normal(p.n), 400, 3500) * .005
    x = sala(np.vstack([p.x] * 2), 1.7, .22)[p.n:] + polvo[:, None]
    return satura(filtro(x, None, 9500), 1.1)


@sonido("tema", True)
def tema():
    """El de la portada: una guitarra que pregunta, un colchon que contesta y el barrio que va llegando. Re dorico, a 92."""
    bpm, compases = 92, 24
    neg = 60 / bpm
    p, g_ = Pista(compases * 4 * neg), Pista(compases * 4 * neg)
    vuelta = [(38, 50, 57, 62, 65), (43, 50, 55, 59, 65), (36, 52, 55, 60, 64), (45, 52, 57, 60, 64)]
    r = azar(28044)
    punteo = (1, 3, 2, 4, 3, 2, 4, 3)
    for c in range(compases):
        t0, a = c * 4 * neg, vuelta[c % 4]
        for k, j in enumerate(punteo):
            g_.pon(t0 + k * neg / 2 + r.normal(0, .004), cuerda(a[j] + (12 if k == 5 and c % 2 else 0), 2.0, .5, .5, k % 2), .23 if k % 2 == 0 else .17, -.25 + .06 * j)
        g_.pon(t0, cuerda(a[0] + 12 if a[0] < 40 else a[0], 2.6, .55, .3), .26, -.1)
        if c % 2 == 0:
            p.pon(t0, colchon([a[1], a[2], a[3] + 0, a[4] + 12], 8 * neg, 700, c, 1.8), .26)
        if c >= 8:
            for k in (0, 1.5, 2.5):
                p.pon(t0 + k * neg, bajo(a[0], neg * .8, 300, 1.0), .32)
            for k, h, v in ((0, True, 1), (1, False, .7), (2.5, True, .8), (3, False, .9), (3.75, False, .35)):
                p.pon(t0 + k * neg, cajon(h, int(k) % 5), .36 * v)
        if c >= 16:
            for k in range(4):
                p.pon(t0 + (k + .5) * neg, palma(k + c % 3), .13, .5 if k % 2 else -.5)
    fr = melodia(azar(19), [(2, 5, 9), (7, 11, 2), (0, 4, 7), (9, 0, 4)], (50, (0, 2, 3, 5, 7, 9, 10)), 62, 8, 8, .5)
    for ini in (8, 16):
        y = silba([n + 12 for _, n, _ in fr], [(k * neg / 2 + .02, (k + g) * neg / 2) for k, _, g in fr], 8 * 4 * neg, 5, .08, ini)
        p.pon(ini * 4 * neg, sala(y, 2.2, .45), .12, .2)
    g_.x = np.stack([caja_guitarra(g_.x[:, 0]), caja_guitarra(g_.x[:, 1])], 1)
    return satura(sala(np.vstack([p.x + g_.x] * 2), 2.0, .26)[p.n:], 1.1)


@sonido("trailer")
def trailer():
    """La del trailer, 76 segundos: guitarra sola, entra el barrio, se para, arranca del todo y acaba en seco. Mi menor, a 118."""
    bpm = 118
    neg = 60 / bpm
    comp = 4 * neg
    p, g_, aire = (Pista(82) for _ in range(3))
    r = azar(1976)
    vuelta = [(40, 52, 55, 59, 64), (36, 52, 55, 60, 64), (43, 50, 55, 59, 62), (38, 50, 54, 57, 62)]
    ras = ((1.0, 1), (0, 0), (.4, 0), (.8, 1), (0, 0), (.5, 0), (.9, 1), (.4, 0), (0, 0), (.8, 1), (.4, 0), (0, 0), (1.0, 1), (0, 0), (.7, 1), (.5, 0))
    for c in range(34):
        t0, a = c * comp, vuelta[c % 4]
        suave, medio, lleno, hueco = c < 8, 8 <= c < 16, 18 <= c < 33, 16 <= c < 18
        if c == 33:
            break
        if suave or hueco:                                                  # punteo
            for k, j in enumerate((0, 2, 3, 4, 2, 3, 4, 3)):
                g_.pon(t0 + k * neg / 2 + r.normal(0, .004), cuerda(a[j] + (12 if j == 4 and c % 4 == 3 else 0), 2.2, .5, .55, k % 2), .30 if j == 0 else .22, -.3 + .15 * j)
        else:                                                               # rasgueo, con golpes apagados
            for k, (g, abajo) in enumerate(ras):
                if g:
                    for q, n in enumerate(a if abajo else a[::-1][:3]):
                        g_.pon(t0 + k * neg / 4 + q * .006 + r.normal(0, .002), cuerda(n, .15 if k in (2, 7, 10) else .9, .5, .45 + .4 * g, k % 3), .105 * g, -.3)
        if c >= 4 and c % 2 == 0:
            aire.pon(t0, colchon([a[1], a[2] + 12, a[4]], 2 * comp, 600 if suave else 1100, c, 1.6), .20 if suave else .24)
        if c == 7 or c == 17:                                               # redoble que sube
            for k in range(16):
                p.pon(t0 + k * neg / 4, cajon(k % 4 == 0, k % 5), .10 + .022 * k, .2)
        if medio or lleno:
            for k, h, v in ((0, 1, 1), (.75, 0, .35), (1, 0, .8), (1.5, 1, .6), (2, 1, .9), (2.75, 0, .4), (3, 0, .9), (3.5, 0, .5)):
                p.pon(t0 + k * neg + r.normal(0, .003), cajon(bool(h), int(k * 4) % 5), .38 * v, .1)
            for k in (1, 3, 3.5) if c % 2 else (1, 2.5, 3):
                for q in range(3):
                    p.pon(t0 + k * neg + r.normal(0, .006), palma(int(k * 4) + q * 3), .20, .7 - .7 * q)
            for k, n, d in ((0, 0, .9), (1.5, 7, .4), (2, 0, .6), (3, 12, .4), (3.5, 7, .4)):
                b = a[0] if a[0] >= 40 else a[0] + 12
                p.pon(t0 + k * neg, bajo(b - 12 + n, neg * d, 420 if medio else 760, 1.5), .30)
        if lleno:
            for k in range(4):
                p.pon(t0 + k * neg, bombo(160, 46, .30, .45), .52)
                p.pon(t0 + (k + .5) * neg, platillo(.05, 5 + k), .15, .25)
                p.pon(t0 + (k + .25) * neg, platillo(.02, 9 + k, 8500), .07, -.35)
                p.pon(t0 + (k + .75) * neg, platillo(.02, 13 + k, 8500), .09, -.35)
            for k in range(16):
                if (k * 5) % 16 < 7:
                    t = t_(.3)
                    n = (a + tuple(q + 12 for q in a[1:]))[(k * 3) % 9] + 12
                    aire.pon(t0 + k * neg / 4, filtro(sierra(hz(n), t, 2, .005, k), None, 1400 + 90 * (c - 18)) * sobre(len(t), .003, .09, 0, .05), .15, -.6 if k % 2 else .6)
            if c in (18, 26):
                t = t_(2.6)
                aire.pon(t0, filtro(r.standard_normal(len(t)), 2600, 14000) * np.exp(-t / .7), .22)
    escala = (52, (0, 2, 3, 5, 7, 8, 10))
    tonos = [(4, 7, 11), (0, 4, 7), (7, 11, 2), (2, 6, 9)]
    for ini, sem in ((8, 63), (18, 63), (26, 71)):
        fr = melodia(azar(sem), tonos, escala, 64, 8 if ini < 26 else 7, 8, .58)
        y = silba([n + 12 for _, n, _ in fr], [(k * neg / 2 + .015, (k + g) * neg / 2) for k, _, g in fr], 8 * comp, 5.2, .08, sem, 3000)
        p.pon(ini * comp, sala(y, 1.8, .35), .15, .15)
        if ini > 8:
            p.pon(ini * comp, sala(silba([n for _, n, _ in fr], [(k * neg / 2 + .015, (k + g) * neg / 2) for k, _, g in fr], 8 * comp, 5.0, .05, sem + 1, 1800), 1.8, .35), .10, -.25)
    fin = 33 * comp                                                          # acorde final, golpe y cola
    for q, n in enumerate((40, 47, 52, 56, 59, 64)):
        g_.pon(fin + q * .012, cuerda(n, 4.5, .6, .8), .34, -.2 + .08 * q)
    p.pon(fin, bombo(150, 40, .6, .5), .75)
    p.pon(fin, palma(2) + palma(5), .45)
    p.pon(fin, bajo(28 + 12, 1.6, 300, 1.2), .34)
    g_.x = np.stack([caja_guitarra(g_.x[:, 0]), caja_guitarra(g_.x[:, 1])], 1)
    y = satura(sala(p.x + g_.x * 1.05 + aire.x, 1.7, .22), 1.25)[:int((fin + 7.5) * F)]
    return y * np.clip((fin + 7.4 - np.arange(len(y)) / F) / 3.5, 0, 1)[:, None]


# --- Motores y ruedas -----------------------------------------------------------------------------------------------

def _motor(f0, ciclos, cil, s, aspero, corte, dura=2.0):
    """Explosiones de cada cilindro, todas algo distintas, que se repiten sin costura."""
    r = azar(s)
    n = int(dura * F)
    t = np.arange(n) / F
    vueltas = int(round(f0 / cil * dura))                                    # vueltas enteras en el bucle
    fase = (t * vueltas * cil / dura)
    cual = fase.astype(int)
    fuerza = np.tile(r.uniform(.75, 1.0, cil), vueltas)[cual % (vueltas * cil)] * r.uniform(.93, 1.07, vueltas * cil)[cual % (vueltas * cil)]
    u = fase % 1
    y = fuerza * (np.exp(-u * 7) * np.sin(2 * np.pi * u * 2.2) + .45 * np.exp(-u * 12) * np.sin(2 * np.pi * u * 6.1))
    ruido = np.tile(r.standard_normal(n), 3)
    ruido = filtro(ruido, 250, corte, 1)[n:2 * n]
    y = np.tile(y + aspero * ruido * (.35 + .65 * np.exp(-u * 4)), 3)
    y = filtro(y, 38, corte)[n:2 * n]
    return satura(nivela(y, 1.0), 1.5)


@sonido("motor", True)
def motor():
    return _motor(62, 2, 4, 8, .30, 2200)


@sonido("motor_moto", True)
def motor_moto():
    """Un cilindro grande: pocas explosiones, muy marcadas, con el eco corto del escape."""
    y = _motor(27, 1, 1, 21, .34, 3000)
    eco = int(.0042 * F)
    return satura(nivela(y + .45 * np.roll(y, eco) - .25 * np.roll(y, 2 * eco), 1.0), 1.7)


@sonido("motor_avion", True)
def motor_avion():
    y = _motor(78, 2, 4, 18, .42, 2600)
    t = np.arange(len(y)) / F
    return y * (1 + .22 * np.sin(2 * np.pi * 39 * t)) + .25 * np.sin(2 * np.pi * 78 * t + 1.2 * np.sin(2 * np.pi * 39 * t))


@sonido("derrape", True)
def derrape():
    t = t_(1.75)
    r = azar(14)
    baila = filtro(r.standard_normal(len(t)), None, 9) * 60
    f = 930 + 120 * baila / max(np.abs(baila).max(), 1e-9)
    fase = 2 * np.pi * np.cumsum(f) / F
    y = sum(np.sin(fase * k + r.uniform(0, 6)) / k for k in (1, 1.51, 2.02, 3.1)) * (.75 + .25 * filtro(r.standard_normal(len(t)), None, 30) * 6)
    return cierra(filtro(y * .55 + filtro(r.standard_normal(len(t)), 700, 3600) * .7, 380, 5200), .25)


@sonido("ruedas")
def ruedas():
    t = t_(.7)
    r = azar(15)
    y = filtro(r.standard_normal(len(t)), 800, 4200) * np.exp(-t / .10) + np.sin(2 * np.pi * np.cumsum(1250 - 500 * t) / F) * np.exp(-t / .07) * .7
    return y + bombo(90, 42, .22, 0)[:len(t)].repeat(1) if len(t) <= len(bombo(90, 42, .22, 0)) else y + np.r_[bombo(90, 42, .22, 0), np.zeros(len(t) - len(bombo(90, 42, .22, 0)))] * .7


@sonido("sirena", True)
def sirena():
    """Dos notas que suben y bajan sin llegar a pararse."""
    d = 1.44
    t = np.arange(int(d * F)) / F
    f = 690 + 210 * np.tanh(3.2 * np.sin(2 * np.pi * t / d))
    f *= round(f.mean() * d) / (f.mean() * d)
    fase = 2 * np.pi * np.cumsum(f) / F
    return filtro(np.tile(satura(np.sin(fase) + .4 * np.sin(2 * fase) + .28 * np.sin(3 * fase), 1.8), 3), 420, 3800)[len(t):2 * len(t)]


@sonido("claxon")
def claxon():
    t = t_(.55)
    y = sum(satura(np.sin(2 * np.pi * f * t) + .5 * np.sin(4 * np.pi * f * t), 2.5) for f in (408, 512))
    return filtro(y, 300, 4500) * sobre(len(t), .012, 9, 1, .05)


@sonido("choque")
def choque():
    t = t_(1.1)
    r = azar(21)
    y = filtro(r.standard_normal(len(t)), 90, 2600) * np.exp(-t / .07) * 1.5
    for k in range(16):                                                       # chapa: resonancias que no casan
        f = r.uniform(280, 4200)
        y += np.sin(2 * np.pi * f * t + r.uniform(0, 6)) * np.exp(-t / r.uniform(.03, .22)) * r.uniform(.1, .35)
    for q in r.uniform(.05, .5, 22):                                          # cristales
        i = int(q * F)
        u = t[:len(t) - i]
        y[i:] += np.sin(2 * np.pi * r.uniform(3200, 9000) * u) * np.exp(-u / .018) * .22 * np.exp(-q * 3)
    return sala(satura(y, 1.6), .8, .18)[:, 0]


@sonido("puerta")
def puerta():
    t = t_(.45)
    r = azar(22)
    return filtro(r.standard_normal(len(t)), 60, 900) * np.exp(-t / .035) * 1.6 + np.sin(2 * np.pi * 74 * t) * np.exp(-t / .06) + filtro(r.standard_normal(len(t)), 1500, 5000) * np.exp(-np.maximum(t - .012, 0) / .008) * (t > .012) * .5


@sonido("tren", True)
def tren():
    """Rodar de un tren: ruido grave, zumbido del motor y las ruedas al pasar cada junta del carril."""
    d = 3.2
    r = azar(24)
    n = int((d + .4) * F)
    t = np.arange(n) / F
    y = filtro(r.standard_normal(n), 45, 420) * .9 + filtro(r.standard_normal(n), 900, 3200) * .10
    y = cierra(y, .4)[:int(d * F)]
    t = np.arange(len(y)) / F
    y = y / np.abs(y).max() + .10 * np.sin(2 * np.pi * 320 * t) * (1 + .3 * np.sin(2 * np.pi * 5 * t)) + .06 * np.sin(2 * np.pi * 475 * t)
    p = Pista(d)
    p.x += y[:p.n, None] * .5
    u = t_(.14)
    clac = filtro(r.standard_normal(len(u)), 300, 2600) * np.exp(-u / .016) + .9 * np.sin(2 * np.pi * 92 * u) * np.exp(-u / .035)
    for bogie in (0, 1.6):
        for q, v in ((0, 1), (.125, .85), (.66, .9), (.785, .75)):
            p.pon(bogie + q, clac, .42 * v, 0)
    return p.x


@sonido("tren_aviso")
def tren_aviso():
    """Tres toques de campana y el aire de las puertas."""
    t = t_(2.6)
    r = azar(25)
    y = np.zeros(len(t))
    for k, f in enumerate((784, 988, 784)):
        i = int(k * .27 * F)
        u = t[:len(t) - i]
        y[i:] += (np.sin(2 * np.pi * f * u) + .35 * np.sin(2 * np.pi * f * 2.76 * u) * np.exp(-u / .05)) * np.exp(-u / .22) * np.minimum(1, u / .004)
    q = np.clip(t - 1.05, 0, None)
    y += filtro(r.standard_normal(len(t)), 1400, 7000) * (t > 1.05) * np.minimum(1, q / .03) * np.exp(-q / .30) * .5
    q = np.clip(t - 1.9, 0, None)
    y += (filtro(r.standard_normal(len(t)), 90, 900) * 1.6 + np.sin(2 * np.pi * 82 * t)) * (t > 1.9) * np.exp(-q / .05)
    return sala(y, .9, .2)[:, 0]


# --- Pelea ----------------------------------------------------------------------------------------------------------

def _tiro(s, cuerpo, corte, cola, d=1.5):
    t = t_(d)
    r = azar(s)
    y = filtro(r.standard_normal(len(t)), None, corte) * np.exp(-t / cuerpo) * 2.2
    y += np.sin(2 * np.pi * np.cumsum(60 + 170 * np.exp(-t / .018)) / F) * np.exp(-t / .05) * 1.4
    y += filtro(r.standard_normal(len(t)), 120, 1500) * np.exp(-t / cola) * .16
    for q, g in ((.11, .13), (.19, .09), (.31, .06)):                         # rebota en las fachadas
        i = int(q * F)
        y[i:] += filtro(y[:-i], None, 1800) * g
    return satura(y, 2.6)


@sonido("pistola")
def pistola():
    return _tiro(31, .030, 7000, .30)


@sonido("fusil")
def fusil():
    return _tiro(32, .042, 5200, .42)


@sonido("recarga")
def recarga():
    t = t_(.9)
    r = azar(33)
    y = np.zeros(len(t))
    for q, f, g in ((.04, 2100, .8), (.30, 1500, .9), (.34, 2600, .6), (.62, 1900, 1.0), (.68, 3100, .7)):
        i = int(q * F)
        u = t[:len(t) - i]
        y[i:] += (filtro(r.standard_normal(len(u)), f * .6, f * 2) * np.exp(-u / .009) + .3 * np.sin(2 * np.pi * f * u) * np.exp(-u / .02)) * g
    return y


@sonido("golpe")
def golpe():
    t = t_(.3)
    r = azar(34)
    return satura(np.sin(2 * np.pi * np.cumsum(70 + 120 * np.exp(-t / .012)) / F) * np.exp(-t / .045) * 1.4 + filtro(r.standard_normal(len(t)), 300, 2600) * np.exp(-t / .016), 1.5)


@sonido("explosion")
def explosion():
    t = t_(3.2)
    r = azar(35)
    y = filtro(r.standard_normal(len(t)), None, 900) * np.exp(-t / .42) * 3 + filtro(r.standard_normal(len(t)), None, 160) * np.exp(-t / .95) * 7
    y += np.sin(2 * np.pi * np.cumsum(32 + 70 * np.exp(-t / .08)) / F) * np.exp(-t / .5) * 1.6 + filtro(r.standard_normal(len(t)), 900, 6000) * np.exp(-t / .05)
    return sala(satura(y, 1.8), 2.2, .25, 2200)[:, 0]


@sonido("pisada")
def pisada():
    t = t_(.16)
    r = azar(36)
    return filtro(r.standard_normal(len(t)), 140, 1500) * np.exp(-t / .018) + filtro(r.standard_normal(len(t)), 1800, 5200) * np.exp(-np.abs(t - .03) / .012) * .22


@sonido("tela")
def tela():
    t = t_(1.1)
    r = azar(37)
    bate = np.abs(np.sin(2 * np.pi * (9 - 5 * t) * t)) ** 3
    return filtro(r.standard_normal(len(t)), 180, 2400) * (np.exp(-t / .05) * 1.6 + bate * np.exp(-t / .38))


# --- Menus y encargos: guitarra y ceramica --------------------------------------------------------------------------

def _tin(f, d=.5, g=1.0):
    """Azulejo que se roza."""
    t = t_(d)
    return g * sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t / (d * q)) * a for k, q, a in ((1, .30, 1), (2.76, .14, .45), (5.4, .06, .25)))


def _pone(d, lista):
    y = np.zeros(int(d * F))
    for q, x, g in lista:
        i = int(q * F)
        k = min(len(x), len(y) - i)
        y[i:i + k] += x[:k] * g
    return y


@sonido("elige")
def elige():
    return _tin(1180, .16)


@sonido("menu")
def menu():
    return _pone(.45, [(0, _tin(780, .3), .8), (.05, _tin(1170, .3), .6)])


@sonido("cambio")
def cambio():
    t = t_(.75)
    r = azar(41)
    v = np.clip(t / .32, 0, 1) * np.exp(-np.maximum(t - .32, 0) / .10)
    y = sum(filtro(r.standard_normal(len(t)), f, f * 1.7) * np.exp(-((t - q) / .12) ** 2) for f, q in ((350, .12), (700, .22), (1400, .31), (2800, .38)))
    return _pone(.8, [(0, y * v, 1.3), (.33, cuerda(50, .45, .4, .6), .5), (.33, cuerda(57, .45, .4, .6), .4)])


@sonido("caja")
def caja():
    return _pone(.8, [(0, _tin(2090, .5), .7), (.07, _tin(2790, .6), .8), (0, puerta() * .3, .3)])


@sonido("encargo")
def encargo():
    y = _pone(2.4, [(.03 * k, cuerda(n, 2.2, .5, .7), .5) for k, n in enumerate((38, 45, 50, 53, 57, 62))] + [(.42, cajon(True), .7), (.60, cajon(False), .5), (.66, cajon(False, 1), .6)])
    return sala(caja_guitarra(y), 1.4, .25)


@sonido("paso")
def paso():
    return _pone(.8, [(0, cuerda(69, .7, .5, .7), .6), (.09, cuerda(74, .7, .5, .7), .6), (.09, _tin(1174, .5), .25)])


@sonido("cumplido")
def cumplido():
    """Remate: cuatro rasgueos que suben y un acorde abierto."""
    r = [(.0, (50, 57, 62, 65)), (.17, (52, 57, 60, 64)), (.34, (55, 59, 62, 67)), (.62, (45, 52, 57, 61, 64, 69))]
    l = [(q + .011 * j, cuerda(n, 2.6 if q > .5 else .5, .55, .75), .42) for q, a in r for j, n in enumerate(a)]
    l += [(q, palma(k), .55) for k, q in enumerate((0, .17, .34, .62, .80, .89))] + [(q, cajon(True), .8) for q in (0, .34, .62)]
    return sala(caja_guitarra(_pone(3.4, l)), 1.5, .25)


@sonido("torcido")
def torcido():
    l = [(.0, cuerda(57, .9, .35, .3), .6), (.26, cuerda(56, .9, .35, .3), .6), (.52, cuerda(55, 1.8, .35, .25), .7), (.52, cuerda(43, 1.8, .35, .25), .7), (.52, cajon(True), .9)]
    return sala(caja_guitarra(_pone(2.6, l)), 1.6, .3)


@sonido("azulejo")
def azulejo():
    return sala(_pone(1.6, [(.08 * k, _tin(f, .9), .6) for k, f in enumerate((880, 1109, 1319, 1760, 2217))]), 1.2, .3)


# --- El barrio de fondo ---------------------------------------------------------------------------------------------

@sonido("ambiente_dia", True)
def ambiente_dia():
    """Trafico lejano, gorriones y, de vez en cuando, una paloma."""
    d = 24
    r = azar(51)
    p = Pista(d)
    n = int((d + 1) * F)
    rumor = np.stack([filtro(r.standard_normal(n), 40, 420, 1) for _ in range(2)], 1) * (1 + .5 * filtro(r.standard_normal(n), None, .25)[:, None] * 40)
    p.x += cierra(rumor, 1.0)[:p.n] * .22
    for _ in range(46):
        q, lado, f0 = r.uniform(0, d), r.uniform(-.9, .9), r.uniform(2900, 4700)
        for k in range(r.integers(1, 6)):
            t = t_(r.uniform(.035, .085))
            u = t / t[-1]
            y = np.sin(2 * np.pi * np.cumsum(f0 * (1 + r.uniform(-.25, .35) * u + .12 * np.sin(np.pi * u))) / F) * np.sin(np.pi * u) ** 1.5
            p.pon(q + k * r.uniform(.09, .15), y, r.uniform(.008, .035), lado)
    for q in (5.2, 16.4):
        for k, (dur, f) in enumerate(((.28, 470), (.5, 520), (.34, 480))):
            t = t_(dur)
            p.pon(q + k * .55, np.sin(2 * np.pi * f * t + .6 * np.sin(2 * np.pi * 24 * t)) * np.sin(np.pi * t / dur) ** 2, .022, -.5)
    return sala(p.x, 1.2, .2)


@sonido("ambiente_noche", True)
def ambiente_noche():
    d = 18
    r = azar(52)
    p = Pista(d)
    n = int((d + 1) * F)
    p.x += cierra(np.stack([filtro(r.standard_normal(n), 35, 260, 1) for _ in range(2)], 1), 1.0)[:p.n] * .20
    for g, (f, ritmo, lado) in enumerate(((4310, .62, -.6), (4720, .75, .5), (3950, .9, .05))):   # grillos
        for q in np.arange(0, d, d / round(d / ritmo)):
            for k in range(3):
                t = t_(.032)
                p.pon(q + k * .045 + r.normal(0, .003), np.sin(2 * np.pi * f * t) * np.sin(np.pi * t / t[-1]) ** 2, .020 / (1 + g * .4), lado)
    return p.x


@sonido("lluvia", True)
def lluvia():
    d = 10
    r = azar(53)
    n = int((d + 1) * F)
    y = np.stack([filtro(r.standard_normal(n), 500, 9000, 1) * .5 + filtro(r.standard_normal(n), 120, 700, 1) * .5 for _ in range(2)], 1)
    p = Pista(d)
    p.x += cierra(y, 1.0)[:p.n] * .34
    for _ in range(900):
        t = t_(.02)
        f = r.uniform(900, 5200)
        p.pon(r.uniform(0, d), np.sin(2 * np.pi * f * t * (1 + 8 * t)) * np.exp(-t / .005), r.uniform(.01, .05), r.uniform(-1, 1))
    return p.x


# --------------------------------------------------------------------------------------------------------------------

def hace(nombre: str) -> str:
    t0 = time.monotonic()
    f, bucle = HECHOS[nombre]
    x = np.asarray(f(), float)
    if not np.isfinite(x).all():
        raise ValueError(f"{nombre}: hay valores que no son numeros")
    x = x - x.mean(0)
    x = nivela(x, .86 if bucle else .92)
    if not bucle:                                         # que no empiece ni acabe de golpe
        k = 240
        w = np.linspace(0, 1, k)
        x[-k:] = (x[-k:].T * w[::-1]).T
    wavfile.write(SALE / f"{nombre}.wav", F, np.int16(x * 32767))
    rms = 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)
    salto = np.abs(x[0] - x[-1]).max() if bucle else 0
    return f"{nombre:17} {len(x) / F:6.2f} s  {'estereo' if x.ndim == 2 else 'mono   '}  {rms:6.1f} dB  {'bucle, salto %.3f' % salto if bucle else ''}  {time.monotonic() - t0:.1f} s"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    SALE.mkdir(parents=True, exist_ok=True)
    cuales = sys.argv[1:] or list(HECHOS)
    cuales.sort(key=lambda n: not n.startswith(("radio", "tema")))
    with ProcessPoolExecutor(6) as pool:
        for r in pool.map(hace, cuales):
            print(r, flush=True)
    (SALE / "bucles.txt").write_text("\n".join(n for n, (_, b) in HECHOS.items() if b) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
