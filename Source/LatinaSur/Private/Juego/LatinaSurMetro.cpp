#include "Juego/LatinaSurMetro.h"

#include "Components/AudioComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DamageEvents.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurSonido.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogMetro, Display, All);

namespace
{
	// Las medidas del coche son las de Herramientas/mapa/modelos_metro.py
	constexpr double Separa = 1560, Bogie = 500, Entre = 200;       // Entre: cm de un punto de la vía al siguiente
	constexpr float Punta = 1650, Frena = 85, Arranca = 90, Corre = 61, Parado = 19, Cierra = 3.5f;

	/** Cada vía: cuántos coches lleva su tren, de qué modelo es y dónde se sale si se sigue en él hasta el túnel. Fuera: la estación siguiente, si no está en el mapa. */
	struct FLinea { int32 Coches; const TCHAR* Modelo; const TCHAR* Siguiente; const TCHAR* Fuera; };
	const FLinea Lineas[] = {{6, TEXT("tren"), TEXT("metro_empalme"), nullptr}, {6, TEXT("tren"), TEXT("metro_eugenia"), nullptr}, {4, TEXT("cerca"), TEXT("cerca_aluche"), TEXT("Laguna")}, {4, TEXT("cerca"), TEXT("cerca_freire"), nullptr}};
}

double ALatinaSurMetro::FTren::Largo() const
{
	return Coches * Separa;
}

ALatinaSurMetro::ALatinaSurMetro()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
}

ALatinaSurMetro* ALatinaSurMetro::Del(const UWorld* Mundo)
{
	static TWeakObjectPtr<ALatinaSurMetro> Unico;
	if (!Unico.IsValid() || Unico->GetWorld() != Mundo)
	{
		Unico = nullptr;
		for (TActorIterator<ALatinaSurMetro> It(Mundo); It; ++It)
		{
			Unico = *It;
		}
	}
	return Unico.Get();
}

