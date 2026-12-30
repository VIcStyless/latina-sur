#include "Juego/LatinaSurEfectos.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/OverlapResult.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurSonido.h"
#include "Kismet/GameplayStatics.h"

ALatinaSurEfectos::ALatinaSurEfectos()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
	for (int32 k = 0; k < 4; ++k)
	{
		UInstancedStaticMeshComponent* C = CreateDefaultSubobject<UInstancedStaticMeshComponent>(*FString::Printf(TEXT("Capa%d"), k));
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->SetVisibleInRayTracing(false);
		C->NumCustomDataFloats = 2;
		Capas.Add(C);
	}
	Destello = CreateDefaultSubobject<UPointLightComponent>(TEXT("Destello"));
	Destello->SetupAttachment(RootComponent);
	Destello->SetIntensityUnits(ELightUnits::Candelas);
	Destello->SetLightColor(FLinearColor(1, .55f, .2f));
	Destello->SetAttenuationRadius(3000);
	Destello->SetVisibility(false);
}

ALatinaSurEfectos* ALatinaSurEfectos::Del(const UWorld* Mundo)
{
	static TWeakObjectPtr<ALatinaSurEfectos> Unico;
	if (!Unico.IsValid() || Unico->GetWorld() != Mundo)
	{
		Unico = nullptr;
		for (TActorIterator<ALatinaSurEfectos> It(Mundo); It; ++It)
		{
			Unico = *It;
		}
	}
	return Unico.Get();
}

void ALatinaSurEfectos::BeginPlay()
{
	Super::BeginPlay();
	const TCHAR* Mallas[] = {TEXT("traza"), TEXT("mota_polvo"), TEXT("mota_chispa"), TEXT("mota_fuego")};
	for (int32 k = 0; k < 4; ++k)
	{
		Capas[k]->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *(FString(TEXT("/Game/LatinaSur/Generado/Modelos/SM_")) + Mallas[k]), nullptr, LOAD_NoWarn | LOAD_Quiet));
	}
}

void ALatinaSurEfectos::Traza(const FVector& Desde, const FVector& Hasta)
{
	const FVector D = Hasta - Desde;
	Motas.Add({Desde, D, 0, FMath::Clamp(float(D.Size()) / 60000, .03f, .12f), 0, 0, 1, 0});
}

void ALatinaSurEfectos::Impacto(const FVector& Donde, const FVector& Normal, bool bMetal)
{
	for (int32 k = 0; k < (bMetal ? 7 : 5); ++k)
	{
		const FVector V = (Normal + FMath::VRand() * .7).GetSafeNormal() * FMath::FRandRange(60.f, bMetal ? 420.f : 170.f);
		Motas.Add({Donde + Normal * 3, V, 0, bMetal ? FMath::FRandRange(.12f, .3f) : FMath::FRandRange(.35f, .7f), bMetal ? 1.6f : FMath::FRandRange(5.f, 9.f), bMetal ? 0 : 34.f, bMetal ? FMath::FRandRange(.4f, .6f) : FMath::FRandRange(.8f, 1.f), bMetal ? 2 : 1});
	}
}

void ALatinaSurEfectos::Humo(const FVector& Donde, float Tamano, float Negro)
{
	if (Motas.Num() < 260)
	{
		Motas.Add({Donde, FVector(FMath::FRandRange(-30.f, 30.f), FMath::FRandRange(-30.f, 30.f), FMath::FRandRange(110.f, 190.f)), 0, FMath::FRandRange(1.4f, 2.4f), Tamano, Tamano * .9f, 1 - Negro, 1});
	}
}

