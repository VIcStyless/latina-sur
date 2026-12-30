"""Mide el mapa ya construido dentro de Unreal, con rayos contra las mallas que se ven, y lo compara con los datos oficiales.

Uso (editor abierto; necesita rasterio, por eso va con conda run):
  conda run -n latinasur --no-capture-output python Herramientas/unreal/mide_mapa.py [celdas...]      (sin celdas, todas las importadas)
  ... mide_mapa.py --sigue                    se salta las que ya se midieron despues de su ultima importacion
  ... mide_mapa.py --resumen [celdas...]      rehace el resumen con lo ya medido, sin Unreal

Que mide y contra que:
  suelo      altura en una rejilla de 1 m, contra el terreno que salio de los datos (dice si la importacion lo respeta) y en los puntos de
             campo del levantamiento topografico
  edificios  altura de la cubierta contra el vuelo de 2023 (MDS) y posicion de las fachadas contra la cartografia 1:1000 y contra el vuelo
  calles     cada 10 m, los dos bordes y el centro de la calzada contra la cartografia, en un corte perpendicular al eje oficial
  ortofoto   desplazamiento entre las calles construidas y las ortofotos PNOA y municipal, y de una foto frente a la otra

Salida: Datos/procesados/fidelidad/<celda>.npz y resultados/fidelidad.json. El informe y las listas los escribe Herramientas/mapa/informe_fidelidad.py.
"""
from __future__ import annotations

import os

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")                # se reparte por celdas, no dentro de cada una

import concurrent.futures as cf
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "Herramientas" / "mapa"), str(RAIZ / "Herramientas" / "unreal")]

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.windows
import shapely
from scipy import ndimage

import comun as c
from clases_suelo import CARTO, POLIGONOS
from malla_suelo import Raster
from mapa import MAPA, TOOLSET, abre, carga
from unreal_mcp import ErrorMCP, UnrealMCP, espera_editor

CARPETA = c.PROCESADOS / "fidelidad"
VIA = ("suelo_calzada", "suelo_asfalto")
CORTE, FINO = 20.0, 0.1                          # medio ancho de los cortes de calle y paso
BORDE = 2.5                                      # hasta donde se busca la fachada a cada lado de la linea
SUELO, EDIFICIO, MARGEN, PIEZA = 1, 2, 3, 4
PROCESOS = 4


def rayos(ue: UnrealMCP, xy: np.ndarray, etiqueta: str = "None") -> dict[str, np.ndarray]:
    """Lanza un rayo vertical en cada punto (EPSG:25830). Devuelve altura en metros, edificio, clase y material."""
    n = len(xy)
    if not n:
        return {"z": np.zeros(0), "id": np.zeros(0, np.int64), "clase": np.zeros(0, np.uint8), "material": np.zeros(0, object)}
    x, y, _ = c.a_unreal(xy[:, 0], xy[:, 1], np.zeros(n))
    carpeta = RAIZ / "Saved" / "Medidas"
    carpeta.mkdir(parents=True, exist_ok=True)
    va, vuelve = f"puntos_{os.getpid()}.bin", f"salida_{os.getpid()}.bin"
    np.column_stack([x, y]).astype("<f8").tofile(carpeta / va)
    r = ue.llama(TOOLSET, "MideDesdeArriba", {"Puntos": f"Saved/Medidas/{va}", "Salida": f"Saved/Medidas/{vuelve}", "Etiqueta": etiqueta}, espera=600)["returnValue"]
    b = (carpeta / vuelve).read_bytes()
    h0 = c.a_utm(0, 0, 0)[2]
    nombres = np.array([m.removeprefix("MI_LS_").removeprefix("M_LS_") for m in r["materiales"]] + [""] * (256 - len(r["materiales"])), object)
    return {"z": np.frombuffer(b, "<f8", n) / 100 + h0, "id": np.frombuffer(b, "<i8", n, n * 8), "clase": np.frombuffer(b, "u1", n, n * 16),
            "material": nombres[np.frombuffer(b, "u1", n, n * 17)]}


