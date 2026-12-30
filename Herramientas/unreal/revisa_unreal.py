"""Comprueba que Unreal sabe cargar cada fichero del proyecto y el mapa entero. No guarda nada. Va con Herramientas/revisa_archivos.py.

Uso (editor abierto):  python revisa_unreal.py
Codigo de salida 0 si todo carga.
"""
from __future__ import annotations

import sys
import time

from mapa import MAPA, VACIO, abre
from unreal_mcp import espera_editor

LISTA = r'''
import unreal
r = unreal.AssetRegistryHelpers.get_asset_registry()
r.search_all_assets(True)
f = [str(a.package_name) for a in r.get_assets_by_path("/Game", recursive=True, include_only_on_disk_assets=True)]
"\n".join(sorted({x for x in f if not x.startswith(("/Game/__ExternalActors__", "/Game/__ExternalObjects__"))}))
'''
CARGA = r'''
import unreal
malos = []
for x in """%s""".split():
    p = unreal.load_package(x)
    if not p or not unreal.EditorAssetLibrary.does_asset_exist(x):
        malos.append(x)
unreal.SystemLibrary.collect_garbage()
"\n".join(malos)
'''
ACTORES = r'''
import unreal
d = unreal.WorldPartitionBlueprintLibrary.get_actor_descs()
d = d[1] if isinstance(d, tuple) else d
str(len(d))
'''


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ue = espera_editor(espera=300, conexion=90)
    abre(ue, VACIO)
    t0 = time.monotonic()
    lista = ue.python(LISTA).split()
    malos = []
    for k in range(0, len(lista), 250):
        malos += ue.python(CARGA % "\n".join(lista[k:k + 250])).split()
    print(f"{len(lista)} paquetes, {len(malos)} no cargan   {time.monotonic() - t0:.0f} s", flush=True)
    for x in malos[:40]:
        print("  ROTO ", x)
    abre(ue, MAPA)
    n = int(ue.python(ACTORES))
    print(f"mapa entero abierto: {n} actores   {time.monotonic() - t0:.0f} s")
    abre(ue, VACIO)
    return 1 if malos or not n else 0


if __name__ == "__main__":
    raise SystemExit(main())
