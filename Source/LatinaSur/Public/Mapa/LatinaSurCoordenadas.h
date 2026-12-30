#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "LatinaSurCoordenadas.generated.h"

/** Paso entre coordenadas oficiales (EPSG:25830, metros) y posiciones de Unreal (centimetros). */
UCLASS()
class LATINASUR_API ULatinaSurCoordenadas : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** X crece hacia el este e Y hacia el sur: Unreal usa ejes a izquierdas. */
	UFUNCTION(BlueprintPure, Category = "Latina Sur|Coordenadas")
	static FVector UtmAUnreal(double Este, double Norte, double Altitud);

	UFUNCTION(BlueprintPure, Category = "Latina Sur|Coordenadas")
	static void UnrealAUtm(const FVector& Posicion, double& Este, double& Norte, double& Altitud);
};
