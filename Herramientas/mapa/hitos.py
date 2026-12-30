"""Situa los seis hitos con el callejero oficial y los comprueba contra las demas fuentes.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/hitos.py

Necesita recorta.py, osm.py, rasters.py y edificios.py. Salida:
  Datos/hitos.json                          posicion, direccion, recinto y edificios (solo datos municipales, se versiona)
  Datos/procesados/resultados/hitos.json    comprobaciones, incluidas las hechas con OpenStreetMap y Catastro
  Informes/capturas/hitos_ortofoto.png      recinto y edificios de cada hito sobre la ortofoto municipal
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
import rasterio.enums
import rasterio.features
import rasterio.transform
import shapely
from rasterio.windows import from_bounds

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import comun as c

SALIDA = c.PROYECTO / "Datos" / "hitos.json"
LAMINA = c.PROYECTO / "Informes" / "capturas" / "hitos_ortofoto.png"
ORTO = c.BRUTOS / "ortofoto" / "madrid_2023_25cm.tif"

# Lo unico escrito a mano: que elemento oficial es cada hito. Las coordenadas y medidas salen de los datos.
#   recinto: ("toponimos" | "viales", codigos) o ("edificio", id_3d)      portal: (codigo de via, numero)
#   rellena: el recinto oficial tiene un hueco que tambien es del hito
HITOS = [
    {"id": "intercambiador_aluche", "nombre": "Intercambiador de Aluche", "recinto": ("toponimos", [31001872]), "portal": None, "rellena": True,
     "notas": ["El recinto oficial que se llama «Intercambiador Aluche» (31001373) es la franja de la avenida de los Poblados, no la estación: "
               "se usa el de «Estación de Cercanías Aluche», que rodea todo el conjunto, sin el hueco que deja sobre los andenes.",
               "Metro va en superficie bajo las tres marquesinas y Cercanías cruza por debajo, en túnel: los andenes de Cercanías no están en los datos municipales.",
               "La marquesina central (12019629) viene mal en el modelo municipal: el tejado engancha dos vértices de la torre, 13 m más arriba. Se rehace a mano.",
               "Interior (vestíbulo, pasillos y andenes) PENDIENTE DE FOTO."]},
    {"id": "plaza_aluche", "nombre": "Centro comercial Plaza Aluche", "recinto": ("edificio", ["10013586"]), "portal": (600400, 58),
     "notas": ["El callejero no lo recoge como topónimo: se identifica por el edificio y su portal. La dirección coincide con la que publica esMadrid.",
               "Galerías interiores PENDIENTE DE FOTO. En el juego, nombre y tiendas ficticios."]},
    {"id": "mercado_las_aguilas", "nombre": "Mercado de Las Águilas", "recinto": ("toponimos", [1234]), "portal": (333000, 125),
     "notas": ["Interior PENDIENTE DE FOTO. En el juego, puestos y comerciantes ficticios."]},
    {"id": "rafael_finat", "nombre": "Calle de Rafael Finat", "recinto": ("viales", [625300]), "portal": None,
     "notas": ["Fachadas PENDIENTE DE FOTO, portal a portal."]},
    {"id": "colegio", "nombre": "Colegio La Salle Institución", "recinto": ("toponimos", [1609]), "portal": (333000, 50),
     "notas": ["Dirección vigente: calle de Blas Cabrera, 50. General Romero Basart es el nombre anterior de la misma calle, con el mismo código de vial (333000): "
               "acuerdo del Pleno del 21/12/2017, BOCM núm. 308 del 28/12/2017, pág. 958.",
               "El directorio municipal de centros educativos sigue publicando el nombre antiguo.",
               "En el juego, nombre y escudo ficticios; zona sin violencia, sin menores y fuera del horario lectivo.",
               "El interior será una interpretación, no un plano real."]},
    {"id": "parque_aluche", "nombre": "Parque Aluche", "recinto": ("toponimos", [900191]), "portal": (738500, 45), "notas": []},
    {"id": "parque_las_cruces", "nombre": "Parque de las Cruces", "recinto": ("toponimos", [1219]), "portal": (600400, 74), "notas": []},
    {"id": "a5", "nombre": "Entorno de la A-5", "recinto": ("viales", [285200, 31001340]), "portal": None,
     "notas": ["En el callejero oficial casi todo el tramo es «Paseo de Extremadura»; solo 255 m llevan el nombre «Autovía A-5».",
               "Alturas y fotos aéreas son de 2023, anteriores a las obras del soterramiento."]},
]


def num(v, d=1):
    return round(float(v), d)


def main() -> int:
    t = time.monotonic()
    capa = lambda f, n: gpd.read_file(c.PROCESADOS / f, layer=n)
    top, viales, portales = (capa("callejero.gpkg", n) for n in ("toponimos", "viales", "portales"))
    ejes = capa("calles.gpkg", "ejes")
    fichas, piezas = capa("fichas_edificios.gpkg", "fichas"), capa("edificios.gpkg", "piezas_3d")
    fichas["id_3d"], piezas["id_3d"] = fichas["id_3d"].astype(str), piezas["id_3d"].astype(str)
    medidas = pd.concat([fichas, capa("fichas_edificios.gpkg", "otras_piezas")])[["id_3d", "alto_m", "dif_mds"]]
    medidas["id_3d"] = medidas["id_3d"].astype(str)
    piezas = piezas.merge(medidas, on="id_3d", validate="one_to_one")
    piezas["punto"] = piezas.representative_point()
    celdas = c.celdas()
    estanques, sendas = capa("cartografia.gpkg", "05_estanque_p"), capa("cartografia.gpkg", "03_camino_senda_via_pecuaria_l")
    bordillos, jardin = capa("cartografia.gpkg", "03_bordillo_l"), capa("cartografia.gpkg", "07_zona_ajardinada_p")
    jardin.geometry = shapely.make_valid(shapely.force_2d(jardin.geometry.values))
    aparcamiento = capa("cartografia.gpkg", "03_aparcamiento_l")
    muebles = {n: capa("mobiliario.gpkg", n) for n in ("arbolado", "farolas", "bancos", "papeleras", "contenedores", "semaforos", "plazas_pmr", "areas_infantiles")}
    osm = capa("osm/osm.gpkg", "nodos")
    mdt = rasterio.open(c.PROCESADOS / "mdt_50cm.tif")
    altitud = lambda x, y: float(next(mdt.sample([(x, y)]))[0])

    salida, comprobaciones, recintos = [], {}, {}
    for h in HITOS:
        tipo, codigos = h["recinto"]
        if tipo == "toponimos":
            origen = top[top["cod"].isin(codigos)]
            oficial = [f"{f.nombre} ({f.cod})" for f in origen.itertuples()]
        elif tipo == "viales":
            origen = viales[viales["cod_via"].isin(codigos)]
            oficial = [f"{f.nombre} ({f.cod_via})" for f in origen.itertuples()]
        else:
            origen = piezas[piezas["id_3d"].isin(codigos)]
            oficial = [f"edificio {i}" for i in codigos]
        if origen.empty:
            raise SystemExit(f"{h['id']}: no encuentro {tipo} {codigos}")
        recinto = shapely.make_valid(shapely.force_2d(origen.union_all()))
        if h.get("rellena"):
            recinto = shapely.union_all([shapely.Polygon(p.exterior) for p in shapely.get_parts(recinto)])
        recintos[h["id"]] = recinto
        dentro = shapely.intersection(recinto, c.ambito())
        if tipo == "viales":                                    # una calle se situa en el punto medio de su eje, no en el centro del recinto
            eje = shapely.line_merge(shapely.union_all(shapely.force_2d(ejes.loc[ejes["cod_via"].isin(codigos[:1])].geometry.values)))
            eje = max(shapely.get_parts(shapely.intersection(eje, c.ambito())), key=lambda g: g.length)
            centro = shapely.line_interpolate_point(eje, 0.5, normalized=True)
        else:
            centro = shapely.centroid(dentro) if shapely.contains(dentro, shapely.centroid(dentro)) else shapely.point_on_surface(dentro)
        e, n = centro.x, centro.y
        z = altitud(e, n)
        toca = piezas[shapely.contains(dentro, piezas["punto"].values) | piezas["id_3d"].isin(codigos if tipo == "edificio" else [])]
        if tipo == "viales" and len(codigos) == 1:              # edificios de la calle: los que tienen portal en ella
            suyos = portales[portales["cod_via"] == codigos[0]]
            arbol = shapely.STRtree(fichas.geometry.values)
            pares = arbol.query_nearest(suyos.geometry.values, max_distance=12.0, all_matches=False)
            toca = piezas[piezas["id_3d"].isin(fichas["id_3d"].values[np.unique(pares[1])]) & (piezas["capa"] == "01_EDIFICIO_P")]
        x0, y0, x1, y1 = dentro.bounds
        zmin, zmax = np.nan, np.nan
        v = mdt.read(1, window=from_bounds(x0, y0, x1, y1, mdt.transform), masked=True)
        rejilla = rasterio.features.geometry_mask([dentro], v.shape, rasterio.transform.from_bounds(x0, y0, x1, y1, v.shape[1], v.shape[0]), invert=True)
        suelo = v[rejilla].compressed()
        zmin, zmax = (np.percentile(suelo, 0.5), np.percentile(suelo, 99.5)) if len(suelo) else (z, z)

        f = {"id": h["id"], "nombre": h["nombre"], "elemento_oficial": oficial, "direccion": None,
             "centro_utm": [num(e), num(n), num(z, 2)], "centro_unreal_cm": [round(float(w)) for w in c.a_unreal(e, n, z)],
             "caja_utm": [round(w) for w in (x0, y0, x1, y1)], "recinto_m2": round(dentro.area), "suelo_min_max": [num(zmin), num(zmax)],
             "celdas": sorted(celdas.loc[shapely.intersects(celdas.geometry.values, dentro), "celda"])}
        r = {"dentro_del_ambito_pct": num(dentro.area / recinto.area * 100), "en_los_barrios_pct": num(shapely.intersection(dentro, c.nucleo()).area / dentro.area * 100)}
        if h["portal"]:
            p = portales[(portales["cod_via"] == h["portal"][0]) & (portales["numero"] == h["portal"][1])]
            if p.empty:
                raise SystemExit(f"{h['id']}: no existe el portal {h['portal']}")
            q = p.iloc[int(np.argmin(shapely.distance(p.geometry.values, recinto)))]
            f["direccion"] = {"via": " ".join(x for x in (q["via_clase"], q["via_par"], q["via_nombre"]) if isinstance(x, str)), "numero": h["portal"][1],
                              "cod_via": h["portal"][0], "cp": str(q["cod_postal"]), "portal_utm": [num(q.geometry.x), num(q.geometry.y)]}
            r["portal_al_recinto_m"] = num(shapely.distance(q.geometry, recinto))
        # altura: del punto mas alto al suelo mas bajo que la rodea. dif_2023: lo que mide el vuelo de 2023 menos el tejado del modelo
        f["edificios"] = [{"id_3d": i, "tipo": k.split("_", 1)[1].rsplit("_", 1)[0].lower(), "m2": round(a), "altura": num(x), "dif_2023": num(d)} for i, k, a, x, d in
                          toca.assign(a=toca.area).sort_values("a", ascending=False)[["id_3d", "capa", "a", "alto_m", "dif_mds"]].itertuples(index=False)]
        zona = shapely.buffer(dentro, 1.0)
        shapely.prepare(zona)
        f["dentro_hay"] = {k: int(shapely.contains(zona, g.geometry.values).sum()) for k, g in muebles.items()}
        agua = estanques[shapely.intersects(dentro, estanques.representative_point().values)]
        f["dentro_hay"]["laminas_de_agua"], f["laminas_de_agua_m2"] = len(agua), round(float(agua.area.sum()))
        # los caminos pavimentados no vienen como lineas: son lo que queda entre los bordillos y las zonas ajardinadas
        f["sendas_m"], f["bordillos_m"] = (round(float(shapely.length(shapely.intersection(shapely.force_2d(g.geometry.values), dentro)).sum())) for g in (sendas, bordillos))
        f["zona_ajardinada_m2"] = round(float(shapely.area(shapely.intersection(jardin.geometry.values, dentro)).sum()))
        if tipo == "viales":
            s = portales[portales["cod_via"].isin(codigos) & shapely.intersects(c.ambito(), portales.geometry.values)]
            f["eje_m"] = round(float(shapely.length(shapely.intersection(shapely.union_all(shapely.force_2d(ejes[ejes["cod_via"].isin(codigos)].geometry.values)), c.ambito()))))
            f["portales"] = [{"numero": f"{int(a)}{b or ''}", "tipo": k, "utm": [num(g.x), num(g.y)]} for a, b, k, g in
                             s.sort_values(["numero", "calificado"])[["numero", "calificado", "tipo_ndp", "geometry"]].itertuples(index=False) if a == a] if len(codigos) == 1 else len(s)
            f["lineas_de_aparcamiento"] = int(shapely.intersects(zona, shapely.force_2d(aparcamiento.geometry.values)).sum())
        f["notas"] = h["notas"]

        # Contraste con OSM y Catastro. Va al resultado, no a hitos.json
        cerca = osm[shapely.contains(zona, osm.geometry.values)]
        r["osm_dentro"] = {"bocas_de_metro": int((cerca["railway"] == "subway_entrance").sum()), "paradas_bus": int((cerca["highway"] == "bus_stop").sum()),
                           "pasos_de_peatones": int((cerca["highway"] == "crossing").sum()), "semaforos": int((cerca["highway"] == "traffic_signals").sum())}
        mayor = f["edificios"][0]["id_3d"] if f["edificios"] else None
        if mayor and tipo != "viales":
            q = fichas[fichas["id_3d"] == mayor]
            r["edificio_mayor"] = {} if q.empty else {k: (None if v != v else v) for k, v in q.iloc[0][["id_3d", "uso", "anio_desde", "plantas_max", "sotanos", "altura", "dif_mds", "fecha"]].items()}
        salida.append(f)
        comprobaciones[h["id"]] = r
        print(f"{h['nombre']:32} E {e:9.1f} N {n:9.1f} H {z:6.1f}  {dentro.area:8.0f} m2  {len(f['edificios']):3} piezas  {r}", flush=True)

    # Coordenadas de los directorios municipales, que son independientes del callejero
    directorio = {"mercado_las_aguilas": ("mercados", "Mercado"), "colegio": ("centros_educativos", "La Salle"), "parque_aluche": ("parques", "Parque Aluche"), "parque_las_cruces": ("parques", "Las Cruces")}
    por_id = {f["id"]: f for f in salida}
    for k, (n, texto) in directorio.items():
        g = capa("mobiliario.gpkg", n)
        g = g[g["nombre"].str.contains(texto, case=False, na=False)].iloc[0]
        codigos = dict((h["id"], h["recinto"]) for h in HITOS)[k][1]
        d = shapely.distance(g.geometry, top[top["cod"].isin(codigos)].union_all())
        comprobaciones[k]["directorio_municipal"] = {"nombre": g["nombre"], "via": f"{g['clase_via']} {g['via']} {g['numero']}", "al_recinto_m": num(d),
                                                     "al_portal_m": num(shapely.distance(g.geometry, shapely.Point(por_id[k]["direccion"]["portal_utm"])))}
        print(k, comprobaciones[k]["directorio_municipal"])

    SALIDA.write_text(json.dumps({"aviso": "Generado por Herramientas/mapa/hitos.py. No editar a mano.",
                                  "fuente": "Ayuntamiento de Madrid (Geoportal y datos.madrid.es). EPSG:25830, altitud del MDT 2023.",
                                  "hitos": c.sin_nan(salida)}, ensure_ascii=False, indent=1, default=c._a_json, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    c.guarda_resultado("hitos", comprobaciones)
    lamina(salida, recintos, piezas)
    print(f"{SALIDA.name} {SALIDA.stat().st_size // 1024} KB   {time.monotonic() - t:.0f} s")
    return 0


def lamina(hitos: list[dict], recintos: dict, piezas) -> None:
    fig, ejes = plt.subplots(2, 4, figsize=(17, 9.2), facecolor="white")
    solo_edificio = {h["id"] for h in HITOS if h["recinto"][0] == "edificio"}
    with rasterio.open(ORTO) as d:
        for ax, h in zip(ejes.flat, hitos):
            x0, y0, x1, y1 = h["caja_utm"]
            r = max(x1 - x0, y1 - y0) / 2 * 1.12 + 10
            e, n = (x0 + x1) / 2, (y0 + y1) / 2
            px = min(900, int(2 * r / 0.25))
            im = d.read(window=from_bounds(e - r, n - r, e + r, n + r, d.transform), out_shape=(d.count, px, px), boundless=True, fill_value=255,
                        resampling=rasterio.enums.Resampling.average)[:3].transpose(1, 2, 0)
            im[(im == 0).all(axis=2)] = 255                     # fuera del ambito no se descargo ortofoto
            ax.imshow(im, extent=(e - r, e + r, n - r, n + r))
            suyos = piezas[piezas["id_3d"].isin([k["id_3d"] for k in h["edificios"]])]
            if h["id"] != "a5":
                suyos.boundary.plot(ax=ax, color="#00e5ff", lw=1.0)
            if h["id"] not in solo_edificio:
                gpd.GeoSeries([recintos[h["id"]]]).boundary.plot(ax=ax, color="#ffe100", lw=1.4)
            ax.set_xlim(e - r, e + r)
            ax.set_ylim(n - r, n + r)
            ax.set_xticks([])
            ax.set_yticks([])
            ax.set_xlabel("")
            ax.set_ylabel("")
            ax.set_title(h["nombre"], fontsize=12, loc="left", color="#191919", fontweight="bold")
            barra = max(b for b in (10, 20, 50, 100, 200, 500, 1000) if b <= max(10, r * 0.6))
            ax.add_patch(plt.Rectangle((e - r * .97, n - r * .97), barra + r * .1, r * .19, fc="#191919", ec="none", alpha=.6))
            ax.plot([e - r * .92, e - r * .92 + barra], [n - r * .92] * 2, color="white", lw=3, solid_capstyle="butt")
            ax.text(e - r * .92, n - r * .87, f"{barra} m", color="white", fontsize=9)
    fig.text(0.012, 0.012, "Amarillo: recinto oficial. Cian: edificios del modelo 3D municipal. Ortofoto y datos: Ayuntamiento de Madrid, vuelo de 2023.", fontsize=10, color="#666666")
    fig.subplots_adjust(left=0.012, right=0.988, top=0.955, bottom=0.04, wspace=0.03, hspace=0.09)
    LAMINA.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(LAMINA, dpi=105, facecolor="white")


if __name__ == "__main__":
    raise SystemExit(main())
