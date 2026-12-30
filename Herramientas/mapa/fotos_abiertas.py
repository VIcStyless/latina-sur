"""Baja a Referencias/Wikimedia las fotos con licencia abierta tomadas dentro del ambito, con su autor, licencia y sitio.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/fotos_abiertas.py [--solo-indice]

Son para mirar: que color tiene una fachada, como son los toldos o donde esta un quiosco. No van al juego ni al repositorio. Salida:
Referencias/Wikimedia/<foto>.jpg y Referencias/Wikimedia/indice.csv. Solo entran licencias libres (dominio publico, CC0, CC BY y CC BY-SA).
Panoramax solo tiene fotos en el borde de la Casa de Campo, y Mapillary pide una cuenta: por eso no estan aqui.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from osgeo import osr

import comun as c

osr.UseExceptions()
API = "https://commons.wikimedia.org/w/api.php?"
SALE = c.PROYECTO / "Referencias" / "Wikimedia"
LIBRES = re.compile(r"^(cc0|public domain|pd|cc[- ]by(-sa)?[ -]\d)", re.I)


def pide(url: str, veces: int = 8) -> bytes:
    """De una en una y con pausa; si el servidor pide calma (429), espera lo que diga, o cada vez mas."""
    for k in range(veces):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "open-data-client/1.0"}), timeout=40) as f:
                x = f.read()
            if not (url.startswith(API) and b'"error"' in x[:200] and b"busy" in x[:400]):
                return x
        except urllib.error.HTTPError as fallo:
            if k == veces - 1 or fallo.code not in (429, 503):
                raise
            dice = fallo.headers.get("Retry-After", "")
            time.sleep(min(300, int(dice) if dice.isdigit() else 0) + 15 * (k + 1))
        except OSError:
            if k == veces - 1:
                raise
        time.sleep(3 * (k + 1))
    raise OSError(f"no responde: {url[:80]}")


def main() -> int:
    s, d = osr.SpatialReference(), osr.SpatialReference()
    s.ImportFromEPSG(25830), d.ImportFromEPSG(4326)
    for x in (s, d):
        x.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    va, vuelve = osr.CoordinateTransformation(s, d), osr.CoordinateTransformation(d, s)
    celdas = c.celdas()
    x0, y0, x1, y1 = celdas.total_bounds
    sitios: dict[str, tuple] = {}
    for e in np.arange(x0 + 400, x1 + 400, 800):
        for n in np.arange(y0 + 400, y1 + 400, 800):
            lon, lat, _ = va.TransformPoint(float(e), float(n))
            q = {"action": "query", "list": "geosearch", "gscoord": f"{lat:.6f}|{lon:.6f}", "gsradius": 600, "gsnamespace": 6, "gslimit": 500, "format": "json"}
            for f in json.loads(pide(API + urllib.parse.urlencode(q))).get("query", {}).get("geosearch", []):
                sitios[f["title"]] = (f["lat"], f["lon"])
            time.sleep(.3)
    print(f"{len(sitios)} fotos situadas en el ambito", flush=True)
    filas, titulos = [], sorted(sitios)
    for k in range(0, len(titulos), 40):
        q = {"action": "query", "titles": "|".join(titulos[k:k + 40]), "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1280, "format": "json"}
        for p in json.loads(pide(API + urllib.parse.urlencode(q)))["query"]["pages"].values():
            i = (p.get("imageinfo") or [{}])[0]
            m = {a: re.sub(r"<[^>]+>", "", str(b.get("value", ""))).strip() for a, b in i.get("extmetadata", {}).items()}
            if not i.get("mime", "").startswith("image/") or not LIBRES.match(m.get("LicenseShortName", "")):
                continue
            lat, lon = sitios[p["title"]]
            e, n, _ = vuelve.TransformPoint(lon, lat)
            nombre = f"{p['pageid']}_{re.sub(r'[^A-Za-z0-9]+', '_', p['title'][5:].rsplit('.', 1)[0])[:60]}.jpg"
            filas.append({"fichero": nombre, "titulo": p["title"][5:], "autor": m.get("Artist", "")[:120], "licencia": m.get("LicenseShortName", ""), "fecha": m.get("DateTimeOriginal", "")[:19],
                          "e": round(e, 1), "n": round(n, 1), "pagina": i.get("descriptionurl", ""), "descripcion": m.get("ImageDescription", "")[:200].replace("\n", " "), "url": i.get("thumburl") or i.get("url")})
        time.sleep(2)
    SALE.mkdir(parents=True, exist_ok=True)
    with open(SALE / "indice.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(filas[0]))
        w.writeheader()
        w.writerows(sorted(filas, key=lambda x: x["fichero"]))
    print(f"{len(filas)} con licencia libre", flush=True)
    if "--solo-indice" in sys.argv:
        return 0
    bien = 0
    for x in filas:
        destino = SALE / x["fichero"]
        if not destino.exists():
            try:
                b = pide(x["url"], 4)
            except OSError as fallo:
                print(f"  no baja {x['titulo'][:60]}: {fallo}")
                continue
            if b[:2] not in (b"\xff\xd8", b"\x89P"):
                continue
            destino.write_bytes(b)
            time.sleep(1.2)
        bien += 1
    print(f"{bien} fotos en {SALE}, {sum(f.stat().st_size for f in SALE.glob('*.jpg')) / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
