#pragma once

#include "CoreMinimal.h"

class UPoseableMeshComponent;

/**
 * Coloca un cuerpo a mano, hueso a hueso: lo usan quien va en bici y quien está sentado en un banco.
 * Todo va en el espacio del componente, en centímetros: el cuerpo mira a +Y, su derecha es -X y el suelo está en Z = 0.
 */
struct LATINASUR_API FLatinaSurPostura
{
	/** Toma los huesos del cuerpo tal como están en reposo. */
	bool Empieza(UPoseableMeshComponent* Cuerpo);

	/** Vuelve a la postura de reposo. */
	void AReposo();

	/** Lleva lo calculado al cuerpo. */
	void Aplica();

	int32 Hueso(FName Nombre) const;
	FVector Donde(FName Nombre) const;

	/** Mueve un hueso, con todo lo que cuelga de él. */
	void Lleva(FName Nombre, const FVector& Sitio);

	/** Gira un hueso sobre sí mismo, con todo lo que cuelga de él. */
	void Gira(FName Nombre, const FQuat& Giro);

	/** Dobla brazo o pierna para que el extremo llegue a la meta. La articulación del medio apunta hacia el polo. */
	void Dobla(FName Raiz, FName Medio, FName Extremo, const FVector& Meta, const FVector& Polo);

	/** Cierra los dedos de las dos manos, en grados por falange. */
	void CierraManos(float Grados);

private:
	void Pon(int32 Indice, const FTransform& EnComponente);
	void Calcula(int32 Desde);

	TWeakObjectPtr<UPoseableMeshComponent> Malla;
	TArray<FTransform> Reposo, Local, Componente;
	TArray<int32> Padre;
	TMap<FName, int32> Indices;
};
