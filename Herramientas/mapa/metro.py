"""Por donde van los trenes del metro: los ejes de via de la cartografia 1:1000, encadenados, con la altura del carril.

Escribe Content/LatinaSur/Generado/Datos/metro.csv: via;x;y;z cada dos metros, y para;via;metros con la parada de cada una. La via 0 es la que va hacia Casa de Campo y la 1 la contraria: en este
metro se circula por la izquierda. En dos tramos de la salida hacia Carabanchel la cartografia no dibuja el eje, y se une en linea recta.

  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/metro.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy import ndimage
from shapely.ops import substring

import comun as c
import malla_suelo as ms
import viaducto as v

PENDIENTE = .045
SOBRE = .305                                     # de la capa de balasto a la cabeza del carril, como en copias.vias
# Extremos de cada tramo, en coordenadas del viaducto, en el sentido en que se recorre
TRAMOS = {
    0: [((-511.3, -396.8), (-480.6, -336.9)), ((-424.4, -272.8), (-294.9, -146.3)), ((-169.2, -27.3), (-22.5, 13.2)), ((-22.5, 13.2), (-10.5, 12.9)), ((-10.5, 12.9), (154.2, 8.1)), ((154.2, 8.1), (673.6, -19.1))],
    1: [((626.7, -20.7), (-11.8, -5.8)), ((-11.8, -5.8), (-90.5, 2.3)), ((-90.5, 2.3), (-98.8, .3)), ((-98.8, .3), (-168.7, -31.9)), ((-258.4, -114.3), (-511.0, -403.9))],
}


def main() -> int:
    caja = (434850, 4470200, 436150, 4471500)
    g = gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="03_eje_ferrocarril_l", bbox=caja).geometry.values
    lineas = list(shapely.get_parts(shapely.force_2d(g)))
    clases, alturas = ms.Raster("clases_50cm.tif", caja, 1), ms.Raster("alturas_suelo_50cm.tif", caja)
    filas = []
    for via, tramos in TRAMOS.items():
        p, hay = [], []
        for a, b in tramos:
            a, b = shapely.points(v.mundo(*a)), shapely.points(v.mundo(*b))
            pasa = [(shapely.distance(q, a) + shapely.distance(q, b), k) for k, q in enumerate(lineas)]
            cuanto, k = min(pasa)
            if cuanto > 2:
                raise SystemExit(f"via {via}: no hay eje entre {a} y {b}")
            e = sorted((shapely.line_locate_point(lineas[k], a), shapely.line_locate_point(lineas[k], b)))
            q = shapely.get_coordinates(substring(lineas[k], *e))
            p.append(q if np.hypot(*(q[0] - shapely.get_coordinates(a)[0])) < np.hypot(*(q[-1] - shapely.get_coordinates(a)[0])) else q[::-1])
        union = np.concatenate(p)
        union = union[np.r_[True, np.linalg.norm(np.diff(union, axis=0), axis=1) > .05]]
        l = shapely.LineString(union)
        s = np.arange(0, l.length, 2.0)
        r = shapely.get_coordinates(shapely.line_interpolate_point(l, s))
        real = np.min([shapely.distance(shapely.LineString(q), shapely.points(r)) for q in p], axis=0) < .3
        z = np.asarray(alturas.del_suelo(clases, r[:, 0], r[:, 1]), float)
        arriba = v.encima(*v.local(*r.T), 1.0)
        z[arriba] = v.cota(v.local(*r[arriba].T)[0]) - SOBRE
        z[~real] = np.nan
        z = pd.Series(z).interpolate(limit_direction="both").to_numpy()
        z = ndimage.uniform_filter1d(ndimage.median_filter(z, 9, mode="nearest"), 9, mode="nearest")
        z[arriba] = v.cota(v.local(*r[arriba].T)[0]) - SOBRE
        d = np.abs(s[:, None] - s[None]) * PENDIENTE                      # ni sube ni baja mas de lo que puede un metro
        z = np.where(arriba, z, ((z[None] + d).min(1) + (z[None] - d).max(1)) / 2)
        z = ndimage.uniform_filter1d(z, 7, mode="nearest") + SOBRE
        # la curva se suaviza un poco: el eje viene en tramos rectos
        r = np.column_stack([ndimage.gaussian_filter1d(r[:, k], 2, mode="nearest") for k in range(2)])
        x, y, h = c.a_unreal(r[:, 0], r[:, 1], z)
        filas += [f"{via};{a:.0f};{b:.0f};{d:.0f}" for a, b, d in zip(x, y, h)]
        centro = np.argmin(np.hypot(*(np.column_stack(v.local(*r.T)) - (77.0, v.eje("sur" if via == 0 else "norte", 77.0))).T))
        filas.append(f"para;{via};{s[centro]:.0f}")
        print(f"via {via}: {l.length:.0f} m, {real.mean() * 100:.0f} % sobre ejes dibujados, para a los {s[centro]:.0f} m, pendiente maxima {np.abs(np.diff(z)).max() / 2 * 100:.1f} %, carril en el anden {z[centro]:.2f}")
    (c.PROYECTO / "Content/LatinaSur/Generado/Datos/metro.csv").write_text("\n".join(filas) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
