"""Nombres de calle para el juego (los ejes oficiales, simplificados, en cm del juego) y los sitios a los que se viaja con las teclas 1 a 8.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/callejero_juego.py

Salida, en Content/LatinaSur/Generado/Datos: calles.csv, una linea por tramo de eje (nombre;x y;x y;...), y sitios.csv (nombre;x;y;z de los pies;giro).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import shapely

import comun as c

SALE = c.PROYECTO / "Content/LatinaSur/Generado/Datos/calles.csv"
SITIOS = [("Pumptrack del Parque de las Cruces", 435227.0, 4469466.7, 0), ("Lago del Parque de las Cruces", 435556.8, 4470012.1, 66), ("Mercado de Las Águilas", 434767.6, 4469955.2, -62),
          ("Biblioteca Antonio Mingote", 434683.8, 4470159.4, 72), ("Colegio de la calle de Blas Cabrera", 434312.6, 4470052.9, 128), ("Calle de Rafael Finat", 434488.4, 4469994.9, 38),
          ("Plaza Aluche", 435130.0, 4470857.5, -34), ("Intercambiador de Aluche", 435444.0, 4470796.0, -98),
          ("Aeródromo de Cuatro Vientos", 433481.0, 4469605.0, -123)]             # de cara a la Cierzo, a veinte metros


def main() -> int:
    ambito = shapely.box(*c.celdas().total_bounds)
    g = gpd.read_file(c.PROCESADOS / "calles.gpkg", layer="ejes")
    filas = []
    for nombre, geometria in zip(g.nombre, shapely.force_2d(g.geometry.values)):
        for l in shapely.get_parts(shapely.simplify(shapely.intersection(geometria, ambito), .8)):
            if l.geom_type == "LineString" and l.length > 2:
                p = shapely.get_coordinates(l)
                x, y, _ = c.a_unreal(p[:, 0], p[:, 1], np.zeros(len(p)))
                filas.append(f"{nombre};" + ";".join(f"{a:.0f} {b:.0f}" for a, b in zip(x, y)))
    SALE.parent.mkdir(parents=True, exist_ok=True)
    SALE.write_text("\n".join(filas) + "\n", encoding="utf-8", newline="\n")
    import malla_suelo as ms
    p = np.array([x[1:3] for x in SITIOS])
    caja = (*(p.min(0) - 5), *(p.max(0) + 5))
    z = ms.Raster("alturas_suelo_50cm.tif", caja).del_suelo(ms.Raster("clases_50cm.tif", caja, 1), *p.T)
    with open(SALE.with_name("sitios.csv"), "w", encoding="utf-8", newline="\n") as f:
        for (nombre, e, n, giro), h in zip(SITIOS, z):
            f.write("{};{:.0f};{:.0f};{:.0f};{}\n".format(nombre, *c.a_unreal(e, n, h), giro))
    print(f"{len(filas)} tramos de {g.nombre.nunique()} calles, {SALE.stat().st_size / 1e3:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
