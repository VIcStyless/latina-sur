#pragma once

#include "Components/ActorComponent.h"
#include "LatinaSurRecorrido.generated.h"

/**
 * Lleva al personaje por una ruta y apunta dónde se atasca, dónde se cae y cuánto tarda cada fotograma.
 * La ruta es un CSV con x,y,z del suelo en cm del juego, un punto por línea, como lo escribe Herramientas/mapa/ruta.py.
 */
UCLASS()
class LATINASUR_API ULatinaSurRecorrido : public UActorComponent
{
	GENERATED_BODY()

public:
	ULatinaSurRecorrido();

	/** @param Velocidad En m/s. @param CadaCuanto Metros entre capturas; 0, sin capturas. @return false si la ruta no se puede leer. */
	bool Empieza(const FString& Ruta, float Velocidad, float CadaCuanto, bool bSalirAlAcabar);

	virtual void TickComponent(float Delta, ELevelTick Tipo, FActorComponentTickFunction* Esta) override;

private:
	void Planta(int32 Punto);
	void Apunta(const TCHAR* Que);
	void Acaba();

	struct FSuceso
	{
		FString Que;
		FVector Donde;
	};

	TArray<FVector> Puntos;
	TArray<FSuceso> Sucesos;
	TArray<float> Milisegundos;
	TArray<TPair<float, FVector>> Tirones;
	FString Nombre;
	int32 Siguiente = 0;
	float VelocidadCm = 0;
	float MetrosFoto = 0;
	float MetrosDesdeFoto = 0;
	int32 Fotos = 0;
	int32 FotogramasSinMedir = 0;
	double Metros = 0;
	double Segundos = 0;
	double SegundosPlantado = 0;
	double SegundosQuieto = 0;
	bool bPlantado = false;
	bool bSalir = false;
	FVector Anterior = FVector::ZeroVector;
};
