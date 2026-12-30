#include "Juego/LatinaSurHierba.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"

float ALatinaSurHierba::Alcance = 26;
int32 ALatinaSurHierba::Prisa = 2;

namespace
{
	constexpr double Lado = 400;
	constexpr int32 PorLado = 11;                 // matas en cada lado de la baldosa: una cada 36 cm

	FAutoConsoleVariableRef VarAlcance(TEXT("ls.Hierba"), ALatinaSurHierba::Alcance, TEXT("Metros de césped alrededor de la cámara; 0, ninguno"));
	FAutoConsoleVariableRef VarPrisa(TEXT("ls.HierbaPrisa"), ALatinaSurHierba::Prisa, TEXT("Baldosas de césped que se plantan por fotograma"));
}

ALatinaSurHierba::ALatinaSurHierba()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
}

void ALatinaSurHierba::BeginPlay()
{
	Super::BeginPlay();
	for (const TCHAR* N : {TEXT("SM_hierba_a"), TEXT("SM_hierba_b"), TEXT("SM_hierba_c")})
	{
		if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *(FString(TEXT("/Game/LatinaSur/Generado/Modelos/")) + N), nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			Matas.Add(M);
		}
	}
}

void ALatinaSurHierba::Planta(const FIntPoint& Cual, double Ojo)
{
	FRandomStream Azar(HashCombineFast(GetTypeHash(Cual.X), GetTypeHash(Cual.Y) * 31));
	TArray<FTransform> Sitios;
	TArray<float> Tonos;
	FCollisionQueryParams Como(SCENE_QUERY_STAT(LatinaSurHierba), true);
	Como.bReturnFaceIndex = true;
	const FCollisionObjectQueryParams Que(ECC_WorldStatic);
	TMap<TPair<const UPrimitiveComponent*, int32>, bool> Vistos;
	// Antes de mirarla entera, cinco catas: la mayoría de las baldosas son calle o tejado
	auto EsCesped = [&](double X, double Y, FHitResult& Toca)
	{
		if (!GetWorld()->LineTraceSingleByObjectType(Toca, FVector(X, Y, Ojo + 900), FVector(X, Y, Ojo - 2600), Que, Como) || !Toca.GetComponent() || Toca.ImpactNormal.Z < .6)
		{
			return false;
		}
		int32 Seccion = 0;
		const UMaterialInterface* M = Toca.GetComponent()->GetMaterialFromCollisionFaceIndex(Toca.FaceIndex, Seccion);
		return M && M->GetFName().ToString().EndsWith(TEXT("suelo_jardin"));
	};
	const FVector2D Esquina(Cual.X * Lado, Cual.Y * Lado);
	FHitResult Toca;
	bool bAlguna = false;
	for (const FVector2D& P : {FVector2D(.5, .5), FVector2D(.15, .15), FVector2D(.85, .15), FVector2D(.15, .85), FVector2D(.85, .85)})
	{
		bAlguna |= EsCesped(Esquina.X + P.X * Lado, Esquina.Y + P.Y * Lado, Toca);
	}
	if (!bAlguna)
	{
		Puestas.Add(Cual, nullptr);
		return;
	}
	const double Paso = Lado / PorLado;
	for (int32 k = 0; k < PorLado * PorLado; ++k)
	{
		const double X = Esquina.X + (k % PorLado + Azar.FRand()) * Paso, Y = Esquina.Y + (k / PorLado + Azar.FRand()) * Paso;
		const float Giro = Azar.FRand() * 360, Talla = Azar.FRandRange(.75f, 1.3f), Alza = Azar.FRandRange(.7f, 1.35f), Tono = Azar.FRand();
		if (EsCesped(X, Y, Toca))
		{
			const FQuat Cuesta = FQuat::FindBetweenNormals(FVector::UpVector, FMath::Lerp(FVector::UpVector, Toca.ImpactNormal, .8).GetSafeNormal());
			Sitios.Emplace(Cuesta * FRotator(0, Giro, 0).Quaternion(), Toca.ImpactPoint, FVector(Talla, Talla, Talla * Alza));
			Tonos.Add(Tono);
		}
	}
	UInstancedStaticMeshComponent* C = nullptr;
	if (Libres.Num())
	{
		C = Libres.Pop();
	}
	else
	{
		C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetupAttachment(RootComponent);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bVisibleInRayTracing = false;
		C->bAffectDistanceFieldLighting = false;
		C->bAffectDynamicIndirectLighting = false;
		C->SetNumCustomDataFloats(2);
		C->RegisterComponent();
	}
	C->SetStaticMesh(Matas[Azar.RandHelper(Matas.Num())]);
	C->AddInstances(Sitios, false, true);
	for (int32 k = 0; k < Tonos.Num(); ++k)
	{
		C->SetCustomDataValue(k, 0, Tonos[k], k + 1 == Tonos.Num());
	}
	C->SetVisibility(true);
	Puestas.Add(Cual, C);
}

void ALatinaSurHierba::Tick(float Delta)
{
	Super::Tick(Delta);
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Camara || Matas.IsEmpty())
	{
		return;
	}
	const FVector Ojo = Camara->GetCameraLocation();
	const double R = Alcance * 100;
	auto Lejos = [&](const FIntPoint& C) { return FVector2D::Distance(FVector2D((C.X + .5) * Lado, (C.Y + .5) * Lado), FVector2D(Ojo)); };
	for (auto It = Puestas.CreateIterator(); It; ++It)
	{
		if (Lejos(It->Key) > R + Lado * 1.6)
		{
			if (UInstancedStaticMeshComponent* C = It->Value)
			{
				C->ClearInstances();
				C->SetVisibility(false);
				Libres.Add(C);
			}
			It.RemoveCurrent();
		}
	}
	if (R <= 0)
	{
		return;
	}
	// Primero lo que está más cerca
	TArray<TPair<double, FIntPoint>> Faltan;
	const FIntPoint A(FMath::FloorToInt32((Ojo.X - R) / Lado), FMath::FloorToInt32((Ojo.Y - R) / Lado)), B(FMath::FloorToInt32((Ojo.X + R) / Lado), FMath::FloorToInt32((Ojo.Y + R) / Lado));
	for (int32 x = A.X; x <= B.X; ++x)
	{
		for (int32 y = A.Y; y <= B.Y; ++y)
		{
			const FIntPoint C(x, y);
			if (const double D = Lejos(C); D < R && !Puestas.Contains(C))
			{
				Faltan.Emplace(D, C);
			}
		}
	}
	Faltan.Sort([](const TPair<double, FIntPoint>& P, const TPair<double, FIntPoint>& Q) { return P.Key < Q.Key; });
	for (int32 k = 0; k < FMath::Min(Prisa, Faltan.Num()); ++k)
	{
		Planta(Faltan[k].Value, Ojo.Z);
	}
}
