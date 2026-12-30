"""Escribe Informes/INFORME_FIDELIDAD.md y las listas de lo que se sale del objetivo, con lo medido dentro de Unreal.

Uso:  conda run -n latinasur --no-capture-output python Herramientas/mapa/informe_fidelidad.py [--sin-figuras]

Antes: Herramientas/unreal/mide_mapa.py (medidas), fotos_hitos.py (capturas), prueba_recorrido.py (ruta y fps) y, para las figuras,
fotos.py con las vistas cenitales que dice CENITALES. Ninguna cifra esta escrita a mano.
Salida: Informes/INFORME_FIDELIDAD.md, Informes/fidelidad_{edificios,calles,pendientes}.csv y las figuras de Informes/capturas/fase2_*.jpg
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "Herramientas" / "mapa"), str(RAIZ / "Herramientas" / "unreal")]

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.windows
import shapely
from PIL import Image, ImageDraw
from scipy import ndimage

import comun as c
from clases_suelo import CLASES
from informe import n, tabla
from malla_suelo import Raster

INFORMES = RAIZ / "Informes"
OBJ_EDIFICIO, OBJ_CALLE = 1.0, 0.5
# nombre: este, norte, ancho en metros (las hace fotos.py con --color --ancho 1280 --alto 1280)
CENITALES = {"intercambiador": (435400.0, 4470850.0, 256.0), "rafael_finat": (434520.0, 4470080.0, 256.0), "parque_aluche": (435560.0, 4471420.0, 256.0)}


def pendientes_del_terreno() -> pd.DataFrame:
    """Sitios donde la calzada o la acera sube mas de un 25 %: escaleras hechas rampa, taludes mal cortados o errores de la fuente."""
    t = c.celdas().total_bounds
    clases = Raster("clases_50cm.tif", t, 1, np.uint8)
    alturas = Raster("alturas_suelo_50cm.tif", t, None, np.float32)
    zona = shapely.union_all(np.atleast_1d(c.nucleo()))
    shapely.prepare(zona)
    filas = []
    for clase, banda in (("calzada", 0), ("acera", 1)):
        z = alturas.m[banda]
        m = ndimage.binary_erosion(clases.m[0] == CLASES.index(clase), iterations=1)
        gy, gx = np.gradient(ndimage.uniform_filter(z, 3), .5)
        p = np.hypot(gx, gy)
        k, cuantos = ndimage.label(m & (p > .25), np.ones((3, 3)))
        if not cuantos:
            continue
        i = np.arange(1, cuantos + 1)
        m2 = ndimage.sum_labels(np.ones_like(k), k, i) * .25
        cima, sube = ndimage.maximum(p, k, i), ndimage.maximum(z, k, i) - ndimage.minimum(z, k, i)
        f, q = np.array(ndimage.center_of_mass(k > 0, k, i)).T
        x, y = alturas.t * (q + .5, f + .5)
        filas.append(pd.DataFrame({"clase": clase, "este": np.round(x, 1), "norte": np.round(y, 1), "m2": m2, "pendiente_max_pct": np.round(cima * 100), "desnivel_m": np.round(sube, 2)}))
    d = pd.concat(filas, ignore_index=True)
    d = d[(d.m2 >= 1.5) & shapely.contains_xy(zona, d.este.to_numpy(float), d.norte.to_numpy(float))]
    return d.sort_values("m2", ascending=False, ignore_index=True)


def figura(nombre: str, e: float, y: float, ancho: float) -> Path | None:
    """Ortofoto y mapa construido, uno al lado del otro y con las mismas lineas oficiales encima."""
    foto = RAIZ / "Saved" / "Capturas" / "cenitales" / f"{nombre}.png"
    if not foto.exists():
        return None
    lado = 900
    x0, y0, x1, y1 = e - ancho / 2, y - ancho / 2, e + ancho / 2, y + ancho / 2
    with rasterio.open(c.BRUTOS / "ortofoto" / "pnoa_2023_25cm.tif") as f:
        a = f.read([1, 2, 3], window=rasterio.windows.from_bounds(x0, y0, x1, y1, f.transform)).transpose(1, 2, 0)
    izq = Image.fromarray(a.astype(np.uint8)).resize((lado, lado), Image.LANCZOS)
    juego = Image.open(foto).convert("RGB")
    k = min(juego.size)
    juego = juego.crop(((juego.width - k) // 2, (juego.height - k) // 2, (juego.width + k) // 2, (juego.height + k) // 2)).resize((lado, lado), Image.LANCZOS)
    m = Image.new("RGB", (lado * 2 + 12, lado), "white")
    caja = (x0, y0, x1, y1)
    capas = [(gpd.read_file(c.PROCESADOS / "cartografia.gpkg", layer=k_, bbox=caja).geometry.values, color) for k_, color in (("01_edificio_p", (255, 60, 60)), ("03_acera_p", (255, 225, 60)))]
    for q, im in enumerate((izq, juego)):
        d = ImageDraw.Draw(im)
        for g, color in capas:
            for parte in shapely.get_parts(shapely.force_2d(g)):
                for anillo in shapely.get_rings(parte):
                    v = shapely.get_coordinates(anillo)
                    d.line([((x - x0) / ancho * lado, (y1 - w) / ancho * lado) for x, w in v], fill=color, width=2 if color[1] < 100 else 1)
        m.paste(im, (q * (lado + 12), 0))
    ruta = INFORMES / "capturas" / f"fase2_superpuesto_{nombre}.jpg"
    m.save(ruta, quality=86)
    return ruta


def lee(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def pct(d: dict, limite: str) -> float:
    return d.get(f"dentro_de_{limite}_m_pct", float("nan"))


def main() -> int:
    from mide_mapa import CARPETA, junta, por_edificios, resume
    celdas = sorted(f.stem for f in CARPETA.glob("*.npz"))
    r, p = resume(celdas), junta(celdas)
    R = lambda k: lee(c.RESULTADOS / f"{k}.json")
    via, cop, cer, mue, ter, paq = R("viario"), R("copias"), R("cerramientos"), R("mallas_edificios"), R("terreno"), R("paquetes")

    # --- Edificios fuera de objetivo
    ed = por_edificios(p).rename_axis("id_3d").reset_index()
    ed["id_3d"] = ed.id_3d.astype("int64")
    f = gpd.read_file(c.PROCESADOS / "fichas_edificios.gpkg", layer="fichas")
    f["id_3d"] = f.id_3d.astype("int64")
    q = f.geometry.representative_point()
    f["este"], f["norte"], f["m2"] = q.x.round(1), q.y.round(1), f.area.round(1)
    ed = ed.merge(f[["id_3d", "zona", "barrio", "m2", "fecha", "dif_mds", "este", "norte"]], on="id_3d", how="left")
    # lo que se mide es el juego contra el vuelo: si el modelo municipal ya difiere lo mismo, el fallo es del dato
    ed["alto_mal"], ed["fachada_mal"] = ed.altura_m.abs() >= OBJ_EDIFICIO, ed.fachada_m >= OBJ_EDIFICIO
    # altura_m es juego menos vuelo; dif_mds, de la fase 1, es vuelo menos modelo: si el fallo viene del modelo, suman cero
    alto = np.where(ed.alto_mal & ((ed.altura_m + ed.dif_mds).abs() < .6), "el modelo municipal difiere lo mismo del vuelo de 2023", np.where(ed.altura_m <= -OBJ_EDIFICIO, "el vuelo ve algo mas alto encima, seguramente un arbol", np.where(ed.alto_mal, "altura por revisar", "")))
    ed["origen_del_fallo"] = ["; ".join(x for x in (a, "la planta del modelo 3D no coincide con la cartografia" if b else "") if x) for a, b in zip(alto, ed.fachada_mal)]
    malos = ed[ed.alto_mal | ed.fachada_mal].sort_values(["zona", "m2"], ascending=[False, False])
    malos[["id_3d", "zona", "barrio", "este", "norte", "m2", "fecha", "altura_m", "fachada_m", "fachada_p90_m", "origen_del_fallo"]].round(2).to_csv(INFORMES / "fidelidad_edificios.csv", index=False, encoding="utf-8", lineterminator="\n")
    por_barrio = []
    for nombre, g in [("Aluche", ed[(ed.zona == "nucleo") & (ed.barrio == "Aluche")]), ("Las Águilas", ed[(ed.zona == "nucleo") & (ed.barrio != "Aluche")])]:
        a, b = g.altura_m.dropna().abs(), g.fachada_m.dropna()
        por_barrio.append([nombre, n(len(a)), f"{n(a.median(), 2)} m", f"{n((a < 1).mean() * 100, 1)} %", n(len(b)), f"{n(b.median(), 2)} m", f"{n((b < 1).mean() * 100, 1)} %"])

    # --- Calles fuera de objetivo
    nombres = gpd.read_file(c.PROCESADOS / "callejero.gpkg", layer="ejes", ignore_geometry=True).drop_duplicates("cod_via").set_index("cod_via").nombre
    ca = pd.DataFrame({"cod_via": p["calle_via"], "d": np.abs(p["calle_centro"]), "este": p["calle_xy"][:, 0], "norte": p["calle_xy"][:, 1]})
    v = ca.groupby("cod_via").d.agg(cortes="size", p50_m="median", p95_m=lambda x: x.quantile(.95), max_m="max").reset_index()
    peor = ca.loc[ca.groupby("cod_via").d.idxmax()].set_index("cod_via")
    v["calle"], v["este"], v["norte"] = v.cod_via.map(nombres), v.cod_via.map(peor.este).round(1), v.cod_via.map(peor.norte).round(1)
    malas = v[v.p95_m >= OBJ_CALLE].sort_values("p95_m", ascending=False)
    malas[["cod_via", "calle", "cortes", "p50_m", "p95_m", "max_m", "este", "norte"]].round(2).to_csv(INFORMES / "fidelidad_calles.csv", index=False, encoding="utf-8", lineterminator="\n")

    cuestas = pendientes_del_terreno()
    cuestas.to_csv(INFORMES / "fidelidad_pendientes.csv", index=False, encoding="utf-8", lineterminator="\n")

    # --- Texto
    s, e, k, o = r["suelo"], r["edificios"], r["calles"], r["ortofotos"]
    alt, fac, cen, bor = e["altura_frente_al_vuelo"], e["fachadas_por_edificio_frente_a_la_cartografia"], k["centro_frente_a_la_cartografia"], k["bordes_frente_a_la_cartografia"]
    logra = lambda x, minimo=95: "cumple" if x >= minimo else "**no cumple**"
    filas = [["Altura de los edificios", "vuelo municipal de 2023", "< 1 m", f"{n(alt['p50_m'], 2)} m", f"{n(pct(alt, '1'), 1)} % de {n(alt['n'])}", logra(pct(alt, "1"))],
             ["Fachadas", "cartografía 1:1000", "< 1 m", f"{n(fac['p50_m'], 2)} m", f"{n(pct(fac, '1'), 1)} % de {n(fac['n'])}", logra(pct(fac, "1"))],
             ["Centro de las calles", "cartografía 1:1000", "< 0,5 m", f"{n(cen['p50_m'], 2)} m", f"{n(pct(cen, '0.5'), 1)} % de {n(cen['n'])} cortes", logra(pct(cen, "0.5"))],
             ["Bordes de la calzada", "cartografía 1:1000", "< 0,5 m", f"{n(bor['p50_m'], 2)} m", f"{n(pct(bor, '0.5'), 1)} % de {n(bor['n'])}", logra(pct(bor, "0.5"))],
             ["Altura del suelo a la vista", "puntos de campo oficiales", "< 0,5 m", f"{n(s['puntos_de_campo_vistos_por_el_vuelo']['p50_m'], 2)} m", f"{n(pct(s['puntos_de_campo_vistos_por_el_vuelo'], '0.5'), 1)} % de {n(s['puntos_de_campo_vistos_por_el_vuelo']['n'])}", logra(pct(s["puntos_de_campo_vistos_por_el_vuelo"], "0.5"))],
             ["Altura del suelo tapado por árboles, coches o sombra", "puntos de campo oficiales", "< 0,5 m", f"{n(s['puntos_de_campo_tapados']['p50_m'], 2)} m", f"{n(pct(s['puntos_de_campo_tapados'], '0.5'), 1)} % de {n(s['puntos_de_campo_tapados']['n'])}", logra(pct(s["puntos_de_campo_tapados"], "0.5"))]]
    foto = lambda x: f"{n(abs(x['este_m']), 2)} m al {'este' if x['este_m'] >= 0 else 'oeste'} y {n(abs(x['norte_m']), 2)} m al {'norte' if x['norte_m'] >= 0 else 'sur'}" if x.get("cuadros") else "sin medida"
    fps = {x.stem: lee(x) for x in sorted((INFORMES / "rendimiento").glob("fase2_*.json"))}
    figuras = [] if "--sin-figuras" in sys.argv else [x for x in (figura(a, *b) for a, b in CENITALES.items()) if x]
    figuras = figuras or [x for x in (INFORMES / "capturas" / f"fase2_superpuesto_{a}.jpg" for a in CENITALES) if x.exists()]
    hitos = json.loads((RAIZ / "Datos" / "hitos.json").read_text(encoding="utf-8"))["hitos"]
    revisar = int(malos.origen_del_fallo.str.contains("por revisar").sum())
    fuera_nucleo = malos[malos.zona == "nucleo"]
    al = cer.get("alambrada", {}), cer.get("verja", {}), cer.get("valla", {}), cer.get("barandilla", {}), cer.get("cerramiento_sin_especificar", {})
    supuesta = sum(x.get("km_con_altura_supuesta", 0) for x in al)
    km = via["km_por_origen_de_los_carriles"]

    t = f"""# Informe de fidelidad: fase 2