void ALatinaSurEfectos::Revienta(const FVector& Donde, AActor* DeQuien)
{
	for (int32 k = 0; k < 34; ++k)
	{
		const FVector V = (FMath::VRand() + FVector(0, 0, .8)).GetSafeNormal() * FMath::FRandRange(200.f, 900.f);
		Motas.Add({Donde, V, 0, FMath::FRandRange(.35f, .8f), FMath::FRandRange(40.f, 90.f), 120, FMath::FRandRange(.4f, .8f), 3});
		Motas.Add({Donde, V * .35, 0, FMath::FRandRange(1.4f, 3.f), FMath::FRandRange(50.f, 110.f), 90, .1f, 1});
	}
	Destello->SetWorldLocation(Donde + FVector(0, 0, 120));
	Destello->SetIntensity(160000);
	Destello->SetVisibility(true);
	Luz = .35f;
	ULatinaSurSonido::Suena(this, TEXT("explosion"), Donde, 1);
	TArray<FOverlapResult> Toca;
	GetWorld()->OverlapMultiByObjectType(Toca, Donde, FQuat::Identity, FCollisionObjectQueryParams(ECC_TO_BITFIELD(ECC_Pawn) | ECC_TO_BITFIELD(ECC_Vehicle)), FCollisionShape::MakeSphere(620));
	TSet<const AActor*> Ya;
	ALatinaSurGente* Gente = ALatinaSurGente::Del(GetWorld());
	for (const FOverlapResult& T : Toca)
	{
		const UPrimitiveComponent* C = T.GetComponent();
		if (!C || !T.GetActor() || T.GetActor() == DeQuien)
		{
			continue;
		}
		const FVector D = C->GetComponentLocation() - Donde;
		const float Cuanto = 160 * FMath::Clamp(1.15f - float(D.Size()) / 620, 0.f, 1.f);
		if (T.GetActor() == Gente)
		{
			Gente->Hiere(C, Cuanto, D.GetSafeNormal() * 600);
		}
		else if (!Ya.Contains(T.GetActor()))
		{
			Ya.Add(T.GetActor());
			T.GetActor()->TakeDamage(Cuanto, FDamageEvent(), nullptr, DeQuien);
		}
	}
	if (Gente)
	{
		Gente->Asusta(Donde, 7000);
	}
}

void ALatinaSurEfectos::Tick(float Delta)
{
	Super::Tick(Delta);
	if (Luz > 0)
	{
		Luz -= Delta;
		Destello->SetIntensity(160000 * FMath::Max(0.f, Luz / .35f));
		if (Luz <= 0)
		{
			Destello->SetVisibility(false);
		}
	}
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Camara || (Motas.IsEmpty() && Capas[0]->GetInstanceCount() + Capas[1]->GetInstanceCount() + Capas[2]->GetInstanceCount() + Capas[3]->GetInstanceCount() == 0))
	{
		return;
	}
	const FVector Ojo = Camara->GetCameraLocation();
	TArray<FTransform> Van[4];
	TArray<FVector2f> Datos[4];
	for (int32 k = Motas.Num() - 1; k >= 0; --k)
	{
		FMota& M = Motas[k];
		M.Vida += Delta;
		if (M.Vida >= M.Dura)
		{
			Motas.RemoveAtSwap(k);
			continue;
		}
		const float T = M.Vida / M.Dura;
		if (M.Tipo == 0)
		{
			// Un trazo de unos metros que recorre la trayectoria
			const double Largo = M.V.Size(), Cola = FMath::Min(700., Largo * .6);
			const FVector D = M.V / FMath::Max(Largo, 1.);
			const FVector P = M.P + D * FMath::Lerp(0., Largo - Cola, double(T));
			Van[0].Emplace(FRotationMatrix::MakeFromX(D).ToQuat(), P, FVector(Cola / 100, 1, 1));
			Datos[0].Emplace(1.f, 1.f);
			continue;
		}
		M.V += FVector(0, 0, M.Tipo == 2 ? -700 : 0) * Delta;
		M.V *= FMath::Max(0.f, 1 - Delta * (M.Tipo == 2 ? .5f : 2.f));
		M.P += M.V * Delta;
		const float S = (M.Tamano + M.Crece * M.Vida) / 50;
		Van[M.Tipo].Emplace(FRotationMatrix::MakeFromX(Ojo - M.P).ToQuat(), M.P, FVector(S));
		Datos[M.Tipo].Emplace(M.Tono, 1 - T);
	}
	for (int32 k = 0; k < 4; ++k)
	{
		Capas[k]->ClearInstances();
		if (Van[k].Num())
		{
			Capas[k]->AddInstances(Van[k], false, true);
			for (int32 i = 0; i < Van[k].Num(); ++i)
			{
				Capas[k]->SetCustomData(i, MakeArrayView(&Datos[k][i].X, 2), i == Van[k].Num() - 1);
			}
		}
	}
}
