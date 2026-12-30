#include "Mapa/ImportadorCelda.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/RectLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Editor.h"
#include "Engine/Level.h"
#include "Engine/RectLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "Factories/WorldFactory.h"
#include "HAL/FileManager.h"
#include "Mapa/ConstructorMallas.h"
#include "Mapa/LatinaSurEdificio.h"
#include "Mapa/LatinaSurInstancias.h"
#include "Mapa/PaqueteCelda.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Misc/SecureHash.h"
#include "PackageTools.h"
#include "UObject/Linker.h"
#include "UObject/Package.h"

namespace
{
	const FName EtiquetaGenerado(TEXT("LS_Generado"));

	FString EnDisco(const FString& Paquete, const FString& Extension = FString())
	{
		return FPaths::ConvertRelativePathToFull(FPackageName::LongPackageNameToFilename(Paquete, Extension));
	}

	/** Todo lo que hay en disco del destino: mallas, nivel y actores del nivel. */
	TArray<FString> FicherosDe(const LatinaSur::FDestinoCelda& Destino)
	{
		TArray<FString> Ficheros;
		TArray<FString> Carpetas = {EnDisco(Destino.Mallas)};
		if (!Destino.MallasOsm.IsEmpty())
		{
			Carpetas.Add(EnDisco(Destino.MallasOsm));
		}
		if (!Destino.Nivel.IsEmpty())
		{
			for (const FString& Carpeta : ULevel::GetExternalObjectsPaths(Destino.Nivel))
			{
				Carpetas.Add(EnDisco(Carpeta));
			}
			const FString Nivel = EnDisco(Destino.Nivel, FPackageName::GetMapPackageExtension());
			if (FPaths::FileExists(Nivel))
			{
				Ficheros.Add(Nivel);
			}
		}
		for (const FString& Carpeta : Carpetas)
		{
			TArray<FString> Hallados;
			IFileManager::Get().FindFilesRecursive(Hallados, *Carpeta, TEXT("*.*"), true, false);
			Ficheros.Append(Hallados);
		}
		Ficheros.Sort();
		return Ficheros;
	}

