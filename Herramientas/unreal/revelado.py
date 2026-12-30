"""El revelado del trailer: lo que hace que una toma del motor parezca rodada con una camara.

Uso (lo llama trailer.py, con el Python del entorno latinasur-video):
      python revelado.py Saved/Rodaje/tomas.json                        todas las tomas de la lista
      python revelado.py Saved/Rodaje/tomas.json --sin-modelo           solo el acabado de pelicula
      python revelado.py Saved/Rodaje/tomas.json --prueba .45 .6        una lamina por toma para comparar fuerzas, sin guardar video
      python revelado.py Saved/Rodaje/tomas.json --acabado              repite solo el acabado con lo que ya dejo el modelo

Dos pasos. Primero, un modelo de video abierto (FastWan 2.2 TI2V 5B, Apache 2.0) que corre en este PC: a cada rollo se le echa ruido hasta la mitad, mas o menos,
y el modelo lo quita con la luz, la piel, las hojas y el asfalto de un video de verdad. La camara, los edificios y el movimiento son los del juego.
Nadie sale de una persona real: los cuerpos son los del juego. Despues, el acabado: objetivo, halo de las luces, curva de pelicula y grano.
Lo que hace el modelo se guarda en Saved/Rodaje/modelo. Donde hay letras (rotulos.py) se deja lo rodado, y se tapan los emblemas de coche que se inventa (LIMPIA).
Si otro programa esta usando la tarjeta, espera a que acabe: se puede dejar trabajando mientras se juega a otra cosa.
"""
from __future__ import annotations

import ctypes
import gc
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
os.environ["HF_HUB_OFFLINE"] = os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import numpy as np
import torch
import torch.nn.functional as F