Lo genera `Herramientas/mapa/informe_fidelidad.py` con lo medido dentro de Unreal. No se edita a mano.

## En dos líneas

El mapa entero está construido: {n(r['celdas'])} celdas de 256 m, {n(paq['mallas'])} mallas y {n(paq['triangulos'] / 1e6, 1)} millones de triángulos. {'Todo lo que tenía objetivo lo cumple' if all(x[-1] == 'cumple' for x in filas) else 'No todo cumple el objetivo'}; lo que se sale va uno a uno en las listas de abajo.

Las fachadas y los comercios son provisionales: la forma, la altura y el sitio son reales, pero lo que se ve en cada pared es una suposición por época y plantas.

## Medidas

Se mide lanzando rayos contra las mallas que se ven en el juego y comparando con las fuentes oficiales. El objetivo tiene que cumplirse en al menos el 95 % de los casos.

{tabla(['Qué', 'Contra qué', 'Objetivo', 'Error mediano', 'Dentro del objetivo', 'Resultado'], filas)}

- **Suelo:** {n(s['puntos_sin_suelo'])} huecos en {n(s['de'])} puntos, uno por metro cuadrado. Entre lo que dan los datos y lo que hay en Unreal, el 95 % de los puntos difiere menos de {n(s['frente_a_los_datos']['p95_m'] * 100, 1)} cm.
- **Ejes:** lo que se compara es el centro y los bordes de la calzada construida con los de la cartografía. El eje oficial del callejero no va siempre por el centro (calles con mediana, vía de servicio o aparcamiento a un lado): la distancia mediana entre los dos es de {n(k['eje_oficial_al_centro_construido']['p50_m'], 2)} m y no se cuenta como error.
- **Calles enteras:** {n(k['vias_con_p95_bajo_50cm'])} de {n(k['vias'])} calles tienen el 95 % de sus cortes a menos de 50 cm.
- **Fachadas no encontradas** donde la cartografía pone una: {n(e['fachada_no_encontrada'])} cortes de {n(e['cortes_de_fachada']['n'] + e['fachada_no_encontrada'])}.