	FString Relativo(FString Fichero)
	{
		FPaths::MakePathRelativeTo(Fichero, *FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir()));
		return Fichero;
	}

	void EscribeRegistro(const LatinaSur::FDestinoCelda& Destino)
	{
		TArray<FString> Lineas;
		for (const FString& Fichero : FicherosDe(Destino))
		{
			Lineas.Add(LexToString(FMD5Hash::HashFile(*Fichero)) + TEXT(" ") + Relativo(Fichero));
		}
		FFileHelper::SaveStringArrayToFile(Lineas, *Destino.Registro, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}

	/** Suelta de la memoria los paquetes que ya no hacen falta. */
	void Suelta(const TArray<UPackage*>& Paquetes)
	{
		FText Motivo;
		UPackageTools::UnloadPackages(Paquetes, Motivo, /*bUnloadDirtyPackages*/ true);
	}

	/** Cierra los ficheros que Unreal tenga abiertos, para poder borrarlos. */
	void SueltaFicheros(const TArray<FString>& Ficheros)
	{
		TArray<UPackage*> Cargados;
		for (const FString& Fichero : Ficheros)
		{
			FString Nombre;
			if (FPackageName::TryConvertFilenameToLongPackageName(Fichero, Nombre))
			{
				if (UPackage* Paquete = FindPackage(nullptr, *Nombre))
				{
					ResetLoaders(Paquete);
					Cargados.Add(Paquete);
				}
			}
		}
		if (Cargados.Num())
		{
			Suelta(Cargados);
		}
	}

	/** Un nivel se puede rehacer si nadie lo tiene abierto ni incrustado en el mapa abierto. */
	bool NivelLibre(const FString& Nivel, FString& Error)
	{
		const UWorld* Abierto = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
		if (Abierto && Abierto->GetPackage()->GetName().StartsWith(TEXT("/Game/LatinaSur/")))
		{
			Error = FString::Printf(TEXT("Está abierto %s. Abre un nivel vacío antes de rehacer una celda."), *Abierto->GetPackage()->GetName());
			return false;
		}
		if (UPackage* Paquete = FindPackage(nullptr, *Nivel))
		{
			Suelta({Paquete});
			if (FindPackage(nullptr, *Nivel))
			{
				Error = FString::Printf(TEXT("%s sigue cargado y no se puede rehacer"), *Nivel);
				return false;
			}
		}
		return true;
	}

	bool BorraFicheros(const TArray<FString>& Ficheros, FString& Error)
	{
		const FString Permitida = EnDisco(LatinaSur::RaizGenerado) + TEXT("/");
		TArray<FString> Permitidas = {Permitida};
		for (const FString& Carpeta : ULevel::GetExternalObjectsPaths(LatinaSur::RaizGenerado))
		{
			Permitidas.Add(EnDisco(Carpeta) + TEXT("/"));
		}
		for (const FString& Fichero : Ficheros)
		{
			if (!Permitidas.ContainsByPredicate([&](const FString& P) { return Fichero.StartsWith(P); }))
			{
				Error = FString::Printf(TEXT("%s no está en Generado: no se borra"), *Fichero);
				return false;
			}
		}
		for (const FString& Fichero : Ficheros)
		{
			if (!IFileManager::Get().Delete(*Fichero, /*RequireExists*/ false, /*EvenReadOnly*/ true, /*Quiet*/ true))
			{
				Error = FString::Printf(TEXT("No se puede borrar %s"), *Fichero);
				return false;
			}
		}
		if (Ficheros.Num())
		{
			IAssetRegistry::GetChecked().ScanModifiedAssetFiles(Ficheros);
		}
		return true;
	}

	/** Nivel vacío, de World Partition y sin streaming propio: así lo pide Unreal para incrustarlo en el mapa grande. */
	UWorld* CreaNivel(const FString& Nivel)
	{
		UPackage* Paquete = CreatePackage(*Nivel);
		UWorldFactory* Fabrica = NewObject<UWorldFactory>();
		Fabrica->WorldType = EWorldType::Inactive;
		Fabrica->bCreateWorldPartition = true;
		Fabrica->bEnableWorldPartitionStreaming = false;
		UWorld* Mundo = CastChecked<UWorld>(Fabrica->FactoryCreateNew(UWorld::StaticClass(), Paquete, *FPackageName::GetShortName(Nivel), RF_Public | RF_Standalone, nullptr, GWarn));
		Paquete->SetPackageFlags(PKG_ContainsMap);
		FAssetRegistryModule::AssetCreated(Mundo);
		return Mundo;
	}

	template <typename T>
	T* Pone(UWorld* Mundo, const FString& Nombre, const FVector& Sitio)
	{
		FActorSpawnParameters P;
		// Nombre e identificador fijos: el fichero del actor se llama siempre igual y las referencias aguantan una regeneración
		P.Name = *Nombre;
		P.NameMode = FActorSpawnParameters::ESpawnActorNameMode::Required_ReturnNull;
		P.OverrideLevel = Mundo->PersistentLevel;
		P.OverrideActorGuid = FGuid::NewDeterministicGuid(Mundo->GetPackage()->GetName() / Nombre);
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		T* Actor = Mundo->SpawnActor<T>(Sitio, FRotator::ZeroRotator, P);
		if (Actor)
		{
			Actor->SetActorLabel(Nombre, false);
			Actor->Tags.Add(EtiquetaGenerado);
		}
		return Actor;
	}

	/** El nombre tal cual o, si ya lo tiene otro actor, con OSM detrás: las dos partes de una celda pueden traer luces o la misma familia de muebles. */
	FString Libre(UWorld* Mundo, const FString& Nombre)
	{
		return FindObjectFast<AActor>(Mundo->PersistentLevel, *Nombre) ? Nombre + TEXT("_OSM") : Nombre;
	}

	/** Luces de interior. Se apagan de lejos: solo cuestan cuando se está dentro o en la puerta. */
	int32 PonLuces(UWorld* Mundo, const TArray<FLuzCelda>& Luces, const FString& Celda)
	{
		int32 N = 0;
		for (const FLuzCelda& L : Luces)
		{
			ARectLight* Actor = Pone<ARectLight>(Mundo, Libre(Mundo, FString::Printf(TEXT("Luz_%s_%03d"), *Celda, N)), L.Sitio);
			URectLightComponent* Luz = Actor ? Actor->FindComponentByClass<URectLightComponent>() : nullptr;
			if (!Luz)
			{
				continue;
			}
			Luz->SetMobility(EComponentMobility::Movable);
			Actor->SetActorRotation(L.Giro);
			Luz->SetIntensityUnits(ELightUnits::Lumens);
			Luz->SetIntensity(L.Lumenes);
			Luz->SetUseTemperature(true);
			Luz->SetTemperature(L.Kelvin);
			Luz->SetAttenuationRadius(L.Alcance);
			Luz->SetSourceWidth(L.Ancho);
			Luz->SetSourceHeight(L.Alto);
			Luz->SetBarnDoorAngle(88.f);
			Luz->SetCastShadows(L.bSombra);
			Luz->MaxDrawDistance = 6500.f;
			Luz->MaxDistanceFadeRange = 1500.f;
			Actor->bEnableAutoLODGeneration = false;
			++N;
		}
		return N;
	}

	void PonMalla(AStaticMeshActor* Actor, UStaticMesh* Malla, const FMallaCelda& M)
	{
		const bool bMarcas = M.Tipo == TEXT("marcas");
		const bool bSinChoque = bMarcas || (M.Datos && M.Datos->HasField(TEXT("sin_choque")));
		UStaticMeshComponent* Componente = Actor->GetStaticMeshComponent();
		Componente->SetMobility(EComponentMobility::Static);
		Componente->SetStaticMesh(Malla);
		Componente->SetCollisionProfileName(bSinChoque ? TEXT("NoCollision") : TEXT("BlockAll"));
		if (M.Datos && M.Datos->HasField(TEXT("sin_sombra")))
		{
			Componente->SetCastShadow(false);
		}
		if (bMarcas)
		{
			Componente->SetCastShadow(false);
			Componente->bAffectDistanceFieldLighting = false;
			Componente->SetVisibleInRayTracing(false);
			Componente->LDMaxDrawDistance = 45000.f;
			Actor->bEnableAutoLODGeneration = false;
		}
	}

	/** Hasta cuántos metros se dibuja cada familia de copias. Las que no salen aquí se ven a cualquier distancia. */
	float HastaDonde(const FString& Familia)
	{
		static const TMap<FString, float> Metros = {
			{TEXT("Relieve"), 260}, {TEXT("Interior"), 70}, {TEXT("Piedras"), 260}, {TEXT("Surtidores"), 900}, {TEXT("Papeleras"), 220}, {TEXT("Bancos"), 260}, {TEXT("Mesas"), 220}, {TEXT("Fuentes"), 220}, {TEXT("Bolardos"), 180}, {TEXT("Senales"), 320},
			{TEXT("Paradas"), 400}, {TEXT("Semaforos"), 500}, {TEXT("Contenedores"), 500}, {TEXT("Vias"), 500}, {TEXT("Coches"), 900}};
		const float* Hallado = Metros.Find(Familia);
		return Hallado ? *Hallado : 0.f;
	}

	int32 PonCopias(UWorld* Mundo, const FPaqueteCelda& Paquete, const FString& Celda, LatinaSur::FResumenImportacion& Resumen)
	{
		TMap<FString, ALatinaSurInstancias*> Familias;
		for (const FCopiasCelda& Grupo : Paquete.Copias)
		{
			const FString Ruta = FString::Printf(TEXT("%s/Modelos/SM_%s"), *LatinaSur::RaizGenerado, *Grupo.Modelo);
			UStaticMesh* Malla = FPackageName::DoesPackageExist(Ruta) ? LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s.SM_%s"), *Ruta, *Grupo.Modelo)) : nullptr;
			if (!Malla)
			{
				Resumen.Avisos.Add(FString::Printf(TEXT("No existe el modelo %s: %d copias sin poner"), *Grupo.Modelo, Grupo.Num()));
				continue;
			}
			ALatinaSurInstancias*& Actor = Familias.FindOrAdd(Grupo.Tipo);
			if (!Actor)
			{
				Actor = Pone<ALatinaSurInstancias>(Mundo, Libre(Mundo, FString::Printf(TEXT("%s_%s"), *Grupo.Tipo, *Celda)), FVector(Grupo.Valores[0], Grupo.Valores[1], Grupo.Valores[2]));
				if (!Actor)
				{
					Resumen.Avisos.Add(FString::Printf(TEXT("No se puede colocar la familia %s"), *Grupo.Tipo));
					continue;
				}
				Actor->Familia = *Grupo.Tipo;
				Actor->bEnableAutoLODGeneration = HastaDonde(Grupo.Tipo) == 0.f;
			}
			UInstancedStaticMeshComponent* Copias = NewObject<UInstancedStaticMeshComponent>(Actor, *Grupo.Modelo);
			Copias->SetMobility(EComponentMobility::Static);
			Copias->SetStaticMesh(Malla);
			Copias->NumCustomDataFloats = 2;
			if (const float Metros = HastaDonde(Grupo.Tipo))
			{
				Copias->SetCullDistances(static_cast<int32>(Metros * 90), static_cast<int32>(Metros * 100));
			}
			Copias->SetupAttachment(Actor->GetRootComponent());
			Actor->AddInstanceComponent(Copias);
			Copias->RegisterComponent();
			TArray<FTransform> Sitios;
			Sitios.Reserve(Grupo.Num());
			for (int32 I = 0; I < Grupo.Num(); ++I)
			{
				const float* V = Grupo.Copia(I);
				Sitios.Emplace(FRotator(V[4], V[3], 0), FVector(V[0], V[1], V[2]), FVector(V[5], V[6], V[7]));
			}
			Copias->AddInstances(Sitios, false, true);
			for (int32 I = 0; I < Grupo.Num(); ++I)
			{
				Copias->SetCustomData(I, MakeArrayView(Grupo.Copia(I) + 8, 2));
			}
			Resumen.Copias += Grupo.Num();
		}
		return Familias.Num();
	}
}

