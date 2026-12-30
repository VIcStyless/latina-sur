"""Monta la version de Windows para descargar: un ZIP con el juego, que no necesita Unreal ni instalacion.

Uso:  python Herramientas/unreal/empaqueta.py cocina     compila, cocina y prepara la carpeta (Saved/Publicacion/Windows). Con el editor y el juego cerrados
                                                         (con --suave, en cuatro hilos y con la prioridad mas baja: para seguir usando el PC)
      python Herramientas/unreal/empaqueta.py zip        anade el leeme y las licencias y hace el ZIP
      python Herramientas/unreal/empaqueta.py prueba     lanza lo empaquetado sin ventana, recorre unos sitios y deja las capturas (con --fps, mide la fluidez en nueve sitios;
                                                         con --historia, hace las cinco misiones enteras sin dibujar nada; con el nombre de otro guion, ese)

GitHub no admite ficheros de 2 GiB: si el ZIP se pasa, sale en varias partes.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MOTOR = Path(os.environ.get("UE_RAIZ", Path.home() / "Epic Games" / "UE_5.9"))
SALE = RAIZ / "Saved" / "Publicacion"
CARPETA = SALE / "Windows"
TOPE = 2 ** 31 - 1_000_000
SOBRA = {"vc_redist.arm64.exe", "d3d12SDKLayers.dll"}       # el instalador para ARM y la libreria de depuracion de DirectX: el juego no los usa


def version() -> str:
    for l in (RAIZ / "Config" / "DefaultGame.ini").read_text(encoding="utf-8").splitlines():
        if l.startswith("ProjectVersion="):
            return l.split("=", 1)[1].strip()
    raise SystemExit("DefaultGame.ini no dice la version")


def cocina() -> int:
    entorno = os.environ | {"DOTNET_gcServer": "0", "DOTNET_GCNoAffinitize": "1"}
    entorno["PATH"] += r";C:\Program Files\Git\cmd"
    diario = SALE / "cocina.log"
    SALE.mkdir(parents=True, exist_ok=True)
    orden = [str(MOTOR / "Engine/Build/BatchFiles/RunUAT.bat"), "BuildCookRun", f"-project={RAIZ / 'LatinaSur.uproject'}", "-noP4", "-platform=Win64", "-clientconfig=Shipping", "-installed", "-build", "-cook", "-stage",
             "-pak", "-iostore", "-compressed", "-prereqs", "-nodebuginfo", "-SkipCookingEditorContent", "-archive", f"-archivedirectory={SALE}", "-utf8output", "-unattended", "-ubtargs=-UBADisableRemote"]
    t = time.time()
    suave = "--suave" in sys.argv
    with diario.open("wb") as f:
        p = subprocess.Popen(orden, stdout=f, stderr=subprocess.STDOUT, env=entorno, creationflags=subprocess.IDLE_PRIORITY_CLASS if suave else subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        if suave:                                # lo que lance despues hereda los mismos hilos
            import ctypes
            ctypes.windll.kernel32.SetProcessAffinityMask(ctypes.c_void_p(int(p._handle)), ctypes.c_size_t(0xF << max(0, (os.cpu_count() or 4) - 4)))
        r = p.wait()
    n = sum(f.stat().st_size for f in CARPETA.rglob("*") if f.is_file()) if CARPETA.is_dir() else 0
    print(f"salida {r} en {(time.time() - t) / 60:.0f} min; {n / 1e6:.0f} MB en {CARPETA}; el diario esta en {diario}")
    return r


LEEME = """LATINA SUR {v}
Las Aguilas y Aluche, Madrid. Un juego gratuito de mundo abierto.

PARA JUGAR
  1. Descomprime todo el ZIP en una carpeta.
  2. Abre LatinaSur.exe. La primera vez tarda mas, porque prepara los graficos para tu tarjeta.
  Windows puede avisar de que no conoce el programa, porque no va firmado: "Mas informacion" y "Ejecutar de todas formas".
  Si pide un componente de Microsoft, esta en Engine\\Extras\\Redist.

