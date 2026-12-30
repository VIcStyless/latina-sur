#pragma once

#include "CoreMinimal.h"
#include "Engine/StaticMeshActor.h"

#include "LatinaSurEdificio.generated.h"

/** De dónde sale el aspecto de una fachada. */
UENUM(BlueprintType)
enum class ELatinaSurFachada : uint8
{
	/** Tipología de la época, sin ninguna foto del edificio. */
	PendienteDeFoto,
	ConReferencia,
	Terminada
};

/** Edificio real del mapa con sus datos públicos. Lo coloca el importador de celdas: la malla sale del modelo 3D municipal. */
UCLASS()
class LATINASUR_API ALatinaSurEdificio : public AStaticMeshActor
{
	GENERATED_BODY()

public:
	/** ID_3D del Ayuntamiento de Madrid. Negativo si el edificio no está en el modelo 3D y se levantó con su altura oficial. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	int64 IdMunicipal = 0;

	/** Año de construcción según Catastro. 0 si no consta. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	int32 Anio = 0;

	/** Plantas que más superficie ocupan, según Catastro. 0 si no consta. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	int32 Plantas = 0;

	/** Uso según Catastro (INSPIRE). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	FName Uso;

	/** Estilo provisional, deducido de la época y el uso. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	FName Estilo;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Latina Sur")
	ELatinaSurFachada Fachada = ELatinaSurFachada::PendienteDeFoto;
};