RAIZ = Path(__file__).resolve().parents[2]
MODELO = RAIZ / "Saved" / "Video" / "modelos" / "FastWan2.2-TI2V-5B"
RODAJE = RAIZ / "Saved" / "Rodaje"
REVELADO, HECHO = RODAJE / "revelado", RODAJE / "modelo"
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
ANCHO, ALTO, FPS = 1920, 800, 24
CINE = (1536, 640)                               # a lo que trabaja el modelo: multiplos de 32
FUERZA = .45
ESTILO = "Raw unedited footage shot on a full frame cinema camera with vintage lenses, natural light, true to life colours, fine film grain, documentary realism. "
GPU = torch.device("cuda")
# emblemas y letras que el modelo se inventa: por toma, listas de (fotograma, x, y, medio ancho, medio alto) en los pixeles de la toma; entre dos apuntes, en linea recta
LIMPIA: dict[str, list[list[tuple]]] = {
    "sirenas": [                              # emblemas, letras y matricula de los dos coches
        [(0, 1584, 439, 13, 13), (2, 1589, 439, 13, 13), (4, 1591, 437, 13, 13), (7, 1590, 432, 13, 13), (12, 1595, 429, 13, 13), (16, 1603, 426, 13, 13), (23, 1609, 423, 13, 13), (29, 1625, 421, 13, 13), (39, 1647, 427, 13, 13), (49, 1684, 433, 13, 13), (55, 1699, 430, 13, 13), (59, 1713, 428, 13, 13), (62, 1721, 429, 13, 13), (64, 1724, 430, 13, 13)],
        [(0, 1595, 462, 9, 7), (4, 1602, 459, 9, 7), (5, 1586, 456, 9, 7), (12, 1592, 451, 9, 7), (16, 1600, 450, 9, 7), (20, 1602, 448, 9, 7), (23, 1605, 446, 9, 7), (29, 1621, 445, 9, 7), (32, 1629, 448, 9, 7), (39, 1642, 452, 9, 7), (43, 1659, 455, 9, 7), (49, 1680, 459, 9, 7), (55, 1694, 458, 9, 7), (59, 1709, 456, 9, 7), (62, 1717, 457, 9, 7), (64, 1720, 459, 9, 7)],
        [(0, 1497, 447, 22, 8), (2, 1502, 447, 22, 8), (7, 1502, 440, 22, 8), (12, 1504, 437, 22, 8), (16, 1511, 435, 22, 8), (23, 1514, 432, 22, 8), (29, 1528, 431, 22, 8), (32, 1535, 432, 22, 8), (39, 1545, 437, 22, 8), (49, 1577, 442, 22, 8), (55, 1589, 441, 22, 8), (61, 1605, 439, 22, 8), (64, 1611, 442, 22, 8)],
        [(0, 505, 427, 12, 13), (2, 505, 429, 12, 13), (4, 502, 424, 12, 13), (5, 500, 419, 12, 13), (7, 496, 413, 12, 13), (10, 490, 411, 12, 13), (14, 482, 412, 12, 13), (16, 477, 410, 12, 13), (18, 470, 408, 12, 13), (21, 457, 411, 12, 13), (22, 454, 411, 12, 13), (26, 447, 399, 12, 13), (28, 444, 396, 12, 13), (33, 435, 398, 12, 13), (35, 431, 401, 12, 13), (36, 434, 402, 12, 13), (39, 426, 406, 12, 13), (43, 424, 410, 12, 13), (48, 422, 411, 12, 13), (59, 399, 410, 12, 13), (64, 394, 411, 12, 13)],
        [(0, 504, 454, 9, 8), (2, 503, 456, 9, 8), (4, 500, 451, 9, 8), (6, 495, 442, 9, 8), (8, 492, 439, 9, 8), (11, 485, 438, 9, 8), (14, 479, 439, 9, 8), (16, 476, 438, 9, 8), (19, 466, 437, 9, 8), (21, 458, 442, 9, 8), (22, 455, 441, 9, 8), (26, 449, 429, 9, 8), (28, 446, 427, 9, 8), (33, 437, 429, 9, 8), (39, 423, 438, 9, 8), (43, 420, 443, 9, 8), (48, 419, 444, 9, 8), (58, 400, 445, 9, 8), (64, 394, 447, 9, 8)],
        [(0, 508, 488, 24, 17), (2, 507, 490, 24, 17), (7, 497, 475, 24, 17), (10, 491, 473, 24, 17), (14, 483, 476, 24, 17), (16, 480, 475, 24, 17), (19, 470, 476, 24, 17), (21, 461, 481, 24, 17), (22, 458, 481, 24, 17), (26, 453, 469, 24, 17), (28, 451, 468, 24, 17), (33, 441, 471, 24, 17), (39, 425, 483, 24, 17), (43, 423, 488, 24, 17), (48, 421, 490, 24, 17), (56, 406, 494, 24, 17), (64, 395, 498, 24, 17)],
    ],
    "nave": [                                 # el emblema y la matricula de la furgoneta
        [(0, 1056, 411, 12, 10), (3, 1055, 410, 12, 10), (9, 1054, 404, 12, 10), (17, 1057, 404, 12, 10), (23, 1056, 406, 12, 10), (26, 1059, 406, 12, 10), (29, 1060, 407, 12, 10), (38, 1063, 404, 12, 10), (42, 1067, 406, 12, 10), (48, 1076, 412, 12, 10), (52, 1076, 414, 12, 10), (55, 1078, 411, 12, 10), (60, 1083, 410, 12, 10), (64, 1085, 413, 12, 10)],
        [(0, 1054, 434, 20, 9), (9, 1053, 427, 20, 9), (23, 1054, 430, 20, 9), (31, 1059, 432, 20, 9), (39, 1061, 430, 20, 9), (48, 1073, 438, 20, 9), (52, 1074, 440, 20, 9), (55, 1075, 438, 20, 9), (60, 1079, 437, 20, 9), (64, 1081, 440, 20, 9)],
    ],
    "finat": [                                   # el rombo y las letras del porton del coche azul
        [(0, 285, 562, 10, 11), (16, 262, 562, 10, 11), (32, 231, 565, 10, 11), (48, 203, 575, 11, 12), (64, 170, 585, 11, 12), (80, 128, 593, 11, 12), (96, 91, 594, 11, 12), (112, 65, 598, 11, 12)],
        [(0, 333, 566, 17, 9), (16, 314, 565, 17, 9), (32, 290, 569, 17, 9), (48, 265, 578, 18, 9), (64, 236, 588, 18, 9), (80, 198, 595, 18, 9), (96, 165, 597, 18, 9), (112, 144, 599, 18, 9)],
        [(0, 224, 566, 15, 9), (16, 200, 565, 15, 9), (32, 166, 568, 15, 9), (44, 146, 574, 15, 9)],
        [(88, 43, 595, 15, 9), (96, 27, 596, 15, 9), (104, 11, 598, 15, 9), (112, 1, 600, 15, 9)]],
    "taxi": [                                 # el redondel de la parrilla y los garabatos de la matricula
        [(0, 671, 606, 10, 14), (1, 661, 606, 10, 14), (2, 656, 605, 10, 14), (3, 647, 604, 10, 14), (5, 636, 601, 10, 14), (7, 627, 600, 10, 14), (10, 621, 602, 10, 14), (18, 615, 614, 10, 14), (20, 610, 616, 10, 14), (21, 605, 617, 10, 14), (23, 589, 618, 10, 14), (25, 567, 616, 10, 14), (29, 532, 613, 10, 14), (31, 519, 612, 10, 14), (33, 511, 612, 10, 14), (36, 505, 616, 10, 14), (38, 505, 620, 10, 14), (43, 517, 631, 10, 14), (46, 519, 635, 10, 14), (53, 506, 641, 10, 14), (60, 503, 647, 10, 14), (64, 500, 656, 10, 14)],
        [(0, 650, 685, 33, 14), (1, 641, 684, 33, 14), (4, 620, 680, 33, 14), (7, 605, 678, 33, 14), (10, 598, 680, 33, 14), (18, 593, 694, 33, 14), (20, 588, 696, 33, 14), (21, 582, 697, 33, 14), (22, 574, 697, 33, 14), (25, 545, 695, 33, 14), (27, 529, 693, 33, 14), (29, 515, 692, 33, 14), (30, 510, 692, 33, 14), (33, 499, 693, 33, 14), (36, 494, 697, 33, 14), (38, 494, 702, 33, 14), (45, 506, 717, 33, 14), (48, 502, 721, 33, 14), (52, 494, 726, 33, 14), (60, 489, 735, 33, 14), (64, 485, 745, 33, 14)]],
    "lluvia": [                               # los garabatos de la matricula y el emblema del porton
        [(0, 1261, 535, 32, 10), (4, 1263, 534, 32, 10), (8, 1262, 531, 32, 10), (10, 1261, 530, 32, 10), (17, 1265, 530, 32, 10), (22, 1265, 530, 32, 10), (24, 1266, 529, 32, 10), (31, 1275, 531, 32, 10), (38, 1279, 535, 32, 10), (42, 1286, 536, 32, 10), (46, 1294, 540, 32, 10), (49, 1300, 540, 32, 10), (57, 1308, 540, 32, 10), (61, 1315, 540, 32, 10), (63, 1318, 541, 32, 10), (69, 1321, 542, 32, 10), (73, 1323, 539, 32, 10), (76, 1325, 539, 32, 10), (80, 1330, 542, 32, 10), (85, 1332, 543, 32, 10), (96, 1343, 536, 32, 10), (102, 1347, 538, 32, 10), (112, 1358, 538, 32, 10)],
        [(0, 1267, 490, 11, 13), (4, 1269, 489, 11, 13), (8, 1268, 486, 11, 13), (10, 1267, 485, 11, 13), (17, 1271, 485, 11, 13), (22, 1271, 485, 11, 13), (24, 1272, 484, 11, 13), (31, 1281, 486, 11, 13), (38, 1285, 490, 11, 13), (42, 1292, 491, 11, 13), (46, 1300, 495, 11, 13), (49, 1306, 495, 11, 13), (57, 1314, 495, 11, 13), (61, 1321, 495, 11, 13), (63, 1324, 496, 11, 13), (69, 1327, 497, 11, 13), (73, 1329, 494, 11, 13), (76, 1331, 494, 11, 13), (80, 1336, 497, 11, 13), (85, 1338, 498, 11, 13), (96, 1349, 491, 11, 13), (102, 1353, 493, 11, 13), (112, 1364, 493, 11, 13)]],
    "colegio": [                              # la parrilla y la matricula del coche aparcado
        [(0, 1363, 723, 6, 8), (5, 1359, 722, 6, 8), (21, 1337, 720, 6, 8), (28, 1330, 722, 6, 8), (31, 1325, 722, 6, 8), (38, 1317, 726, 6, 8), (47, 1310, 730, 6, 8), (52, 1304, 731, 6, 8), (64, 1300, 736, 6, 8)],
        [(0, 1354, 754, 15, 11), (4, 1352, 753, 15, 11), (8, 1345, 752, 15, 11), (26, 1323, 752, 15, 11), (38, 1308, 759, 15, 11), (47, 1302, 762, 15, 11), (52, 1296, 764, 15, 11), (64, 1287, 767, 15, 11)]],
    "coche_noche": [                          # el emblema del porton y las letras de su esquina
        [(0, 889, 688, 17, 15), (1, 893, 685, 17, 15), (4, 856, 677, 17, 15), (5, 847, 675, 17, 15), (7, 832, 673, 17, 15), (9, 824, 674, 17, 15), (12, 821, 676, 17, 15), (15, 823, 679, 17, 15), (20, 833, 680, 17, 15), (23, 841, 681, 17, 15), (32, 869, 686, 17, 15), (35, 876, 688, 17, 15), (40, 884, 693, 17, 15)],
        [(0, 1052, 736, 24, 8), (1, 1042, 736, 24, 8), (2, 1030, 736, 24, 8), (3, 1023, 735, 24, 8), (5, 1001, 732, 24, 8), (6, 993, 732, 24, 8), (9, 983, 736, 24, 8), (11, 980, 739, 24, 8), (13, 980, 742, 24, 8), (15, 982, 743, 24, 8), (18, 989, 742, 24, 8), (22, 1000, 745, 24, 8), (32, 1040, 753, 24, 8), (40, 1060, 761, 24, 8)]],
}
# lo que el modelo cambia y tiene que quedar como en el juego, con la luz de la toma: mismos apuntes que LIMPIA
DE_LADO = {"nave"}                            # la mancha se rellena con lo que tiene a los lados: una parrilla estrecha entre chapas claras
VUELVE: dict[str, list[list[tuple]]] = {
    "colegio": [[(0, 695, 246, 40, 26), (4, 693, 246, 40, 26), (30, 678, 243, 40, 26), (60, 668, 246, 40, 26), (64, 667, 246, 40, 26)]],                 # el escudo inventado del colegio
    "viaducto": [[(0, 1110, 209, 21, 19), (33, 1096, 188, 21, 19), (54, 1089, 178, 21, 19), (64, 1088, 175, 21, 19)]],                          # el letrero de la torre de la estacion
    "coche_noche": [[(0, 921, 763, 63, 18), (1, 902, 762, 63, 18), (2, 889, 759, 63, 18), (3, 876, 757, 63, 18), (6, 847, 751, 63, 18), (7, 841, 750, 63, 18), (9, 834, 752, 63, 18), (11, 831, 753, 63, 18), (15, 834, 756, 63, 18), (20, 844, 758, 63, 18), (24, 854, 761, 63, 18), (32, 879, 767, 63, 18), (37, 890, 772, 63, 18), (40, 893, 772, 63, 18)]],       # la matricula, en blanco
}


