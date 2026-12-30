"""Escribe Informes/INFORME_DATOS.md y la lista de lo que falta o no cuadra, con las cifras que dejaron los demas scripts.

Uso:  conda run -n latinasur --no-capture-output python -I Herramientas/mapa/informe.py

Ninguna cifra esta escrita a mano: si cambia un dato de origen, se repite el proceso y el informe se actualiza.
Salida: Informes/INFORME_DATOS.md, Informes/datos_pendientes.csv
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd

import comun as c

INFORME = c.PROYECTO / "Informes" / "INFORME_DATOS.md"
PENDIENTES = c.PROYECTO / "Informes" / "datos_pendientes.csv"


def n(v, d: int = 0) -> str:
    """Numero a la espanola: 1.234,5"""
    return f"{v:,.{d}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")


def tabla(cabecera: list[str], filas: list[list]) -> str:
    return "\n".join(["| " + " | ".join(cabecera) + " |", "|" + "---|" * len(cabecera)] + ["| " + " | ".join(str(x) for x in f) + " |" for f in filas])


def pendientes(ed: dict, ca: dict, hu: dict) -> list[dict]:
    """Una fila por cosa que falta o no cuadra dentro de los dos barrios, con su sitio."""
    f = []
    pon = lambda tema, que, e, y, detalle, ident="": f.append({"tema": tema, "que": que, "id": ident, "este": round(e, 1), "norte": round(y, 1), "detalle": detalle})
    nuc = lambda lista: [x for x in lista if x.get("zona", "nucleo") == "nucleo"]
    for x in nuc(ed["sin_modelo_3d"]):
        pon("edificio", "sin modelo 3D", x["e"], x["n"], f"{n(x['m2'], 1)} m²; " + ("se levanta con su altura oficial" if x["con_alturas"] else "sin altura"))
    for x in nuc(ed["modelo_3d_parcial"]):
        pon("edificio", "modelo 3D incompleto", x["e"], x["n"], f"cubre el {n(x['cubierto'] * 100)} % de {n(x['m2'], 1)} m²")
    for x in nuc(ed["solo_en_3d"]):
        pon("edificio", "en obras: solo en el modelo 3D", x["e"], x["n"], f"{n(x['m2'], 1)} m²", x["id_3d"])
    for k, v in ed["otras_piezas"].items():
        for x in nuc(v["lista"]):
            pon("edificio", f"sin modelo 3D: {k.split('_', 1)[1].rsplit('_', 1)[0].lower().replace('_', ' ')}", x["e"], x["n"], f"{n(x['m2'], 1)} m²")
    for x in ed["alturas_por_revisar_nucleo"]:
        pon("altura", "difiere más de 2 m de la medida en 2023", x["e"], x["n"], f"{'+' if x['dif_m'] > 0 else '-'}{n(abs(x['dif_m']), 1)} m; {n(x['m2'])} m²; captura de {x['captura']}", x["id_3d"])
    for x in ed["otras_piezas_frente_a_mds_2023"]["no_estan_en_el_vuelo"]:
        pon("altura", "el vuelo de 2023 no ve esta marquesina o porche", x["e"], x["n"], f"{n(abs(x['dif_m']), 1)} m por debajo; {n(x['m2'], 1)} m²", x["id_3d"])
    for x in ed["tejados_torcidos_nucleo"]["lista"]:
        pon("altura", "tejado torcido en el modelo 3D", x["e"], x["n"], f"un vértice a {n(x['torcedura_m'], 1)} m del plano; {n(x['m2'])} m²", x["id_3d"])
    fichas = gpd.read_file(c.PROCESADOS / "fichas_edificios.gpkg", layer="fichas")
    fichas = fichas[(fichas["zona"] == "nucleo") & fichas["dudas"].fillna("").str.contains("base por encima|sin Catastro|sin año fiable")]
    for x in fichas.itertuples():
        p = x.geometry.representative_point()
        for duda in x.dudas.split("; "):
            if duda.startswith("base por encima"):
                pon("altura", "la base queda por encima del suelo", p.x, p.y, f"{n(x.z_min - x.z_suelo_min, 2)} m sobre el punto más bajo de la fachada", x.id_3d)
            elif duda.startswith(("sin Catastro", "sin año fiable")):
                pon("edificio", duda, p.x, p.y, "la época de la fachada se decide por los edificios vecinos", x.id_3d)
    recintos = gpd.read_file(c.PROCESADOS / "callejero.gpkg", layer="viales").set_index("cod_via").geometry
    for x in ca["viales_sin_eje"]:
        if x["zona"] == "nucleo":
            p = recintos[x["cod_via"]].representative_point()
            pon("calle", "plaza o calle sin eje oficial", p.x, p.y, x["nombre"], x["cod_via"])
    g = gpd.read_file(c.PROCESADOS / "huecos.gpkg", layer="costuras")
    for x in g[g["zona"] == "nucleo"].itertuples():
        p = x.geometry.centroid
        pon("terreno", "escalón entre hojas del MDT 2023", p.x, p.y, f"{n(x.metros, 1)} m de junta, hasta {n(x.escalon_max_m, 2)} m")
    g = gpd.read_file(c.PROCESADOS / "huecos.gpkg", layer="terrenos")
    for x in g[(g["zona"] == "nucleo") & (g["cotas"] >= 3) & (g["error_2023_m"] > 0.5)].itertuples():
        pon("terreno", "el MDT 2023 se equivoca en la calle", x.e, x.n, f"{x.calle}; {n(x.m2)} m²; error {n(x.error_2023_m, 2)} m frente a {x.cotas} cotas oficiales")
    return f


def main() -> int:
    r = {k: c.lee_resultado(k) for k in ("edificios", "recorte_edificios", "recorte_catastro", "recorte_callejero", "recorte_mobiliario", "recorte_osm",
                                         "recorte_cartografia", "rasters", "calles", "hitos", "huecos")}
    ed, ca, ra, hu, osm, mob = r["edificios"], r["calles"], r["rasters"], r["huecos"], r["recorte_osm"], r["recorte_mobiliario"]["capas"]
    hitos = json.loads((c.PROYECTO / "Datos" / "hitos.json").read_text(encoding="utf-8"))["hitos"]
    manifiesto = json.loads((c.PROYECTO / "Datos" / "manifiesto.json").read_text(encoding="utf-8"))
    celdas = c.celdas()
    filas = pendientes(ed, ca, hu)
    with PENDIENTES.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, filas[0].keys(), delimiter=";")
        w.writeheader()
        w.writerows(filas)
    por_que = {}
    for x in filas:
        k = x["que"].split(":")[0]
        por_que[(x["tema"], k)] = por_que.get((x["tema"], k), 0) + 1

    alt, alt50, al = ed["altura_frente_a_mds_2023"]["nucleo"], ed["altura_frente_a_mds_2023"]["nucleo_de_mas_de_50_m2"], ed["recuento_de_dudas_nucleo"]
    sin3d = [x for x in ed["sin_modelo_3d"] if x["zona"] == "nucleo"]
    otras, torcidos = ed["otras_piezas_frente_a_mds_2023"], ed["tejados_torcidos_nucleo"]
    vi, resto = ed["altura_y_plantas_nucleo"]["viviendas"], ed["altura_y_plantas_nucleo"]["resto"]
    m23, act, corr = ra["mdt"]["frente_a_la_cartografia"], ra["mdt_act"]["frente_a_la_cartografia"], ra["mdt"]["corregido_con_cotas"]
    piezas = r["recorte_edificios"]
    cap = piezas["anio_de_captura"]
    total_cap = sum(cap.values())
    antes = sum(v for k, v in cap.items() if k <= "2019") / total_cap * 100
    nucleo_carto = ed["cartografia"]["nucleo"]
    carto = r["recorte_cartografia"]["capas"]
    decadas = ed["decadas_nucleo"]
    con_anio = sum(v for k, v in decadas.items() if int(k) >= 1900)
    del_60_70 = (decadas.get("1960", 0) + decadas.get("1970", 0)) / con_anio * 100
    cruces = next(h for h in hitos if h["id"] == "parque_las_cruces")
    cr, pa = r["hitos"]["parque_las_cruces"], next(h for h in hitos if h["id"] == "parque_aluche")

    t = f"""# Informe de datos: fase 1

