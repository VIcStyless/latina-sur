#pragma once

#include "UObject/Object.h"
#include "LatinaSurControles.generated.h"

class APlayerController;
class UEnhancedInputComponent;
class UInputAction;
class UInputMappingContext;

/** Teclado, ratón y mando. Los comparten el personaje, las bicis, los coches y las avionetas. */
UCLASS()
class LATINASUR_API ULatinaSurControles : public UObject
{
	GENERATED_BODY()

public:
	/** Los controles del juego; los crea la primera vez. */
	static ULatinaSurControles* Dame();

	/** Los activa para un jugador. Se puede llamar más de una vez. */
	void Activa(const AController* Mando) const;

	/** Lo que hace lo mismo a pie y montado: la ayuda (H). */
	void Comunes(UEnhancedInputComponent* Entrada, APawn* Quien) const;

	/** X a la derecha, Y adelante. */
	UPROPERTY() TObjectPtr<UInputAction> Mover;

	/** Giro de cámara en grados. */
	UPROPERTY() TObjectPtr<UInputAction> Mirar;

	UPROPERTY() TObjectPtr<UInputAction> Saltar;
	UPROPERTY() TObjectPtr<UInputAction> Correr;
	UPROPERTY() TObjectPtr<UInputAction> Pasear;

	/** Montar, bajarse, sentarse: E o el botón de arriba del mando. */
	UPROPERTY() TObjectPtr<UInputAction> Usar;

	/** Apuntar y disparar o pegar; recargar, que en el coche es la radio; cambiar de arma. */
	UPROPERTY() TObjectPtr<UInputAction> Apuntar;
	UPROPERTY() TObjectPtr<UInputAction> Atacar;
	UPROPERTY() TObjectPtr<UInputAction> Recargar;
	UPROPERTY() TObjectPtr<UInputAction> ArmaSiguiente;
	UPROPERTY() TObjectPtr<UInputAction> ArmaAnterior;
	UPROPERTY() TArray<TObjectPtr<UInputAction>> Sacar;

	/** Los gatillos del mando: de -1, frenar, a 1, acelerar. */
	UPROPERTY() TObjectPtr<UInputAction> Gas;
	UPROPERTY() TObjectPtr<UInputAction> Claxon;

	UPROPERTY() TObjectPtr<UInputAction> Ayuda;

private:
	void Crea();

	UPROPERTY() TObjectPtr<UInputMappingContext> Contexto;
};
