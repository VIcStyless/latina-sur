#pragma once

#include "Engine/DeveloperSettings.h"
#include "LatinaSurAjustes.generated.h"

/**
 * Ajustes del proyecto. Se guardan en Config/DefaultGame.ini, que es tambien de donde
 * leen el origen los scripts de Herramientas/mapa: hay un unico sitio donde cambiarlo.
 */
UCLASS(Config = Game, DefaultConfig, meta = (DisplayName = "Latina Sur"))
class LATINASUR_API ULatinaSurAjustes : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	/** Origen local del mapa en ETRS89 / UTM 30N (EPSG:25830), en metros. Cambiarlo obliga a regenerar el mapa. */
	UPROPERTY(Config, EditAnywhere, Category = "Mapa")
	double OrigenEste = 0.0;

	UPROPERTY(Config, EditAnywhere, Category = "Mapa")
	double OrigenNorte = 0.0;

	/** Altitud ortometrica, en metros, que corresponde a Z = 0. */
	UPROPERTY(Config, EditAnywhere, Category = "Mapa")
	double OrigenAltitud = 0.0;
};
