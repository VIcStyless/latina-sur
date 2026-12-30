"""Descarga los datos del mapa que describe fuentes.yml y lleva la cuenta en Datos/manifiesto.json.

Uso (entorno conda "latinasur"):
  python -I descarga.py [id ...]              baja lo que falte; lo que ya esta no se toca
  python -I descarga.py --verifica            recalcula los SHA-256 y los compara con el manifiesto
  python -I descarga.py --novedades           dice que ha cambiado en origen, sin bajar nada
  python -I descarga.py --actualiza [id ...]  vuelve a bajar lo que haya cambiado en origen

Repetirlo no cambia nada: solo --actualiza sustituye un fichero que ya estaba.
Codigo de salida 0 si todo esta en su sitio.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import sys
import threading
import time
import zipfile
import zlib
from pathlib import Path

import requests
import yaml

AQUI = Path(__file__).resolve().parent
PROYECTO = AQUI.parents[1]
BRUTOS = PROYECTO / "Datos" / "brutos"
MANIFIESTO = PROYECTO / "Datos" / "manifiesto.json"
CKAN = "https://datos.madrid.es/api/3/action/package_show?id="
AGENTE = {"User-Agent": "open-data-client/1.0"}
CONEXIONES = 4
PAUSA_PORTAL = 1.5      # segundos entre peticiones a datos.madrid.es, que responde 403 si se le pide deprisa
TROZO = 1 << 20
MARCADOR_VACIO = 6585   # algunos ZIP de servpub son marcadores de este tamano; cuando el nombre no existe manda una pagina web

_cerrojo = threading.Lock()


def lee_fuentes() -> tuple[list[dict], dict]:
    conf = yaml.safe_load((AQUI / "fuentes.yml").read_text(encoding="utf-8"))
    lista = []
    for f in conf["fuentes"]:
        for hoja in conf["hojas"] if f.get("por_hoja") else [""]:
            g = dict(f)
            if "url" in g:
                g["url"] = g["url"].format(servpub=conf["servpub"], barrios3d=conf["barrios3d"], hoja=hoja)
            g["destino"] = g["destino"].format(hoja=hoja)
            lista.append(g)
    for t in conf["texturas"]:
        for mapa in ("diff", "nor_dx", "rough", "ao", "disp"):
            lista.append({"id": f"ph-{t}-{mapa}", "licencia": "polyhaven", "url": conf["polyhaven"].format(textura=t, mapa=mapa), "destino": f"polyhaven/{t}/{mapa}.jpg"})
    destinos = [g["destino"] for g in lista]
    if len(set(destinos)) != len(destinos):
        raise SystemExit("fuentes.yml tiene dos entradas con el mismo destino")
    return lista, conf["licencias"]


def lee_manifiesto() -> dict:
    return json.loads(MANIFIESTO.read_text(encoding="utf-8")) if MANIFIESTO.exists() else {}


def guarda_manifiesto(m: dict) -> None:
    MANIFIESTO.write_text(json.dumps(dict(sorted(m.items())), ensure_ascii=False, indent=1) + "\n",
                          encoding="utf-8", newline="\n")


def direccion(f: dict) -> str:
    if "url" in f:
        return f["url"]
    time.sleep(PAUSA_PORTAL)
    r = requests.get(CKAN + f["ckan"], headers=AGENTE, timeout=40)
    r.raise_for_status()
    urls = [x["url"] for x in r.json()["result"]["resources"] if x["name"] == f["recurso"]]
    if len(urls) != 1:
        raise RuntimeError(f"{f['ckan']}: {len(urls)} recursos con el nombre {f['recurso']}")
    return urls[0]


def cabecera(url: str) -> dict:
    r = requests.head(url, headers=AGENTE, timeout=40, allow_redirects=True)
    r.raise_for_status()
    return {"bytes": int(r.headers.get("Content-Length") or 0), "modificado": r.headers.get("Last-Modified", "")}


def sha256(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest().upper()


def zip_danado(ruta: Path) -> str:
    """Descomprime entero y compara el CRC de cada fichero. Devuelve que falla, o nada si esta bien."""
    try:
        with zipfile.ZipFile(ruta) as z:
            return z.testzip() or ""
    except (zipfile.BadZipFile, zlib.error, EOFError) as e:
        return f"{type(e).__name__}: {e}"


def baja(f: dict) -> dict:
    """Baja un fichero con reanudacion y comprueba tamano, formato y CRC antes de darlo por bueno."""
    destino = BRUTOS / f["destino"]
    parcial = destino.with_name(destino.name + ".parcial")
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial.unlink(missing_ok=True)
    url, modificado = direccion(f), ""
    if "ckan" in f:
        time.sleep(PAUSA_PORTAL)
    for intento in range(4):
        tengo = parcial.stat().st_size if parcial.exists() and modificado else 0
        try:
            # If-Range: si el fichero cambia a mitad, el servidor lo manda entero otra vez
            cab = dict(AGENTE) | ({"Range": f"bytes={tengo}-", "If-Range": modificado} if tengo else {})
            with requests.get(url, headers=cab, stream=True, timeout=(20, 90)) as r:
                r.raise_for_status()
                sigue = r.status_code == 206
                largo = r.headers.get("Content-Length")
                total = int(largo) + (tengo if sigue else 0) if largo and "gzip" not in r.headers.get("Content-Encoding", "") else 0
                modificado = r.headers.get("Last-Modified", "")
                with parcial.open("ab" if sigue else "wb") as salida:
                    for trozo in r.iter_content(TROZO):
                        salida.write(trozo)
            if total and parcial.stat().st_size != total:
                raise OSError(f"{parcial.stat().st_size} bytes de {total}")
            fallo = zip_danado(parcial) if destino.suffix.lower() == ".zip" and parcial.stat().st_size != MARCADOR_VACIO else ""
            if fallo:                                # el 24-12-2026 llego una hoja con el tamano justo y el contenido roto
                parcial.unlink()
                raise OSError(f"ZIP danado: {fallo}")
            break
        except (requests.RequestException, OSError) as e:
            rechazo = getattr(e, "response", None) is not None and 400 <= e.response.status_code < 500
            if intento == 3 or rechazo:          # si el servidor dice que no, no se insiste
                raise
            time.sleep(3 * (intento + 1))
    tam = parcial.stat().st_size
    if tam == MARCADOR_VACIO or tam == 0:
        raise RuntimeError("el servidor ha devuelto un marcador vacio, no el fichero")
    with parcial.open("rb") as p:
        if destino.suffix.lower() != ".zip" and p.read(200).lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise RuntimeError("el servidor ha devuelto una pagina web, no el fichero")
    parcial.replace(destino)
    return {"id": f["id"], "url": url, "bytes": tam, "sha256": sha256(destino), "modificado_en_origen": modificado,
            "descargado": dt.date.today().isoformat(), "licencia": f["licencia"]}


def en_paralelo(tarea, lista: list[dict], conexiones: int):
    """Varias a la vez, menos las de datos.madrid.es, que van de una en una."""
    with cf.ThreadPoolExecutor(conexiones) as grupo, cf.ThreadPoolExecutor(1) as portal:
        futuros = {(portal if "ckan" in f else grupo).submit(tarea, f): f for f in lista}
        for futuro in cf.as_completed(futuros):
            yield futuros[futuro], futuro


def descarga(lista: list[dict], m: dict) -> int:
    fallos, inicio, bytes_total = 0, time.monotonic(), 0
    print(f"{len(lista)} ficheros por bajar", flush=True)
    for f, futuro in en_paralelo(baja, lista, CONEXIONES):
        try:
            ficha = futuro.result()
        except Exception as e:                       # un fallo no detiene al resto; sale en el recuento final
            fallos += 1
            print(f"FALLO  {f['destino']}: {type(e).__name__}: {e}", flush=True)
            continue
        with _cerrojo:
            m[f["destino"]] = ficha
            guarda_manifiesto(m)
        bytes_total += ficha["bytes"]
        print(f"bajado {ficha['bytes'] / 1e6:9.1f} MB  {f['destino']}", flush=True)
    s = time.monotonic() - inicio
    print(f"{bytes_total / 1e9:.2f} GB en {s:.0f} s, {fallos} fallos")
    return fallos


def verifica(lista: list[dict], m: dict) -> int:
    def comprueba(f: dict) -> str:
        ruta, ficha = BRUTOS / f["destino"], m.get(f["destino"])
        if not ruta.exists():
            return "FALTA"
        if not ficha:
            return "SIN REGISTRAR"
        return "bien" if ruta.stat().st_size == ficha["bytes"] and sha256(ruta) == ficha["sha256"] else "DISTINTO"
    mal = 0
    for f, futuro in en_paralelo(comprueba, lista, 6):
        if futuro.result() != "bien":
            mal += 1
            print(f"{futuro.result():14} {f['destino']}")
    print(f"{len(lista) - mal} de {len(lista)} ficheros coinciden con el manifiesto")
    return mal


def novedades(lista: list[dict], m: dict) -> list[dict]:
    def mira(f: dict) -> bool:
        ficha = m.get(f["destino"])
        if not ficha:
            return True
        url = direccion(f)
        ahora = cabecera(url)
        return url != ficha["url"] or (bool(ahora["bytes"]) and ahora["bytes"] != ficha["bytes"]) \
            or ahora["modificado"] != ficha["modificado_en_origen"]
    nuevas = []
    for f, futuro in en_paralelo(mira, lista, CONEXIONES):
        try:
            if futuro.result():
                nuevas.append(f)
                print(f"ha cambiado en origen: {f['destino']}")
        except Exception as e:
            print(f"SIN RESPUESTA {f['destino']}: {e}")
    print(f"{len(nuevas)} de {len(lista)} con cambios")
    return nuevas


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ids", nargs="*")
    modo = p.add_mutually_exclusive_group()
    for m_ in ("verifica", "novedades", "actualiza"):
        modo.add_argument(f"--{m_}", action="store_true")
    a = p.parse_args()

    lista, _ = lee_fuentes()
    if a.ids:
        desconocidos = set(a.ids) - {f["id"] for f in lista}
        if desconocidos:
            raise SystemExit(f"No estan en fuentes.yml: {', '.join(sorted(desconocidos))}")
        lista = [f for f in lista if f["id"] in a.ids]
    m = lee_manifiesto()

    if a.verifica:
        if not a.ids:            # tambien lo que bajan otros scripts, como las ortofotos
            lista += [{"destino": d} for d in m if d not in {f["destino"] for f in lista}]
        return 1 if verifica(lista, m) else 0
    if a.novedades:
        novedades(lista, m)
        return 0
    if a.actualiza:
        lista = novedades(lista, m)
    else:
        lista = [f for f in lista if not (BRUTOS / f["destino"]).exists() or f["destino"] not in m]
    lista.sort(key=lambda f: bool(f.get("por_hoja")))   # las hojas, que son lo mas pesado, al final
    return 1 if descarga(lista, m) else 0


if __name__ == "__main__":
    raise SystemExit(main())
