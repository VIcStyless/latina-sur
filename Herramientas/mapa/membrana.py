"""Superficie que pasa por las alturas conocidas y une lo demas como una membrana tensa, sin atravesar los muros.

Cada pixel esta unido a sus cuatro vecinos. Un muro entre dos pixeles corta el enlace: la altura de un lado no se mezcla con la del
otro y el escalon queda limpio. Lo que se sabe entra con un peso: mucho lo medido, poco lo dibujado a mano en la cartografia.
Se resuelve por escalas, de lo grueso a lo fino, con gradiente conjugado en cada una.
"""
from __future__ import annotations

import concurrent.futures as cf

import numpy as np
import shapely

VUELTAS = (22, 30, 40, 50, 60)                   # por escala, de 50 cm a 8 m
LADO, SOLAPE = 1024, 64                          # bloques que se resuelven por separado, en pixeles


def cortes(lineas: np.ndarray, forma: tuple[int, int], t) -> tuple[np.ndarray, np.ndarray]:
    """Enlaces que cruza alguna linea: con el pixel de la derecha y con el de abajo."""
    der, aba = np.zeros(forma, bool), np.zeros(forma, bool)
    g = shapely.get_parts(shapely.force_2d(lineas))
    g = g[shapely.get_dimensions(g) == 1]
    if not len(g):
        return der, aba
    s = np.concatenate([np.stack([x[:-1], x[1:]], 1) for x in map(shapely.get_coordinates, g)])
    k, f = (s[:, :, 0] - t.c) / t.a - .5, (t.f - s[:, :, 1]) / t.a - .5

    def cruza(a, b, m, filas):
        """Cruces de cada segmento con las rectas a = entero; b es la otra coordenada."""
        i0 = np.ceil(a.min(1)).astype(np.int64)
        n = np.maximum(0, np.floor(a.max(1)).astype(np.int64) - i0 + 1)
        q = np.repeat(np.arange(len(a)), n)
        i = i0[q] + np.arange(n.sum()) - np.repeat(np.r_[0, np.cumsum(n)[:-1]], n)
        d = a[q, 1] - a[q, 0]
        w = np.divide(i - a[q, 0], d, out=np.zeros(len(q)), where=np.abs(d) > 1e-9)
        j = np.floor(b[q, 0] + w * (b[q, 1] - b[q, 0])).astype(np.int64)
        y, x = (i, j) if filas else (j, i)
        ok = (y >= 0) & (x >= 0) & (y < forma[0]) & (x < forma[1])
        m[y[ok], x[ok]] = True
    cruza(f, k, der, True)
    cruza(k, f, aba, False)
    return der, aba


def difumina(v: np.ndarray, vale: np.ndarray, der: np.ndarray, aba: np.ndarray, vueltas: int) -> np.ndarray:
    """Media de los valores validos de alrededor sin cruzar los cortes; NaN donde no llega ninguno. El radio es la raiz de 0,4 x vueltas pixeles."""
    o = float(v[vale].mean()) if vale.any() else 0.0
    ch, cv = np.where(der[:, :-1], 0, np.float32(.2)), np.where(aba[:-1], 0, np.float32(.2))
    b = vale.astype(np.float32)
    a = np.where(vale, v - o, 0).astype(np.float32)
    for _ in range(vueltas):
        for m in (a, b):
            h, u = ch * (m[:, 1:] - m[:, :-1]), cv * (m[1:] - m[:-1])
            m[:, :-1] += h
            m[:, 1:] -= h
            m[:-1] += u
            m[1:] -= u
    return np.where(b > 1e-3, a / np.maximum(b, 1e-3) + o, np.nan).astype(np.float32)


def _suma4(m: np.ndarray) -> np.ndarray:
    return m[0::2, 0::2] + m[1::2, 0::2] + m[0::2, 1::2] + m[1::2, 1::2]