void ALatinaSurMetro::Lee(const TCHAR* Fichero)
{
	TArray<FString> Filas;
	FFileHelper::LoadFileToStringArray(Filas, *(FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos") / Fichero));
	for (const FString& Fila : Filas)
	{
		TArray<FString> V;
		Fila.ParseIntoArray(V, TEXT(";"));
		if (V.Num() == 4)
		{
			const int32 K = FMath::Clamp(FCString::Atoi(*V[0]), 0, int32(UE_ARRAY_COUNT(Lineas)) - 1);
			while (Trenes.Num() <= K)
			{
				Trenes.AddDefaulted();
			}
			Trenes[K].Via.Emplace(FCString::Atod(*V[1]), FCString::Atod(*V[2]), FCString::Atod(*V[3]));
		}
		else if (V.Num() == 3 && Trenes.IsValidIndex(FCString::Atoi(*V[1])))
		{
			Trenes[FCString::Atoi(*V[1])].Para = FCString::Atod(*V[2]) * 100;
		}
	}
}

void ALatinaSurMetro::BeginPlay()
{
	Super::BeginPlay();
	Lee(TEXT("metro.csv"));
	Lee(TEXT("cercanias_osm.csv"));
	auto Malla = [this](const TCHAR* Cual, USceneComponent* De, bool bChoca)
	{
		UStaticMeshComponent* M = NewObject<UStaticMeshComponent>(this);
		M->SetupAttachment(De);
		M->SetMobility(EComponentMobility::Movable);
		M->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/LatinaSur/Generado/Modelos/SM_%s"), Cual), nullptr, LOAD_NoWarn | LOAD_Quiet));
		M->SetCollisionProfileName(bChoca ? TEXT("BlockAllDynamic") : TEXT("NoCollision"));
		M->SetCanEverAffectNavigation(false);
		M->RegisterComponent();
		return M;
	};
	for (int32 K = 0; K < Trenes.Num(); ++K)
	{
		FTren& T = Trenes[K];
		T.Desde = Ejes.Num();
		T.Coches = Lineas[K].Coches;
		const FString Suyo = Lineas[K].Modelo;
		for (int32 J = 0; J < T.Coches; ++J)
		{
			USceneComponent* E = NewObject<USceneComponent>(this);
			E->SetupAttachment(GetRootComponent());
			E->SetMobility(EComponentMobility::Movable);
			E->RegisterComponent();
			Ejes.Add(E);
			const bool bPunta = J == 0 || J == T.Coches - 1;
			UStaticMeshComponent* C = Malla(*(Suyo + (bPunta ? TEXT("_cabina") : TEXT("_coche"))), E, true);
			UStaticMeshComponent* L = Malla(bPunta ? TEXT("tren_lunas") : TEXT("tren_lunas_b"), E, false);
			L->SetCastShadow(false);
			if (J == T.Coches - 1)
			{
				C->SetRelativeRotation(FRotator(0, 180, 0));
				L->SetRelativeRotation(FRotator(0, 180, 0));
			}
			Cajas.Add(C);
			if (bPunta)
			{
				Malla(J ? TEXT("tren_colas") : TEXT("tren_faros"), C, false);
			}
			if (J == 0)
			{
				USpotLightComponent* F = NewObject<USpotLightComponent>(this);
				F->SetupAttachment(E);
				F->SetMobility(EComponentMobility::Movable);
				F->SetRelativeLocationAndRotation(FVector(765, 0, 140), FRotator(-4, 0, 0));
				F->SetIntensityUnits(ELightUnits::Candelas);
				F->SetIntensity(5200);
				F->SetInnerConeAngle(9);
				F->SetOuterConeAngle(26);
				F->SetAttenuationRadius(5200);
				F->SetLightColor(FLinearColor(1, .95f, .84f));
				F->SetCastShadows(false);
				F->RegisterComponent();
			}
			for (int32 G = 0; G < 4; ++G)
			{
				UStaticMeshComponent* H = Malla(*(Suyo + (G % 2 ? TEXT("_hojas_b") : TEXT("_hojas_a"))), E, true);
				H->SetRelativeRotation(FRotator(0, G > 1 ? 180 : 0, 0));
				Hojas.Add(H);
			}
		}
		Ruidos.Add(ULatinaSurSonido::Pega(Ejes[T.Desde + 1], TEXT("tren"), .9f, 9000));
		const float Donde[] = {-330, 0, 0, -80};
		Pon(K, Donde[K]);
	}
	if (const ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld()))
	{
		for (const TCHAR* Boca : {TEXT("metro_empalme"), TEXT("metro_campamento"), TEXT("metro_eugenia"), TEXT("metro_carabanchel"), TEXT("metro_carpetana"), TEXT("metro_aviacion"), TEXT("cerca_aguilas"), TEXT("cerca_freire")})
		{
			if (const ALatinaSurMisiones::FLugar* L = M->Lugar(Boca))
			{
				UStaticMeshComponent* P = Malla(FCString::Strncmp(Boca, TEXT("cerca"), 5) ? TEXT("metro_poste") : TEXT("cerca_poste"), GetRootComponent(), true);
				P->SetWorldLocationAndRotation(L->Donde + FRotator(0, L->Hacia, 0).RotateVector(FVector(-60, 130, 0)), FRotator(0, L->Hacia + 90, 0));
			}
		}
	}
	UE_LOG(LogMetro, Display, TEXT("%d trenes, vías de %s"), Trenes.Num(), *FString::JoinBy(Trenes, TEXT(" y "), [](const FTren& T) { return FString::Printf(TEXT("%.0f m"), (T.Via.Num() - 1) * Entre / 100); }));
}

FVector ALatinaSurMetro::En(const TArray<FVector>& Via, double S)
{
	const int32 K = FMath::Clamp(FMath::FloorToInt32(S / Entre), 0, Via.Num() - 2);
	return Via[K] + (Via[K + 1] - Via[K]) * (S / Entre - K);
}

void ALatinaSurMetro::Coloca(int32 K)
{
	const FTren& T = Trenes[K];
	const double Fin = (T.Via.Num() - 1) * Entre;
	for (int32 J = 0; J < T.Coches; ++J)
	{
		const double S = T.S + ((T.Coches - 1) / 2.0 - J) * Separa;
		const FVector A = En(T.Via, S + Bogie), B = En(T.Via, S - Bogie);
		USceneComponent* E = Ejes[T.Desde + J];
		E->SetWorldLocationAndRotation((A + B) / 2, (A - B).Rotation());
		// En cada punta de la vía está la boca del túnel: el coche que no ha salido, o que ya ha entrado, ni se ve ni estorba
		const bool bFuera = S > 0 && S < Fin;
		if (E->GetVisibleFlag() != bFuera)
		{
			E->SetVisibility(bFuera, true);
			Cajas[T.Desde + J]->SetCollisionEnabled(bFuera ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
		}
	}
}

void ALatinaSurMetro::Puertas(int32 K, float Abre)
{
	FTren& T = Trenes[K];
	if (T.Abre == Abre)
	{
		return;
	}
	T.Abre = Abre;
	const float D = Corre * FMath::InterpEaseInOut(0.f, 1.f, Abre, 2);
	for (int32 J = 0; J < T.Coches; ++J)
	{
		for (int32 G = 0; G < 2; ++G)            // el andén siempre queda a la derecha
		{
			UStaticMeshComponent* H = Hojas[(T.Desde + J) * 4 + G];
			H->SetRelativeLocation(FVector(G ? D : -D, 0, 0));
			const bool bEstorba = Abre < .45f;
			if ((H->GetCollisionEnabled() != ECollisionEnabled::NoCollision) != bEstorba)
			{
				H->SetCollisionEnabled(bEstorba ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
			}
		}
	}
}

int32 ALatinaSurMetro::Lleva(const ACharacter* Quien) const
{
	const UPrimitiveComponent* B = Quien ? Cast<UPrimitiveComponent>(Quien->GetMovementBaseObject()) : nullptr;
	const int32 J = B && B->GetOwner() == this ? Cajas.IndexOfByPredicate([B](const TObjectPtr<UStaticMeshComponent>& C) { return C == B; }) : INDEX_NONE;
	return J == INDEX_NONE ? INDEX_NONE : Trenes.IndexOfByPredicate([J](const FTren& T) { return J >= T.Desde && J < T.Desde + T.Coches; });
}

void ALatinaSurMetro::Arrolla(int32 K, float Delta)
{
	APawn* Q = UGameplayStatics::GetPlayerPawn(this, 0);
	const FTren& T = Trenes[K];
	if (!Q || T.V < 250 || Lleva(Cast<ACharacter>(Q)) == K)
	{
		return;
	}
	const FTransform M = Ejes[T.Desde]->GetComponentTransform();
	const FVector L = M.InverseTransformPosition(Q->GetActorLocation());
	if (L.X > 640 && L.X < 820 + T.V * Delta && FMath::Abs(L.Y) < 155 && L.Z > -40 && L.Z < 340)
	{
		if (ACharacter* C = Cast<ACharacter>(Q))
		{
			C->LaunchCharacter(M.TransformVectorNoScale(FVector(T.V * .7f, L.Y < 0 ? -620 : 620, 380)), true, true);
		}
		Q->TakeDamage(T.V * .11f, FDamageEvent(), nullptr, this);
		ULatinaSurSonido::Suena(this, TEXT("golpe"), Q->GetActorLocation());
	}
}

void ALatinaSurMetro::Tick(float Delta)
{
	Super::Tick(Delta);
	ALatinaSurMando* J = Cast<ALatinaSurMando>(GetWorld()->GetFirstPlayerController());
	const int32 Suyo = Lleva(J ? Cast<ACharacter>(J->GetPawn()) : nullptr);
	const ALatinaSurMisiones* M = ALatinaSurMisiones::Del(GetWorld());
	for (int32 K = 0; K < Trenes.Num(); ++K)
	{
		FTren& T = Trenes[K];
		if (T.Via.Num() < 2)
		{
			continue;
		}
		if (T.Espera > 0)
		{
			T.Espera -= Delta;
			if (T.bParado)
			{
				Puertas(K, FMath::FInterpConstantTo(T.Abre, T.Espera > Cierra ? 1.f : 0.f, Delta, .9f));
				if (T.Espera < Cierra + 2 && !T.bAvisado)
				{
					T.bAvisado = true;
					ULatinaSurSonido::Suena(this, TEXT("tren_aviso"), Ejes[T.Desde + T.Coches / 2]->GetComponentLocation() + FVector(0, 0, 250), .8f);
				}
				if (T.Espera <= 0)
				{
					T.bParado = false;
					Puertas(K, 0);
					const ALatinaSurMisiones::FLugar* L = M ? M->Lugar(Lineas[K].Siguiente) : nullptr;
					if (Suyo == K && L)
					{
						J->Avisa(TEXT("Próxima parada: ") + (Lineas[K].Fuera ? FString(Lineas[K].Fuera) : L->Nombre.Replace(TEXT("Metro "), TEXT("")).Replace(TEXT("Cercanías "), TEXT(""))));
					}
				}
			}
			continue;
		}
		const float Tope = T.bHaParado ? Punta : FMath::Min(Punta, FMath::Sqrt(2 * Frena * FMath::Max(0.0, T.Para - T.S)));
		T.V = FMath::Min(T.V + Arranca * Delta, Tope);
		T.S += T.V * Delta;
		if (!T.bHaParado && T.Para - T.S < 1)
		{
			T.S = T.Para;
			T.V = 0;
			T.bParado = T.bHaParado = true;
			T.bAvisado = false;
			T.Espera = Parado;
		}
		if (T.S - T.Largo() / 2 > (T.Via.Num() - 1) * Entre)
		{
			T.S = -T.Largo() / 2;
			T.bHaParado = false;
			T.Espera = 12;
		}
		Coloca(K);
		Arrolla(K, Delta);
		if (Ruidos.IsValidIndex(K) && Ruidos[K])
		{
			Ruidos[K]->SetVolumeMultiplier(ULatinaSurSonido::General * FMath::GetMappedRangeValueClamped(FVector2f(0, 1100), FVector2f(.05f, 1), T.V));
			Ruidos[K]->SetPitchMultiplier(FMath::GetMappedRangeValueClamped(FVector2f(0, Punta), FVector2f(.55f, 1.12f), T.V));
		}
		// Quien sigue dentro cuando su coche entra en el túnel, sale en la estación siguiente
		if (Suyo == K && J && M && T.bHaParado)
		{
			const FVector P = J->GetPawn()->GetActorLocation();
			const ALatinaSurMisiones::FLugar* L = M->Lugar(Lineas[K].Siguiente);
			if (L && FVector::Dist(P, T.Via.Last()) < 900)
			{
				UE_LOG(LogMetro, Display, TEXT("Baja en %s"), *L->Nombre);
				J->Lleva(L->Donde, L->Hacia, Lineas[K].Fuera ? FString::Printf(TEXT("%s queda fuera del mapa: vuelves a Aluche"), Lineas[K].Fuera) : L->Nombre);
			}
		}
	}
}

bool ALatinaSurMetro::Pon(int32 K, float Metros)
{
	if (!Trenes.IsValidIndex(K) || Trenes[K].Via.Num() < 2)
	{
		return false;
	}
	FTren& T = Trenes[K];
	T.S = T.Para + Metros * 100;
	T.bParado = Metros == 0;
	T.bHaParado = Metros >= 0;
	T.bAvisado = false;
	T.Espera = T.bParado ? Parado : 0;
	T.V = T.bParado ? 0 : Punta;
	Puertas(K, T.bParado ? 1 : 0);
	Coloca(K);
	return true;
}

FVector ALatinaSurMetro::Dentro(int32 K, const FVector& Metros, float* Rumbo) const
{
	if (!Trenes.IsValidIndex(K))
	{
		return FVector::ZeroVector;
	}
	const double X = Metros.X * 100;
	const int32 Coches = Trenes[K].Coches, J = FMath::Clamp(FMath::RoundToInt32((Coches - 1) / 2.0 - X / Separa), 0, Coches - 1);
	const FTransform T = Ejes[Trenes[K].Desde + J]->GetComponentTransform();
	if (Rumbo)
	{
		*Rumbo = T.Rotator().Yaw;
	}
	return T.TransformPosition(FVector(X - ((Coches - 1) / 2.0 - J) * Separa, Metros.Y * 100, Metros.Z * 100));
}

FString ALatinaSurMetro::Cuenta() const
{
	return FString::JoinBy(Trenes, TEXT("; "), [this](const FTren& T)
	{
		return FString::Printf(TEXT("tren %d: a %.1f m de la parada, %.0f km/h, puertas %.1f"), int32(&T - Trenes.GetData()), (T.S - T.Para) / 100, T.V * .036f, T.Abre);
	});
}
