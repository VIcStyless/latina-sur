#pragma once

#include "GameFramework/GameModeBase.h"
#include "LatinaSurModoJuego.generated.h"

/** Un sitio al que se puede viajar: los pies y hacia dónde se mira. */
struct FLatinaSurSitio
{
	FString Nombre;
	FVector Donde;
	float Hacia = 0;
};

/**
 * El barrio en marcha: vecinos, bicis, tráfico, policía, avionetas, encargos, hora y tiempo.
 * En la línea de órdenes: -LSRecorre=<ruta.csv> hace solo ese recorrido y mide; -LSGuion=<fichero> sigue un guion de prueba;
 * -LSSinGente, -LSSinBicis, -LSSinTrafico y -LSSinAviones los quitan.
 */
UCLASS()
class LATINASUR_API ALatinaSurModoJuego : public AGameModeBase
{
	GENERATED_BODY()

public:
	ALatinaSurModoJuego();
	virtual void StartPlay() override;
	virtual void RestartPlayer(AController* Jugador) override;

	/** Lleva a quien sea, a pie, en bici o en coche, a uno de los sitios. */
	bool Viaja(APawn* Quien, int32 Cual) const;

	/** Los sitios a los que lleva el taxi del mapa, de sitios.csv. */
	TArray<FLatinaSurSitio> Sitios;

	/** Líneas por las que pueden ir solas las bicis, por nombre. */
	TMap<FString, TArray<FVector>> Lineas;
};
