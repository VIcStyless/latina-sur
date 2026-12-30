#pragma once

#include "CoreMinimal.h"

namespace LatinaSur
{
	struct FResumenImportacion
	{
		int32 Mallas = 0;
		int32 Triangulos = 0;
		int32 Actores = 0;
		int32 Copias = 0;
		TArray<FString> Avisos;
	};

	/** Carpetas de una importación. Las pruebas usan otras para no tocar el mapa. */
	struct FDestinoCelda
	{
		/** Carpeta de las mallas de la celda. */
		FString Mallas;
		/** Paquete del nivel. Vacío si solo se quieren las mallas. */
		FString Nivel;
		/** Fichero con el resumen de lo que se escribió, para saber después si alguien lo ha tocado. */
		FString Registro;
		/** Carpeta de las mallas que salen de OpenStreetMap. Vacía si no puede haberlas. */
		FString MallasOsm;

		static FDestinoCelda DeCelda(const FString& Celda);
		static FDestinoCelda DeModelos();
		static FDestinoCelda DeHorizonte();
	};

	/** Fichero .lsc de una celda o de los modelos. */
	FString RutaPaquete(const FString& Nombre);

	/** Ficheros del destino que no están como los dejó el importador: retocados, añadidos o de origen desconocido. */
	TArray<FString> CambiosAMano(const FDestinoCelda& Destino);

	/**
	 * Lee el paquete, y si está a su lado el que acaba en _osm, y rehace las mallas y el nivel del destino. No toca nada fuera de Generado.
	 * Si hay cambios a mano se niega, salvo que se le diga que los pise. Devuelve falso y el motivo si no puede.
	 */
	bool Importa(const FString& RutaLsc, const FDestinoCelda& Destino, bool bPisaCambios, FResumenImportacion& Resumen, FString& Error);

	/** Borra las mallas, el nivel y el registro del destino, con el mismo cuidado que Importa. */
	bool Borra(const FDestinoCelda& Destino, bool bPisaCambios, FString& Error);
}