"""Ruta de prueba por las calles de los dos barrios, para que el personaje la recorra solo.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/ruta.py

Pasa por los hitos y por un punto de cada cuadricula de 512 m de Las Aguilas y Aluche, siempre por calles que existen, y va por el centro de
la calzada. La recorre Source/LatinaSur (LatinaSur.Recorre). Sale de los ejes de OpenStreetMap, asi que va con lo suyo (ODbL):
Datos/procesados/osm/ruta.csv (x, y, z del suelo en cm del juego) y osm/ruta_hitos.csv (una vuelta corta solo por los hitos).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import shapely
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

import comun as c
import malla_suelo as ms

HITOS = [(435438.9, 4470827.4), (435130.0, 4470770.0), (434850.0, 4470560.0), (434480.0, 4470230.0), (434880.0, 4470110.0), (434250.0, 4469950.0), (434060.0, 4470150.0)]
PASO = 2.5


def main() -> int:
    tr = gpd.read_file(c.PROCESADOS / "osm" / "viario.gpkg", layer="tramos")
    tr = tr[~tr.clase.isin(["service", "motorway", "motorway_link", "trunk", "trunk_link"]) & (tr.fuente == "osm")]
    g = shapely.force_2d(tr.geometry.values)
    p, i = shapely.get_coordinates(g, return_index=True)
    _, primero, nodo = np.unique(np.round(p * 20).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    nodo, sitio = nodo.ravel(), p[primero]
    m = i[1:] == i[:-1]
    a, b = nodo[:-1][m], nodo[1:][m]
    largo = np.maximum(np.linalg.norm(sitio[a] - sitio[b], axis=1), .01)
    n = len(sitio)
    red = coo_matrix((np.r_[largo, largo], (np.r_[a, b], np.r_[b, a])), (n, n)).tocsr()
    red.data = np.minimum(red.data, 1e4)
    comp = connected_components(red, directed=False)[1]
    grande = np.flatnonzero(comp == np.bincount(comp).argmax())
    arbol = shapely.STRtree(shapely.points(sitio[grande]))
    cerca = lambda q: grande[arbol.nearest(shapely.points(q))]
    barrios = c.nucleo()
    x0, y0, x1, y1 = barrios.bounds
    q = np.array([(x, y) for x in np.arange(x0 + 256, x1, 512) for y in np.arange(y0 + 256, y1, 512) if barrios.contains(shapely.Point(x, y))])
    paradas = np.unique(np.r_[cerca(np.array(HITOS)), cerca(q)])
    lados, previo = dijkstra(red, directed=False, indices=paradas, return_predecessors=True)
    entre = lados[:, paradas]
    fuera = lambda orden: sum(entre[x, y] for x, y in zip(orden[:-1], orden[1:]))
    orden = [int(np.flatnonzero(paradas == cerca(np.array(HITOS[:1]))[0])[0])]
    while len(orden) < len(paradas):             # vecino mas cercano y despues mejoras de dos en dos
        libres = np.setdiff1d(np.arange(len(paradas)), orden)
        orden.append(int(libres[entre[orden[-1], libres].argmin()]))
    mejora = True
    while mejora:
        mejora = False
        for x in range(1, len(orden) - 1):
            for y in range(x + 1, len(orden)):
                otro = orden[:x] + orden[x:y + 1][::-1] + orden[y + 1:]
                if fuera(otro) < fuera(orden) - .1:
                    orden, mejora = otro, True

    def escribe(nombre, orden):
        camino = []
        for x, y in zip(orden[:-1], orden[1:]):
            tramo, k = [], paradas[y]
            while k != paradas[x]:
                tramo.append(k)
                k = previo[x, k]
            camino += tramo[::-1]
        l = shapely.LineString(sitio[camino])
        s = np.arange(0, l.length, PASO)
        r = shapely.get_coordinates(shapely.line_interpolate_point(l, s))
        caja = (r[:, 0].min() - 5, r[:, 1].min() - 5, r[:, 0].max() + 5, r[:, 1].max() + 5)
        z = ms.Raster("alturas_suelo_50cm.tif", caja).lee(r[:, 0], r[:, 1], 0)
        z = ndimage.median_filter(z, 5, mode="nearest")
        e0, n0, h0 = c.origen()
        np.savetxt(c.PROCESADOS / "osm" / nombre, np.column_stack([(r[:, 0] - e0) * 100, -(r[:, 1] - n0) * 100, (z - h0) * 100]), "%.0f", ",")
        print(f"{nombre}: {l.length / 1000:.1f} km, {len(r)} puntos, {np.isnan(z).sum()} sin altura")
        return l

    escribe("ruta.csv", orden)
    h = [int(np.flatnonzero(paradas == k)[0]) for k in dict.fromkeys(cerca(np.array(HITOS)))]
    escribe("ruta_hitos.csv", h)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