{tabla(['Edificios', 'Con altura medida', 'Error mediano', 'A menos de 1 m', 'Con fachada medida', 'Error mediano', 'A menos de 1 m'], por_barrio)}

Los edificios del margen de 300 m van fundidos por manzanas y sin número propio, así que no se miden uno a uno.

## Frente a la ortofoto

Comparando los bordes de las calles construidas con la foto, cuadro a cuadro de 128 m:

{tabla(['Comparación', 'Cuadros', 'Desplazamiento mediano', 'A menos de 1 m'], [[a, n(o[b]['cuadros']), foto(o[b]), f"{n(pct(o[b].get('distancia', {}), '1'), 1)} %"] for a, b in (('Juego y ortofoto PNOA', 'pnoa'), ('Juego y ortofoto municipal', 'municipal'), ('Una ortofoto con la otra', 'entre_fotos'))])}

La última fila dice cuánto se separan dos fotos oficiales entre sí: por debajo de eso, la comparación no distingue un error del juego de uno de la foto.

A la izquierda la ortofoto PNOA de 2023 y a la derecha el juego visto desde arriba, sin luces. Las líneas son las mismas en las dos: en rojo los edificios de la cartografía oficial y en amarillo las aceras.

{chr(10).join(f'![{x.stem}](capturas/{x.name})' + chr(10) for x in figuras)}
## Lo que se sale del objetivo