def _lee(fichero, capa, caja):
    return gpd.read_file(c.PROCESADOS / fichero, layer=capa, bbox=caja)


# --- Suelo ----------------------------------------------------------------------------------------------------

def suelo(ue, caja) -> dict:
    x0, y0, x1, y1 = caja
    X, Y = np.meshgrid(np.arange(x0 + .5, x1), np.arange(y0 + .5, y1))
    xy = np.column_stack([X.ravel(), Y.ravel()])
    clases, alturas = Raster("clases_50cm.tif", caja, 1), Raster("alturas_suelo_50cm.tif", caja)
    r = rayos(ue, xy, "suelo")
    dif = r["z"] - alturas.del_suelo(clases, xy[:, 0], xy[:, 1])
    fuera = np.array([str(m).startswith("suelo_edificio") for m in r["material"]])
    p = shapely.get_coordinates(_lee(CARTO, "04_punto_campo_pt", caja).geometry.values, include_z=True)
    p = p[(p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)] if len(p) else np.zeros((0, 3))
    q = rayos(ue, p[:, :2], "suelo") if len(p) else {"z": np.zeros(0)}
    mal = ~fuera & (np.abs(dif) > .2)
    return {"rejilla": dif[~fuera].astype(np.float32), "rejilla_mal": np.column_stack([xy, dif])[mal], "huecos": np.array([int((~np.isfinite(r["z"])).sum()), len(xy)]), "campo": q["z"] - p[:, 2],
            "campo_visto": Raster("suelo_visto_50cm.tif", caja, 1).cerca(p[:, 0], p[:, 1]) > 0 if len(p) else np.zeros(0, bool)}


# --- Edificios --------------------------------------------------------------------------------------------------

