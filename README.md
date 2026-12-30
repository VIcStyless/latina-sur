# Latina Sur

Las Águilas y Aluche, calle a calle y a escala real, en un juego gratuito de mundo abierto. Hay versión para Windows, para Android y para el navegador.

![Las Águilas al amanecer, desde el aire](Web/img/portada.webp)

Cada calle, cada edificio y cada cuesta sale de los datos públicos de Madrid. La historia, los personajes, las tiendas y las marcas son inventados.

[![Ver el tráiler](Web/img/trailer.webp)](https://github.com/VIcStyless/latina-sur/releases/latest/download/LatinaSur_trailer.mp4)

El tráiler está hecho con escenas del motor del juego, retocadas después con un modelo de vídeo: no enseña el juego en marcha. Las fotos de la [página](Web/index.html) sí son capturas tal cual.

## Jugar

Todo está en la [última versión publicada](https://github.com/VIcStyless/latina-sur/releases/latest).

| Versión | Qué trae | Qué pide |
|---|---|---|
| Windows | El juego completo: historia, coches, motos, bicis, avionetas, metro, combate, policía e interiores | Windows 10 u 11 de 64 bits y una gráfica con DirectX 12. Probado en una RTX 3060 de 12 GB, a 1080p: de 64 a 78 fps según el sitio y la hora |
| Navegador | El barrio entero a pie, en coche, moto, bici y avioneta, con cuatro de las cinco misiones y los nueve trabajos sueltos. Sin combate ni policía | Un navegador reciente con WebGL 2 |
| Android | Lo mismo que el navegador, con botones en la pantalla y sin conexión | Android 8 o posterior. No se ha probado en un teléfono de verdad |

Windows puede avisar de que no conoce el programa, porque no va firmado. El APK tampoco viene de una tienda: el teléfono pedirá permiso para instalarlo.

## Qué hay en el barrio

- Los dos barrios enteros y 300 m más alrededor, con su relieve, sus árboles, sus farolas y sus 16.000 coches aparcados.
- Se puede entrar en el mercado, la biblioteca, el centro comercial, el colegio y la estación de Aluche. Los interiores son una interpretación, no un plano.
- Tres protagonistas, cinco misiones, nueve trabajos sueltos y doce azulejos escondidos.
- Tráfico con sentidos y semáforos, metro y Cercanías con trenes, noche, lluvia y radio.
- En el colegio no hay armas ni violencia, y solo se entra fuera del horario lectivo.

## Lo que le falta

- Las fachadas de las que no hay foto con licencia abierta son provisionales: siguen el tipo de edificio, su año y sus plantas.
- En unos 165 carriles el tráfico todavía roza algún árbol, farola o contenedor.
- Hay 102 edificios y 21 calles con más error del que nos habíamos puesto como límite. Las medidas están en [Informes/INFORME_FIDELIDAD.md](Informes/INFORME_FIDELIDAD.md).
- La interfaz se dibuja por código; no usa UMG.

## Cómo se construye

El mapa no está en el repositorio: se rehace con los scripts a partir de los datos oficiales (13 GB de descarga). Hacen falta Windows, Unreal Engine 5.9, Visual Studio 2022 con C++, Miniforge y Blender 5.3.

```powershell
# 1. Entorno de Python con GDAL y ficheros de las plantillas de Unreal, que se copian de tu instalación
conda create -n latinasur --file Herramientas/entorno.lock.txt
python Herramientas/unreal/plantillas.py

# 2. Datos: descarga, geometría, tráfico y modelos
conda run -n latinasur python -I Herramientas/mapa/descarga.py
conda run -n latinasur python -I Herramientas/mapa/ortofoto.py
conda run -n latinasur python -I Herramientas/mapa/procesa.py

# 3. Compila LatinaSurEditor, abre el editor y mete el mapa
python Herramientas/unreal/materiales.py
python Herramientas/unreal/mapa.py todo

# 4. Paquete de Windows, versión web y APK
python Herramientas/unreal/empaqueta.py cocina
conda run -n latinasur python -I Herramientas/web/exporta.py
python Herramientas/android/monta.py 0.1.0
```

Las personas se hacen con `Herramientas/blender/personas.py` y los sonidos con `Herramientas/audio/sonidos.py`. Cada script explica al principio lo que hace.

| Carpeta | Contenido |
|---|---|
| `Source/` | El juego en C++ y el importador del mapa |
| `Herramientas/` | Lo que baja los datos, construye el barrio, hace los modelos y prueba el juego |
| `Web/` | La página y el juego del navegador, con three.js |
| `Android/` | La aplicación de Android que lleva dentro la versión web |
| `Informes/` | Medidas de fidelidad del mapa |

## De dónde salen los datos

- Edificios, cartografía, arbolado y mobiliario urbano: © Ayuntamiento de Madrid, datos abiertos (CC BY 4.0).
- Relieve y ortofoto: Instituto Geográfico Nacional, PNOA (CC BY 4.0, scne.es).
- Años y plantas de los edificios: Dirección General del Catastro.
- Carriles, sentidos, pasos, semáforos y vías: © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL 1.0). Lo que deriva de ahí se ofrece con la misma licencia en `latina-sur-datos-osm-0.1.0.zip`, dentro de cada versión publicada.
- Personas: MakeHuman (CC0). Texturas: Poly Haven (CC0). Letra: Barlow Condensed (OFL 1.1). Motor de la versión web: three.js (MIT).

El detalle, con fechas y direcciones, está en [FUENTES.md](FUENTES.md).

El código no tiene todavía una licencia abierta: puedes leerlo y compilarlo para ti, pero no redistribuirlo.

Latina Sur es un juego de aficionados. No tiene relación con el Ayuntamiento de Madrid, Metro, Renfe ni ninguna empresa del barrio, y no sale ninguna persona real. Usa Unreal® Engine. Unreal® es una marca o marca registrada de Epic Games, Inc. en Estados Unidos y en otros países. Unreal® Engine, Copyright 1998–2026, Epic Games, Inc. Todos los derechos reservados.