- **Edificios:** {n(len(malos))} de {n(len(ed))}, {n(len(fuera_nucleo))} de ellos en los dos barrios, en [fidelidad_edificios.csv](fidelidad_edificios.csv). En {n(malos.origen_del_fallo.str.contains('modelo municipal').sum())} el fallo ya viene en el modelo municipal; en {n(malos.origen_del_fallo.str.contains('un arbol').sum())}, casi todos casetas y anexos, el vuelo ve algo más alto encima, seguramente la copa de un árbol; {n(revisar)} están por revisar.
- **Calles:** {n(len(malas))}, en [fidelidad_calles.csv](fidelidad_calles.csv){', las peores ' + ', '.join(f'{x.calle} ({n(x.p95_m, 1)} m)' for x in malas.head(4).itertuples()) if len(malas) else ''}.
- **Cuestas imposibles:** {n((cuestas.clase == 'calzada').sum())} sitios de calzada y {n((cuestas.clase == 'acera').sum())} de acera suben más de un 25 %, en [fidelidad_pendientes.csv](fidelidad_pendientes.csv). Muchas son escaleras: la cartografía no las trae y salen como rampa.

## Los hitos a pie de calle

Todavía no hay fotos propias en `Referencias/`, así que las cuatro vistas de cada hito solo se han comparado con la ortofoto y con los datos oficiales. La comparación con fotos queda pendiente.

