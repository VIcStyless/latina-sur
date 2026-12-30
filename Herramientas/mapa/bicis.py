"""Donde hay bicis y por donde van las que lleva un vecino.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/bicis.py

Las bicis no son un dato: se ponen en el pumptrack y junto a los hitos, en suelo por el que anda la gente. Las lineas del pumptrack
salen del trazado de sus carriles (a_mano.py), y la bajada al lago, de los caminos del parque. Las motos se aparcan igual, junto a los hitos
y repartidas por las aceras anchas de los dos barrios. Salida en Content/LatinaSur/Generado/Datos: bicis.csv, bicis_lineas.csv y motos.csv, en cm del juego.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import shapely

import a_mano
import comun as c
import malla_suelo as ms

SALE = c.PROYECTO / "Content/LatinaSur/Generado/Datos"


def une(*trozos) -> np.ndarray:
    """Enlaza los trozos en una vuelta cerrada, con las esquinas redondeadas y un punto cada metro."""
    p = np.concatenate([*trozos, trozos[0][:1]])
    g = shapely.LineString(p)
    q = shapely.get_coordinates(shapely.line_interpolate_point(g, np.arange(0, g.length, 1.0)))
    for _ in range(6):
        q = (np.roll(q, 1, 0) + 2 * q + np.roll(q, -1, 0)) / 4
    return q


def bajada() -> tuple[np.ndarray, np.ndarray]:
    """Del alto del parque de las Cruces al lago, por sus caminos: el trayecto mas corto de la red peatonal, con su altura."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    red = np.load(c.PROCESADOS / "red_peatonal.npz")
    xy, e = red["xy"], red["e"]
    arbol = shapely.STRtree(shapely.points(xy))
    alto, lago = (arbol.nearest(shapely.Point(p)) for p in ((435330.2, 4469559.8), (435600.2, 4470017.8)))
    largo = np.linalg.norm(xy[e[:, 0]] - xy[e[:, 1]], axis=1)
    previo = dijkstra(coo_matrix((largo, e.T), shape=(len(xy),) * 2).tocsr(), directed=False, indices=alto, return_predecessors=True)[1]
    ruta = [lago]
    while previo[ruta[-1]] >= 0:
        ruta.append(previo[ruta[-1]])
    g = shapely.LineString(xy[ruta[::-1]])
    q = shapely.get_coordinates(shapely.line_interpolate_point(g, np.arange(0, g.length, 1.0)))
    for _ in range(12):
        q[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
    caja = (*q.min(0) - 8, *q.max(0) + 8)
    return q, ms.Raster("alturas_suelo_50cm.tif", caja).del_suelo(ms.Raster("clases_50cm.tif", caja, 1), *q.T)


def motos(xy, hueco, e, altura, ocupado) -> list[tuple]:
    """Aparcadas en el borde de aceras de sobra anchas, en paralelo: primero junto a cada hito y despues una cada 170 m, sin salir de los barrios."""
    juntos = [(434381, 4469759), (434768, 4469955), (434655, 4470159), (435147, 4470841), (435439, 4470795), (435227, 4469467), (434640, 4469760), (434900, 4470420), (434311, 4470049), (434997, 4471416), (436294, 4470734)]
    barrios = c.nucleo().buffer(-15)
    ancho = np.flatnonzero((hueco > 2.0) & (hueco < 6.0))
    arbol = shapely.STRtree(shapely.points(xy[ancho]))
    azar = np.random.default_rng(125)
    candidatos = [ancho[arbol.nearest(shapely.Point(p))] for p in juntos] + list(azar.permutation(ancho[shapely.contains_xy(barrios, *xy[ancho].T)]))
    puestas, filas = [], []
    for k, i in enumerate(candidatos):
        libre = 6.0 if k < len(juntos) else 170.0
        if any(np.hypot(*(xy[i] - q)) < libre for q in puestas) or any(np.hypot(*(xy[i] - q)) < 4 for q in ocupado):
            continue
        r = e[(e[:, 0] == i) | (e[:, 1] == i)]
        if len(r) != 2:                          # en medio de una acera, no en un cruce
            continue
        a, b = (xy[t[1] if t[0] == i else t[0]] for t in r)
        u = b - a
        if np.linalg.norm(u) < .5:
            continue
        u /= np.linalg.norm(u)
        q = xy[i] + np.array([-u[1], u[0]]) * (hueco[i] - .62)
        z = [altura(q + u * d) for d in (-.7, 0, .7)]
        if max(z) - min(z) > .14 or abs(z[1] - altura(xy[i])) > .12:
            continue
        puestas.append(xy[i])
        filas.append((*c.a_unreal(*q, z[1]), -np.degrees(np.arctan2(u[1], u[0]))))
        if len(filas) >= 48:
            break
    return filas


def main() -> int:
    pt = a_mano.parches()[0]
    eje = {k: v[0] for k, v in pt.ejes.items()}
    llega = lambda a, b: a[: int(np.argmin(np.linalg.norm(a - b, axis=1))) + 1]
    vuelta = a_mano._metros([(300, 556), (262, 520), (243, 440), (246, 350), (285, 275)])
    bajo = eje["bajo"][::-1]
    lineas = {}
    norte = eje["norte"]
    corte = int(np.argmin(np.linalg.norm(bajo - norte[-1], axis=1)))
    lineas["pump_norte"] = une(norte, bajo[corte + 6:], vuelta)
    lineas["pump_centro"] = une(eje["centro"], bajo[8:], vuelta)
    sur = eje["sur"]
    corte = int(np.argmin(np.linalg.norm(bajo - sur[-1], axis=1)))
    lineas["pump_sur"] = une(sur, bajo[corte + 8:])
    x0, y0, x1, y1 = pt.zona.bounds
    caja = (x0 - 8, y0 - 8, x1 + 8, y1 + 8)
    clases, alturas = ms.Raster("clases_50cm.tif", caja, 1), ms.Raster("alturas_suelo_50cm.tif", caja)
    alto = lambda p: pt.altura(p[:, 0], p[:, 1], alturas.del_suelo(clases, *p.T))
    SALE.mkdir(parents=True, exist_ok=True)
    with open(SALE / "bicis_lineas.csv", "w", encoding="utf-8", newline="\n") as f:
        for n, (p, h) in {**{n: (p, alto(p)) for n, p in lineas.items()}, "bajada": bajada()}.items():
            for x, y, z in np.column_stack(c.a_unreal(*p.T, h)):
                f.write(f"{n},{x:.1f},{y:.1f},{z:.1f}\n")
    filas = []
    ap = a_mano._metros([(228, 420), (222, 440), (216, 460), (212, 482)])          # cuatro libres en la explanada, en fila
    for p, z in zip(ap, alto(ap)):
        filas.append((*c.a_unreal(*p, z), 8))
    for n, v, k in (("pump_norte", 520, 0), ("pump_centro", 470, 60), ("pump_sur", 430, 20)):
        p, q = lineas[n][k:k + 2]
        filas.append((*c.a_unreal(*p, alto(p[None])[0]), -np.degrees(np.arctan2(*(q - p)[::-1])), n, v))
    # Junto a los hitos: el punto de acera ancha mas cercano a su puerta o a su centro
    red = np.load(c.PROCESADOS / "red_peatonal.npz")
    xy, hueco, e = red["xy"], red["hueco"], red["e"]
    import rasterio
    with rasterio.open(c.PROCESADOS / "alturas_suelo_50cm.tif") as f, rasterio.open(c.PROCESADOS / "clases_50cm.tif") as g:
        alt, cl, tr = f.read(), g.read(1), f.transform
    from clases_suelo import GRUPO
    ancho = np.flatnonzero(hueco > 1.7)
    arbol = shapely.STRtree(shapely.points(xy[ancho]))
    sitios = {h["id"]: h["centro_utm"][:2] for h in json.loads((c.PROYECTO / "Datos/hitos.json").read_text(encoding="utf-8"))["hitos"]}
    sitios.update(mercado_las_aguilas=(434772, 4469950), colegio=(434311, 4470049), biblioteca=(434690, 4470100), lago=(435557, 4470017), rafael_sur=(434640, 4469760), rafael_norte=(434900, 4470420))
    for n, p in sitios.items():
        for d in (0, 1):
            i = ancho[arbol.nearest(shapely.Point(p[0] + d * 2.2, p[1] + d))]
            k = e[(e[:, 0] == i) | (e[:, 1] == i)]
            u = xy[k[0, 1]] - xy[k[0, 0]] if len(k) else np.array([1.0, 0])
            u /= np.linalg.norm(u)
            q = xy[i] + np.array([-u[1], u[0]]) * (hueco[i] - .75) + u * d * .9
            fi, co = int((tr.f - q[1]) / tr.a), int((q[0] - tr.c) / tr.a)
            filas.append((*c.a_unreal(*q, alt[GRUPO[cl[fi, co]], fi, co]), -np.degrees(np.arctan2(u[0], -u[1])) + 8 * d))
    with open(SALE / "bicis.csv", "w", encoding="utf-8", newline="\n") as f:
        for r in filas:
            f.write(",".join(f"{x:.1f}" if not isinstance(x, str) else x for x in r) + "\n")
    def altura(q):
        fi, co = int((tr.f - q[1]) / tr.a), int((q[0] - tr.c) / tr.a)
        return float(alt[GRUPO[cl[fi, co]], fi, co])
    puestas = motos(xy, hueco, e, altura, [np.array(c.a_utm(*r[:3])[:2]) for r in filas])
    with open(SALE / "motos.csv", "w", encoding="utf-8", newline="\n") as f:
        for r in puestas:
            f.write(",".join(f"{x:.1f}" for x in r) + "\n")
    print(f"{len(puestas)} motos aparcadas")
    print(f"{len(filas)} bicis, {sum(len(r) > 4 for r in filas)} con vecino; lineas: " + ", ".join(f"{k} {len(v)} m" for k, v in lineas.items()))
    for r in filas[:7]:
        print("  ", [round(x) if not isinstance(x, str) else x for x in r])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
