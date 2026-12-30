"""Lanza el juego sin ventana, hace lo que dice un guion y deja las capturas en Saved/Capturas/<guion>.

Uso:  python prueba_guion.py <guion> [<guion>...] [--alto 900] [--orden "r.X 1"] [--extra=-LSSinGente]

Los guiones estan en Herramientas/unreal/guiones; las ordenes, en LatinaSurGuion.cpp. Termina con error si alguna orden falla.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MOTOR = Path(os.environ.get("UE_RAIZ", Path.home() / "Epic Games" / "UE_5.9"))
PRIORIDAD_BAJA = 0x4000


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("guiones", nargs="+")
    p.add_argument("--alto", type=int, default=900)
    p.add_argument("--ancho", type=int, default=0)               # si no se dice, el que toca a 16:9
    p.add_argument("--orden", action="append", default=[])
    p.add_argument("--extra", action="append", default=[])
    p.add_argument("--espera", type=float, default=600)
    a = p.parse_args()
    mal = 0
    for nombre in a.guiones:
        guion = Path(nombre) if Path(nombre).exists() else Path(__file__).parent / "guiones" / f"{nombre}.txt"
        registro = RAIZ / "Saved" / "Logs" / f"guion_{guion.stem}.log"
        for _ in range(20):                      # una partida recien cerrada suelta su registro al cabo de un momento
            try:
                registro.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(.5)
        capturas = RAIZ / "Saved" / "Capturas" / guion.stem
        for x in capturas.glob("*.png"):
            x.unlink()
        t0 = time.monotonic()
        q = subprocess.Popen([str(MOTOR / "Engine/Binaries/Win64/UnrealEditor.exe"), str(RAIZ / "LatinaSur.uproject"), "/Game/LatinaSur/Mapas/L_LatinaSur", "-game", "-RenderOffscreen", "-windowed", f"-ResX={a.ancho or a.alto * 16 // 9}",
                              f"-ResY={a.alto}", "-NoSplash", "-unattended", "-nosound", "-NoVSync", f"-abslog={registro}", f"-LSGuion={guion}", *a.extra, "-ExecCmds=" + ",".join(["t.MaxFPS 60", "r.VSync 0", *a.orden])],
                             creationflags=PRIORIDAD_BAJA, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            q.wait(a.espera)
        except subprocess.TimeoutExpired:
            q.kill()
            print(f"[FALLO] no ha terminado en {a.espera:.0f} s")
        texto = registro.read_text(encoding="utf-8", errors="replace") if registro.exists() else ""
        lineas = [x.split("]", 2)[-1] for x in texto.splitlines() if any(k in x for k in ("LogGuion", "LogGente", "Fatal error", "Assertion", "LogScript: Error", "Ensure condition"))]
        print(f"== {guion.stem}: {time.monotonic() - t0:.0f} s, {len(list(capturas.glob('*.png')))} capturas")
        for x in lineas[-40:]:
            print("  ", x[:220])
        mal += "acabado: 0 fallos" not in texto
    return 1 if mal else 0


if __name__ == "__main__":
    raise SystemExit(main())