def ocupada() -> str:
    """Quien tiene la tarjeta ahora, aparte de este programa: algo a pantalla completa, o carga y memoria de otros."""
    carga, llena = [], []
    for _ in range(4):
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
        a, b = (float(q) for q in r.stdout.strip().split(",")) if not r.returncode else (0, 0)
        carga.append(a)
        llena.append(b)
        time.sleep(.8)
    ajena = min(llena) - torch.cuda.memory_reserved() / 2 ** 20
    estado = ctypes.c_int(0)
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(estado))              # 2 y 3: hay un juego o un video a pantalla completa
    if estado.value in (2, 3):
        return "hay algo a pantalla completa"
    if sum(carga) / len(carga) >= 18 or ajena >= 3000:                                    # el escritorio, con sus programas, no llega
        return f"otro programa la usa al {sum(carga) / len(carga):.0f} %, con {ajena / 1024:.1f} GB"
    return ""


def espera_hueco(suelta=None) -> None:
    """No quita la tarjeta a quien la este usando: espera sin ocupar memoria, y no sigue hasta que lleva un minuto libre."""
    time.sleep(1.5)
    quien = ocupada()
    if not quien:
        return
    if suelta:
        suelta()
    print(f"{time.strftime('%H:%M:%S')} se espera: {quien}", flush=True)
    calma = 0
    while calma < 3:
        time.sleep(20)
        calma = 0 if ocupada() else calma + 1
    print(f"{time.strftime('%H:%M:%S')} la tarjeta esta libre", flush=True)


