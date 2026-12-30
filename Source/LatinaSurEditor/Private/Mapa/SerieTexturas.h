#pragma once

#include "CoreMinimal.h"

class UTexture2DArray;

namespace LatinaSur
{
	/**
	 * Junta <Prefijo>_00.png, <Prefijo>_01.png... de Datos/procesados/texturas en un solo Texture2DArray dentro de Generado/Texturas, y lo guarda.
	 * Todas las imágenes tienen que medir lo mismo. Nulo y el motivo en Error si no puede.
	 */
	UTexture2DArray* ImportaSerie(const FString& Prefijo, const FString& Nombre, bool bColor, bool bRepite, FString& Error);
}