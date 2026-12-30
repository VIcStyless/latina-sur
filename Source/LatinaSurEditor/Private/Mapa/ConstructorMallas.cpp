#include "Mapa/ConstructorMallas.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Async/ParallelFor.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshSourceData.h"
#include "HAL/IConsoleManager.h"
#include "Materials/Material.h"
#include "Mapa/PaqueteCelda.h"
#include "MeshDescription.h"
#include "Misc/PackageName.h"
#include "PhysicsEngine/BodySetup.h"
#include "StaticMeshAttributes.h"
#include "StaticMeshCompiler.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"

namespace
{
	void RellenaDescripcion(const FMallaCelda& M, FMeshDescription& D)
	{
		FStaticMeshAttributes A(D);
		A.Register();
		TVertexAttributesRef<FVector3f> Posiciones = A.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> Normales = A.GetVertexInstanceNormals();
		TVertexInstanceAttributesRef<FVector2f> UVs = A.GetVertexInstanceUVs();
		TVertexInstanceAttributesRef<FVector4f> Colores = A.GetVertexInstanceColors();
		TPolygonGroupAttributesRef<FName> Ranuras = A.GetPolygonGroupMaterialSlotNames();
		UVs.SetNumChannels(FMath::Max(1, M.UVs.Num()));

		const int32 NumV = M.Posiciones.Num();
		const int32 NumT = M.MaterialDeTriangulo.Num();
		D.ReserveNewVertices(NumV);
		D.ReserveNewVertexInstances(NumV);
		D.ReserveNewTriangles(NumT);
		D.ReserveNewPolygons(NumT);
		D.ReserveNewEdges(NumT * 2);
		D.ReserveNewPolygonGroups(M.Materiales.Num());

		// Los vértices que comparten sitio se sueldan: cada uno conserva su normal, su color y sus UV como esquina
		TMap<FVector3f, FVertexID> Sitios;
		Sitios.Reserve(NumV);
		TArray<FVertexInstanceID> Esquinas;
		Esquinas.SetNumUninitialized(NumV);
		for (int32 I = 0; I < NumV; ++I)
		{
			FVertexID& Vertice = Sitios.FindOrAdd(M.Posiciones[I], FVertexID(INDEX_NONE));
			if (Vertice == INDEX_NONE)
			{
				Vertice = D.CreateVertex();
				Posiciones[Vertice] = M.Posiciones[I];
			}
			const FVertexInstanceID Esquina = D.CreateVertexInstance(Vertice);
			Esquinas[I] = Esquina;
			Normales[Esquina] = M.Normales[I];
			for (int32 Canal = 0; Canal < M.UVs.Num(); ++Canal)
			{
				UVs.Set(Esquina, Canal, M.UVs[Canal][I]);
			}
			const uint8* C = &M.Colores[I * 4];
			Colores[Esquina] = FVector4f(FLinearColor(FColor(C[0], C[1], C[2], C[3])));
		}
		TArray<FPolygonGroupID> Grupos;
		for (const FString& Material : M.Materiales)
		{
			const FPolygonGroupID Grupo = D.CreatePolygonGroup();
			Ranuras[Grupo] = FName(*Material);
			Grupos.Add(Grupo);
		}
		for (int32 T = 0; T < NumT; ++T)
		{
			const FVertexInstanceID Tres[3] = {Esquinas[M.Indices[T * 3]], Esquinas[M.Indices[T * 3 + 1]], Esquinas[M.Indices[T * 3 + 2]]};
			const FVertexID A0 = D.GetVertexInstanceVertex(Tres[0]), A1 = D.GetVertexInstanceVertex(Tres[1]), A2 = D.GetVertexInstanceVertex(Tres[2]);
			if (A0 != A1 && A1 != A2 && A0 != A2)
			{
				D.CreateTriangle(Grupos[M.MaterialDeTriangulo[T]], Tres);
			}
		}
	}
}

/**
 * Resolución del campo de distancia para vóxeles de entre 25 cm y 1 m, unos 64 en el lado mayor. Con la de serie, cada edificio
 * tardaba unos 2 s en compilar y ocupaba 2 MB; son volúmenes cerrados de caras grandes y no la necesitan.
 */
static float EscalaCampoDistancia(TConstArrayView<FVector3f> Posiciones)
{
	static const IConsoleVariable* Densidad = IConsoleManager::Get().FindConsoleVariable(TEXT("r.DistanceFields.DefaultVoxelDensity"));
	const float Lado = FBox3f(Posiciones.GetData(), Posiciones.Num()).GetSize().GetMax();
	const float Voxel = FMath::Clamp(Lado / 64.f, 25.f, 100.f);
	return 1.f / (Voxel * (Densidad ? Densidad->GetFloat() : 0.2f));
}

