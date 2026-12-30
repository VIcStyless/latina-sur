"""Comprueba que ningun archivo del proyecto este roto: los abre todos y los lee enteros. No cambia nada.

Uso (con conda, entorno "latinasur"):  python -I revisa_archivos.py [originales] [unreal] [datos] [codigo] [git]      (sin nada, todo; 2-3 min)

  originales   las descargas de Datos/brutos contra el SHA-256 del manifiesto
  unreal       cada .uasset y .umap: marca del principio y del final, y la huella con la que lo escribio el importador
  datos        mapas, tablas, imagenes, sonidos, videos, letras y paquetes de celdas, leidos hasta el final; y la partida guardada
  codigo       Python, JSON, YAML y proyecto, analizados
  git          git fsck y git lfs fsck

Lo que falta por mirar, que Unreal sepa cargar cada fichero, lo hace Herramientas/unreal/revisa_unreal.py.
Codigo de salida 0 si no hay nada roto.
"""
from __future__ import annotations

import ast
import concurrent.futures as cf
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import wave
import zipfile
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MARCA = bytes.fromhex("c1832a9e")            # la de los paquetes de Unreal: abre el fichero y tambien lo cierra
GIT = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"


def _raster(p: Path) -> None:
    import rasterio
    with rasterio.open(p) as r:
        assert r.width and r.height and r.count
        if p.suffix != ".vrt":               # los .vrt solo apuntan a los originales, que se leen aparte
            for _, v in r.block_windows(1):
                r.read(window=v)


def _geopackage(p: Path) -> None:
    b = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        r = [x[0] for x in b.execute("pragma integrity_check")]
        assert r == ["ok"], "; ".join(map(str, r[:3]))
        for (capa,) in b.execute("select table_name from gpkg_contents").fetchall():
            b.execute(f'select count(*) from "{capa}"').fetchone()
    finally:
        b.close()


def _imagen(p: Path) -> None:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(p) as im:
        im.load()


def _sonido(p: Path) -> None:
    with wave.open(str(p)) as w:
        n = w.getnframes()
        assert n and len(w.readframes(n)) == n * w.getnchannels() * w.getsampwidth(), "le faltan muestras"


