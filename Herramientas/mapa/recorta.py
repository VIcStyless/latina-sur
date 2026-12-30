"""Recorta al ambito los datos vectoriales del Ayuntamiento y los deja en EPSG:25830, un GeoPackage por tema.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/recorta.py [tema ...]

Salida en Datos/procesados: cartografia.gpkg, edificios.gpkg, callejero.gpkg, mobiliario.gpkg, terreno.gpkg.
Cada tema se genera entero en su propio proceso; volver a lanzarlo da el mismo resultado.

Cada elemento lleva 'zona': "nucleo" si toca los barrios y "margen" si solo cae en los 300 m de alrededor.
Los edificios, los ejes y los portales se conservan enteros aunque crucen el limite; el resto se corta por el.
"""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from osgeo import ogr
from pyproj import Transformer
from shapely.geometry import box

import comun as c

warnings.filterwarnings("ignore", message="Measured")
warnings.filterwarnings("ignore", message="Several features with id")
ogr.UseExceptions()

DISTRITOS = ("10.Latina", "11.Carabanchel", "09.Moncloa")
MODELOS_3D = ("104_Aluche", "107_Aguilas", "101_Los_Carmenes", "103_Lucero", "105_Campamento", "106_Cuatro_Vientos",
              "113_San_Isidro", "114_Vista_Alegre", "116_Buenavista", "09_Moncloa_distrito")


def cuenta(g: gpd.GeoDataFrame) -> dict:
    return {"total": len(g)} | {z: int((g["zona"] == z).sum()) for z in ("nucleo", "margen")}


def repara(g: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, int]:
    """Arregla poligonos que se cruzan consigo mismos sin cambiar de dimension."""
    mal = ~shapely.is_valid(g.geometry.values)
    if mal.any():
        dim = shapely.get_dimensions(g.geometry.values[mal])
        nuevas = g.geometry.values.copy()
        nuevas[mal] = [c._solo_dimension(shapely.make_valid(x), d) for x, d in zip(nuevas[mal], dim)]
        g = g.set_geometry(gpd.GeoSeries(nuevas, index=g.index, crs=g.crs))
    return g, int(mal.sum())


# --- Cartografia 1:1000 --------------------------------------------------------------------------------------

def cartografia() -> dict:
    """Las 260 capas de tres distritos en una tabla por capa. Fuera los centroides (_C) y los rotulos (16, 17)."""
    c.empieza_gpkg("cartografia.gpkg")
    nombres = {d: c.capas_shp(f"cartografia/{d}.ZIP") for d in DISTRITOS}
    capas = sorted({n for lista in nombres.values() for n in lista
                    if not n.upper().endswith("_C.SHP") and n[:2] not in ("16", "17")})
    r, reparadas = {}, 0
    for capa in capas:
        trozos = []
        for distrito, lista in nombres.items():
            if capa in lista:
                g = c.lee_shp(f"cartografia/{distrito}.ZIP", capa)
                if len(g):
                    trozos.append(g[["geometry"]].assign(distrito=distrito[3:]))
        if not trozos:
            continue
        g, n = repara(pd.concat(trozos, ignore_index=True))
        reparadas += n
        entero = capa.startswith(("01_EDIFICIO", "01_PATIO"))
        g = c.marca_zona(c.recorta(g, corta=not entero), por_punto=entero)
        g = g[~g.geometry.to_wkb().duplicated()]
        if len(g):
            nombre = capa[:-4].lower().encode("ascii", "replace").decode().replace("?", "n").replace("\ufffd", "n")
            c.guarda(g, "cartografia.gpkg", nombre)
            r[nombre] = cuenta(g) | {"m": round(float(g.length.sum())), "m2": round(float(g.area.sum()))}
    return {"capas": r, "geometrias_reparadas": reparadas}


# --- Edificios -----------------------------------------------------------------------------------------------