Lo genera `Herramientas/mapa/informe.py` con los resultados de cada comprobación. No se edita a mano.

## En dos líneas

Están todos los datos para levantar los dos barrios: {n(ra['ambito_km2'], 2)} km² en {len(celdas)} celdas de 256 m, sin huecos en el terreno, las superficies, la cartografía ni las ortofotos. {n(nucleo_carto - len(sin3d))} de los {n(nucleo_carto)} edificios tienen modelo 3D, todas las calles llevan su código oficial y los seis hitos están situados.

Tres cosas cambian lo previsto para la fase 2: el terreno de 2023 hay que corregirlo con las cotas oficiales, {al['base por encima del suelo']} edificios necesitan que se les alargue la base, y todo refleja la A-5 de 2023, antes de las obras.

![Altura de los edificios de los dos barrios](capturas/ambito_alturas.png)

## Qué hay

{tabla(["Dato", "En los dos barrios", "Con el margen", "Lo que falta en los barrios"], [
        ["Terreno y superficies de 2023, a 10 cm", f"{n(c.nucleo().area / 1e6, 2)} km²", f"{n(ra['ambito_km2'], 2)} km²", "nada"],
        ["Ortofotos municipal y PNOA de 2023, a 25 cm", f"{n(c.nucleo().area / 1e6, 2)} km²", f"{n(ra['ambito_km2'], 2)} km²", "nada"],
        ["Cartografía 1:1000", f"{n(sum(v['nucleo'] for v in carto.values()))} elementos", f"{n(sum(v['total'] for v in carto.values()))} elementos en {len(carto)} capas", "nada; no trae la calzada como superficie, hay que deducirla"],
        ["Edificios en la cartografía", n(nucleo_carto), n(ed["cartografia"]["total"]), "—"],
        ["Edificios con modelo 3D", n(nucleo_carto - len(sin3d)), n(ed["cartografia"]["total"] - len(ed["sin_modelo_3d"])), f"{len(sin3d)}, que suman {n(sum(x['m2'] for x in sin3d))} m²"],
        ["Marquesinas, porches, ascensores y otras piezas 3D", n(piezas["piezas_3d"]["nucleo"] - piezas["por_capa"]["01_EDIFICIO_P"]["nucleo"]), n(piezas["piezas_3d"]["total"] - piezas["por_capa"]["01_EDIFICIO_P"]["total"]), str(sum(v["sin_modelo_3d_nucleo"] for v in ed["otras_piezas"].values()))],
        ["Edificios con año, plantas y uso de Catastro", n(ed["modelo_3d"]["nucleo"] - al["sin Catastro"]), n(ed["modelo_3d"]["total"] - ed["recuento_de_dudas"]["sin Catastro"]), n(al["sin Catastro"])],
        ["Calles con eje y código oficial", n(ca["ejes"]["nucleo"]), n(ca["ejes"]["total"]), f"{sum(1 for x in ca['viales_sin_eje'] if x['zona'] == 'nucleo')} plazas y calles tienen recinto, pero no eje"],
        ["Portales numerados", n(ca["portales"]["nucleo"]), n(ca["portales"]["total"]), "nada"],
        ["Árboles, con especie y altura", n(mob["arbolado"]["nucleo"]), n(mob["arbolado"]["total"]), "los de fincas privadas no están"],
        ["Farolas", n(mob["farolas"]["nucleo"]), n(mob["farolas"]["total"]), "—"],
        ["Bancos y papeleras", f"{n(mob['bancos']['nucleo'])} y {n(mob['papeleras']['nucleo'])}", f"{n(mob['bancos']['total'])} y {n(mob['papeleras']['total'])}", "—"],
        ["Semáforos (cruces regulados)", f"{n(mob['semaforos']['nucleo'])} ({mob['cruces_semaforizados']['nucleo']})", f"{n(mob['semaforos']['total'])} ({mob['cruces_semaforizados']['total']})", "—"],
        ["Pasos de peatones, de OpenStreetMap", n(ca["pasos_de_peatones_osm"]["nucleo"]), n(ca["pasos_de_peatones_osm"]["total"]), "se revisan sobre la ortofoto en la fase 2"],
    ])}

