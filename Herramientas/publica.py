"""Prepara lo que se sube a GitHub, todo en Saved/Publicacion.

Uso (Python del entorno, sin conda):
  publica.py osm [version]                 el ZIP con lo que deriva de OpenStreetMap, que hay que ofrecer con su licencia (ODbL)
  publica.py web [version]                 el ZIP de la pagina y el juego del navegador, para ponerlos en cualquier servidor
  publica.py direccion <usuario>           pone tu usuario de GitHub en los enlaces de la pagina
  publica.py repositorio <usuario> <id>    copia limpia del proyecto, con un solo commit firmado con el correo privado que da GitHub
  publica.py sube publico|privado          todo lo anterior y, con la sesion de GitHub que tengas abierta (gh auth login), crea el repositorio y publica la version con sus descargas
  publica.py paginas                       pone la pagina y el juego del navegador en GitHub Pages, que es gratis; hace falta que el repositorio sea publico

El historial de trabajo no se publica: lleva el correo del autor en cada commit. Tampoco van los ficheros de las plantillas de Epic (plantillas.py los
copia del motor), los datos descargados, la clave de la version de Android ni las notas internas."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SALE = RAIZ / "Saved" / "Publicacion"
FUERA = ("Content/Characters/", "Content/Weapons/", ".claude/", "Android/firma/", "Saved/", "Datos/brutos/", "Datos/procesados/")
NOTAS = {"CLAUDE.md", "PLAN.md", "INSTALADO.md", "PROMPT_MAESTRO.md", "FORGEGUI_PROMPTS.md", ".mcp.json"}
ENLACES = ("Web/index.html", "README.md")
GIT = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"
GH = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
CREDITO = "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
TITULO = "Latina Sur 0.1.0: Las Aguilas y Aluche en un juego de mundo abierto"

LEEME_OSM = """Datos de Latina Sur que derivan de OpenStreetMap, version {v}

(c) Colaboradores de OpenStreetMap. Licencia Open Database License (ODbL) 1.0: https://opendatacommons.org/licenses/odbl/1-0/
https://www.openstreetmap.org/copyright
Origen: extracto de Madrid de Geofabrik del 24/12/2026, recortado a los barrios de Las Aguilas y Aluche y 300 m alrededor.

  osm/      lo recortado (GeoPackage, EPSG:25830) y lo calculado a partir de ahi: viario, marcas viales y rutas
  juego/    lo que leen los juegos: carriles, sentidos, semaforos, pasos, red peatonal y Cercanias
  celdas/   marcas viales, senales, postes de parada y vias de cada celda del mapa, en el formato .lsc de Herramientas/mapa/paquetes.py

Los scripts que lo hacen estan en el repositorio: Herramientas/mapa. Puedes usarlo, cambiarlo y compartirlo con la misma licencia y citando el origen.
"""


def git(*orden: str, en: Path = RAIZ) -> str:
    return subprocess.run([GIT, *orden], cwd=en, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def osm(v: str = "0.1.0") -> int:
    SALE.mkdir(parents=True, exist_ok=True)
    datos, web = RAIZ / "Content/LatinaSur/Generado/Datos", RAIZ / "Web/juego/datos"
    grupos = {"osm": sorted((RAIZ / "Datos/procesados/osm").glob("*.*")), "celdas": sorted((RAIZ / "Datos/procesados/celdas").glob("*_osm.lsc")),
              "juego": [*sorted(datos.glob("*_osm.*")), datos / "red_trafico.bin"], "juego/web": sorted(p for p in web.rglob("*_osm.*"))}
    z = SALE / f"latina-sur-datos-osm-{v}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as s:
        s.writestr("LEEME.txt", LEEME_OSM.format(v=v).replace("\n", "\r\n"))
        for carpeta, l in grupos.items():
            for f in l:
                s.write(f, f"{carpeta}/{f.name}")
    with zipfile.ZipFile(z) as s:
        mal = s.testzip()
    print(f"{z.name}: {z.stat().st_size / 1e6:.1f} MB,", {k: len(l) for k, l in grupos.items()}, f"ROTO en {mal}" if mal else "comprobado")
    return bool(mal)


LEEME_WEB = """Latina Sur {v}, version para el navegador

Son ficheros sueltos: vale cualquier servidor de paginas. No funciona abriendo index.html con doble clic, porque el navegador no deja leer los datos asi.
  - Para verlo en tu ordenador, con Python:  python -m http.server 8080    y abre http://localhost:8080/
  - Para publicarlo hace falta https si quieres que se pueda instalar y jugar sin conexion.
  - Dockerfile, nginx.conf y fly.toml sirven para ponerlo en Fly.io con:  fly deploy