class _Escala:
    def __init__(self, w, ch, cv):
        """w, peso de lo conocido; ch[f, k] une (f, k) con (f, k+1) y cv[f, k] con (f+1, k)."""
        self.w, self.ch, self.cv = w, ch, cv
        self.diag = w + 1e-5
        self.diag[:, :-1] += ch
        self.diag[:, 1:] += ch
        self.diag[:-1] += cv
        self.diag[1:] += cv
        self.th, self.tv = np.empty_like(ch), np.empty_like(cv)

    def por(self, x, y):
        np.multiply(self.diag, x, out=y)
        y[:, :-1] -= np.multiply(self.ch, x[:, 1:], out=self.th)
        y[:, 1:] -= np.multiply(self.ch, x[:, :-1], out=self.th)
        y[:-1] -= np.multiply(self.cv, x[1:], out=self.tv)
        y[1:] -= np.multiply(self.cv, x[:-1], out=self.tv)
        return y

    def gruesa(self):
        f, k = self.w.shape
        suma = lambda m, eje: np.add.reduceat(m, np.arange(0, m.shape[eje], 2), eje)
        return _Escala(_suma4(self.w), .5 * suma(self.ch[:, 1::2], 0), .5 * suma(self.cv[1::2], 1))

    def resuelve(self, g, x, vueltas):
        """Gradiente conjugado de A x = g a partir de x."""
        y, z = np.empty_like(x), np.empty_like(x)
        r = g - self.por(x, y)
        p = r / self.diag
        rz = float(np.vdot(r, p))
        for _ in range(vueltas):
            q = self.por(p, y)
            pq = float(np.vdot(p, q))
            if rz <= 1e-12 or pq <= 0:
                break
            a = rz / pq
            x += np.multiply(p, a, out=z)
            r -= np.multiply(q, a, out=z)
            np.divide(r, self.diag, out=z)
            n = float(np.vdot(r, z))
            p *= n / rz
            p += z
            rz = n
        return x


def bloque(tarea) -> np.ndarray:
    """Resuelve un bloque. base: primera idea de la superficie; d, w: alturas conocidas y su peso; fuera: pixeles que no participan."""
    base, d, w, der, aba, fuera = tarea
    forma, m = base.shape, 1 << (len(VUELTAS) - 1)
    relleno = [(0, -n % m) for n in forma]
    base, d, w = (np.pad(x, relleno, mode="edge" if x is base else "constant") for x in (base, d, w))
    libre = ~np.pad(fuera, relleno, constant_values=True)
    der, aba = np.pad(der, relleno), np.pad(aba, relleno)
    o = float(base.mean())
    base = (base - o).astype(np.float32)
    w = np.where(libre, w, 0).astype(np.float32)
    ch = (~der[:, :-1] & libre[:, :-1] & libre[:, 1:]).astype(np.float32)
    cv = (~aba[:-1] & libre[:-1] & libre[1:]).astype(np.float32)
    escalas = [_Escala(w, ch, cv)]
    for _ in VUELTAS[1:]:
        escalas.append(escalas[-1].gruesa())
    # se resuelve lo que falta desde la base: en lo grueso solo queda una correccion suave a cada lado de los muros
    g = [w * (np.where(w > 0, d - o, 0) - base).astype(np.float32) - (escalas[0].por(base, np.empty_like(base)) - (w + np.float32(1e-5)) * base)]
    for _ in VUELTAS[1:]:
        g.append(_suma4(g[-1]))
    x = np.zeros_like(g[-1])
    for i in reversed(range(len(VUELTAS))):
        x = escalas[i].resuelve(g[i], x, VUELTAS[i])
        if i:
            x = np.repeat(np.repeat(x, 2, 0), 2, 1)
    return (x + base + o)[:forma[0], :forma[1]]


def superficie(grupo: cf.Executor, base, d, w, der, aba, fuera, zona) -> np.ndarray:
    """Todo el raster, por bloques que se solapan. Fuera de 'zona' y dentro de 'fuera' se queda la base."""
    r = base.copy()
    F, K = base.shape
    sitios = [(f, k) for f in range(0, F, LADO) for k in range(0, K, LADO) if zona[f:f + LADO, k:k + LADO].any()]
    corta = lambda f, k: np.s_[max(0, f - SOLAPE):f + LADO + SOLAPE, max(0, k - SOLAPE):k + LADO + SOLAPE]
    tareas = ([m[corta(f, k)] for m in (base, d, w, der, aba, fuera)] for f, k in sitios)
    for (f, k), x in zip(sitios, grupo.map(bloque, tareas)):
        x = x[min(f, SOLAPE):, min(k, SOLAPE):][:LADO, :LADO]
        s = np.s_[f:f + x.shape[0], k:k + x.shape[1]]
        r[s] = np.where(fuera[s], r[s], x)
    return r
