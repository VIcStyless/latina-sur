#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurMetro.generated.h"

class ACharacter;
class UAudioComponent;
class UStaticMeshComponent;

/**
 * El metro, al aire libre sobre los ejes de vía de la cartografía, los Cercanías que paran debajo y los postes de las demás bocas.
 * El tren para, abre, espera y sigue; quien se queda dentro sale en la estación siguiente. Los billetes los vende LatinaSurMisiones.
 */
UCLASS()
class LATINASUR_API ALatinaSurMetro : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurMetro();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;

	static ALatinaSurMetro* Del(const UWorld* Mundo);

	/** Para las pruebas y las tomas: deja el tren de una vía a estos metros de la parada; negativos, antes de llegar. */
	bool Pon(int32 Via, float Metros);

	/** Un punto del tren, en metros: x hacia delante desde su centro, y hacia la derecha y z sobre el carril. */
	FVector Dentro(int32 Via, const FVector& Metros, float* Rumbo = nullptr) const;

	/** En qué vía va el tren en el que viaja, o INDEX_NONE. */
	int32 Lleva(const ACharacter* Quien) const;
	FString Cuenta() const;

private:
	struct FTren
	{
		TArray<FVector> Via;
		int32 Desde = 0, Coches = 0;            // el primero de los suyos en Ejes y en Cajas, y cuántos lleva
		double Largo() const;
		double Para = 0, S = 0;                 // cm desde el principio de la vía: la parada y el centro del tren
		float V = 0, Abre = 0, Espera = 0;
		bool bParado = false, bHaParado = false, bAvisado = false;
	};

	static FVector En(const TArray<FVector>& Via, double S);
	void Lee(const TCHAR* Fichero);
	void Coloca(int32 K);
	void Puertas(int32 K, float Abre);
	void Arrolla(int32 K, float Delta);

	TArray<FTren> Trenes;                                               // 0 y 1, el metro; 2 y 3, Cercanías
	UPROPERTY() TArray<TObjectPtr<USceneComponent>> Ejes;               // uno por coche: los de un tren y luego los del siguiente
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Cajas;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Hojas;         // cuatro por coche: a y b de la derecha, a y b de la izquierda
	UPROPERTY() TArray<TObjectPtr<UAudioComponent>> Ruidos;
};
