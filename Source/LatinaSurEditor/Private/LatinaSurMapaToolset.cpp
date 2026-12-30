#include "LatinaSurMapaToolset.h"

#include "Animation/Skeleton.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Async/ParallelFor.h"
#include "CollisionQueryParams.h"
#include "Components/PrimitiveComponent.h"
#include "Editor.h"
#include "Engine/Texture2DArray.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Kismet/KismetSystemLibrary.h"
#include "LevelInstance/LevelInstanceActor.h"
#include "Mapa/ConstructorMallas.h"
#include "Mapa/Fotografo.h"
#include "Mapa/ImportadorCelda.h"
#include "Mapa/LatinaSurEdificio.h"
#include "Mapa/SerieTexturas.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "UObject/StrongObjectPtr.h"
#include "WorldPartition/WorldPartition.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(LatinaSurMapaToolset)

namespace
{
	void Falla(const FString& Motivo)
	{
		UE_LOG(LogTemp, Warning, TEXT("Latina Sur: %s"), *Motivo);	// RaiseScriptError calla si no llama un script
	UKismetSystemLibrary::RaiseScriptError(Motivo);
	}

	/** Un nombre de celda no puede llevar nada que se salga de su carpeta. */
	bool NombreValido(const FString& Celda)
	{
		const bool bBien = Celda.Len() == 7 && (Celda[0] == 'E' || Celda[0] == 'O') && Celda[3] == '_' && (Celda[4] == 'N' || Celda[4] == 'S')
			&& FChar::IsDigit(Celda[1]) && FChar::IsDigit(Celda[2]) && FChar::IsDigit(Celda[5]) && FChar::IsDigit(Celda[6]);
		if (!bBien)
		{
			Falla(FString::Printf(TEXT("«%s» no es un nombre de celda"), *Celda));
		}
		return bBien;
	}

	FLatinaSurImportacion Importa(const FString& Nombre, const LatinaSur::FDestinoCelda& Destino, bool bPisaCambios)
	{
		const double Inicio = FPlatformTime::Seconds();
		LatinaSur::FResumenImportacion R;
		FString Error;
		if (!LatinaSur::Importa(LatinaSur::RutaPaquete(Nombre), Destino, bPisaCambios, R, Error))
		{
			Falla(Error);
			return {};
		}
		FLatinaSurImportacion Salida;
		Salida.Mallas = R.Mallas;
		Salida.Triangulos = R.Triangulos;
		Salida.Actores = R.Actores;
		Salida.Copias = R.Copias;
		Salida.Avisos = R.Avisos;
		Salida.Segundos = FPlatformTime::Seconds() - Inicio;
		return Salida;
	}
}

FLatinaSurImportacion ULatinaSurMapaToolset::ImportaCelda(const FString& Celda, bool bPisaCambios)
{
	return NombreValido(Celda) ? Importa(Celda, LatinaSur::FDestinoCelda::DeCelda(Celda), bPisaCambios) : FLatinaSurImportacion();
}

FLatinaSurImportacion ULatinaSurMapaToolset::ImportaModelos(bool bPisaCambios)
{
	return Importa(TEXT("modelos"), LatinaSur::FDestinoCelda::DeModelos(), bPisaCambios);
}

FLatinaSurImportacion ULatinaSurMapaToolset::ImportaHorizonte(bool bPisaCambios)
{
	return Importa(TEXT("horizonte"), LatinaSur::FDestinoCelda::DeHorizonte(), bPisaCambios);
}

TArray<FString> ULatinaSurMapaToolset::ImportaTexturas()
{
	struct FSerie { const TCHAR* Prefijo; const TCHAR* Nombre; bool bColor; bool bRepite; };
	TArray<FString> Rutas;
	for (const FSerie& S : {FSerie{TEXT("superficies"), TEXT("T_LS_Superficies"), false, true}, FSerie{TEXT("tonos"), TEXT("T_LS_Tonos"), false, true}, FSerie{TEXT("huecos"), TEXT("T_LS_Huecos"), true, false},
			FSerie{TEXT("huecosn"), TEXT("T_LS_HuecosN"), false, false}})
	{
		FString Error;
		const UTexture2DArray* Serie = LatinaSur::ImportaSerie(S.Prefijo, S.Nombre, S.bColor, S.bRepite, Error);
		if (!Serie)
		{
			Falla(Error);
			return {};
		}
		Rutas.Add(Serie->GetPathName());
	}
	return Rutas;
}

void ULatinaSurMapaToolset::BorraCelda(const FString& Celda, bool bPisaCambios)
{
	FString Error;
	if (NombreValido(Celda) && !LatinaSur::Borra(LatinaSur::FDestinoCelda::DeCelda(Celda), bPisaCambios, Error))
	{
		Falla(Error);
	}
}

