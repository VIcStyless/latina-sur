"""Graba una traza de Unreal Insights jugando en PIE y resume los tiempos de frame.

Uso:  python mide_insights.py [nombre] [segundos]

1. Arranca PIE en el nivel abierto y graba con Trace.File (canales cpu,gpu,frame,bookmark).
2. Analiza la traza con UnrealInsights.exe sin interfaz y exporta los eventos de frame.
3. Guarda el resumen en Informes/rendimiento/<nombre>.json. La traza queda en Saved/Trazas/
   por si hay que abrirla con Insights para ver el detalle.

fps_medio sale limitado por el propio editor (120). El margen se ve en cpu_ms (trabajo del hilo
de juego sin la espera del limitador, sacado de la traza) y gpu_ms (el que da el motor, como en
"stat unit"; si a la GPU le sobra tiempo baja de frecuencia y la cifra sube). En PIE incluyen el
coste del editor: sirven para comparar versiones; la cifra final sale de una build empaquetada.
"""
from __future__ import annotations

import bisect
import csv
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import requests

from prueba_pie import AHORRO, APP, percentil
from unreal_mcp import ErrorMCP, espera_editor

PROYECTO = Path(__file__).resolve().parents[2]
TRAZAS = PROYECTO / "Saved" / "Trazas"
INFORMES = PROYECTO / "Informes" / "rendimiento"
MOTOR = Path(os.environ.get("UE_RAIZ", Path.home() / "Epic Games" / "UE_5.9"))
INSIGHTS = MOTOR / "Engine" / "Binaries" / "Win64" / "UnrealInsights.exe"
CONSOLA = "Engine.ConsoleSubsystem"

HILO_JUEGO = "GameThread"
TICK, ESPERA = "FEngineLoop::Tick", "FEngineLoop_UpdateTimeAndHandleMaxTickRate"

VENTANA = """
mundo = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
t = unreal.WidgetLayoutLibrary.get_viewport_size(mundo)
f'{int(t.x)}x{int(t.y)}'
"""


def graba(nombre: str, segundos: float) -> tuple[Path, dict[str, str | float]]:
    traza = TRAZAS / f"{nombre}.utrace"
    traza.parent.mkdir(parents=True, exist_ok=True)
    traza.unlink(missing_ok=True)
    ue = espera_editor(espera=120)
    nivel = ue.llama("EditorToolset.LevelToolset", "GetCurrentLevel")["returnValue"]
    ahorro = ue.python(AHORRO.format(valor=False)).strip() == "True"
    try:
        ue.llama(APP, "StartPIE", {"options": {"warmupSeconds": 6}})
        try:
            resolucion = ue.python(VENTANA).strip()
            ue.llama(CONSOLA, "RunConsoleCommand",
                     {"command": f'Trace.File "{traza.as_posix()}" cpu,gpu,frame,bookmark'})
            gpu = []
            fin = time.monotonic() + segundos
            while time.monotonic() < fin:
                gpu.append(ue.llama("PerfToolset.StatsToolset", "GetFrameTimings")["returnValue"]["gpuMs"])
                time.sleep(0.25)
            ue.llama(CONSOLA, "RunConsoleCommand", {"command": "Trace.Stop"})
        finally:
            ue.llama(APP, "StopPIE")
    finally:
        ue.python(AHORRO.format(valor=ahorro))
    if ue.llama(APP, "IsPIERunning")["returnValue"]:
        raise ErrorMCP("PIE sigue en marcha")
    return traza, {"nivel": nivel, "resolucion": resolucion, "gpu_ms_mediana": round(statistics.median(gpu), 2)}


def exporta(traza: Path, espera: float = 90) -> Path:
    """Abre la traza con Insights sin interfaz y exporta los eventos que usa el resumen."""
    base = traza.with_suffix("")
    eventos, ordenes = Path(f"{base}_frames.csv"), Path(f"{base}.rsp")
    eventos.unlink(missing_ok=True)
    # Entre comillas Insights toma la barra invertida como escape: la ruta va con barras normales
    ordenes.write_text(
        f'TimingInsights.ExportTimingEvents "{eventos.as_posix()}" -columns="ThreadName,TimerName,StartTime,Duration" '
        f'-threads="{HILO_JUEGO}" -timers="{TICK},{ESPERA}"\n',
        encoding="utf-8",
    )
    orden = (f'"{INSIGHTS}" -OpenTraceFile="{traza}" -ABSLOG="{base}.log" -AutoQuit -NoUI '
             f'-ExecOnAnalysisCompleteCmd="@={ordenes}" -log')
    r = subprocess.run(orden, timeout=espera)
    if r.returncode or not eventos.exists():
        raise RuntimeError(f"Insights termino con codigo {r.returncode}; revisa {base}.log")
    return eventos


def resume(eventos: Path, segundos: float) -> dict[str, float | int]:
    series: dict[str, list[tuple[float, float]]] = {TICK: [], ESPERA: []}
    with open(eventos, encoding="utf-8-sig", newline="") as f:
        for x in csv.DictReader(f):
            series[x["TimerName"]].append((float(x["StartTime"]), float(x["Duration"])))
    ticks = sorted(series[TICK])
    if not ticks:
        raise RuntimeError("la traza no tiene frames")
    # La traza arrastra un bufer con frames anteriores a la grabacion (editor en reposo, a 3 fps).
    # Solo cuentan los ultimos segundos, que son los que se han grabado con el juego en marcha.
    fin = ticks[-1][0]
    ventana = [t for t in ticks if t[0] >= fin - segundos]      # el ultimo no tiene final: no se usa
    inicios = [t[0] for t in ventana]
    n = len(ventana) - 1
    if n < 30:
        raise RuntimeError(f"solo hay {n} frames en la ventana: no es una medida fiable")

    espera = [0.0] * n
    for inicio, duracion in series[ESPERA]:
        i = bisect.bisect_right(inicios, inicio) - 1
        if 0 <= i < n:
            espera[i] += duracion * 1000
    frame = [(b - a) * 1000 for a, b in zip(inicios, inicios[1:])]
    cpu = [d * 1000 - e for (_, d), e in zip(ventana, espera)]
    return {
        "frames": n,
        "fps_medio": round(1000 * n / sum(frame), 1),
        "frame_ms_mediana": round(statistics.median(frame), 2),
        "frame_ms_p99": round(percentil(frame, 0.99), 2),
        "cpu_ms_mediana": round(statistics.median(cpu), 2),
        "cpu_ms_p99": round(percentil(cpu, 0.99), 2),
    }


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    nombre = args[0] if args else "insights"
    segundos = float(args[1]) if len(args) > 1 else 10.0
    try:
        traza, datos = graba(nombre, segundos)
        resumen = {**datos, "segundos": segundos, **resume(exporta(traza), segundos),
                   "traza": traza.relative_to(PROYECTO).as_posix()}
    except requests.ConnectionError:
        print("[FALLO] sin conexion con el editor")
        return 3
    except (ErrorMCP, RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"[FALLO] {e}")
        return 1
    INFORMES.mkdir(parents=True, exist_ok=True)
    (INFORMES / f"{nombre}.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
