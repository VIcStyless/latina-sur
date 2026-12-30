#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurEfectos.generated.h"

class UInstancedStaticMeshComponent;
class UPointLightComponent;

/** Lo que dura un instante: trazas de bala, polvo de los impactos, chispas y el humo de un coche que arde. */
UCLASS()
class LATINASUR_API ALatinaSurEfectos : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurEfectos();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;

	static ALatinaSurEfectos* Del(const UWorld* Mundo);

	void Traza(const FVector& Desde, const FVector& Hasta);
	void Impacto(const FVector& Donde, const FVector& Normal, bool bMetal);
	void Humo(const FVector& Donde, float Tamano, float Negro);

	/** Un coche que revienta: hace daño a lo que tiene cerca. */
	void Revienta(const FVector& Donde, AActor* DeQuien);

private:
	struct FMota { FVector P, V; float Vida, Dura, Tamano, Crece, Tono; int32 Tipo; };

	UPROPERTY() TArray<TObjectPtr<UInstancedStaticMeshComponent>> Capas;     // traza, polvo, chispa, fuego
	UPROPERTY() TObjectPtr<UPointLightComponent> Destello;
	TArray<FMota> Motas;
	float Luz = 0;
};