void ULatinaSurMapaToolset::ConservaProporciones(USkeleton* Esqueleto)
{
	const int32 Raiz = Esqueleto ? Esqueleto->GetReferenceSkeleton().FindBoneIndex(TEXT("root")) : INDEX_NONE;
	const int32 Cadera = Esqueleto ? Esqueleto->GetReferenceSkeleton().FindBoneIndex(TEXT("pelvis")) : INDEX_NONE;
	if (Raiz == INDEX_NONE || Cadera == INDEX_NONE)
	{
		Falla(TEXT("El esqueleto no tiene los huesos root y pelvis"));
		return;
	}
	Esqueleto->Modify();
	Esqueleto->SetBoneTranslationRetargetingMode(Raiz, EBoneTranslationRetargetingMode::Skeleton, true);
	Esqueleto->SetBoneTranslationRetargetingMode(Raiz, EBoneTranslationRetargetingMode::Animation);
	Esqueleto->SetBoneTranslationRetargetingMode(Cadera, EBoneTranslationRetargetingMode::AnimationScaled);
}

TArray<FString> ULatinaSurMapaToolset::CeldasImportadas()
{
	TArray<FAssetData> Niveles;
	FARFilter Filtro;
	Filtro.PackagePaths.Add(*(LatinaSur::RaizGenerado / TEXT("Celdas")));
	Filtro.ClassPaths.Add(UWorld::StaticClass()->GetClassPathName());
	IAssetRegistry::GetChecked().GetAssets(Filtro, Niveles);
	TArray<FString> Celdas;
	for (const FAssetData& Nivel : Niveles)
	{
		FString Nombre = Nivel.AssetName.ToString();
		if (Nombre.RemoveFromStart(TEXT("L_Celda_")))
		{
			Celdas.Add(Nombre);
		}
	}
	Celdas.Sort();
	return Celdas;
}

TArray<FString> ULatinaSurMapaToolset::CambiosAMano(const FString& Celda)
{
	return NombreValido(Celda) ? LatinaSur::CambiosAMano(LatinaSur::FDestinoCelda::DeCelda(Celda)) : TArray<FString>();
}

int32 ULatinaSurMapaToolset::ColocaCeldas()
{
	UWorld* Mundo = GEditor->GetEditorWorldContext().World();
	if (!Mundo || !Mundo->IsPartitionedWorld())
	{
		Falla(TEXT("El mapa abierto no es de World Partition"));
		return 0;
	}
	// Se pregunta por el identificador y no por los actores: World Partition abre el mapa con las celdas sin cargar
	const UWorldPartition* Particion = Mundo->GetWorldPartition();
	int32 Nuevas = 0;
	for (const FString& Celda : CeldasImportadas())
	{
		const FString Paquete = LatinaSur::FDestinoCelda::DeCelda(Celda).Nivel;
		if (Particion->GetActorDescInstance(FGuid::NewDeterministicGuid(Paquete)))
		{
			continue;
		}
		FActorSpawnParameters P;
		P.Name = *(TEXT("Celda_") + Celda);
		P.NameMode = FActorSpawnParameters::ESpawnActorNameMode::Requested;
		P.OverrideActorGuid = FGuid::NewDeterministicGuid(Paquete);
		ALevelInstance* Instancia = Mundo->SpawnActor<ALevelInstance>(FVector::ZeroVector, FRotator::ZeroRotator, P);
		Instancia->SetActorLabel(TEXT("Celda_") + Celda, false);
		Instancia->Tags.Add(TEXT("LS_Generado"));
		Instancia->SetDesiredRuntimeBehavior(ELevelInstanceRuntimeBehavior::Partitioned);
		Instancia->SetWorldAsset(TSoftObjectPtr<UWorld>(FSoftObjectPath(Paquete + TEXT(".") + FPackageName::GetShortName(Paquete))));
		Instancia->LoadLevelInstance();
		++Nuevas;
	}
	return Nuevas;
}

