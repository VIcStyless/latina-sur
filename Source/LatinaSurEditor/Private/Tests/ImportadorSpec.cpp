#include "Misc/AutomationTest.h"

#include "Engine/StaticMesh.h"
#include "HAL/FileManager.h"
#include "LatinaSurMapaToolset.h"
#include "Mapa/ConstructorMallas.h"
#include "Mapa/ImportadorCelda.h"
#include "Mapa/PaqueteCelda.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Misc/SecureHash.h"

#if WITH_DEV_AUTOMATION_TESTS

// Trabajan en Generado/Pruebas y en Saved/Pruebas: no tocan el mapa. Hace falta tener abierto un nivel que no sea del juego.
BEGIN_DEFINE_SPEC(FLatinaSurImportadorSpec, "LatinaSur.Mapa.Importador", EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)
	FString Carpeta;
	FString Lsc;
	LatinaSur::FDestinoCelda Destino;
	LatinaSur::FResumenImportacion Resumen;
	FString Error;

	/** Un paquete con un suelo de 10 x 10 m a la altura pedida, un edificio, una luz si se pide y dos copias de un modelo, que por defecto no existe. */
	bool Escribe(const FString& Ruta, float Altura, bool bConEdificio = true, const TCHAR* Modelo = TEXT("no_existe"), bool bConLuz = false) const;

	FString EnDisco(const FString& Paquete) const
	{
		return FPaths::ConvertRelativePathToFull(FPackageName::LongPackageNameToFilename(Paquete, TEXT(".uasset")));
	}

	bool Importa(bool bPisa = false)
	{
		Resumen = {};
		Error.Reset();
		return LatinaSur::Importa(Lsc, Destino, bPisa, Resumen, Error);
	}
END_DEFINE_SPEC(FLatinaSurImportadorSpec)

bool FLatinaSurImportadorSpec::Escribe(const FString& Ruta, float Altura, bool bConEdificio, const TCHAR* Modelo, bool bConLuz) const
{
	TArray<uint8> Datos;
	auto Mete = [&Datos](const auto& Valores)
	{
		Datos.Append(reinterpret_cast<const uint8*>(Valores.GetData()), Valores.Num() * Valores.GetTypeSize());
		Datos.SetNumZeroed(Align(Datos.Num(), 4));
	};
	FString Mallas;
	auto Cuadro = [&](const TCHAR* Nombre, const TCHAR* Tipo, const TCHAR* Extra, float Z)
	{
		Mallas += FString::Printf(
			TEXT("%s{\"nombre\":\"%s\",\"tipo\":\"%s\",\"origen\":[0,0,0],\"vertices\":4,\"triangulos\":2,\"uvs\":1,\"inicio\":%d,\"materiales\":[\"suelo_calzada\"],\"datos\":{%s}}"),
			Mallas.IsEmpty() ? TEXT("") : TEXT(","), Nombre, Tipo, Datos.Num(), Extra);
		Mete(TArray<FVector3f>{{0, 0, Z}, {1000, 0, Z}, {1000, 1000, Z}, {0, 1000, Z}});
		Mete(TArray<FVector3f>{{0, 0, 1}, {0, 0, 1}, {0, 0, 1}, {0, 0, 1}});
		Mete(TArray<FVector2f>{{0, 0}, {10, 0}, {10, 10}, {0, 10}});
		Mete(TArray<uint8>{128, 128, 128, 255, 128, 128, 128, 255, 128, 128, 128, 255, 128, 128, 128, 255});
		Mete(TArray<int32>{0, 1, 2, 0, 2, 3});
		Mete(TArray<uint8>{0, 0});
	};
	Cuadro(TEXT("SM_Prueba_Suelo"), TEXT("suelo"), TEXT(""), Altura);
	if (bConEdificio)
	{
		Cuadro(TEXT("SM_Edif_1"), TEXT("edificio"), TEXT("\"id\":1,\"anio\":1970,\"plantas\":5,\"uso\":\"vivienda\",\"estilo\":\"ladrillo_rojo\""), 500);
	}
	const int32 Copias = Datos.Num();
	Mete(TArray<float>{0, 0, 0, 90, 0, 1, 1, 1, .5f, 0, 100, 0, 0, 0, 0, 1, 1, 2, .5f, 0});
	const FString Indice = FString::Printf(
		TEXT("{\"celda\":\"Prueba\",\"mallas\":[%s],\"instancias\":[{\"tipo\":\"Prueba\",\"modelo\":\"%s\",\"copias\":2,\"inicio\":%d}],\"luces\":[%s]}"),
		*Mallas, Modelo, Copias, bConLuz ? TEXT("[0,0,300,-90,0,100,100,1000,4000,900,0]") : TEXT(""));
	const FTCHARToUTF8 Utf(*Indice);
	TArray<uint8> Fichero;
	Fichero.Append(reinterpret_cast<const uint8*>("LSC1"), 4);
	const uint32 Largo = Utf.Length();
	Fichero.Append(reinterpret_cast<const uint8*>(&Largo), 4);
	Fichero.Append(reinterpret_cast<const uint8*>(Utf.Get()), Utf.Length());
	Fichero.SetNumZeroed(Align(Fichero.Num(), 16));
	Fichero.Append(Datos);
	return FFileHelper::SaveArrayToFile(Fichero, *Ruta);
}

