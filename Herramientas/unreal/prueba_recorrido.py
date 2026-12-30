"""El personaje recorre solo una ruta por las calles de los barrios, fuera del editor y sin ventana, y se mide si llega y a cuantos fps.

Uso (el editor puede estar abierto, pero le quita memoria y fps):
  python prueba_recorrido.py [ruta_hitos|ruta] [--velocidad 15] [--fotos 0] [--alto 1080] [--orden "r.X 1"] [--nombre fase2_x]

ruta_hitos: 3,2 km por los hitos. ruta: 20,5 km, un punto de cada cuadricula de 512 m de los dos barrios. Las hace Herramientas/mapa/ruta.py.
Con --fotos N guarda una captura cada N metros en Saved/Capturas/<ruta>. Resultado: Informes/rendimiento/<nombre>.json.
Termina con error si el personaje no llega al final, se cae del mapa o se queda atascado.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MOTOR = Path(os.environ.get("UE_RAIZ", Path.home() / "Epic Games" / "UE_5.9"))
PRIORIDAD_BAJA = 0x4000


def grafica() -> dict:
    """Memoria y uso de la grafica, y cuantos programas mas la estan usando para dibujar: otro juego abierto falsea los fps."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20).stdout
        usada, total, uso = (float(x) for x in r.strip().splitlines()[0].split(","))
        return {"vram_gb": round(usada / 1024, 1), "vram_total_gb": round(total / 1024, 1), "uso_gpu_pct": uso}
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return {}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ruta", nargs="?", default="ruta_hitos")
    p.add_argument("--velocidad", type=float, default=15)
    p.add_argument("--fotos", type=float, default=0)
    p.add_argument("--alto", type=int, default=1080)
    p.add_argument("--orden", action="append", default=[])
    p.add_argument("--nombre")
    p.add_argument("--espera", type=float, default=1800)
    a = p.parse_args()
    csv = RAIZ / "Datos" / "procesados" / "osm" / f"{a.ruta}.csv"
    salida = RAIZ / "Saved" / "Recorridos" / f"{a.ruta}.json"
    salida.unlink(missing_ok=True)
    registro = RAIZ / "Saved" / "Logs" / f"recorrido_{a.ruta}.log"
    ancho = a.alto * 16 // 9
    antes = grafica()
    orden = [str(MOTOR / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"), str(RAIZ / "LatinaSur.uproject"), "/Game/LatinaSur/Mapas/L_LatinaSur", "-game", "-RenderOffscreen", "-windowed",
             f"-ResX={ancho}", f"-ResY={a.alto}", "-NoSplash", "-unattended", "-nosound", "-NoVSync", f"-abslog={registro}", f"-LSRecorre={csv}", f"-LSVelocidad={a.velocidad}", f"-LSFotos={a.fotos}",
             "-ExecCmds=" + ",".join(["t.MaxFPS 120", "r.VSync 0", *a.orden])]
    t0 = time.monotonic()
    q = subprocess.Popen(orden, creationflags=PRIORIDAD_BAJA, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    durante, corre = [], False
    while q.poll() is None and time.monotonic() - t0 < a.espera:
        time.sleep(3)
        if not corre and registro.exists():
            corre = "Recorrido " in registro.read_text(encoding="utf-8", errors="replace")
            if corre:
                print(f"en marcha a los {time.monotonic() - t0:.0f} s", flush=True)
        if corre:
            durante.append(grafica())
    if q.poll() is None:
        q.kill()
        print(f"[FALLO] no ha terminado en {a.espera:.0f} s")
    texto = registro.read_text(encoding="utf-8", errors="replace") if registro.exists() else ""
    for linea in [x for x in texto.splitlines() if "LogRecorrido" in x or "Fatal" in x or "Assertion" in x][-25:]:
        print("  ", linea[-200:])
    if not salida.exists():
        print(f"[FALLO] sin resultado; registro en {registro}")
        return 1
    r = json.loads(salida.read_text(encoding="utf-8"))
    r["resolucion"] = f"{ancho}x{a.alto}"
    r["ordenes"] = a.orden
    r["grafica_antes"] = antes
    r["vram_max_gb"] = max((x.get("vram_gb", 0) for x in durante), default=None)
    destino = RAIZ / "Informes" / "rendimiento" / f"{a.nombre or 'fase2_' + a.ruta}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print({k: v for k, v in r.items() if k not in ("sucesos", "tirones")}, f"{time.monotonic() - t0:.0f} s")
    for x in r["sucesos"][:30]:
        print("  ", x)
    print("   tirones:", r["tirones"][:12])
    return 0 if r.get("completa") and not r["sucesos"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
