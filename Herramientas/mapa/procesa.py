"""Rehace todos los datos procesados y el informe a partir de lo descargado. Unos ocho minutos; hasta el informe de datos, dos.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/procesa.py [paso ...]

Cada paso espera a los que necesita y los que no dependen entre si van a la vez. Con nombres, solo hace esos.
Los de la fase 1 llegan hasta "informe". Los demas preparan la geometria del juego y acaban en los paquetes de Datos/procesados/celdas,
que Herramientas/unreal/mapa.py mete en Unreal.
Si un paso falla, no se lanzan los que dependen de el y el programa termina con error.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NECESITA = {
    "recorta": (), "catastro": (), "osm": (),
    "rasters": ("recorta",),
    "calles": ("recorta", "osm"),
    "edificios": ("recorta", "catastro", "rasters"),
    "huecos": ("recorta", "rasters"),
    "hitos": ("calles", "edificios"),
    "mapa_ambito": ("edificios",),
    "informe": ("calles", "edificios", "huecos", "hitos", "mapa_ambito"),
    # geometria del juego
    "texturas": (),
    "terreno": ("recorta", "rasters", "informe"),            # detras del informe para no juntar los pasos que mas memoria piden
    "clases_suelo": ("terreno",),
    "malla_edificios": ("edificios", "clases_suelo"),
    "cerramientos": ("clases_suelo",),
    "viario": ("clases_suelo", "calles", "osm"),
    "modelos": ("terreno",),
    "copias": ("viario",),
    "ruta": ("viario",),
    "peatones": ("copias",),
    "bicis": ("peatones",),
    "metro": ("clases_suelo",),
    "cercanias": ("osm",),
    "trafico": ("copias",),
    "mapa_juego": ("trafico",),
    "callejero_juego": ("calles", "clases_suelo"),
    "lugares": ("bicis", "callejero_juego", "cercanias", "metro", "peatones", "trafico"),
    "relieve": ("malla_edificios",),
    "hitos_3d": ("malla_edificios", "cerramientos", "modelos"),
    "paquetes": ("cerramientos", "copias", "ruta", "relieve", "hitos_3d"),
    "horizonte": ("paquetes",),                             # el ultimo: lee el Catastro de siete municipios y pide memoria
}


def main() -> int:
    pasos = sys.argv[1:] or list(NECESITA)
    if set(pasos) - set(NECESITA):
        raise SystemExit(f"Pasos: {', '.join(NECESITA)}")
    listo = {p: threading.Event() for p in pasos}
    fallo: dict[str, str] = {}
    inicio = time.monotonic()

    def lanza(paso: str) -> None:
        previos = [p for p in NECESITA[paso] if p in listo]
        for p in previos:
            listo[p].wait()
        try:
            if any(p in fallo for p in previos):
                fallo[paso] = "no se ha lanzado: falta " + ", ".join(p for p in previos if p in fallo)
                return
            t = time.monotonic()
            r = subprocess.run([sys.executable, "-I", str(AQUI / f"{paso}.py")], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode:
                fallo[paso] = "\n".join((r.stderr or r.stdout).strip().splitlines()[-12:])
            print(f"{'FALLA' if r.returncode else 'bien':5} {paso:15} {time.monotonic() - t:5.0f} s", flush=True)
        finally:
            listo[paso].set()

    hilos = [threading.Thread(target=lanza, args=(p,)) for p in pasos]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    for paso, texto in fallo.items():
        print(f"\n--- {paso}\n{texto}")
    print(f"{len(pasos) - len(fallo)} de {len(pasos)} pasos bien, {time.monotonic() - inicio:.0f} s")
    return 1 if fallo else 0


if __name__ == "__main__":
    raise SystemExit(main())
