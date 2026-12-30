#pragma once

#include "CoreMinimal.h"

struct FMallaCelda;
class UStaticMesh;

namespace LatinaSur
{
	/** Todo lo que escriben los scripts cuelga de aquí. El importador se niega a tocar nada fuera. */
	inline const FString RaizGenerado = TEXT("/Game/LatinaSur/Generado");

	/** Busca MI_LS_<Nombre> o M_LS_<Nombre> en Generado/Materiales. Nulo si aún no existe. */
	class UMaterialInterface* Material(const FString& Nombre);

	/**
	 * Crea en Carpeta, o pone al día si ya existe, una malla por entrada, y las compila juntas: Nanite sin simplificar, colisión con
	 * los mismos triángulos que se ven y UV de precisión completa. Devuelve las mallas en el orden de las entradas, sin guardar.
	 */
	TArray<UStaticMesh*> ConstruyeMallas(TConstArrayView<FMallaCelda> Entradas, const FString& Carpeta, TArray<FString>& Avisos);

	/** Guarda los paquetes en disco. Devuelve los que no se han podido guardar. */
	TArray<FString> GuardaPaquetes(const TArray<UPackage*>& Paquetes);
}