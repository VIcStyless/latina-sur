#include "Juego/LatinaSurCielo.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/AudioComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/LightComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Juego/LatinaSurSonido.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Mapa/LatinaSurInstancias.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialParameterCollection.h"

namespace
{
	constexpr float Latitud = 40.39f, Declinacion = 4.2f;      // 12 de septiembre
	constexpr int32 CuantasBombillas = 130;                  // con MegaLights cuestan lo mismo dos que cien; sin él, solo se encienden 46
	constexpr float Lado = 6400;

	int32 GNubes = 1;
	FAutoConsoleVariableRef VarNubes(TEXT("ls.Nubes"), GNubes, TEXT("Nubes con volumen: 1 sí, 0 no"));

	int32 GGotas = 1;
	FAutoConsoleVariableRef VarGotas(TEXT("LS.Gotas"), GGotas, TEXT("Las gotas de lluvia: 1 se ven, 0 solo queda el suelo mojado"));

	bool HayMegaLights()
	{
		static const IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(TEXT("r.MegaLights.EnableForProject"));
		return V && V->GetInt() > 0;
	}

	/** Hacia dónde está el sol a una hora de reloj de Madrid en verano: X, este; -Y, norte. */
	FVector HaciaElSol(float Hora)
	{
		const float H = FMath::DegreesToRadians((Hora - 2.2f - 12) * 15), F = FMath::DegreesToRadians(Latitud), D = FMath::DegreesToRadians(Declinacion);
		const float Este = -FMath::Cos(D) * FMath::Sin(H);
		const float Norte = FMath::Cos(F) * FMath::Sin(D) - FMath::Sin(F) * FMath::Cos(D) * FMath::Cos(H);
		const float Sube = FMath::Sin(F) * FMath::Sin(D) + FMath::Cos(F) * FMath::Cos(D) * FMath::Cos(H);
		return FVector(Este, -Norte, Sube);
	}
}

ALatinaSurCielo::ALatinaSurCielo()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
	Gotas = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Gotas"));
	Gotas->SetupAttachment(RootComponent);
	Gotas->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Gotas->SetCastShadow(false);
	Gotas->SetVisibility(false);
	for (int32 k = 0; k < CuantasBombillas; ++k)
	{
		USpotLightComponent* B = CreateDefaultSubobject<USpotLightComponent>(*FString::Printf(TEXT("Bombilla%d"), k));
		B->SetupAttachment(RootComponent);
		B->SetUsingAbsoluteLocation(true);
		B->SetCastShadows(false);
		B->SetIntensityUnits(ELightUnits::Candelas);
		B->SetIntensity(1500);
		B->SetLightColor(FLinearColor(1, .77f, .51f));
		B->SetSourceRadius(12);
		B->SetOuterConeAngle(80);                 // la pantalla no deja que se vaya para arriba
		B->SetInnerConeAngle(52);
		B->SetRelativeRotation(FRotator(-90, 0, 0));
		B->SetVisibility(false);
		Bombillas.Add(B);
	}
}

ALatinaSurCielo* ALatinaSurCielo::Del(const UWorld* Mundo)
{
	static TWeakObjectPtr<ALatinaSurCielo> Unico;
	if (!Unico.IsValid() || Unico->GetWorld() != Mundo)
	{
		Unico = nullptr;
		for (TActorIterator<ALatinaSurCielo> It(Mundo); It; ++It)
		{
			Unico = *It;
		}
	}
	return Unico.Get();
}

float ALatinaSurCielo::LuzDeCamara() const
{
	return Exposicion ? Exposicion->Settings.AutoExposureBias : 0;
}

bool ALatinaSurCielo::EsDeNoche(const UWorld* Mundo)
{
	const ALatinaSurCielo* C = Del(Mundo);
	return C && C->Altura < 3;
}

