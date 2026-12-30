"""Fotografia el mapa abierto en Unreal desde coordenadas reales (EPSG:25830) y deja los PNG en Saved/Capturas.

Uso (editor abierto, entorno conda "latinasur"):
  python fotos.py <carpeta> nombre,E,N,H,miraE,miraN,miraH[,angulo] [...]      con perspectiva; H es la altitud en metros
  python fotos.py <carpeta> nombre,E,N,ancho_m [...]                           cenital, con el norte arriba y sin perspectiva
Opciones: --color (sin luces ni sombras), --ancho 1600, --alto 900, --fotogramas 24
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from mapa import MAPA, TOOLSET, abre, carga
from unreal_mcp import ErrorMCP, UnrealMCP, espera_editor

E0, N0, H0 = 435000.0, 4471000.0, 600.0          # los mismos que LatinaSurAjustes en Config/DefaultGame.ini; lo comprueba test_mapa.py


def punto(e: float, n: float, h: float) -> dict:
    return {"x": (e - E0) * 100, "y": -(n - N0) * 100, "z": (h - H0) * 100}


def perspectiva(nombre: str, e: float, n: float, h: float, me: float, mn: float, mh: float, angulo: float = 75) -> dict:
    dx, dy, dz = me - e, -(mn - n), mh - h
    return {"nombre": nombre, "posicion": punto(e, n, h), "angulo": angulo, "anchoOrto": 0,
            "giro": {"pitch": math.degrees(math.atan2(dz, math.hypot(dx, dy))), "yaw": math.degrees(math.atan2(dy, dx)), "roll": 0}}


def cenital(nombre: str, e: float, n: float, ancho: float, h: float = 900) -> dict:
    """Desde arriba, con el norte arriba de la imagen: en el juego el norte es -Y."""
    return {"nombre": nombre, "posicion": punto(e, n, h), "angulo": 75, "anchoOrto": ancho * 100, "giro": {"pitch": -90, "yaw": -90, "roll": 0}}


def fotografia(ue: UnrealMCP, carpeta: str, encuadres: list[dict], ancho: int = 1600, alto: int = 900, fotogramas: int = 24, color: bool = False) -> list[Path]:
    r = ue.llama(TOOLSET, "Fotografia", {"Carpeta": carpeta, "Encuadres": encuadres, "Ancho": ancho, "Alto": alto, "Fotogramas": fotogramas, "bSoloColor": color}, espera=900)
    return [Path(p) for p in r["returnValue"]]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("carpeta")
    p.add_argument("vistas", nargs="+")
    p.add_argument("--color", action="store_true")
    p.add_argument("--ancho", type=int, default=1600)
    p.add_argument("--alto", type=int, default=900)
    p.add_argument("--fotogramas", type=int, default=24)
    a = p.parse_args()
    encuadres = []
    for v in a.vistas:
        nombre, *n = v.split(",")
        n = [float(x) for x in n]
        encuadres.append(cenital(nombre, *n) if len(n) <= 4 else perspectiva(nombre, *n))
    try:
        ue = espera_editor(espera=300, conexion=90)
        abre(ue, MAPA)
        carga(ue)
        for r in fotografia(ue, a.carpeta, encuadres, a.ancho, a.alto, a.fotogramas, a.color):
            print(r)
    except ErrorMCP as e:
        print(f"[FALLO] {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