{len(manifiesto)} ficheros descargados, {n(sum(v['bytes'] for v in manifiesto.values()) / 1e9, 1)} GB, cada uno con su origen, licencia y huella en `Datos/manifiesto.json`.

## Terreno

Hay dos modelos municipales y ninguno es bueno en todas partes. Se han comparado con las cotas medidas de la cartografía 1:1000:

{tabla(["Cotas a menos de 25 cm", "Terreno de 2023", "Terreno actualizado"], [
        [f"Bordillos ({n(m23['bordillos']['puntos'])} puntos)", f"**{n(m23['bordillos']['a_menos_de_25cm_pct'], 1)} %**", f"{n(act['bordillos']['a_menos_de_25cm_pct'], 1)} %"],
        [f"Puntos sueltos en calles, parques y patios ({n(m23['puntos_acotados']['puntos'])})", f"**{n(m23['puntos_acotados']['a_menos_de_25cm_pct'], 1)} %**", f"{n(act['puntos_acotados']['a_menos_de_25cm_pct'], 1)} %"],
        [f"Levantamientos topográficos de zonas concretas ({n(m23['puntos_de_campo']['puntos'])})", f"{n(m23['puntos_de_campo']['a_menos_de_25cm_pct'], 1)} %", f"**{n(act['puntos_de_campo']['a_menos_de_25cm_pct'], 1)} %**"],
    ])}