QUE PIDE
  Windows 10 u 11 de 64 bits y una tarjeta con DirectX 12 (Shader Model 6).
  Probado en un Ryzen 5 7600X con 32 GB y una RTX 3060 de 12 GB: de 64 a 78 imagenes por segundo a 1920 x 1080, segun el sitio y la hora. En otros equipos no se ha probado; si va lento, baja la calidad en Ajustes.

TECLAS
  W A S D moverse, raton mirar, Mayus correr, Espacio saltar y trepar, E subir, entrar y hablar.
  M mapa, T telefono, C cambiar de protagonista, H ayuda, Esc pausa. Tambien va con mando.

TU PARTIDA
  Se guarda en %LOCALAPPDATA%\\LatinaSur\\Saved\\SaveGames. Borrar la carpeta del juego no la borra.
  El juego no se conecta a internet ni envia nada.

LO QUE FALTA EN ESTA VERSION
  Las fachadas sin foto son provisionales y los interiores, una interpretacion. Hay cruces donde el trafico roza algun arbol o farola.

DE DONDE SALE
  Edificios, calles, arboles y mobiliario: (c) Ayuntamiento de Madrid, datos abiertos, CC BY 4.0.
  Relieve y foto aerea: Instituto Geografico Nacional, PNOA, CC BY 4.0 scne.es.
  Anos y plantas de los edificios: Direccion General del Catastro.
  Carriles, sentidos, pasos y semaforos: (c) colaboradores de OpenStreetMap, ODbL 1.0 (https://www.openstreetmap.org/copyright). Lo que deriva de ahi se ofrece con la misma licencia, en latina-sur-datos-osm-{v}.zip.
  Personas: MakeHuman (CC0). Texturas: Poly Haven (CC0). Letra: Barlow Condensed (SIL OFL 1.1).
  La historia, los personajes, las tiendas, las marcas, la musica y los sonidos son inventados y hechos para este juego. No sale ninguna persona real.
  Un juego sin relacion con el Ayuntamiento de Madrid, Metro, Renfe ni las empresas del barrio.

  Latina Sur usa Unreal(R) Engine. Unreal(R) es una marca o marca registrada de Epic Games, Inc. en Estados Unidos y en otros paises.
  Unreal(R) Engine, Copyright 1998-2026, Epic Games, Inc. Todos los derechos reservados.
"""


def hace_zip() -> int:
    v = version()
    if not (CARPETA / "LatinaSur.exe").exists():
        print("primero, cocina")
        return 1
    (CARPETA / "LEEME.txt").write_text(LEEME.format(v=v), encoding="utf-8-sig", newline="\r\n")
    (CARPETA / "Licencia_BarlowCondensed.txt").write_bytes((RAIZ / "Content/LatinaSur/Interfaz/Fuentes/OFL.txt").read_bytes())
    ficheros = [f for f in sorted(CARPETA.rglob("*")) if f.is_file() and f.suffix not in (".pdb", ".log") and f.name not in SOBRA and "Saved" not in f.relative_to(CARPETA).parts and not f.name.startswith("Manifest_")]
    for viejo in SALE.glob(f"LatinaSur-Windows-{v}*.zip"):
        viejo.unlink()
    unico = SALE / f"LatinaSur-Windows-{v}.zip"
    mal = comprime(unico, ficheros)
    if mal or unico.stat().st_size <= TOPE:
        return mal
    unico.unlink()                                # no cabe: por partes, contando lo que pesa cada fichero sin comprimir
    trozos, lleva = [[]], 0
    for f in ficheros:
        n = f.stat().st_size
        if n > TOPE:
            raise SystemExit(f"{f.name} pesa {n / 1e9:.1f} GB y no cabe en GitHub")
        if lleva + n > TOPE and trozos[-1]:
            trozos.append([])
            lleva = 0
        trozos[-1].append(f)
        lleva += n
    return max(comprime(SALE / f"LatinaSur-Windows-{v}-parte{k}de{len(trozos)}.zip", t) for k, t in enumerate(trozos, 1))


def comprime(z: Path, ficheros: list) -> int:
    """Hace el ZIP y lo vuelve a leer entero. Los .pak y .ucas ya van comprimidos: se guardan tal cual."""
    with zipfile.ZipFile(z, "w", allowZip64=True) as s:
        for f in ficheros:
            s.write(f, Path("LatinaSur") / f.relative_to(CARPETA), zipfile.ZIP_STORED if f.suffix in (".pak", ".ucas") else zipfile.ZIP_DEFLATED, 9)
    with zipfile.ZipFile(z) as s:
        mal = s.testzip()
    print(f"{z.name}: {z.stat().st_size / 1e6:.0f} MB, {len(ficheros)} ficheros,", f"ROTO en {mal}" if mal else "comprobado")
    return int(bool(mal))


def prueba() -> int:
    """Lanza el ejecutable de verdad con un guion: tiene que dejar las capturas y cerrarse solo, sin fallos."""
    import shutil
    mide, historia = "--fps" in sys.argv, "--historia" in sys.argv
    pedido = next((Path(a) for a in sys.argv[2:] if not a.startswith("--")), None)
    nombre = pedido.stem if pedido else "fps" if mide else "misiones" if historia else "empaquetado"
    fotos = Path(os.environ["LOCALAPPDATA"]) / "LatinaSur" / "Saved" / "Capturas" / nombre
    shutil.rmtree(fotos, ignore_errors=True)
    guion = SALE / f"{nombre}.txt"
    texto = (pedido if pedido and pedido.exists() else Path(__file__).parent / "guiones" / f"{nombre}.txt").read_text(encoding="utf-8")
    if mide:                                      # sin tope de imagenes por segundo
        cabeza, resto = texto.split("\n", 1)
        texto = f"{cabeza}\n0 orden t.MaxFPS 0\n0 orden r.VSync 0\n{resto}"
    if historia:                                  # sin dibujar no hay fotos que hacer
        texto = "\n".join(f"{l.split()[0]} espera" if " foto " in l else l for l in texto.split("\n"))
    guion.write_text(texto, encoding="utf-8")
    exe = CARPETA / "LatinaSur" / "Binaries" / "Win64" / "LatinaSur-Win64-Shipping.exe"
    t = time.time()
    medida = ["-ResX=1920", "-ResY=1080"] if mide else ["-nullrhi", "-UseFixedTimeStep", "-FPS=40"] if historia else ["-ResX=1280", "-ResY=720"]
    p = subprocess.Popen([str(exe), f"-LSGuion={guion}", "-RenderOffscreen", "-windowed", *medida, "-NoVSync", "-nosound", "-unattended"], creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    try:
        p.wait(1800 if historia else 420)
    except subprocess.TimeoutExpired:
        p.kill()
        print("no se ha cerrado solo a tiempo")
    hechas = sorted(fotos.glob("*.png"))
    notas = fotos / "notas.txt"
    print(f"salida {p.returncode} en {time.time() - t:.0f} s; {len(hechas)} capturas en {fotos}")
    if notas.exists():
        print("\n".join(l for l in notas.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith(("medida", "Guion")) or any(q in l.lower() for q in ("fall", "encargo", "cumplid", "ayuda", "jugado entero", "disparos"))))
    return 0 if p.returncode == 0 and (hechas or mide or historia) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    que = {"cocina": cocina, "zip": hace_zip, "prueba": prueba}
    if len(sys.argv) < 2 or sys.argv[1] not in que or {a for a in sys.argv[2:] if a.startswith("--")} - {"--suave", "--fps", "--historia"}:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(que[sys.argv[1]]())
