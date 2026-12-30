"""Mete en Unreal el mapa, el rotulo de la portada y los sonidos, en Content/LatinaSur/Generado.

Uso (editor abierto):  python Herramientas/unreal/interfaz.py [imagenes] [sonidos]      (sin nada, todo)
Antes, Herramientas/mapa/mapa_juego.py y Herramientas/audio/sonidos.py.
"""
from __future__ import annotations

import sys
import time

from unreal_mcp import espera_editor

COMUN = r'''
import glob
import os
import unreal
CASA = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()) + "Datos/procesados/"
R = "/Game/LatinaSur/Generado"
lib, tools = unreal.EditorAssetLibrary, unreal.AssetToolsHelpers.get_asset_tools()


def importa(lista, destino, prefijo=""):
    tareas = []
    for f in lista:
        t = unreal.AssetImportTask()
        for k, v in dict(filename=f, destination_path=destino, destination_name=prefijo + os.path.basename(f)[:-4], automated=True, replace_existing=True, save=False).items():
            t.set_editor_property(k, v)
        tareas.append(t)
    tools.import_asset_tasks(tareas)
    return [lib.load_asset(destino + "/" + prefijo + os.path.basename(f)[:-4]) for f in lista]
'''

IMAGENES = COMUN + r'''
hechas = []
for t in importa(sorted(glob.glob(CASA + "interfaz/*.png")), R + "/Interfaz"):
    mapa = t.get_name() == "T_Mapa"
    for k, v in dict(compression_settings=unreal.TextureCompressionSettings.TC_BC7, srgb=True, never_stream=True, lod_group=unreal.TextureGroup.TEXTUREGROUP_WORLD if mapa else unreal.TextureGroup.TEXTUREGROUP_UI,
                     mip_gen_settings=unreal.TextureMipGenSettings.TMGS_SIMPLE_AVERAGE if mapa else unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS, address_x=unreal.TextureAddress.TA_CLAMP, address_y=unreal.TextureAddress.TA_CLAMP).items():
        t.set_editor_property(k, v)
    lib.save_loaded_asset(t, False)
    hechas.append("%s %dx%d" % (t.get_name(), t.blueprint_get_size_x(), t.blueprint_get_size_y()))
"\n".join(hechas)
'''

SONIDOS = COMUN + r'''
bucles = set(open(CASA + "sonido/bucles.txt", encoding="utf-8").read().split())
ficheros = sorted(glob.glob(CASA + "sonido/*.wav"))
mal, dura = [], 0
for f, s in zip(ficheros, importa(ficheros, R + "/Sonido", "S_")):
    nombre = os.path.basename(f)[:-4]
    if not s:
        mal.append(nombre)
        continue
    s.set_editor_property("looping", nombre in bucles)
    s.set_editor_property("virtualization_mode", unreal.VirtualizationMode.PLAY_WHEN_SILENT if nombre in bucles else unreal.VirtualizationMode.DISABLED)
    s.set_sound_asset_compression_type(unreal.SoundAssetCompressionType.BINK_AUDIO)
    dura += s.get_editor_property("duration")
    lib.save_loaded_asset(s, False)
"%d sonidos, %d en bucle, %.0f s en total%s" % (len(ficheros) - len(mal), len(bucles), dura, "; FALTAN " + ", ".join(mal) if mal else "")
'''

PASOS = {"imagenes": IMAGENES, "sonidos": SONIDOS}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    u = espera_editor(120)
    for p in sys.argv[1:] or list(PASOS):
        t = time.monotonic()
        print(f"== {p}")
        print(u.python(PASOS[p], 600), f"  {time.monotonic() - t:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
