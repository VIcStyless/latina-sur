"""Saca del mapa la version ligera que usan la web y la app de Android.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/web/exporta.py [celdas|modelos|arboles|texturas|redes|lejos|sonido]...

Lee los paquetes .lsc que van a Unreal y los mismos datos procesados: calles, edificios y alturas son los del juego grande, con menos
triangulos donde no se nota. Escribe Web/juego/datos. Lo derivado de OpenStreetMap va en ficheros *_osm (ODbL), aparte de lo municipal.

Cada fichero .bin es un gzip: uint32 con el largo del indice, indice JSON {"meta": ..., "a": {nombre: [inicio, tipo, cuantos]}} y las tablas,
cada una en multiplo de 4 bytes. Metros, con x al este, y hacia arriba y z al sur, desde el origen del juego.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import struct
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapa"))

import numpy as np

import comun as c

LSC = c.PROCESADOS / "celdas"
SALE = c.PROYECTO / "Web/juego/datos"
DATOS = c.PROYECTO / "Content/LatinaSur/Generado/Datos"
PASO = .005                                      # metros por unidad de las posiciones guardadas
REJILLA = 16.0                                   # metros entre vertices en lo llano; los bordes de cada superficie no se tocan
TIPOS = {"<f4": "f4", "<u2": "u2", "<i2": "i2", "|u1": "u1", "|i1": "i1", "<u4": "u4", "<i4": "i4"}

# material del juego grande: capa de textura, metros por repeticion, aspereza, metal, relieve
CAPA = {n: i for i, n in enumerate(("asfalto", "baldosa", "losa", "granito", "cesped", "tierra", "balasto", "grano", "enfoscado", "ladrillo", "chapa", "teja", "grava", "agua", "hoja", "corteza", "madera",
                                    "mancha", "asfalto_roto", "hormigon", "ladrillo_fino", "cesped_seco", "corteza_pino", "corteza_oscura", "cemento", "persiana", "asfalto_viejo"))}


def _tabla() -> dict[str, tuple]:
    """Los mismos numeros que usa Herramientas/unreal/materiales.py, leidos de alli para no tener dos copias."""
    import ast
    arbol = ast.parse((c.PROYECTO / "Herramientas/unreal/materiales.py").read_text(encoding="utf-8"))
    leido = {}
    for n in arbol.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("SUELOS", "MEZCLAS", "OTROS"):
            leido[n.targets[0].id] = ast.literal_eval(n.value)
    return leido


ORIGINAL = _tabla()
ASPERO = {"asfalto": .92, "baldosa": .8, "losa": .8, "granito": .7, "cesped": .95, "tierra": .98, "balasto": .95, "grano": .6, "enfoscado": .93, "ladrillo": .9, "chapa": .5, "teja": .88, "grava": .95, "agua": .06, "hoja": .8,
          "corteza": .95, "madera": .75, "mancha": .8, "asfalto_roto": .93, "hormigon": .88, "ladrillo_fino": .9, "cesped_seco": .97, "corteza_pino": .95, "corteza_oscura": .95, "cemento": .9, "persiana": .6, "asfalto_viejo": .93}
MATERIALES: dict[str, tuple] = {}
for _n, (_capa, _lado, *_r) in ORIGINAL["SUELOS"].items():
    _m = ORIGINAL["MEZCLAS"].get(_n)
    MATERIALES["suelo_" + _n] = (CAPA[_capa], _lado, ASPERO[_capa], 0.0, _r[3], CAPA[_m[0]] if _m else -1, _m[1] if _m else 1, _m[3] if _m else 0, _m[5] if _m else 0)
for _n, (_capa, _lado, _col, _t, _cla, _rel, _asp, _met) in ORIGINAL["OTROS"].items():
    MATERIALES[_n] = (CAPA[_capa], _lado, min(1, ASPERO[_capa] * _asp), _met, _rel, -1, 1, 0, 0)
MATERIALES |= {"coche": (CAPA["grano"], 1.0, .28, .35, 0, -1, 1, 0, 0), "hoja": (CAPA["grano"], 1.0, .55, 0, 0, -1, 1, 0, 0), "luz": (CAPA["grano"], 1.0, .2, 0, 0, -1, 1, 0, 0), "luz_suave": (CAPA["grano"], 1.0, .4, 0, 0, -1, 1, 0, 0),
               "vidrio_claro": (CAPA["grano"], 1.0, .12, 0, 0, -1, 1, 0, 0), "cristal": (CAPA["grano"], 1.0, .04, 0, 0, -1, 1, 0, 0), "marca": (CAPA["asfalto"], 1.7, .72, 0, 0, -1, 1, 0, 0),
               "senal": (CAPA["grano"], 1.0, .6, 0, 0, -1, 1, 0, 0), "suelo_agua": (CAPA["agua"], 6.0, .05, 0, .35, -1, 1, 0, 0)}
NUMERO = {n: i for i, n in enumerate(MATERIALES)}


# ------------------------------------------------------------------ ficheros
def lee_lsc(ruta: Path) -> dict:
    b = ruta.read_bytes()
    n = struct.unpack("<I", b[4:8])[0]
    d = json.loads(b[8:8 + n])
    base = 8 + n
    base += -base % 16
    for m in d["mallas"]:
        i, v, t = base + m["inicio"], m["vertices"], m["triangulos"]

        def saca(k, tipo, forma):
            nonlocal i
            a = np.frombuffer(b, tipo, k, i).reshape(forma)
            i += a.nbytes
            i += -(i - base) % 4
            return a
        m["v"], m["n"] = saca(v * 3, "<f4", (-1, 3)), saca(v * 3, "<f4", (-1, 3))
        m["uv"] = [saca(v * 2, "<f4", (-1, 2)) for _ in range(m["uvs"])]
        m["color"], m["caras"], m["mat"] = saca(v * 4, "u1", (-1, 4)), saca(t * 3, "<i4", (-1, 3)), saca(t, "u1", (-1,))
    for g in d["instancias"]:
        g["m"] = np.frombuffer(b, "<f4", g["copias"] * 10, base + g["inicio"]).reshape(-1, 10)
    return d


def guarda(ruta: Path, tablas: dict[str, np.ndarray], meta: dict) -> int:
    indice, trozos, i = {}, [], 0
    for k, a in tablas.items():
        a = np.ascontiguousarray(a)
        b = a.tobytes()
        indice[k] = [i, TIPOS[a.dtype.str], a.size]
        b += b"\0" * (-len(b) % 4)
        trozos.append(b)
        i += len(b)
    j = json.dumps({"meta": meta, "a": indice}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    j += b" " * (-len(j) % 4)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    z = gzip.compress(struct.pack("<I", len(j)) + j + b"".join(trozos), 9, mtime=0)
    ruta.write_bytes(z)
    return len(z)


def a_web(xyz_cm: np.ndarray) -> np.ndarray:
    """De centimetros del juego grande a metros de la web."""
    return np.column_stack([xyz_cm[:, 0], xyz_cm[:, 2], xyz_cm[:, 1]]) / 100


def lineal(col: np.ndarray) -> np.ndarray:
    x = col.astype(float) / 255
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def a_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return np.round(np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055) * 255).astype("u1")


class Grupo:
    """Triangulos que se pintan de una vez. Cada vertice lleva posicion, normal, color y numero de material."""

    def __init__(self):
        self.v, self.n, self.c, self.m, self.t, self.uv, self.base = [], [], [], [], [], [], 0

    def mete(self, v, n, col, mat, caras, uv=None):
        """v en metros de la web; mat, uno por vertice."""
        self.v.append(np.asarray(v, float)); self.n.append(np.asarray(n, float)); self.c.append(np.asarray(col, "u1")); self.m.append(np.broadcast_to(np.asarray(mat, "u2"), len(v)))
        self.t.append(np.asarray(caras, np.int64) + self.base)
        if uv is not None:
            self.uv.append(uv)
        self.base += len(v)

    def tablas(self, p: str, origen: np.ndarray, paso: float = PASO) -> dict[str, np.ndarray]:
        if not self.base:
            return {}
        v, n, col, m, t = (np.concatenate(x) for x in (self.v, self.n, self.c, self.m, self.t))
        q = np.round((v - origen) / paso).astype(np.int64)
        uv = np.concatenate(self.uv) if self.uv else np.zeros((len(v), 0), np.int64)
        nn = np.round(np.clip(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9), -1, 1) * 127).astype(np.int64)
        # vertices iguales, una sola vez
        todo = np.column_stack([q, m, nn, col, uv]).astype(np.int64)
        _, u, idx = np.unique(todo, axis=0, return_index=True, return_inverse=True)
        t = idx.reshape(-1)[t]
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
        # en orden de uso: comprime y pinta mejor
        orden, prim = np.unique(t.ravel(), return_index=True)
        orden = orden[np.argsort(prim)]
        lugar = np.empty(len(u), np.int64)
        lugar[orden] = np.arange(len(orden))
        t, u = lugar[t], u[orden]
        if q[u].min() < 0 or q[u].max() > 65535:
            raise ValueError(f"{p}: se sale del cuadro {q[u].min(0)} {q[u].max(0)}")
        s = {p + "p": np.column_stack([q[u], m[u]]).astype("<u2"), p + "n": np.column_stack([nn[u], np.zeros(len(u), int)]).astype("i1"), p + "c": col[u].astype("u1"),
             p + "i": t.astype("<u2" if len(u) < 65536 else "<u4")}
        if self.uv:
            s[p + "u"] = uv[u].astype("<u2")
        return s


# ------------------------------------------------------------------ celdas
def color_suelo(col: np.ndarray, clase: str) -> np.ndarray:
    """El color final de la superficie, con lo que manda la ortofoto ya mezclado: en el movil no se paga en cada pixel."""
    capa, lado, base, tinte, claridad, rel = ORIGINAL["SUELOS"][clase]
    otro = ORIGINAL["MEZCLAS"].get(clase)
    b = np.array(base)
    if otro:
        b = b * (1 - .35 * otro[3]) + np.array(otro[2]) * .35 * otro[3]
    return a_srgb(b * (1 - tinte) + lineal(col[:, :3]) * claridad * tinte)


def color_otro(col: np.ndarray, mat: str) -> np.ndarray:
    """Color final de muros, muebles y modelos: mismo reparto que HLSL_SUELO, sin la imagen."""
    if mat not in ORIGINAL["OTROS"]:
        return col[:, :3]
    _, _, base, tinte, claridad, *_ = ORIGINAL["OTROS"][mat]
    return a_srgb(np.array(base) * (1 - tinte) + lineal(col[:, :3]) * claridad * tinte)


def celda(nombre: str) -> dict:
    import malla_suelo as ms
    from clases_suelo import CLASES
    ms.REJILLA = REJILLA
    e0, n0, h0 = c.origen()
    muni, osm = lee_lsc(LSC / f"{nombre}.lsc"), (lee_lsc(LSC / f"{nombre}_osm.lsc") if (LSC / f"{nombre}_osm.lsc").exists() else {"mallas": [], "instancias": [], "luces": []})
    suelo, casa, muro, cristal, marca, agua, muro_o, marca_o, cristal_o = (Grupo() for _ in range(9))
    for m in ms.suelo(nombre):
        v = np.asarray(m.vertices, float)
        web = np.column_stack([v[:, 0] - e0, v[:, 2] - h0, -(v[:, 1] - n0)])
        nor = np.asarray(m.normales, float)
        nor = np.column_stack([nor[:, 0], nor[:, 2], -nor[:, 1]])
        caras, clase, col = np.asarray(m.caras), np.asarray(m.material), np.asarray(m.color)
        for k in np.unique(clase):
            u, i = np.unique(caras[clase == k], return_inverse=True)
            i = i.reshape(-1, 3)
            if CLASES[k] == "agua":
                agua.mete(web[u], nor[u], col[u], NUMERO["suelo_agua"], i)
            else:
                suelo.mete(web[u], nor[u], np.column_stack([color_suelo(col[u], CLASES[k]), np.full(len(u), 255)]), NUMERO["suelo_" + CLASES[k]], i)
    for fuente, (g_muro, g_marca, g_cristal) in ((muni, (muro, marca, cristal)), (osm, (muro_o, marca_o, cristal_o))):
        for m in fuente["mallas"]:
            if m["tipo"] in ("suelo", "agua"):
                continue
            web = a_web(m["v"] + np.array(m["origen"], "f8"))
            nor = np.column_stack([m["n"][:, 0], m["n"][:, 2], m["n"][:, 1]])
            for k, mat in enumerate(m["materiales"]):
                t = m["caras"][m["mat"] == k]
                if not len(t):
                    continue
                u, i = np.unique(t, return_inverse=True)
                i, col = i.reshape(-1, 3), m["color"][u]            # al cambiar de ejes, las caras ya quedan mirando hacia fuera
                if mat in ("fachada", "cubierta"):
                    es = mat == "fachada"
                    uv0 = m["uv"][0][u].astype(float)
                    uv0 -= np.floor(uv0.min(0) / 41.8) * 41.8 if not es else (0, 0)
                    if es:
                        uv0[:, 0] -= np.floor(uv0[:, 0].min())
                    uv1, uv2 = m["uv"][1][u].astype(float), m["uv"][2][u].astype(float)
                    est = np.floor(uv2[:, 0])
                    sem = np.floor((uv2[:, 0] - est) * 997)
                    uv = np.column_stack([np.clip(np.round(uv0 * 100), 0, 65535), np.clip(np.round((uv1 + 4) * 512), 0, 65535), est * 1000 + sem, np.clip(np.round(uv2[:, 1] * 512), 0, 65535)]).astype(np.int64)
                    if not es:
                        uv[:, 2:] = 0
                    casa.mete(web[u], nor[u], col, 0 if es else 1, i, uv)
                elif m["tipo"] == "marcas":
                    p0, p1, p2 = (web[u][i[:, q]] for q in range(3))        # siempre boca arriba: en el paquete vienen al reves que lo demas
                    i = np.where((np.cross(p1 - p0, p2 - p0)[:, 1] < 0)[:, None], i[:, ::-1], i)
                    g_marca.mete(web[u], nor[u], col, NUMERO["marca"], i)
                elif mat == "cristal":
                    g_cristal.mete(web[u], nor[u], col, NUMERO[mat], i)
                else:
                    g_muro.mete(web[u], nor[u], np.column_stack([color_otro(col, mat), np.full(len(u), 255)]), NUMERO.get(mat, NUMERO["liso"]), i)
    # --- el cuadro de la celda: todo cabe en 327 m ---
    def cuadro(*grupos):
        v = [x for g in grupos for x in g.v]
        if not v:
            return np.zeros(3), PASO
        o = np.floor(np.min([x.min(0) for x in v], 0) / .02) * .02
        return o, PASO if (np.max([x.max(0) for x in v], 0) - o).max() < 65500 * PASO else 2 * PASO     # un edificio que se sale mucho de la celda
    tam = {}
    lado_a, paso = cuadro(casa)
    tam["a"] = guarda(SALE / f"celdas/{nombre}.a.bin", casa.tablas("c", lado_a, paso), {"o": lado_a.tolist(), "s": paso})
    o, paso = cuadro(suelo, muro, cristal, marca, agua)
    fila = c.celdas().set_index("celda").loc[nombre].geometry.bounds
    quieto = copias(muni["instancias"])
    clase = raster_clase(fila)
    tam["b"] = guarda(SALE / f"celdas/{nombre}.b.bin", suelo.tablas("s", o, paso) | muro.tablas("m", o, paso) | cristal.tablas("g", o, paso) | marca.tablas("k", o, paso) | agua.tablas("w", o, paso) | quieto[0] | {"clase": clase},
                      {"o": o.tolist(), "s": paso, "grupos": quieto[1], "oi": quieto[2]})
    if osm["mallas"] or osm["instancias"]:
        oo, paso = cuadro(muro_o, marca_o, cristal_o)
        q = copias(osm["instancias"])
        tam["c"] = guarda(SALE / f"celdas/{nombre}_osm.bin", muro_o.tablas("m", oo, paso) | cristal_o.tablas("g", oo, paso) | marca_o.tablas("k", oo, paso) | q[0], {"o": oo.tolist(), "s": paso, "grupos": q[1], "oi": q[2]})
    v = np.concatenate(casa.v + suelo.v)
    return {"n": nombre, "x": round(fila[0] - e0, 1), "z": round(-(fila[3] - n0), 1), "y": [round(float(v[:, 1].min()), 1), round(float(v[:, 1].max()), 1)], "t": tam,
            "tri": [int(sum(len(t) for t in g.t)) for g in (casa, suelo, muro, muro_o, marca, marca_o)]}


NO_VAN = {"seto_hojas"}                          # los setos de la web llevan sus propias hojas


def copias(grupos: list) -> tuple[dict, list, list]:
    grupos = [g for g in grupos if g["modelo"] not in NO_VAN and not g["modelo"].startswith("arbol_")]
    if not grupos:
        return {}, [], [0, 0, 0]
    m = np.concatenate([g["m"] for g in grupos]).astype(float)
    web = a_web(m[:, :3])
    o = np.floor(web.min(0))
    q = np.round((web - o) / .01).astype(np.int64)
    if q.max() > 65535:
        raise ValueError("copias fuera del cuadro")
    giro = np.round((m[:, 3] % 360) / 360 * 65536).astype(np.int64) % 65536
    dato = np.clip(np.round(m[:, 8] * 255), 0, 255).astype(int) + 256 * np.clip(np.round(m[:, 9]), 0, 255).astype(int)
    orden, i = [], 0
    for g in grupos:
        orden.append([g["modelo"], i, g["copias"], g["tipo"]])
        i += g["copias"]
    return {"ip": np.column_stack([q, giro]).astype("<u2"), "is": np.column_stack([np.clip(np.round(m[:, 5:8] * 1000), 0, 65535), dato]).astype("<u2"), "ia": np.clip(np.round(m[:, 4] * 100), -32000, 32000).astype("<i2")}, orden, o.tolist()


def raster_clase(caja) -> np.ndarray:
    """La clase de suelo metro a metro, para las pisadas, la hierba y lo que resbala un coche."""
    import rasterio
    from rasterio.windows import from_bounds
    with rasterio.open(c.PROCESADOS / "clases_50cm.tif") as f:
        return f.read(1, window=from_bounds(*caja, f.transform), out_shape=(256, 256), boundless=True, fill_value=0).astype("u1")


def celdas() -> None:
    t = time.time()
    n = list(c.celdas().celda)
    with ProcessPoolExecutor(int(os.environ.get("HILOS", 6))) as p:
        filas = list(p.map(celda, n, chunksize=4))
    (SALE / "celdas.json").write_text(json.dumps(filas, separators=(",", ":")), encoding="utf-8")
    suma = np.array([f["tri"] for f in filas])
    print(len(filas), "celdas;", "triangulos casa, suelo, muro, muro_osm, marca, marca_osm:", suma.sum(0).tolist(), "mayor", suma.max(0).tolist())
    print("MB:", {k: round(sum(f["t"].get(k, 0) for f in filas) / 1e6, 1) for k in "abc"}, "mayor", {k: round(max(f["t"].get(k, 0) for f in filas) / 1e6, 2) for k in "abc"}, round(time.time() - t), "s")


# ------------------------------------------------------------------ modelos
def normales(v: np.ndarray, t: np.ndarray, angulo: float = 42) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vertices, normales y caras, con la arista viva donde dos caras se doblan mas del angulo."""
    a, b, d = (v[t[:, k]] for k in range(3))
    nc = np.cross(b - a, d - a)
    area = np.linalg.norm(nc, axis=1, keepdims=True)
    nu = nc / np.maximum(area, 1e-12)
    esq = t.ravel()
    cara = np.repeat(np.arange(len(t)), 3)
    orden = np.argsort(esq, kind="stable")
    ini = np.flatnonzero(np.r_[True, np.diff(esq[orden]) != 0])
    fin = np.r_[ini[1:], len(orden)]
    sale = np.empty((len(esq), 3))
    lim = np.cos(np.radians(angulo))
    for i, f in zip(ini, fin):
        q = orden[i:f]
        k = cara[q]
        cerca = nu[k] @ nu[k].T > lim
        sale[q] = cerca @ nc[k]
    sale /= np.maximum(np.linalg.norm(sale, axis=1, keepdims=True), 1e-12)
    todo = np.column_stack([np.round(v[esq] * 1e4), np.round(sale * 100)])
    _, u, idx = np.unique(todo, axis=0, return_index=True, return_inverse=True)
    return v[esq][u], sale[u], idx.reshape(-1, 3)