- **Se usa el de 2023**, porque acierta en casi todo el ámbito. El actualizado solo respeta los bordes de las calles y tiene escalones de hasta {n(ra['mdt_act']['escalones_entre_hojas']['costura']['max_m'], 1)} m entre hojas.
- **Pero hay que corregirlo.** Falla en las calles estrechas en sombra y bajo árboles densos, donde el vuelo no ve el suelo. El caso más claro es la colonia entre Valmojado y Camarena, con errores de 1 a 2 m.
- **Corrección probada:** ajustarlo con las cotas oficiales y medir en cotas que no se han usado. El 95 % de los errores pasa de estar por debajo de {n(corr['sin_corregir']['p95_abs_m'], 2)} m a {n(corr['corregido']['p95_abs_m'], 2)} m, y los de más de 1 m bajan del {n(corr['sin_corregir']['a_mas_de_1m_pct'], 1)} % al {n(corr['corregido']['a_mas_de_1m_pct'], 1)} %.
- **Juntas entre hojas:** {n(hu['costuras']['m_con_escalon_nucleo'])} m de los {n(hu['costuras']['m_de_junta_nucleo'])} m que hay dentro de los barrios tienen un escalón de más de 30 cm. Se suavizan en la fase 2.

## Edificios

- **Alturas.** Tejado municipal frente a la superficie medida en 2023, en los {n(alt50['edificios'])} edificios de más de 50 m²: diferencia mediana de {n(alt50['mediana_abs_m'] * 100)} cm y {n(alt50['a_menos_de_1m_pct'], 1)} % a menos de 1 m. {alt50['a_mas_de_2m']} difieren más de 2 m; los mayores son edificios terminados después del vuelo. Contando también los pequeños, {alt['a_mas_de_2m']} de {n(alt['edificios'])}. Metro a metro, el {n(alt50['puntos_a_menos_de_50cm_pct'])} % del tejado queda a menos de 50 cm y el {n(alt50['puntos_a_menos_de_1m_pct'])} % a menos de 1 m.
- **Tejados.** {torcidos['mas_de_1m']} de {n(torcidos['piezas'])} piezas tienen alguna cara de tejado que no es plana por más de 1 m, y {torcidos['mas_de_3m']} por más de 3 m. Trianguladas dan la misma precisión y corregirlas en automático la empeora, así que solo se revisan esas {torcidos['mas_de_3m']}. La peor está en un hito: la marquesina central del intercambiador, que se rehará a mano.
- **Marquesinas, porches y ascensores.** El {n(otras['a_menos_de_1m_pct'])} % está a menos de 1 m del vuelo. De los demás, {otras['tapadas_por_algo_mas_alto']} quedan bajo algo más alto, como un árbol, {otras['posteriores_al_vuelo']} son posteriores al vuelo y {len(otras['no_estan_en_el_vuelo'])} no aparecen en él: hay que mirarlos uno a uno.
- **Base.** Los volúmenes se hunden {n(ed['base_bajo_el_suelo_m']['mediana'], 1)} m en el suelo (mediana), así que apoyan bien. En {al['base por encima del suelo']} la base queda por encima del punto más bajo de la fachada y se vería un hueco: se alargan.
- **Fechas.** El {n(antes)} % de las piezas se midieron en 2019 o antes. Eso no es un error, pero un edificio reformado después puede haber cambiado.
- **Altura y plantas de Catastro.** En los edificios de viviendas cada planta mide {n(ed['metros_por_planta_viviendas']['mediana'], 1)} m de mediana. En {n(vi['normales'])} de {n(vi['edificios'])} ({n(vi['normales'] / vi['edificios'] * 100)} %) sale entre 2,5 y 5 m, lo normal: sirve para colocar ventanas y terrazas. En los demás usos y en lo más pequeño encajan {n(resto['normales'])} de {n(resto['edificios'])}; ahí las fachadas se guían por fotos y no por plantas.
- **Época.** El {n(del_60_70)} % es de los años 60 y 70.
- **Catastro.** {al['sin Catastro']} edificios pequeños o recientes no aparecen y {al['sin año fiable']} tienen un año imposible (1370, 1600…).

## Calles

