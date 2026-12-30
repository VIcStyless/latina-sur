"""Marcas viales, pasos de peatones y tramos de calle: OpenStreetMap contrastado con la cartografia y con la ortofoto municipal.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/viario.py

Carriles y sentidos salen de OpenStreetMap; donde no dice cuantos carriles hay, de la capa municipal de carriles (2021) y, si tampoco
esta, del ancho medido entre bordillos (deducido, y asi consta). Ningun dato recoge la pintura: se dibuja donde la pone la Norma
8.2-IC con esos carriles y el ancho real de cada calle. Los pasos de peatones se mueven a donde se ven en la ortofoto.

Salida (ODbL, aparte de lo municipal): Datos/procesados/osm/marcas.npz, osm/viario.gpkg (tramos y pasos) y resultados/viario.json
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.windows
import shapely
from scipy import ndimage

import comun as c
from clases_suelo import CARTO, POLIGONOS

RAPIDA = {"motorway", "motorway_link", "trunk", "trunk_link"}
MAYOR = RAPIDA | {"primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified"}
LOCAL = {"residential", "living_street"}
ALCANCE = 24.0                                   # hasta donde se busca el bordillo a cada lado
BLANCA, AMARILLA = 0, 1
FLECHA = {"through": [[(-.08, 0), (.08, 0), (.08, 3.4), (-.08, 3.4)], [(-.38, 3.2), (.38, 3.2), (0, 5), (0, 5)]],
          "right": [[(-.08, 0), (.08, 0), (.08, 2.2), (-.08, 2.4)], [(-.08, 2.4), (.08, 2.2), (.62, 2.9), (.52, 3.06)], [(.42, 3.4), (.80, 2.6), (1.25, 3.55), (1.25, 3.55)]]}
FLECHA["left"] = [[(-x, y) for x, y in q][::-1] for q in FLECHA["right"]]


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def izquierda(t):
    return np.stack([-t[..., 1], t[..., 0]], -1)


def segmentos(g) -> np.ndarray:
    """Todas las lineas y contornos, partidos en segmentos (n x 2 x 2)."""
    g = shapely.get_parts(np.asarray(g, object))
    g = g[~shapely.is_empty(g)]
    pol = shapely.get_type_id(g) == 3
    g = np.concatenate([g[~pol], shapely.get_rings(g[pol])])
    p, i = shapely.get_coordinates(g, return_index=True)
    m = i[1:] == i[:-1]
    return np.stack([p[:-1][m], p[1:][m]], 1)


def distancias(p, n, seg, arbol, alcance=ALCANCE, vale=None) -> tuple[np.ndarray, np.ndarray]:
    """Distancia desde cada punto al primer segmento, a la izquierda y a la derecha, siguiendo la perpendicular n."""
    izq, der = np.full(len(p), np.inf), np.full(len(p), np.inf)
    i, j = arbol.query(shapely.linestrings(np.stack([p - n * alcance, p + n * alcance], 1)), predicate="intersects")
    a, d = seg[j, 0], seg[j, 1] - seg[j, 0]
    cruz = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    den = cruz(n[i], d)
    ok = np.abs(den) > 1e-6
    if vale is not None:
        ok &= vale(i, j)
    i, s = i[ok], cruz(a - p[i], d)[ok] / den[ok]
    np.minimum.at(izq, i[s > 0], s[s > 0])
    np.minimum.at(der, i[s <= 0], -s[s <= 0])
    return izq, der


def muestrea(g, paso=1.0):
    largo = shapely.length(g)
    n = np.maximum(2, np.ceil(largo / paso).astype(int) + 1)
    i = np.repeat(np.arange(len(g)), n)
    s = np.concatenate([np.linspace(0, l, k) for l, k in zip(largo, n)])
    en = lambda d: shapely.get_coordinates(shapely.line_interpolate_point(g[i], np.clip(s + d, 0, largo[i])))
    return i, s, en(0), unit(en(1.5) - en(-1.5)), np.r_[0, np.cumsum(n)]


def cinta(q: np.ndarray, ancho: float) -> np.ndarray:
    """Linea continua: un cuadrilatero por tramo, sin huecos en los quiebros."""
    n = izquierda(unit(np.gradient(q, axis=0))) * ancho / 2
    return np.stack([q[:-1] - n[:-1], q[1:] - n[1:], q[1:] + n[1:], q[:-1] + n[:-1]], 1)


def trazos(q: np.ndarray, ancho: float, trazo: float, vano: float) -> np.ndarray:
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    if s[-1] < trazo:
        return np.zeros((0, 4, 2))
    k = max(1, int((s[-1] + vano) // (trazo + vano)))
    a = (s[-1] - (k * (trazo + vano) - vano)) / 2 + np.arange(k) * (trazo + vano)
    en = lambda x: np.stack([np.interp(x, s, q[:, 0]), np.interp(x, s, q[:, 1])], 1)
    p, r = en(a), en(a + trazo)
    n = izquierda(unit(r - p)) * ancho / 2
    return np.stack([p - n, r - n, r + n, p + n], 1)


def cuadro(centro, t, n, largo, ancho) -> np.ndarray:
    """Rectangulos de 'largo' en la direccion t y 'ancho' en la n."""
    a, b = t * np.reshape(largo, (-1, 1)) / 2, n * np.reshape(ancho, (-1, 1)) / 2
    return np.stack([centro - a - b, centro + a - b, centro + a + b, centro - a + b], 1)


def busca_cebra(foto, p, t, n, L, R) -> tuple[float, float, float]:
    """Donde esta de verdad la cebra: a lo largo de la calle, el tramo en el que el brillo se repite cada metro a lo ancho.
    Devuelve desplazamiento, largo de las bandas y cuantas veces destaca sobre el resto."""
    T, S = np.arange(-7, 7.01, .25), np.arange(-R + .3, L - .3, .125)
    if len(S) < 24:
        return 0, 0, 0
    q = p + T[:, None, None] * t + S[None, :, None] * n
    x0, y1 = q[..., 0].min() - 1, q[..., 1].max() + 1
    w = rasterio.windows.from_bounds(x0, q[..., 1].min() - 1, q[..., 0].max() + 1, y1, foto.transform).round_offsets().round_lengths()
    a = foto.read((1, 2, 3), window=w, boundless=True).astype(np.float32).mean(0)
    k, f = ~foto.window_transform(w) * (q[..., 0], q[..., 1])
    b = ndimage.map_coordinates(a, [f - .5, k - .5], order=1, mode="nearest")
    b = b - ndimage.uniform_filter1d(b, 9, axis=1)
    e = np.max([np.abs((b * np.exp(-2j * np.pi * S / per)).mean(1)) for per in (.9, .95, 1, 1.05, 1.1)], 0)
    e = ndimage.uniform_filter1d(e, 3)
    caja = ndimage.uniform_filter1d(e, 15)       # bandas de unos 3,75 m
    j = int(caja.argmax())
    fondo = np.median(e) + 1e-3
    fuerte = e > (e[max(0, j - 6):j + 7].max() + fondo) / 2
    a0 = b0 = j
    while a0 > 0 and fuerte[a0 - 1]:
        a0 -= 1
    while b0 < len(T) - 1 and fuerte[b0 + 1]:
        b0 += 1
    return float((T[a0] + T[b0]) / 2), float((b0 - a0 + 1) * .25), float(caja[j] / fondo)


def main() -> int:
    t0 = time.monotonic()
    osm = c.PROCESADOS / "osm" / "osm.gpkg"
    v = gpd.read_file(osm, layer="viario")
    v = v[(v.highway.isin(MAYOR | LOCAL | {"service"})) & ~v.tunnel.isin(["yes"]) & ~v.access.isin(["no"])].reset_index(drop=True)
    v["fuente"] = "osm"
    mun = gpd.read_file(c.PROCESADOS / "callejero.gpkg", layer="carriles")
    mun["geometry"] = shapely.force_2d(mun.geometry.values)
    # La A-5 esta en obras en OpenStreetMap: donde no hay calle suya cerca, valen los ejes municipales de 2021
    arbol_v = shapely.STRtree(v.geometry.values)
    lejos = np.array([arbol_v.query(shapely.line_interpolate_point(g, [.2, .5, .8], normalized=True), predicate="dwithin", distance=9)[0].size == 0 for g in mun.geometry.values])
    extra = mun[lejos & (shapely.length(mun.geometry.values) > 15)]
    v = pd.concat([v, gpd.GeoDataFrame({"highway": np.where(extra.calle.isin(["N-5", "Extremadura"]), "trunk", "tertiary"), "oneway": "yes", "lanes": extra.n_carriles.astype(str), "name": extra.calle, "zona": extra.zona, "fuente": "ayto_2021"},
                                       geometry=extra.geometry.values, crs=v.crs)], ignore_index=True)
    g = shapely.force_2d(v.geometry.values)
    i, s, p, t, ini = muestrea(g)
    n = izquierda(t)

    # --- Bordillos, lineas de aparcamiento y calles paralelas a cada lado ---
    lee = lambda f, k: gpd.read_file(c.PROCESADOS / f, layer=k).geometry.values
    bordes = segmentos(shapely.force_2d(np.concatenate([lee(f, k) for _, f, k in POLIGONOS if "ajardinada" not in k] + [lee(CARTO, k) for k in ("03_bordillo_l", "03_acera_isleta_l", "01_muro_contencion_l")])))
    arbol_b = shapely.STRtree(shapely.linestrings(bordes))
    aparca = segmentos(shapely.force_2d(lee(CARTO, "03_aparcamiento_l")))
    arbol_a = shapely.STRtree(shapely.linestrings(aparca))
    kL, kR = distancias(p, n, bordes, arbol_b)
    ta = unit(aparca[:, 1] - aparca[:, 0])
    aL, aR = distancias(p, n, aparca, arbol_a, 14, lambda a, b: np.abs((t[a] * ta[b]).sum(1)) > .9)
    ejes, de = [], []
    for k, x in enumerate(g):
        if v.highway[k] != "service":
            q = segmentos([x])
            ejes.append(q)
            de.append(np.full(len(q), k))
    ejes, de = np.concatenate(ejes), np.concatenate(de)
    te = unit(ejes[:, 1] - ejes[:, 0])
    oL, oR = distancias(p, n, ejes, shapely.STRtree(shapely.linestrings(ejes)), 16, lambda a, b: (de[b] != i[a]) & (np.abs((t[a] * te[b]).sum(1)) > .94))
    comparte_L, comparte_R = (oL < kL) & (oL > 2), (oR < kR) & (oR > 2)
    limL = np.where(comparte_L, oL / 2, np.where((aL < kL) & (aL > 1.2), aL, kL))
    limR = np.where(comparte_R, oR / 2, np.where((aR < kR) & (aR > 1.2), aR, kR))
    ancho = np.array([np.median(x[np.isfinite(x)]) if np.isfinite(x).any() else np.nan for x in np.split(np.where(comparte_L | comparte_R, limL + limR, kL + kR), ini[1:-1])])
    banda = np.array([np.median(x[np.isfinite(x)]) if np.isfinite(x).any() else np.nan for x in np.split(limL + limR, ini[1:-1])])

    # --- Cruces: vertices que comparten tres o mas brazos de calle ---
    q, w = shapely.get_coordinates(g, return_index=True)
    pesa = (v.highway != "service").to_numpy()[w]
    q, w = q[pesa], w[pesa]
    extremo = np.r_[True, w[1:] != w[:-1]] | np.r_[w[1:] != w[:-1], True]
    clave = np.round(q * 20).astype(np.int64)
    _, grupo = np.unique(clave, axis=0, return_inverse=True)
    grupo = grupo.ravel()
    brazos = np.bincount(grupo, weights=np.where(extremo, 1, 2))
    cruces = brazos[grupo] >= 3
    radio = np.zeros(brazos.size)
    np.maximum.at(radio, grupo, np.nan_to_num(ancho[w], nan=8) / 2 + 1.5)
    cruce_xy, cruce_r = q[cruces], np.minimum(radio[grupo[cruces]], 14)
    libre = np.ones(len(p), bool)
    a, b = shapely.STRtree(shapely.points(p)).query(shapely.points(cruce_xy), predicate="dwithin", distance=15).tolist()
    a, b = np.array(a), np.array(b)
    libre[b[np.linalg.norm(p[b] - cruce_xy[a], axis=1) < cruce_r[a]]] = False

    # --- Pasos de peatones ---
    nodos = gpd.read_file(osm, layer="nodos")
    pasos = nodos[(nodos.highway == "crossing") & ~nodos.crossing.isin(["unmarked", "no"]) & (nodos.crossing_markings.fillna("") != "no")].reset_index(drop=True)
    pp = shapely.get_coordinates(pasos.geometry.values)
    j, k = shapely.STRtree(shapely.points(p)).query_nearest(pasos.geometry.values, max_distance=.8, all_matches=False)
    pasos, pp, k = pasos.iloc[j].reset_index(drop=True), pp[j], k
    tp, np_ = t[k], n[k]
    PL, PR = distancias(pp, np_, bordes, arbol_b)
    cabe = np.isfinite(PL) & np.isfinite(PR) & (PL + PR > 2.5) & (PL + PR < 26)
    sin_borde = int((~cabe).sum())
    pasos, pp, k, tp, np_, PL, PR = pasos[cabe].reset_index(drop=True), pp[cabe], k[cabe], tp[cabe], np_[cabe], PL[cabe], PR[cabe]
    kp = k.copy()
    sesgo = np.zeros(len(pp))                    # pasos en diagonal: cuanto avanzan por cada metro de ancho
    peat = gpd.read_file(osm, layer="viario")
    peat = shapely.force_2d(peat[peat.footway == "crossing"].geometry.values)
    a, b = shapely.STRtree(peat).query(shapely.points(pp), predicate="dwithin", distance=.3)
    u = unit(shapely.get_coordinates(shapely.get_point(peat[b], -1)) - shapely.get_coordinates(shapely.get_point(peat[b], 0)))
    lado = (u * np_[a]).sum(1)
    sesgo[a[np.abs(lado) > .7]] = ((u * tp[a]).sum(1) / np.where(np.abs(lado) > 1e-6, lado, 1))[np.abs(lado) > .7]
    sesgo[np.abs(sesgo) < .15] = 0
    with rasterio.open(c.BRUTOS / "ortofoto" / "madrid_2023_25cm.tif") as foto:
        visto = np.array([busca_cebra(foto, *x) for x in zip(pp, unit(tp), np_ + sesgo[:, None] * tp, PL, PR)])
    confirmado = (visto[:, 2] > 2.2) & (visto[:, 1] >= 2) & (visto[:, 1] <= 7.5)
    mueve = np.where(confirmado, visto[:, 0], 0)
    largo_paso = np.where(confirmado, np.clip(np.round(visto[:, 1] * 2) / 2, 2.5, 6), 4.0)
    centro = pp + tp * mueve[:, None]
    estilo = np.where(pasos.crossing_markings == "dots", "puntos", np.where(pasos.crossing_markings == "dashes", "trazos", "cebra"))
    estilo = np.where(confirmado, "cebra", estilo)
    a, b = shapely.STRtree(shapely.points(p)).query(shapely.points(centro), predicate="dwithin", distance=6)
    libre[b[np.linalg.norm(p[b] - centro[a], axis=1) < largo_paso[a] / 2 + 1.6]] = False

    # --- Carriles de cada calle ---
    num = lambda k: pd.to_numeric(v[k], errors="coerce").to_numpy(float).copy() if k in v else np.full(len(v), np.nan)
    carriles, unico = num("lanes"), (v.oneway == "yes").to_numpy() | v.junction.isin(["roundabout", "circular"]).to_numpy() | v.highway.isin(["motorway", "motorway_link"]).to_numpy()
    origen = np.where(np.isfinite(carriles), np.where(v.fuente == "osm", "osm", "ayto_2021"), "")
    medio = shapely.line_interpolate_point(g, .5, normalized=True)
    tm = unit(shapely.get_coordinates(shapely.line_interpolate_point(g, .52, normalized=True)) - shapely.get_coordinates(shapely.line_interpolate_point(g, .48, normalized=True)))
    gm = mun.geometry.values
    a, b = shapely.STRtree(gm).query(medio, predicate="dwithin", distance=7)
    en = shapely.line_locate_point(gm[b], medio[a])
    d = unit(shapely.get_coordinates(shapely.line_interpolate_point(gm[b], en + 1)) - shapely.get_coordinates(shapely.line_interpolate_point(gm[b], np.maximum(en - 1, 0))))
    par = np.abs((d * tm[a]).sum(1)) > .93
    m = pd.DataFrame({"a": a[par], "b": b[par], "n": mun.n_carriles.to_numpy()[b[par]], "d": shapely.distance(gm[b[par]], medio[a[par]])}).sort_values("d")
    del_ayto = np.full(len(v), np.nan)
    for w_, x in m.groupby("a"):
        del_ayto[w_] = x.n.iloc[0] if unico[w_] else x.n.iloc[:2].sum() if len(x) > 1 else np.nan
    falta = ~np.isfinite(carriles) & np.isfinite(del_ayto)
    carriles[falta], origen[falta] = del_ayto[falta], "ayto_2021"
    falta = ~np.isfinite(carriles)
    deducido = np.where(unico, np.clip(np.floor(np.nan_to_num(banda, nan=3.5) / 3.4), 1, 3), np.where(np.nan_to_num(banda, nan=5) >= 5.4, 2, 1))
    carriles[falta], origen[falta] = deducido[falta], "deducido"
    carriles = np.clip(carriles, 1, 6).astype(int)
    ida = num("lanes_forward")
    ida = np.where(unico, carriles, np.where(np.isfinite(ida), ida, np.ceil(carriles / 2))).astype(int)

    # --- Pintura ---
    marcas, tipos = [], []

    def pinta(x, tipo=BLANCA):
        if len(x):
            marcas.append(np.asarray(x, float).reshape(-1, 4, 2))
            tipos.append(np.full(len(marcas[-1]), tipo, np.uint8))

    metros = {}
    recto = lambda x: ndimage.median_filter(x, 31, mode="nearest")
    for k in range(len(g)):
        clase = v.highway[k]
        if clase == "service":
            continue
        z = slice(ini[k], ini[k + 1])
        L, R = limL[z], limR[z]
        hay = np.isfinite(L) & np.isfinite(R)
        if hay.sum() < 6:
            continue
        x = np.arange(len(L))
        L, R = np.interp(x, x[hay], L[hay]), np.interp(x, x[hay], R[hay])
        Ls, Rs = recto(L), recto(R)
        ok = hay & libre[z] & (np.abs(L - Ls) < .8) & (np.abs(R - Rs) < .8) & (Ls + Rs < 24)
        Ls, Rs = (ndimage.uniform_filter1d(y, 9, mode="nearest") for y in (Ls, Rs))
        c_, f_ = carriles[k], ida[k]
        B = float(np.median((Ls + Rs)[ok])) if ok.any() else 0
        if B / c_ < 2.45:                        # no caben los carriles que dice el dato: se pinta solo lo que cabe
            c_ = max(1, int(B // 2.75))
            f_ = c_ if unico[k] else (c_ + 1) // 2
        rapida = clase in RAPIDA
        trazo, vano, an = (3.5, 9.0, .15) if rapida else (2.0, 5.5, .10)
        tramo = np.flatnonzero(np.diff(np.r_[False, ok, False].astype(int)))
        for a0, b0 in zip(tramo[::2], tramo[1::2]):
            if b0 - a0 < 7:
                continue
            P, N, l, r = p[z][a0:b0], n[z][a0:b0], Ls[a0:b0], Rs[a0:b0]
            en = lambda f: P + N * (-r + (l + r) * f)[:, None]
            for h in range(1, c_):
                if not unico[k] and h == f_:     # separa los dos sentidos
                    if c_ >= 4:
                        for lado_ in (-.12, .12):
                            pinta(cinta(P + N * (-r + (l + r) * h / c_ + lado_)[:, None], .10))
                    elif B >= 6 or clase in MAYOR:
                        pinta(trazos(en(h / c_), .10, trazo, vano))
                else:
                    pinta(trazos(en(h / c_), an, trazo, vano))
                metros["divisorias"] = metros.get("divisorias", 0) + b0 - a0
            # calzada compartida con otra calle de OSM en sentido contrario: la separa una doble continua, y la pinta una de las dos
            cl = comparte_L[z][a0:b0]
            if cl.mean() > .8 and unico[k]:
                otra = oL[z][a0:b0]
                pinta(cinta(P + N * (otra / 2 - .10)[:, None], .10))
                metros["separa_sentidos"] = metros.get("separa_sentidos", 0) + b0 - a0
            if rapida:
                for f in (.012, .988):
                    pinta(cinta(en(f), .15))

    # Pasos y lineas de detencion
    regulado = (pasos.crossing == "traffic_signals").to_numpy() | (pasos.crossing_signals == "yes").to_numpy()
    sem = shapely.STRtree(gpd.read_file(c.PROCESADOS / "mobiliario.gpkg", layer="semaforos").geometry.values)
    regulado |= np.isin(np.arange(len(pp)), sem.query(shapely.points(centro), predicate="dwithin", distance=9)[0])
    qL, qR = distancias(centro, np_, bordes, arbol_b)
    # al mover el paso cambia el ancho, pero no de golpe: si se dispara es que se ha metido en el cruce
    raro = ~np.isfinite(qL + qR) | (np.abs(qL + qR - PL - PR) > 3)
    PL, PR = np.where(raro, PL, qL), np.where(raro, PR, qR)
    for q_ in range(len(pp)):
        W, T, N = PL[q_] + PR[q_], tp[q_], np_[q_]
        if estilo[q_] == "cebra":
            k_ = max(1, int((W + .25) // 1.0))
            off = -PR[q_] + (W - (k_ - .5)) / 2 + .25 + np.arange(k_)
            pinta(cuadro(centro[q_] + (N + T * sesgo[q_]) * off[:, None], T[None], N[None], largo_paso[q_], .5))
        else:
            k_ = max(1, int(W // 1.0))
            off = -PR[q_] + (W - (k_ - .5)) / 2 + .25 + np.arange(k_)
            for f in (-1, 1):
                pinta(cuadro(centro[q_] + (N + T * sesgo[q_]) * off[:, None] + T * f * (largo_paso[q_] / 2 - .25), T[None], N[None], .5, .5))
        if regulado[q_]:
            w_ = i[kp[q_]]
            l, r = min(PL[q_], limL[kp[q_]]), min(PR[q_], limR[kp[q_]])
            corte = -r + (l + r) * (ida[w_] / carriles[w_] if not unico[w_] else 1)
            for (s0, s1), sentido in ((((-r, corte), -1),) if unico[w_] else (((-r, corte), -1), ((corte, l), 1))):
                if s1 - s0 > 1.5:
                    m_ = (s0 + s1) / 2
                    pinta(cuadro((centro[q_] + (N + T * sesgo[q_]) * m_ + T * sentido * (largo_paso[q_] / 2 + 1.2))[None], T[None], (N + T * sesgo[q_])[None], .4, s1 - s0 - .3))

    # Ceda el paso y stop: en la direccion que diga el dato o, si no la dice, hacia el extremo mas cercano
    para = nodos[nodos.highway.isin(["give_way", "stop"])]
    a, b = shapely.STRtree(shapely.points(p)).query_nearest(para.geometry.values, max_distance=.8, all_matches=False)
    largo_g = shapely.length(g)
    for q_, m_ in zip(a, b):
        f, w_ = para.iloc[q_], i[m_]
        hacia = {"forward": 1, "backward": -1}.get(f.direction, 1 if unico[w_] or s[m_] > largo_g[w_] / 2 else -1)
        T, N = t[m_] * hacia, n[m_] * hacia
        l, r = (limL[m_], limR[m_]) if hacia > 0 else (limR[m_], limL[m_])
        if not np.isfinite(l + r) or l + r > 16:
            l, r = np.nan_to_num(banda[w_], nan=6) / 2, np.nan_to_num(banda[w_], nan=6) / 2
        izq = l if unico[w_] else -r + (l + r) / 2
        W = izq + r
        if f.highway == "stop":
            pinta(cuadro((p[m_] + N * (izq - r) / 2)[None], T[None], N[None], .4, W - .3))
        else:
            k_ = max(1, int((W + .1) // 1.2))
            off = -r + (W - (k_ * 1.2 - .4)) / 2 + .4 + np.arange(k_) * 1.2
            pinta(cuadro(p[m_] + N * off[:, None], T[None], N[None], .4, .8))
            base, punta = p[m_] + N * (izq - r) / 2 - T * 2.2, p[m_] + N * (izq - r) / 2 - T * 5.8      # la punta mira al conductor
            v3 = np.array([base - N * .6, base + N * .6, punta])
            for x, y in ((0, 1), (1, 2), (2, 0)):
                pinta(cinta(np.stack([v3[x], v3[y]]), .16))

    # Flechas de los carriles que las tienen
    for k in np.flatnonzero(v.turn_lanes.fillna("").str.contains("[a-z]").to_numpy()):
        giros = v.turn_lanes[k].split("|")       # de izquierda a derecha en el sentido de la marcha
        z = slice(ini[k], ini[k + 1])
        for atras in (7.0, 24.0):
            m_ = ini[k] + int(np.abs(s[z] - (largo_g[k] - atras)).argmin())
            if largo_g[k] < atras + 6 or not np.isfinite(limL[m_] + limR[m_]) or limL[m_] + limR[m_] > 24:
                continue
            for h, giro in enumerate(giros):
                en_ = p[m_] + n[m_] * (limL[m_] - (limL[m_] + limR[m_]) * (h + .5) / len(giros))
                for x in giro.split(";"):
                    for forma in FLECHA.get(x.replace("slight_", "").strip(), []):
                        f = np.array(forma)
                        pinta((en_ - n[m_] * f[:, :1] + t[m_] * (f[:, 1:] - 2.5))[None])

    marcas, tipos = np.concatenate(marcas), np.concatenate(tipos)
    area = ((marcas[:, 2] - marcas[:, 0])[:, 0] * (marcas[:, 3] - marcas[:, 1])[:, 1] - (marcas[:, 2] - marcas[:, 0])[:, 1] * (marcas[:, 3] - marcas[:, 1])[:, 0]) / 2
    marcas[area < 0] = marcas[area < 0][:, ::-1]
    bien = np.isfinite(marcas).all((1, 2)) & (np.abs(area) > 1e-3) & (np.abs(area) < 40)
    np.savez(c.PROCESADOS / "osm" / "marcas.npz", marcas=marcas[bien], tipo=tipos[bien])
    np.savez(c.PROCESADOS / "osm" / "banda.npz", via=i, s=s, izq=np.where(np.isfinite(limL), limL, np.nan), der=np.where(np.isfinite(limR), limR, np.nan))      # la calzada libre a cada lado del eje, por tramo

    salida = c.PROCESADOS / "osm" / "viario.gpkg"
    salida.unlink(missing_ok=True)
    tr = gpd.GeoDataFrame({"osm_id": v.osm_id, "clase": v.highway, "nombre": v.name, "unico": unico, "carriles": carriles, "ida": ida, "carriles_segun": origen, "ancho_m": ancho.round(2), "banda_m": banda.round(2),
                           "largo_m": largo_g.round(1), "vel": num("maxspeed"), "fuente": v.fuente, "zona": v.zona}, geometry=g, crs=c.EPSG)
    tr.to_file(salida, layer="tramos", driver="GPKG")
    gpd.GeoDataFrame({"osm_id": pasos.osm_id, "estilo": estilo, "en_ortofoto": confirmado, "contraste": visto[:, 2].round(1), "movido_m": mueve.round(2), "largo_m": largo_paso, "ancho_m": (PL + PR).round(1), "regulado": regulado, "zona": pasos.zona},
                     geometry=shapely.points(centro), crs=c.EPSG).to_file(salida, layer="pasos", driver="GPKG")
    serio = tr[tr.clase != "service"]
    r = {"tramos": len(tr), "km": round(largo_g.sum() / 1000, 1), "km_por_origen_de_los_carriles": (serio.groupby("carriles_segun").largo_m.sum() / 1000).round(1).to_dict(),
         "pasos": len(pp), "pasos_vistos_en_la_ortofoto": int(confirmado.sum()), "pasos_sin_bordillo_a_los_lados": sin_borde, "movidos_p50_m": round(float(np.median(np.abs(mueve[confirmado]))), 2), "movidos_p95_m": round(float(np.percentile(np.abs(mueve[confirmado]), 95)), 2),
         "regulados": int(regulado.sum()), "marcas": int(bien.sum()), "m_divisorias": int(metros.get("divisorias", 0)), "m_separa_sentidos": int(metros.get("separa_sentidos", 0))}
    c.guarda_resultado("viario", r)
    print(r, f"\n{time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