{chr(10).join(f"### {h['nombre']}{chr(10)}{chr(10)}![{h['nombre']}](capturas/fase2_{h['id']}.jpg){chr(10)}" for h in hitos if (INFORMES / 'capturas' / f"fase2_{h['id']}.jpg").exists())}
## Lo que es deducido o está pendiente

| Qué | Cuánto | Cómo se ha resuelto |
|---|---|---|
| Fachadas y locales | todos los edificios | por época, plantas y uso; PENDIENTE DE FOTO, en [fachadas_pendientes.csv](fachadas_pendientes.csv) |
| Carriles sin dato | {n(km.get('deducido', 0), 1)} de {n(sum(km.values()), 1)} km de calle | por el ancho medido entre bordillos |
| Pintura de la calzada | toda | la que corresponde a los carriles y al ancho de cada calle; ningún dato la recoge |
| Pasos de peatones | {n(via['pasos'] - via['pasos_vistos_en_la_ortofoto'])} de {n(via['pasos'])} | en OpenStreetMap, pero no se ven en la ortofoto (sombra, árbol o cruce con semáforo sin cebra) |
| Señales de tráfico sin tipo | {n(cop['senales_sin_dato'])} de {n(cop['Senales'])} | poste sin placa |
| Farolas | {n(cop['Alumbrado'])} | sitio real; tipo y orientación, por lo cerca que están de la calzada |
| Árboles | {n(cop['Arbolado'])} | sitio y altura reales; la forma, por especie |
| Árboles de patios y jardines privados | sin contar | no están en el arbolado municipal: faltan |
| Coches aparcados | los que ve el vuelo de 2023 | modelo y color inventados, sin matrícula |
| Vallas y verjas sin altura | {n(supuesta, 1)} km | altura corriente de su tipo |
| Terreno bajo árboles, coches y sombra | {n(100 - ter['suelo_visto_sin_edificios_pct'], 0)} % del suelo libre | rellenado entre medidas y cotas oficiales; el error está en la tabla de medidas |
| Escaleras | sin contar | no están en los datos: salen como rampa |
| Marquesina central del intercambiador | 1 | viene deformada en el modelo municipal; se rehace a mano en la fase 3 |
| Calles bajo las vías del intercambiador | 2 | paso inferior sin resolver; se rehace en la fase 3 |
| Interiores | todos | PENDIENTE DE FOTO |
| Fuera del mapa | — | relieve y foto aérea del IGN y volúmenes de Catastro (huella y plantas); es fondo, sin medir |
"""
    if fps:
        t += "\n## Rendimiento\n\n" + tabla(["Prueba", "Resolución", "fps medios", "95 % de los fotogramas por debajo de", "Tirones de más de 50 ms"],
                                           [[a.removeprefix("fase2_").replace("_", " "), x.get("resolucion", "—"), n(x["fps_medio"], 0), f"{n(x['ms_p95'], 1)} ms", x.get("tirones_50ms", "—")] for a, x in fps.items() if "ms_p95" in x]) + "\n"
    (INFORMES / "INFORME_FIDELIDAD.md").write_text(t, encoding="utf-8", newline="\n")
    print(f"INFORME_FIDELIDAD.md; fuera de objetivo: {len(malos)} edificios ({revisar} por revisar), {len(malas)} calles, {len(cuestas)} cuestas")
    for x in filas:
        print("  ", x[0], x[3], x[4], x[5])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
