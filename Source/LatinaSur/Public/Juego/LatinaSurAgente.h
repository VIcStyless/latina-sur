#pragma once

#include "GameFramework/Character.h"
#include "LatinaSurAgente.generated.h"

class ULatinaSurArmas;

/** Quien persigue al jugador a pie: la policía, o los matones de una misión. Todos adultos y ficticios. */
UCLASS()
class LATINASUR_API ALatinaSurAgente : public ACharacter
{
	GENERATED_BODY()

public:
	ALatinaSurAgente(const FObjectInitializer& Crea);
	virtual void Tick(float Delta) override;
	virtual float TakeDamage(float Cuanto, const FDamageEvent& Como, AController* DeQuien, AActor* Con) override;

	/** Bando 0, policía; 1, matón. */
	static ALatinaSurAgente* Crea(UWorld* Mundo, const FVector& Suelo, float Hacia, int32 Bando, int32 Arma = 1);

	int32 Bando = 0;
	bool bCaido = false, bVe = false;
	float Vida = 100;

	/** Espera quieto hasta que el jugador se acerque a menos de esto, en cm; 0, va a por él desde el principio. */
	float Aguarda = 0;

private:
	FVector Rodea(const FVector& Va) const;

	UPROPERTY() TObjectPtr<ULatinaSurArmas> Armas;
	UPROPERTY() TObjectPtr<class UStaticMeshComponent> Gorra;
	TArray<FVector2D> Camino;
	int32 Paso = 0;
	float Mira = 0, Piensa = 0, Tira = 1, Descansa = 0, Desvio = 0, Quieto = 0;
	FVector Va = FVector::ZeroVector;
};