UMaterialInterface* LatinaSur::Material(const FString& Nombre)
{
	for (const TCHAR* Prefijo : {TEXT("MI_LS_"), TEXT("M_LS_")})
	{
		const FString Paquete = RaizGenerado / TEXT("Materiales") / Prefijo + Nombre;
		if (FPackageName::DoesPackageExist(Paquete))
		{
			return LoadObject<UMaterialInterface>(nullptr, *(Paquete + TEXT(".") + Prefijo + Nombre));
		}
	}
	return nullptr;
}

TArray<UStaticMesh*> LatinaSur::ConstruyeMallas(TConstArrayView<FMallaCelda> Entradas, const FString& Carpeta, TArray<FString>& Avisos)
{
	check(Carpeta.StartsWith(RaizGenerado + TEXT("/")));

	TArray<FMeshDescription> Descripciones;
	Descripciones.SetNum(Entradas.Num());
	ParallelFor(Entradas.Num(), [&](int32 I) { RellenaDescripcion(Entradas[I], Descripciones[I]); });

	TMap<FString, UMaterialInterface*> Materiales;
	TArray<UStaticMesh*> Mallas;
	Mallas.Reserve(Entradas.Num());
	for (int32 I = 0; I < Entradas.Num(); ++I)
	{
		const FMallaCelda& M = Entradas[I];
		const FString RutaPaquete = Carpeta / M.Nombre;
		UPackage* Paquete = CreatePackage(*RutaPaquete);
		Paquete->FullyLoad();
		UStaticMesh* Malla = FindObject<UStaticMesh>(Paquete, *M.Nombre);
		const bool bNueva = Malla == nullptr;
		if (bNueva)
		{
			Malla = NewObject<UStaticMesh>(Paquete, FName(*M.Nombre), RF_Public | RF_Standalone);
		}

		Malla->SetNumSourceModels(0);
		Malla->SetNumSourceModels(1);
		FMeshBuildSettings& Ajustes = Malla->GetSourceModel(0).BuildSettings;
		Ajustes.bRecomputeNormals = false;
		Ajustes.bRecomputeTangents = true;
		Ajustes.bUseMikkTSpace = false;
		Ajustes.bGenerateLightmapUVs = false;
		Ajustes.bUseFullPrecisionUVs = true;
		Ajustes.DistanceFieldResolutionScale = EscalaCampoDistancia(M.Posiciones);

		TArray<FStaticMaterial> Ranuras;
		FMeshSectionInfoMap Secciones;
		for (const FString& Nombre : M.Materiales)
		{
			UMaterialInterface** Hallado = Materiales.Find(Nombre);
			if (!Hallado)
			{
				Hallado = &Materiales.Add(Nombre, Material(Nombre));
				if (!*Hallado)
				{
					Avisos.Add(FString::Printf(TEXT("No existe el material %s: se usa el del motor"), *Nombre));
					*Hallado = UMaterial::GetDefaultMaterial(MD_Surface);
				}
			}
			FStaticMaterial& Ranura = Ranuras.Emplace_GetRef(*Hallado, FName(*Nombre), FName(*Nombre));
			Ranura.UVChannelData = FMeshUVChannelInfo(1.f);
			Secciones.Set(0, Ranuras.Num() - 1, FMeshSectionInfo(Ranuras.Num() - 1));
		}
		Malla->SetStaticMaterials(Ranuras);
		Malla->GetSectionInfoMap().CopyFrom(Secciones);
		Malla->GetOriginalSectionInfoMap().CopyFrom(Secciones);

		// Los modelos pueden decir que tienen follaje, cuántos triángulos bastan para trazar rayos y con qué se choca
		const bool bHojas = M.Datos && M.Datos->HasField(TEXT("hojas"));
		// La pintura vial es una lámina pegada al suelo: ni Nanite ni choque, y su material la acerca a la cámara para que no parpadee
		const bool bMarcas = M.Datos && M.Datos->HasField(TEXT("marcas"));
		// Cristales, agua y surtidores: el cristal es translúcido y Nanite no lo admite; por el agua se pasa
		const bool bSinNanite = bMarcas || (M.Datos && M.Datos->HasField(TEXT("sin_nanite")));
		const bool bSinChoque = bMarcas || (M.Datos && M.Datos->HasField(TEXT("sin_choque")));
		const float ParaTrazar = M.Datos && M.Datos->HasField(TEXT("trazar")) ? static_cast<float>(M.Datos->GetNumberField(TEXT("trazar"))) : 1.f;
		FMeshNaniteSettings Nanite;
		Nanite.ShapePreservation = bHojas ? ENaniteShapePreservation::PreserveArea : ENaniteShapePreservation::None;
		Nanite.bEnabled = !bSinNanite;
		Nanite.GenerateFallback = ENaniteGenerateFallback::Enabled;
		Nanite.FallbackTarget = ENaniteFallbackTarget::PercentTriangles;
		Nanite.FallbackPercentTriangles = ParaTrazar;
		Nanite.FallbackRelativeError = 0.f;
		Malla->SetNaniteSettings(Nanite);
		// Lumen traza contra una malla aparte. La de serie va simplificada y sobresale de las paredes: las de sombra salían negras
		FMeshRayTracingProxySettings Trazado;
		Trazado.bEnabled = !bMarcas;
		Trazado.FallbackTarget = ENaniteFallbackTarget::PercentTriangles;
		Trazado.FallbackPercentTriangles = ParaTrazar;
		Trazado.FallbackRelativeError = 0.f;
		Malla->SetRayTracingProxySettings(Trazado);
		Malla->bSupportRayTracing = !bMarcas && !(M.Datos && M.Datos->HasField(TEXT("sin_trazo")));
		Malla->bGenerateMeshDistanceField = !bHojas && !bSinChoque && !(M.Datos && M.Datos->HasField(TEXT("sin_campo")));

		Malla->CreateBodySetup();
		UBodySetup* Cuerpo = Malla->GetBodySetup();
		Cuerpo->AggGeom.EmptyElements();
		Cuerpo->CollisionTraceFlag = CTF_UseComplexAsSimple;
		Cuerpo->bDoubleSidedGeometry = true;
		Cuerpo->DefaultInstance.SetCollisionProfileName(bSinChoque ? TEXT("NoCollision") : TEXT("BlockAll"));
		if (bSinChoque)
		{
			Cuerpo->CollisionTraceFlag = CTF_UseSimpleAsComplex;
		}
		if (const TArray<TSharedPtr<FJsonValue>>* Cilindro; M.Datos && M.Datos->TryGetArrayField(TEXT("tronco"), Cilindro))
		{
			// Radio y altura en cm. Lo demás (copa, brazos) no estorba al que pasa
			const float Radio = (*Cilindro)[0]->AsNumber(), Alto = (*Cilindro)[1]->AsNumber();
			FKSphylElem Capsula(Radio, FMath::Max(1.f, Alto - 2 * Radio));
			Capsula.Center = FVector(0, 0, Alto / 2);
			Cuerpo->AggGeom.SphylElems.Add(Capsula);
			Cuerpo->CollisionTraceFlag = CTF_UseSimpleAsComplex;
		}
		Cuerpo->InvalidatePhysicsData();

		Malla->CreateMeshDescription(0, MoveTemp(Descripciones[I]));
		UStaticMesh::FCommitMeshDescriptionParams Confirma;
		Confirma.bUseHashAsGuid = true;
		Malla->CommitMeshDescription(0, Confirma);
		if (bNueva)
		{
			FAssetRegistryModule::AssetCreated(Malla);
		}
		Malla->MarkPackageDirty();
		Mallas.Add(Malla);
	}

	TArray<FText> Errores;
	UStaticMesh::FBuildParameters Construccion;
	Construccion.bInSilent = true;
	Construccion.OutErrors = &Errores;
	UStaticMesh::BatchBuild(Mallas, Construccion);
	FStaticMeshCompilingManager::Get().FinishCompilation(Mallas);
	for (const FText& Error : Errores)
	{
		Avisos.Add(Error.ToString());
	}
	for (int32 I = 0; I < Mallas.Num(); ++I)
	{
		// Con Nanite, la malla normal puede ir simplificada a propósito: cuenta la de Nanite
		const int32 Quedan = Mallas[I]->HasValidNaniteData() ? Mallas[I]->GetNumNaniteTriangles() : Mallas[I]->GetNumTriangles(0);
		const int32 Habia = Entradas[I].MaterialDeTriangulo.Num();
		if (Quedan < Habia * 0.98)
		{
			Avisos.Add(FString::Printf(TEXT("%s: %d de %d triángulos tras compilar"), *Entradas[I].Nombre, Quedan, Habia));
		}
	}
	return Mallas;
}

TArray<FString> LatinaSur::GuardaPaquetes(const TArray<UPackage*>& Paquetes)
{
	TArray<FString> Fallidos;
	for (UPackage* Paquete : Paquetes)
	{
		const FString Fichero = FPackageName::LongPackageNameToFilename(
			Paquete->GetName(), Paquete->ContainsMap() ? FPackageName::GetMapPackageExtension() : FPackageName::GetAssetPackageExtension());
		FSavePackageArgs Args;
		Args.TopLevelFlags = RF_Standalone;
		Args.SaveFlags = SAVE_NoError;
		Args.Error = GWarn;
		if (!UPackage::SavePackage(Paquete, nullptr, *Fichero, Args))
		{
			Fallidos.Add(Paquete->GetName());
		}
	}
	return Fallidos;
}