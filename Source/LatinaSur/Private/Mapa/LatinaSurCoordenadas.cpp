#include "Mapa/LatinaSurCoordenadas.h"

#include "LatinaSurAjustes.h"

namespace
{
	constexpr double CmPorMetro = 100.0;
}

FVector ULatinaSurCoordenadas::UtmAUnreal(double Este, double Norte, double Altitud)
{
	const ULatinaSurAjustes* Ajustes = GetDefault<ULatinaSurAjustes>();
	return FVector(
		(Este - Ajustes->OrigenEste) * CmPorMetro,
		(Ajustes->OrigenNorte - Norte) * CmPorMetro,
		(Altitud - Ajustes->OrigenAltitud) * CmPorMetro);
}

void ULatinaSurCoordenadas::UnrealAUtm(const FVector& Posicion, double& Este, double& Norte, double& Altitud)
{
	const ULatinaSurAjustes* Ajustes = GetDefault<ULatinaSurAjustes>();
	Este = Ajustes->OrigenEste + Posicion.X / CmPorMetro;
	Norte = Ajustes->OrigenNorte - Posicion.Y / CmPorMetro;
	Altitud = Ajustes->OrigenAltitud + Posicion.Z / CmPorMetro;
}
