#pragma once

#include "CoreMinimal.h"

struct FLatinaSurEncuadre;
class UWorld;

namespace LatinaSur
{
	struct FAjustesFoto
	{
		FIntPoint Tamano = FIntPoint(1600, 900);
		int32 Fotogramas = 24;
		bool bSoloColor = false;
	};

	/**
	 * Fotografía los encuadres uno detrás de otro, un fotograma por tic del editor para que se asienten la luz, las sombras y las texturas.
	 * Al acabar llama a Fin con las rutas de los PNG, o con el motivo si algo falla.
	 */
	void Fotografia(UWorld& Mundo, const FString& Carpeta, const TArray<FLatinaSurEncuadre>& Encuadres, const FAjustesFoto& Ajustes, TFunction<void(const TArray<FString>& Rutas, const FString& Error)> Fin);
}