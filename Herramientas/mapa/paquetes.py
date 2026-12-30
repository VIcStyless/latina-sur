"""Empaqueta cada celda de 256 m para Unreal: mallas listas y posiciones, en centimetros y ejes del juego.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/paquetes.py [celdas...]      (sin celdas, todas)

Formato .lsc: "LSC1", longitud del indice (uint32), indice JSON en UTF-8 y, desde el siguiente multiplo de 16, los datos seguidos:
por malla, posiciones y normales (3 x float32), uv (2 x float32 por canal), color (4 x uint8), triangulos (3 x int32) y material de
cada triangulo (uint8, relleno hasta 4). Lo lee Source/LatinaSurEditor. Lo que sale de OpenStreetMap (marcas viales, semaforos
orientados, paradas y vias) va en un segundo fichero, <celda>_osm.lsc: tiene otra licencia.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import shapely

import a_mano
import aerodromo
import cercanias
import cerramientos as ce
import comun as c
import viaducto
import copias as co
import hitos_3d as hitos
import malla_edificios as me
import malla_suelo as ms
from clases_suelo import CLASES

CARPETA = c.PROCESADOS / "celdas"


class Paquete:
    def __init__(self, celda: str):
        self.celda, self.mallas, self.instancias, self.luces, self.trozos, self.largo = celda, [], [], [], [], 0

    def _mete(self, a: np.ndarray) -> None:
        b = a.tobytes()
        b += b"\0" * (-len(b) % 4)
        self.trozos.append(b)
        self.largo += len(b)

    def malla(self, nombre: str, tipo: str, v, normal, uvs, color, caras, material, materiales, origen=None, datos=None) -> None:
        """v en EPSG:25830 y metros; material indexa la lista 'materiales'. Solo se guardan los materiales que se usan."""
        if not len(caras):
            return
        origen = np.asarray(origen if origen is not None else (*((v[:, :2].min(0) + v[:, :2].max(0)) / 2), v[:, 2].min()), float)
        usados, material = np.unique(material, return_inverse=True)
        xyz = np.column_stack(c.a_unreal(*v.T)) - np.array(c.a_unreal(*origen))
        self.mallas.append({"nombre": nombre, "tipo": tipo, "origen": [round(float(x), 3) for x in c.a_unreal(*origen)], "vertices": len(v), "triangulos": len(caras),
                            "uvs": len(uvs), "inicio": self.largo, "materiales": [materiales[i] for i in usados], "datos": datos or {}})
        self._mete(xyz.astype("<f4"))
        self._mete((normal * (1, -1, 1)).astype("<f4"))
        for u in uvs:
            self._mete(np.asarray(u).astype("<f4"))
        self._mete(color.astype("u1"))
        self._mete(caras.astype("<i4"))
        self._mete(material.astype("u1"))

    def pone(self, tipo: str, modelo: str, xyz, giro=0.0, cabeceo=0.0, escala=1.0, datos=(0.5, 0.0)) -> None:
        """Copias de un modelo: posicion en metros EPSG:25830, giro y cabeceo en grados del juego, escala (una para todas, una por copia o n x 3) y dos datos libres,
        el primero de ellos el tono (0,5 = tal cual)."""
        if not len(xyz):
            return
        if not isinstance(modelo, str):          # un modelo por copia: un grupo por modelo
            for x in np.unique(modelo):
                k = np.asarray(modelo) == x
                de = lambda v: v[k] if np.ndim(v) and len(v) == len(k) else v
                self.pone(tipo, str(x), np.asarray(xyz)[k], de(giro), de(cabeceo), de(escala), de(datos))
            return
        n = len(xyz)
        m = np.zeros((n, 10), "<f4")
        m[:, :3] = np.column_stack(c.a_unreal(*np.asarray(xyz, float).T))
        m[:, 3], m[:, 4] = giro, cabeceo
        m[:, 5:8] = np.asarray(escala, float)[:, None] if np.ndim(escala) == 1 else escala
        m[:, 8:10] = datos
        self.instancias.append({"tipo": tipo, "modelo": modelo, "copias": n, "inicio": self.largo})
        self._mete(m)

    def luz(self, e, n, h, giro, cabeceo, ancho, alto, lumenes, kelvin, alcance, sombra) -> None:
        """Foco rectangular de interior. Metros, lumenes y kelvin; con cabeceo -90 alumbra hacia abajo."""
        self.luces.append([round(float(x), 2) for x in (*c.a_unreal(e, n, h), giro, cabeceo, ancho * 100, alto * 100, lumenes, kelvin, alcance * 100, sombra)])

    def guarda(self, sufijo: str = "") -> Path:
        CARPETA.mkdir(parents=True, exist_ok=True)
        indice = json.dumps({"celda": self.celda, "mallas": self.mallas, "instancias": self.instancias, "luces": self.luces}, ensure_ascii=False).encode("utf-8")
        ruta = CARPETA / f"{self.celda}{sufijo}.lsc"
        with open(ruta, "wb") as f:
            f.write(b"LSC1" + np.uint32(len(indice)).tobytes() + indice)
            f.write(b"\0" * (-f.tell() % 16))
            for b in self.trozos:
                f.write(b)
        return ruta


def edificios(p: Paquete, d, piezas: pd.DataFrame) -> None:
    """Un edificio del nucleo, una malla. Los del margen y las piezas sueltas se funden por baldosas de 64 m."""
    suyas = piezas[(piezas.celda == p.celda) & ~piezas.id_3d.isin(hitos.FUERA)]
    solas = suyas[(suyas.capa == me.EDIFICIO) & (suyas.zona == "nucleo")]
    otras = suyas.drop(solas.index)
    corta = lambda i: (slice(d["pieza_v"][i], d["pieza_v"][i + 1]), slice(d["pieza_t"][i], d["pieza_t"][i + 1]))
    for i, f in zip(solas.index, solas.itertuples()):
        v, t = corta(i)
        xyz, k = hitos.recorta(f.id_3d, d["vertices"][v], d["caras"][t] - v.start, d["material"][t]) if f.id_3d in hitos.A_MANO else (d["vertices"][v], slice(None))
        nombre = f"SM_Edif_{f.id_3d}" if f.id_3d > 0 else f"SM_Edif_SinModelo_{-f.id_3d:03d}"
        p.malla(nombre, "edificio", xyz, d["normales"][v], [d["uv0"][v], d["uv1"][v], d["uv2"][v]], d["color"][v], (d["caras"][t] - v.start)[k], d["material"][t][k],
                me.MATERIALES, origen=(f.e, f.n, f.z_pie),
                datos={"id": int(f.id_3d), "anio": int(f.anio) if f.anio == f.anio else 0, "plantas": int(f.plantas) if f.plantas == f.plantas else 0, "uso": f.uso if isinstance(f.uso, str) else "",
                       "estilo": f.estilo, "origen": f.origen})
    for (capa_edif, b), g in otras.groupby([otras.capa == me.EDIFICIO, "baldosa"]):
        vs, ts, base = [], [], 0
        for i in g.index:
            v, t = corta(i)
            vs.append(np.arange(v.start, v.stop))
            ts.append((np.arange(t.start, t.stop), base - v.start))
            base += v.stop - v.start
        v = np.concatenate(vs)
        caras = np.concatenate([d["caras"][t] + o for t, o in ts])
        mat = np.concatenate([d["material"][t] for t, _ in ts])
        p.malla(f"SM_{'Margen' if capa_edif else 'Piezas'}_{p.celda}_{b:02d}", "margen" if capa_edif else "piezas", d["vertices"][v], d["normales"][v],
                [d["uv0"][v], d["uv1"][v], d["uv2"][v]], d["color"][v], caras, mat, me.MATERIALES, datos={"ids": [int(x) for x in g.id_3d]})


MARCAS = {0: (226, 226, 220), 1: (206, 168, 40)}


def detalle(p: Paquete, osm: Paquete, suelos) -> None:
    """Marcas viales, arbolado, mobiliario, coches y vias. A 'osm' va lo que depende de OpenStreetMap."""
    caja = c.celdas().set_index("celda").geometry.loc[p.celda].bounds
    x0, y0, x1, y1 = caja
    amplia = (x0 - 16, y0 - 16, x1 + 16, y1 + 16)
    clases, alturas = ms.Raster("clases_50cm.tif", amplia, 1), ms.Raster("alturas_suelo_50cm.tif", amplia)
    via = [CLASES.index(x) for x in ("calzada", "asfalto")]
    tri = np.concatenate([m.vertices[m.caras[np.isin(m.material, via)]] for m in suelos])
    d = np.load(c.PROCESADOS / "osm" / "marcas.npz")
    q, tipo = d["marcas"], d["tipo"]
    k = (q[:, :, 0].max(1) > x0) & (q[:, :, 0].min(1) < x1) & (q[:, :, 1].max(1) > y0) & (q[:, :, 1].min(1) < y1)
    for quien, nombre, marcas, color in [(p, "Aparcamiento", co.lineas_aparcamiento(caja), MARCAS[0]), (p, "Pista", _pista(caja), MARCAS[0])] + [(osm, "Marcas" if t == 0 else "Marcas_Amarillas", q[k & (tipo == t)], col) for t, col in MARCAS.items()]:
        r = co.tiende(marcas, tri)
        if r:
            v, normal, uv, caras = r
            quien.malla(f"SM_{nombre}_{p.celda}", "marcas", v, normal, [uv], np.tile(np.array([*color, 255], np.uint8), (len(v), 1)), caras, np.zeros(len(caras), int), ["marca"], datos={"marcas": True})
    t = _copias()
    t = t[t.celda == p.celda]
    for (de_osm, tipo_), g in t.groupby(["osm", "tipo"]):
        xy = g[["e", "n"]].to_numpy()
        for x in a_mano.de(caja):
            xy = x.aparta(xy)
        z = alturas.del_suelo(clases, *xy.T) + g.dz.to_numpy()
        (osm if de_osm else p).pone(tipo_, g.modelo.to_numpy(str), np.column_stack([xy, z]), g.giro.to_numpy(), 0.0, g.escala.to_numpy(), g[["d0", "d1"]].to_numpy())
    r = _relieve()
    r = r[r.celda == p.celda]
    r = r[~shapely.contains(viaducto.tablero(), shapely.points(r.e, r.n))]
    for modelo, g in r[r.celda == p.celda].groupby("modelo"):
        p.pone("Relieve", modelo, g[["e", "n", "z"]].to_numpy(), g.giro.to_numpy(), 0.0, np.column_stack([np.ones(len(g)), g.ancho / 3.2, g.planta / 3.0]), np.column_stack([g.tono, 0 * g.tono]))
    for tipo_, modelo, xyz, giro, escala, datos in a_mano.sueltos(caja, lambda q: alturas.del_suelo(clases, *np.asarray(q, float).T)):
        p.pone(tipo_, modelo, xyz, giro, 0.0, escala, datos)
    for modelo, f in co.coches(caja, clases, ms.Raster("mds_50cm.tif", amplia, 1), ms.Raster("terreno_50cm.tif", amplia, 1)).items():
        r = np.radians(-f[:, 2])
        u = np.stack([np.cos(r), np.sin(r)], 1) * 1.3
        delante, detras = (alturas.del_suelo(clases, *(f[:, :2] + s * u).T) for s in (1, -1))      # asentado sobre la pendiente de la calle
        p.pone("Coches", modelo, np.column_stack([f[:, :2], (delante + detras) / 2]), f[:, 2], np.clip(np.degrees(np.arctan2(delante - detras, 2.6)), -9, 9), 1.0, f[:, 3:5])
    m, traviesas, postes = co.vias(caja, alturas)
    if m.trozos:
        v, normal, uv, color, caras, mat = m.funde()
        osm.malla(f"SM_Railes_{p.celda}", "vias", v, normal, [uv], color, caras, mat, m.materiales)
    osm.pone("Vias", "traviesa", traviesas[:, :3], traviesas[:, 3])
    osm.pone("Vias", "catenaria", postes[:, :3], postes[:, 3])


def _pista(caja) -> np.ndarray:
    """Pintura de la pista de vuelo que cae en la celda; los trazos largos, partidos para que sigan el suelo."""
    q = aerodromo.marcas()
    x0, y0, x1, y1 = caja
    return q[(q[:, :, 0].max(1) > x0) & (q[:, :, 0].min(1) < x1) & (q[:, :, 1].max(1) > y0) & (q[:, :, 1].min(1) < y1)]


_rel = None


def _relieve():
    global _rel
    if _rel is None:
        _rel = pd.read_pickle(c.PROCESADOS / "relieve.pkl")
    return _rel


_tabla = None


def _copias():
    global _tabla
    if _tabla is None:
        _tabla = pd.read_pickle(c.PROCESADOS / "copias.pkl")
    return _tabla


_d = None


def _abre():
    global _d
    if _d is None:
        with np.load(c.PROCESADOS / "mallas_edificios.npz") as f:
            _d = {k: f[k] for k in f.files}, pd.read_csv(c.PROCESADOS / "piezas_malla.csv")
    return _d


def celda(nombre: str) -> dict:
    t0 = time.monotonic()
    p = Paquete(nombre)
    suelos = ms.suelo(nombre)
    for m in suelos:
        agua = "agua" in m.datos
        p.malla(m.nombre, "agua" if agua else "suelo", m.vertices, m.normales, [m.uv], m.color, m.caras, m.material, [f"suelo_{x}" for x in CLASES], origen=(*m.datos["centro"], c.origen()[2]),
                datos={"sin_choque": True, "sin_sombra": True} if agua else None)
    edificios(p, *_abre())
    hitos.mete(p, nombre)
    cuerpos, panos = ce.cerramientos(nombre)
    for n, m in cuerpos:
        v, normal, uv, color, caras, mat = m.funde()
        p.malla(n, "cerramientos", v, normal, [uv], color, caras, mat, m.materiales)
    for modelo, *lo_demas in panos:
        p.pone("Vallas", modelo, *lo_demas)
    osm = Paquete(nombre)
    detalle(p, osm, suelos)
    if nombre == cercanias.CELDA:
        hitos.mete_obra(osm, "cercanias", cercanias.obra())      # su sitio sale de OpenStreetMap
    osm.guarda("_osm")
    ruta = p.guarda()
    return {"celda": nombre, "mallas": len(p.mallas), "copias": sum(x["copias"] for x in p.instancias + osm.instancias), "triangulos": sum(m["triangulos"] for m in p.mallas), "mb": round(ruta.stat().st_size / 1e6, 1), "s": round(time.monotonic() - t0, 1)}


def main() -> int:
    t0 = time.monotonic()
    nombres = sys.argv[1:] or c.celdas()["celda"].tolist()
    if len(nombres) == 1:
        r = [celda(nombres[0])]
    else:
        with cf.ProcessPoolExecutor(min(int(os.environ.get("HILOS", 8)), len(nombres))) as grupo:
            r = list(grupo.map(celda, nombres))
    c.guarda_resultado("paquetes" if not sys.argv[1:] else "paquetes_parcial", {"celdas": len(r), "mallas": sum(x["mallas"] for x in r), "triangulos": sum(x["triangulos"] for x in r), "mb": round(sum(x["mb"] for x in r)), "detalle": r})
    for x in r[:6]:
        print(x)
    print(f"{len(r)} celdas, {sum(x['triangulos'] for x in r)} triangulos, {sum(x['mb'] for x in r):.0f} MB   {time.monotonic() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
