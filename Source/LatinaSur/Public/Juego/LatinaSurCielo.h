#pragma once

#include "GameFramework/Actor.h"
#include "LatinaSurCielo.generated.h"

class ADirectionalLight;
class UAudioComponent;
class APostProcessVolume;
class UMaterialParameterCollection;
class UExponentialHeightFogComponent;
class UMaterialInstanceDynamic;
class USpotLightComponent;
class UVolumetricCloudComponent;
class USkyAtmosphereComponent;
class UStaticMeshComponent;

/** La hora y el tiempo: mueve el sol por el cielo de Madrid, saca la luna, enciende las farolas cercanas y hace llover. */
UCLASS()
class LATINASUR_API ALatinaSurCielo : public AActor
{
	GENERATED_BODY()

public:
	ALatinaSurCielo();
	virtual void BeginPlay() override;
	virtual void Tick(float Delta) override;
	virtual void EndPlay(const EEndPlayReason::Type Por) override;

	static ALatinaSurCielo* Del(const UWorld* Mundo);

	/** Los pasos de luz que pone ahora mismo la cámara del juego, para que el tráiler parta de ahí. */
	float LuzDeCamara() const;
	static bool EsDeNoche(const UWorld* Mundo);

	/** Cuánta vida hay en la calle a esta hora, de 0,2 a 1. */
	static float Bullicio(const UWorld* Mundo);

	void PonHora(float Cual);
	FString Reloj() const;

	float Hora = 17;                     // de 0 a 24
	int32 Dia = 1;
	float MinutosPorHora = 2;            // minutos de verdad que dura cada hora; 0, el tiempo parado
	float Lluvia = 0, QuiereLluvia = 0;  // de 0 a 1
	float Nublado = .33f;                // cuánto cielo tapan las nubes de buen tiempo, de 0 a 1

private:
	void Alumbra(const FVector& Ojo);

	float Asienta = 0;                   // segundos que faltan para que la luz de rebote sea la de la hora nueva
	int32 Enteras = 0;                   // imágenes que quedan como poco rehaciéndola entera
	int32 Guardado[3] = {-1, -1, -1};    // cómo estaban los ajustes del motor que se tocan mientras tanto
	void RehazLuz(bool bEntera);
	void Pinta();

	UPROPERTY() TObjectPtr<ADirectionalLight> Sol;
	UPROPERTY() TObjectPtr<USkyAtmosphereComponent> Aire;
	UPROPERTY() TObjectPtr<APostProcessVolume> Exposicion;
	UPROPERTY() TObjectPtr<UMaterialParameterCollection> Ajustes;
	UPROPERTY() TArray<TObjectPtr<USpotLightComponent>> Bombillas;
	UPROPERTY() TObjectPtr<UExponentialHeightFogComponent> Bruma;
	UPROPERTY() TObjectPtr<UVolumetricCloudComponent> Nubes;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> TelaNubes;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Gotas;
	UPROPERTY() TArray<TObjectPtr<UAudioComponent>> Fondo;      // dia, noche y lluvia

	TMap<FIntPoint, TArray<FVector4f>> Farolas;     // la luz de cada una, y su alcance
	float Mira = 0, Altura = 50, Cambia = 300, Dentro = 0;
};
