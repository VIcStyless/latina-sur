"""Pasa a la pagina las capturas del guion `pagina`, sin retocarlas: solo las encoge y las recorta.

Uso (Python del entorno):  fotos_pagina.py        antes:  prueba_guion.py pagina --alto 1080
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
DE, A = RAIZ / "Saved/Capturas/pagina", RAIZ / "Web/img"
# foto de la pagina: captura, tamano, donde cae el centro del recorte (0-1) y que parte de la captura se usa
FOTOS = {
    "portada.webp": ("portada_c", (1920, 1080), (.5, .5), 1),
    "portada-movil.webp": ("portada_c", (900, 1400), (.62, .5), 1),
    "portada.jpg": ("portada_c", (1200, 630), (.5, .45), 1),
    "finat.webp": ("finat_a", (1280, 720), (.5, .5), 1),
    "mercado.webp": ("mercado_c", (1280, 720), (.5, .5), 1),
    "biblioteca.webp": ("biblioteca_a", (1280, 720), (.5, .5), 1),
    "pumptrack.webp": ("pumptrack_e", (1280, 720), (.62, .42), .67),
    "lago.webp": ("lago_b", (1280, 720), (.5, .5), 1),
    "avion.webp": ("avion_c", (1280, 720), (.5, .5), 1),
}


def main() -> int:
    for sale, (captura, (w, h), (cx, cy), parte) in FOTOS.items():
        im = Image.open(DE / f"{captura}.png").convert("RGB")
        k = min(im.width / w, im.height / h) * parte
        a, b = w * k, h * k
        x, y = min(max(cx * im.width - a / 2, 0), im.width - a), min(max(cy * im.height - b / 2, 0), im.height - b)
        im = im.resize((w, h), Image.LANCZOS, (x, y, x + a, y + b))
        im.save(A / sale, quality=84, **({"method": 6} if sale.endswith("webp") else {"progressive": True, "optimize": True}))
        print(f"{sale}: {captura}, {(A / sale).stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