float ALatinaSurCielo::Bullicio(const UWorld* Mundo)
{
	const ALatinaSurCielo* C = Del(Mundo);
	if (!C)
	{
		return 1;
	}
	// Madrid: vacía de madrugada, llena por la mañana y a última hora de la tarde
	static const FVector2f Curva[] = {{0, .45f}, {2, .25f}, {5, .2f}, {7, .6f}, {9, 1}, {14, 1}, {16, .75f}, {18, 1}, {21, 1}, {23, .7f}, {24, .45f}};
	for (int32 k = 0; k + 1 < UE_ARRAY_COUNT(Curva); ++k)
	{
		if (C->Hora <= Curva[k + 1].X)
		{
			return FMath::Lerp(Curva[k].Y, Curva[k + 1].Y, (C->Hora - Curva[k].X) / (Curva[k + 1].X - Curva[k].X)) * (1 - .35f * C->Lluvia);
		}
	}
	return 1;
}

void ALatinaSurCielo::BeginPlay()
{
	Super::BeginPlay();
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		Sol = *It;
	}
	for (TActorIterator<ASkyAtmosphere> It(GetWorld()); It; ++It)
	{
		Aire = It->GetComponent();
	}
	for (TActorIterator<APostProcessVolume> It(GetWorld()); It; ++It)
	{
		Exposicion = *It;
	}
	for (TActorIterator<AExponentialHeightFog> It(GetWorld()); It; ++It)
	{
		Bruma = It->GetComponent();
	}
	if (Exposicion)
	{
		// Como una cámara de verdad: ni blancos quemados ni sombras negras, algo de grano y casi nada de estela
		FPostProcessSettings& P = Exposicion->Settings;
		P.bOverride_MotionBlurAmount = P.bOverride_LocalExposureHighlightContrastScale = P.bOverride_LocalExposureShadowContrastScale = true;
		P.bOverride_VignetteIntensity = P.bOverride_FilmGrainIntensity = P.bOverride_BloomIntensity = P.bOverride_Sharpen = P.bOverride_ColorSaturation = P.bOverride_ColorContrast = true;
		P.MotionBlurAmount = .14f;
		P.LocalExposureHighlightContrastScale = .62f;
		P.LocalExposureShadowContrastScale = .74f;
		P.VignetteIntensity = .30f;
		P.FilmGrainIntensity = .10f;
		P.BloomIntensity = .55f;
		P.Sharpen = .30f;
		P.ColorSaturation = FVector4(1, 1, 1, .93);
		P.ColorContrast = FVector4(1, 1, 1, 1.05);
	}
	if (UMaterialInterface* Tela = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/LatinaSur/Generado/Materiales/M_LS_nubes"), nullptr, LOAD_NoWarn | LOAD_Quiet))
	{
		TelaNubes = UMaterialInstanceDynamic::Create(Tela, this);
		Nubes = NewObject<UVolumetricCloudComponent>(this, TEXT("Nubes"));
		Nubes->SetupAttachment(RootComponent);
		Nubes->RegisterComponent();
		Nubes->SetMaterial(TelaNubes);
		Nubes->SetLayerBottomAltitude(2.1f);
		Nubes->SetLayerHeight(3.2f);
	}
	Ajustes = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/LatinaSur/Generado/Materiales/MPC_LS"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	Gotas->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/LatinaSur/Generado/Modelos/SM_lluvia"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	for (TActorIterator<ALatinaSurInstancias> It(GetWorld()); It; ++It)
	{
		if (It->Familia != TEXT("Alumbrado"))
		{
			continue;
		}
		TArray<UInstancedStaticMeshComponent*> Filas;
		It->GetComponents(Filas);
		for (const UInstancedStaticMeshComponent* F : Filas)
		{
			const FString Cual = GetNameSafe(F->GetStaticMesh());
			const bool bAlta = Cual.EndsWith(TEXT("viaria"));
			const FVector Luz = bAlta ? FVector(150, 0, 880) : Cual.EndsWith(TEXT("villa")) ? FVector(0, 0, 350) : FVector(0, 0, 390);
			for (int32 k = 0; k < F->GetInstanceCount(); ++k)
			{
				FTransform T;
				F->GetInstanceTransform(k, T, true);
				const FVector P = T.TransformPosition(Luz);
				Farolas.FindOrAdd(FIntPoint(FMath::FloorToInt32(P.X / Lado), FMath::FloorToInt32(P.Y / Lado))).Emplace(FVector4f(FVector3f(P), bAlta ? 2900.f : 1900.f));
			}
		}
	}
	static const TCHAR* Fondos[] = {TEXT("ambiente_dia"), TEXT("ambiente_noche"), TEXT("lluvia")};
	for (const TCHAR* F : Fondos)
	{
		USoundBase* Que = ULatinaSurSonido::Dame(F);
		Fondo.Add(Que ? UGameplayStatics::SpawnSound2D(this, Que, .001f, 1, 0, nullptr, false, false) : nullptr);
	}
	Pinta();
}