def aligera(v: np.ndarray, t: np.ndarray, cuantos: int, borde: bool = True) -> tuple[np.ndarray, np.ndarray]:
    import pyfqmr
    q, idx = np.unique(np.round(v * 2000).astype(np.int64), axis=0, return_inverse=True)
    t = idx.reshape(-1)[t]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
    if len(t) <= cuantos or len(t) < 24:
        return q / 2000, t
    s = pyfqmr.Simplify()
    s.setMesh(q / 2000, t.astype(np.int32))
    s.simplify_mesh(target_count=int(cuantos), aggressiveness=5, preserve_border=borde, verbose=0)
    v2, t2, _ = s.getMesh()
    return v2, t2


def ligero(m: dict, cuantos: int | None, borde: bool = True) -> Grupo:
    """Un modelo con pocos triangulos: cada material y color por separado, para que no se mezclen."""
    g = Grupo()
    v = np.column_stack([m["v"][:, 0], m["v"][:, 2], m["v"][:, 1]]).astype(float) / 100
    n = np.column_stack([m["n"][:, 0], m["n"][:, 2], m["n"][:, 1]])
    clave = m["mat"].astype(np.int64) * 2 ** 24 + (m["color"][m["caras"][:, 0]][:, :3].astype(np.int64) @ (65536, 256, 1))
    total = len(m["caras"])
    for k in np.unique(clave):
        t = m["caras"][clave == k]
        mat = m["materiales"][int(k >> 24)]
        if mat in ("hoja", "lluvia", "chorro", "humo", "fuego", "chispa", "hierba") and m["nombre"] not in ("SM_planta_maceta", "SM_surtidor"):
            continue
        col = color_otro(m["color"][t[0, :1]], mat)
        pinta = mat == "coche"
        if pinta:
            col = np.array([[255, 255, 255]])
        u, i = np.unique(t, return_inverse=True)
        i = i.reshape(-1, 3)
        if cuantos and total > cuantos:
            quiere = max(min(len(t), 260) if borde else 8, int(len(t) * cuantos / total))      # de cerca, los pilotos y los tiradores no se tocan
            v2, t2 = aligera(v[u], i, quiere, borde)
            if not len(t2):
                continue
            v2, n2, t2 = normales(v2, t2)
        else:
            v2, n2, t2 = v[u], n[u], i
        g.mete(v2, n2, np.tile(np.r_[col[0], 255 if pinta else 0], (len(v2), 1)), NUMERO.get(mat, NUMERO["liso"]), t2)
    return g


