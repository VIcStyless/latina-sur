# Fuentes, licencias y atribución

Última revisión: 24/12/2026. Regla: ningún dato ni asset entra en el proyecto sin estar aquí con su licencia.

**Dónde está cada cosa**

- La lista de lo que se descarga: `Herramientas/mapa/fuentes.yml`.
- El origen exacto, la fecha, el tamaño y el SHA-256 de cada fichero: [Datos/manifiesto.json](Datos/manifiesto.json) (138 ficheros, 13,0 GB, bajados el 24/12/2026).
- Para comprobar que nada ha cambiado: `descarga.py --verifica`. Para saber si hay ediciones nuevas: `descarga.py --novedades`.

## Ayuntamiento de Madrid

Licencia **CC BY 4.0**: permite uso comercial y obras derivadas citando el origen. Atribución: «Origen de los datos: Ayuntamiento de Madrid».

Los ficheros del Geoportal se bajan de `servpub.madrid.es`, el servidor de descargas del propio Ayuntamiento. Los demás, de `datos.madrid.es`.

| Dato | Edición | Tamaño | Para qué |
|---|---|---|---|
| Límites oficiales de barrios y término municipal | 18 y 21/09/2026 | 0,2 MB | Ámbito |
| Edificios en 3D con cubiertas, por barrios (Aluche, Las Águilas y los 7 vecinos; Casa de Campo, del fichero del distrito 09) | 08/11/2026 (distrito 09: 13/10/2026) | 210 MB | Volumen de cada edificio |
| Alturas de edificios | 28/07/2026 | 50 MB | Edificios sin modelo 3D y cuerpos a distinta altura |
| Cartografía 1:1000 en 3D, distritos 09, 10 y 11 | 17/11/2026 | 167 MB | Aceras, bordillos, muros, caminos, cotas |
| Túneles y cartografía de precisión 1:500 | 13/11/2026 | 78 MB | Pasos inferiores; la 1:500, sin usar todavía |
| Modelo del terreno MDT 2023, 20 hojas a 10 cm | 21/05/2025 | 4,2 GB | Terreno del juego |
| Modelo de superficies MDS 2023, 20 hojas a 10 cm | 21/05/2025 | 5,1 GB | Contraste de alturas |
| Modelo del terreno actualizado (malla, triángulos y líneas de ruptura) | 16/03 a 31/10/2026 | 2,6 GB | Solo contraste: ver `Informes/INFORME_DATOS.md` |
| Ortofoto verdadera, vuelo de mayo de 2023, a 25 cm | 2023 | 93 MB | Medir edificios |
| Callejero oficial: direcciones, viales y barrios | 21/12/2026 | 37 MB | Códigos, nombres y portales |
| Ejes rotulados, recintos de viales y subviales | 24/12/2026 | 48 MB | Eje y recinto de cada calle |
| Manzanas | 22/04/2026 | 10 MB | Manzanas |
| Número de carriles por calle | 12/05/2021 | 1,9 MB | Contraste con OpenStreetMap; es antiguo |
| Arbolado con especies y zonas verdes | 09/07 y 25/09/2026 | 63 MB | Vegetación |
| Semáforos, cruces regulados, carril bici y plazas de movilidad reducida | 07/09 a 23/12/2026 | 10 MB | Señalización |
| Farolas, bancos, papeleras, mesas, fuentes, juegos, mupis, contenedores y aseos | 16/02 a 24/12/2026 | 73 MB | Mobiliario urbano |
| Mercados, centros educativos, parques y monumentos | 23/12/2026 | 4,9 MB | Situar los hitos |

No hay un conjunto municipal de pasos de peatones: salen de OpenStreetMap y se contrastan con la ortofoto.

## Instituto Geográfico Nacional (IGN/CNIG)

Licencia compatible con **CC BY 4.0**. Atribución: «PNOA cedido por © Instituto Geográfico Nacional de España (scne.es)».

