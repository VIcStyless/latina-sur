"""Comprueba que rehacer una celda no toca lo puesto a mano.

Uso (editor abierto, entorno conda "latinasur"):  python prueba_manual.py [celda]

Pone un actor a mano en el mapa y un material en Manual, rehace la celda, vuelve a abrir el mapa y mira que los dos sigan igual y que
la celda no haya quedado incrustada dos veces. Al final quita lo que ha puesto. Codigo de salida 0 solo si todo cuadra.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from mapa import MAPA, NIVEL, VACIO, abre, carga, coloca, importa
from unreal_mcp import UnrealMCP, espera_editor

CONTENIDO = Path(__file__).resolve().parents[2] / "Content"
RUTA = "/Game/LatinaSur/Manual/Pruebas/M_PruebaManual"
FICHERO = CONTENIDO / "LatinaSur" / "Manual" / "Pruebas" / "M_PruebaManual.uasset"
PREPARA = f'''
import unreal
s = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
a = s.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(-38000, 63000, 7321), unreal.Rotator(3, 11, 47))
a.set_actor_label("PruebaManual")
a.set_actor_scale3d(unreal.Vector(1.5, 2, 2.5))
a.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
unreal.EditorAssetLibrary.duplicate_asset("/Engine/BasicShapes/BasicShapeMaterial", "{RUTA}")
unreal.EditorAssetLibrary.save_asset("{RUTA}", False)
'puesto'
'''
MIRA = '''
import unreal
s = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
t = s.get_all_level_actors()
f = lambda a: (a.get_actor_guid().to_string() if hasattr(a, "get_actor_guid") else a.get_name(), a.get_actor_transform().export_text(), a.static_mesh_component.static_mesh.get_path_name())
str([f(a) for a in t if a.get_actor_label() == "PruebaManual"]) + " | " + str(sorted(a.get_actor_label() for a in t if a.get_actor_label().startswith("Celda_")))
'''
LIMPIA = f'''
import unreal
s = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
n = [s.destroy_actor(a) for a in s.get_all_level_actors() if a.get_actor_label() == "PruebaManual"]
unreal.EditorAssetLibrary.delete_directory("/Game/LatinaSur/Manual/Pruebas")
str(len(n))
'''


def guarda(ue: UnrealMCP) -> None:
    ue.llama(NIVEL, "SaveCurrentLevel", espera=600)


def mira(ue: UnrealMCP) -> tuple[str, str]:
    abre(ue, VACIO)
    abre(ue, MAPA)
    carga(ue)
    return ue.python(MIRA), hashlib.md5(FICHERO.read_bytes()).hexdigest() if FICHERO.exists() else "no esta"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    celda = sys.argv[1] if len(sys.argv) > 1 else "O02_S02"
    ue = espera_editor(espera=300, conexion=90)
    abre(ue, MAPA)
    carga(ue)
    ue.python(LIMPIA)
    ue.python(PREPARA)
    guarda(ue)
    try:
        antes = mira(ue)
        fallos = importa(ue, [celda], False)
        coloca(ue)
        despues = mira(ue)
    finally:
        abre(ue, MAPA)
        carga(ue)
        quitados = ue.python(LIMPIA).strip()
        guarda(ue)
    print("antes:  ", *antes)
    print("despues:", *despues)
    bien = not fallos and antes == despues and "PruebaManual" not in str(antes[1]) and antes[0].count("Cube") >= 1 and quitados == "1" and not FICHERO.exists()
    print("RESULTADO:", "lo puesto a mano sigue igual" if bien else "FALLA")
    return 0 if bien else 1


if __name__ == "__main__":
    raise SystemExit(main())
