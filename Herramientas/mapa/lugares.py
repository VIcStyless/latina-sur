"""Donde empieza cada encargo, las tiendas, los azulejos y las rutas de los trabajos, sobre calles y caminos reales.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/lugares.py

La historia es inventada; los sitios, no. Cada lugar se da por su cruce de calles o por su coordenada y se lleva a la acera o al carril
mas cercano. Las alturas salen del suelo del mapa. Salida, en Content/LatinaSur/Generado/Datos: lugares.csv (clave;nombre;x;y;z;giro)
y rutas.csv (clave;x y z;x y z;...), en cm del juego.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio.features
import rasterio.transform
import shapely
from scipy import ndimage

import aerodromo
import cercanias
import comun as c
import malla_suelo as ms
import viaducto
from clases_suelo import CLASES

SALE = (c.PROYECTO / "Content/LatinaSur/Generado/Datos/calles.csv").parent
A = lambda x, y: (aerodromo.E + x, aerodromo.N + y)      # metros del aerodromo
CALZADA = [CLASES.index(x) for x in ("calzada", "asfalto")]

_ejes = None


def calle(nombre: str):
    global _ejes
    if _ejes is None:
        g = gpd.read_file(c.PROCESADOS / "calles.gpkg", layer="ejes")
        _ejes = {n: shapely.union_all(shapely.force_2d(x.geometry.values)) for n, x in g.groupby("nombre")}
    casan = [n for n in _ejes if n.endswith(nombre)]
    if not casan:
        raise KeyError(f"No hay ninguna calle que acabe en {nombre!r}")
    return _ejes[min(casan, key=len)]


def cruce(a: str, b: str, al_lado: float = 0) -> tuple[float, float]:
    """Donde se encuentran dos calles; al_lado, metros por la primera hacia su centro."""
    p = shapely.get_coordinates(shapely.shortest_line(calle(a), calle(b))).mean(0)
    if al_lado:
        q = shapely.get_coordinates(shapely.centroid(calle(a)))[0]
        d = q - p
        p = shapely.get_coordinates(shapely.shortest_line(calle(a), shapely.Point(p + d / np.linalg.norm(d) * al_lado)))[0]
    return tuple(p)


def de_la_calle(clases) -> np.ndarray:
    """Donde se llega andando desde la calzada sin saltar tapias, vallas ni setos: fuera quedan los jardines y patios cerrados."""
    import pyogrio
    a = clases.m[0].astype(np.uint8)
    caja = rasterio.transform.array_bounds(*a.shape, clases.t)
    g = [shapely.force_2d(gpd.read_file(c.PROCESADOS / "cerramientos.gpkg", layer=k, bbox=caja).geometry.values) for k in pyogrio.list_layers(c.PROCESADOS / "cerramientos.gpkg")[:, 0]]
    r = rasterio.features.rasterize(list(np.concatenate(g)), a.shape, transform=clases.t, all_touched=True, dtype=np.uint8).astype(bool)
    r |= np.isin(a, [CLASES.index(k) for k in ("edificio", "agua", "fuera")])
    zona, n = ndimage.label(~r)
    calzada = np.bincount(zona[a == CLASES.index("calzada")], minlength=n + 1)
    calzada[0] = 0
    return zona == calzada.argmax()


def lugares() -> list:
    """(clave, nombre, (este, norte), giro o hacia que calle, donde vale)"""
    ap = aerodromo.EJE
    return [
        ("taller", "Talleres Galán", (434381.4, 4469759.4), 11, "pie"), ("mercado", "Mercado de Las Águilas", (434767.6, 4469955.2), -62, "pie"),
        ("mercado_carga", "Muelle del mercado", cruce("Rafael Finat", "José de Cadalso", 45), 0, "coche"),
        ("cuadro1", "Cuadro eléctrico", cruce("Rafael Finat", "Blas Cabrera", 12), 0, "pie"), ("cuadro2", "Cuadro eléctrico", cruce("José de Cadalso", "Blas Cabrera", 14), 0, "pie"),
        ("cuadro3", "Cuadro eléctrico", (434720.0, 4469930.0), 0, "pie"),
        ("plaza", "Plaza Aluche", (435147.2, 4470840.8), 156, "pie"), ("plaza_coche", "Aparcamiento", (435135.0, 4470815.0), 0, "coche"),
        ("aerodromo_calle", "Entrada del aeródromo", (433930.0, 4469830.0), 0, "coche"), ("aerodromo", "Aeródromo de Cuatro Vientos", A(1440, 592), 200, "pie"),
        ("aerodromo_vuelos", "Escuela de vuelo", A(1530, 585), 200, "pie"), ("aerodromo_acro", "Hangar de la Alcotán", A(1600, 572), 200, "pie"),
        ("aparcamiento1", "Cierzo 2", A(1470, 622), 200, "pie"), ("aparcamiento2", "Alcotán", A(1560, 604), 200, "pie"), ("aparcamiento3", "Vencejo", A(1640, 585), 200, "pie"), ("aparcamiento4", "Cierzo 2", A(1395, 648), 200, "pie"),
        ("pista", "Pista de Cuatro Vientos", tuple(np.mean(ap, 0)), 0, "pie"), ("caja", "Caja caída", A(1360, 262), 0, "pie"),
        ("biblioteca", "Biblioteca", (434683.8, 4470159.4), 72, "pie"), ("intercambiador", "Intercambiador de Aluche", (435438.6, 4470795.2), -168, "pie"),
        ("maletero", "El coche de Nuria", (435420.0, 4470770.0), 0, "pie"), ("nave_fuera", "Nave del aeródromo", A(1905, 545), 0, "pie"), ("nave", "Nave", A(1880, 600), 0, "pie"), ("papeles", "Los papeles", A(1850, 640), 0, "pie"),
        ("pumptrack", "Pumptrack", (435227.0, 4469466.7), 0, "pie"), ("pumptrack_salida", "Pumptrack", (435231.0, 4469471.0), 0, "pie"), ("cruces_alto", "Alto de las Cruces", (435330.0, 4469560.0), 60, "pie"),
        ("taxi", "Parada de taxis", (435380.0, 4470810.0), 0, "coche"), ("bus", "Cabecera de línea", (435455.0, 4470745.0), 0, "coche"), ("circuito", "Salida de la vuelta grande", cruce("Los Yébenes", "Valmojado", 40), 0, "coche"),
        ("lago", "Lago del parque", (435556.8, 4470012.1), 66, "pie"),
        ("tienda_bar", "Bar La Esquina de Finat", cruce("Rafael Finat", "José de Cadalso", 10), 0, "pie"), ("tienda_trastero", "El Trastero", cruce("Camarena", "Illescas", 20), 0, "pie"),
        # Bocas de metro: el callejero oficial da el punto; la de Aluche, delante de las maquinas del vestibulo
        ("metro_aluche", "Metro Aluche", tuple(viaducto.mundo(70.0, viaducto.eje("norte", 70.0) + 3.0)), 0, "pie"),
        ("metro_empalme", "Metro Empalme", (435000.6, 4471419.5), 0, "pie"), ("metro_campamento", "Metro Campamento", (434800.4, 4471843.8), 0, "pie"),
        ("metro_eugenia", "Metro Eugenia de Montijo", (436286.4, 4470729.3), 0, "pie"), ("metro_carabanchel", "Metro Carabanchel", (436776.7, 4471068.7), 0, "pie"),
        ("metro_carpetana", "Metro Carpetana", (437081.4, 4471620.7), 0, "pie"), ("metro_aviacion", "Metro Aviación Española", (433470.2, 4470643.3), 0, "pie"),
        # Cercanias: el punto tambien es el del callejero oficial. La estacion siguiente por el otro lado, Laguna, queda fuera del mapa
        ("cerca_aguilas", "Cercanías Las Águilas", (433762.9, 4470356.9), 0, "pie"), ("cerca_freire", "Cercanías Maestra Justa Freire", (434760.8, 4470625.0), 0, "pie"),
        # Los azulejos, repartidos por los dos barrios
        *[(f"azulejo{k + 1}", "Azulejo", p, 0, "pie") for k, p in enumerate([
            (434640.0, 4470010.0), (435262.0, 4469480.0), (435600.0, 4470060.0), (434325.0, 4470068.0), (435160.0, 4470855.0), (435470.0, 4470830.0), cruce("Valmojado", "Camarena", 25), cruce("Illescas", "Quero", 20),
            cruce("Maqueda", "Tembleque", 20), cruce("Los Yébenes", "Ocaña", 20), A(1500, 600), cruce("Avenida de Las Águilas", "Blas Cabrera", 25)])],
    ]


def rutas() -> dict:
    """Puertas de cada trabajo: por la calle ('coche'), por caminos ('pie') o por el aire (metros sobre la pista)."""
    al_mercado = [cruce("Rafael Finat", "José de Cadalso"), cruce("Rafael Finat", "Blas Cabrera"), (434393.0, 4469757.0)]
    # La senda que lo rodea. De una puerta a la siguiente se va en linea recta sin pisar el agua, ni en el brazo que cruza la senda al suroeste, ni un arbol
    lago = [(435600.2, 4470017.8), (435629.8, 4469994.2), (435636.8, 4469952.2), (435627.2, 4469920.2), (435623.2, 4469916.2), (435613.8, 4469914.2), (435593.8, 4469912.2), (435554.2, 4469906.8),
            (435545.2, 4469911.2), (435532.8, 4469920.8), (435517.8, 4469935.8), (435512.2, 4469957.8), (435517.2, 4469984.8), (435551.2, 4470006.4), (435556.8, 4470012.2)]
    return {
        "al_taller": ("coche", al_mercado),
        "reparto": ("coche", [cruce("Rafael Finat", "Blas Cabrera"), cruce("José de Cadalso", "Blas Cabrera"), cruce("Valmojado", "Camarena"), cruce("Camarena", "Illescas"), cruce("Illescas", "Quero"), cruce("Maqueda", "Tembleque")]),
        "taxi": ("coche", [cruce("Valmojado", "Camarena"), cruce("Illescas", "Quero"), cruce("Maqueda", "Tembleque"), (435400.0, 4470800.0), (434767.0, 4469950.0), cruce("Rafael Finat", "Blas Cabrera"), cruce("Avenida de Las Águilas", "Blas Cabrera", 25), (435400.0, 4470800.0)]),
        "bus": ("coche", [cruce("Avenida de los Poblados", "Valmojado"), cruce("Valmojado", "Camarena"), cruce("Illescas", "Valmojado"), cruce("Maqueda", "Valmojado"), cruce("Los Yébenes", "Valmojado"), cruce("Rafael Finat", "José de Cadalso"), cruce("Rafael Finat", "Blas Cabrera")]),
        "circuito": ("coche", [cruce("Los Yébenes", "Ocaña"), cruce("Maqueda", "Tembleque"), cruce("Illescas", "Quero"), cruce("Valmojado", "Camarena"), cruce("José de Cadalso", "Blas Cabrera"), cruce("Rafael Finat", "Blas Cabrera"), cruce("Rafael Finat", "José de Cadalso"), cruce("Los Yébenes", "Valmojado")]),
        "lago": ("pie", lago),
        "aros": ("aire", [(*A(2350, 120), 60), (*A(3100, 420), 170), (*A(3300, 1300), 230), (*A(2300, 1750), 260), (*A(900, 1600), 240), (*A(-150, 900), 180), (*A(0, 330), 105), (*A(450, 262), 65)]),
        "vuelo_mercancia": ("aire", [(*A(2350, 120), 60), (*A(3250, 700), 190), (*A(3150, 1750), 280), (*A(2000, 2250), 300), (*A(600, 1700), 260), (*A(-100, 850), 170), (*A(150, 300), 70)]),
        "acrobacia": ("aire", [(*A(2300, 130), 45), (*A(2900, 500), 120), (*A(3350, 1100), 75), (*A(3400, 1800), 160), (*A(2600, 2100), 90), (*A(1900, 1500), 190), (*A(1000, 1200), 90), (*A(200, 700), 130), (*A(150, 300), 60)]),
    }


def main() -> int:
    casi = [x for l in lugares() for x in [l[2]]] + [p[:2] for tipo, r in rutas().values() if tipo != "aire" for p in r]
    p = np.array(casi)
    caja = (*(p.min(0) - 70), *(p.max(0) + 70))
    clases, alturas = ms.Raster("clases_50cm.tif", caja, 1), ms.Raster("alturas_suelo_50cm.tif", caja)
    x0, y1 = clases.t.c, clases.t.f
    calle_libre = de_la_calle(clases)

    def lleva(q, vale, radio, publico=False):
        """El punto valido mas cercano, con sitio alrededor para que quepa quien va."""
        j, i = int((q[0] - x0) / .5), int((y1 - q[1]) / .5)
        k = int(radio * 2)
        a = clases.m[0]
        i0, j0 = max(0, i - k), max(0, j - k)
        z = np.isin(a[i0:i + k + 1, j0:j + k + 1], vale)
        if publico:
            z &= calle_libre[i0:i + k + 1, j0:j + k + 1]
        z = ndimage.binary_erosion(z, iterations=2)
        yy, xx = np.nonzero(z)
        if not len(yy):
            return None
        m = np.argmin((yy + i0 - i) ** 2 + (xx + j0 - j) ** 2)
        return x0 + (xx[m] + j0 + .5) * .5, y1 - (yy[m] + i0 + .5) * .5

    edificio = CLASES.index("edificio")
    libre = [k for k in range(len(CLASES)) if k != edificio and CLASES[k] not in ("agua",)]
    filas, lejos = [], []
    for clave, nombre, q, giro, donde in lugares():
        dentro = clave.startswith(("aerodromo_", "aparcamiento", "nave", "circuito")) or clave in ("aerodromo", "pista", "caja", "papeles", "azulejo11")      # el recinto del aerodromo
        r = lleva(q, CALZADA if donde == "coche" else [k for k in libre if CLASES[k] != "calzada"], 60, not dentro)
        if r is None:
            raise SystemExit(f"{clave} no tiene suelo cerca de {q}")
        if np.hypot(r[0] - q[0], r[1] - q[1]) > 15:
            lejos.append(f"{clave} {np.hypot(r[0] - q[0], r[1] - q[1]):.0f} m")
        z = float(alturas.del_suelo(clases, np.array([r[0]]), np.array([r[1]]))[0])
        x, y, h = c.a_unreal(r[0], r[1], z)
        filas.append(f"{clave};{nombre};{x:.0f};{y:.0f};{h:.0f};{giro}")
    # La fruteria es el primer puesto del mercado
    puesto = (SALE / "gente_fija.csv").read_text(encoding="utf-8").splitlines()[1].split(",")
    g = np.radians(float(puesto[3]))
    filas.append(f"tienda_fruta;Frutas Loli;{float(puesto[0]) + 170 * np.cos(g):.0f};{float(puesto[1]) + 170 * np.sin(g):.0f};{puesto[2]};0")
    # El vestibulo de Cercanias de Aluche esta bajo tierra, delante de sus maquinas
    e, n, h, giro = cercanias.maquinas()
    filas.append("cerca_aluche;Cercanías Aluche;{:.0f};{:.0f};{:.0f};{:.0f}".format(*c.a_unreal(e, n, h), giro))
    (SALE / "lugares.csv").write_text("\n".join(filas) + "\n", encoding="utf-8", newline="\n")
    sale = []
    pista = float(alturas.del_suelo(clases, np.array([aerodromo.E + 1300.0]), np.array([aerodromo.N + 199.0]))[0]) if caja[0] < aerodromo.E + 1300 else 690.0
    for clave, (tipo, r) in rutas().items():
        puntos = []
        for q in r:
            if tipo == "aire":
                x, y, h = c.a_unreal(q[0], q[1], pista + q[2])
            else:
                s = lleva(q, CALZADA if tipo == "coche" else libre, 60)
                z = float(alturas.del_suelo(clases, np.array([s[0]]), np.array([s[1]]))[0])
                x, y, h = c.a_unreal(s[0], s[1], z)
            puntos.append(f"{x:.0f} {y:.0f} {h:.0f}")
        sale.append(clave + ";" + ";".join(puntos))
    # Lo de la bici va por su linea: el pumptrack, una puerta cada nueve metros; la bajada al lago, por el camino del parque
    linea = [f.split(",") for f in (SALE / "bicis_lineas.csv").read_text(encoding="utf-8").splitlines()]
    nombres = {f[0] for f in linea}
    for clave, de, n in (("pumptrack", "pump_centro", 14), ("cruces", "bajada", 9)):
        l = np.array([[float(v) for v in f[1:4]] for f in linea if f[0] == de])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(l, axis=0), axis=1))]
        sale.append(clave + ";" + ";".join("{:.0f} {:.0f} {:.0f}".format(*(np.interp(v, s, l[:, k]) for k in range(3))) for v in np.linspace(0, s[-1], n + 1)[1:]))
    (SALE / "rutas.csv").write_text("\n".join(sale) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(filas)} lugares, {len(sale)} rutas; movidos mas de 15 m: {', '.join(lejos) or 'ninguno'}; pista a {pista:.1f} m; lineas de bici: {sorted(nombres)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
