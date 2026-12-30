"""Copia al proyecto los maniquies y las armas de las plantillas de Unreal, desde el motor instalado en este PC.

Son de Epic Games y su licencia no deja publicarlos sueltos, asi que el repositorio publico solo lleva la lista (plantillas.csv, con la huella de cada uno).

Uso:  python Herramientas/unreal/plantillas.py [carpeta de Unreal]     copia lo que falte y comprueba las huellas
      python Herramientas/unreal/plantillas.py --apunta [carpeta]      rehace la lista desde lo que hay en Content
"""
from __future__ import annotations

import csv
import hashlib
import os
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
LISTA = Path(__file__).with_suffix(".csv")
MOTOR = Path(os.environ.get("UE_RAIZ", Path.home() / "Epic Games" / "UE_5.9"))
ORIGEN = {"Characters": "Templates/TemplateResources/High/Characters/Content", "Weapons": "Templates/TemplateResources/Standard/Weapons/Content"}


def huella(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def busca(motor: Path, rel: Path) -> Path | None:
    """El fichero del motor que corresponde a Content/<rel>."""
    base = motor / ORIGEN[rel.parts[0]]
    for q in (base / Path(*rel.parts[1:]), base / rel):
        if q.is_file():
            return q
    return next(base.rglob(rel.name), None)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    con = [a for a in sys.argv[1:] if a != "--apunta"]
    motor = Path(con[0]) if con else MOTOR
    if not (motor / "Templates").is_dir():
        print(f"No encuentro Unreal en {motor}. Pasa su carpeta: python plantillas.py \"C:\\...\\UE_5.9\"")
        return 1
    if "--apunta" in sys.argv:
        filas = [(f.relative_to(RAIZ / "Content").as_posix(), huella(f)) for d in ORIGEN for f in sorted((RAIZ / "Content" / d).rglob("*.uasset"))]
        with LISTA.open("w", encoding="utf-8", newline="\n") as s:
            csv.writer(s, lineterminator="\n").writerows([("fichero", "sha256"), *filas])
        print(f"{len(filas)} ficheros apuntados")
        return 0
    copiados, bien, mal = 0, 0, []
    for q in csv.DictReader(LISTA.open(encoding="utf-8")):
        rel = Path(q["fichero"])
        aqui = RAIZ / "Content" / rel
        if not aqui.exists():
            de = busca(motor, rel)
            if de is None:
                mal.append(f"{rel}: no esta en el motor")
                continue
            aqui.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(de, aqui)
            copiados += 1
        if huella(aqui) == q["sha256"]:
            bien += 1
        else:
            mal.append(f"{rel}: no es el de Unreal 5.9.0")
    print(f"{copiados} copiados; {bien} comprobados; {len(mal)} con problemas", *mal, sep="\n")
    return 1 if mal else 0


if __name__ == "__main__":
    raise SystemExit(main())
