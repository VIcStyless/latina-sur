#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"

#include "LatinaSurInstancias.generated.h"

/** Copias de una familia de modelos (arbolado, farolas, bancos...) de una celda. Lo rellena el importador. */
UCLASS()
class LATINASUR_API ALatinaSurInstancias : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurInstancias();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	FName Familia;
};