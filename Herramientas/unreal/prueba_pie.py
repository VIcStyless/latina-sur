"""Juega el nivel abierto en PIE, mide tiempos de frame, guarda una captura y para.

Uso:  python prueba_pie.py [nombre_de_captura] [segundos_de_medicion]

Los fps de PIE sirven para detectar regresiones, no como cifra final: el editor anade coste
y limita a la resolucion de su ventana. La cifra buena sale de una build con Unreal Insights.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

import requests

from unreal_mcp import ErrorMCP, espera_editor

CAPTURAS = Path(__file__).resolve().parents[2] / "Informes" / "capturas"
APP = "EditorToolset.EditorAppToolset"
CAPTURA = "SceneCaptureToolset.SceneCaptureToolset"

# El editor baja a unos pocos fps cuando no tiene el foco. Se desactiva solo en memoria y se restaura.
AHORRO = """
ajustes = unreal.load_object(None, '/Script/UnrealEd.Default__EditorPerformanceSettings')
antes = ajustes.get_editor_property('bThrottleCPUWhenNotForeground')
ajustes.set_editor_property('bThrottleCPUWhenNotForeground', {valor})
str(antes)
"""


def percentil(valores: list[float], p: float) -> float:
    orden = sorted(valores)
    return orden[min(len(orden) - 1, round(p * (len(orden) - 1)))]


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    nombre = args[0] if args else "pie"
    segundos = float(args[1]) if len(args) > 1 else 8.0
    try:
        ue = espera_editor(espera=120)
        nivel = ue.llama("EditorToolset.LevelToolset", "GetCurrentLevel")["returnValue"]
        ahorro = ue.python(AHORRO.format(valor=False)).strip() == "True"
        try:
            ue.llama(APP, "StartPIE", {"options": {"warmupSeconds": 6}})
            try:
                muestras = []
                fin = time.monotonic() + segundos
                while time.monotonic() < fin:
                    muestras.append(ue.llama("PerfToolset.StatsToolset", "GetFrameTimings")["returnValue"])
                    time.sleep(0.1)
                mundos = ue.llama(CAPTURA, "ListWorlds")["returnValue"]
                mundo = next(m for m in mundos if m["worldType"] == "PIE")
                imagen = ue.captura(
                    CAPTURA, "CaptureGameViewport", {"world": mundo["world"], "maxResolution": 1920},
                    CAPTURAS / nombre,
                )
            finally:
                ue.llama(APP, "StopPIE")
        finally:
            ue.python(AHORRO.format(valor=ahorro))
        parado = not ue.llama(APP, "IsPIERunning")["returnValue"]
    except requests.ConnectionError:
        print("[FALLO] sin conexion con el editor")
        return 3
    except ErrorMCP as e:
        print(f"[FALLO] {e}")
        return 1

    frame = [m["frameMs"] for m in muestras if m["frameMs"] > 0]
    resumen = {
        "nivel": nivel,
        "muestras": len(frame),
        "frame_ms_mediana": round(statistics.median(frame), 2),
        "frame_ms_p95": round(percentil(frame, 0.95), 2),
        "fps_mediana": round(1000 / statistics.median(frame), 1),
        "gpu_ms_mediana": round(statistics.median(m["gpuMs"] for m in muestras), 2),
        "game_ms_mediana": round(statistics.median(m["gameThreadMs"] for m in muestras), 2),
        "render_ms_mediana": round(statistics.median(m["renderThreadMs"] for m in muestras), 2),
        "captura": str(imagen),
        "pie_parado": parado,
    }
    print(json.dumps(resumen, ensure_ascii=False, indent=1))
    return 0 if parado else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
