#pragma once

#include "UObject/Object.h"
#include "LatinaSurSonido.generated.h"

class UAudioComponent;
class USoundAttenuation;
class USoundBase;

/** Los sonidos del juego, sintetizados por Herramientas/audio/sonidos.py. Si falta alguno, no suena nada. */
UCLASS()
class LATINASUR_API ULatinaSurSonido : public UObject
{
	GENERATED_BODY()

public:
	static USoundBase* Dame(const FString& Nombre);
	static void Suena(const UObject* Donde, const TCHAR* Nombre, const FVector& Sitio, float Volumen = 1, float Tono = 1);
	static void Suena2D(const UObject* Donde, const TCHAR* Nombre, float Volumen = 1);

	/** Uno que sigue sonando, pegado a algo: motores, sirenas. */
	static UAudioComponent* Pega(USceneComponent* A, const TCHAR* Nombre, float Volumen = 1, float Alcance = 5000);

	/** De 0 a 1; los cambia el menú de ajustes. */
	static float General;
	static float Musica;

private:
	UPROPERTY() TMap<FString, TObjectPtr<USoundBase>> Hechos;
	UPROPERTY() TObjectPtr<USoundAttenuation> Lejos;
	static ULatinaSurSonido* Yo();
	USoundAttenuation* Alcance(float Cuanto);
};