LatinaSur::FDestinoCelda LatinaSur::FDestinoCelda::DeCelda(const FString& Celda)
{
	return {RaizGenerado / TEXT("Mallas") / Celda, RaizGenerado / TEXT("Celdas/L_Celda_") + Celda, FPaths::ProjectDir() / TEXT("Datos/procesados/importado") / Celda + TEXT(".txt"), RaizGenerado / TEXT("MallasOSM") / Celda};
}

LatinaSur::FDestinoCelda LatinaSur::FDestinoCelda::DeModelos()
{
	return {RaizGenerado / TEXT("Modelos"), FString(), FPaths::ProjectDir() / TEXT("Datos/procesados/importado/modelos.txt")};
}

LatinaSur::FDestinoCelda LatinaSur::FDestinoCelda::DeHorizonte()
{
	return {RaizGenerado / TEXT("Horizonte"), FString(), FPaths::ProjectDir() / TEXT("Datos/procesados/importado/horizonte.txt")};
}

FString LatinaSur::RutaPaquete(const FString& Nombre)
{
	return FPaths::ProjectDir() / TEXT("Datos/procesados/celdas") / Nombre + TEXT(".lsc");
}

TArray<FString> LatinaSur::CambiosAMano(const FDestinoCelda& Destino)
{
	TMap<FString, FString> Escritos;
	TArray<FString> Lineas;
	FFileHelper::LoadFileToStringArray(Lineas, *Destino.Registro);
	for (const FString& Linea : Lineas)
	{
		FString Huella, Fichero;
		if (Linea.Split(TEXT(" "), &Huella, &Fichero))
		{
			Escritos.Add(Fichero, Huella);
		}
	}
	TArray<FString> Cambios;
	for (const FString& Fichero : FicherosDe(Destino))
	{
		const FString Corto = Relativo(Fichero);
		const FString* Huella = Escritos.Find(Corto);
		if (!Huella || *Huella != LexToString(FMD5Hash::HashFile(*Fichero)))
		{
			Cambios.Add(Corto);
		}
	}
	return Cambios;
}

