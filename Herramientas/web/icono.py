"""Dibuja el icono propio del juego (toldo, placa y un águila hecha con cuatro trazos) y la imagen para compartir la página.
Uso: python Herramientas/web/icono.py"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
P = Path(__file__).resolve().parents[2]
SALE = P / "Web" / "img"
AZUL, NOCHE, CREMA, VERDE, AMARILLO = "#17356F", "#14202B", "#F6F1E6", "#1A6A46", "#F2B632"


def icono(lado: int, margen: float = 0) -> Image.Image:
    n = 1024
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n, n), 0 if margen else 210, fill=NOCHE)
    m = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((92, 250, 932, 904), 60, fill=AZUL)
    d.rounded_rectangle((116, 274, 908, 880), 44, outline=CREMA, width=16)
    # el toldo: siete franjas que se abren hacia abajo, con su remate redondo
    for k in range(7):
        a, b = 70 + k * 884 / 7, 70 + (k + 1) * 884 / 7
        a2, b2 = 150 + k * 724 / 7, 150 + (k + 1) * 724 / 7
        c = VERDE if k % 2 == 0 else CREMA
        d.polygon([(a2, 112), (b2, 112), (b, 300), (a, 300)], fill=c)
        d.pieslice((a, 300 - (b - a) / 2, b, 300 + (b - a) / 2), 0, 180, fill=c)
    # el águila, con las alas abiertas
    ala = [(512, 560), (440, 500), (330, 470), (180, 486), (250, 520), (222, 540), (300, 560), (280, 588), (356, 596), (344, 628), (420, 622), (470, 668)]
    esp = [(1024 - x, y) for x, y in reversed(ala)]
    d.polygon(ala + [(454, 790), (512, 760)] + [(570, 790)] + esp, fill=CREMA)
    d.polygon([(478, 566), (484, 498), (512, 470), (546, 476), (574, 506), (548, 512), (546, 566)], fill=CREMA)
    d.polygon([(546, 478), (584, 508), (552, 514)], fill=AMARILLO)
    d.ellipse((524, 488, 536, 500), fill=NOCHE)
    if margen:
        q = int(n * (1 - 2 * margen))
        m = m.resize((q, q), Image.LANCZOS)
        im.alpha_composite(m, ((n - q) // 2, (n - q) // 2))
    else:
        im.alpha_composite(m)
    return im.resize((lado, lado), Image.LANCZOS)


def main() -> None:
    SALE.mkdir(parents=True, exist_ok=True)
    for l in (32, 192, 512):
        icono(l).save(SALE / f"icono-{l}.png", optimize=True)
    icono(512, .11).convert("RGB").save(SALE / "icono-lleno-512.png", optimize=True)
    icono(180, .06).convert("RGB").save(SALE / "icono-apple.png", optimize=True)
    print("iconos en", SALE)


if __name__ == "__main__":
    main()
