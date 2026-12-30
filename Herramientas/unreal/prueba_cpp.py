"""Pasa las pruebas automaticas de C++ del proyecto (LatinaSur.*) dentro del editor abierto.

Uso (entorno conda "latinasur"):  python prueba_cpp.py [filtro]
Codigo de salida 0 solo si hay pruebas y todas pasan.
"""
from __future__ import annotations

import sys

from mapa import VACIO, abre
from unreal_mcp import espera_editor

TOOLSET = "AutomationTestToolset.AutomationTestToolset"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    filtro = sys.argv[1] if len(sys.argv) > 1 else "LatinaSur"
    ue = espera_editor(espera=300.0)
    abre(ue, VACIO)                              # el importador no trabaja con el mapa delante
    ue.llama(TOOLSET, "DiscoverTests")
    res = ue.llama(TOOLSET, "RunTestsByFilter", {"filterExpression": f"StartsWith:{filtro}"})["returnValue"]
    for prueba in res["tests"]:
        print(f"[{prueba['state']}] {prueba['name']} ({prueba['duration']:.3f} s)")
        for aviso in prueba["errors"] + prueba["warnings"]:
            print("     ", aviso)
    print(f"RESULTADO: {res['passed']} de {res['total']} pasan")
    return 0 if res["total"] and res["passed"] == res["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