GRANDES = {"coche_": (7600, 2400, 560), "avion_": (6500, 1500, 420), "moto": (3200, 420), "caja_": (420, 90), "jamones": (420, 90), "bandeja_": (420, 60), "flores_": (420, 60), "estanteria": (700, 160), "gondola": (900, 160), "metro_poste": (500, 90),
           "cerca_poste": (500, 90), "tren_": (2600, 500), "cerca_": (2600, 500), "rel_rotulo": (700, 60), "rel_": (99999, 0),
           "surtidor": (99999, 0), "paracaidas": (99999, 0)}                    # la tela va por las dos caras: al aligerarla salen agujeros
FUERA = ("arbol_", "hierba", "lluvia", "mota_", "seto_hojas", "traza", "disco_helice")


def _uno(nombre: str) -> tuple[str, list]:
    m = next(x for x in _uno.d["mallas"] if x["nombre"] == "SM_" + nombre)
    cerca, *resto = next((v for k, v in GRANDES.items() if nombre.startswith(k)), (900, 160))
    if nombre.endswith("_rueda"):
        cerca, resto = 260, [60]
    lejos, medio = resto[-1], resto[:-1]
    n = m["triangulos"]
    pasos = [ligero(m, cerca if n > cerca * 1.15 else None)]
    pasos += [ligero(m, k, False) for k in medio]
    if lejos and n > lejos * 2.5:
        pasos.append(ligero(m, lejos, False))
    return nombre, [(np.concatenate(g.v), np.concatenate(g.n), np.concatenate(g.c), np.concatenate(g.m), np.concatenate(g.t)) for g in pasos if g.base], m["datos"], [m["v"].min(0).tolist(), m["v"].max(0).tolist()]