# --- Modelo de video ------------------------------------------------------------------------------------------------

def textos(lista) -> dict[str, torch.Tensor]:
    """Lo que se ve en cada toma, en el idioma del modelo. Se calcula una vez, en el procesador, y se guarda."""
    f = RODAJE / "textos.pt"
    hay = torch.load(f) if f.exists() else {}
    faltan = sorted({ESTILO + x["que"] for x in lista} - set(hay))
    if faltan:
        from transformers import AutoTokenizer, UMT5EncoderModel
        t0 = time.time()
        parte = AutoTokenizer.from_pretrained(MODELO / "tokenizer")
        red = UMT5EncoderModel.from_pretrained(MODELO / "text_encoder", dtype=torch.bfloat16, low_cpu_mem_usage=True).eval()
        for q in faltan:
            e = parte(q, padding="longest", truncation=True, max_length=512, return_tensors="pt")
            with torch.no_grad():
                v = red(e.input_ids, e.attention_mask).last_hidden_state[0]
            hay[q] = F.pad(v, (0, 0, 0, 512 - len(v)))[None]
        del red
        gc.collect()
        torch.save(hay, f)
        print(f"textos: {len(faltan)} en {time.time() - t0:.0f} s", flush=True)
    return {x["clave"]: hay[ESTILO + x["que"]] for x in lista}