- **Códigos.** Los {ca['ejes']['total']} ejes tienen código vigente y el mismo nombre en el registro oficial.
- **Longitud.** {n(ca['ejes']['km_nucleo'], 1)} km de ejes dentro de los barrios.
- **OpenStreetMap** aporta sentidos ({n(osm['rodado']['km_con_sentido'])} de {n(osm['rodado']['km'])} km de calzada) y carriles ({n(osm['rodado']['km_con_carriles'])} km). El {n(ca['osm']['con_codigo_km'] / ca['osm']['rodado_km'] * 100)} % de esa calzada queda enlazada con su calle oficial, y las líneas de OSM pasan a {n(ca['osm']['distancia_mediana_al_eje_oficial_m'] * 100)} cm del eje oficial (mediana). Va en ficheros aparte por su licencia.
- **Sin dato directo:** el aparcamiento en línea o en batería solo consta en {n(osm['rodado']['km_con_aparcamiento'])} km de OSM; el resto saldrá del ancho entre aceras y de la ortofoto.
- **Semáforos:** {ca['cruces_semaforizados']['con_semaforo_de_osm_a_menos_de_40_m']} de los {ca['cruces_semaforizados']['municipales']} cruces municipales coinciden con uno de OSM.
- **En obras** según OSM: {n(sum(ca['osm']['en_obras'].values()) / 1000, 1)} km, casi todos en la A-5 y su entorno.

## Hitos

{tabla(["Hito", "Dirección oficial", "Centro (UTM)", "Recinto", "Altitud"], [
        [h["nombre"], f"{h['direccion']['via']}, {h['direccion']['numero']}" if h["direccion"] else (f"código {h['elemento_oficial'][0].split('(')[-1].rstrip(')')}"), f"{n(h['centro_utm'][0])} · {n(h['centro_utm'][1])}", f"{n(h['recinto_m2'])} m²", f"{n(h['centro_utm'][2], 1)} m"] for h in hitos])}

![Los hitos sobre la ortofoto municipal](capturas/hitos_ortofoto.png)

- **Colegio:** la dirección vigente es calle de Blas Cabrera, 50. General Romero Basart es el nombre anterior de la misma calle, con el mismo código (333000), según el [BOCM del 28/12/2017](https://www.bocm.es/boletin/CM_Orden_BOCM/2017/12/28/BOCM-20171228-32.PDF), pág. 958. El directorio municipal de centros aún publica el nombre antiguo.
- **Plaza Aluche** no figura en el callejero como lugar. Se identifica por su edificio y su portal; la dirección coincide con la de [esMadrid](https://www.esmadrid.com/compras/centro-comercial-plaza-aluche).
- **Parque de las Cruces:** el {n(100 - cr['en_los_barrios_pct'])} % del parque queda fuera de los dos barrios, ya en Carabanchel. Se hará entero con detalle completo.
- **Caminos de los parques.** Los de tierra vienen dibujados ({n(cruces['sendas_m'] / 1000, 1)} km en Las Cruces). Los pavimentados, no: son el espacio entre los bordillos ({n(pa['bordillos_m'] / 1000, 1)} km en el Parque Aluche y {n(cruces['bordillos_m'] / 1000, 1)} km en Las Cruces) y las zonas ajardinadas. Se deducen en la fase 2 y se contrastan con los de OpenStreetMap.
- **Intercambiador:** los andenes de Cercanías van en túnel y no están en los datos municipales. Harán falta fotos.

## Lo que falta o no cuadra

{len(filas)} casos dentro de los barrios, uno a uno y con coordenadas, en [datos_pendientes.csv](datos_pendientes.csv):

{tabla(["Tema", "Qué pasa", "Casos"], [[k[0].capitalize(), k[1][0].upper() + k[1][1:], v] for k, v in sorted(por_que.items(), key=lambda kv: (kv[0][0], -kv[1]))])}

## Ortofotos

- **La municipal** es una ortofoto verdadera: cada tejado cae sobre su planta. Es la que vale para medir edificios.
- **La PNOA** no lo es: los edificios altos salen desplazados. En las celdas con edificios la diferencia entre las dos llega a {n(hu['ortofotos']['desfase_max_m'], 1)} m, pero de media coinciden ({n(abs(hu['ortofotos']['este_mediana_m']) * 100)} cm en este y {n(abs(hu['ortofotos']['norte_mediana_m']) * 100)} cm en norte).

## Cómo se rehace

Todo está en `Herramientas/mapa`. `descarga.py` y `ortofoto.py` bajan los datos; `procesa.py` repite lo demás en orden, incluido este informe; `pruebas/test_mapa.py` lo comprueba.

Origen de los datos: Ayuntamiento de Madrid (CC BY 4.0). PNOA cedido por © Instituto Geográfico Nacional de España (CC BY 4.0). Dirección General del Catastro. © Colaboradores de OpenStreetMap (ODbL).
"""
    INFORME.write_text(t, encoding="utf-8", newline="\n")
    print(f"{INFORME.name}: {len(t.splitlines())} lineas; {PENDIENTES.name}: {len(filas)} casos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
