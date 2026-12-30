# Informe de fidelidad: fase 2

Lo genera `Herramientas/mapa/informe_fidelidad.py` con lo medido dentro de Unreal. No se edita a mano.

## En dos líneas

El mapa entero está construido: 191 celdas de 256 m, 10.255 mallas y 15,0 millones de triángulos. Todo lo que tenía objetivo lo cumple; lo que se sale va uno a uno en las listas de abajo.

Las fachadas y los comercios son provisionales: la forma, la altura y el sitio son reales, pero lo que se ve en cada pared es una suposición por época y plantas.

## Medidas

Se mide lanzando rayos contra las mallas que se ven en el juego y comparando con las fuentes oficiales. El objetivo tiene que cumplirse en al menos el 95 % de los casos.

| Qué | Contra qué | Objetivo | Error mediano | Dentro del objetivo | Resultado |
|---|---|---|---|---|---|
| Altura de los edificios | vuelo municipal de 2023 | < 1 m | 0,21 m | 97,2 % de 3.419 | cumple |
| Fachadas | cartografía 1:1000 | < 1 m | 0,05 m | 99,8 % de 3.321 | cumple |
| Centro de las calles | cartografía 1:1000 | < 0,5 m | 0,00 m | 98,4 % de 11.702 cortes | cumple |
| Bordes de la calzada | cartografía 1:1000 | < 0,5 m | 0,00 m | 98,9 % de 23.404 | cumple |
| Altura del suelo a la vista | puntos de campo oficiales | < 0,5 m | 0,04 m | 99,7 % de 7.651 | cumple |
| Altura del suelo tapado por árboles, coches o sombra | puntos de campo oficiales | < 0,5 m | 0,06 m | 97,2 % de 20.604 | cumple |

- **Suelo:** 0 huecos en 12.517.376 puntos, uno por metro cuadrado. Entre lo que dan los datos y lo que hay en Unreal, el 95 % de los puntos difiere menos de 2,7 cm.
- **Ejes:** lo que se compara es el centro y los bordes de la calzada construida con los de la cartografía. El eje oficial del callejero no va siempre por el centro (calles con mediana, vía de servicio o aparcamiento a un lado): la distancia mediana entre los dos es de 0,45 m y no se cuenta como error.
- **Calles enteras:** 250 de 271 calles tienen el 95 % de sus cortes a menos de 50 cm.
- **Fachadas no encontradas** donde la cartografía pone una: 0 cortes de 81.612.

| Edificios | Con altura medida | Error mediano | A menos de 1 m | Con fachada medida | Error mediano | A menos de 1 m |
|---|---|---|---|---|---|---|
| Aluche | 1.895 | 0,20 m | 98,5 % | 1.832 | 0,10 m | 99,7 % |
| Las Águilas | 1.524 | 0,22 m | 95,6 % | 1.489 | 0,00 m | 99,9 % |

Los edificios del margen de 300 m van fundidos por manzanas y sin número propio, así que no se miden uno a uno.

## Frente a la ortofoto

Comparando los bordes de las calles construidas con la foto, cuadro a cuadro de 128 m:

| Comparación | Cuadros | Desplazamiento mediano | A menos de 1 m |
|---|---|---|---|
| Juego y ortofoto PNOA | 45 | 0,14 m al este y 0,21 m al sur | 68,9 % |
| Juego y ortofoto municipal | 33 | 0,06 m al oeste y 0,19 m al sur | 69,7 % |
| Una ortofoto con la otra | 161 | 0,30 m al este y 0,24 m al norte | 63,4 % |

La última fila dice cuánto se separan dos fotos oficiales entre sí: por debajo de eso, la comparación no distingue un error del juego de uno de la foto.

A la izquierda la ortofoto PNOA de 2023 y a la derecha el juego visto desde arriba, sin luces. Las líneas son las mismas en las dos: en rojo los edificios de la cartografía oficial y en amarillo las aceras.

![fase2_superpuesto_intercambiador](capturas/fase2_superpuesto_intercambiador.jpg)

![fase2_superpuesto_rafael_finat](capturas/fase2_superpuesto_rafael_finat.jpg)

![fase2_superpuesto_parque_aluche](capturas/fase2_superpuesto_parque_aluche.jpg)