def _prepara():
    _uno.d = lee_lsc(LSC / "modelos.lsc")


def modelos() -> None:
    t0 = time.time()
    d = lee_lsc(LSC / "modelos.lsc")
    nombres = [m["nombre"][3:] for m in d["mallas"] if not m["nombre"][3:].startswith(FUERA)]
    p, n, col, tri, fichas, iv, it = [], [], [], [], {}, 0, 0
    with ProcessPoolExecutor(int(os.environ.get("HILOS", 6)), initializer=_prepara) as px:
        for nombre, pasos, datos, caja in px.map(_uno, nombres, chunksize=4):
            ficha = {"lod": [], "caja": [[round(x / 100, 3) for x in q] for q in caja]}
            for k in ("sin_choque", "tronco"):
                if k in datos:
                    ficha[k] = datos[k]
            for v, nn, cc, mm, tt in pasos:
                todo = np.column_stack([np.round(v * 1000), mm, np.round(nn * 127), cc]).astype(np.int64)
                _, u, idx = np.unique(todo, axis=0, return_index=True, return_inverse=True)
                tt = idx.reshape(-1)[tt]
                tt = tt[(tt[:, 0] != tt[:, 1]) & (tt[:, 1] != tt[:, 2]) & (tt[:, 2] != tt[:, 0])]
                w = todo[u]
                p.append(w[:, :4]); n.append(np.column_stack([w[:, 4:7], np.zeros(len(w), int)])); col.append(w[:, 7:]); tri.append(tt)
                ficha["lod"].append([iv, len(w), it, tt.size])
                iv += len(w)
                it += tt.size
            fichas[nombre] = ficha
    b = guarda(SALE / "modelos.bin", {"p": np.concatenate(p).astype("<i2"), "n": np.concatenate(n).astype("i1"), "c": np.concatenate(col).astype("u1"), "i": np.concatenate(tri).astype("<u2")}, {"modelos": fichas})
    print(len(fichas), "modelos,", iv, "vertices,", it // 3, "triangulos,", round(b / 1e6, 2), "MB,", round(time.time() - t0), "s;", {k: [x[3] // 3 for x in f["lod"]] for k, f in fichas.items() if k.startswith(("coche_b", "coche_a", "moto", "tren_c", "gondola_a"))})


# ------------------------------------------------------------------ arboles
# tipo de hoja del que se saca el racimo y cuantos racimos lleva la copa
COPAS = {"arbol_ancho_a": ("ancho", 120), "arbol_ancho_b": ("ancho", 120), "arbol_joven_a": ("ancho", 60), "arbol_ligero_a": ("oval", 110), "arbol_ligero_b": ("oval", 110), "arbol_joven_b": ("oval", 60), "arbol_columna": ("oval", 80),
         "arbol_menudo": ("oval", 54), "arbol_ciruelo": ("oval", 54), "arbol_cipres": ("cipres", 70), "arbol_pino_a": ("pino", 110), "arbol_pino_b": ("pino", 100), "arbol_cedro": ("cedro", 110), "arbol_palmera": ("palma", 0)}
MUESTRA = {"ancho": "arbol_ancho_a", "oval": "arbol_ligero_a", "cipres": "arbol_cipres", "pino": "arbol_pino_a", "cedro": "arbol_cedro"}


def retrata(v: np.ndarray, t: np.ndarray, col: np.ndarray, ancho: int, alto: int, caja, extra: int = 2) -> np.ndarray:
    """Foto de frente, sin perspectiva, de una malla con color en los vertices: mira hacia -z. Devuelve RGBA de 8 bits."""
    az = np.random.default_rng(5)
    W, H = ancho * extra, alto * extra
    x0, y0, x1, y1 = caja
    p = np.column_stack([(v[:, 0] - x0) / (x1 - x0) * W, (y1 - v[:, 1]) / (y1 - y0) * H, v[:, 2]])
    a, b, d = (p[t[:, k]] for k in range(3))
    area = np.abs((b[:, 0] - a[:, 0]) * (d[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (d[:, 0] - a[:, 0])) / 2
    n = np.minimum(np.ceil(area * 2.2).astype(int) + 3, 4000)
    k = np.repeat(np.arange(len(t)), n)
    r1, r2 = np.sqrt(az.random(len(k))), az.random(len(k))
    w = np.column_stack([1 - r1, r1 * (1 - r2), r1 * r2])
    q = a[k] * w[:, :1] + b[k] * w[:, 1:2] + d[k] * w[:, 2:]
    ix, iy = np.floor(q[:, 0]).astype(int), np.floor(q[:, 1]).astype(int)
    m = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
    k, w, q, ix, iy = k[m], w[m], q[m], ix[m], iy[m]
    sitio = iy * W + ix
    orden = np.lexsort((-q[:, 2], sitio))        # delante, lo de mayor z
    s = sitio[orden]
    prim = orden[np.r_[True, s[1:] != s[:-1]]]
    lin = col[t[k[prim]]]                        # n x 3 x 3
    foto = np.zeros((H * W, 4))
    foto[sitio[prim], :3] = (lin * w[prim][:, :, None]).sum(1)
    foto[sitio[prim], 3] = 1
    foto = foto.reshape(H, W, 4)
    chico = foto.reshape(alto, extra, ancho, extra, 4).mean((1, 3))
    chico[..., :3] /= np.maximum(chico[..., 3:], 1e-6)
    return chico


def rellena(foto: np.ndarray) -> np.ndarray:
    """Color por debajo de lo transparente, para que no salga un cerco oscuro al alejarse."""
    from scipy import ndimage
    m = foto[..., 3] > .02
    if m.all() or not m.any():
        return foto
    i = ndimage.distance_transform_edt(~m, return_distances=False, return_indices=True)
    foto[..., :3] = foto[..., :3][i[0], i[1]]
    return foto


def _arbol(nombre: str):
    from scipy.cluster.vq import kmeans2
    d = _uno.d
    m = next(x for x in d["mallas"] if x["nombre"] == "SM_" + nombre)
    v = np.column_stack([m["v"][:, 0], m["v"][:, 2], m["v"][:, 1]]).astype(float) / 100
    lin = lineal(m["color"][:, :3])
    hoja = m["caras"][np.isin(m["mat"], [i for i, k in enumerate(m["materiales"]) if k == "hoja"])]
    palo = m["caras"][np.isin(m["mat"], [i for i, k in enumerate(m["materiales"]) if k.startswith("corteza")])]
    az = np.random.default_rng(9)
    # --- la foto de lejos, entera ---
    alto, radio = float(v[:, 1].max()), float(np.abs(v[:, [0, 2]]).max())
    medio = np.array([0, np.percentile(v[hoja.ravel(), 1], 45), 0])
    hondo = np.linalg.norm((v - medio) / (radio, max(alto - medio[1], .1), radio), axis=1)
    sombra = np.clip(.42 + .62 * hondo, .42, 1.05)[:, None] * np.clip(.80 + .28 * (v[:, 1:2] - medio[1]) / max(alto - medio[1], .1), .55, 1.1)
    caja = (-radio, 0, radio, alto)
    foto = rellena(retrata(v, np.concatenate([hoja, palo]), np.concatenate([lin * sombra]), 512, 512, caja, 2))
    # --- de cerca: tronco, ramas y racimos ---
    g = Grupo()
    u, i = np.unique(palo, return_inverse=True)
    i = i.reshape(-1, 3)
    v2, t2 = aligera(v[u], i, 620)
    v2, n2, t2 = normales(v2, t2, 80)
    corteza = next(k for k in m["materiales"] if k.startswith("corteza"))
    g.mete(v2, n2, np.tile(np.r_[color_otro(m["color"][palo[:1, 0]], corteza)[0], 0], (len(v2), 1)), NUMERO[corteza], t2)
    tipo, cuantos = COPAS[nombre]
    cartas = []
    if cuantos:
        ce = v[hoja].mean(1)
        col = lin[hoja[:, 0]]
        q = az.choice(len(ce), min(len(ce), 30000), replace=False)
        cen, cual = kmeans2(ce[q], cuantos, minit="++", seed=4, iter=12)
        for k in range(cuantos):
            s = cual == k
            if s.sum() < 12:
                continue
            p, tam = cen[k], np.sqrt(((ce[q][s] - cen[k]) ** 2).sum(1).mean())
            fuera = (p - medio) / (radio, max(alto - medio[1], .1), radio)
            cartas.append(np.r_[p, tam * 1.62, fuera / max(np.linalg.norm(fuera), .2), col[q][s].mean(0), min(1.0, np.linalg.norm(fuera))])
    racimo = None
    if tipo in MUESTRA and MUESTRA[tipo] == nombre:                 # el racimo de este tipo de hoja: dos trozos de la piel de la copa vistos de frente
        racimo = []
        ce = v[hoja].mean(1)
        for giro, h in ((0.0, .55), (2.2, .72)):
            r = {"ancho": .85, "oval": .75, "pino": .8, "cedro": .75, "cipres": .55}[tipo]
            y = medio[1] + (alto - medio[1]) * (h - .5)
            ca, sa = np.cos(giro), np.sin(giro)
            w = np.column_stack([v[:, 0] * ca - v[:, 2] * sa, v[:, 1], v[:, 0] * sa + v[:, 2] * ca])
            cw = w[hoja].mean(1)
            frente = cw[(np.abs(cw[:, 0]) < r) & (np.abs(cw[:, 1] - y) < r)]
            z1 = np.percentile(frente[:, 2], 98)
            en = np.array([0, y, z1 - r * .9])
            borde = r * (.74 + .20 * np.sin(5 * np.arctan2(cw[:, 1] - y, cw[:, 0]) + giro) * .6 + .10 * np.sin(11 * np.arctan2(cw[:, 1] - y, cw[:, 0])))
            de = (np.hypot(cw[:, 0], cw[:, 1] - y) < borde) & (cw[:, 2] > z1 - r * 2.6)
            h2 = hoja[de]
            media = lin[h2[:, 0]].mean(0)
            som = np.clip(1.08 + .30 * (w[:, 2:3] - z1) / r, .34, 1.15)
            foto2 = retrata(w, h2, lin / media * som * .5, 512, 512, (-r, y - r, r, y + r), 2)
            racimo.append(rellena(foto2))
    return nombre, g.tablas("", np.floor(np.concatenate(g.v).min(0)) - 1, .001), np.floor(np.concatenate(g.v).min(0)) - 1, np.array(cartas), tipo, foto, racimo, [radio, alto]


def ramillete(lobulos: bool, semilla: int, lado: int = 512) -> "Image":
    """Un ramo de hojas visto de frente, para las copas de cerca: las de atras mas oscuras y las de fuera mas sueltas. En gris, que el color lo pone cada arbol."""
    from PIL import Image, ImageDraw
    az, S = np.random.default_rng(semilla), lado * 3
    t = np.linspace(0, 1, 9)
    if lobulos:                                  # platano: cinco puntas
        ang = np.radians([-90, -128, -140, -20 - 180, 160, 128, 90, 52, 20, 20 - 40, -40, -52])
        r = np.array([.10, .55, .34, .78, .40, .86, 1.0, .86, .40, .78, .34, .55])
        ang = np.radians([270, 232, 214, 196, 160, 138, 112, 90, 68, 42, 20, -16, -34, -52])
        r = np.array([.12, .52, .40, .80, .46, .90, .50, 1.05, .50, .90, .46, .80, .40, .52])
        forma = np.column_stack([r * np.cos(ang), r * np.sin(ang)])
    else:                                        # ovalada con punta
        an = .46 * np.sin(np.pi * t ** .82)
        forma = np.concatenate([np.column_stack([an, t * 2 - 1]), np.column_stack([-an, t * 2 - 1])[::-1]])
    im = Image.new("RGBA", (S, S))
    d = ImageDraw.Draw(im)
    n = 150 if lobulos else 320
    tam = S * (.062 if lobulos else .046)
    brazos = az.uniform(0, 2 * np.pi, 7)
    for k in range(n):
        z = k / n                                # de atras a delante
        g = brazos[az.integers(7)] + az.normal(0, .33)
        rr = np.sqrt(az.uniform()) * (.92 - .18 * z)
        x, y = S / 2 + np.cos(g) * rr * S * .43, S / 2 + np.sin(g) * rr * S * .43
        giro, chata = az.uniform(0, 2 * np.pi), az.uniform(.42, 1.0)
        q = forma * [chata, 1] * tam * az.uniform(.72, 1.22)
        c_, s_ = np.cos(giro), np.sin(giro)
        q = q @ np.array([[c_, s_], [-s_, c_]]) + [x, y]
        luz = np.clip((.40 + .62 * z) * az.uniform(.80, 1.20), .16, 1.0)
        tono = a_srgb(np.clip(np.array([[luz * .56 * az.uniform(.92, 1.12), luz * .53, luz * .50 * az.uniform(.8, 1.05)]]), 0, 1))[0]
        d.polygon([tuple(p) for p in q], fill=(*map(int, tono), 255))
        nervio = q[[0, len(q) // 2]] if lobulos else q[[0, len(t) - 1]]
        d.line([tuple(p) for p in nervio], fill=tuple(int(v * 1.18) if v * 1.18 < 255 else 255 for v in tono) + (255,), width=max(2, S // 420))
    chica = im.resize((lado, lado), Image.LANCZOS)
    a = np.asarray(chica).copy()                 # donde no hay hoja, el gris medio: que las versiones pequenas no saquen un borde negro
    a[a[..., 3] < 8, :3] = 148
    return Image.fromarray(a, "RGBA")


def imagen(foto: np.ndarray, lineal_: bool = True) -> "Image":
    from PIL import Image
    rgb = a_srgb(foto[..., :3]) if lineal_ else np.clip(foto[..., :3] * 255, 0, 255).astype("u1")
    return Image.fromarray(np.dstack([rgb, np.clip(foto[..., 3] * 255, 0, 255).astype("u1")]), "RGBA")


def arboles() -> None:
    from PIL import Image
    t0 = time.time()
    tipos = list(COPAS)
    fichas, tab, iv, it, ic = {}, {"p": [], "n": [], "c": [], "i": [], "k": []}, 0, 0, 0
    lejos = Image.new("RGBA", (2048, 2048))
    hojas = Image.new("RGBA", (2048, 1024))
    lugar = {k: i for i, k in enumerate(MUESTRA)}
    with ProcessPoolExecutor(int(os.environ.get("HILOS", 6)), initializer=_prepara) as px:
        for j, (nombre, a, o, cartas, tipo, foto, racimo, tam) in enumerate(px.map(_arbol, tipos)):
            lejos.paste(imagen(foto), (j % 4 * 512, j // 4 * 512))
            for k, f in enumerate(racimo or []):
                i = lugar[tipo] * 2 + k
                if i < 8:
                    hojas.paste(imagen(f), (i % 4 * 512, i // 4 * 512))
            fichas[nombre] = {"n": j, "o": o.tolist(), "v": [iv, len(a["p"])], "i": [it, a["i"].size], "cartas": [ic, len(cartas)], "hoja": min(lugar.get(tipo, 0), 3), "radio": round(tam[0], 2), "alto": round(tam[1], 2)}
            tab["p"].append(a["p"]); tab["n"].append(a["n"]); tab["c"].append(a["c"]); tab["i"].append(a["i"])
            if len(cartas):
                tab["k"].append(cartas)
            iv, it, ic = iv + len(a["p"]), it + a["i"].size, ic + len(cartas)
    for k in range(4):
        hojas.paste(ramillete(k < 2, 40 + k), (k * 512, 0))
    lejos.save(SALE / "arboles_lejos.webp", quality=82, method=6, exact=True)
    hojas.save(SALE / "arboles_hojas.webp", quality=82, method=6, exact=True)
    # --- donde esta cada uno, los de todo el mapa ---
    fila = []
    for r in sorted(LSC.glob("*.lsc")):
        if r.stem in ("modelos", "horizonte"):
            continue
        for g in lee_lsc(r)["instancias"]:
            if g["modelo"] in fichas:
                m = g["m"].astype(float)
                w = a_web(m[:, :3])
                fila.append(np.column_stack([w, m[:, 5], m[:, 3] % 360, m[:, 8], np.full(len(m), fichas[g["modelo"]]["n"])]))
    f = np.concatenate(fila)
    b = guarda(SALE / "arboles.bin", {k: np.concatenate(x).astype({"p": "<u2", "n": "i1", "c": "u1", "i": "<u2", "k": "<f4"}[k]) for k, x in tab.items()} | {
        "sitio": f[:, :4].astype("<f4"), "dato": np.column_stack([np.round(f[:, 4] / 360 * 255), np.clip(f[:, 5] * 255, 0, 255), f[:, 6], np.zeros(len(f))]).astype("u1")}, {"tipos": fichas, "orden": tipos})
    print(len(f), "arboles,", len(tipos), "tipos,", {k: v["i"][1] // 3 for k, v in fichas.items()}, round(b / 1e6, 2), "MB,", round(time.time() - t0), "s")


# ------------------------------------------------------------------ texturas
def texturas() -> None:
    from PIL import Image
    carpeta = c.PROCESADOS / "texturas"
    t0 = time.time()
    for lado, cal in ((512, 86), (256, 86)):
        hoja, tono = Image.new("RGB", (6 * lado, 5 * lado)), Image.new("RGB", (6 * lado // 2, 5 * lado // 2))
        for i in range(27):
            a = Image.open(carpeta / f"superficies_{i:02d}.png").resize((lado, lado), Image.LANCZOS)
            r, g, b, al = a.split()              # claridad y la normal en x e y; la aspereza va por material
            hoja.paste(Image.merge("RGB", (r, b, al)), (i % 6 * lado, i // 6 * lado))
            tono.paste(Image.open(carpeta / f"tonos_{i:02d}.png").convert("RGB").resize((lado // 2, lado // 2), Image.LANCZOS), (i % 6 * lado // 2, i // 6 * lado // 2))
        hoja.save(SALE / f"superficies_{lado}.jpg", quality=cal, subsampling=0, optimize=True)
        tono.save(SALE / f"tonos_{lado}.jpg", quality=cal, subsampling=0, optimize=True)
        h, k = lado, 8
        color, dato = Image.new("RGB", (k * h, 4 * h)), Image.new("RGB", (k * h // 2, 4 * h // 2))
        for i in range(32):
            a, b = Image.open(carpeta / f"huecos_{i:02d}.png").convert("RGBA"), Image.open(carpeta / f"huecosn_{i:02d}.png").convert("RGBA")
            q = np.asarray(a).astype(float) / 255
            rgb = np.where(q[..., 3:] > .02, q[..., :3], .35)
            color.paste(Image.fromarray((rgb * 255).astype("u1")).resize((h, h), Image.LANCZOS), (i % k * h, i // k * h))
            dato.paste(Image.merge("RGB", (a.split()[3], b.split()[3], b.split()[2])).resize((h // 2, h // 2), Image.LANCZOS), (i % k * h // 2, i // k * h // 2))
        color.save(SALE / f"huecos_{lado}.jpg", quality=84, subsampling=0, optimize=True)
        dato.save(SALE / f"huecosd_{lado}.jpg", quality=90, subsampling=0, optimize=True)
    Image.open(c.PROCESADOS / "interfaz/T_Mapa.png").resize((4096, 4096), Image.LANCZOS).save(SALE / "mapa.webp", quality=80, method=6)
    Image.open(c.PROCESADOS / "interfaz/T_Mapa.png").resize((2048, 2048), Image.LANCZOS).save(SALE / "mapa_chico.webp", quality=78, method=6)
    print({f.name: round(f.stat().st_size / 1e6, 2) for f in SALE.glob("*.*p*g") if f.suffix in (".jpg", ".webp")}, round(time.time() - t0), "s")


# ------------------------------------------------------------------ redes, sitios y tablas
def redes() -> None:
    b = (DATOS / "red_trafico.bin").read_bytes()
    nc, np_, ne, nch, ncr, ncab = np.frombuffer(b, "<i4", 6, 4)
    i = 28
    car = np.frombuffer(b, "<i4", nc * 12, i).reshape(-1, 12).copy(); i += car.nbytes
    pun = np.frombuffer(b, "<f4", np_ * 3, i).reshape(-1, 3); i += pun.nbytes
    enl = np.frombuffer(b, "<i4", ne, i); i += enl.nbytes
    cho = np.frombuffer(b, "<i4", nch, i); i += cho.nbytes
    cru = np.frombuffer(b, "<i4", ncr * 6, i).reshape(-1, 6); i += cru.nbytes
    cab = np.frombuffer(b, "<i4", ncab * 7, i).reshape(-1, 7); i += cab.nbytes
    if i != len(b):
        raise ValueError(f"red_trafico.bin: sobran {len(b) - i} bytes")
    f = lambda a: np.ascontiguousarray(a).view("<f4")
    largo, vel = f(car[:, 2:3]).ravel() / 100, f(car[:, 3:4]).ravel() / 100
    carril = np.column_stack([car[:, 0], car[:, 1], car[:, 4], car[:, 5], car[:, 6], car[:, 7], car[:, 8], car[:, 9], car[:, 10], car[:, 11]]).astype("<i4")
    n1 = guarda(SALE / "trafico_osm.bin", {"carril": carril, "largo": largo.astype("<f4"), "vel": vel.astype("<f4"), "punto": a_web(pun).astype("<f4"), "enlace": enl.astype("<i4"), "choque": cho.astype("<i4"),
                                           "cruce": np.column_stack([a_web(f(cru[:, :3]).reshape(-1, 3)), f(cru[:, 3:]).reshape(-1, 3)]).astype("<f4"), "crucei": cru[:, 3:].astype("<i4"),
                                           "cabeza": np.column_stack([a_web(f(cab[:, :3]).reshape(-1, 3)), f(cab[:, 3:4])]).astype("<f4"), "cabezai": cab[:, 4:].astype("<i4")}, {})
    # peatones: la red entera tiene un punto cada 2-3 m; aqui, uno cada 10 m mas los cruces de caminos
    b = (DATOS / "red_peatonal.bin").read_bytes()
    n, e, nb = np.frombuffer(b, "<i4", 3, 4)
    p = np.frombuffer(b, "<f4", n * 5, 16).reshape(-1, 5)
    a = np.frombuffer(b, "<i4", e * 2, 16 + p.nbytes).reshape(-1, 2)
    ban = np.frombuffer(b, "<f4", nb * 4, 16 + p.nbytes + a.nbytes).reshape(-1, 4)
    q = np.frombuffer((DATOS / "red_peatonal_osm.bin").read_bytes(), "<i4", -1, 8).reshape(-1, 2)
    vec = [[] for _ in range(n)]
    for x, y in a:
        vec[x].append(y); vec[y].append(x)
    fijo = np.array([len(v) != 2 for v in vec])
    fijo[q.ravel()] = True
    nuevo, enlaces, visto = np.full(n, -1), [], np.zeros(n, bool)
    salen = []

    def alta(k):
        if nuevo[k] < 0:
            nuevo[k] = len(salen)
            salen.append(k)
        return int(nuevo[k])
    for s in np.r_[np.flatnonzero(fijo), np.arange(n)]:
        if visto[s] and not fijo[s]:
            continue
        for v in vec[s]:
            if visto[v] and not fijo[v]:
                continue
            ant, act, ini, lleva = s, v, alta(s), 0.0
            while True:
                lleva += float(np.hypot(*(p[act, :2] - p[ant, :2])))
                if fijo[act] or lleva > 1000 or visto[act]:
                    k = alta(act)
                    if k != ini:
                        enlaces.append((ini, k))
                    ini, lleva = k, 0.0
                if fijo[act] or visto[act]:
                    break
                visto[act] = True
                sig = [w for w in vec[act] if w != ant]
                if not sig:
                    alta(act)
                    break
                ant, act = act, sig[0]
        visto[s] = True
    enlaces = np.unique(np.sort(np.array(enlaces), axis=1), axis=0)
    s = p[salen]
    n2 = guarda(SALE / "peatones.bin", {"punto": np.column_stack([a_web(s[:, :3]), s[:, 3] / 100, s[:, 4]]).astype("<f4"), "enlace": enlaces.astype("<i4"), "banco": np.column_stack([a_web(ban[:, :3]), ban[:, 3]]).astype("<f4")}, {})
    cr = nuevo[q]
    n3 = guarda(SALE / "cruces_osm.bin", {"cruce": cr[(cr >= 0).all(1)].astype("<i4")}, {})
    filas = lambda f: list(csv.reader(open(DATOS / f, encoding="utf-8-sig"), delimiter=";"))
    pt = lambda x, y, z: [round(float(x) / 100, 2), round(float(z) / 100, 2), round(float(y) / 100, 2)]
    lug = {r[0]: {"nombre": r[1], "p": pt(*r[2:5]), "giro": float(r[5]) if len(r) > 5 and r[5] else 0} for r in filas("lugares.csv") if len(r) >= 5}
    rut = {r[0]: [pt(*x.split()) for x in r[1:] if x.strip()] for r in filas("rutas.csv") if len(r) > 1}
    coches = {r[0]: [float(x) for x in r[1:]] for r in filas("coches.csv")}
    mapa = [float(x) for x in filas("mapa.csv")[0]]
    calles = filas("calles.csv")
    metro = filas("metro.csv")
    (SALE / "sitios.json").write_text(json.dumps({"lugares": lug, "rutas": rut, "coches": coches, "mapa": [mapa[0] / 100, mapa[1] / 100, mapa[2] / 100], "materiales": [[k, *v] for k, v in MATERIALES.items()]}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("trafico", nc, "carriles", round(n1 / 1e6, 2), "MB; peatones", n, "->", len(s), "puntos,", len(enlaces), "enlaces,", len(ban), "bancos", round(n2 / 1e6, 2), "MB; cruces", n3, "B; lugares", len(lug), "rutas", len(rut))
    print("calles", calles[:2], len(calles), "metro", [x[:4] for x in metro[:3]], len(metro))


# ------------------------------------------------------------------ vista lejana
def lejos() -> None:
    import rasterio
    from PIL import Image
    from rasterio.enums import Resampling
    e0, n0, h0 = c.origen()
    x0, z0 = min(f["x"] for f in json.loads((SALE / "celdas.json").read_text())), min(f["z"] for f in json.loads((SALE / "celdas.json").read_text()))
    x1, z1 = max(f["x"] for f in json.loads((SALE / "celdas.json").read_text())) + 256, max(f["z"] for f in json.loads((SALE / "celdas.json").read_text())) + 256
    paso = 32
    nx, nz = int((x1 - x0) / paso) + 1, int((z1 - z0) / paso) + 1
    from rasterio.windows import from_bounds
    with rasterio.open(c.PROCESADOS / "alturas_suelo_50cm.tif") as f:
        banda = f.count
        a = f.read(banda, window=from_bounds(x0 + e0 - paso / 2, n0 - z1 - paso / 2, x1 + e0 + paso / 2, n0 - z0 + paso / 2, f.transform), out_shape=(nz, nx), boundless=True, fill_value=np.nan if f.nodata is None else f.nodata, resampling=Resampling.average, masked=True).filled(np.nan).astype(float)
    from scipy import ndimage
    malo = ~np.isfinite(a) | (a < 400) | (a > 900)
    i = ndimage.distance_transform_edt(malo, return_distances=False, return_indices=True)
    a = a[i[0], i[1]] - h0
    lado = 4096
    alto = int(round(lado * (z1 - z0) / (x1 - x0)))
    with rasterio.open(c.PROCESADOS / "color_suelo_1m.tif") as f:
        col = f.read(window=from_bounds(x0 + e0, n0 - z1, x1 + e0, n0 - z0, f.transform), out_shape=(f.count, alto, lado), boundless=True, fill_value=0, resampling=Resampling.average)[:3].transpose(1, 2, 0)
    with rasterio.open(c.PROCESADOS / "clases_50cm.tif") as f:
        clase = f.read(1, window=from_bounds(x0 + e0, n0 - z1, x1 + e0, n0 - z0, f.transform), out_shape=(alto, lado), boundless=True, fill_value=0, resampling=Resampling.nearest)
    from clases_suelo import CLASES
    sale = np.zeros_like(col)
    for k in np.unique(clase):
        m = clase == k
        sale[m] = color_suelo(col[m], CLASES[k]) if CLASES[k] in ORIGINAL["SUELOS"] else col[m]
    vacio = col.sum(2) == 0
    if vacio.any():
        i = ndimage.distance_transform_edt(vacio, return_distances=False, return_indices=True)
        sale = sale[i[0], i[1]]
    im = Image.fromarray(sale)
    im.save(SALE / "lejos.webp", quality=82, method=6)
    im.resize((2048, alto // 2), Image.LANCZOS).save(SALE / "lejos_chico.webp", quality=80, method=6)
    b = guarda(SALE / "lejos.bin", {"y": np.round(a * 50).astype("<i2")}, {"x": x0, "z": z0, "paso": paso, "nx": nx, "nz": nz, "ancho": x1 - x0, "fondo": z1 - z0})
    print("lejos", nx, "x", nz, "alturas", round(float(a.min()), 1), round(float(a.max()), 1), b, "B;", {f.name: round(f.stat().st_size / 1e6, 2) for f in SALE.glob("lejos*")})


def sonido() -> None:
    """Los sonidos del juego, que son propios (Herramientas/audio), en mp3."""
    son = c.PROCESADOS / "sonido"
    (SALE / "sonido").mkdir(parents=True, exist_ok=True)
    van = {"ambiente_dia": 80, "ambiente_noche": 80, "caja": 80, "cambio": 80, "choque": 80, "claxon": 80, "cumplido": 96, "derrape": 80, "elige": 80, "encargo": 96, "golpe": 80, "lluvia": 80, "menu": 80, "motor": 96, "motor_moto": 96, "motor_avion": 96,
           "paso": 80, "pisada": 80, "tela": 80, "puerta": 80, "ruedas": 80, "torcido": 96, "tren": 80, "azulejo": 96, "radio_toldo": 96, "radio_azotea": 96, "radio_suburbana": 96, "tema": 96}
    tarea = [subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-i", str(son / f"{k}.wav"), "-ac", "2" if k.startswith(("radio", "tema", "ambiente")) else "1", "-b:a", f"{v}k", "-map_metadata", "-1", str(SALE / f"sonido/{k}.mp3")]) for k, v in van.items()]
    print("sonidos", sum(x.wait() == 0 for x in tarea), "de", len(tarea), round(sum(f.stat().st_size for f in (SALE / "sonido").glob("*.mp3")) / 1e6, 1), "MB")


def gente() -> None:
    """Los vecinos que deja Herramientas/blender/personas_web.py, en cm enteros y con cuatro huesos por vertice."""
    from PIL import Image
    carpeta, fichas = c.PROCESADOS / "personas", {}
    for r in sorted(carpeta.glob("*_web.npz")):
        n, d = r.stem[:-4], np.load(r)
        tab = {}
        for k in (0, 1):
            todo = np.column_stack([np.round(d[f"p{k}"] * 10000), np.round(d[f"n{k}"] * 127), np.clip(np.round(d[f"u{k}"] * 65535), 0, 65535), d[f"j{k}"], np.round(d[f"w{k}"] * 255)]).astype(np.int64)
            _, u, idx = np.unique(todo, axis=0, return_index=True, return_inverse=True)
            w, cero = todo[u], np.zeros((len(u), 1), int)
            tab |= {f"p{k}": np.hstack([w[:, :3], cero]).astype("<i2"), f"n{k}": np.hstack([w[:, 3:6], cero]).astype("i1"), f"u{k}": w[:, 6:8].astype("<u2"), f"j{k}": w[:, 8:12].astype("u1"), f"w{k}": w[:, 12:16].astype("u1"),
                    f"i{k}": idx.reshape(-1).astype("<u2")}
        guarda(SALE / f"gente/{n}.bin", tab, {"cabeza": d["cabeza"].round(4).tolist(), "padre": d["padre"].tolist(), "alto": round(float(np.ptp(d["p0"][:, 1])), 3)})
        im = Image.open(carpeta / f"{n}_web.png").convert("RGBA").resize((768, 768), Image.LANCZOS)
        im.save(SALE / f"gente/{n}.webp", quality=80, method=6)
        fichas[n] = len(tab["i0"]) // 3
    print("gente", fichas, round(sum(f.stat().st_size for f in (SALE / "gente").glob("*")) / 1e6, 1), "MB")


def calles() -> None:
    filas = list(csv.reader(open(DATOS / "calles.csv", encoding="utf-8-sig"), delimiter=";"))
    s = [[f[0], [v for q in f[1:] if q.strip() for v in (round(int(q.split()[0]) / 100), round(int(q.split()[1]) / 100))]] for f in filas]
    (SALE / "calles.json").write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("calles", len(s))


PASOS = {"celdas": celdas, "modelos": modelos, "arboles": arboles, "texturas": texturas, "redes": redes, "calles": calles, "lejos": lejos, "sonido": sonido, "gente": gente}


def principal() -> int:
    for k in sys.argv[1:] or PASOS:
        PASOS[k]()
    return 0


if __name__ == "__main__":
    sys.exit(principal())
