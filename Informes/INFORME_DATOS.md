# Informe de datos: fase 1

Lo genera `Herramientas/mapa/informe.py` con los resultados de cada comprobación. No se edita a mano.

## En dos líneas

Están todos los datos para levantar los dos barrios: 11,21 km² en 206 celdas de 256 m, sin huecos en el terreno, las superficies, la cartografía ni las ortofotos. 3.497 de los 3.501 edificios tienen modelo 3D, todas las calles llevan su código oficial y los seis hitos están situados.

Tres cosas cambian lo previsto para la fase 2: el terreno de 2023 hay que corregirlo con las cotas oficiales, 46 edificios necesitan que se les alargue la base, y todo refleja la A-5 de 2023, antes de las obras.

![Altura de los edificios de los dos barrios](capturas/ambito_alturas.png)

## Qué hay

| Dato | En los dos barrios | Con el margen | Lo que falta en los barrios |
|---|---|---|---|
| Terreno y superficies de 2023, a 10 cm | 6,46 km² | 11,21 km² | nada |
| Ortofotos municipal y PNOA de 2023, a 25 cm | 6,46 km² | 11,21 km² | nada |
| Cartografía 1:1000 | 166.088 elementos | 241.578 elementos en 196 capas | nada; no trae la calzada como superficie, hay que deducirla |
| Edificios en la cartografía | 3.501 | 5.916 | — |
| Edificios con modelo 3D | 3.497 | 5.911 | 4, que suman 621 m² |
| Marquesinas, porches, ascensores y otras piezas 3D | 1.782 | 2.661 | 7 |
| Edificios con año, plantas y uso de Catastro | 3.389 | 5.691 | 110 |
| Calles con eje y código oficial | 129 | 279 | 15 plazas y calles tienen recinto, pero no eje |
| Portales numerados | 4.049 | 6.913 | nada |
| Árboles, con especie y altura | 12.071 | 19.584 | los de fincas privadas no están |
| Farolas | 7.273 | 10.887 | — |
| Bancos y papeleras | 2.543 y 2.786 | 3.581 y 4.077 | — |
| Semáforos (cruces regulados) | 1.420 (73) | 2.214 (113) | — |
| Pasos de peatones, de OpenStreetMap | 830 | 1.293 | se revisan sobre la ortofoto en la fase 2 |

155 ficheros descargados, 14,5 GB, cada uno con su origen, licencia y huella en `Datos/manifiesto.json`.

## Terreno

Hay dos modelos municipales y ninguno es bueno en todas partes. Se han comparado con las cotas medidas de la cartografía 1:1000:

| Cotas a menos de 25 cm | Terreno de 2023 | Terreno actualizado |
|---|---|---|
| Bordillos (80.611 puntos) | **97,2 %** | 92,9 % |
| Puntos sueltos en calles, parques y patios (15.621) | **93,5 %** | 56,0 % |
| Levantamientos topográficos de zonas concretas (28.255) | 53,5 % | **84,5 %** |

- **Se usa el de 2023**, porque acierta en casi todo el ámbito. El actualizado solo respeta los bordes de las calles y tiene escalones de hasta 4,0 m entre hojas.
- **Pero hay que corregirlo.** Falla en las calles estrechas en sombra y bajo árboles densos, donde el vuelo no ve el suelo. El caso más claro es la colonia entre Valmojado y Camarena, con errores de 1 a 2 m.
- **Corrección probada:** ajustarlo con las cotas oficiales y medir en cotas que no se han usado. El 95 % de los errores pasa de estar por debajo de 0,56 m a 0,35 m, y los de más de 1 m bajan del 1,7 % al 0,8 %.
- **Juntas entre hojas:** 129 m de los 12.502 m que hay dentro de los barrios tienen un escalón de más de 30 cm. Se suavizan en la fase 2.

## Edificios

- **Alturas.** Tejado municipal frente a la superficie medida en 2023, en los 3.001 edificios de más de 50 m²: diferencia mediana de 21 cm y 98,0 % a menos de 1 m. 12 difieren más de 2 m; los mayores son edificios terminados después del vuelo. Contando también los pequeños, 57 de 3.499. Metro a metro, el 77 % del tejado queda a menos de 50 cm y el 92 % a menos de 1 m.
- **Tejados.** 308 de 5.279 piezas tienen alguna cara de tejado que no es plana por más de 1 m, y 21 por más de 3 m. Trianguladas dan la misma precisión y corregirlas en automático la empeora, así que solo se revisan esas 21. La peor está en un hito: la marquesina central del intercambiador, que se rehará a mano.
- **Marquesinas, porches y ascensores.** El 79 % está a menos de 1 m del vuelo. De los demás, 171 quedan bajo algo más alto, como un árbol, 40 son posteriores al vuelo y 18 no aparecen en él: hay que mirarlos uno a uno.
- **Base.** Los volúmenes se hunden 0,8 m en el suelo (mediana), así que apoyan bien. En 46 la base queda por encima del punto más bajo de la fachada y se vería un hueco: se alargan.
- **Fechas.** El 89 % de las piezas se midieron en 2019 o antes. Eso no es un error, pero un edificio reformado después puede haber cambiado.
- **Altura y plantas de Catastro.** En los edificios de viviendas cada planta mide 3,0 m de mediana. En 2.500 de 2.604 (96 %) sale entre 2,5 y 5 m, lo normal: sirve para colocar ventanas y terrazas. En los demás usos y en lo más pequeño encajan 551 de 786; ahí las fachadas se guían por fotos y no por plantas.
- **Época.** El 81 % es de los años 60 y 70.
- **Catastro.** 110 edificios pequeños o recientes no aparecen y 4 tienen un año imposible (1370, 1600…).

