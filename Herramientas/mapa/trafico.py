"""Red de carriles por la que van los coches y el GPS: un camino por carril, los enlaces de cada cruce y los semaforos.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/trafico.py

Sentidos, carriles y nombres salen de OpenStreetMap (viario.py); el ancho libre, de los bordillos y las lineas de aparcamiento de la cartografia.
Los giros prohibidos no estan: son relaciones de OpenStreetMap y GDAL pierde el papel de cada miembro. El reparto de los semaforos en dos
fases es deducido, no el del Ayuntamiento.

Salida (ODbL): Content/LatinaSur/Generado/Datos/red_trafico.bin, que leen LatinaSurTrafico y el GPS, y resultados/trafico.json.
Formato, todo en int32 y float32 y en cm del juego: "LST1"; numero de carriles, puntos, enlaces, choques, cruces y cabezas;
carriles (punto, cuantos, largo, cm/s, enlace, cuantos, choque, cuantos, cruce, grupo, tipo, rango); puntos (x, y, z); enlaces; choques;
cruces (x, y, z, eje, desfase, fases) y cabezas de semaforo (x, y, z de la luz de arriba, giro, de peatones, cruce, grupo).
tipo: 0 carril de calle, 1 enlace dentro de un cruce, +2 si es de servicio. rango: 0 autovia ... 6 servicio.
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
from scipy import ndimage

import comun as c
import copias
import malla_suelo as ms

SALE = c.PROYECTO / "Content/LatinaSur/Generado/Datos/red_trafico.bin"
RANGO = {"motorway": 0, "trunk": 0, "motorway_link": 1, "trunk_link": 1, "primary": 2, "primary_link": 2, "secondary": 3, "secondary_link": 3,
         "tertiary": 4, "tertiary_link": 4, "unclassified": 4, "residential": 5, "living_street": 5, "service": 6}
KMH = (80, 45, 50, 45, 40, 30, 15)
PASO = 3.0                                       # metros entre puntos de un carril
CARRIL = 3.0                                     # ancho cuando no se sabe
LADO = 1.05                                      # lo que ocupa un coche a cada lado del eje del carril, con holgura


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def rumbo(v) -> float:
    """Grados desde el este hacia el norte."""
    return float(np.degrees(np.arctan2(v[1], v[0])))


def difer(a, b) -> float:
    return (a - b + 180) % 360 - 180


def aparcados(clases, terreno) -> tuple[np.ndarray, np.ndarray]:
    """Centro y direccion de todos los coches aparcados del mapa, los mismos que ponen los paquetes."""
    sitios, giros = [], []
    for x in c.celdas().itertuples():
        x0, y0, x1, y1 = x.geometry.bounds
        caja = (x0 - 12, y0 - 12, x1 + 12, y1 + 12)
        r = copias.coches((x0, y0, x1, y1), ms.Raster("clases_50cm.tif", caja, 1), ms.Raster("mds_50cm.tif", caja), ms.Raster("terreno_50cm.tif", caja))
        for f in r.values():
            sitios.append(f[:, :2])
            giros.append(f[:, 2])
    return (np.concatenate(sitios), np.concatenate(giros)) if sitios else (np.zeros((0, 2)), np.zeros(0))


def libera(p, nz, clases, estorbos, ejes) -> tuple[np.ndarray, np.ndarray]:
    """Hueco de calzada sin coches aparcados ni muebles a lo largo de una calle: cuanto llega a la izquierda y a la derecha de su eje."""
    o = np.arange(-13, 13.01, .25)
    q = p[:, None] + nz[:, None] * o[None, :, None]
    via = np.isin(clases.cerca(q[..., 0], q[..., 1]), [copias.COD[n] for n in ("calzada", "asfalto", "vado")])
    choca = np.zeros(via.shape, bool)
    i, j = estorbos.query(shapely.linestrings(np.stack([q[:, 0], q[:, -1]], 1)), predicate="intersects")
    if len(i):
        corte = shapely.intersection(shapely.linestrings(np.stack([q[i, 0], q[i, -1]], 1)), estorbos.geometries[j])
        b = shapely.bounds(corte)
        ok = np.isfinite(b[:, 0])
        medio, largo = shapely.get_coordinates(shapely.centroid(corte[ok])), shapely.length(corte[ok])
        d = ((medio - p[i[ok]]) * nz[i[ok]]).sum(1)
        for fila, a, z in zip(i[ok], d - largo / 2 - .1, d + largo / 2 + .1):
            choca[fila, (o > a) & (o < z)] = True
    libre = via & ~choca
    # El paso esta donde hay hueco a lo largo de toda la calle: se busca una sola vez y despues se sigue
    puntos = ndimage.uniform_filter1d(libre.mean(0), 11, mode="constant") - .012 * np.abs(o - ejes)
    aqui = int(np.argmax(puntos))
    izq, der = np.full(len(p), np.nan), np.full(len(p), np.nan)
    for k, fila in enumerate(libre):
        z = np.flatnonzero(np.diff(np.r_[False, fila, False].astype(int)))
        trozos = [(a, b - 1) for a, b in zip(z[::2], z[1::2]) if (b - a) * .25 >= 2.2]
        if trozos:
            a, b = min(trozos, key=lambda u: max(u[0] - aqui, aqui - u[1], 0))
            if max(a - aqui, aqui - b, 0) <= 6:
                der[k], izq[k] = o[a], o[b]
    return izq, der


def main() -> int:
    t0 = time.monotonic()
    v = gpd.read_file(c.PROCESADOS / "osm" / "viario.gpkg", layer="tramos")
    b = np.load(c.PROCESADOS / "osm" / "banda.npz")
    corte = np.searchsorted(b["via"], np.arange(len(v) + 1))
    g = shapely.force_2d(v.geometry.values)
    rango = v.clase.map(RANGO).to_numpy()
    nodos = gpd.read_file(c.PROCESADOS / "osm" / "osm.gpkg", layer="nodos")
    luces = shapely.get_coordinates(nodos[nodos.highway == "traffic_signals"].geometry.values)
    pasos = gpd.read_file(c.PROCESADOS / "osm" / "viario.gpkg", layer="pasos")
    xy_paso = shapely.get_coordinates(pasos.geometry.values)

    # --- Nudos: vertices que comparten las vias --------------------------------------------------------------------
    q, w = shapely.get_coordinates(g, return_index=True)
    extremo = np.r_[True, w[1:] != w[:-1]] | np.r_[w[1:] != w[:-1], True]
    _, nudo = np.unique(np.round(q * 20).astype(np.int64), axis=0, return_inverse=True)
    nudo = nudo.ravel()
    brazos = np.bincount(nudo, weights=np.where(extremo, 1, 2))
    donde = np.zeros((brazos.size, 2))
    donde[nudo] = q
    serio = np.zeros(brazos.size)
    np.add.at(serio, nudo, np.where(extremo, 1, 2) * (rango[w] < 6))
    cruce = np.flatnonzero(serio >= 3)
    # Un semaforo lejos de cualquier cruce es un paso de peatones con luces: tambien parte la calle
    if len(luces):
        lejos = np.array([np.linalg.norm(donde[cruce] - p, axis=1).min() > 26 for p in luces])
        arbol = shapely.STRtree(shapely.points(donde))
        suelto = arbol.query_nearest(shapely.points(luces[lejos]), max_distance=1.0, all_matches=False)[1]
    else:
        suelto = np.zeros(0, int)
    parte = np.zeros(brazos.size, bool)
    parte[(brazos >= 3)] = True
    parte[suelto] = True

    # --- Tramos entre nudos ----------------------------------------------------------------------------------------
    tramos = []                                  # via, s0, s1, nudo0, nudo1
    ini = np.flatnonzero(np.r_[True, w[1:] != w[:-1]])
    fin = np.r_[ini[1:], len(w)]
    for k, (a, z) in enumerate(zip(ini, fin)):
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q[a:z], axis=0), axis=1))]
        corta = [0] + [j for j in range(1, z - a - 1) if parte[nudo[a + j]]] + [z - a - 1]
        for i, j in zip(corta[:-1], corta[1:]):
            if s[j] - s[i] > .5:
                tramos.append((k, s[i], s[j], nudo[a + i], nudo[a + j]))
    por_nudo: dict[int, list[tuple[int, int]]] = {}
    for t, (_, _, _, a, z) in enumerate(tramos):
        por_nudo.setdefault(a, []).append((t, 0))
        por_nudo.setdefault(z, []).append((t, 1))

    # --- Cruces: nudos a menos de 28 m unidos por tramos cortos ----------------------------------------------------
    padre = np.arange(brazos.size)

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    es_cruce = np.zeros(brazos.size, bool)
    es_cruce[cruce] = True
    es_cruce[suelto] = True
    for k, s0, s1, a, z in tramos:
        if rango[k] < 6 and es_cruce[a] and es_cruce[z] and s1 - s0 < 28:
            padre[raiz(a)] = raiz(z)
    grupo_de = np.array([raiz(i) if es_cruce[i] else -1 for i in range(brazos.size)])
    cop = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    cop = cop[cop.modelo.isin(["semaforo_coches", "semaforo_peatones"])].reset_index(drop=True)
    cabeza = cop[["e", "n"]].to_numpy()
    con_luz = {}
    for r in np.unique(grupo_de[grupo_de >= 0]):
        p = donde[grupo_de == r]
        cerca = lambda x, d: len(x) and np.min(np.linalg.norm(x[:, None] - p[None], axis=2), axis=1) < d
        n_osm = int(np.sum(cerca(luces, 24)))
        if n_osm:
            con_luz[r] = len(con_luz)

    # --- Carriles de cada tramo ------------------------------------------------------------------------------------
    ancho = v.ancho_m.fillna(8).to_numpy()
    carriles_xy, info, de_tramo = [], [], {}     # info: vel, tipo, rango, cruce al final, grupo
    dir_tramo = {}
    n_estrechos = 0
    for t, (k, s0, s1, a, z) in enumerate(tramos):
        largo = s1 - s0
        i0, i1 = corte[k], corte[k + 1]
        sb, L, R = b["s"][i0:i1], b["izq"][i0:i1].copy(), b["der"][i0:i1].copy()
        n = max(1, int(v.carriles[k]))
        doble = not v.unico[k]
        ida = min(max(1, int(v.ida[k])), n)
        vuelta = 0 if not doble else max(1, n - ida)
        n = ida + vuelta
        for lado in (L, R):
            mal = ~np.isfinite(lado)
            relleno = np.nanmedian(lado) if (~mal).any() else n * CARRIL / 2
            lado[mal] = relleno
        ventana = min(9, len(L) // 2 * 2 + 1)
        L, R = (ndimage.uniform_filter1d(ndimage.median_filter(x, ventana, mode="nearest"), ventana, mode="nearest") for x in (L, R))
        # Recorte junto a los nudos: la mitad de la calle que cruza, o hasta detras del paso de peatones
        quita = []
        for extremo_, nd in ((0, a), (1, z)):
            otros = [x for x in por_nudo[nd] if x != (t, extremo_)]
            if not es_cruce[nd] or not otros:
                quita.append((0.0, 0.0))
                continue
            r = min(11.0, max(min(ancho[tramos[o][0]], 20) / 2 + 1.5 for o, _ in otros)) if nd not in suelto else 1.0
            para = r
            linea = g[k]
            cerca = np.flatnonzero(np.linalg.norm(xy_paso - donde[nd], axis=1) < 24)
            for j in cerca:
                s_ = shapely.line_locate_point(linea, shapely.points(xy_paso[j]))
                if s0 - .1 <= s_ <= s1 + .1 and shapely.distance(linea, shapely.points(xy_paso[j])) < 2:
                    d_ = (s_ - s0) if extremo_ == 0 else (s1 - s_)
                    if d_ < 20:
                        para = max(para, d_ + float(pasos.largo_m[j]) / 2 + 1.2)
            quita.append((min(r, largo * .35), min(para, largo * .55)))
        dir_tramo[t] = (unit(shapely.get_coordinates(shapely.line_interpolate_point(g[k], min(s0 + 6, s1)))[0] - donde[a]),
                        unit(donde[z] - shapely.get_coordinates(shapely.line_interpolate_point(g[k], max(s1 - 6, s0)))[0]))
        de_tramo[t] = ([], [])
        for sentido in ((0, 1) if doble else (0,)):
            cuantos = ida if sentido == 0 else vuelta
            sale, llega = (quita[0][0], quita[1][1]) if sentido == 0 else (quita[1][0], quita[0][1])
            desde, hasta = (s0 + sale, s1 - llega) if sentido == 0 else (s1 - sale, s0 + llega)
            m = max(2, int(np.ceil(abs(hasta - desde) / PASO)) + 1)
            s = np.linspace(desde, hasta, m)
            p = shapely.get_coordinates(shapely.line_interpolate_point(g[k], s))
            tg = unit(shapely.get_coordinates(shapely.line_interpolate_point(g[k], np.minimum(s + 1.5, g[k].length))) - shapely.get_coordinates(shapely.line_interpolate_point(g[k], np.maximum(s - 1.5, 0))))
            nz = np.column_stack([-tg[:, 1], tg[:, 0]])
            l, r = np.interp(s, sb, L), np.interp(s, sb, R)
            total = np.clip(l + r, 2.4, None)
            cada = np.minimum(total / n, 3.6)
            for i in range(cuantos):
                if n == 1 or (n == 2 and doble and (total < 4.6).mean() > .5):
                    d = (l - r) / 2          # calle en la que solo cabe uno
                    n_estrechos += doble
                elif sentido == 0:
                    d = -r + total / 2 - (n / 2 - i - .5) * cada
                else:
                    d = -r + total / 2 + (n / 2 - i - .5) * cada
                de_tramo[t][sentido].append(len(carriles_xy))
                carriles_xy.append(p + nz * d[:, None])
                nd = z if sentido == 0 else a
                cr = con_luz.get(grupo_de[nd], -1) if es_cruce[nd] else -1
                # dentro del propio cruce ya no se para
                if cr >= 0 and es_cruce[a] and es_cruce[z] and grupo_de[a] == grupo_de[z] and largo < 28:
                    cr = -1
                tope = v.vel[k] if np.isfinite(v.vel[k]) else KMH[rango[k]]
                info.append([min(tope, KMH[rango[k]] + 10) / 3.6, 2 if rango[k] == 6 else 0, rango[k], cr, t if sentido == 0 else -1 - t])

    # --- Se apartan de los coches aparcados ------------------------------------------------------------------------
    todo = np.concatenate(carriles_xy)
    caja = (*(todo.min(0) - 20), *(todo.max(0) + 20))
    clases, suelo = ms.Raster("clases_50cm.tif", caja, 1), ms.Raster("alturas_suelo_50cm.tif", caja)
    coche, giro_ = aparcados(clases, suelo)
    a_ = np.radians(-giro_)                      # el giro del juego va al reves que el de los mapas
    f = np.column_stack([np.cos(a_), np.sin(a_)]) * 2.2
    l_ = np.column_stack([-np.sin(a_), np.cos(a_)]) * .92
    bultos = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    radio = bultos.modelo.map(lambda m: .75 if m.startswith("contenedor") else .22 if m.startswith(("arbol", "farola", "semaforo_poste", "senal", "bolardo", "papelera", "parada_poste")) else 0).to_numpy(float)
    cajas = shapely.STRtree(np.concatenate([shapely.polygons(np.stack([coche - f - l_, coche + f - l_, coche + f + l_, coche - f + l_], 1)),
                                            shapely.buffer(shapely.points(bultos[["e", "n"]].to_numpy()[radio > 0]), radio[radio > 0], quad_segs=2)]))
    choca = lambda p: len(cajas.query(shapely.buffer(shapely.linestrings(p), .85, cap_style="flat"), predicate="intersects"))
    antes = recolocadas = 0
    for t, (ida_, vuelta_) in de_tramo.items():
        suyos = ida_ + vuelta_
        mal = sum(choca(carriles_xy[i]) for i in suyos)
        antes += mal
        if not mal:
            continue
        k, s0, s1 = tramos[t][:3]
        s = np.linspace(s0, s1, max(3, int((s1 - s0) / 2) + 1))
        en = lambda q: shapely.get_coordinates(shapely.line_interpolate_point(g[k], np.clip(q, 0, g[k].length)))
        p, tg = en(s), unit(en(s + 2.5) - en(s - 2.5))
        nz = np.column_stack([-tg[:, 1], tg[:, 0]])
        medio = np.mean([np.median(((carriles_xy[i][:, None] - p[None]) * nz[None]).sum(2)[np.arange(len(carriles_xy[i])), np.argmin(np.linalg.norm(carriles_xy[i][:, None] - p[None], axis=2), 1)]) for i in suyos])
        izq, der = libera(p, nz, clases, cajas, medio)
        if np.isfinite(izq).mean() < .4:
            continue
        # Entre dos coches en bateria hay hueco, pero no paso: manda lo estrecho de cada 18 m
        izq, der = (ndimage.uniform_filter1d(pd.Series(u).interpolate(limit_direction="both").rolling(9, center=True, min_periods=1).quantile(z).to_numpy(), 5, mode="nearest") for u, z in ((izq, .12), (der, .88)))
        n = len(suyos)
        ancho_ = np.clip(izq - der, 2.2, None)
        junto = n == 1 or np.median(ancho_) < 2.45 * n
        nuevo = {}
        for sentido, lista in enumerate((ida_, vuelta_)):
            for i_, i in enumerate(lista):
                viejo = carriles_xy[i]
                u = np.clip(shapely.line_locate_point(g[k], shapely.points(viejo)), s0, s1)
                l, r = np.interp(u, s, izq), np.interp(u, s, der)
                cada = np.minimum((l - r) / n, 3.6)
                d = (l + r) / 2 + (0 if junto else -1 if sentido == 0 else 1) * (n / 2 - i_ - .5) * cada
                nuevo[i] = en(u) + np.column_stack([np.interp(u, s, nz[:, 0]), np.interp(u, s, nz[:, 1])]) * np.asarray(d)[:, None]
        if sum(choca(q) for q in nuevo.values()) < mal:
            recolocadas += 1
            for i, q in nuevo.items():
                carriles_xy[i] = q
    # Y del bordillo: el eje de OpenStreetMap a veces va a menos de un metro de la acera, y una furgoneta no cabe
    orilla = ms.Raster("clases_50cm.tif", caja, 1)
    orilla.m = (ndimage.distance_transform_edt(np.isin(orilla.m[0], [copias.COD[n] for n in ("calzada", "asfalto", "vado")])) * .5 - .25)[None]
    lados = np.arange(-1.4, 1.41, .1)
    lados = lados[np.argsort(np.abs(lados), kind="stable")]
    arrimados = 0
    pegados = quedan = 0
    for i, p in enumerate(carriles_xy):
        tg = unit(np.gradient(p, axis=0))
        nz = np.column_stack([-tg[:, 1], tg[:, 0]])
        q = p[:, None] + nz[:, None] * lados[None, :, None]
        holgura = np.minimum(orilla.lee(q[..., 0].ravel(), q[..., 1].ravel(), 0).reshape(q.shape[:2]), 1.6)
        if holgura[:, np.flatnonzero(np.abs(lados) < 1e-6)[0]].min() < 1.5:
            mejor = lados[np.argmax(holgura > holgura.max(1)[:, None] - .06, 1)]
            mejor = ndimage.uniform_filter1d(ndimage.maximum_filter1d(np.maximum(mejor, 0), 3) - ndimage.maximum_filter1d(np.maximum(-mejor, 0), 3), 3, mode="nearest")
            carriles_xy[i] = p = p + nz * mejor[:, None]
            arrimados += int(np.abs(mejor).max() > .2)
        hueco = []
        for signo in (1, -1):
            j, d = cajas.query_nearest(shapely.linestrings(np.stack([p, p + nz * signo * LADO], 1)), max_distance=.8, return_distance=True, all_matches=False)
            x = np.zeros(len(p))
            x[j[0]] = .8 - d
            hueco.append(x)
        mueve = np.clip(hueco[1] - hueco[0], -1.1, 1.1)
        mueve = ndimage.uniform_filter1d(ndimage.maximum_filter1d(np.maximum(mueve, 0), 5) - ndimage.maximum_filter1d(np.maximum(-mueve, 0), 5), 3, mode="nearest")
        carriles_xy[i] = p + nz * mueve[:, None]
        pegados += int(choca(carriles_xy[i]) > 0)
        quedan += choca(carriles_xy[i])

    # --- Enlaces dentro de los nudos -------------------------------------------------------------------------------
    enlaces: list[list[int]] = [[] for _ in carriles_xy]
    de_nudo: dict[int, list[int]] = {}
    n_calle = len(carriles_xy)
    for nd, brazo in por_nudo.items():
        entran, salen = [], []
        for t, ex in brazo:
            ida_, vuelta_ = de_tramo[t]
            if ex == 1:
                if ida_:
                    entran.append((t, ida_, dir_tramo[t][1]))
                if vuelta_:
                    salen.append((t, vuelta_, -dir_tramo[t][1]))
            else:
                if vuelta_:
                    entran.append((t, vuelta_, -dir_tramo[t][0]))
                if ida_:
                    salen.append((t, ida_, dir_tramo[t][0]))
        for te, le, de in entran:
            opciones = [(ts, ls, difer(rumbo(ds), rumbo(de))) for ts, ls, ds in salen if ts != te]
            opciones = [o for o in opciones if abs(o[2]) < 150]
            for ts, ls, ang in opciones:
                ne, ns = len(le), len(ls)
                if len(opciones) == 1 or abs(ang) < 38:
                    pares = [(i, min(i, ns - 1)) for i in range(ne)] + [(ne - 1, j) for j in range(ne, ns)]
                elif ang < 0:
                    pares = [(0, 0)] + ([(1, 1)] if ne > 2 and ns > 1 else [])
                else:
                    pares = [(ne - 1, ns - 1)] + ([(ne - 2, ns - 2)] if ne > 2 and ns > 1 else [])
                for i, j in pares:
                    a, z = le[i], ls[j]
                    p0, p1 = carriles_xy[a][-1], carriles_xy[z][0]
                    d = np.linalg.norm(p1 - p0)
                    if d < 1.5:
                        enlaces[a].append(z)
                        continue
                    d0, d1 = unit(carriles_xy[a][-1] - carriles_xy[a][-2]), unit(carriles_xy[z][1] - carriles_xy[z][0])
                    m = max(3, int(np.ceil(d / 1.8)) + 1)
                    u = np.linspace(0, 1, m)[:, None]
                    k_ = .42 * d
                    x = (1 - u) ** 3 * p0 + 3 * (1 - u) ** 2 * u * (p0 + d0 * k_) + 3 * (1 - u) * u ** 2 * (p1 - d1 * k_) + u ** 3 * p1
                    giro = abs(difer(rumbo(d1), rumbo(d0)))
                    radio = d / max(2 * np.sin(np.radians(min(giro, 179)) / 2), .05)
                    nuevo = len(carriles_xy)
                    carriles_xy.append(x)
                    servicio = 2 if info[a][1] == 2 or info[z][1] == 2 else 0
                    info.append([min(np.sqrt(2.2 * radio), info[a][0], max(info[z][0], 4)), 1 + servicio, info[a][2], -1, 0])
                    enlaces.append([z])
                    enlaces[a].append(nuevo)
                    de_nudo.setdefault(grupo_de[nd] if es_cruce[nd] else nd, []).append((nuevo, a))

    # --- Enlaces que se cruzan -------------------------------------------------------------------------------------
    choques: list[list[int]] = [[] for _ in carriles_xy]
    for lista in de_nudo.values():
        if len(lista) < 2:
            continue
        ls = shapely.linestrings([x for k, _ in lista for x in carriles_xy[k]], indices=np.repeat(np.arange(len(lista)), [len(carriles_xy[k]) for k, _ in lista]))
        i, j = shapely.STRtree(ls).query(ls, predicate="dwithin", distance=1.7)
        for x, y in zip(i, j):
            if x != y and lista[x][1] != lista[y][1]:
                choques[lista[x][0]].append(lista[y][0])

    # --- Fases de los semaforos ------------------------------------------------------------------------------------
    eje, centro = {}, {}
    for r, k in con_luz.items():
        p = donde[grupo_de == r]
        centro[k] = p.mean(0)
        entradas = [(info[i][2], -np.linalg.norm(carriles_xy[i][-1] - carriles_xy[i][0]), rumbo(carriles_xy[i][-1] - carriles_xy[i][-2])) for i in range(n_calle) if info[i][3] == k]
        eje[k] = min(entradas)[2] if entradas else 0.0
    grupos = np.zeros(len(carriles_xy), int)
    dos = {k: False for k in con_luz.values()}
    for i in range(n_calle):
        k = info[i][3]
        if k >= 0:
            d = abs(difer(rumbo(carriles_xy[i][-1] - carriles_xy[i][-2]), eje[k])) % 180
            grupos[i] = int(45 <= d <= 135)
            dos[k] |= bool(grupos[i])

    # --- Alturas y escritura ---------------------------------------------------------------------------------------
    cuantos = np.array([len(x) for x in carriles_xy])
    p = np.concatenate(carriles_xy)
    z = suelo.del_suelo(clases, p[:, 0], p[:, 1])
    z = np.where(np.isfinite(z), z, 0)
    x, y, h = c.a_unreal(p[:, 0], p[:, 1], z)
    puntos = np.column_stack([x, y, h]).astype(np.float32)
    desde = np.r_[0, np.cumsum(cuantos)]
    tramo = np.linalg.norm(np.diff(puntos[:, :2], axis=0), axis=1)
    acum = np.r_[0, np.cumsum(tramo)]
    largos = acum[desde[1:] - 1] - acum[desde[:-1]]
    ne, nc = np.array([len(e) for e in enlaces]), np.array([len(e) for e in choques])
    ie, ic = np.r_[0, np.cumsum(ne)], np.r_[0, np.cumsum(nc)]
    tipo = np.dtype([("p", "<i4"), ("n", "<i4"), ("largo", "<f4"), ("vel", "<f4"), ("e", "<i4"), ("ne", "<i4"), ("c", "<i4"), ("nc", "<i4"), ("cruce", "<i4"), ("grupo", "<i4"), ("tipo", "<i4"), ("rango", "<i4")])
    car = np.zeros(len(carriles_xy), tipo)
    car["p"], car["n"], car["largo"], car["vel"] = desde[:-1], cuantos, largos, [i[0] * 100 for i in info]
    car["e"], car["ne"], car["c"], car["nc"] = ie[:-1], ne, ic[:-1], nc
    car["cruce"], car["grupo"], car["tipo"], car["rango"] = [i[3] for i in info], grupos, [i[1] for i in info], [i[2] for i in info]
    cru = np.zeros((len(con_luz), 6), np.float32)
    for k in con_luz.values():
        zc = float(suelo.del_suelo(clases, *centro[k][:, None])[0])
        cru[k] = [*(float(u) for u in c.a_unreal(*centro[k], zc)), -eje[k], (k * 7.3) % 40, 2 if dos[k] else 1]
    zb = suelo.del_suelo(clases, cabeza[:, 0], cabeza[:, 1])
    peaton = (cop.modelo == "semaforo_peatones").to_numpy()
    cx, cy, cz = c.a_unreal(cabeza[:, 0], cabeza[:, 1], np.where(np.isfinite(zb), zb, 0) + np.where(peaton, 2.595, 3.095))
    cab = np.zeros((len(cop), 7), np.float32)
    centros = np.array([centro[k] for k in range(len(con_luz))]) if con_luz else np.zeros((0, 2))
    d = np.linalg.norm(cabeza[:, None] - centros[None], axis=2)
    cual = np.where(d.min(1) < 45, d.argmin(1), -1)
    ejes = np.array([eje[k] for k in range(len(con_luz))])
    giro = cop.giro.to_numpy()                   # del juego: al reves que `rumbo`, que es el de los mapas
    # la cabeza mira a quien llega: su direccion es la contraria a la marcha. La de peatones mira a lo largo del paso, que cruza la calle
    fuera_eje = np.abs((-giro - ejes[cual] + 180) % 360 - 180) % 180
    por_eje = (fuera_eje >= 45) & (fuera_eje <= 135)
    cab[:] = np.column_stack([cx, cy, cz, giro, peaton, cual, np.where(peaton, ~por_eje, por_eje)])
    SALE.parent.mkdir(parents=True, exist_ok=True)
    with open(SALE, "wb") as f:
        f.write(b"LST1")
        f.write(np.array([len(car), len(puntos), ie[-1], ic[-1], len(cru), len(cab)], "<i4").tobytes())
        for u in (car, puntos.astype("<f4"), np.array([e for l in enlaces for e in l], "<i4"), np.array([e for l in choques for e in l], "<i4"), cru.astype("<f4"), cab.astype("<f4")):
            f.write(u.tobytes())
    calle = np.arange(len(car)) < n_calle
    muertos = int(((ne == 0) & calle & (car["rango"] < 6)).sum())
    r = {"carriles": int(calle.sum()), "km_de_carril": round(float(largos[calle & (car["rango"] < 6)].sum()) / 1e5, 1), "enlaces": int((~calle).sum()), "sin_salida": muertos, "cruces_con_semaforo": len(con_luz),
         "con_dos_fases": int(sum(dos.values())), "cabezas": len(cab), "cabezas_sin_cruce": int((cual < 0).sum()), "coches_aparcados": len(coche), "calles_apartadas_de_los_aparcados": recolocadas, "carriles_apartados_del_bordillo": arrimados, "carriles_que_rozan_algo": pegados, "bultos_en_un_carril": quedan, "calles_de_un_solo_paso_y_doble_sentido": int(n_estrechos)}
    c.guarda_resultado("trafico", r)
    print(r, f"\n{SALE.stat().st_size / 1e6:.1f} MB, {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
