"""Los datos de la version web (Web/juego/datos), los que escribe Herramientas/web/exporta.py."""
from __future__ import annotations

import gzip
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "Web" / "juego" / "datos"
sys.path.insert(0, str(RAIZ / "Herramientas" / "web"))
pytestmark = pytest.mark.skipif(not (DATOS / "celdas.json").exists(), reason="sin exportar: Herramientas/web/exporta.py")
LAMINA = re.compile(r"tren_(lunas|faros|colas)|rel_ropa|letrero_")              # sin volumen: cristales, tela y letras
HITOS = ("O02_S03", "O01_S03", "E00_S00", "E01_S00", "O03_S03", "E00_S05")          # biblioteca, mercado, centro comercial, estacion, colegio y pumptrack


def abre(f: Path) -> tuple[dict, dict]:
    from exporta import TIPOS
    tipo = {v: k for k, v in TIPOS.items()}
    z = gzip.decompress(f.read_bytes())
    n = struct.unpack("<I", z[:4])[0]
    j = json.loads(z[4:4 + n])
    return j["meta"], {k: np.frombuffer(z, tipo[t], c, 4 + n + i) for k, (i, t, c) in j["a"].items()}


@pytest.fixture(scope="module")
def modelos():
    return abre(DATOS / "modelos.bin")


@pytest.fixture(scope="module")
def celdas():
    return json.loads((DATOS / "celdas.json").read_text(encoding="utf-8"))


def test_los_modelos_miran_hacia_fuera(modelos):
    """La web pinta la cara de delante: con las caras del reves, el sol da por el lado contrario y los muros no se ven."""
    meta, a = modelos
    p, no, idx, mal = a["p"].reshape(-1, 4)[:, :3].astype(float), a["n"].reshape(-1, 4)[:, :3].astype(float), a["i"].astype(np.int64), []
    for k, x in meta["modelos"].items():
        v, nv, i, ni = x["lod"][0]
        q, t = p[v:v + nv] - p[v:v + nv].mean(0), idx[i:i + ni].reshape(-1, 3)
        r, s, w = (q[t[:, n]] for n in range(3))
        cara = np.cross(s - r, w - r)
        area = np.linalg.norm(cara, axis=1)                         # por superficie: el redondeo a 5 mm tuerce triangulos diminutos que no se ven
        vuelta = area[np.einsum("ij,ij->i", cara, no[v:v + nv][t].sum(1)) < 0].sum() / area.sum()
        if vuelta > .06 or (np.einsum("ij,ij->i", r, np.cross(s, w)).sum() <= 0 and not LAMINA.match(k)):
            mal.append((k, round(float(vuelta), 3)))
    assert not mal


@pytest.mark.parametrize("celda", HITOS)
def test_las_paredes_miran_hacia_fuera(celda):
    for f in (f"{celda}.a.bin", f"{celda}.b.bin", f"{celda}_osm.bin"):
        if not (DATOS / "celdas" / f).exists():
            continue
        _, a = abre(DATOS / "celdas" / f)
        for g in "csmk":
            if g + "p" not in a:
                continue
            v, i, n = a[g + "p"].reshape(-1, 4)[:, :3].astype(float), a[g + "i"].astype(np.int64).reshape(-1, 3), a[g + "n"].reshape(-1, 4)[:, :3].astype(float)
            s = np.einsum("ij,ij->i", np.cross(v[i[:, 1]] - v[i[:, 0]], v[i[:, 2]] - v[i[:, 0]]), n[i].sum(1))
            assert (s < 0).sum() <= .02 * len(s), f"{f} {g}: {(s < 0).sum()} de {len(s)} caras del reves"


def test_estan_todas_las_celdas(celdas):
    assert len(celdas) == 206
    for c in celdas:
        for parte, f in (("a", f"{c['n']}.a.bin"), ("b", f"{c['n']}.b.bin"), ("c", f"{c['n']}_osm.bin")):
            assert parte not in c["t"] or (DATOS / "celdas" / f).stat().st_size == c["t"][parte], f


def test_todo_modelo_que_se_coloca_existe(modelos, celdas):
    hay, faltan = set(modelos[0]["modelos"]), set()
    for c in celdas:
        for f in (f"{c['n']}.b.bin", f"{c['n']}_osm.bin"):
            if (DATOS / "celdas" / f).exists():
                faltan |= {g[0] for g in abre(DATOS / "celdas" / f)[0].get("grupos", [])} - hay
    assert not faltan


def test_cada_coche_lleva_sus_luces(modelos):
    hay = set(modelos[0]["modelos"])
    for k in ("utilitario", "berlina", "furgoneta", "todocamino", "taxi", "patrulla"):
        assert {f"coche_{k}", f"coche_{k}_caja", f"coche_{k}_rueda", f"coche_{k}_faros", f"coche_{k}_pilotos"} <= hay, k