void ALatinaSurCielo::EndPlay(const EEndPlayReason::Type Por)
{
	RehazLuz(false);
	Super::EndPlay(Por);
}

void ALatinaSurCielo::RehazLuz(bool bEntera)
{
	static const TCHAR* const Cuales[] = {TEXT("r.Lumen.RadianceCache.ForceFullUpdate"), TEXT("r.LumenScene.DirectLighting.UpdateFactor"), TEXT("r.LumenScene.Radiosity.UpdateFactor")};
	static const int32 Deprisa[] = {1, 2, 4};
	for (int32 i = 0; i < 3; ++i)
	{
		IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Cuales[i]);
		if (!V || bEntera == (Guardado[i] >= 0))
		{
			continue;
		}
		if (bEntera)
		{
			Guardado[i] = V->GetInt();
			V->SetWithCurrentPriority(Deprisa[i]);
		}
		else
		{
			V->SetWithCurrentPriority(Guardado[i]);
			Guardado[i] = -1;
		}
	}
}

void ALatinaSurCielo::PonHora(float Cual)
{
	const float Nueva = FMath::Fmod(Cual + 24.f, 24.f);
	if (FMath::Abs(Nueva - Hora) > .25f)
	{
		Asienta = 1.6f;
		Enteras = 45;
	}
	Hora = Nueva;
	Mira = 0;
	Pinta();
}

FString ALatinaSurCielo::Reloj() const
{
	const int32 M = FMath::FloorToInt32(Hora * 60) % 1440;
	return FString::Printf(TEXT("%02d:%02d"), M / 60, M % 60 / 5 * 5);
}

/** Las bombillas van siempre a las farolas más cercanas. */
void ALatinaSurCielo::Alumbra(const FVector& Ojo)
{
	TArray<TPair<double, FVector4f>> Cerca;
	const FIntPoint C(FMath::FloorToInt32(Ojo.X / Lado), FMath::FloorToInt32(Ojo.Y / Lado));
	for (int32 x = -1; x <= 1; ++x)
	{
		for (int32 y = -1; y <= 1; ++y)
		{
			if (const TArray<FVector4f>* L = Farolas.Find(C + FIntPoint(x, y)))
			{
				for (const FVector4f& F : *L)
				{
					Cerca.Emplace(FVector::DistSquared(FVector(F.X, F.Y, F.Z), Ojo), F);
				}
			}
		}
	}
	const bool bMega = HayMegaLights();
	Cerca.Sort([](const TPair<double, FVector4f>& A, const TPair<double, FVector4f>& B) { return A.Key < B.Key; });
	for (int32 k = 0; k < Bombillas.Num(); ++k)
	{
		UPointLightComponent* B = Bombillas[k];
		const bool bHay = Altura < 3 && Cerca.IsValidIndex(k) && (bMega || k < 46);
		B->SetVisibility(bHay);
		if (bHay)
		{
			const FVector4f& F = Cerca[k].Value;
			B->SetWorldLocation(FVector(F.X, F.Y, F.Z));
			B->SetAttenuationRadius(bMega ? F.W * 1.5f : F.W);
			B->SetIntensity(F.W > 2000 ? 3400 : 1100);
			B->SetCastShadows(bMega);
		}
	}
}

