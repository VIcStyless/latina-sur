"""Geometria que no sale directamente de los datos: cajas, tubos y perfiles que siguen una linea.

Metros, ejes este-norte-arriba y caras en sentido antihorario vistas desde fuera. paquetes.py las pasa a los ejes del juego.
"""
from __future__ import annotations

import numpy as np


def unitario(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Cuerpo:
    """Piezas que se van juntando en una sola malla, con un material por pieza."""

    def __init__(self):
        self.trozos, self.materiales, self.n = [], [], 0

    def mete(self, v, normal, uv, color, caras, material: str) -> None:
        v, caras = np.asarray(v, float).reshape(-1, 3), np.asarray(caras, np.int64).reshape(-1, 3)
        if not len(caras):
            return
        if material not in self.materiales:
            self.materiales.append(material)
        color = np.atleast_2d(np.asarray(color, float))
        if color.shape[1] == 3:
            color = np.column_stack([color, np.full(len(color), 255)])
        color = np.clip(np.broadcast_to(color, (len(v), 4)) + .5, 0, 255).astype(np.uint8)
        self.trozos.append((v, np.broadcast_to(np.asarray(normal, float), v.shape), np.asarray(uv, float).reshape(-1, 2), color, caras + self.n,
                            np.full(len(caras), self.materiales.index(material))))
        self.n += len(v)

    def cuadros(self, q, uv, color, material: str, normal=None) -> None:
        """Cuadrilateros de m x 4 x 3. color: uno para todos o uno por cuadrilatero."""
        q = np.asarray(q, float).reshape(-1, 4, 3)
        if not len(q):
            return
        if normal is None:
            normal = np.repeat(unitario(np.cross(q[:, 2] - q[:, 0], q[:, 3] - q[:, 1])), 4, 0)
        color = np.atleast_2d(np.asarray(color, float))
        i = np.arange(len(q))[:, None] * 4
        self.mete(q.reshape(-1, 3), normal, uv, np.repeat(color, 4, 0) if len(color) == len(q) else color, np.concatenate([i + (0, 1, 2), i + (0, 2, 3)]), material)

    def caja(self, a, b, color, material: str, giro: float = 0.0, centro=(0.0, 0.0)) -> None:
        """Caja entre las esquinas a y b, girada 'giro' grados en planta alrededor de 'centro'."""
        (x0, y0, z0), (x1, y1, z1) = np.minimum(a, b), np.maximum(a, b)
        p = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
        if giro:
            s, k = np.sin(np.radians(giro)), np.cos(np.radians(giro))
            d = p[:, :2] - centro
            p[:, :2] = np.stack([d[:, 0] * k - d[:, 1] * s, d[:, 0] * s + d[:, 1] * k], 1) + centro
        lados = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7], [3, 2, 1, 0]])
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        uv = [[(0, -z0), (w, -z0), (w, -z1), (0, -z1)] for w in (dx, dy, dx, dy)] + [[(0, 0), (dx, 0), (dx, dy), (0, dy)]] * 2
        self.cuadros(p[lados], uv, color, material)

    def tubo(self, puntos, radios, color, material: str, lados: int = 8, tapas: bool = False) -> None:
        """Tubo de seccion circular por una linea, con un radio por punto."""
        p = np.asarray(puntos, float)
        r = np.broadcast_to(np.asarray(radios, float), len(p))
        t = unitario(np.gradient(p, axis=0))
        u = np.zeros_like(p)
        o = np.array([1.0, 0, 0]) if abs(t[0, 0]) < .9 else np.array([0, 1.0, 0])
        for i in range(len(p)):                  # el marco se arrastra para que no gire de golpe
            o = o - t[i] * (o @ t[i])
            o = u[i] = o / max(np.linalg.norm(o), 1e-9)
        w = np.cross(t, u)
        a = np.arange(lados + 1) / lados * 2 * np.pi
        radial = np.cos(a)[None, :, None] * u[:, None] + np.sin(a)[None, :, None] * w[:, None]
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        cae = np.gradient(r, np.maximum.accumulate(s + np.arange(len(s)) * 1e-6)) if len(p) > 1 else np.zeros(len(p))
        n = unitario(radial - cae[:, None, None] * t[:, None])
        v = p[:, None] + r[:, None, None] * radial
        k = np.arange(len(p) - 1)[:, None] * (lados + 1) + np.arange(lados)[None]
        k = k.ravel()[:, None]
        caras = np.concatenate([k + (0, 1, lados + 2), k + (0, lados + 2, lados + 1)])
        uv = np.stack(np.broadcast_arrays((a * max(r.max(), .01))[None], -s[:, None]), -1)
        self.mete(v, n.reshape(-1, 3), uv, color, caras, material)
        if tapas:
            for i, g in ((0, -1), (len(p) - 1, 1)):
                j = np.arange(1, lados - 1)[:, None]
                c = np.concatenate([np.zeros_like(j), j, j + 1], 1)[:, ::g]
                self.mete(v[i, :lados], t[i] * g, np.stack([np.cos(a), np.sin(a)], 1)[:lados] * r[i], color, c, material)

    def torno(self, perfil, color, material: str, lados: int = 12, centro=(0.0, 0.0), tapas: bool = True) -> None:
        """Solido de revolucion de eje vertical. perfil: (radio, altura) de abajo arriba."""
        q = np.asarray(perfil, float)
        self.tubo(np.column_stack([np.full(len(q), centro[0]), np.full(len(q), centro[1]), q[:, 1]]), q[:, 0], color, material, lados, tapas)

    def extruye(self, p: np.ndarray, ini: np.ndarray, perfil: np.ndarray, materiales, color: np.ndarray, suave: bool = False, tapa=(0, 1, -2, -1)) -> None:
        """Perfil que sigue varias lineas a la vez.

        p: vertices de todas las lineas, seguidos (solo se usan x, y). ini: donde empieza cada linea y, al final, el total.
        perfil: por vertice, puntos (hacia la izquierda, altura absoluta) desde la base izquierda, por arriba, hasta la derecha.
        materiales: uno por lado del perfil. color: uno por vertice. suave: normales redondeadas en vez de por caras.
        """
        n, k = perfil.shape[:2]
        d = np.zeros((n, 2))
        d[:-1] = p[1:, :2] - p[:-1, :2]
        ultimo = np.zeros(n, bool)
        ultimo[ini[1:] - 1] = True
        primero = np.zeros(n, bool)
        primero[ini[:-1]] = True
        largo = np.where(ultimo, 0, np.linalg.norm(d, axis=1))
        t = unitario(d)
        detras = np.roll(t, 1, 0)
        cierra = np.linalg.norm(p[ini[:-1], :2] - p[ini[1:] - 1, :2], axis=1) < .02
        t[ultimo] = detras[ultimo]
        detras[primero] = t[primero]
        a, b = ini[:-1][cierra], ini[1:][cierra] - 1
        detras[a], t[b] = detras[b], t[a]
        nor = lambda q: np.stack([-q[:, 1], q[:, 0]], 1)
        m = nor(t) + nor(detras)
        corto = np.linalg.norm(m, axis=1) < .5   # horquilla: no hay bisectriz que valga
        m[corto] = nor(t)[corto]
        m = unitario(m)
        m /= np.clip((m * nor(t)).sum(1, keepdims=True), .5, 1)
        v = np.concatenate([p[:, None, :2] + perfil[:, :, :1] * m[:, None], perfil[:, :, 1:]], 2)
        s = np.cumsum(np.r_[0, largo[:-1]])
        s -= np.repeat(s[ini[:-1]], np.diff(ini))
        s += np.repeat((p[ini[:-1], 0] + p[ini[:-1], 1]) % 16, np.diff(ini))
        i = np.flatnonzero(~ultimo & (largo > 1e-4))
        if suave:
            e = np.diff(perfil, axis=1)
            e = unitario(np.stack([-e[:, :, 1], e[:, :, 0]], 2)) * -1       # hacia fuera en el plano del perfil
            q = np.zeros((n, k, 2))
            q[:, :-1] += e
            q[:, 1:] += e
            q = unitario(q)
            nv = np.concatenate([q[:, :, :1] * unitario(m)[:, None], q[:, :, 1:]], 2)
        for j, mat in enumerate(materiales):
            q = np.stack([v[i, j], v[i, j + 1], v[i + 1, j + 1], v[i + 1, j]], 1)
            plano = np.abs(perfil[:, j + 1, 0] - perfil[:, j, 0]).mean() > np.abs(perfil[:, j + 1, 1] - perfil[:, j, 1]).mean()
            w = perfil[:, :, 0] if plano else -perfil[:, :, 1]
            uv = np.stack([np.stack([s[i], s[i], s[i] + largo[i], s[i] + largo[i]], 1), np.stack([w[i, j], w[i, j + 1], w[i + 1, j + 1], w[i + 1, j]], 1)], 2)
            normal = np.stack([nv[i, j], nv[i, j + 1], nv[i + 1, j + 1], nv[i + 1, j]], 1).reshape(-1, 3) if suave else None
            self.cuadros(q, uv, color[i], mat, normal)
        g = list(tapa)
        for extremo, orden in ((ini[:-1][~cierra], g[::-1]), (ini[1:][~cierra] - 1, g)):
            q = v[extremo][:, orden]
            self.cuadros(q, np.stack([perfil[extremo][:, orden, 0], -perfil[extremo][:, orden, 1]], 2), color[extremo], materiales[0])

    def funde(self):
        """Vertices, normales, uv, colores, caras y material de cada cara."""
        r = [np.concatenate([t[k] for t in self.trozos]) for k in range(6)]
        largo = np.linalg.norm(r[1], axis=1, keepdims=True)
        r[1] = np.where(largo > .1, r[1] / np.maximum(largo, 1e-9), (0, 0, 1.0))      # una cara sin superficie no tiene normal
        return tuple(r)


def seguidas(g: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Vertices de varias lineas, uno detras de otro, y donde empieza cada una. Sin vertices repetidos."""
    import shapely
    p, q = shapely.get_coordinates(g, include_z=True, return_index=True)
    vale = np.r_[True, (q[1:] != q[:-1]) | (np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1) > .004)]
    p, q = p[vale], q[vale]
    n = np.bincount(q, minlength=len(g))
    sirve = n[q] >= 2
    return p[sirve], np.r_[0, np.cumsum(n[n >= 2])]