def _video(p: Path) -> None:
    f = shutil.which("ffmpeg") or next(iter(sorted(Path(os.environ["LOCALAPPDATA"], "Microsoft/WinGet/Packages").glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"))), None)
    assert f, "no encuentro ffmpeg"
    r = subprocess.run([str(f), "-v", "error", "-i", str(p), "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr.strip(), r.stderr.strip()[:200]


def _numpy(p: Path) -> None:
    import numpy as np
    with np.load(p, allow_pickle=False) as z:
        for k in z.files:
            z[k]


def _celda(p: Path) -> None:
    b = p.read_bytes()
    assert b[:4] == b"LSC1", "no es un paquete de celda"
    n = int.from_bytes(b[4:8], "little")
    d = json.loads(b[8:8 + n])
    i0 = -(-(8 + n) // 16) * 16
    for m in d["mallas"]:
        fin = m["inicio"] + m["vertices"] * (24 + 8 * m["uvs"] + 4) + m["triangulos"] * 13
        assert i0 + fin <= len(b), f"a {m['nombre']} le falta un trozo"
    for g in d.get("instancias", []):
        assert i0 + g["inicio"] + g["copias"] * 40 <= len(b), f"a las copias de {g['modelo']} les falta un trozo"


def _tabla(p: Path) -> None:
    import pandas as pd
    if p.suffix == ".pkl":                   # solo los que escriben los scripts, en Datos/procesados
        assert len(pd.read_pickle(p))
    else:
        t = p.read_text(encoding="utf-8")
        assert t.strip() and "\0" not in t, "vacio o con ceros"


def _letra(p: Path) -> None:
    from PIL import ImageFont
    assert ImageFont.truetype(str(p), 20).getlength("Las Águilas") > 0


def _zip(p: Path) -> None:
    with zipfile.ZipFile(p) as z:
        malo = z.testzip()
        assert malo is None, f"roto por dentro: {malo}"


def _partida(p: Path) -> None:
    b = p.read_bytes()
    assert b[:4] == b"GVAS" and len(b) > 200, "no parece una partida"


def _blender(p: Path) -> None:
    with open(p, "rb") as f:
        assert f.read(7) in (b"BLENDER",) or f.seek(0) == 0 and f.read(4) == bytes.fromhex("28b52ffd"), "no es un fichero de Blender"


def _texto(p: Path) -> None:
    t = p.read_text(encoding="utf-8")
    assert "\0" not in t, "tiene ceros por medio"
    if p.suffix == ".py":
        ast.parse(t)
    elif p.suffix in (".json", ".uproject", ".uplugin"):
        json.loads(t)
    elif p.suffix in (".yml", ".yaml"):
        import yaml
        yaml.safe_load(t)


COMO = {".tif": _raster, ".vrt": _raster, ".gpkg": _geopackage, ".png": _imagen, ".jpg": _imagen, ".jpeg": _imagen, ".wav": _sonido, ".mp4": _video, ".npz": _numpy, ".lsc": _celda, ".csv": _tabla,
        ".pkl": _tabla, ".ttf": _letra, ".otf": _letra, ".zip": _zip, ".sav": _partida, ".blend": _blender}


def mira(p: Path) -> tuple[str, str]:
    """(familia, fallo) de un fichero; fallo vacio si esta bien."""
    try:
        if p.suffix in (".uasset", ".umap"):
            with open(p, "rb") as f:
                a = f.read(4)
                f.seek(-4, 2)
                assert a == MARCA and f.read(4) == MARCA, "cortado o ilegible"
        elif p.suffix in COMO:
            COMO[p.suffix](p)
        else:
            _texto(p)
        return p.suffix, ""
    except Exception as e:                   # cualquier cosa que impida leerlo cuenta como roto
        return p.suffix, f"{p.relative_to(RAIZ)}: {type(e).__name__} {str(e)[:200]}"


def _huella(x: tuple[Path, str]) -> str:
    p, md5 = x
    if not p.is_file():
        return f"falta {p.relative_to(RAIZ)}"
    return "" if hashlib.md5(p.read_bytes()).hexdigest() == md5 else f"no es como se escribio: {p.relative_to(RAIZ)}"


def ficheros(que: str) -> list[Path]:
    d = RAIZ / "Datos"
    if que == "unreal":
        return [p for p in (RAIZ / "Content").rglob("*") if p.suffix in (".uasset", ".umap")]
    if que == "datos":
        r = [p for c in (d / "procesados", RAIZ / "Referencias", RAIZ / "Content", RAIZ / "Informes", RAIZ / "Saved" / "SaveGames", RAIZ / "Saved" / "Trailer") if c.is_dir() for p in c.rglob("*") if p.suffix in COMO]
        return r
    r = [d / "hitos.json", d / "manifiesto.json", *RAIZ.glob("*.uproject"), *RAIZ.glob("*.md"), *(RAIZ / "Config").glob("*.ini")]
    for c in ("Herramientas", "Source"):
        r += [p for p in (RAIZ / c).rglob("*") if p.suffix in (".py", ".yml", ".json", ".txt", ".h", ".cpp", ".cs") and "__pycache__" not in p.parts]
    return r


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    partes = args or ["originales", "unreal", "datos", "codigo", "git"]
    rotos: list[str] = []
    for que in partes:
        t0, antes = time.monotonic(), len(rotos)
        if que == "originales":
            r = subprocess.run([sys.executable, "-I", str(RAIZ / "Herramientas/mapa/descarga.py"), "--verifica"], capture_output=True, text=True, encoding="utf-8")
            ultimo = (r.stdout.strip().splitlines() or ["sin respuesta"])[-1]
            if r.returncode:
                rotos.append(f"descargas: {r.stdout[-600:]}{r.stderr[-300:]}")
            print(f"originales: {ultimo}", end="")
        elif que == "git":
            for orden in (["fsck", "--full", "--no-dangling"], ["lfs", "fsck"]):
                r = subprocess.run([GIT, "-C", str(RAIZ), *orden], capture_output=True, text=True, encoding="utf-8")
                if r.returncode or "missing" in r.stdout + r.stderr or "corrupt" in (r.stdout + r.stderr).replace("no corrupt", ""):
                    rotos.append(f"git {' '.join(orden)}: {(r.stdout + r.stderr)[-400:]}")
            print("git: historial y ficheros grandes", end="")
        else:
            lista = ficheros(que)
            with cf.ProcessPoolExecutor(6) as grupo:
                r = list(grupo.map(mira, lista, chunksize=max(1, len(lista) // 400)))
            rotos += [f for _, f in r if f]
            print(f"{que}: {len(r)} ficheros (" + ", ".join(f"{n} {s}" for s, n in Counter(s for s, _ in r).most_common(12)) + ")", end="")
            if que == "unreal":              # y contra lo que apunto el importador al escribirlos
                contenido = RAIZ / "Content"
                pares = [(contenido / f, h) for t in (RAIZ / "Datos/procesados/importado").glob("*.txt") for h, f in (x.split(" ", 1) for x in t.read_text(encoding="utf-8").splitlines() if x)]
                with cf.ThreadPoolExecutor(6) as grupo:
                    rotos += [f for f in grupo.map(_huella, pares) if f]
                print(f"; {len(pares)} con su huella", end="")
        n = len(rotos) - antes
        print(f": {'todo bien' if not n else f'{n} ROTOS'}   {time.monotonic() - t0:.0f} s", flush=True)
    for f in rotos[:60]:
        print("  ROTO ", f)
    print("RESULTADO:", "ningun archivo roto" if not rotos else f"{len(rotos)} con problemas")
    return 1 if rotos else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