Datos: (c) Ayuntamiento de Madrid (CC BY 4.0), IGN - PNOA (CC BY 4.0 scne.es), Direccion General del Catastro y colaboradores de OpenStreetMap (ODbL).
"""


def web(v: str = "0.1.0") -> int:
    SALE.mkdir(parents=True, exist_ok=True)
    de = RAIZ / "Web"
    l = sorted(p for p in de.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".log", ".map"))
    z = SALE / f"LatinaSur-Web-{v}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as s:
        s.writestr("LEEME.txt", LEEME_WEB.format(v=v).replace("\n", "\r\n"))
        for f in l:
            s.write(f, f.relative_to(de).as_posix())
    with zipfile.ZipFile(z) as s:
        mal = s.testzip()
    print(f"{z.name}: {z.stat().st_size / 1e6:.1f} MB, {len(l)} ficheros,", f"ROTO en {mal}" if mal else "comprobado")
    return bool(mal)


def direccion(usuario: str) -> int:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", usuario):
        raise SystemExit("eso no parece un usuario de GitHub")
    for f in ENLACES:
        x = (RAIZ / f).read_text(encoding="utf-8")
        y, n = re.subn(r"github\.com/[A-Za-z0-9-]+/latina-sur", f"github.com/{usuario}/latina-sur", x)
        (RAIZ / f).write_text(y, encoding="utf-8", newline="\n")
        print(f, n, "enlaces")
    return 0


def repositorio(usuario: str, numero: str) -> int:
    if git("status", "--porcelain").strip():
        raise SystemExit("hay cambios sin guardar: primero el commit")
    correo = git("config", "user.email").strip()
    nombre = git("config", "user.name").strip()
    sale = SALE / "repositorio"
    if sale.exists():
        shutil.rmtree(sale, onexc=lambda f, p, _: (Path(p).chmod(0o666), f(p)))
    van = [f for f in git("ls-files", "-z").split("\0") if f and not f.startswith(FUERA) and f not in NOTAS]
    vistos = []
    for f in van:
        b = (RAIZ / f).read_bytes()
        bajo = b.lower()
        for dato in (correo, correo.split("@")[0]):
            if dato and (dato.lower().encode() in bajo or dato.lower().encode("utf-16-le") in bajo):
                vistos.append(f)
        d = sale / f
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_bytes(b)
    if vistos:
        raise SystemExit(f"hay datos personales en {sorted(set(vistos))}: no se publica")
    # sin LFS: lo que queda pesa poco y asi se puede bajar sin instalar nada mas
    (sale / ".gitattributes").write_text("* text=auto eol=lf\n*.cmd text eol=crlf\n*.uasset binary\n*.umap binary\n*.png binary\n*.webp binary\n*.woff binary\n*.ttf binary\n", encoding="utf-8", newline="\n")
    git("init", "-q", "-b", "main", en=sale)
    git("config", "user.name", usuario, en=sale)
    git("config", "user.email", f"{numero}+{usuario}@users.noreply.github.com", en=sale)
    git("add", "-A", en=sale)
    git("commit", "-q", "-m", f"{TITULO}\n\n{CREDITO}", en=sale)
    autor = git("log", "-1", "--format=%an <%ae> / %cn <%ce>", en=sale).strip()
    mayor = max(van, key=lambda f: (RAIZ / f).stat().st_size)
    print(f"{len(van)} ficheros, {sum((RAIZ / f).stat().st_size for f in van) / 1e6:.0f} MB; el mayor, {mayor} ({(RAIZ / mayor).stat().st_size / 1e6:.1f} MB); autor: {autor}")
    return int(correo in autor or nombre == "")


def gh(*orden: str) -> str:
    r = subprocess.run([GH, *orden], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"gh {' '.join(orden[:3])}: {r.stderr.strip()[:400]}")
    return r.stdout


def cuenta() -> tuple[str, str]:
    if subprocess.run([GH, "auth", "status"], capture_output=True).returncode:
        raise SystemExit("no hay sesion en GitHub: gh auth login --web --git-protocol https")
    yo = json.loads(gh("api", "user"))
    return yo["login"], str(yo["id"])


def es_nuestro(sitio: str) -> bool:
    """Si el repositorio ya existe, solo se escribe encima cuando esta vacio o lo hizo este script: podria ser otra cosa del usuario con el mismo nombre."""
    r = subprocess.run([GH, "api", f"repos/{sitio}/commits?per_page=1"], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        return "empty" in (r.stdout + r.stderr).lower()
    return all(c["commit"]["message"].startswith("Latina Sur ") for c in json.loads(r.stdout))


def empuja(carpeta: Path, usuario: str, rama: str) -> None:
    """Sube la rama con la sesion de gh, sin tocar la configuracion de git del PC."""
    if not es_nuestro(f"{usuario}/latina-sur"):
        raise SystemExit(f"ya tienes un repositorio {usuario}/latina-sur con otro contenido: no se toca")
    ayuda = "credential.https://github.com.helper"
    git("-c", f"{ayuda}=", "-c", f"{ayuda}=!'{Path(GH).as_posix()}' auth git-credential", "push", "-q", "--force", f"https://github.com/{usuario}/latina-sur.git", f"HEAD:{rama}", en=carpeta)


def sube(quien_lo_ve: str) -> int:
    if quien_lo_ve not in ("publico", "privado"):
        raise SystemExit("di si va publico o privado")
    v = "0.1.0"
    usuario, numero = cuenta()
    direccion(usuario)
    if git("status", "--porcelain", *ENLACES).strip():
        git("add", *ENLACES)
        git("commit", "-q", "-m", f"Enlaces de descarga con la direccion del repositorio\n\n{CREDITO}")
    if web(v) or repositorio(usuario, numero):
        return 1
    sitio = f"{usuario}/latina-sur"
    if subprocess.run([GH, "repo", "view", sitio], capture_output=True).returncode:
        gh("repo", "create", "latina-sur", "--public" if quien_lo_ve == "publico" else "--private", "--description", "Las Águilas y Aluche (Madrid) a escala real, en un juego de mundo abierto. Unreal Engine 5.9, web y Android.")
        print("repositorio creado:", sitio)
    empuja(SALE / "repositorio", usuario, "main")
    van = [SALE / f"LatinaSur-Windows-{v}.zip", SALE / f"LatinaSur-Android-{v}.apk", SALE / f"LatinaSur-Web-{v}.zip", SALE / f"latina-sur-datos-osm-{v}.zip"]
    video = RAIZ / "Saved" / "Trailer" / "LatinaSur_trailer.mp4"
    van += [video] if video.exists() else []
    if faltan := [p.name for p in van if not p.exists()]:
        raise SystemExit(f"falta por hacer: {', '.join(faltan)}")
    # en borrador hasta que esten todas las descargas: si se corta, se repite la orden y sigue
    if subprocess.run([GH, "release", "view", f"v{v}", "--repo", sitio], capture_output=True).returncode:
        gh("release", "create", f"v{v}", "--repo", sitio, "--draft", "--target", "main", "--title", f"Latina Sur {v}", "--notes-file", str(RAIZ / "Informes" / f"notas-{v}.md"))
    subidos = {a["name"]: a["size"] for a in json.loads(gh("release", "view", f"v{v}", "--repo", sitio, "--json", "assets"))["assets"]}
    for p in van:
        if subidos.get(p.name) != p.stat().st_size:
            gh("release", "upload", f"v{v}", str(p), "--repo", sitio, "--clobber")
        print("subido", p.name, f"{p.stat().st_size / 1e6:.0f} MB", flush=True)
    gh("release", "edit", f"v{v}", "--repo", sitio, "--draft=false", "--latest")
    print(f"https://github.com/{sitio}/releases/tag/v{v}")
    return 0


def paginas() -> int:
    usuario, numero = cuenta()
    sale = SALE / "paginas"
    if sale.exists():
        shutil.rmtree(sale, onexc=lambda f, p, _: (Path(p).chmod(0o666), f(p)))
    shutil.copytree(RAIZ / "Web", sale, ignore=shutil.ignore_patterns("Dockerfile", "nginx.conf", "fly.toml", ".dockerignore", "__pycache__"))
    (sale / ".nojekyll").touch()
    git("init", "-q", "-b", "gh-pages", en=sale)
    git("config", "user.name", usuario, en=sale)
    git("config", "user.email", f"{numero}+{usuario}@users.noreply.github.com", en=sale)
    git("add", "-A", en=sale)
    git("commit", "-q", "-m", f"Pagina y juego del navegador\n\n{CREDITO}", en=sale)
    empuja(sale, usuario, "gh-pages")
    sitio = f"repos/{usuario}/latina-sur/pages"
    if subprocess.run([GH, "api", sitio], capture_output=True).returncode:
        gh("api", "-X", "POST", sitio, "-f", "source[branch]=gh-pages", "-f", "source[path]=/")
    print(f"https://{usuario.lower()}.github.io/latina-sur/")
    return 0


if __name__ == "__main__":
    ORDENES = {"osm": osm, "web": web, "direccion": direccion, "repositorio": repositorio, "sube": sube, "paginas": paginas}
    if len(sys.argv) < 2 or sys.argv[1] not in ORDENES:
        raise SystemExit(__doc__)
    raise SystemExit(ORDENES[sys.argv[1]](*sys.argv[2:]))
