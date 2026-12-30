"""Texturas de los vecinos: quita logotipos, cambia los colores de la ropa y el pelo y las deja a un tamano razonable.

Uso:  python -I Herramientas/blender/texturas_personas.py      (despues de personas.py)

Lee los <nombre>.json de Datos/procesados/personas y escribe en tex/ las imagenes y en personas.json que lleva cada material en cada
uno de los dos juegos de colores (a y b). Las imagenes de partida son CC0 (MakeHuman).
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

CARPETA = Path(__file__).resolve().parents[2] / "Datos/procesados/personas"
# (izquierda, arriba, derecha, abajo) en tanto por uno: que trozo es el logotipo y de donde se copia tela limpia
LOGOS = {"male_casualsuit04": [((.47, .08, .65, .26), (-.39, 0))], "male_casualsuit02": [((.47, .08, .65, .26), (-.39, 0))],
         "female_casualsuit01": [((.69, .12, .90, .34), (-.45, 0))], "female_casualsuit02": [((.69, .12, .90, .34), (-.45, 0))],
         "male_casualsuit06": [((.14, .08, .34, .20), (0, .16)), ((.40, .08, .68, .24), (0, .17)), ((.69, .10, .80, .22), (0, .14))]}
# Parte de la textura que es camisa o jersey: se tine sin tocar los vaqueros
CAMISA = {"male_casualsuit04": (0, 0, 1, .40), "male_casualsuit02": (0, 0, 1, .40), "male_casualsuit06": (0, 0, 1, .42), "female_casualsuit01": (0, 0, 1, .42), "male_casualsuit03": (0, .58, 1, 1), "toigo_fisherman_sweater": (0, 0, 1, 1),
          "toigo_basic_tucked_t-shirt": (0, 0, 1, 1), "toigo_shift_dress": (0, 0, 1, 1), "toigo_wool_pants": (0, 0, 1, 1), "male_worksuit01": (0, 0, 1, 1), "male_elegantsuit01": (0, .4, 1, 1), "male_casualsuit05": (0, .22, 1, .55), "jujube_newsboy_cap": (0, 0, 1, 1)}
NEGRO, CASTANO, OSCURO, CANA, RUBIO, COBRE = (34, 29, 27), (92, 62, 42), (56, 40, 31), (165, 162, 158), (164, 124, 78), (120, 62, 36)
# Dos juegos por persona: color del pelo y de cada prenda que se tine (None = como viene)
COLORES = {
    "p01": [(OSCURO, {"male_casualsuit05": (72, 78, 62)})],
    "h01": [(CASTANO, {}), (NEGRO, {})],
    "h02": [(CANA, {"male_casualsuit04": (58, 84, 64)}), (OSCURO, {"male_casualsuit04": (124, 48, 44)})],
    "h03": [(NEGRO, {"male_casualsuit03": None}), (NEGRO, {"male_casualsuit03": (196, 200, 204)})],
    "h04": [(CANA, {}), (CANA, {"male_elegantsuit01": (88, 78, 66)})],
    "h05": [(NEGRO, {"male_worksuit01": (58, 78, 112)}), (NEGRO, {"male_worksuit01": (96, 98, 92)})],
    "h06": [(NEGRO, {"male_casualsuit03": (86, 122, 158)}), (CASTANO, {"male_casualsuit03": (206, 194, 170)})],
    "h07": [(NEGRO, {"male_casualsuit06": (214, 212, 206)}), (NEGRO, {"male_casualsuit06": (54, 60, 72)})],
    "h08": [(CANA, {"male_casualsuit02": (112, 98, 78), "jujube_newsboy_cap": (92, 86, 78)}), (CANA, {"male_casualsuit02": (70, 86, 108), "jujube_newsboy_cap": (60, 60, 64)})],
    "m01": [(CASTANO, {"female_casualsuit01": (208, 160, 76)}), (RUBIO, {"female_casualsuit01": (228, 226, 220)})],
    "m02": [(OSCURO, {"toigo_basic_tucked_t-shirt": (152, 60, 66), "toigo_wool_pants": (52, 56, 66)}), (NEGRO, {"toigo_basic_tucked_t-shirt": (92, 128, 120), "toigo_wool_pants": (120, 108, 92)})],
    "m03": [(COBRE, {}), (CASTANO, {})],
    "m04": [(OSCURO, {"female_casualsuit01": (62, 92, 108)}), (RUBIO, {"female_casualsuit01": (188, 88, 92)})],
    "m05": [(CANA, {"toigo_shift_dress": (74, 88, 122)}), (CANA, {"toigo_shift_dress": (128, 74, 88)})],
    "m06": [(NEGRO, {"toigo_basic_tucked_t-shirt": (226, 188, 92), "toigo_wool_pants": (58, 62, 74)}), (NEGRO, {"toigo_basic_tucked_t-shirt": (228, 226, 220), "toigo_wool_pants": (96, 112, 134)})],
    "m07": [(NEGRO, {"toigo_fisherman_sweater": (214, 204, 184), "toigo_wool_pants": (62, 58, 58)}), (NEGRO, {"toigo_fisherman_sweater": (92, 108, 92), "toigo_wool_pants": (52, 56, 66)})],
    "m08": [(OSCURO, {"toigo_basic_tucked_t-shirt": (224, 218, 208)}), (CANA, {"toigo_basic_tucked_t-shirt": (94, 72, 92)})],
}


def tine(a: np.ndarray, color, caja=(0, 0, 1, 1)) -> np.ndarray:
    """Cambia el color de un trozo conservando su claroscuro."""
    h, w = a.shape[:2]
    k = (slice(int(caja[1] * h), int(caja[3] * h)), slice(int(caja[0] * w), int(caja[2] * w)))
    t = a[k]
    luz = t[..., :3] @ (.3, .59, .11)
    usado = luz[t[..., 3] > 128]
    usado = usado[(usado > 12) & (usado < 250)]
    ref = np.median(usado) if len(usado) else 128
    t[..., :3] = np.clip(np.asarray(color) * np.clip(luz / max(ref, 1), .15, 1.9)[..., None], 0, 255)
    return a


def procesa(ruta: str, tipo: str, pelo, prendas: dict, lado: int, sale: Path) -> bool:
    """Escribe la imagen y dice si tiene partes transparentes."""
    a = np.asarray(Image.open(ruta).convert("RGBA")).astype(float)
    h, w = a.shape[:2]
    que = Path(ruta).parent.name
    for (x0, y0, x1, y1), (dx, dy) in LOGOS.get(que, []) if tipo == "ropa" else []:
        i, j, u, v = int(y0 * h), int(y1 * h), int(x0 * w), int(x1 * w)
        m = np.zeros((j - i, v - u), np.uint8)
        b = max(3, w // 90)
        m[b:-b, b:-b] = 255
        m = np.asarray(Image.fromarray(m).filter(ImageFilter.GaussianBlur(b / 2))).astype(float)[..., None] / 255
        a[i:j, u:v] = a[i:j, u:v] * (1 - m) + a[i + int(dy * h):j + int(dy * h), u + int(dx * w):v + int(dx * w)] * m
    if tipo == "ropa" and prendas.get(que):
        a = tine(a, prendas[que], CAMISA[que])
    if tipo in ("pelo", "cejas") or "beard" in que:
        a = tine(a, np.asarray(pelo) * (.7 if tipo == "cejas" else 1))
    calado = tipo in ("pelo", "cejas", "pestanas") or "beard" in que or (a[..., 3] < 100).mean() > .02 and tipo == "ropa" and "glasses" in que
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if not calado:
        im = im.convert("RGB")
    im.thumbnail((lado, lado), Image.LANCZOS)
    im.save(sale)
    return bool(calado)


def main() -> None:
    (CARPETA / "tex").mkdir(exist_ok=True)
    todo, hechas = {}, {}
    for f in sorted(CARPETA.glob("[phm]??.json")):
        n, d = f.stem, json.loads(f.read_text(encoding="utf-8"))
        lado = 2048 if n[0] == "p" else 1024
        juegos = []
        for k, (pelo, prendas) in enumerate(COLORES[n]):
            mats = {}
            for m, x in d["materiales"].items():
                if not x["color"]:
                    mats[m] = {"tipo": x["tipo"], "color": None}
                    continue
                que = Path(x["color"]).parent.name
                tenido = (tuple(pelo),) if x["tipo"] in ("pelo", "cejas") or "beard" in que else (prendas.get(que),)
                clave = (x["color"], tenido, lado)
                if clave not in hechas:
                    sale = CARPETA / "tex" / f"T_{n}{'ab'[k]}_{m.split('_')[1]}_{x['tipo']}.png"
                    hechas[clave] = (sale.name, procesa(x["color"], x["tipo"], pelo, prendas, lado, sale))
                normal = None
                if x["normal"] and x["tipo"] == "ropa":
                    c = (x["normal"], "n", lado)
                    if c not in hechas:
                        sale = CARPETA / "tex" / f"T_{n}_{m.split('_')[1]}_N.png"
                        im = Image.open(x["normal"]).convert("RGB")
                        im.thumbnail((lado, lado), Image.LANCZOS)
                        im.save(sale)
                        hechas[c] = (sale.name, False)
                    normal = hechas[c][0]
                mats[m] = {"tipo": x["tipo"], "color": hechas[clave][0], "calado": hechas[clave][1], "normal": normal}
            juegos.append(mats)
        todo[n] = {"alto": d["alto"], "juegos": juegos}
    (CARPETA / "personas.json").write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(todo), "personas,", len({v[0] for v in hechas.values()}), "imagenes")


main()
