"""Dibuja el ambito oficial (Las Aguilas + Aluche + 300 m) con la altura de los edificios municipales.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/mapa_ambito.py

Necesita recorta.py. Escribe Informes/capturas/ambito_alturas.png.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import shapely

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import BoundaryNorm, ListedColormap

import comun as c

SALIDA = c.PROYECTO / "Informes" / "capturas" / "ambito_alturas.png"
TINTA, TINTA2, FONDO = "#191919", "#666666", "#ffffff"
RAMPA = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#0e3d7e"]
CORTES = [0, 6, 12, 18, 27, 39, 200]
ROTULOS = ["hasta 6 m", "6 a 12 m", "12 a 18 m", "18 a 27 m", "27 a 39 m", "más de 39 m"]


def main() -> int:
    piezas = gpd.read_file(c.PROCESADOS / "edificios.gpkg", layer="piezas_3d")[["id_3d", "altura", "geometry"]]
    cubiertas = gpd.read_file(c.PROCESADOS / "edificios.gpkg", layer="alturas")[["id_3d", "altura", "geometry"]]
    g = pd.concat([piezas, cubiertas[cubiertas["altura"] > 0]], ignore_index=True)        # encima, cada tejado a su altura
    formas, dueno = shapely.get_parts(shapely.force_2d(g.geometry.values), return_index=True)
    altura = g["altura"].values[dueno]
    dentro = shapely.intersects(c.nucleo(), shapely.point_on_surface(formas))
    orden = np.argsort(altura, kind="stable")
    colores = ListedColormap(RAMPA)(BoundaryNorm(CORTES, len(RAMPA))(altura))
    colores[~dentro, 3] = 0.45

    fig, ax = plt.subplots(figsize=(13.5, 11.2), dpi=130, facecolor=FONDO)
    ax.add_collection(PolyCollection([shapely.get_coordinates(formas[i].exterior) for i in orden], facecolors=colores[orden], edgecolors="none"))
    c.barrios().boundary.plot(ax=ax, color=TINTA, lw=1.6)
    gpd.GeoSeries([c.ambito()]).boundary.plot(ax=ax, color=TINTA2, lw=1.1, ls=(0, (5, 4)))
    ax.text(436330, 4472760, "Aluche", fontsize=17, fontweight="bold", color=TINTA, ha="center")
    ax.text(433250, 4471560, "Las Águilas", fontsize=17, fontweight="bold", color=TINTA, ha="center")
    x0, y0, x1, y1 = c.ambito().bounds
    ax.set_xlim(x0 - 90, x1 + 90)
    ax.set_ylim(y0 - 90, y1 + 90)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.plot([x0 + 60, x0 + 560], [y0 + 40, y0 + 40], color=TINTA, lw=3, solid_capstyle="butt")
    ax.text(x0 + 310, y0 + 85, "500 m", ha="center", color=TINTA, fontsize=11)
    marcas = [plt.Rectangle((0, 0), 1, 1, fc=k) for k in RAMPA]
    marcas += [plt.Line2D([], [], color=TINTA, lw=1.6), plt.Line2D([], [], color=TINTA2, lw=1.1, ls=(0, (5, 4)))]
    ax.legend(marcas, ROTULOS + ["límite oficial del barrio", f"margen de {c.MARGEN:.0f} m"], loc="lower right", frameon=False,
              fontsize=11, labelcolor=TINTA, title="Altura sobre el suelo", title_fontsize=11.5, alignment="left")
    fig.suptitle("Los dos barrios completos, con la altura de cada edificio", x=0.045, y=0.975, ha="left", fontsize=19, fontweight="bold", color=TINTA)
    fig.text(0.045, 0.935, "Modelo 3D del Ayuntamiento de Madrid, por barrios, recortado al ámbito.", fontsize=11.5, color=TINTA2)
    fig.text(0.045, 0.018, "Origen de los datos: Ayuntamiento de Madrid, CC BY 4.0. EPSG:25830.", fontsize=9.5, color=TINTA2)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.92, bottom=0.04)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(SALIDA, facecolor=FONDO)
    print("mapa:", SALIDA, len(piezas), "piezas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