FLatinaSurMedida ULatinaSurMapaToolset::MideDesdeArriba(const FString& Puntos, const FString& Salida, const FName Etiqueta)
{
	const FString Destino = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / Salida);
	if (!FPaths::IsUnderDirectory(Destino, FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir())))
	{
		Falla(TEXT("La salida tiene que ir dentro de Saved"));
		return {};
	}
	TArray64<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectDir() / Puntos)) || Bytes.Num() == 0 || Bytes.Num() % 16 != 0)
	{
		Falla(FString::Printf(TEXT("%s no existe o no lleva dos float64 por punto"), *Puntos));
		return {};
	}
	UWorld* Mundo = GEditor->GetEditorWorldContext().World();
	const int32 Num = static_cast<int32>(Bytes.Num() / 16);
	const double* XY = reinterpret_cast<const double*>(Bytes.GetData());

	TMap<const AActor*, uint8> Clases;
	FCollisionQueryParams Rayo(SCENE_QUERY_STAT(LatinaSurMide), /*bTraceComplex*/ true);
	Rayo.bReturnFaceIndex = true;
	for (TActorIterator<AActor> It(Mundo); It; ++It)
	{
		const TArray<FName>& E = It->Tags;
		Clases.Add(*It, E.Contains(TEXT("suelo")) ? 1 : It->IsA<ALatinaSurEdificio>() ? 2 : E.Contains(TEXT("margen")) ? 3 : E.Contains(TEXT("piezas")) ? 4 : 5);
		if (!Etiqueta.IsNone() && !E.Contains(Etiqueta))
		{
			Rayo.AddIgnoredActor(*It);
		}
	}
	TArray64<uint8> Fuera;
	Fuera.SetNumZeroed(static_cast<int64>(Num) * 18);
	double* Z = reinterpret_cast<double*>(Fuera.GetData());
	int64* Id = reinterpret_cast<int64*>(Fuera.GetData() + static_cast<int64>(Num) * 8);
	uint8* Clase = Fuera.GetData() + static_cast<int64>(Num) * 16;
	uint8* Material = Fuera.GetData() + static_cast<int64>(Num) * 17;
	TArray<const UMaterialInterface*> Tocados;
	Tocados.SetNumZeroed(Num);
	ParallelFor(TEXT("LatinaSurMide"), Num, 512, [&](int32 I)
	{
		FHitResult Toque;
		Z[I] = NAN;
		if (Mundo->LineTraceSingleByChannel(Toque, FVector(XY[I * 2], XY[I * 2 + 1], 50000), FVector(XY[I * 2], XY[I * 2 + 1], -20000), ECC_Visibility, Rayo))
		{
			Z[I] = Toque.ImpactPoint.Z;
			Clase[I] = Clases.FindRef(Toque.GetActor(), 5);
			const ALatinaSurEdificio* Edificio = Cast<ALatinaSurEdificio>(Toque.GetActor());
			Id[I] = Edificio ? Edificio->IdMunicipal : 0;
			int32 Seccion = 0;
			Tocados[I] = Toque.GetComponent() && Toque.FaceIndex != INDEX_NONE ? Toque.GetComponent()->GetMaterialFromCollisionFaceIndex(Toque.FaceIndex, Seccion) : nullptr;
		}
	});
	FLatinaSurMedida Medida;
	TMap<const UMaterialInterface*, uint8> Orden;
	for (int32 I = 0; I < Num; ++I)
	{
		Medida.Dan += FMath::IsFinite(Z[I]) ? 1 : 0;
		Material[I] = 255;
		if (const UMaterialInterface* M = Tocados[I])
		{
			const uint8* Hallado = Orden.Find(M);
			if (!Hallado && Medida.Materiales.Num() < 255)
			{
				Hallado = &Orden.Add(M, static_cast<uint8>(Medida.Materiales.Add(M->GetName())));
			}
			Material[I] = Hallado ? *Hallado : 255;
		}
	}
	if (!FFileHelper::SaveArrayToFile(Fuera, *Destino))
	{
		Falla(FString::Printf(TEXT("No se puede escribir %s"), *Destino));
	}
	return Medida;
}

UAsyncFunctionResultStringArray* ULatinaSurMapaToolset::Fotografia(const FString& Carpeta, const TArray<FLatinaSurEncuadre>& Encuadres, int32 Ancho, int32 Alto, int32 Fotogramas, bool bSoloColor)
{
	UAsyncFunctionResultStringArray* Resultado = NewObject<UAsyncFunctionResultStringArray>();
	const FString Raiz = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Capturas"));
	const FString Destino = FPaths::ConvertRelativePathToFull(Raiz / Carpeta);
	UWorld* Mundo = GEditor->PlayWorld ? GEditor->PlayWorld.Get() : GEditor->GetEditorWorldContext().World();
	if (Destino != Raiz && !FPaths::IsUnderDirectory(Destino, Raiz))
	{
		Resultado->SetError(TEXT("La carpeta tiene que quedar dentro de Saved/Capturas"));
	}
	else if (Encuadres.IsEmpty() || Encuadres.ContainsByPredicate([](const FLatinaSurEncuadre& E) { return E.Nombre.IsEmpty() || FPaths::MakeValidFileName(E.Nombre) != E.Nombre; }))
	{
		Resultado->SetError(TEXT("Hace falta al menos un encuadre, y todos con un nombre que valga para un fichero"));
	}
	else if (Ancho < 16 || Alto < 16 || Ancho > 4096 || Alto > 4096 || Fotogramas < 1)
	{
		Resultado->SetError(TEXT("El tamaño va de 16 a 4096 píxeles, y hace falta al menos un fotograma"));
	}
	else
	{
		LatinaSur::FAjustesFoto Ajustes;
		Ajustes.Tamano = FIntPoint(Ancho, Alto);
		Ajustes.Fotogramas = Fotogramas;
		Ajustes.bSoloColor = bSoloColor;
		LatinaSur::Fotografia(*Mundo, Destino, Encuadres, Ajustes, [Pendiente = TStrongObjectPtr<UAsyncFunctionResultStringArray>(Resultado)](const TArray<FString>& Rutas, const FString& Error)
		{
			Error.IsEmpty() ? Pendiente->SetValue(Rutas) : Pendiente->SetError(Error);
		});
	}
	return Resultado;
}