def edificios(ue, caja) -> dict:
    x0, y0, x1, y1 = caja
    X, Y = np.meshgrid(np.arange(x0 + .5, x1), np.arange(y0 + .5, y1))
    xy = np.column_stack([X.ravel(), Y.ravel()])
    r = rayos(ue, xy)
    m = np.isin(r["clase"], (EDIFICIO, MARGEN, PIEZA))
    vuelo, piso = Raster("mds_50cm.tif", caja, 1), Raster("terreno_50cm.tif", caja, 1)
    d = pd.DataFrame({"id": r["id"][m], "dif": r["z"][m] - vuelo.lee(xy[m, 0], xy[m, 1], 0), "alto": r["z"][m] - piso.lee(xy[m, 0], xy[m, 1], 0)})
    alturas = d[(d.id > 0) & (d.alto > 2)].groupby("id").agg(dif=("dif", "median"), p90=("dif", lambda v: v.abs().quantile(.9)), m2=("dif", "size")).reset_index()

    # Fachadas: un corte cada 3 m de contorno, de fuera a dentro. Solo cuentan las que dan a la calle
    g = shapely.get_parts(shapely.force_2d(_lee(CARTO, "01_edificio_p", caja).geometry.values))
    g = shapely.get_parts(shapely.union_all(g, grid_size=.01)) if len(g) else g
    s = np.arange(-BORDE, BORDE + .001, FINO)
    vacio = {"altura_id": alturas["id"].to_numpy(), "altura_dif": alturas.dif.to_numpy(), "altura_m2": alturas.m2.to_numpy(), "borde_xy": np.zeros((0, 2)), "borde_nor": np.zeros((0, 2)),
             "borde_juego": np.zeros(0), "borde_vuelo": np.zeros(0), "borde_alto": np.zeros(0), "borde_id": np.zeros(0, np.int64), "borde_bloque": np.zeros((0, 2))}
    if not len(g):
        return vacio
    anillos, de = shapely.get_rings(g, return_index=True)
    largos = shapely.length(anillos) > 6
    anillos, de = anillos[largos], de[largos]
    seg = [np.stack([a[:-1], a[1:]], 1) for a in (shapely.get_coordinates(x) for x in anillos)]
    de = np.repeat(de, [len(a) for a in seg])
    seg = np.concatenate(seg)
    largo = np.linalg.norm(seg[:, 1] - seg[:, 0], axis=1)
    de, seg, largo = de[largo > 2.5], seg[largo > 2.5], largo[largo > 2.5]
    n = np.maximum(1, (largo / 3).astype(int))
    j = np.repeat(np.arange(len(seg)), n)
    f = np.concatenate([(np.arange(k) + .5) / k for k in n]) if len(n) else np.zeros(0)
    t = (seg[j, 1] - seg[j, 0]) / largo[j, None]
    p = seg[j, 0] + (seg[j, 1] - seg[j, 0]) * f[:, None]
    nor = np.stack([-t[:, 1], t[:, 0]], 1)
    union = shapely.union_all(g)
    shapely.prepare(union)
    dentro = shapely.contains_xy(union, *(p + nor * .4).T)
    nor[~dentro] *= -1
    tapa = np.concatenate([shapely.force_2d(_lee(CARTO, k, caja).geometry.values) for k in ("01_marquesina_p", "01_marquesina_bus_p", "01_porche_caseta_cobertizo_p")])
    tapa = shapely.union_all(np.r_[shapely.make_valid(tapa), union])
    shapely.prepare(tapa)
    libre = ~np.any([shapely.contains_xy(tapa, *(p - nor * k).T) for k in (.6, 1.5, 2.4)], 0) & shapely.contains_xy(union, *(p + nor * 2.4).T)
    ok = libre & (p[:, 0] > x0 + 3) & (p[:, 0] < x1 - 3) & (p[:, 1] > y0 + 3) & (p[:, 1] < y1 - 3)
    p, nor, de = p[ok], nor[ok], de[j[ok]]
    if not len(p):
        return vacio
    centros = shapely.get_coordinates(shapely.centroid(g))
    q = (p[:, None] + nor[:, None] * s[None, :, None]).reshape(-1, 2)
    r = rayos(ue, q)
    z, k = r["z"].reshape(len(p), -1), np.isin(r["clase"], (EDIFICIO, MARGEN, PIEZA)).reshape(len(p), -1)
    base = piso.lee(*(p - nor * 1.0).T, 0)
    alto = np.where(k, z, np.nan)[:, -5:]
    alto = np.nanmedian(np.where(np.isfinite(alto), alto, -999), 1) - base
    sube = k & (z - base[:, None] > np.minimum(alto * .5, 2.0)[:, None])
    juego = np.where(sube.any(1), s[sube.argmax(1)], np.nan)
    v = vuelo.lee(q[:, 0], q[:, 1], 0).reshape(len(p), -1)
    media = (np.median(v[:, :4], 1) + np.median(v[:, -4:], 1)) / 2
    limpio = (np.median(v[:, -4:], 1) - np.median(v[:, :4], 1) > 3) & (np.abs(np.median(v[:, :4], 1) - base) < 1)
    cruza = v > media[:, None]
    del_vuelo = np.where(limpio & cruza.any(1), s[cruza.argmax(1)], np.nan)
    vale = alto > 2
    quien = r["id"].reshape(len(p), -1)[:, -5]
    return vacio | {"borde_xy": p[vale], "borde_nor": nor[vale], "borde_id": quien[vale], "borde_bloque": centros[de][vale], "borde_juego": juego[vale], "borde_vuelo": del_vuelo[vale], "borde_alto": alto[vale]}


# --- Calles -----------------------------------------------------------------------------------------------------

def tramo(m: np.ndarray, centro: int) -> tuple[np.ndarray, np.ndarray]:
    """Limites del tramo de True que pasa por la columna 'centro' o, si esa es False, del mas cercano a menos de 4 m."""
    n, k = m.shape
    i = np.arange(k)
    lejos = np.where(m, np.abs(i - centro), 10 ** 6)
    c0 = lejos.argmin(1)
    vale = lejos.min(1) <= 4 / FINO
    no_izq = np.where((i[None] < c0[:, None]) & ~m, i, -1).max(1)
    no_der = np.where((i[None] > c0[:, None]) & ~m, i, k).min(1)
    a, b = no_izq + 1, no_der - 1
    vale &= (no_izq >= 0) & (no_der < k)
    return np.where(vale, a, np.nan), np.where(vale, b, np.nan)