def _piezas(modelo: str) -> gpd.GeoDataFrame:
    """Piezas del modelo 3D municipal con su huella en planta y sus cotas."""
    ds = ogr.Open(c.vsi(f"edificios_3d/{modelo}.zip"))
    capa = ds.GetLayer(0)
    # cada barrio trae ademas su terreno en una sola pieza de un millon de triangulos: aqui no se lee
    terreno = set()
    if capa.GetLayerDefn().GetFieldIndex("TIPO") >= 0:
        capa.SetIgnoredFields(["OGR_GEOMETRY"])
        terreno = {f.GetFID() for f in capa if f.GetField("TIPO") == "TERRENO"}
        capa.SetIgnoredFields([])
    x0, y0, x1, y1 = c.ambito().bounds
    filas, geoms = [], []
    shapely.prepare(c.ambito())
    for fid in range(capa.GetFeatureCount()):
        if fid in terreno:
            continue
        f = capa.GetFeature(fid)
        g = f.GetGeometryRef()
        a, b, u, v = g.GetEnvelope()
        if b < x0 or a > x1 or v < y0 or u > y1:
            continue
        partes = shapely.get_parts(shapely.from_wkb(bytes(g.ExportToWkb())))
        z = shapely.get_coordinates(partes, include_z=True)[:, 2]
        # area en planta de cada cara: las paredes dan cero y no aportan huella
        planas = shapely.force_2d(partes)
        planas = planas[shapely.area(planas) > 1e-3]
        huella = c._solo_dimension(shapely.union_all(shapely.make_valid(planas), grid_size=0.001), 2)
        if huella.is_empty or not shapely.intersects(c.ambito(), huella):
            continue
        filas.append({"id_3d": f.GetField("ID_3D"), "capa": f.GetField("CAPA"), "altura": f.GetField("ALTURA"),
                      "z_min": z.min(), "z_max": z.max(), "caras": len(partes), "origen": f.GetField("ORIGEN"),
                      "fecha": str(f.GetField("FECHA_ALTA")), "modelo": modelo, "fila": fid})
        geoms.append(huella)
    return gpd.GeoDataFrame(filas, geometry=geoms, crs=c.EPSG)


def edificios() -> dict:
    c.empieza_gpkg("edificios.gpkg")
    with cf.ProcessPoolExecutor(5) as grupo:
        trozos = [g for g in grupo.map(_piezas, MODELOS_3D) if len(g)]
    piezas = pd.concat(trozos, ignore_index=True)
    # las piezas que pisan la linea entre dos barrios vienen en los dos ficheros
    entre_barrios = int(piezas["id_3d"].duplicated().sum())
    piezas = piezas.drop_duplicates("id_3d", ignore_index=True)
    piezas = c.marca_zona(piezas, por_punto=True)
    b = c.barrios()
    piezas["barrio"] = "margen"
    for nombre, g in zip(b["nombre"], b.geometry):
        piezas.loc[shapely.within(piezas.representative_point().values, g), "barrio"] = nombre
    c.guarda(piezas, "edificios.gpkg", "piezas_3d")

    alturas = c.recorta(c.lee_shp("edificios_3d/ALTURAS_EDIFICIOS.ZIP"), corta=False)
    alturas = alturas.rename(columns={"ALTURA": "altura", "Z_CAMB_ALT": "z_cubierta", "Z_HUELLA": "z_suelo",
                                      "ID_3D": "id_3d", "ORIGEN": "origen", "FECHA_ALTA": "fecha"})
    alturas = c.marca_zona(alturas, por_punto=True)
    c.guarda(alturas, "edificios.gpkg", "alturas")
    principales = piezas[piezas["capa"] == "01_EDIFICIO_P"]
    return {"piezas_3d": cuenta(piezas), "por_capa": {k: cuenta(g) for k, g in piezas.groupby("capa")},
            "por_barrio": piezas["barrio"].value_counts().to_dict(),
            "edificios_por_barrio": principales["barrio"].value_counts().to_dict(),
            "repetidas_entre_barrios": entre_barrios, "sin_altura": int(piezas["altura"].isna().sum()),
            "alturas": cuenta(alturas), "id_3d_en_alturas": int(alturas["id_3d"].nunique()),
            "id_3d_sin_alturas": int((~piezas["id_3d"].isin(alturas["id_3d"])).sum()),
            "anio_de_captura": piezas["fecha"].str[:4].value_counts().sort_index().to_dict()}