## Calles

- **Códigos.** Los 279 ejes tienen código vigente y el mismo nombre en el registro oficial.
- **Longitud.** 87,7 km de ejes dentro de los barrios.
- **OpenStreetMap** aporta sentidos (106 de 153 km de calzada) y carriles (73 km). El 96 % de esa calzada queda enlazada con su calle oficial, y las líneas de OSM pasan a 50 cm del eje oficial (mediana). Va en ficheros aparte por su licencia.
- **Sin dato directo:** el aparcamiento en línea o en batería solo consta en 18 km de OSM; el resto saldrá del ancho entre aceras y de la ortofoto.
- **Semáforos:** 95 de los 113 cruces municipales coinciden con uno de OSM.
- **En obras** según OSM: 7,7 km, casi todos en la A-5 y su entorno.

## Hitos

| Hito | Dirección oficial | Centro (UTM) | Recinto | Altitud |
|---|---|---|---|---|
| Intercambiador de Aluche | código 31001872 | 435.439 · 4.470.827 | 13.648 m² | 666,0 m |
| Centro comercial Plaza Aluche | Avenida de los Poblados, 58 | 435.162 · 4.470.904 | 19.166 m² | 666,9 m |
| Mercado de Las Águilas | Calle de Blas Cabrera, 125 | 434.787 · 4.469.980 | 2.022 m² | 671,6 m |
| Calle de Rafael Finat | código 625300 | 434.501 · 4.469.992 | 38.046 m² | 677,3 m |
| Colegio La Salle Institución | Calle de Blas Cabrera, 50 | 434.230 · 4.469.992 | 23.905 m² | 680,7 m |
| Parque Aluche | Calle de Tembleque, 45 | 435.565 · 4.471.540 | 140.923 m² | 653,1 m |
| Parque de las Cruces | Avenida de los Poblados, 74 | 435.560 · 4.469.839 | 361.154 m² | 666,3 m |
| Entorno de la A-5 | código 285200 | 434.784 · 4.472.014 | 148.279 m² | 666,9 m |

![Los hitos sobre la ortofoto municipal](capturas/hitos_ortofoto.png)

- **Colegio:** la dirección vigente es calle de Blas Cabrera, 50. General Romero Basart es el nombre anterior de la misma calle, con el mismo código (333000), según el [BOCM del 28/12/2017](https://www.bocm.es/boletin/CM_Orden_BOCM/2017/12/28/BOCM-20171228-32.PDF), pág. 958. El directorio municipal de centros aún publica el nombre antiguo.
- **Plaza Aluche** no figura en el callejero como lugar. Se identifica por su edificio y su portal; la dirección coincide con la de [esMadrid](https://www.esmadrid.com/compras/centro-comercial-plaza-aluche).
- **Parque de las Cruces:** el 39 % del parque queda fuera de los dos barrios, ya en Carabanchel. Se hará entero con detalle completo.
- **Caminos de los parques.** Los de tierra vienen dibujados (8,4 km en Las Cruces). Los pavimentados, no: son el espacio entre los bordillos (11,3 km en el Parque Aluche y 22,9 km en Las Cruces) y las zonas ajardinadas. Se deducen en la fase 2 y se contrastan con los de OpenStreetMap.
- **Intercambiador:** los andenes de Cercanías van en túnel y no están en los datos municipales. Harán falta fotos.

## Lo que falta o no cuadra

342 casos dentro de los barrios, uno a uno y con coordenadas, en [datos_pendientes.csv](datos_pendientes.csv):

| Tema | Qué pasa | Casos |
|---|---|---|
| Altura | Difiere más de 2 m de la medida en 2023 | 57 |
| Altura | La base queda por encima del suelo | 46 |
| Altura | Tejado torcido en el modelo 3D | 21 |
| Altura | El vuelo de 2023 no ve esta marquesina o porche | 18 |
| Calle | Plaza o calle sin eje oficial | 15 |
| Edificio | Sin Catastro | 110 |
| Edificio | Sin modelo 3D | 11 |
| Edificio | Modelo 3D incompleto | 9 |
| Edificio | Sin año fiable | 4 |
| Edificio | En obras | 2 |
| Terreno | Escalón entre hojas del MDT 2023 | 32 |
| Terreno | El MDT 2023 se equivoca en la calle | 17 |

## Ortofotos

- **La municipal** es una ortofoto verdadera: cada tejado cae sobre su planta. Es la que vale para medir edificios.
- **La PNOA** no lo es: los edificios altos salen desplazados. En las celdas con edificios la diferencia entre las dos llega a 5,6 m, pero de media coinciden (3 cm en este y 7 cm en norte).

## Cómo se rehace

Todo está en `Herramientas/mapa`. `descarga.py` y `ortofoto.py` bajan los datos; `procesa.py` repite lo demás en orden, incluido este informe; `pruebas/test_mapa.py` lo comprueba.

Origen de los datos: Ayuntamiento de Madrid (CC BY 4.0). PNOA cedido por © Instituto Geográfico Nacional de España (CC BY 4.0). Dirección General del Catastro. © Colaboradores de OpenStreetMap (ODbL).