def calles(ue, caja) -> dict:
    x0, y0, x1, y1 = caja
    e = _lee("callejero.gpkg", "ejes", caja)
    vacio = {"calle_via": np.zeros(0, np.int64), "calle_xy": np.zeros((0, 2)), "calle_centro": np.zeros(0), "calle_izq": np.zeros(0), "calle_der": np.zeros(0), "calle_eje": np.zeros(0)}
    if not len(e):
        return vacio
    g, i = shapely.get_parts(shapely.line_merge(shapely.force_2d(e.geometry.values)), return_index=True)
    n = np.maximum(1, (shapely.length(g) / 10).astype(int))
    j = np.repeat(np.arange(len(g)), n)
    f = np.concatenate([(np.arange(k) + .5) / k for k in n])
    p, a, b = (shapely.get_coordinates(shapely.line_interpolate_point(g[j], np.clip(f + d / shapely.length(g[j]), 0, 1), normalized=True)) for d in (0, -.5, .5))
    t = b - a
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    ok = (p[:, 0] >= x0) & (p[:, 0] < x1) & (p[:, 1] >= y0) & (p[:, 1] < y1)
    p, t, via = p[ok], t[ok], e.cod_via.to_numpy()[i[j[ok]]]
    if not len(p):
        return vacio
    s = np.arange(-CORTE, CORTE + .001, FINO)
    q = p[:, None] + np.stack([-t[:, 1], t[:, 0]], 1)[:, None] * s[None, :, None]
    dentro = ((q[:, :, 0] > x0) & (q[:, :, 0] < x1) & (q[:, :, 1] > y0) & (q[:, :, 1] < y1))
    r = rayos(ue, q.reshape(-1, 2), "suelo")
    juego = np.isin(r["material"], VIA).reshape(len(p), -1)
    # lo mismo con los poligonos de la cartografia: calzada es lo que queda del vial fuera de aceras, isletas y demas
    amplia = (x0 - CORTE, y0 - CORTE, x1 + CORTE, y1 + CORTE)
    vial = shapely.union_all(shapely.make_valid(shapely.force_2d(_lee("callejero.gpkg", "viales", amplia).geometry.values)))
    resto = shapely.union_all(np.concatenate([shapely.make_valid(shapely.force_2d(_lee(f_, k_, amplia).geometry.values)) for _, f_, k_ in POLIGONOS]))
    calzada = shapely.difference(vial, resto)
    shapely.prepare(calzada)
    dato = shapely.contains_xy(calzada, q[:, :, 0].ravel(), q[:, :, 1].ravel()).reshape(len(p), -1)
    centro = len(s) // 2
    ai, bi = tramo(juego | ~dentro, centro)
    ad, bd = tramo(dato | ~dentro, centro)
    fila = np.arange(len(p))
    entero = np.isfinite(ai) & np.isfinite(ad)
    for lim in (ai, bi, ad, bd):                 # los cortes que se salen de la celda no se pueden medir aqui
        entero &= np.where(np.isfinite(lim), dentro[fila, np.nan_to_num(lim).astype(int)], False)
    izq, der = (ai - ad) * FINO, (bi - bd) * FINO
    return {"calle_via": via[entero], "calle_xy": p[entero], "calle_centro": ((izq + der) / 2)[entero], "calle_izq": izq[entero], "calle_der": der[entero],
            "calle_eje": ((ai + bi) / 2 * FINO - CORTE)[entero]}


# --- Ortofoto ---------------------------------------------------------------------------------------------------

TONOS = {"suelo_calzada": .2, "suelo_asfalto": .22, "suelo_acera": .75, "suelo_isleta": .7, "suelo_bordillo": .8, "suelo_vado": .7, "suelo_pavimento": .65}
FOTOS = {"pnoa": "pnoa_2023_25cm.tif", "municipal": "madrid_2023_25cm.tif"}