bool LatinaSur::Borra(const FDestinoCelda& Destino, bool bPisaCambios, FString& Error)
{
	const TArray<FString> Cambios = CambiosAMano(Destino);
	if (Cambios.Num() && !bPisaCambios)
	{
		Error = FString::Printf(TEXT("Hay %d ficheros cambiados a mano que se perderían, como %s. Pásalos a Manual o pide que se pisen."), Cambios.Num(), *Cambios[0]);
		return false;
	}
	if (!Destino.Nivel.IsEmpty() && !NivelLibre(Destino.Nivel, Error))
	{
		return false;
	}
	const TArray<FString> Ficheros = FicherosDe(Destino);
	SueltaFicheros(Ficheros);
	if (!BorraFicheros(Ficheros, Error))
	{
		return false;
	}
	IFileManager::Get().Delete(*Destino.Registro, false, true, true);
	return true;
}

bool LatinaSur::Importa(const FString& RutaLsc, const FDestinoCelda& Destino, bool bPisaCambios, FResumenImportacion& Resumen, FString& Error)
{
	// Lo que sale de OpenStreetMap llega en un paquete aparte y sus mallas van a otra carpeta: tiene otra licencia
	struct FParte
	{
		FString Ruta;
		FString Carpeta;
		FPaqueteCelda Paquete;
	};
	TArray<FParte> Partes;
	Partes.Add({RutaLsc, Destino.Mallas});
	const FString RutaOsm = FPaths::GetBaseFilename(RutaLsc, false) + TEXT("_osm.lsc");
	if (!Destino.MallasOsm.IsEmpty() && FPaths::FileExists(RutaOsm))
	{
		Partes.Add({RutaOsm, Destino.MallasOsm});
	}
	for (FParte& Parte : Partes)
	{
		if (!Parte.Paquete.Carga(Parte.Ruta, Error))
		{
			return false;
		}
	}
	const TArray<FString> Cambios = CambiosAMano(Destino);
	if (Cambios.Num() && !bPisaCambios)
	{
		Error = FString::Printf(TEXT("Hay %d ficheros cambiados a mano que se perderían, como %s. Pásalos a Manual o pide que se pisen."), Cambios.Num(), *Cambios[0]);
		return false;
	}
	if (!Destino.Nivel.IsEmpty() && !NivelLibre(Destino.Nivel, Error))
	{
		return false;
	}

	// Fuera las mallas que ya no salen en el paquete y el nivel anterior. Las demás mallas se ponen al día en su sitio.
	TSet<FString> Siguen;
	for (const FParte& Parte : Partes)
	{
		for (const FMallaCelda& M : Parte.Paquete.Mallas)
		{
			Siguen.Add(EnDisco(Parte.Carpeta / M.Nombre, FPackageName::GetAssetPackageExtension()));
		}
	}
	// Los tocados a mano, si hay permiso para pisarlos, se rehacen desde cero: pueden estar rotos y no dejarse abrir.
	TArray<FString> Sobran = FicherosDe(Destino).FilterByPredicate([&](const FString& F) { return !Siguen.Contains(F) || Cambios.Contains(Relativo(F)); });
	SueltaFicheros(Sobran);
	if (!BorraFicheros(Sobran, Error))
	{
		return false;
	}

	TArray<const FMallaCelda*> Entradas;
	TArray<UStaticMesh*> Mallas;
	for (const FParte& Parte : Partes)
	{
		Mallas.Append(ConstruyeMallas(Parte.Paquete.Mallas, Parte.Carpeta, Resumen.Avisos));
		for (const FMallaCelda& M : Parte.Paquete.Mallas)
		{
			Entradas.Add(&M);
		}
	}
	TArray<UPackage*> Paquetes;
	for (UStaticMesh* Malla : Mallas)
	{
		Paquetes.Add(Malla->GetPackage());
		Resumen.Triangulos += Malla->GetNumTriangles(0);
	}
	Resumen.Mallas = Mallas.Num();

	UWorld* Mundo = nullptr;
	if (!Destino.Nivel.IsEmpty())
	{
		Mundo = CreaNivel(Destino.Nivel);
		FString Celda = FPackageName::GetShortName(Destino.Nivel);
		Celda.RemoveFromStart(TEXT("L_Celda_"));
		for (int32 I = 0; I < Mallas.Num(); ++I)
		{
			const FMallaCelda& M = *Entradas[I];
			const FString Nombre = M.Nombre.RightChop(3);
			AStaticMeshActor* Actor = nullptr;
			if (M.Tipo == TEXT("edificio"))
			{
				ALatinaSurEdificio* Edificio = Pone<ALatinaSurEdificio>(Mundo, Nombre, M.Origen);
				if (Edificio)
				{
					Edificio->IdMunicipal = static_cast<int64>(M.Datos->GetNumberField(TEXT("id")));
					Edificio->Anio = M.Datos->GetIntegerField(TEXT("anio"));
					Edificio->Plantas = M.Datos->GetIntegerField(TEXT("plantas"));
					Edificio->Uso = *M.Datos->GetStringField(TEXT("uso"));
					Edificio->Estilo = *M.Datos->GetStringField(TEXT("estilo"));
				}
				Actor = Edificio;
			}
			else
			{
				Actor = Pone<AStaticMeshActor>(Mundo, Nombre, M.Origen);
			}
			if (!Actor)
			{
				Resumen.Avisos.Add(FString::Printf(TEXT("No se puede colocar %s"), *Nombre));
				continue;
			}
			Actor->Tags.Add(*M.Tipo);
			PonMalla(Actor, Mallas[I], M);
			++Resumen.Actores;
		}
		for (const FParte& Parte : Partes)
		{
			Resumen.Actores += PonCopias(Mundo, Parte.Paquete, Celda, Resumen);
			Resumen.Actores += PonLuces(Mundo, Parte.Paquete.Luces, Celda);
		}
		for (AActor* Actor : Mundo->PersistentLevel->Actors)
		{
			if (UPackage* Externo = Actor ? Actor->GetExternalPackage() : nullptr)
			{
				Paquetes.AddUnique(Externo);
			}
		}
		Paquetes.Add(Mundo->GetPackage());
	}

	const TArray<FString> Fallidos = GuardaPaquetes(Paquetes);
	if (Mundo)
	{
		Mundo->DestroyWorld(false);
	}
	Suelta(Paquetes);
	if (Fallidos.Num())
	{
		Error = FString::Printf(TEXT("%d paquetes sin guardar, como %s"), Fallidos.Num(), *Fallidos[0]);
		return false;
	}
	EscribeRegistro(Destino);
	return true;
}