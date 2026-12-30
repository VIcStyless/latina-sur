"""Reparte el relieve de las fachadas: que sobresale en cada hueco, donde y con que giro.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/relieve.py       (despues de malla_edificios.py)

El hueco de cada modulo lo decide el material (HLSL_FACHADA, en Herramientas/unreal/materiales.py) con un sorteo que depende del
edificio, la columna y la planta. Aqui se repite el mismo sorteo, con las mismas cuentas de 32 bits, y se le pone su balcon, su toldo o su
aire. Todo esto es provisional: es la tipologia de la epoca, no lo que hay en cada portal (PENDIENTE DE FOTO). Escribe relieve.pkl.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

import comun as c
import hitos_3d as hitos

SALIDA = c.PROCESADOS / "relieve.pkl"
COLORES = np.array(["verde", "verde", "verde", "verde", "verde", "ocre", "azul", "burdeos"])
VUELAN = (8, 9, 10, 11, 12, 13, 26, 27)


def sorteo(x, y, z) -> np.ndarray:
    """pcg3d: tres enteros de 32 bits entran y tres numeros entre 0 y 1 salen, iguales aqui y en la tarjeta grafica."""
    v = np.stack([np.asarray(k, np.uint32) for k in np.broadcast_arrays(x, y, z)])
    with np.errstate(over="ignore"):
        v = v * np.uint32(1664525) + np.uint32(1013904223)
        for _ in range(2):
            v[0] += v[1] * v[2]
            v[1] += v[2] * v[0]
            v[2] += v[0] * v[1]
            if _ == 0:
                v ^= v >> np.uint32(16)
    return (v & np.uint32(0xFFFF)) / 65536.0


def tipo(est, semilla, x, y, alto) -> np.ndarray:
    """Las mismas reglas que HLSL_FACHADA."""
    col, sue = sorteo(x + 64, 7, semilla)[0], sorteo(x + 64, y + 64, semilla)[0]
    ed = np.modf((semilla + .5) / 997 * 7.13)[0]
    s = lambda *r: np.select([sue < a for a, _ in r[:-1]], [b for _, b in r[:-1]], r[-1])
    viejo = np.where(col < .34, s((.20, 8), (.34, 9), (.38, 13), (.62, 10), (.80, 11), 12), np.where(col < .86, s((.18, 1), (.38, 2), (.60, 3), (.76, 4), (.86, 5), (.94, 6), 7), np.where(sue < .7, 14, 15)))
    nuevo = np.where(col < .38, 27, np.where(col < .55, 26, np.where(sue < .5, 28, 29)))
    nave = np.where((y + 2 > alto) & (col > .3), 24, 0)
    k = np.select([est < 4, est < 5, est < 6], [viejo, nuevo, nave], np.where(ed < .5, 23, 22))
    tienda = np.select([col < .16, col < .42, col < .60, col < .76, col < .88], [16, 17, 18, 19, 31], 0)
    bajo = np.select([col < .14, col < .70, col < .86], [16, 20, 14], np.where(est > 3, 21, 0))
    b = np.select([(est < 5) & (alto >= 3.6) & (ed > .45), est < 5, est < 6], [tienda, bajo, np.select([col < .22, col < .32], [25, 16], 0)], np.where(col < .12, 16, k))
    return np.where(y == 0, b, k)


def modulos() -> pd.DataFrame:
    """Un registro por modulo de fachada con hueco: esquina de abajo a la izquierda, direccion de la pared, ancho y alto."""
    d = np.load(c.PROCESADOS / "mallas_edificios.npz")
    piezas = pd.read_csv(c.PROCESADOS / "piezas_malla.csv")
    t = np.flatnonzero(d["material"] == 0)
    caras = d["caras"][t]
    vale = (d["color"][caras[:, 0], 3] > 127) & np.isin(np.searchsorted(d["pieza_t"], t, "right") - 1, np.flatnonzero(piezas.zona == "nucleo"))
    t, caras = t[vale], caras[vale]
    P, uv, uv2 = d["vertices"][caras], d["uv1"][caras].astype(float), d["uv2"][caras[:, 0]].astype(float)
    pieza = np.searchsorted(d["pieza_t"], t, "right") - 1
    a, b = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    bien = np.abs(det) > 1e-9
    P, uv, uv2, pieza, a, b, det = (x[bien] for x in (P, uv, uv2, pieza, a, b, det))
    U = ((P[:, 1] - P[:, 0]) * b[:, 1:2] - (P[:, 2] - P[:, 0]) * a[:, 1:2]) / det[:, None]      # metros por modulo
    V = (-(P[:, 1] - P[:, 0]) * b[:, :1] + (P[:, 2] - P[:, 0]) * a[:, :1]) / det[:, None]       # metros por planta
    lo, hi = np.floor(uv.min(1)), np.floor(uv.max(1))
    nx, ny = (hi - lo + 1).astype(int).T
    n = nx * ny
    i = np.repeat(np.arange(len(n)), n)
    k = np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n)
    cx, cy = lo[i, 0] + k % nx[i], lo[i, 1] + k // nx[i]
    q = np.stack([cx + .5, cy + .5], 1) - uv[i, 0]
    g = (q[:, 0] * b[i, 1] - q[:, 1] * b[i, 0]) / det[i], (-q[:, 0] * a[i, 1] + q[:, 1] * a[i, 0]) / det[i]
    alto = uv2[i, 1]
    k = (g[0] >= -1e-6) & (g[1] >= -1e-6) & (g[0] + g[1] <= 1 + 1e-6) & (cy >= 0) & (cy + .96 < alto)
    i, cx, cy, alto = i[k], cx[k].astype(int), cy[k].astype(int), alto[k]
    base = P[i, 0] + (cx - uv[i, 0, 0])[:, None] * U[i] + (cy - uv[i, 0, 1])[:, None] * V[i]
    n = d["normales"][caras[bien][i, 0]].astype(float)
    derecha = np.stack([-n[:, 1], n[:, 0]], 1)                                                  # a la derecha, visto desde la calle
    al_reves = (U[i, :2] * derecha).sum(1) < 0
    base[al_reves] += U[i][al_reves]
    r = pd.DataFrame({"pieza": pieza[i], "x": cx, "y": cy, "alto": alto, "e": base[:, 0], "n": base[:, 1], "z": base[:, 2], "nx": n[:, 0], "ny": n[:, 1], "ancho": np.linalg.norm(U[i], axis=1),
                      "planta": np.abs(V[i, 2]), "est": np.floor(uv2[i, 0]).astype(int), "semilla": np.floor((uv2[i, 0] % 1) * 997).astype(int), "celda": piezas.celda.to_numpy()[pieza[i]], "id_3d": piezas.id_3d.to_numpy()[pieza[i]]})
    r = r[r.nx ** 2 + r.ny ** 2 > .9]
    return r[~pd.DataFrame({"e": (r.e * 10).round(), "n": (r.n * 10).round(), "z": (r.z * 10).round()}).duplicated()].reset_index(drop=True)


def main() -> int:
    t0 = time.monotonic()
    r = modulos()
    r["k"] = tipo(r.est.to_numpy(), r.semilla.to_numpy(), r.x.to_numpy(), r.y.to_numpy(), r.alto.to_numpy())
    print(f"{len(r)} modulos de fachada   {time.monotonic() - t0:.0f} s", flush=True)
    r = r[r.k > 0].reset_index(drop=True)
    for i in hitos.A_MANO:                       # las paredes hechas a mano llevan lo suyo
        suyas = (r.id_3d == i).to_numpy(copy=True)
        suyas[suyas] = shapely.distance(hitos.rehechas(i)[0], shapely.points(r.e[suyas], r.n[suyas])) < .5
        if i == hitos.comercial.EDIFICIO:
            suyas |= shapely.contains(hitos.comercial.hueco(), shapely.points(r.e, r.n))
        r = r[~suyas].reset_index(drop=True)
    # lo que vuela necesita sitio: nada de balcones metidos en el edificio de al lado
    edif = shapely.STRtree(shapely.force_2d(shapely.get_parts(gpd.read_file(c.PROCESADOS / "edificios.gpkg", columns=[]).geometry.values)))
    def cabe(sale, m):
        libre = np.ones(len(r), bool)
        for u in (.12, .5, .88):
            p = np.stack([r.e + r.nx * sale - r.ny * r.ancho * u, r.n + r.ny * sale + r.nx * r.ancho * u], 1)[m]
            libre[np.flatnonzero(m)[np.unique(edif.query(shapely.points(p), "intersects")[0])]] = False
        return libre
    vuela = r.k.isin(VUELAN).to_numpy()
    libre = np.where(vuela, cabe(1.05, vuela), cabe(.30, ~vuela))
    r = r[libre].reset_index(drop=True)
    a, b, z = sorteo(r.x + 64, r.y + 200, r.semilla + 1000)
    e = sorteo(r.semilla, 3, 5)
    color = COLORES[(e[0] * len(COLORES)).astype(int)]
    peto = np.array(["a", "b", "b", "c"])[(e[1] * 4).astype(int)]
    k = r.k.to_numpy()
    filas = []
    def pone(m, nombre):
        if m.any():
            filas.append(r.loc[m, ["celda", "e", "n", "z", "nx", "ny", "ancho", "planta"]].assign(modelo=np.broadcast_to(nombre, len(r))[m], tono=(.35 + .3 * z[m]).round(3)))
    junta = lambda pre, x: np.char.add(pre, x.astype(str))
    pone(np.isin(k, (1, 2, 3, 4, 5, 6, 7)), "rel_ventana")
    pone(np.isin(k, (1, 2, 3, 4, 5)) & (a < .20) & (r.y > 0), "rel_aire")
    pone(k == 15, "rel_aire")
    pone(np.isin(k, (14, 15)), "rel_ventana_chica")
    pone(k == 6, junta("rel_toldo_ventana_", color))
    pone(k == 7, junta("rel_toldo_bajo_", color))
    pone(np.isin(k, (8, 9, 13)), junta("rel_terraza_", peto))
    pone((k == 9) | ((k == 8) & (a < .25)), junta("rel_toldo_terraza_", color))
    pone(k == 13, "rel_ropa")
    for q, nombre in ((10, "rel_cerrada_blanca"), (11, "rel_cerrada_bronce"), (12, "rel_cerrada_persiana"), (16, "rel_portal"), (17, "rel_cierre"), (20, "rel_reja"), (21, "rel_garaje"), (22, "rel_corrida"), (23, "rel_aula"),
                      (26, "rel_balcon"), (27, "rel_terraza_vidrio"), (28, "rel_nueva"), (29, "rel_nueva")):
        pone(k == q, nombre)
    tienda = np.isin(k, (18, 19, 31))
    pone(tienda, np.char.add("rel_rotulo_", np.char.zfill((b * 16).astype(int).astype(str), 2)))
    pone(tienda & (a < .30), junta("rel_toldo_comercio_", COLORES[(z * len(COLORES)).astype(int)]))
    t = pd.concat(filas, ignore_index=True)
    t["giro"] = -np.degrees(np.arctan2(t.ny, t.nx))
    t.to_pickle(SALIDA)
    cuenta = t.groupby("modelo").size().sort_values(ascending=False)
    c.guarda_resultado("relieve", {"piezas": len(t), "por_modelo": {k: int(v) for k, v in cuenta.items()}})
    print(cuenta.head(14).to_string(), f"\n{len(t)} piezas en {t.celda.nunique()} celdas   {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