def encaja(m: np.ndarray, sabe: np.ndarray, o: np.ndarray, busca: int = 8) -> tuple[float, float, float] | None:
    """Desplazamiento (columnas, filas) y parecido que mejor casan m con o; None si no hay un maximo claro."""
    k = m.shape[0]
    nota = np.full((2 * busca + 1,) * 2, -1.0)
    for i in range(-busca, busca + 1):
        for j in range(-busca, busca + 1):
            A, S = (v[max(0, -i):k - max(0, i), max(0, -j):k - max(0, j)] for v in (m, sabe))
            u, v = A[S], o[max(0, i):k - max(0, -i), max(0, j):k - max(0, -j)][S]
            u, v = u - u.mean(), v - v.mean()
            nota[i + busca, j + busca] = np.dot(u, v) / max(np.sqrt(np.dot(u, u) * np.dot(v, v)), 1e-9)
    i, j = np.unravel_index(nota.argmax(), nota.shape)
    if i in (0, 2 * busca) or j in (0, 2 * busca):
        return None
    fino = lambda a, b, c_: .5 * (a - c_) / (a - 2 * b + c_) if a - 2 * b + c_ else 0
    return j - busca + fino(nota[i, j - 1], nota[i, j], nota[i, j + 1]), i - busca + fino(nota[i - 1, j], nota[i, j], nota[i + 1, j]), nota.max()


def ortofoto(ue, caja, lado: float = 128.0) -> dict:
    """Desplazamiento de cada cuadro de 128 m frente a las dos ortofotos, por el contraste entre calzada y acera, y de una foto frente a la otra."""
    x0, y0, x1, y1 = caja
    paso = .25
    X, Y = np.meshgrid(np.arange(x0 + paso / 2, x1, paso), np.arange(y1 - paso / 2, y0, -paso))
    r = rayos(ue, np.column_stack([X.ravel(), Y.ravel()]))
    juego = pd.Series(r["material"]).map(TONOS).to_numpy(float).reshape(X.shape)
    foto = {}
    for n, f_ in FOTOS.items():
        with rasterio.open(c.BRUTOS / "ortofoto" / f_) as f:
            w = rasterio.windows.from_bounds(x0, y0, x1, y1, f.transform).round_offsets().round_lengths()
            foto[n] = f.read([1, 2, 3], window=w, boundless=True).astype(np.float32).mean(0)[:juego.shape[0], :juego.shape[1]]
    k = int(lado / paso)
    fuera = {n: [] for n in (*FOTOS, "entre_fotos")}
    for a in range(0, juego.shape[0], k):
        for b in range(0, juego.shape[1], k):
            corte = np.s_[a:a + k, b:b + k]
            z, centro = juego[corte], (x0 + (b + k / 2) * paso, y1 - (a + k / 2) * paso)
            sabe = np.isfinite(z)
            parejas = [("entre_fotos", foto["pnoa"][corte], np.ones_like(sabe), foto["municipal"][corte], .6)]
            if sabe.mean() > .12 and np.nanstd(z) > .1:
                parejas += [(n, np.where(sabe, z, 0), sabe, foto[n][corte], .3) for n in FOTOS]
            for n, m, s, o, minimo in parejas:
                e = encaja(m, s, o) if o.std() > 3 else None
                if e and e[2] > minimo:
                    fuera[n].append([*centro, e[0] * paso, -e[1] * paso, e[2]])
    return {f"orto_{n}": np.array(v).reshape(-1, 5) for n, v in fuera.items()}


# --- Resumen ----------------------------------------------------------------------------------------------------

def dist(v, limite: float) -> dict:
    v = np.abs(np.asarray(v, float))
    v = v[np.isfinite(v)]
    return {"n": len(v)} | ({"p50_m": round(float(np.percentile(v, 50)), 3), "p95_m": round(float(np.percentile(v, 95)), 3), "max_m": round(float(v.max()), 2),
                             f"dentro_de_{limite:g}_m_pct": round(float((v < limite).mean() * 100), 2)} if len(v) else {})