## Lo que se sale del objetivo

- **Edificios:** 102 de 3.427, 102 de ellos en los dos barrios, en [fidelidad_edificios.csv](fidelidad_edificios.csv). En 63 el fallo ya viene en el modelo municipal; en 30, casi todos casetas y anexos, el vuelo ve algo más alto encima, seguramente la copa de un árbol; 3 están por revisar.
- **Calles:** 21, en [fidelidad_calles.csv](fidelidad_calles.csv), las peores Calle de Carolina Paíno (6,9 m), Calle de Cayetano Rodríguez (3,9 m), Calle de la Laguna (2,9 m), Calle de San Eusebio (2,9 m).
- **Cuestas imposibles:** 90 sitios de calzada y 195 de acera suben más de un 25 %, en [fidelidad_pendientes.csv](fidelidad_pendientes.csv). Muchas son escaleras: la cartografía no las trae y salen como rampa.

## Los hitos a pie de calle

Todavía no hay fotos propias en `Referencias/`, así que las cuatro vistas de cada hito solo se han comparado con la ortofoto y con los datos oficiales. La comparación con fotos queda pendiente.

### Intercambiador de Aluche

![Intercambiador de Aluche](capturas/fase2_intercambiador_aluche.jpg)

### Centro comercial Plaza Aluche

![Centro comercial Plaza Aluche](capturas/fase2_plaza_aluche.jpg)

### Mercado de Las Águilas

![Mercado de Las Águilas](capturas/fase2_mercado_las_aguilas.jpg)

### Calle de Rafael Finat

![Calle de Rafael Finat](capturas/fase2_rafael_finat.jpg)

### Colegio La Salle Institución

![Colegio La Salle Institución](capturas/fase2_colegio.jpg)

### Parque Aluche

![Parque Aluche](capturas/fase2_parque_aluche.jpg)

### Parque de las Cruces

![Parque de las Cruces](capturas/fase2_parque_las_cruces.jpg)

### Entorno de la A-5

![Entorno de la A-5](capturas/fase2_a5.jpg)

## Lo que es deducido o está pendiente

| Qué | Cuánto | Cómo se ha resuelto |
|---|---|---|
| Fachadas y locales | todos los edificios | por época, plantas y uso; PENDIENTE DE FOTO, en [fachadas_pendientes.csv](fachadas_pendientes.csv) |
| Carriles sin dato | 62,1 de 151,2 km de calle | por el ancho medido entre bordillos |
| Pintura de la calzada | toda | la que corresponde a los carriles y al ancho de cada calle; ningún dato la recoge |
| Pasos de peatones | 606 de 1.180 | en OpenStreetMap, pero no se ven en la ortofoto (sombra, árbol o cruce con semáforo sin cebra) |
| Señales de tráfico sin tipo | 266 de 339 | poste sin placa |
| Farolas | 10.887 | sitio real; tipo y orientación, por lo cerca que están de la calzada |
| Árboles | 20.048 | sitio y altura reales; la forma, por especie |
| Árboles de patios y jardines privados | sin contar | no están en el arbolado municipal: faltan |
| Coches aparcados | los que ve el vuelo de 2023 | modelo y color inventados, sin matrícula |
| Vallas y verjas sin altura | 50,1 km | altura corriente de su tipo |
| Terreno bajo árboles, coches y sombra | 47 % del suelo libre | rellenado entre medidas y cotas oficiales; el error está en la tabla de medidas |
| Escaleras | sin contar | no están en los datos: salen como rampa |
| Marquesina central del intercambiador | 1 | viene deformada en el modelo municipal; se rehace a mano en la fase 3 |
| Calles bajo las vías del intercambiador | 2 | paso inferior sin resolver; se rehace en la fase 3 |
| Interiores | todos | PENDIENTE DE FOTO |
| Fuera del mapa | — | terreno liso hasta el horizonte; no es un dato |

## Rendimiento

| Prueba | Resolución | fps medios | 95 % de los fotogramas por debajo de | Tirones de más de 50 ms |
|---|---|---|---|---|
| ruta | 1920x1080 | 79 | 16,1 ms | 1 |
| ruta hitos | 1920x1080 | 78 | 15,3 ms | 0 |