# --- Callejero -----------------------------------------------------------------------------------------------

def callejero() -> dict:
    c.empieza_gpkg("callejero.gpkg")
    r = {}

    def pon(nombre, g, corta=False, por_punto=False):
        g = c.marca_zona(c.recorta(g, corta=corta), por_punto=por_punto)
        g = g[~g.geometry.to_wkb().duplicated()]
        c.guarda(g, "callejero.gpkg", nombre)
        r[nombre] = cuenta(g)

    ejes = c.lee_shp("callejero/rotulacion.zip", "viario_ejes_1000.shp", ["TOP_ID", "DEN_TX_ETI"])
    pon("ejes", ejes.rename(columns={"TOP_ID": "cod_via", "DEN_TX_ETI": "nombre"}))
    viales = c.lee_shp("callejero/viales.zip", columnas=["TOP_ID", "CV_TX_DENO", "DEN_TX_PAR", "DEN_TX_NOM"])
    partes = viales[["CV_TX_DENO", "DEN_TX_PAR", "DEN_TX_NOM"]].fillna("").agg(" ".join, axis=1)
    viales["nombre"] = partes.str.replace(r"\s+", " ", regex=True).str.strip()
    pon("viales", viales.rename(columns={"TOP_ID": "cod_via"})[["cod_via", "nombre", "geometry"]])
    sub = c.lee_shp("callejero/subviales.zip", columnas=["SVIA_ID", "TSVIA_ID", "MIN_IMPAR", "MAX_IMPAR", "MIN_PAR", "MAX_PAR"])
    pon("subviales", sub.rename(columns=str.lower))
    man = c.lee_shp("callejero/manzanas.zip", columnas=["COD_DIS", "COD_BAR", "MANZANA"])
    pon("manzanas", man.rename(columns=str.lower), por_punto=True)
    por = c.lee_shp("callejero/rotulacion.zip", "numeracion_vigente_datos_abiertos.shp",
                    ["COD_VIA", "VIA_CLASE", "VIA_PAR", "VIA_NOMBRE", "NUMERO", "CALIFICADO", "TIPO_NDP", "COD_NDP", "COD_POSTAL", "ANGULO_ROT"])
    pon("portales", por.rename(columns=str.lower))
    top = c.lee_shp("callejero/rotulacion.zip", "toponimos_poligonos.shp", ["TOP_ID", "CV_TX_DENO", "DEN_TX_ETI"])
    pon("toponimos", top.rename(columns={"TOP_ID": "cod", "CV_TX_DENO": "clase", "DEN_TX_ETI": "nombre"}))
    car = c.lee_shp("trafico/numero_carriles.zip", columnas=["N_CARRILES", "Calle"])
    pon("carriles", car.rename(columns=str.lower))
    return {"capas": r}


# --- Arbolado y mobiliario -----------------------------------------------------------------------------------