def por_bloques(p: dict[str, np.ndarray]) -> pd.DataFrame:
    """Desplazamiento de cada bloque de edificios frente al vuelo. El alero (que el vuelo ve y la planta no) se despeja aparte."""
    d = pd.DataFrame({"n": p["borde_nor"][:, 0], "m": p["borde_nor"][:, 1], "d": p["borde_juego"] - p["borde_vuelo"], "b": pd.factorize(pd.MultiIndex.from_arrays(p["borde_bloque"].round(1).T))[0],
                      "e": p["borde_bloque"][:, 0], "f": p["borde_bloque"][:, 1]}).dropna()
    fuera = []
    for _, g in d.groupby("b"):
        A = np.column_stack([g.n, g.m, np.ones(len(g))])
        if len(g) < 8 or np.linalg.cond(A) > 12:
            continue                             # sin fachadas en dos direcciones no se puede separar el desplazamiento del alero
        d_, w = g.d.to_numpy(), np.ones(len(g))
        for _ in range(8):                       # minimos cuadrados robustos: los arboles pegados a la fachada no mandan
            s = np.linalg.lstsq(A * w[:, None], d_ * w, rcond=None)[0]
            w = 1 / np.sqrt(np.maximum(np.abs(d_ - A @ s), .1))
        fuera.append((g.e.iloc[0], g.f.iloc[0], len(g), s[0], s[1], s[2]))   # normal hacia dentro: el desplazamiento sale con su signo
    return pd.DataFrame(fuera, columns=["e", "n", "cortes", "este_m", "norte_m", "alero_m"])


def junta(celdas: list[str]) -> dict[str, np.ndarray]:
    d = [dict(np.load(CARPETA / f"{x}.npz")) for x in celdas]
    return {k: np.concatenate([x[k] for x in d if len(x[k])] or [d[0][k]]) for k in d[0]}


def por_edificios(p: dict[str, np.ndarray]) -> pd.DataFrame:
    """Una fila por edificio municipal: altura frente al vuelo y fachadas frente a la cartografia."""
    h = pd.DataFrame({"id_3d": p["altura_id"], "d": p["altura_dif"] * p["altura_m2"], "m2": p["altura_m2"]}).groupby("id_3d").sum()
    f = pd.DataFrame({"id_3d": p["borde_id"], "b": np.abs(p["borde_juego"]), "e": p["borde_xy"][:, 0], "n": p["borde_xy"][:, 1]})
    f = f[f.id_3d > 0].groupby("id_3d").agg(fachada_m=("b", "median"), fachada_p90_m=("b", lambda v: v.quantile(.9)), cortes=("b", "size"), e=("e", "mean"), n=("n", "mean"))
    return pd.DataFrame({"altura_m": h.d / h.m2, "m2_medidos": h.m2}).join(f, how="outer")


def resume(celdas: list[str]) -> dict:
    p = junta(celdas)
    ed, bl = por_edificios(p), por_bloques(p)
    v = pd.DataFrame({"via": p["calle_via"], "centro": np.abs(p["calle_centro"])}).groupby("via").centro.quantile([.5, .95]).unstack()
    huecos = p["huecos"].reshape(-1, 2).sum(0)
    visto = p["campo_visto"].astype(bool)
    orto = {n: p[f"orto_{n}"] for n in (*FOTOS, "entre_fotos")}
    return {"celdas": len(celdas),
            "suelo": {"puntos_sin_suelo": int(huecos[0]), "de": int(huecos[1]), "frente_a_los_datos": dist(p["rejilla"], .05), "a_mas_de_20_cm": int(len(p["rejilla_mal"])),
                      "puntos_de_campo_vistos_por_el_vuelo": dist(p["campo"][visto], .5), "puntos_de_campo_tapados": dist(p["campo"][~visto], .5)},
            "edificios": {"altura_frente_al_vuelo": dist(ed.altura_m, 1), "fachadas_por_edificio_frente_a_la_cartografia": dist(ed.fachada_m, 1), "cortes_de_fachada": dist(p["borde_juego"], 1),
                          "fachada_no_encontrada": int(np.isnan(p["borde_juego"]).sum()), "bloques_frente_al_vuelo": dist(np.hypot(bl.este_m, bl.norte_m), 1),
                          "bloques_desplazamiento_mediano_m": [round(float(bl.este_m.median()), 2), round(float(bl.norte_m.median()), 2)] if len(bl) else None, "alero_mediano_m": round(float(bl.alero_m.median()), 2) if len(bl) else None},
            "calles": {"centro_frente_a_la_cartografia": dist(p["calle_centro"], .5), "bordes_frente_a_la_cartografia": dist(np.r_[p["calle_izq"], p["calle_der"]], .5),
                       "vias": len(v), "vias_con_p95_bajo_50cm": int((v[.95] < .5).sum()) if len(v) else 0, "eje_oficial_al_centro_construido": dist(p["calle_eje"], .5)},
            "ortofotos": {n: {"cuadros": len(o)} | ({"este_m": round(float(np.median(o[:, 2])), 2), "norte_m": round(float(np.median(o[:, 3])), 2), "distancia": dist(np.hypot(o[:, 2], o[:, 3]), 1)} if len(o) else {})
                          for n, o in orto.items()}}


