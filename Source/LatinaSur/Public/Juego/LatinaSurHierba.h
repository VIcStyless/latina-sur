#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurHierba.generated.h"

class UInstancedStaticMeshComponent;
class UStaticMesh;

/** Césped de verdad alrededor de la cámara: matas que se plantan y se recogen por baldosas de 4 m, solo donde el suelo es de jardín. */
UCLASS()
class LATINASUR_API ALatinaSurHierba : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurHierba();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;

	/** Metros alrededor de la cámara con hierba. 0 la quita. */
	static float Alcance;

	/** Baldosas que puede plantar en cada fotograma. */
	static int32 Prisa;

private:
	void Planta(const FIntPoint& Cual, double Ojo);

	UPROPERTY() TArray<TObjectPtr<UStaticMesh>> Matas;
	UPROPERTY() TArray<TObjectPtr<UInstancedStaticMeshComponent>> Libres;
	UPROPERTY() TMap<FIntPoint, TObjectPtr<UInstancedStaticMeshComponent>> Puestas;      // nulo: ahí no hay césped
};
