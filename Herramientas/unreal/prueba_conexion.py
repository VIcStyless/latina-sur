"""Comprueba la conexion con el editor: crea un actor, lo verifica, lo borra y confirma que ya no esta.

Se ejecuta al empezar cada sesion. Codigo de salida 0 = todo correcto.
No guarda el nivel ni toca ningun otro actor.
"""
from __future__ import annotations

import sys

import requests

from unreal_mcp import ErrorMCP, UnrealMCP, espera_editor

NOMBRE = "LS_PruebaMCP"
CLASE = "/Script/Engine.TargetPoint"
POSICION = {"x": 1234.0, "y": -567.0, "z": 89.0}
NIVEL = "EditorToolset.LevelToolset"
ACTOR = "EditorToolset.ActorToolset"


def _busca(ue: UnrealMCP) -> list[dict]:
    return ue.llama(NIVEL, "FindActors", {"filter": {"name": NOMBRE}})["returnValue"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    fallos: list[str] = []

    def comprueba(texto: str, ok: bool) -> None:
        print(f"[{'OK' if ok else 'FALLO'}] {texto}")
        if not ok:
            fallos.append(texto)

    try:
        ue = espera_editor()
        print(f"[OK] conectado a {ue.servidor['serverInfo']['name']} {ue.servidor['serverInfo']['version']}")
        print(f"     nivel abierto: {ue.llama(NIVEL, 'GetCurrentLevel')['returnValue']}")
        comprueba("no queda ningun actor de pruebas anteriores", not _busca(ue))

        actor = ue.llama(
            NIVEL,
            "AddToSceneFromClass",
            {
                "actorType": {"refPath": CLASE},
                "name": NOMBRE,
                "xform": {
                    "translation": POSICION,
                    "rotation": {"pitch": 0, "yaw": 0, "roll": 0},
                    "scale3D": {"x": 1, "y": 1, "z": 1},
                },
            },
        )["returnValue"]
        print(f"     actor: {actor['refPath']}")
        try:
            comprueba("actor creado y localizado por nombre", len(_busca(ue)) == 1)
            pos = ue.llama(ACTOR, "GetActorTransform", {"actor": actor})["returnValue"]["translation"]
            comprueba(f"posicion correcta {pos}", all(abs(pos[k] - POSICION[k]) < 0.01 for k in POSICION))
        finally:
            borrado = ue.llama(NIVEL, "RemoveFromScene", {"actor": actor})["returnValue"]
        comprueba("actor borrado", bool(borrado))
        comprueba("el actor ya no existe en el nivel", not _busca(ue))
    except requests.ConnectionError:
        print("[FALLO] sin conexion: abre LatinaSur.uproject y espera a que cargue")
        return 3
    except ErrorMCP as e:
        print(f"[FALLO] {e}")
        return 1

    print("RESULTADO:", "CORRECTO" if not fallos else f"{len(fallos)} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