def publica(nombres: list[str], parcial: bool, t0: float) -> int:
    r = resume(nombres)
    c.guarda_resultado("fidelidad_parcial" if parcial else "fidelidad", r)
    for k, v in r.items():
        print(k, *(f"\n    {a}: {b}" for a, b in v.items()) if isinstance(v, dict) else (v,))
    print(f"{time.monotonic() - t0:.0f} s")
    return 0


_ue: UnrealMCP | None = None


def _conecta() -> None:
    global _ue
    _ue = espera_editor(espera=60, conexion=90)


def mide(celda: str, caja: tuple) -> tuple[str, float]:
    t = time.monotonic()
    np.savez(CARPETA / f"{celda}.npz", **suelo(_ue, caja), **edificios(_ue, caja), **calles(_ue, caja), **ortofoto(_ue, caja))
    for f in (RAIZ / "Saved" / "Medidas").glob(f"*_{os.getpid()}.bin"):
        f.unlink()
    return celda, time.monotonic() - t


def al_dia(celda: str) -> bool:
    """La medida es posterior a la ultima vez que se importo la celda."""
    f, nivel = CARPETA / f"{celda}.npz", RAIZ / "Content" / "LatinaSur" / "Generado" / "Celdas" / f"L_Celda_{celda}.umap"
    return f.exists() and nivel.exists() and f.stat().st_mtime > nivel.stat().st_mtime


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.monotonic()
    CARPETA.mkdir(parents=True, exist_ok=True)
    pide = [a for a in sys.argv[1:] if not a.startswith("--")]
    try:
        if "--resumen" in sys.argv:
            return publica(pide or sorted(f.stem for f in CARPETA.glob("*.npz")), bool(pide), t0)
        ue = espera_editor(espera=300, conexion=90)
        abre(ue, MAPA)
        carga(ue)
        todas = ue.llama(TOOLSET, "CeldasImportadas")["returnValue"]
        nombres = pide or todas
        cajas = c.celdas().set_index("celda").geometry
        faltan = [x for x in nombres if not ("--sigue" in sys.argv and al_dia(x))]
        with cf.ProcessPoolExecutor(min(PROCESOS, max(1, len(faltan))), initializer=_conecta) as grupo:
            for k, hecho in enumerate(cf.as_completed([grupo.submit(mide, x, cajas.loc[x].bounds) for x in faltan]), 1):
                celda, s = hecho.result()
                if k <= 3 or k % 20 == 0 or k == len(faltan):
                    print(f"{k}/{len(faltan)} {celda}   {s:.1f} s   {time.monotonic() - t0:.0f} s en total", flush=True)
    except ErrorMCP as e:
        print(f"[FALLO] {e}")
        return 1
    return publica(nombres, bool(pide), t0)


if __name__ == "__main__":
    raise SystemExit(main())