class Modelo:
    def __init__(self):
        from diffusers import AutoencoderKLWan, WanTransformer3DModel
        self.red = WanTransformer3DModel.from_pretrained(MODELO / "transformer", torch_dtype=torch.bfloat16, low_cpu_mem_usage=True).eval()
        self.red.enable_layerwise_casting(storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.bfloat16)
        self.vae = AutoencoderKLWan.from_pretrained(MODELO / "vae", torch_dtype=torch.bfloat16, low_cpu_mem_usage=True).eval()
        self.vae.enable_tiling(640, 512, 640, 448)            # a lo alto, de una vez: con los trozos de fabrica repite el doble
        c = self.vae.config
        self.media = torch.tensor(c.latents_mean).view(1, -1, 1, 1, 1).to(GPU, torch.float32)
        self.desvio = torch.tensor(c.latents_std).view(1, -1, 1, 1, 1).to(GPU, torch.float32)

    def suelta(self) -> None:
        self.red.to("cpu")
        self.vae.to("cpu")
        torch.cuda.empty_cache()

    @torch.no_grad()
    def comprime(self, v: torch.Tensor) -> torch.Tensor:
        self.vae.to(GPU)
        z = self.vae.encode(v.to(GPU, torch.bfloat16)).latent_dist.mode().float()
        return (z - self.media) / self.desvio

    @torch.no_grad()
    def retoca(self, z: torch.Tensor, texto: torch.Tensor, fuerza: float, semilla: int) -> torch.Tensor:
        """Echa ruido hasta 'fuerza' y lo quita en dos o tres pasos."""
        self.vae.to("cpu")
        torch.cuda.empty_cache()
        self.red.to(GPU)
        r = torch.Generator(GPU).manual_seed(semilla)
        pasos = [fuerza, fuerza * .62] if fuerza < .62 else [fuerza, fuerza * .7, fuerza * .4]
        limpio, texto = z, texto.to(GPU, torch.bfloat16)
        for s in pasos:
            x = (1 - s) * limpio + s * torch.randn(z.shape, generator=r, device=GPU)
            v = self.red(x.to(torch.bfloat16), torch.tensor([s * 1000.], device=GPU), texto, return_dict=False)[0].float()
            limpio = x - s * v
        return limpio

    @torch.no_grad()
    def descomprime(self, z: torch.Tensor) -> torch.Tensor:
        self.red.to("cpu")
        torch.cuda.empty_cache()
        self.vae.to(GPU)
        return self.vae.decode((z * self.desvio + self.media).to(torch.bfloat16), return_dict=False)[0].float().clamp(-1, 1).cpu()


# --- Acabado --------------------------------------------------------------------------------------------------------

def borroso(x: torch.Tensor, s: float, alto: float | None = None) -> torch.Tensor:
    """Desenfoque gaussiano separable de (N, C, H, W). Con `alto`, otro radio en vertical."""
    c = x.shape[1]
    for de_lado, r in ((True, s), (False, alto or s)):
        k = max(1, int(round(r * 3)))
        g = torch.exp(-torch.arange(-k, k + 1, device=x.device, dtype=x.dtype) ** 2 / (2 * r * r))
        g = g / g.sum()
        x = F.conv2d(F.pad(x, (k, k, 0, 0) if de_lado else (0, 0, k, k), mode="replicate"), g.view(*((1, 1, 1, -1) if de_lado else (1, 1, -1, 1))).expand(c, 1, -1, -1), groups=c)
    return x