GIS = ("COORD_GIS_X", "COORD_GIS_Y")
MADRID = ("COORDENADA-X", "COORDENADA-Y")
BASE = {"ID": "id", "DESC_CLASIFICACION": "tipo", "ESTADO": "estado", "FECHA_INSTALACION": "fecha"}
FICHA = {"NOMBRE": "nombre", "CLASE-VIAL": "clase_via", "NOMBRE-VIA": "via", "NUM": "numero", "CODIGO-POSTAL": "cp"}
# capa: (fichero, x, y, latitud, longitud, columnas)
CSV = {
    "bancos": ("mobiliario/bancos.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"MODELO": "modelo"}),
    "papeleras": ("mobiliario/papeleras.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"TIPO": "uso", "MODELO": "modelo"}),
    "mesas": ("mobiliario/mesas.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"MODELO": "modelo"}),
    "fuentes_beber": ("mobiliario/fuentes_beber.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"USO": "uso", "MODELO": "modelo"}),
    "juegos_infantiles": ("mobiliario/juegos_infantiles.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"MODELO": "modelo"}),
    "juegos_deporte": ("mobiliario/juegos_deporte.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"MODELO": "modelo"}),
    "juegos_mayores": ("mobiliario/juegos_mayores.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"MODELO": "modelo"}),
    "areas_infantiles": ("mobiliario/areas_infantiles.csv", *GIS, "LATITUD", "LONGITUD", BASE | {"TIPO": "uso", "TOTAL_ELEM": "elementos"}),
    "farolas": ("mobiliario/farolas.csv", "X_UTM,N,19,11", "Y_UTM,N,19,11", None, None,
                {"tipo_bloqu,C,50": "bloque", "TIPOL,C,254": "lampara"}),
    "mupis": ("mobiliario/mupis_columnas.csv", "COORD UTM ETRS89 COORDENADA X", "COORD UTM ETRS90 COORDENADA Y", "Latitud", "Longitud",
              {"CODIGO SOPORTE": "id", "TIPO SOPORTE": "tipo"}),
    "mupis_pilas": ("mobiliario/mupis_pilas.csv", "COORD X UTM ETRS89", "COORD Y UTM ETRS89", "LATITUD", "LONGITUD",
                    {"CODIGO SOPORTE": "id", "TIPO SOPORTE": "tipo"}),
    "contenedores": ("mobiliario/contenedores.csv", "Coordenda X", "Coordenada Y", "Latitud", "Longitud",
                     {"Código Situado": "id", "Tipo Contenedor": "tipo", "Modelo": "modelo"}),
    "contenedores_ropa": ("mobiliario/contenedores_ropa.csv", "UTM_X", "UTM_Y", "LATITUD", "LONGITUD", {"TIPO_DATO": "tipo"}),
    "aseos": ("mobiliario/aseos.csv", "COORD UTM ETRS89 X", "COORD UTM ETRS89 Y", "LATITUD", "LONGITUD", {"CODIGO ASEO": "id"}),
    "semaforos": ("trafico/semaforos.csv", "utm_x", "utm_y", "latitud", "longitud",
                  {"id": "id", "id_cruce": "id_cruce", "tipo_elem": "tipo", "fecha_inst": "fecha"}),
    "cruces_semaforizados": ("trafico/cruces_semaforizados.csv", "utm_x", "utm_y", "latitud", "longitud",
                             {"id": "id", "descripcion": "nombre", "fecha_inst": "fecha"}),
    "plazas_pmr": ("trafico/aparcamiento_movilidad_reducida.csv", "Gis_X", "Gis_Y", "Latitud", "Longitud",
                   {"Línea / Batería": "colocacion", "Número de Plazas": "plazas", "Longitud Reserva": "metros"}),
    "mercados": ("equipamientos/mercados.csv", *MADRID, "LATITUD", "LONGITUD", FICHA),
    "centros_educativos": ("equipamientos/centros_educativos.csv", *MADRID, "LATITUD", "LONGITUD", FICHA),
    "parques": ("equipamientos/parques.csv", *MADRID, "LATITUD", "LONGITUD", FICHA),
    "monumentos": ("equipamientos/monumentos.csv", *MADRID, "LATITUD", "LONGITUD", FICHA | {"SUBTIPO": "tipo"}),
}


def _numero(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.strip().str.strip('"').str.replace(",", ".", regex=False), errors="coerce")


def desfase_datum(g: gpd.GeoDataFrame, lat: str, lon: str) -> dict:
    """Metros entre la coordenada UTM y la geografica del mismo registro: un datum equivocado (ED50) daria unos 230 m."""
    y, x = _numero(g[lat]), _numero(g[lon])
    bien = y.between(39, 42) & x.between(-5, -3)
    if not bien.any():
        return {"comparados": 0}
    e, n = Transformer.from_crs(4258, c.EPSG, always_xy=True).transform(x[bien].values, y[bien].values)
    d = np.hypot(g.geometry.x[bien] - e, g.geometry.y[bien] - n)
    return {"comparados": int(bien.sum()), "mediana_m": round(float(d.median()), 2), "maximo_m": round(float(d.max()), 1)}


def mobiliario() -> dict:
    c.empieza_gpkg("mobiliario.gpkg")
    r, datum = {}, {}

    def pon(nombre, g):
        g = c.marca_zona(g)
        c.guarda(g, "mobiliario.gpkg", nombre)
        r[nombre] = cuenta(g)

    for nombre, (fichero, x, y, lat, lon, columnas) in CSV.items():
        extra = {lat: "_lat", lon: "_lon"} if lat else {}
        g = c.lee_csv(fichero, x, y, columnas | extra)
        if lat:
            datum[nombre] = desfase_datum(g, "_lat", "_lon")
            g = g.drop(columns=["_lat", "_lon"])
        for col in g.columns.drop("geometry"):
            g[col] = g[col].str.strip().str.strip('"')
        pon(nombre, g)

    ar = c.recorta(c.lee_shp("arbolado/arbolado.zip"))
    ar["_x"], ar["_y"] = _numero(ar["X"]), _numero(ar["Y"])
    d = np.hypot(ar["_x"] - ar.geometry.x, ar["_y"] - ar.geometry.y)
    datum["arbolado"] = {"comparados": int(d.notna().sum()), "mediana_m": round(float(d.median()), 2), "maximo_m": round(float(d.max()), 1)}
    ar = ar.rename(columns={"ACTIVO_COD": "id", "ESPECIE": "especie", "Codigo_ESP": "cod_especie", "PERIMETRO": "perimetro_cm", "ALTURA_TOT": "altura_m",
                            "Num_Parque": "parque"})
    pon("arbolado", ar[["id", "especie", "cod_especie", "perimetro_cm", "altura_m", "parque", "geometry"]])
    pon("carril_bici", c.recorta(c.lee_shp("trafico/infraestructura_ciclista.zip")).rename(columns={"d_COD_TIPO": "tipologia", "d_COD_TI_1": "tipo_via"})[["tipologia", "tipo_via", "geometry"]])

    fo = pd.read_excel(c.AYTO / "mobiliario/fuentes_ornamentales.xlsx", dtype=str)
    return {"capas": r, "desfase_datum": datum, "columnas_fuentes_ornamentales": [str(x) for x in fo.columns]}


# --- Lineas del terreno --------------------------------------------------------------------------------------

def terreno() -> dict:
    """Lineas de ruptura del modelo del terreno (con las voladas y las ocultas) y tuneles, con su nivel."""
    c.empieza_gpkg("terreno.gpkg")
    r = {}
    for fichero in ("mdt_tin/LINEAS_RUPTURA.zip", "cartografia/T18_TUNELES.zip"):
        for capa in c.capas_shp(fichero):
            g = c.marca_zona(c.recorta(c.lee_shp(fichero, capa)))
            g = g.rename(columns=str.lower)
            nombre = capa[:-4].lower()
            c.guarda(g, "terreno.gpkg", nombre)
            r[nombre] = cuenta(g) | {"m": round(float(g.length.sum()))}
    return {"capas": r}


TEMAS = {f.__name__: f for f in (cartografia, edificios, callejero, mobiliario, terreno)}


def _lanza(nombre: str) -> tuple[str, dict, float]:
    t = time.monotonic()
    datos = TEMAS[nombre]()
    c.guarda_resultado(f"recorte_{nombre}", datos)
    return nombre, datos, time.monotonic() - t


def main() -> int:
    temas = sys.argv[1:] or list(TEMAS)
    if set(temas) - set(TEMAS):
        raise SystemExit(f"Temas: {', '.join(TEMAS)}")
    c.PROCESADOS.mkdir(parents=True, exist_ok=True)
    ambito = pd.concat([c.barrios().assign(zona="nucleo"),
                        gpd.GeoDataFrame({"codigo": [0], "nombre": ["Margen"], "zona": ["margen"]},
                                         geometry=[c.ambito().difference(c.nucleo())], crs=c.EPSG)], ignore_index=True)
    c.empieza_gpkg("ambito.gpkg")
    c.guarda(ambito, "ambito.gpkg", "zonas")
    c.guarda(c.celdas(), "ambito.gpkg", "celdas")
    with cf.ProcessPoolExecutor(min(len(temas), 5)) as grupo:
        for futuro in cf.as_completed([grupo.submit(_lanza, t) for t in temas]):
            nombre, datos, s = futuro.result()
            n = len(datos.get("capas", datos))
            print(f"{nombre:12} {s:5.1f} s   {n} capas o recuentos", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