| Dato | Origen | Estado |
|---|---|---|
| Ortofoto PNOA, vuelo de julio de 2023, a 25 cm | WMS `https://www.ign.es/wms-inspire/pnoa-ma`, capa `OI.OrthoimageCoverage` | descargada, 105 MB |
| Modelo del terreno de 25 m, 32 × 32 km alrededor del barrio | WCS `https://servicios.idee.es/wcs-inspire/mdt`, cobertura `Elevacion25830_25` | descargado el 25/12/2026, 3,3 MB. Es el relieve del fondo (`horizonte.py`); dentro del barrio manda el municipal, mucho más fino |
| Ortofoto PNOA de los alrededores: 11 km a 1,3 m y 32 km a 3,9 m | El mismo WMS | descargada el 25/12/2026, 46 MB. Color del fondo |
| LiDAR, 3.ª cobertura 2022-2025, 5 puntos/m² | [Centro de Descargas](https://centrodedescargas.cnig.es/CentroDescargas/lidar-tercera-cobertura) | manual y opcional: pide un CAPTCHA y solo lo puede bajar el usuario |

## Catastro (INSPIRE)

Licencia propia de la Dirección General del Catastro (v1.0, julio de 2016), leída entera. Atribución: «Información de origen: Dirección General del Catastro». Consecuencias:

- Se puede usar, también con fines comerciales, si los datos se **transforman**. Los originales **no se redistribuyen**: por eso `Datos/brutos` y `Datos/procesados` no se versionan ni se publican.
- El resultado no puede llamarse «cartografía catastral» ni «información catastral».
- De los municipios vecinos y del resto de Madrid salen los volúmenes del fondo (`horizonte.py`): cajas con la huella y las plantas de cada edificio. El color de las paredes es inventado.
- Se usa para año de construcción, plantas y uso. Origen: [servicio ATOM](https://www.catastro.hacienda.gob.es/INSPIRE/buildings/28/ES.SDGC.bu.atom_28.xml). Edición del 21/08/2026, 117 MB, descargada.

## OpenStreetMap

Licencia **ODbL**. Atribución: «© Colaboradores de OpenStreetMap». Una base de datos derivada hay que compartirla con la misma licencia, así que lo que sale de OSM vive en ficheros aparte (`Datos/procesados/osm/`) y no se mezcla con los datos municipales. Una prueba automática lo vigila.

- Uso: carriles, sentidos, pasos de peatones, aparcamiento, vías de metro y tren.
- Lo que deriva de ahí: marcas viales, orientación de semáforos y señales, postes de parada, vías y la ruta de prueba. Va en `<celda>_osm.lsc`, en `Content/LatinaSur/Generado/MallasOSM` y en `Datos/procesados/osm/`.
- Origen: [extracto de Madrid de Geofabrik](https://download.geofabrik.de/europe/spain/madrid-latest.osm.pbf), edición del 24/12/2026, 86 MB, descargado.

## Solo consultado

No se ha copiado ni descargado nada de estas páginas al proyecto; sirven para verificar un dato.

| Página | Qué confirma |
|---|---|
| [BOCM n.º 308, 28/12/2017](https://www.bocm.es/boletin/CM_Orden_BOCM/2017/12/28/BOCM-20171228-32.PDF), pág. 958 | General Romero Basart pasa a llamarse Blas Cabrera |
| [esMadrid, Plaza Aluche](https://www.esmadrid.com/compras/centro-comercial-plaza-aluche) | Dirección del centro comercial |
| [ForgeGUI](https://www.forgegui.com/) y [una guía de terceros](https://www.nilo.io/articles/how-forgegui-works-roblox) | Que se usa desde su web y exporta PNG. No se encontró ni API ni servidor MCP (25/12/2026) |
| [Diario de Madrid](https://diario.madrid.es/blog/notas-de-prensa/las-obras-de-soterramiento-de-la-a-5-cumplen-con-el-calendario-para-que-el-tunel-se-finalice-en-noviembre-de-2026/) | Obras de soterramiento de la A-5 |

## Sin comprobar: no usar todavía

- Paradas y líneas de la EMT y del Consorcio de Transportes (`datos.crtm.es`): falta leer su licencia.
- Mapillary: pide una cuenta y una clave propias del usuario. Sin ellas no se puede consultar.
- Panoramax no tiene ninguna foto dentro del barrio y la API de KartaView no respondió (24/12/2026).

## Imágenes de fachadas

| Origen | Condiciones |
|---|---|
| Fotos propias en `Referencias/<lugar>/` | Son del usuario. No se versionan: pueden contener caras o matrículas. |
| Google Maps y Street View | **Prohibido** descargar, extraer, calcar o reconstruir. Solo consulta visual a mano del usuario. |
| Wikimedia Commons, fotos situadas dentro del ámbito | `Herramientas/mapa/fotos_abiertas.py` baja solo las de licencia libre (1.511 de 1.512) a `Referencias/Wikimedia`, con autor, licencia y página de cada una en `indice.csv`. Se usan **para mirar** colores, materiales y rótulos: ninguna va dentro del juego. Las miradas de cerca: la estación de Aluche, la fachada de Plaza Aluche en 2007 (`1876898_CentroComercialAluche.jpg`, dominio público) y la biblioteca (`180593004…`, CC BY-SA 4.0). Si alguna llegara a usarse como textura, habría que citar a su autor aquí. |
| Las 8 imágenes que mandó el usuario el 24/12/2026 | Solo para mirar: varias llevan marca de agua o salen de webs. No van dentro del juego. |

## Assets del juego

| Asset | Origen | Licencia |
|---|---|---|
| Superficies: asfaltos, baldosas, granito, hormigón, ladrillos, enfoscado, teja, chapa, césped, tierra, grava y cortezas | 23 materiales de [Poly Haven](https://polyhaven.com/license) a 2K, descargados el 25/12/2026 (lista en `fuentes.yml`) y ajustados de color en `Herramientas/mapa/texturas.py` | CC0 1.0 |
| Hojas, agua, manchas, balasto y ventanas | Dibujadas por programa: `Herramientas/mapa/texturas.py` | Obra propia |
| Modelos de árboles, coches, farolas, semáforos, señales y mobiliario | Modelados por programa: `Herramientas/mapa/modelos.py`. Los coches no copian ninguna marca y no llevan matrícula. | Obra propia |
| Vecinos y protagonista (17 adultos ficticios) | Creados con `Herramientas/blender/personas.py` y MPFB. Cuerpos, pieles, ropa y pelo salen de los [paquetes CC0 de MakeHuman](https://static.makehumancommunity.org/assets/assetpacks.html); las prendas se retocan para quitar logotipos | [CC0](https://static.makehumancommunity.org/about/license.html): uso libre, sin obligación de citar. Los paquetes marcados CC-BY no se usan. Ninguna cara es de una persona real. |
| Animaciones de andar, correr y saltar | Las de las plantillas de Unreal Engine 5.9, pasadas al esqueleto de los vecinos | EULA de Unreal Engine: solo dentro del juego |
| Animaciones de golpear y de caer | Plantillas de combate y de disparos de Unreal Engine 5.9 (`Content/Characters/Mannequins/Anims`), pasadas al esqueleto de los vecinos | EULA de Unreal Engine: solo dentro del juego |
| Pistola y fusil (`Content/Weapons`, 9 MB) | Plantilla de disparos de Unreal Engine 5.9. No llevan marca ni imitan un modelo real | EULA de Unreal Engine: solo dentro del juego |
| Avionetas, motos, autobús, señales de los encargos, humo y lluvia | Modelados por programa: `modelos_aviones.py`, `modelos_moto.py`, `modelos_coches.py` y `modelos_juego.py`. Diseños propios, sin marca | Obra propia |
| Sonidos, las tres emisoras de radio, la música de inicio y la del tráiler | Compuestos y sintetizados por programa: `Herramientas/audio/sonidos.py`. Sin muestras ajenas | Obra propia |
| Letra de la interfaz (Barlow Condensed) | [Google Fonts](https://fonts.google.com/specimen/Barlow+Condensed) | SIL Open Font License 1.1, con su texto en `Content/LatinaSur/Interfaz/Fuentes/OFL.txt` |
| Plano del menú y del minimapa | Dibujado por programa desde la cartografía municipal y OpenStreetMap: `Herramientas/mapa/mapa_juego.py` | Los datos conservan su licencia (CC BY 4.0 y ODbL) |
| Historia, personajes, rótulos y diálogos | Escritos para este juego | Obra propia |
| Centro comercial «La Bóveda» (`comercial.py`) | Volumen y altura, del modelo municipal. Tiendas, rótulos y galerías interiores, inventados: el interior es interpretado, no el plano real | Obra propia sobre datos CC BY 4.0 |
| Andenes de Cercanías de Aluche (`cercanias.py`) | Trazado de las dos vías y de los andenes, de OpenStreetMap: por eso van en `E01_S00_osm.lsc`, en `Generado/MallasOSM` y en `cercanias_osm.csv`. La profundidad, el vestíbulo y la decoración son interpretados: no hay plano público | ODbL lo que sale de OpenStreetMap; lo demás, obra propia |
| Personaje provisional (`Content/Characters/Mannequins`, 98 MB) | Maniquí de las plantillas de Unreal Engine 5.9, copiado de `Templates/TemplateResources` | EULA de Unreal Engine: solo se puede distribuir dentro del juego. Se cambia en la fase 3. |

## Versión web y Android

| Pieza | Origen | Licencia |
|---|---|---|
| three.js 0.188.0, con sus sombras en cascada y su cielo (`Web/juego/lib`) | Paquete oficial de npm, 25/12/2026 | MIT, con su texto en `LICENSE-three.txt` |
| Barrio ligero, coches, personas, mapa y sonidos (`Web/juego/datos`) | `Herramientas/web/exporta.py` los saca de los mismos datos y modelos que la versión de Windows. Lo que viene de OpenStreetMap va en ficheros aparte (`*_osm.bin`) | La de cada fuente: CC BY 4.0, ODbL (los `_osm`) y obra propia |
| Animaciones de andar, correr, nadar y montar | Calculadas por programa (`js/gente.js`). Las de Unreal no se usan fuera de Unreal | Obra propia |
| Aplicación de Android (`Android/`) | Código propio. Se monta con aapt2, D8 y apksig de Google, clases de Android publicadas por Robolectric (AOSP) y JDK de Eclipse Temurin. Nada de eso va dentro de la aplicación | Apache 2.0 y GPL 2 con excepción de classpath |
| Tráiler | Escenas rodadas con el motor del juego (`trailer.py`) y retocadas con un modelo de vídeo abierto que corre en este PC, [FastWan 2.2 TI2V 5B](https://huggingface.co/FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers). La última cartela avisa de que no es el juego en marcha. Ninguna persona real y nada de otros juegos | Obra propia; el modelo es Apache 2.0 |
| Logotipo e icono: toldo, placa de calle y un águila | Dibujados por programa: `interfaz.py` y `Herramientas/web/icono.py`. No imitan los de ningún otro juego | Obra propia |

El tono del césped, la tierra y el asfalto sale de la media de color de la ortofoto municipal a 1 m (CC BY 4.0); la foto en sí no va en el juego.

El plugin Unreal MCP avisa de que lo que transmite al modelo de lenguaje es «Licensed Technology» según el EULA, y de que el usuario responde de que su proveedor no lo use para entrenar modelos (sección 6(e)).