def suave(x: torch.Tensor, s: float) -> torch.Tensor:
    """Lo mismo para radios grandes: se hace en pequeno."""
    e = max(1, int(s // 4))
    h, w = x.shape[-2:]
    return F.interpolate(borroso(F.interpolate(x, size=(max(2, h // e), max(2, w // e)), mode="area"), s / e), size=(h, w), mode="bicubic", align_corners=False)


class Acabado:
    """Objetivo, halo, curva y grano. Trabaja con fotogramas (N, 3, H, W) entre 0 y 1."""

    def __init__(self, semilla: int):
        y, x = torch.meshgrid(torch.linspace(-1, 1, ALTO, device=GPU), torch.linspace(-1, 1, ANCHO, device=GPU), indexing="ij")
        self.malla = torch.stack([x, y], -1)[None]
        self.r2 = (x ** 2 + (y * ALTO / ANCHO) ** 2)[None, ..., None]
        self.r = torch.Generator(GPU).manual_seed(semilla)
        self.fase = np.random.default_rng(semilla).uniform(0, 6.28, 6)

    def __call__(self, v: torch.Tensor, t0: int) -> torch.Tensor:
        n = len(v)
        # el objetivo: algo de barril, los bordes de color por fuera y el fotograma que baila una fraccion de pixel
        t = torch.arange(t0, t0 + n, device=GPU, dtype=torch.float32)[:, None, None]
        baile = torch.stack([(torch.sin(t * .9 + self.fase[0]) + .6 * torch.sin(t * 2.3 + self.fase[1])) * .22 / ANCHO, (torch.sin(t * 1.1 + self.fase[2]) + .6 * torch.sin(t * 2.7 + self.fase[3])) * .28 / ALTO], -1) * 2
        sale = []
        for k, tinte in enumerate((1.0007, 1.0, .9993)):
            m = self.malla * (.988 + .012 * self.r2) * tinte + baile.view(n, 1, 1, 2)
            sale.append(F.grid_sample(v[:, k:k + 1], m.expand(n, -1, -1, -1), mode="bicubic", padding_mode="border", align_corners=True))
        x = torch.cat(sale, 1).clamp(0, 1) ** 2.2
        # las luces fuertes se derraman: un poco en blanco y, por la base de la pelicula, en rojo
        brilla = (x - .55).clamp(min=0)
        x = x + .10 * suave(brilla, 38) + suave(brilla, 9) * torch.tensor([.17, .045, .012], device=GPU).view(1, 3, 1, 1)
        x = x * (1 - .20 * self.r2.permute(0, 3, 1, 2))
        x = x.clamp(0) ** (1 / 2.2)
        # curva: negros que no llegan a cero y blancos que no se cortan; los verdes del motor, mas apagados
        gris = (x * torch.tensor([.26, .66, .08], device=GPU).view(1, 3, 1, 1)).sum(1, keepdim=True)
        verde = (x[:, 1:2] - torch.maximum(x[:, 0:1], x[:, 2:3])).clamp(min=0)
        x = gris + (x - gris) * (.93 - 1.1 * verde)
        x = x + torch.cat([verde * .22, -verde * .06, -verde * .05], 1)
        x = x + .022 * torch.sin((x.clamp(0, 1) - .46) * 6.2832)
        x = .020 + .960 * x
        x = torch.where(x > .82, .82 + .18 * torch.tanh((x - .82) / .18), x)
        sombra, claro = (1 - gris).clamp(0, 1) ** 3, gris.clamp(0, 1) ** 2
        x = x + sombra * torch.tensor([-.006, .001, .007], device=GPU).view(1, 3, 1, 1) + claro * torch.tensor([.010, .003, -.010], device=GPU).view(1, 3, 1, 1)
        # grano: casi todo en la luz, algo en el color, mas en los medios tonos
        g = torch.randn((n, 4, ALTO, ANCHO), generator=self.r, device=GPU)
        g = borroso(g, .62) * 2.1
        x = x + (g[:, :1] * .75 + g[:, 1:] * .35) * (.004 + .009 * (gris * (1 - gris) * 4).clamp(0, 1))
        return x.clamp(0, 1)


def rollo(clave: str, cuantos: int) -> np.ndarray:
    v = np.memmap(RODAJE / f"{clave}.rgb48", "<u2", "r").reshape(-1, ALTO, ANCHO, 3)
    if len(v) < cuantos:
        cuantos = (len(v) - 1) // 4 * 4 + 1
        print(f"{clave}: el rollo es corto, se usan {cuantos} fotogramas", flush=True)
    return v[:cuantos]


def a_pequeno(v: np.ndarray) -> torch.Tensor:
    """El rollo a la medida del modelo, entre -1 y 1: (1, 3, T, H, W)."""
    p = []
    for k in range(0, len(v), 16):
        x = torch.from_numpy(v[k:k + 16].astype(np.float32)).to(GPU).permute(0, 3, 1, 2) / 65535
        p.append(F.interpolate(x, size=CINE[::-1], mode="bicubic", antialias=True, align_corners=False).clamp(0, 1).cpu())
    return (torch.cat(p) * 2 - 1).permute(1, 0, 2, 3)[None]


class Letras:
    """Donde se lee algo en cada fotograma, y donde hay que tapar un emblema."""

    def __init__(self, clave: str, n: int):
        import cv2
        self.m = self.tapa = self.vuelve = None
        self.alto = .8 if clave in DE_LADO else None
        f = RODAJE / "rotulos" / f"{clave}.json"
        cajas = {int(q): c for q, c in json.loads(f.read_text(encoding="utf-8"))["cajas"].items()} if f.exists() else {}
        # lo que solo se ve una vez no es un letrero: son ventanas o ramas que lo parecen
        centro = {q: [np.mean(b, 0) for b in c] for q, c in cajas.items()}
        cajas = {q: [b for b, p in zip(c, centro[q]) if sum(any(np.hypot(*(p - o)) < 90 for o in centro[s]) for s in centro if s != q and abs(s - q) <= 12) >= 2] for q, c in cajas.items()}
        if any(cajas.values()):
            una = {}
            for q, c in cajas.items():
                p = np.zeros((ALTO // 2, ANCHO // 2), np.float32)
                for caja in c:
                    b = np.asarray(caja, np.float32)
                    alto = (np.linalg.norm(b[3] - b[0]) + np.linalg.norm(b[2] - b[1])) / 2
                    e = np.zeros_like(p)
                    cv2.fillPoly(e, [np.round(b / 2 * 8).astype(np.int32)], 1.0, shift=3)
                    d = max(1, int(round(alto * .22)))
                    e = cv2.dilate(e, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * d + 1, 2 * d + 1)))
                    p = np.maximum(p, cv2.GaussianBlur(e, (0, 0), max(1., alto * .07)))
                una[q] = p
            # una caja que falta un momento no hace parpadear el letrero: valen tambien las de los fotogramas vecinos
            m = np.zeros((n, ALTO // 2, ANCHO // 2), np.float32)
            for t in range(n):
                for q, p in una.items():
                    peso = min(1., max(0., (7 - abs(t - q)) / 4))
                    if peso:
                        np.maximum(m[t], peso * p, out=m[t])
            self.m = torch.from_numpy(m)[:, None]
        self.tapa, self.vuelve = (self._pistas(d[clave], n, d is VUELVE) if d.get(clave) else None for d in (LIMPIA, VUELVE))

    @staticmethod
    def _pistas(pistas: list, n: int, recta: bool) -> torch.Tensor:
        """Mancha de borde suave que sigue los apuntes de cada pista: redonda, o recta como un letrero."""
        y, z = np.mgrid[0:ALTO, 0:ANCHO].astype(np.float32)
        t = np.zeros((n, ALTO, ANCHO), np.float32)
        for pista in pistas:
            c = np.array(pista, np.float32)
            for q in range(int(c[0, 0]), min(n, int(c[-1, 0]) + 1)):
                px, py, a, b = (np.interp(q, c[:, 0], c[:, h]) for h in range(1, 5))
                mancha = 5 - 4 * np.maximum(np.abs(z - px) / a, np.abs(y - py) / b) if recta else 1.6 - ((z - px) / a) ** 2 - ((y - py) / b) ** 2
                t[q] = np.maximum(t[q], np.clip(mancha, 0, 1))
        return torch.from_numpy(t)[:, None]

    def __call__(self, original: torch.Tensor, g: torch.Tensor, de: int) -> torch.Tensor:
        a = de + len(g)
        if self.tapa is not None and self.tapa[de:a].any():
            m = self.tapa[de:a].to(g.device)
            fuera, peso = g * (1 - m), 1 - m
            lleno = sum(borroso(fuera, s, self.alto) / (borroso(peso, s, self.alto) + 1e-3) for s in (6., 12.)) / 2          # la chapa de alrededor
            g = g + m * (lleno - g)
        if self.vuelve is not None and self.vuelve[de:a].any():
            m = self.vuelve[de:a].to(g.device)
            luz = (borroso(g * (1 - m), 9) / (borroso(original * (1 - m), 9) + 1e-3)).clamp(.5, 1.9)     # la que hay justo alrededor
            g = g + m * ((original * luz).clamp(0, 1) - g)
        if self.m is not None and self.m[de:a].any():
            m = F.interpolate(self.m[de:a].to(g.device), size=(ALTO, ANCHO), mode="bilinear", align_corners=False)
            luz = (suave(g * m, 24) / (suave(original * m, 24) + 1e-3)).clamp(.55, 1.8)                # las letras del juego, con la luz de lo retocado
            alto, blanca = original.amax(1, keepdim=True), 1.12 * luz.amax(1, keepdim=True)            # y lo blanco, blanco: el tinte es solo para lo que ya tiene color
            color = (((alto - original.amin(1, keepdim=True)) / (alto + 1e-3) - .12) / .25).clamp(0, 1)
            g = g + m * ((original * (blanca + color * (luz - blanca))).clamp(0, 1) - g)
        return g.clamp(0, 1)


def junta(original: torch.Tensor, nuevo: torch.Tensor) -> torch.Tensor:
    """Pone sobre la toma lo del modelo: la luz general es la del rollo; las texturas, las del modelo, y del rollo vuelven los bordes finos que coinciden."""
    g = F.interpolate(nuevo, size=(ALTO, ANCHO), mode="bicubic", align_corners=False).clamp(0, 1)
    g = g + .75 * (suave(original, 46) - suave(g, 46))
    fino, suyo = original - borroso(original, 1.6), g - borroso(g, 1.6)
    igual = torch.exp(-((borroso(original, 3) - borroso(g, 3)).abs().mean(1, keepdim=True) / .05) ** 2)
    return (g + igual * (.55 * fino - .1 * suyo)).clamp(0, 1)


def escribe(clave: str) -> subprocess.Popen:
    REVELADO.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-video_size", f"{ANCHO}x{ALTO}", "-framerate", str(FPS), "-i", "-",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "fast", "-crf", "9", "-pix_fmt", "yuv422p10le", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                             str(REVELADO / f"{clave}.a_medias.mkv")], stdin=subprocess.PIPE)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    lista = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    prueba, acabado = "--prueba" in sys.argv, "--acabado" in sys.argv
    con_modelo = "--sin-modelo" not in sys.argv
    fuerzas = [float(x) for x in sys.argv[sys.argv.index("--prueba") + 1:]] if prueba else [None]
    HECHO.mkdir(parents=True, exist_ok=True)

    def hecho(k: str) -> bool:
        return (HECHO / f"{k}.npy").exists() and (HECHO / f"{k}.npy").stat().st_mtime > (RODAJE / f"{k}.rgb48").stat().st_mtime

    faltan = [x for x in lista if con_modelo and (prueba or not hecho(x["clave"]))]
    if acabado and faltan:
        print("el modelo no ha pasado por", ", ".join(x["clave"] for x in faltan))
        return 1
    espera_hueco()
    frases = textos(faltan) if faltan else {}
    modelo = Modelo() if faltan else None
    for n, x in enumerate(lista):
        k, t0 = x["clave"], time.time()
        listo = REVELADO / f"{k}.mkv"
        if con_modelo and not prueba and not acabado and x not in faltan and listo.exists() and listo.stat().st_mtime > (HECHO / f"{k}.npy").stat().st_mtime:
            continue                             # ya estaba entera
        v = rollo(k, x["cuadros"])
        tiras, tiempos, letras = [], [], Letras(k, len(v))
        for f in fuerzas:
            nuevo = None
            if x in faltan:
                espera_hueco(modelo.suelta)
                t0 = time.time() if not tiempos else t0
                q0 = time.time()
                z = modelo.comprime(a_pequeno(v))
                q1 = time.time()
                z = modelo.retoca(z, frases[k], f or x.get("fuerza") or FUERZA, 1976 + n)
                q2 = time.time()
                nuevo = modelo.descomprime(z)[0].permute(1, 0, 2, 3) * .5 + .5
                modelo.vae.to("cpu")
                torch.cuda.empty_cache()
                tiempos.append(f"{q1 - q0:.0f} + {q2 - q1:.0f} + {time.time() - q2:.0f}")
                if not prueba:
                    np.save(HECHO / f"{k}.a_medias.npy", (nuevo * 65535 + .5).to(torch.int32).numpy().astype("<u2"))
                    (HECHO / f"{k}.a_medias.npy").replace(HECHO / f"{k}.npy")
            elif con_modelo:
                nuevo = np.load(HECHO / f"{k}.npy", mmap_mode="r")
            pule, sale = Acabado(n), None if prueba else escribe(k)
            for q in range(0, len(v), 4):
                if prueba and not q <= len(v) // 2 < q + 4:
                    continue
                o = torch.from_numpy(v[q:q + 4].astype(np.float32)).to(GPU).permute(0, 3, 1, 2) / 65535
                y = o
                if nuevo is not None:
                    g = nuevo[q:q + 4]
                    g = torch.from_numpy(g.astype(np.float32)).to(GPU) / 65535 if isinstance(g, np.ndarray) else g.to(GPU)
                    y = letras(o, junta(o, g), q)
                y = pule(y, q)
                if prueba:
                    tiras += ([o[0]] if not tiras else []) + [y[0]]
                else:
                    sale.stdin.write((y.permute(0, 2, 3, 1) * 65535 + .5).to(torch.int32).cpu().numpy().astype("<u2").tobytes())
            if sale:
                sale.stdin.close()
                if sale.wait():
                    return 1
                (REVELADO / f"{k}.a_medias.mkv").replace(listo)
        if prueba:
            from PIL import Image
            im = torch.cat(tiras, 1).permute(1, 2, 0).mul(255).byte().cpu().numpy()
            Image.fromarray(im).save(RODAJE / f"prueba_{k}.png")
        print(f"{time.strftime('%H:%M:%S')} {k}: {len(v)} fotogramas en {time.time() - t0:.0f} s ({'; '.join(tiempos)}), memoria {(torch.cuda.max_memory_allocated() if torch.cuda.is_initialized() else 0) / 1e9:.1f} GB", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