void ALatinaSurCielo::Pinta()
{
	const FVector S = HaciaElSol(Hora).GetSafeNormal();
	Altura = FMath::RadiansToDegrees(FMath::Asin(float(S.Z)));
	if (Sol)
	{
		ULightComponent* L = Sol->GetLightComponent();
		const bool bLuna = Altura < -5.5f;
		const FVector Hacia = bLuna ? FVector(.42, .38, .82).GetSafeNormal() : S;
		L->SetWorldRotation((-Hacia).Rotation());
		L->SetIntensity(bLuna ? .55f * FMath::Clamp((-5.5f - Altura) / 3, 0.f, 1.f) : 100000.f * FMath::Clamp((Altura + 5.5f) / 6, 0.f, 1.f) * (1 - .55f * Lluvia));
		// Con el cielo cerrado casi no hay sombras: la luz llega de todas partes
		L->SetDiffuseScale(1 - .93f * Lluvia);
		L->SetSpecularScale(1 - .97f * Lluvia);
		L->SetLightColor(bLuna ? FLinearColor(.62f, .74f, 1) : FLinearColor(1, 1, 1));
		if (UDirectionalLightComponent* D = Cast<UDirectionalLightComponent>(L); D && !D->bCastCloudShadows)
		{
			D->bCastCloudShadows = true;              // las nubes pasean su sombra por el barrio
			D->CloudShadowStrength = .75f;
			D->CloudShadowExtent = 22;
			D->MarkRenderStateDirty();
		}
	}
	if (Aire)
	{
		// De la calima de verano a la panza de burra de una tormenta
		Aire->SetMieScatteringScale(FMath::Lerp(.02f, .16f, Lluvia));
		Aire->SetMieExponentialDistribution(FMath::Lerp(1.2f, 7.f, Lluvia));
		Aire->SetMieAnisotropy(FMath::Lerp(.75f, .2f, Lluvia));
		Aire->SetRayleighScatteringScale(FMath::Lerp(.0331f, .012f, Lluvia));
		// El ozono se come el rojo antes que el verde: con el reparto de fábrica, la hora azul sale morada
		Aire->SetOtherAbsorption(FLinearColor(1, .70f, .08f));
		Aire->SetOtherAbsorptionScale(.0021f);
	}
	const float DeNoche = FMath::Clamp((2 - Altura) / 8, 0.f, 1.f);
	if (Bruma)
	{
		// De noche, el resplandor de la ciudad se queda en el aire; con lluvia, la cortina de agua
		Bruma->SetFogDensity(FMath::Max(.0045f * DeNoche, .010f * Lluvia));
		Bruma->SetFogHeightFalloff(.035f);
		Bruma->SetFogMaxOpacity(FMath::Lerp(.80f, .92f, Lluvia));
		const FLinearColor Ciudad = FLinearColor(1, .66f, .40f) * .030f, Gris = FLinearColor(.80f, .88f, 1) * 900 * FMath::Clamp((Altura + 4) / 20, 0.f, 1.f);
		Bruma->SetFogInscatteringColor(Ciudad * DeNoche + Gris * Lluvia * (1 - DeNoche));
	}
	if (Nubes)
	{
		Nubes->SetVisibility(GNubes != 0);
		TelaNubes->SetScalarParameterValue(TEXT("Cubre"), FMath::Lerp(Nublado, 1.f, FMath::Min(1.f, Lluvia * 1.6f)));
		TelaNubes->SetScalarParameterValue(TEXT("Denso"), FMath::Lerp(.035f, .06f, Lluvia));
		TelaNubes->SetScalarParameterValue(TEXT("Corre"), float((Dia % 40) * 24 + Hora) * 9);      // a 9 km por cada hora del juego
	}
	if (Exposicion)
	{
		// De noche la vista se abre: menos de 2 EV a la luz de las farolas
		const float Oscuro = FMath::GetMappedRangeValueClamped(FVector2f(4, -7), FVector2f(7, 1.7f), Altura);
		Exposicion->Settings.AutoExposureMinBrightness = Oscuro;
		Exposicion->Settings.AutoExposureBias = Altura < -4 ? -.1f : FMath::Lerp(FMath::GetMappedRangeValueClamped(FVector2f(4, 22), FVector2f(.42f, .26f), float(Altura)), -.05f, Lluvia);
		// Al ponerse el sol manda el cielo: las calles se quedan en penumbra, como en una foto
		Exposicion->Settings.AutoExposureBias -= .8f * FMath::Exp(-FMath::Square((Altura - 1) / 5)) * (1 - Lluvia);
	}
	if (Ajustes)
	{
		UKismetMaterialLibrary::SetScalarParameterValue(this, Ajustes, TEXT("Noche"), FMath::Clamp((4 - Altura) / 8, 0.f, 1.f));
		UKismetMaterialLibrary::SetScalarParameterValue(this, Ajustes, TEXT("Lluvia"), Lluvia);
	}
}

