"""Donde va cada modelo: arbolado, alumbrado, semaforos, mobiliario, coches aparcados, marcas viales y vias.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/copias.py      (escribe Datos/procesados/copias.pkl)

Las posiciones son las de los inventarios municipales. Lo que el inventario no dice se deduce y consta en resultados/copias.json: hacia
donde mira cada farola o banco, que tipo de farola es y de que modelo es cada arbol (240 especies, 12 portes).
Los coches aparcados salen del vuelo de 2023: entre la linea oficial de aparcamiento y el bordillo se pone un coche donde el modelo de
superficies ve un bulto de la altura de un coche. Lo que usa sentidos o puntos de OpenStreetMap va marcado para su paquete aparte.
paquetes.py lo reparte por celdas y le pone la altura del suelo.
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
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import comun as c
import viaducto
from cerramientos import revuelto
from clases_suelo import CARTO, COD
from formas import Cuerpo
from modelos import PORTES
from viario import cinta, izquierda, segmentos, unit

GENERO = {
    "arbol_ancho_a": "PLATANUS AESCULUS TILIA CATALPA PAULOWNIA JUGLANS FICUS LIRIODENDRON BROUSSONETIA MAGNOLIA",
    "arbol_ancho_b": "CELTIS STYPHNOLOBIUM SOPHORA MORUS FRAXINUS QUERCUS TIPUANA ZELKOVA FAGUS CASTANEA CORYLUS BRACHYCHITON CERATONIA",
    "arbol_ligero_a": "ULMUS GLEDITSIA AILANTHUS SALIX ACER SCHINUS",
    "arbol_ligero_b": "ROBINIA MELIA BETULA ALNUS ALBIZIA KOELREUTERIA SORBUS PARKINSONIA CASUARINA EUCALYPTUS",
    "arbol_cipres": "CUPRESSUS CUPRESSOCYPARIS X HESPEROCYPARIS THUJA PLATYCLADUS CALOCEDRUS JUNIPERUS CHAMAECYPARIS TAXUS",
    "arbol_cedro": "CEDRUS ABIES PICEA SEQUOIA SEQUOIADENDRON TAXODIUM CRYPTOMERIA METASEQUOIA PSEUDOTSUGA ARAUCARIA",
    "arbol_palmera": "TRACHYCARPUS PHOENIX WASHINGTONIA CHAMAEROPS CORDYLINE YUCCA"}
GENERO = {g: k for k, v in GENERO.items() for g in v.split()}
ALTO = {k: v[0] for k, v in PORTES.items()} | {"arbol_palmera": 8.0}


def giro(d: np.ndarray) -> np.ndarray:
    """Giro del juego para que el frente del modelo (+x) mire en la direccion d (este, norte)."""
    return -np.degrees(np.arctan2(d[..., 1], d[..., 0]))


def porte(especie: str, alto: float) -> str:
    g = especie.split()[0]
    if g == "PINUS":
        return "arbol_pino_a" if "PINEA" in especie else "arbol_pino_b"
    if g == "POPULUS":
        return "arbol_columna" if any(x in especie for x in ("BOLLEANA", "PYRAMIDALIS", "ITALICA", "SIMONII")) else "arbol_ligero_b"
    if g == "PRUNUS" and ("PISSARDII" in especie or "ATROPURPUREA" in especie):
        return "arbol_ciruelo"
    if "FASTIGIATA" in especie or "'FASTIGIATE'" in especie:
        return "arbol_columna"
    return GENERO.get(g, "arbol_menudo" if alto < 7 else "arbol_ligero_b")


class Cercano:
    """Segmento mas cercano a cada punto, con su direccion."""

    def __init__(self, g):
        self.seg = segmentos(shapely.force_2d(np.asarray(g, object)))
        self.seg = self.seg[np.linalg.norm(self.seg[:, 1] - self.seg[:, 0], axis=1) > .05]
        self.arbol = shapely.STRtree(shapely.linestrings(self.seg))

    def __call__(self, p, hasta=30.0):
        """Indice de los puntos que tienen algo cerca, punto del segmento, direccion y distancia."""
        i, j = self.arbol.query_nearest(shapely.points(p), max_distance=hasta, all_matches=False)
        a, d = self.seg[j, 0], self.seg[j, 1] - self.seg[j, 0]
        f = np.clip(((p[i] - a) * d).sum(1) / (d * d).sum(1), 0, 1)
        q = a + d * f[:, None]
        return i, q, unit(d), np.linalg.norm(p[i] - q, axis=1), j


def main() -> int:
    t0 = time.monotonic()
    lee = lambda f, k: gpd.read_file(c.PROCESADOS / f, layer=k)
    mob = lambda k: lee("mobiliario.gpkg", k)
    xy = lambda d: shapely.get_coordinates(d.geometry.values)
    filas, cuenta = [], {}

    def pon(tipo, modelo, p, g=0.0, escala=1.0, d0=.5, d1=0.0, osm=False, dz=0.0):
        n = len(p)
        if n:
            filas.append(pd.DataFrame({"tipo": tipo, "modelo": modelo, "e": p[:, 0], "n": p[:, 1], "giro": np.broadcast_to(g, n), "escala": np.broadcast_to(escala, n), "d0": np.broadcast_to(d0, n),
                                       "d1": np.broadcast_to(d1, n), "osm": osm, "dz": np.broadcast_to(dz, n)}))
            cuenta[tipo] = cuenta.get(tipo, 0) + n

    # Las cartografias no casan al centimetro: lo que cae en mitad de la calzada se arrima a la acera mas cercana. Solo mira datos municipales
    from malla_suelo import Raster
    via = [COD[n] for n in ("calzada", "asfalto", "vado", "bordillo")]
    pisable = [COD[n] for n in COD if n not in ("calzada", "asfalto", "vado", "bordillo", "edificio", "agua", "fuera", "nada")]
    ang, rad = np.meshgrid(np.radians(np.arange(0, 360, 10)), np.arange(.5, 9.1, .5))
    vuelta = np.column_stack([(rad * np.cos(ang)).ravel(), (rad * np.sin(ang)).ravel()])

    def arrima(p, desde=0.0, hasta=4.0, queda=-.35):
        """Lleva a 'queda' metros del bordillo (en negativo, ya en la acera) lo que este en la calzada a mas de 'desde' y menos de 'hasta' de ella."""
        p = np.array(p, float)
        suelo = Raster("clases_50cm.tif", (*(p.min(0) - 12), *(p.max(0) + 12)), 1)
        mal = np.flatnonzero(np.isin(suelo.cerca(*p.T), via))
        q = p[mal][:, None] + vuelta[None]
        vale = np.isin(suelo.cerca(q[..., 0], q[..., 1]), pisable)
        salto = vuelta[np.argmax(vale, 1)]
        r = np.linalg.norm(salto, axis=1)
        ok = vale.any(1) & (r > desde) & (r <= hasta)
        p[mal[ok]] += (salto * ((r - .25 - queda) / r)[:, None])[ok]
        cuenta["arrimados_a_la_acera"] = cuenta.get("arrimados_a_la_acera", 0) + int(ok.sum())
        return p

    ejes = lee("calles.gpkg", "ejes")
    eje = Cercano(ejes.geometry.values)
    anchos = np.repeat(ejes.ancho_m.fillna(8).to_numpy(), [len(segmentos([g])) for g in shapely.force_2d(ejes.geometry.values)])
    anchos = anchos[:len(eje.seg)] if len(anchos) >= len(eje.seg) else np.pad(anchos, (0, len(eje.seg) - len(anchos)), constant_values=8)
    borde = Cercano(np.concatenate([lee(CARTO, k).geometry.values for k in ("03_acera_p", "03_isleta_p", "07_zona_ajardinada_p")]))

    # --- Arbolado: inventario municipal y, donde no llega, los arboles de la cartografia ---
    a = mob("arbolado")
    p, h = xy(a), a.altura_m.clip(1.5, 32).fillna(6).to_numpy(float)
    otros = xy(lee(CARTO, "07_arbol_pt"))
    cerca = shapely.STRtree(shapely.points(p)).query(shapely.points(otros), predicate="dwithin", distance=2.5)[0]
    otros = np.delete(otros, np.unique(cerca), 0)
    m = np.array([porte(s, x) for s, x in zip(a.especie.fillna("SIN DATO"), h)] + ["arbol_ligero_b"] * len(otros))
    p, h = np.concatenate([p, otros]), np.r_[h, np.full(len(otros), 7.0)]
    # un arbol grande encogido tiene las ramas por la cintura: los de menos de 8 m llevan modelo propio, podado por encima de la cabeza
    m = np.where((h < 8.2) & np.isin(m, ["arbol_ancho_a", "arbol_ancho_b"]), "arbol_joven_a", np.where((h < 7.6) & np.isin(m, ["arbol_ligero_a", "arbol_ligero_b"]), "arbol_joven_b", m))
    al = np.array([ALTO[x] for x in m])
    pon("Arbolado", m, arrima(p, 2.3, 6), revuelto(p, 1) * 360, np.clip(h / al, .22, 2.4), .35 + .3 * revuelto(p, 2))      # a menos de 2,3 m del bordillo hay alcorques entre los coches

    # --- Alumbrado: de brazo junto a la calzada, de farol o globo en lo peatonal ---
    a = mob("farolas")
    p = arrima(xy(a))
    i, q, d, lejos, j = eje(p, 60)
    hacia, dist, ancho = np.tile([[1.0, 0]], (len(p), 1)), np.full(len(p), 99.0), np.full(len(p), 8.0)
    hacia[i], dist[i], ancho[i] = unit(q - p[i]), lejos, anchos[j]
    junto = dist - ancho / 2 < 5.5
    villa = a.bloque.str.startswith("FV").to_numpy()
    m = np.where(villa, "farola_villa", np.where(junto, "farola_viaria", "farola_globo"))
    pon("Alumbrado", m, p, giro(hacia), np.where(m == "farola_viaria", np.clip(.62 + ancho * .028, .72, 1.12), 1.0))

    # --- Mobiliario ---
    def junto_a(p, separa=None):
        """Direccion del borde mas cercano y normal que se aleja de el."""
        t, n = np.tile([[1.0, 0]], (len(p), 1)), np.tile([[0, 1.0]], (len(p), 1))
        i, q, d, r, _ = borde(p, 12)
        t[i], n[i] = d, np.where((r > .02)[:, None], unit(p[i] - q), izquierda(d))
        return t, n

    a = mob("bancos")
    p = arrima(xy(a))
    pon("Bancos", np.where(a.modelo.fillna("MU").str.startswith("MU"), "banco_madera", "banco_piedra"), p, giro(junto_a(p)[1]), 1.0, .4 + .2 * revuelto(p, 3))
    for capa, tipo, modelo in (("papeleras", "Papeleras", "papelera"), ("mesas", "Mesas", "mesa"), ("fuentes_beber", "Fuentes", "fuente")):
        p = arrima(xy(mob(capa)))
        pon(tipo, modelo, p, giro(junto_a(p)[1]))
    p = arrima(xy(lee(CARTO, "08_bolardo_pt")))
    pon("Bolardos", "bolardo", p)
    a = mob("contenedores")
    p = arrima(xy(a), 1.4, 7, .95)               # estos si van en la calzada, pegados al bordillo
    t, n = junto_a(p)
    i, q, *_ = eje(p, 60)                        # la boca, hacia la acera
    fuera = np.zeros_like(p)
    fuera[i] = p[i] - q
    n = np.where(((n * fuera).sum(1) < 0)[:, None], -n, n)
    grupo = pd.factorize(pd.MultiIndex.from_arrays(np.round(p * 1.25).T))[0]
    k = pd.Series(grupo).groupby(grupo).cumcount().to_numpy()
    total = np.bincount(grupo)[grupo]
    chico = a.modelo.str.contains("800").to_numpy()
    p = p + t * ((k - (total - 1) / 2) * 1.98)[:, None]      # el inventario da el mismo punto a los que van en fila
    pon("Contenedores", a.tipo.map({"Resto": "contenedor_resto", "PMB": "contenedor_envases", "Orgánica": "contenedor_organica", "Papel-Cartón": "contenedor_papel", "Vidrio": "contenedor_vidrio"}).to_numpy(), p, giro(n), np.where(chico, .76, 1.0), .4 + .2 * revuelto(p, 4))

    a = lee(CARTO, "01_marquesina_bus_p")
    marco = shapely.minimum_rotated_rectangle(shapely.force_2d(a.geometry.values))
    v = shapely.get_coordinates(shapely.get_exterior_ring(marco)).reshape(-1, 5, 2)
    l0, l1 = v[:, 1] - v[:, 0], v[:, 2] - v[:, 1]
    largo = np.where((np.linalg.norm(l0, axis=1) >= np.linalg.norm(l1, axis=1))[:, None], l0, l1)
    p = v[:, :4].mean(1)
    n = izquierda(unit(largo))
    i, q, *_ = eje(p, 60)
    n[i] *= np.where(((q - p[i]) * n[i]).sum(1) < 0, -1, 1)[:, None]     # abierta hacia la calzada
    pon("Marquesinas", "marquesina", p, giro(n))

    # --- Lo que mira al trafico: sentidos de OpenStreetMap ---
    tr = lee("osm/viario.gpkg", "tramos")
    tr = tr[tr.clase != "service"].reset_index(drop=True)
    calle = Cercano(tr.geometry.values)
    de = np.repeat(np.arange(len(tr)), [int((np.linalg.norm(np.diff(shapely.get_coordinates(g), axis=0), axis=1) > .05).sum()) for g in shapely.force_2d(tr.geometry.values)])
    unico = tr.unico.to_numpy()
    pasos = lee("osm/viario.gpkg", "pasos")
    reg = xy(pasos[pasos.regulado])

    def frente(p, ref=None):
        """Direccion de marcha del trafico al que da la cara cada punto y centro de la calle."""
        r = p.copy()
        if ref is not None and len(ref):
            i, j = shapely.STRtree(shapely.points(ref)).query_nearest(shapely.points(p), max_distance=20, all_matches=False)
            r[i] = ref[j]
        marcha, centro = np.tile([[1.0, 0]], (len(p), 1)), p.copy()
        i, q, d, _, j = calle(r, 40)
        lado = d[:, 0] * (p[i] - q)[:, 1] - d[:, 1] * (p[i] - q)[:, 0]
        marcha[i], centro[i] = np.where((~unico[de[j]] & (lado > 0))[:, None], -d, d), q
        return marcha, centro

    a = mob("semaforos")
    p = xy(a)
    i, j = shapely.STRtree(shapely.points(p)).query(shapely.points(p), predicate="dwithin", distance=.9)
    g = connected_components(coo_matrix((np.ones(len(i)), (i, j)), (len(p), len(p))), directed=False)[1]
    poste = np.stack([np.bincount(g, p[:, x]) / np.bincount(g) for x in (0, 1)], 1)
    # El dato da el sitio de la optica, que a veces cuelga sobre la calzada: el poste va en el bordillo mas cercano
    poste = arrima(poste, 0, 9)
    cuenta["semaforos_en_la_calzada"] = int(np.isin(Raster("clases_50cm.tif", (*(poste.min(0) - 12), *(poste.max(0) + 12)), 1).cerca(*poste.T), via).sum())
    marcha, centro = frente(poste[g], reg)
    peaton = a.tipo.str.contains("2/").to_numpy()
    n = izquierda(marcha)
    cruza = n * np.sign(((centro - poste[g]) * n).sum(1, keepdims=True) + 1e-6)
    pon("Semaforos", "semaforo_poste", poste, osm=True)
    mira = giro(np.where(peaton[:, None], cruza, -marcha))
    cual = np.where(peaton, "semaforo_peatones", "semaforo_coches")
    unicos = ~pd.DataFrame({"g": g, "c": cual, "m": np.round(mira / 40)}).duplicated().to_numpy()
    pon("Semaforos", cual[unicos], poste[g][unicos], mira[unicos], osm=True)
    p = arrima(xy(lee(CARTO, "03_senal_trafico_pt")))
    nodos = lee("osm/osm.gpkg", "nodos")
    cerca = lambda q, r: np.isin(np.arange(len(p)), shapely.STRtree(shapely.points(q)).query(shapely.points(p), predicate="dwithin", distance=r)[0]) if len(q) else np.zeros(len(p), bool)
    m = np.where(cerca(xy(nodos[nodos.highway == "stop"]), 9), "senal_stop", np.where(cerca(xy(nodos[nodos.highway == "give_way"]), 9), "senal_ceda", np.where(cerca(xy(pasos[~pasos.regulado]), 9), "senal_paso", "senal_sin_dato")))
    pon("Senales", m, p, giro(-frente(p)[0]), osm=True)
    cuenta["senales_sin_dato"] = int((m == "senal_sin_dato").sum())
    p = arrima(xy(nodos[nodos.highway == "bus_stop"]))
    pon("Paradas", "parada_poste", p, giro(-frente(p)[0]), osm=True)

    d = pd.concat(filas, ignore_index=True)
    d = d[np.isfinite(d[["e", "n", "giro", "escala"]]).all(axis=1)]
    # Lo que queda en plena calzada no puede estar ahi: son luces colgadas de un tablero (el viaducto de Aluche) o puntos mal situados. Fuera
    suelo = Raster("clases_50cm.tif", (d.e.min() - 5, d.n.min() - 5, d.e.max() + 5, d.n.max() + 5), 1)
    clase = suelo.cerca(d.e.to_numpy(), d.n.to_numpy())
    suelo.m = (ndimage.distance_transform_edt(np.isin(suelo.m[0], via)) * .5)[None]
    en_medio = (clase == COD["calzada"]) & (suelo.cerca(d.e.to_numpy(), d.n.to_numpy()) > np.where(d.tipo == "Contenedores", 3.0, 1.5)) & d.tipo.isin(["Alumbrado", "Arbolado", "Bancos", "Papeleras", "Semaforos", "Mesas", "Contenedores"]).to_numpy()
    cuenta["quitados_de_la_calzada"] = int(en_medio.sum())
    d = d[~en_medio]
    lado = c.LADO_CELDA
    e0, n0 = c.origen()[:2]
    k = c.celdas()
    esquinas = {(round(b[0]), round(b[1])): x for x, b in zip(k.celda, k.geometry.bounds.to_numpy())}
    d["celda"] = [esquinas.get((round(e0 + np.floor((x - e0) / lado) * lado), round(n0 + np.floor((y - n0) / lado) * lado)), "") for x, y in zip(d.e, d.n)]
    fuera_ = int((d.celda == "").sum())
    d = d[d.celda != ""]
    d.to_pickle(c.PROCESADOS / "copias.pkl")
    c.guarda_resultado("copias", cuenta | {"fuera_del_ambito": fuera_, "deducido": "orientacion de farolas, bancos y contenedores; tipo de farola segun su modelo y la distancia a la calzada; porte de cada especie"})
    print(cuenta, "fuera:", fuera_, f"  {time.monotonic() - t0:.0f} s")
    return 0


# --- Por celda, desde paquetes.py -------------------------------------------------------------------------------

def coches(caja, clases, mds, terreno) -> dict[str, np.ndarray]:
    """Coches aparcados de una celda: modelo -> filas de este, norte, giro, tono y color."""
    x0, y0, x1, y1 = caja
    g = gpd.read_file(c.PROCESADOS / CARTO, layer="03_aparcamiento_l", bbox=caja).geometry.values
    fuera = {}
    if not len(g):
        return fuera
    g = shapely.get_parts(shapely.line_merge(shapely.union_all(shapely.force_2d(g))))
    calzada = (COD["calzada"], COD["asfalto"], COD["vado"], COD["bordillo"])
    alto = lambda q: mds.lee(q[..., 0], q[..., 1], 0) - terreno.lee(q[..., 0], q[..., 1], 0)
    for linea in g:
        xy = shapely.get_coordinates(shapely.simplify(linea, .15))
        for a, b in zip(xy[:-1], xy[1:]):
            largo = np.linalg.norm(b - a)
            if largo < 4:
                continue
            t = (b - a) / largo
            s = np.arange(.25, largo, .5)
            p = a + t * s[:, None]
            fondo = {}
            for lado in (1, -1):
                n = np.array([-t[1], t[0]]) * lado
                r = np.arange(.6, 7.01, .4)
                q = p[:, None] + n * r[None, :, None]
                via = np.isin(clases.cerca(q[..., 0], q[..., 1]), calzada)
                hasta = np.where(via.all(1), 9, r[np.argmin(via, 1)])
                fondo[lado] = float(np.median(hasta))
            lado = min(fondo, key=fondo.get)
            f = fondo[lado]
            if not 1.5 <= f <= 6.9:
                continue
            n = np.array([-t[1], t[0]]) * lado
            bateria = f > 3.3
            h = np.median(alto(p[:, None] + n * (np.linspace(.35, .65, 3) * f)[None, :, None]), 1)
            arbol = h > 3.1
            ocupado = ((h > .75) & ~arbol) | (arbol & (revuelto(np.floor(p / 5.0), 11) < .72))
            ocupado = ndimage.binary_closing(ocupado, iterations=1)
            z = np.flatnonzero(np.diff(np.r_[False, ocupado, False].astype(int)))
            for i, j in zip(z[::2], z[1::2]):
                l = (j - i) * .5
                paso, minimo = (2.55, 1.5) if bateria else (5.1, 2.8)
                if l < minimo:
                    continue
                k = max(1, int(round(l / paso)))
                en = s[i] - .25 + (np.arange(k) + .5) * l / k
                q = a + t * en[:, None] + n * (min(f / 2 + .05, 2.45) if bateria else min(f / 2, 1.05))
                q = q[(q[:, 0] >= x0) & (q[:, 0] < x1) & (q[:, 1] >= y0) & (q[:, 1] < y1)]
                if not len(q):
                    continue
                u = [revuelto(q, x) for x in (21, 22, 23, 24, 25)]
                hq = np.maximum(alto(q), alto(q + t * .5))
                modelo = np.where((hq > 1.80) & (hq < 3.1), "coche_furgoneta", np.where((hq > 1.55) & (hq < 3.1), "coche_todocamino", np.where(u[0] < .52, "coche_utilitario", np.where(u[0] < .84, "coche_berlina", "coche_todocamino"))))
                sentido = (n if bateria else -t * lado) * np.where(u[1] < (.45 if bateria else .12), -1, 1)[:, None]      # en linea, con el bordillo a la derecha
                fila = np.column_stack([q + t * ((u[2] - .5) * .25)[:, None], giro(sentido) + (u[3] - .5) * 3.5, .35 + .3 * u[2], np.floor(u[4] * 12)])
                for m in np.unique(modelo):
                    fuera.setdefault(m, []).append(fila[modelo == m])
    return {m: np.concatenate(v) for m, v in fuera.items()}


def tiende(marcas: np.ndarray, triangulos: np.ndarray, alza: float = .008):
    """Extiende cuadrilateros planos sobre los triangulos del suelo. Devuelve vertices, normales, uv y caras."""
    if not len(marcas) or not len(triangulos):
        return None
    tri = shapely.polygons(triangulos[:, :, :2])
    pol = shapely.polygons(marcas)
    pol = pol[shapely.is_valid(pol)]             # en una curva cerrada, el cuadrilatero puede cruzarse consigo mismo
    i, j = shapely.STRtree(tri).query(pol)
    try:
        r = shapely.intersection(pol[i], tri[j])
    except shapely.errors.GEOSException:         # triangulos casi planos: con rejilla de 1 mm no falla, pero tarda mas
        r = shapely.intersection(pol[i], tri[j], grid_size=.001)
    ok = (shapely.get_type_id(r) == 3) & (shapely.area(r) > 3e-4)
    r, j = shapely.orient_polygons(r[ok]), j[ok]
    if not len(r):
        return None
    p, k = shapely.get_coordinates(r, return_index=True)
    ultimo = np.r_[k[1:] != k[:-1], True]        # el anillo repite el primer punto al final
    p, k = p[~ultimo], k[~ultimo]
    n = np.bincount(k, minlength=len(r))
    ini = np.r_[0, np.cumsum(n)[:-1]]
    a, u, v = triangulos[j, 0], triangulos[j, 1] - triangulos[j, 0], triangulos[j, 2] - triangulos[j, 0]
    nor = np.cross(u, v)
    nor *= np.sign(nor[:, 2:])
    nor /= np.linalg.norm(nor, axis=1, keepdims=True)
    z = a[k, 2] - ((p - a[k, :2]) * nor[k, :2]).sum(1) / nor[k, 2] + alza
    cuantos = n - 2
    q = np.repeat(np.arange(len(r)), cuantos)
    paso = np.arange(len(q)) - np.repeat(np.r_[0, np.cumsum(cuantos)[:-1]], cuantos)
    caras = np.stack([ini[q], ini[q] + paso + 1, ini[q] + paso + 2], 1)
    return np.column_stack([p, z]), nor[k], p % 64, caras


def lineas_aparcamiento(caja) -> np.ndarray:
    g = gpd.read_file(c.PROCESADOS / CARTO, layer="03_aparcamiento_l", bbox=caja).geometry.values
    q = [cinta(shapely.get_coordinates(x), .10) for x in shapely.simplify(shapely.force_2d(shapely.get_parts(g)), .03) if shapely.length(x) > .3] if len(g) else []
    return np.concatenate(q) if q else np.zeros((0, 4, 2))


def vias(caja, alturas) -> tuple[Cuerpo, np.ndarray, np.ndarray]:
    """Railes, traviesas (este, norte, altura, giro) y postes de catenaria de una celda, sobre los ejes de via de la cartografia."""
    x0, y0, x1, y1 = caja
    m, trav, post = Cuerpo(), [], []
    g = gpd.read_file(c.PROCESADOS / CARTO, layer="03_eje_ferrocarril_l", bbox=caja).geometry.values
    o = gpd.read_file(c.PROCESADOS / "osm" / "osm.gpkg", layer="ferrocarril", bbox=caja)
    iberico = o[o.gauge == "1668"].geometry.union_all() if len(o) else None
    for x in shapely.get_parts(shapely.force_2d(g)) if len(g) else []:
        l = shapely.length(x)
        if l < 3:
            continue
        s = np.linspace(0, l, max(3, int(l / 2) + 1))
        p = shapely.get_coordinates(shapely.line_interpolate_point(x, s))
        dentro = (p[:, 0] > x0 - 14) & (p[:, 0] < x1 + 14) & (p[:, 1] > y0 - 14) & (p[:, 1] < y1 + 14)
        z = np.full(len(p), np.nan)
        z[dentro] = alturas.lee(p[dentro, 0], p[dentro, 1], 2)
        arriba = viaducto.encima(*viaducto.local(*p.T), 1.0)
        z[arriba & dentro] = viaducto.cota(viaducto.local(*p[arriba & dentro].T)[0]) - .305       # la cota es la de la cabeza del carril
        z = ndimage.generic_filter(z, np.nanmedian, 7, mode="nearest") if np.isfinite(z).any() else z
        z = pd.Series(z).rolling(7, center=True, min_periods=1).mean().to_numpy() + .06
        medio = (p[1:] + p[:-1]) / 2
        suyo = (medio[:, 0] >= x0) & (medio[:, 0] < x1) & (medio[:, 1] >= y0) & (medio[:, 1] < y1) & np.isfinite(z[1:] + z[:-1])
        ancho = 1.668 if iberico is not None and iberico.distance(x.interpolate(.5, normalized=True)) < 6 else 1.445
        n = izquierda(unit(np.gradient(p, axis=0)))
        r = np.flatnonzero(np.diff(np.r_[False, suyo, False].astype(int)))
        for a, b in zip(r[::2], r[1::2]):
            q = slice(a, b + 1)
            for lado in (-1, 1):
                eje = p[q] + n[q] * lado * (ancho + .07) / 2
                k = len(eje)
                perfil = np.stack([np.stack([np.full(k, d), z[q] + h], 1) for d, h in ((.06, .09), (.02, .12), (.036, .21), (.036, .245), (-.036, .245), (-.036, .21), (-.02, .12), (-.06, .09))], 1)
                m.extruye(np.column_stack([eje, z[q]]), np.array([0, k]), perfil, ["galvanizado"] * 7, np.tile((126, 112, 102), (k, 1)), tapa=(0, 3, 4, 7))
            e = np.arange(np.ceil(s[a] / .6) * .6, s[b], .6)
            c_ = np.stack([np.interp(e, s, v) for v in (p[:, 0], p[:, 1], z)], 1)
            t = unit(np.stack([np.interp(e, s, np.gradient(p[:, v])) for v in (0, 1)], 1))
            trav.append(np.column_stack([c_, giro(t)]))
            e = np.arange(np.ceil(s[a] / 48) * 48 + 7, s[b], 48)
            if len(e):
                c_ = np.stack([np.interp(e, s, v) for v in (p[:, 0], p[:, 1], z)], 1)
                t = unit(np.stack([np.interp(e, s, np.gradient(p[:, v])) for v in (0, 1)], 1))
                c_[:, :2] -= izquierda(t) * 2.65
                post.append(np.column_stack([c_, giro(t)]))
    vacio = np.zeros((0, 4))
    return m, np.concatenate(trav) if trav else vacio, np.concatenate(post) if post else vacio


if __name__ == "__main__":
    raise SystemExit(main())