void FLatinaSurImportadorSpec::Define()
{
	BeforeEach([this]()
	{
		Carpeta = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Pruebas/Importador"));
		Lsc = Carpeta / TEXT("prueba.lsc");
		Destino = {LatinaSur::RaizGenerado / TEXT("Pruebas/Mallas"), LatinaSur::RaizGenerado / TEXT("Pruebas/L_Prueba"), Carpeta / TEXT("registro.txt"),
			LatinaSur::RaizGenerado / TEXT("Pruebas/MallasOSM")};
		LatinaSur::Borra(Destino, true, Error);
		IFileManager::Get().DeleteDirectory(*Carpeta, false, true);
		TestTrue(TEXT("Se escribe el paquete de prueba"), Escribe(Lsc, 100));
	});

	AfterEach([this]()
	{
		TestTrue(TEXT("Se limpia lo importado"), LatinaSur::Borra(Destino, true, Error));
		IFileManager::Get().DeleteDirectory(*Carpeta, false, true);
	});

	Describe("El paquete", [this]()
	{
		It("se lee entero", [this]()
		{
			FPaqueteCelda P;
			TestTrue(TEXT("Carga"), P.Carga(Lsc, Error));
			TestEqual(TEXT("Mallas"), P.Mallas.Num(), 2);
			TestEqual(TEXT("Copias"), P.Copias.Num() ? P.Copias[0].Num() : 0, 2);
			TestEqual(TEXT("Altura del suelo"), P.Mallas[0].Posiciones[2].Z, 100.f);
			TestEqual(TEXT("Escala vertical de la segunda copia"), P.Copias[0].Copia(1)[7], 2.f);
		});

		It("se rechaza si no existe", [this]()
		{
			FPaqueteCelda P;
			TestFalse(TEXT("Carga"), P.Carga(Carpeta / TEXT("nada.lsc"), Error));
			TestTrue(TEXT("Explica el motivo"), Error.Contains(TEXT("No se puede leer")));
		});

		It("se rechaza si no es un paquete o le falta un trozo", [this]()
		{
			FPaqueteCelda P;
			FFileHelper::SaveStringToFile(TEXT("esto no es un paquete"), *(Carpeta / TEXT("texto.lsc")));
			TestFalse(TEXT("Texto suelto"), P.Carga(Carpeta / TEXT("texto.lsc"), Error));
			TArray<uint8> Bytes;
			FFileHelper::LoadFileToArray(Bytes, *Lsc);
			Bytes.SetNum(Bytes.Num() - 40);
			FFileHelper::SaveArrayToFile(Bytes, *(Carpeta / TEXT("corto.lsc")));
			TestFalse(TEXT("Paquete cortado"), P.Carga(Carpeta / TEXT("corto.lsc"), Error));
			TestTrue(TEXT("Explica el motivo"), Error.Contains(TEXT("no casan")));
		});
	});

	Describe("Importar", [this]()
	{
		It("crea las mallas, el nivel y el registro, y avisa de lo que falta", [this]()
		{
			TestTrue(TEXT("Importa"), Importa());
			TestEqual(TEXT("Mallas"), Resumen.Mallas, 2);
			TestEqual(TEXT("Actores"), Resumen.Actores, 2);
			TestTrue(TEXT("Avisa del modelo que falta"), Resumen.Avisos.ContainsByPredicate([](const FString& A) { return A.Contains(TEXT("no_existe")); }));
			TestTrue(TEXT("Malla en disco"), FPaths::FileExists(EnDisco(Destino.Mallas / TEXT("SM_Prueba_Suelo"))));
			TestTrue(TEXT("Nivel en disco"), FPackageName::DoesPackageExist(Destino.Nivel));
			TestEqual(TEXT("Nada cambiado a mano"), LatinaSur::CambiosAMano(Destino).Num(), 0);
		});

		It("pone al día la malla en su sitio y quita la que ya no sale", [this]()
		{
			Importa();
			TestTrue(TEXT("Paquete nuevo"), Escribe(Lsc, 250, false));
			TestTrue(TEXT("Importa otra vez"), Importa());
			const UStaticMesh* Malla = LoadObject<UStaticMesh>(nullptr, *(Destino.Mallas / TEXT("SM_Prueba_Suelo.SM_Prueba_Suelo")));
			TestTrue(TEXT("La altura es la nueva"), Malla && FMath::IsNearlyEqual(Malla->GetBoundingBox().Max.Z, 250.0, 0.1));
			TestFalse(TEXT("El edificio que sobra se ha ido"), FPaths::FileExists(EnDisco(Destino.Mallas / TEXT("SM_Edif_1"))));
		});

		It("mete aparte lo que viene de OpenStreetMap", [this]()
		{
			TestTrue(TEXT("Segundo paquete"), Escribe(Carpeta / TEXT("prueba_osm.lsc"), 101, false));
			TestTrue(TEXT("Importa"), Importa());
			TestTrue(TEXT("En su carpeta"), FPaths::FileExists(EnDisco(Destino.MallasOsm / TEXT("SM_Prueba_Suelo"))));
		});

		It("pone las luces y los muebles de las dos partes aunque se llamen igual", [this]()
		{
			TestTrue(TEXT("Primer paquete"), Escribe(Lsc, 100, true, TEXT("arbol_cedro"), true));
			TestTrue(TEXT("Segundo paquete"), Escribe(Carpeta / TEXT("prueba_osm.lsc"), 101, false, TEXT("arbol_cedro"), true));
			TestTrue(TEXT("Importa"), Importa());
			TestEqual(TEXT("Suelo, edificio y, de cada parte, una familia y una luz"), Resumen.Actores, 6);
			TestEqual(TEXT("Copias"), Resumen.Copias, 4);
		});

		It("se niega a pisar un fichero cambiado a mano, y lo pisa si se le pide", [this]()
		{
			Importa();
			const FString Fichero = EnDisco(Destino.Mallas / TEXT("SM_Prueba_Suelo"));
			TArray<uint8> Bytes;
			FFileHelper::LoadFileToArray(Bytes, *Fichero);
			Bytes.Add(7);
			FFileHelper::SaveArrayToFile(Bytes, *Fichero);
			const FMD5Hash Antes = FMD5Hash::HashFile(*Fichero);
			TestEqual(TEXT("Lo detecta"), LatinaSur::CambiosAMano(Destino).Num(), 1);
			TestFalse(TEXT("No importa"), Importa());
			TestTrue(TEXT("Explica el motivo"), Error.Contains(TEXT("cambiados a mano")));
			TestTrue(TEXT("El fichero sigue igual"), FMD5Hash::HashFile(*Fichero) == Antes);
			TestFalse(TEXT("Tampoco borra"), LatinaSur::Borra(Destino, false, Error));
			TestTrue(TEXT("Con permiso, sí"), Importa(true));
		});
	});

	Describe("Las herramientas", [this]()
	{
		It("rechazan un nombre de celda que se salga de su carpeta", [this]()
		{
			AddExpectedError(TEXT("no es un nombre de celda"), EAutomationExpectedErrorFlags::Contains, 0);
			ULatinaSurMapaToolset::ImportaCelda(TEXT("../Mapas"));
			ULatinaSurMapaToolset::BorraCelda(TEXT("L_Latina"));
			TestEqual(TEXT("Sin cambios que contar"), ULatinaSurMapaToolset::CambiosAMano(TEXT("E1_S00")).Num(), 0);
		});

		It("no miden hacia fuera de Saved ni sin puntos", [this]()
		{
			AddExpectedError(TEXT("dentro de Saved"), EAutomationExpectedErrorFlags::Contains, 0);
			AddExpectedError(TEXT("dos float64 por punto"), EAutomationExpectedErrorFlags::Contains, 0);
			ULatinaSurMapaToolset::MideDesdeArriba(TEXT("Saved/x.bin"), TEXT("Config/x.bin"));
			ULatinaSurMapaToolset::MideDesdeArriba(TEXT("Saved/Pruebas/Importador/nada.bin"), TEXT("Saved/Pruebas/Importador/sale.bin"));
			TestFalse(TEXT("No escribe nada"), FPaths::FileExists(Carpeta / TEXT("sale.bin")));
		});

		It("no fotografían fuera de su carpeta ni sin encuadres", [this]()
		{
			FLatinaSurEncuadre E;
			E.Nombre = TEXT("a");
			TestFalse(TEXT("Fuera de Capturas"), ULatinaSurMapaToolset::Fotografia(TEXT("../../Config"), {E})->Error.IsEmpty());
			TestFalse(TEXT("Sin encuadres"), ULatinaSurMapaToolset::Fotografia(TEXT("pruebas"), {})->Error.IsEmpty());
			TestFalse(TEXT("Tamaño absurdo"), ULatinaSurMapaToolset::Fotografia(TEXT("pruebas"), {E}, 9000, 10)->Error.IsEmpty());
		});
	});
}

#endif
