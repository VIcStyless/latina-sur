#include "Misc/AutomationTest.h"

#include "LatinaSurAjustes.h"
#include "Mapa/LatinaSurCoordenadas.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FLatinaSurCoordenadasTest, "LatinaSur.Mapa.Coordenadas",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FLatinaSurCoordenadasTest::RunTest(const FString& Parameters)
{
	const ULatinaSurAjustes* Ajustes = GetDefault<ULatinaSurAjustes>();
	const double E0 = Ajustes->OrigenEste, N0 = Ajustes->OrigenNorte, H0 = Ajustes->OrigenAltitud;

	// Si la seccion de DefaultGame.ini no se lee, el origen queda a cero y todo el mapa se desplaza.
	TestTrue(TEXT("El origen cae dentro del distrito de Latina"),
		E0 > 430000.0 && E0 < 440000.0 && N0 > 4465000.0 && N0 < 4475000.0 && H0 > 500.0 && H0 < 700.0);

	TestEqual(TEXT("El origen es el cero de Unreal"),
		ULatinaSurCoordenadas::UtmAUnreal(E0, N0, H0), FVector::ZeroVector, 0.001f);
	TestEqual(TEXT("Un metro al este, al norte y hacia arriba"),
		ULatinaSurCoordenadas::UtmAUnreal(E0 + 1.0, N0 + 1.0, H0 + 1.0), FVector(100.0, -100.0, 100.0), 0.001f);

	// Ida y vuelta en las esquinas del ambito: error maximo admitido, una decima de milimetro.
	for (const FVector& Utm : { FVector(432837.9, 4469094.9, 590.0), FVector(437422.6, 4473052.1, 760.0) })
	{
		double Este = 0.0, Norte = 0.0, Altitud = 0.0;
		ULatinaSurCoordenadas::UnrealAUtm(ULatinaSurCoordenadas::UtmAUnreal(Utm.X, Utm.Y, Utm.Z), Este, Norte, Altitud);
		TestEqual(TEXT("Ida y vuelta sin error"), FVector(Este, Norte, Altitud), Utm, 0.0001f);
	}
	return true;
}

#endif
