"""Cuatro fotos a pie de calle de cada hito, con la camara puesta por datos: donde hay suelo libre y nada tapa lo que se mira.

Uso (editor abierto; lee rasteres, por eso va con conda run):
  conda run -n latinasur --no-capture-output python Herramientas/unreal/fotos_hitos.py [hito ...]
  ... fotos_hitos.py --hojas [hito ...]      solo rehace las hojas de cuatro con las fotos que ya hay

Las fotos quedan en Saved/Capturas/hitos y la hoja de cuatro de cada hito, en Informes/capturas/fase2_<hito>.jpg.
Las posiciones se guardan en Datos/procesados/resultados/fotos_hitos.json para repetir la misma foto tras cada cambio.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "Herramientas" / "mapa"), str(RAIZ / "Herramientas" / "unreal")]

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from PIL import Image

import comun as c
from clases_suelo import CLASES
from fotos import fotografia, perspectiva
from malla_suelo import Raster
from mapa import MAPA, abre, carga
from unreal_mcp import ErrorMCP, espera_editor

OJOS = 1.75
PISABLE = ("acera", "isleta", "vado", "pavimento", "tierra", "jardin", "bici", "calzada", "pista")
CARPETA = RAIZ / "Saved" / "Capturas" / "hitos"


class Entorno:
    """Suelo, edificios y arboles alrededor de una zona."""

    def __init__(self, caja):
        a, b, x, y = caja
        self.caja = (a - 160, b - 160, x + 160, y + 160)
        self.clases, self.alturas = Raster("clases_50cm.tif", self.caja, 1), Raster("alturas_suelo_50cm.tif", self.caja)
        f = gpd.read_file(c.PROCESADOS / "fichas_edificios.gpkg", layer="fichas", bbox=self.caja)
        self.fichas, self.arbol = f, shapely.STRtree(f.geometry.values)
        self.techo = f.z_max.to_numpy(float)
        t = pd.read_pickle(c.PROCESADOS / "copias.pkl")
        t = t[(t.tipo == "Arbolado") & t.e.between(self.caja[0], self.caja[2]) & t.n.between(self.caja[1], self.caja[3])]
        self.copas = shapely.STRtree(shapely.points(t.e.to_numpy(float), t.n.to_numpy(float)))

    def suelo(self, p):
        return self.alturas.del_suelo(self.clases, p[:, 0], p[:, 1])

    def libre(self, p):
        """Puntos donde cabe una persona: suelo pisable, a 3 m de cualquier edificio y a 2,5 m de cualquier arbol."""
        k = np.isin(np.array(CLASES)[self.clases.cerca(p[:, 0], p[:, 1]).astype(int)], PISABLE)
        q = shapely.points(p)
        k[np.unique(self.arbol.query(q, predicate="dwithin", distance=3.0)[0])] = False
        k[np.unique(self.copas.query(q, predicate="dwithin", distance=2.5)[0])] = False
        return k

    def tapado(self, p, mira, zm, salvo=()):
        """Edificios (de mas) y copas que quedan entre cada punto y lo que mira."""
        z = self.suelo(p) + OJOS
        rayos = shapely.linestrings(np.stack([p, np.broadcast_to(mira, p.shape)], 1))
        casas, copas = np.zeros(len(p), int), np.zeros(len(p), int)
        i, j = self.arbol.query(rayos, predicate="intersects")
        s = shapely.line_locate_point(rayos[i], shapely.centroid(self.fichas.geometry.values[j]), normalized=True)
        vista = z[i] + (zm - z[i]) * s
        np.add.at(casas, i, (self.techo[j] > vista) & ~np.isin(self.fichas.id_3d.astype(str).to_numpy()[j], list(salvo)))
        i, _ = self.copas.query(rayos, predicate="dwithin", distance=2.0)
        np.add.at(copas, i, 1)
        return casas, copas


def alrededor(h: dict) -> list[tuple]:
    """Cuatro puntos en torno a un edificio o recinto, uno por cuadrante, con la vista despejada."""
    x0, y0, x1, y1 = h["caja_utm"]
    e = Entorno(h["caja_utm"])
    suyos = {x["id_3d"] for x in h["edificios"]}
    propio = e.fichas[e.fichas.id_3d.astype(str).isin(suyos)]
    forma = propio.geometry.union_all() if len(propio) else shapely.box(x0, y0, x1, y1)
    centro = np.array(shapely.get_coordinates(shapely.centroid(forma))[0])
    zm = float(np.median(propio.z_max)) - 2 if len(propio) else h["centro_utm"][2] + 3
    X, Y = np.meshgrid(np.arange(x0 - 110, x1 + 111, 4.0), np.arange(y0 - 110, y1 + 111, 4.0))
    p = np.column_stack([X.ravel(), Y.ravel()])
    d = shapely.distance(shapely.points(p), forma)
    p = p[(d > 14) & (d < 95)]
    p = p[e.libre(p)]
    d = shapely.distance(shapely.points(p), forma)
    casas, copas = e.tapado(p, centro, zm, suyos)
    alto = max(zm - h["centro_utm"][2], 4)
    lejos = np.clip(max(alto * 2.4, .4 * np.hypot(x1 - x0, y1 - y0)), 26, 62)
    nota = casas * 6 + copas * .8 + np.abs(d - lejos) / 14
    a = np.arctan2(p[:, 1] - centro[1], p[:, 0] - centro[0])
    fotos = []
    for k in range(4):                           # el mejor de cada cuarto de vuelta
        s = np.flatnonzero((np.floor((a + np.pi) / (np.pi / 2)).astype(int) % 4) == k)
        if len(s):
            j = s[nota[s].argmin()]
            fotos.append((*p[j], e.suelo(p[j:j + 1])[0] + OJOS, *centro, zm - alto * .35))
    return fotos


def por_dentro(h: dict, poligono) -> list[tuple]:
    """Cuatro puntos repartidos por un parque, mirando hacia donde se abre mas la vista."""
    e = Entorno(h["caja_utm"])
    x0, y0, x1, y1 = poligono.bounds
    X, Y = np.meshgrid(np.arange(x0, x1, 5.0), np.arange(y0, y1, 5.0))
    p = np.column_stack([X.ravel(), Y.ravel()])
    p = p[shapely.contains_xy(poligono.buffer(-8), p[:, 0], p[:, 1])]
    p = p[e.libre(p)]
    largo = np.array([x1 - x0, y1 - y0])
    eje = int(largo.argmax())
    fotos = []
    for k in range(4):
        medio = poligono.bounds[eje] + largo[eje] * (k + .5) / 4
        s = p[np.abs(p[:, eje] - medio) < largo[eje] / 10]
        if not len(s):
            continue
        z = e.suelo(s)
        mejor = None
        for a in np.arange(0, 2 * np.pi, np.pi / 8):
            mira = s + np.array([np.cos(a), np.sin(a)]) * 45
            fuera = ~shapely.contains_xy(poligono, mira[:, 0], mira[:, 1])
            rayos = shapely.linestrings(np.stack([s, mira], 1))
            copas = np.bincount(e.copas.query(rayos, predicate="dwithin", distance=2.0)[0], minlength=len(s))
            lados = np.bincount(e.copas.query(rayos, predicate="dwithin", distance=14.0)[0], minlength=len(s))
            hacia = ((mira - s) * (np.array(shapely.get_coordinates(shapely.centroid(poligono))[0]) - s)).sum(1) / 45 / np.maximum(np.linalg.norm(shapely.get_coordinates(shapely.centroid(poligono))[0] - s, axis=1), 1)
            nota = fuera * 5 + copas * 2 - np.minimum(lados, 14) * .25 - hacia
            j = int(nota.argmin())
            if mejor is None or nota[j] < mejor[0]:
                mejor = (nota[j], (*s[j], z[j] + OJOS, *mira[j], float(e.suelo(np.clip(mira[j:j + 1], e.caja[:2], e.caja[2:]))[0]) + 1.6))
        fotos.append(mejor[1])
    return fotos


def a_lo_largo(h: dict, eje) -> list[tuple]:
    """Cuatro puntos a lo largo de una calle, desde la acera o el borde de la calzada y mirando calle adelante."""
    e = Entorno(h["caja_utm"])
    fotos = []
    for f in (.10, .36, .62, .86):
        mejor = None
        for s in np.arange(-60, 61, 6.0):
            a, b = (np.array(shapely.get_coordinates(shapely.line_interpolate_point(eje, np.clip(f * eje.length + s + d, 0, eje.length)))[0]) for d in (0, 55))
            t = (b - a) / max(np.linalg.norm(b - a), 1e-6)
            for lado in (-7.5, -5.5, 5.5, 7.5):
                q = (a + np.array([-t[1], t[0]]) * lado)[None]
                if not e.libre(q)[0]:
                    continue
                casas, copas = e.tapado(q, b, float(e.suelo(b[None])[0]) + 2.5)
                nota = casas[0] * 6 + copas[0] + abs(s) / 60
                if mejor is None or nota < mejor[0]:
                    mejor = (nota, (*q[0], float(e.suelo(q)[0]) + OJOS, *b, float(e.suelo(b[None])[0]) + 3.5))
        if mejor:
            fotos.append(mejor[1])
    return fotos


def elige(h: dict) -> list[tuple]:
    if h["id"] in ("rafael_finat", "a5"):
        g = gpd.read_file(c.PROCESADOS / "callejero.gpkg", layer="ejes", bbox=tuple(h["caja_utm"]))
        g = g[g.cod_via == 625300].geometry if h["id"] == "rafael_finat" else g[g.nombre.str.contains("EXTREMADURA|A-5|SUROESTE", case=False, na=False)].geometry
        partes = shapely.get_parts(shapely.line_merge(shapely.intersection(shapely.union_all(shapely.force_2d(g.values)), c.ambito().buffer(-60))))
        partes = partes[shapely.length(partes) > 60]
        # los trozos de la calle, uno detras de otro por el lado mas largo de su caja
        x = shapely.get_coordinates(shapely.centroid(partes))
        eje = int(np.ptp(shapely.get_coordinates(partes), axis=0).argmax())
        partes = partes[np.argsort(x[:, eje])]
        return a_lo_largo(h, shapely.LineString(np.concatenate([(v if v[0, eje] <= v[-1, eje] else v[::-1]) for v in map(shapely.get_coordinates, partes)])))
    if h["id"].startswith("parque"):
        z = gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer="07_zona_ajardinada_p", bbox=tuple(h["caja_utm"]))
        g = shapely.union_all(shapely.buffer(shapely.make_valid(shapely.force_2d(z.geometry.values)), 4)).intersection(shapely.box(*h["caja_utm"]))
        g = shapely.get_parts(g)
        return por_dentro(h, shapely.union_all(g[shapely.area(g) > 3000]))
    return alrededor(h)


def hoja(hito: str) -> Path | None:
    fotos = [Image.open(f).convert("RGB") for f in sorted(CARPETA.glob(f"{hito}_*.png"))]
    if not fotos:
        return None
    a, b = 960, 540
    m = Image.new("RGB", (a * 2 + 8, (b + 8) * ((len(fotos) + 1) // 2) - 8), "white")
    for k, f in enumerate(fotos):
        m.paste(f.resize((a, b), Image.LANCZOS), ((k % 2) * (a + 8), (k // 2) * (b + 8)))
    ruta = RAIZ / "Informes" / "capturas" / f"fase2_{hito}.jpg"
    m.save(ruta, quality=88)
    return ruta


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    pide = [a for a in sys.argv[1:] if not a.startswith("--")]
    hitos = [h for h in json.loads((RAIZ / "Datos" / "hitos.json").read_text(encoding="utf-8"))["hitos"] if not pide or h["id"] in pide]
    if "--hojas" not in sys.argv:
        sitios = {h["id"]: elige(h) for h in hitos}
        antes = c.RESULTADOS / "fotos_hitos.json"
        c.guarda_resultado("fotos_hitos", (json.loads(antes.read_text(encoding="utf-8")) if antes.exists() else {}) | {k: [[round(float(x), 2) for x in f] for f in v] for k, v in sitios.items()})
        try:
            ue = espera_editor(espera=300, conexion=90)
            abre(ue, MAPA)
            carga(ue)
            fotografia(ue, "hitos", [perspectiva(f"{k}_{n}", *f, 74) for k, v in sitios.items() for n, f in enumerate(v, 1)], 1920, 1080, 40)
        except ErrorMCP as e:
            print(f"[FALLO] {e}")
            return 1
    for h in hitos:
        print(hoja(h["id"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