void ALatinaSurCielo::Tick(float Delta)
{
	Super::Tick(Delta);
	if (MinutosPorHora > 0)
	{
		Hora += Delta / 60 / MinutosPorHora;
		if (Hora >= 24)
		{
			Hora -= 24;
			++Dia;
		}
	}
	// En septiembre llueve poco: una tormenta de vez en cuando
	if ((Cambia -= Delta) <= 0)
	{
		QuiereLluvia = QuiereLluvia > 0 ? 0 : FMath::FRand() < .22f ? 1 : 0;
		Cambia = QuiereLluvia > 0 ? FMath::FRandRange(90.f, 200.f) : FMath::FRandRange(260.f, 600.f);
	}
	Lluvia = FMath::FInterpConstantTo(Lluvia, QuiereLluvia, Delta, .06f);
	if (Asienta > 0 || Enteras > 0)
	{
		// Lumen guarda la luz de rebote y la renueva poco a poco: tras un salto del día a la noche, las calles seguían claras un cuarto de minuto.
		// Mientras se asienta la hora nueva se rehace entera en cada imagen; después se deja todo como estaba, porque el motor no lo apaga solo y cuesta fps
		Asienta = FMath::Max(0.f, Asienta - Delta);
		Enteras = FMath::Max(0, Enteras - 1);
		RehazLuz(Asienta > 0 || Enteras > 0);
	}
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	const FVector Ojo = Camara ? Camara->GetCameraLocation() : FVector::ZeroVector;
	if ((Mira -= Delta) <= 0)
	{
		Mira = .25f;
		Pinta();
		Alumbra(Ojo);
	}
	// Bajo techo ni llueve ni se oye igual la calle
	FHitResult Toca;
	const bool bAlgo = GetWorld()->LineTraceSingleByObjectType(Toca, Ojo, Ojo + FVector(0, 0, 3000), FCollisionObjectQueryParams(ECC_WorldStatic));
	const ALatinaSurInstancias* Copia = bAlgo ? Cast<ALatinaSurInstancias>(Toca.GetActor()) : nullptr;
	const bool bTecho = bAlgo && !(Copia && Copia->Familia == TEXT("Arbolado"));       // la copa de un árbol no tapa la lluvia
	Dentro = FMath::FInterpTo(Dentro, bTecho ? 1.f : 0.f, Delta, 2.5f);
	const bool bLlueve = Lluvia > .05f && GGotas > 0 && Gotas->GetStaticMesh() && !bTecho;
	Gotas->SetWorldLocation(Ojo);
	const float Oscuro = FMath::Clamp((4 - Altura) / 8, 0.f, 1.f), Fuera = (1 - .72f * Dentro) * ULatinaSurSonido::General;
	const float Suena[] = {(1 - Oscuro) * (1 - .6f * Lluvia) * .55f, Oscuro * (1 - .7f * Lluvia) * .5f, Lluvia * .7f};
	for (int32 k = 0; k < Fondo.Num(); ++k)
	{
		if (Fondo[k])
		{
			Fondo[k]->SetVolumeMultiplier(FMath::Max(.001f, Suena[k] * Fuera));
		}
	}
	if (Gotas->IsVisible() != bLlueve)
	{
		Gotas->SetVisibility(bLlueve);
	}
}
