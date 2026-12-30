"""Busca los rotulos que se leen en cada toma del trailer y apunta donde estan, fotograma a fotograma.

Uso (con el Python del entorno latinasur-video; no usa la tarjeta grafica):
      python rotulos.py Saved/Rodaje/tomas.json [hilos]

El modelo de video no sabe escribir: donde hay letras deja garabatos. revelado.py usa esta lista para dejar ahi lo rodado en el juego.
El detector es RapidOCR con los modelos de PaddleOCR (Apache 2.0), que vienen en el paquete y trabajan en este PC.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
RODAJE = RAIZ / "Saved" / "Rodaje"
SALE = RODAJE / "rotulos"
ANCHO, ALTO = 1920, 800
PASO = 3                                         # se mira un fotograma de cada tres
MINIMO = 9                                       # letras de menos pixeles de alto no se leen


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    from rapidocr_onnxruntime import RapidOCR
    lista = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    hilos = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    lee = RapidOCR(intra_op_num_threads=hilos, inter_op_num_threads=1)
    SALE.mkdir(parents=True, exist_ok=True)
    for x in lista:
        k, t0 = x["clave"], time.time()
        rollo, f = RODAJE / f"{k}.rgb48", SALE / f"{k}.json"
        if f.exists() and f.stat().st_mtime > rollo.stat().st_mtime:
            continue
        v = np.memmap(rollo, "<u2", "r").reshape(-1, ALTO, ANCHO, 3)[:x["cuadros"]]
        cajas, vistos = {}, {}
        for n in range(0, len(v), PASO):
            im = (v[n] >> 8).astype(np.uint8)[..., ::-1]
            hay, _ = lee(im, use_cls=False)
            aqui = []
            for caja, texto, seguro in hay or []:
                c = np.asarray(caja, float)
                alto = (np.linalg.norm(c[3] - c[0]) + np.linalg.norm(c[2] - c[1])) / 2
                letras = sum(q.isalpha() and q.isascii() for q in texto)
                if alto >= MINIMO and letras >= 2 and letras >= .6 * len(texto.replace(" ", "")) and float(seguro) >= .55:
                    aqui.append(np.round(c, 1).tolist())
                    vistos[texto.upper()] = vistos.get(texto.upper(), 0) + 1
            cajas[n] = aqui
        f.write_text(json.dumps({"cuadros": len(v), "cajas": cajas}), encoding="utf-8")
        mas = ", ".join(f"{t} ({c})" for t, c in sorted(vistos.items(), key=lambda q: -q[1])[:9])
        print(f"{k}: {sum(map(len, cajas.values()))} letreros en {len(cajas)} fotogramas, {time.time() - t0:.0f} s. {mas}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
