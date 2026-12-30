#include "Juego/LatinaSurGente.h"

#include "Animation/AnimSequenceBase.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/BlendSpace.h"
#include "Camera/PlayerCameraManager.h"
#include "CollisionQueryParams.h"
#include "Components/CapsuleComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogGente, Log, All);

namespace
{
	TAutoConsoleVariable<int32> CuantaGente(TEXT("LS.Gente"), 64, TEXT("Vecinos que puede haber a la vez alrededor del jugador"));
	constexpr float Casilla = 3200.f, Lejos = 13000.f, Fuera = 15500.f;
	const TCHAR* Quienes[] = {TEXT("h01"), TEXT("h02"), TEXT("m02"), TEXT("h03"), TEXT("m03"), TEXT("h04"), TEXT("m04"),
		TEXT("h05"), TEXT("m05"), TEXT("h06"), TEXT("m06"), TEXT("h07"), TEXT("m07"), TEXT("m08")};
	const TCHAR* Raiz = TEXT("/Game/LatinaSur/Generado/Personas/");

	FIntPoint EnCasilla(double X, double Y)
	{
		return FIntPoint(FMath::FloorToInt32(X / Casilla), FMath::FloorToInt32(Y / Casilla));
	}
}

ALatinaSurGente::ALatinaSurGente()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
}

bool ALatinaSurGente::LeeRed()
{
	const FString Carpeta = FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos/");
	TArray<uint8> A, B;
	if (!FFileHelper::LoadFileToArray(A, *(Carpeta / TEXT("red_peatonal.bin"))) || A.Num() < 16 || FMemory::Memcmp(A.GetData(), "LSP1", 4) != 0)
	{
		UE_LOG(LogGente, Warning, TEXT("No hay red peatonal: falta pasar Herramientas/mapa/peatones.py"));
		return false;
	}
	int32 N[3];
	FMemory::Memcpy(N, A.GetData() + 4, 12);
	if (A.Num() != 16 + int64(N[0]) * 20 + int64(N[1]) * 8 + int64(N[2]) * 16)
	{
		UE_LOG(LogGente, Error, TEXT("La red peatonal está incompleta"));
		return false;
	}
	Puntos.SetNumUninitialized(N[0]);
	FMemory::Memcpy(Puntos.GetData(), A.GetData() + 16, N[0] * 20);
	TArray<FIntPoint> Enlaces;
	Enlaces.SetNumUninitialized(N[1]);
	FMemory::Memcpy(Enlaces.GetData(), A.GetData() + 16 + int64(N[0]) * 20, N[1] * 8);
	Bancos.SetNumUninitialized(N[2]);
	FMemory::Memcpy(Bancos.GetData(), A.GetData() + 16 + int64(N[0]) * 20 + int64(N[1]) * 8, N[2] * 16);
	const int32 Normales = Enlaces.Num();
	if (FFileHelper::LoadFileToArray(B, *(Carpeta / TEXT("red_peatonal_osm.bin")), FILEREAD_Silent) && B.Num() >= 8 && FMemory::Memcmp(B.GetData(), "LSX1", 4) == 0)
	{
		int32 M = 0;
		FMemory::Memcpy(&M, B.GetData() + 4, 4);
		if (B.Num() == 8 + int64(M) * 8)
		{
			Enlaces.AddUninitialized(M);
			FMemory::Memcpy(Enlaces.GetData() + Normales, B.GetData() + 8, M * 8);
		}
	}
	TArray<FString> Filas;
	FFileHelper::LoadFileToStringArray(Filas, *(Carpeta / TEXT("gente_fija.csv")));
	for (const FString& Fila : Filas)
	{
		// x, y, z, giro, sentado, quién (-1, cualquiera) y ropa
		TArray<FString> V;
		if (Fila.ParseIntoArray(V, TEXT(",")) == 7 && V[0].IsNumeric())
		{
			Puestos.Add({FVector4f(FCString::Atof(*V[0]), FCString::Atof(*V[1]), FCString::Atof(*V[2]), FCString::Atof(*V[3])), FCString::Atoi(*V[4]) != 0, FCString::Atoi(*V[5]), FCString::Atoi(*V[6]) & 1});
		}
	}
	Inicio.Init(0, Puntos.Num() + 1);
	for (const FIntPoint& E : Enlaces)
	{
		++Inicio[E.X + 1];
		++Inicio[E.Y + 1];
	}
	for (int32 i = 0; i < Puntos.Num(); ++i)
	{
		Inicio[i + 1] += Inicio[i];
	}
	Vecindad.SetNumUninitialized(Inicio.Last());
	TArray<int32> Lleva = Inicio;
	for (int32 k = 0; k < Enlaces.Num(); ++k)
	{
		const bool bPaso = k >= Normales;
		Vecindad[Lleva[Enlaces[k].X]++] = bPaso ? -1 - Enlaces[k].Y : Enlaces[k].Y;
		Vecindad[Lleva[Enlaces[k].Y]++] = bPaso ? -1 - Enlaces[k].X : Enlaces[k].X;
	}
	for (int32 i = 0; i < Puntos.Num(); ++i)
	{
		Casillas.FindOrAdd(EnCasilla(Puntos[i].P.X, Puntos[i].P.Y)).Add(i);
	}
	for (int32 i = 0; i < Bancos.Num(); ++i)
	{
		CasillasBanco.FindOrAdd(EnCasilla(Bancos[i].X, Bancos[i].Y)).Add(i);
	}
	UE_LOG(LogGente, Display, TEXT("Red peatonal: %d puntos, %d enlaces, %d pasos y %d bancos"), N[0], Normales, Enlaces.Num() - Normales, N[2]);
	return true;
}

void ALatinaSurGente::BeginPlay()
{
	Super::BeginPlay();
	Andares = LoadObject<UBlendSpace>(nullptr, *FString::Printf(TEXT("%sAnim/BS_Idle_Walk_Run_LS"), Raiz));
	for (const TCHAR* Q : Quienes)
	{
		if (USkeletalMesh* Malla = LoadObject<USkeletalMesh>(nullptr, *FString::Printf(TEXT("%sMallas/SK_%s"), Raiz, Q)))
		{
			RopaDesde.Add(Ropas.Num());
			Cuerpos.Add(Malla);
			for (const FSkeletalMaterial& M : Malla->GetMaterials())
			{
				// La primera ropa es MI_<quien>a_<parte>; la segunda, MI_<quien>b_<parte>
				const FString Otra = M.MaterialInterface ? M.MaterialInterface->GetPathName().Replace(*FString::Printf(TEXT("%sa_"), Q), *FString::Printf(TEXT("%sb_"), Q)) : FString();
				Ropas.Add(Otra.IsEmpty() ? nullptr : LoadObject<UMaterialInterface>(nullptr, *Otra, nullptr, LOAD_NoWarn | LOAD_Quiet));
			}
		}
	}
	for (const TCHAR* C : {TEXT("Front_01"), TEXT("Front_02"), TEXT("Back_01"), TEXT("Left_01"), TEXT("Right_01")})
	{
		if (UAnimSequenceBase* A = LoadObject<UAnimSequenceBase>(nullptr, *FString::Printf(TEXT("%sAnim/MM_Death_%s_LS"), Raiz, C), nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			Caidas.Add(A);
		}
	}
	if (!Andares || Cuerpos.IsEmpty() || !LeeRed())
	{
		SetActorTickEnabled(false);
	}
}

USkeletalMesh* ALatinaSurGente::UnCuerpo(int32 Cual, bool bEnBici) const
{
	TArray<USkeletalMesh*, TInlineAllocator<24>> Valen;
	for (USkeletalMesh* M : Cuerpos)
	{
		// Con falda larga o de traje no se monta en bici
		const FString N = M->GetName().Right(3);
		if (!bEnBici || !(N == TEXT("m03") || N == TEXT("m05") || N == TEXT("m08") || N == TEXT("h04")))
		{
			Valen.Add(M);
		}
	}
	return Valen.IsEmpty() ? nullptr : Valen[Cual % Valen.Num()];
}

int32 ALatinaSurGente::EnEscena() const
{
	int32 N = 0;
	for (const FLatinaSurVecino& V : Vecinos)
	{
		N += V.Hace != ELatinaSurHace::Nada;
	}
	return N;
}

bool ALatinaSurGente::Cruce(int32 A, int32 B) const
{
	for (int32 k = Inicio[A]; k < Inicio[A + 1]; ++k)
	{
		if (Vecindad[k] == -1 - B)
		{
			return true;
		}
	}
	return false;
}

/** Los puntos y bancos que hay alrededor, y cuánta gente les toca: más en las calles con comercio que en las traseras. */
void ALatinaSurGente::MiraCerca(const FVector& Ojo)
{
	UltimoOjo = Ojo;
	Cerca.Reset();
	BancosCerca.Reset();
	const FIntPoint C = EnCasilla(Ojo.X, Ojo.Y);
	const int32 R = FMath::CeilToInt32(Lejos / Casilla);
	float Vida = 0;
	for (int32 x = -R; x <= R; ++x)
	{
		for (int32 y = -R; y <= R; ++y)
		{
			if (const TArray<int32>* L = Casillas.Find(C + FIntPoint(x, y)))
			{
				for (int32 i : *L)
				{
					if (FVector2D::DistSquared(FVector2D(Puntos[i].P.X, Puntos[i].P.Y), FVector2D(Ojo)) < Lejos * Lejos)
					{
						Cerca.Add(i);
						Vida += Puntos[i].Vida;
					}
				}
			}
			if (const TArray<int32>* L = CasillasBanco.Find(C + FIntPoint(x, y)))
			{
				BancosCerca.Append(*L);
			}
		}
	}
	Quiero = FMath::RoundToInt32(FMath::Clamp(FMath::RoundToInt32(Vida * .055f), Cerca.IsEmpty() ? 0 : 14, FMath::Max(0, CuantaGente.GetValueOnGameThread())) * ALatinaSurCielo::Bullicio(GetWorld()));
}

float ALatinaSurGente::AlturaSuelo(const FVector& Donde, float SiNo) const
{
	FHitResult Toca;
	const FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurGente), false, this);
	return GetWorld()->LineTraceSingleByObjectType(Toca, FVector(Donde.X, Donde.Y, SiNo + 90), FVector(Donde.X, Donde.Y, SiNo - 160), FCollisionObjectQueryParams(ECC_WorldStatic), Sin) ? float(Toca.ImpactPoint.Z) : SiNo;
}

bool ALatinaSurGente::Viste(FLatinaSurVecino& V, int32 Quien, int32 Ropa)
{
	USkeletalMesh* Malla = Cuerpos[Quien];
	V.Quien = Quien;
	V.Vida = 100;
	V.Susto = 0;
	V.Alto = Malla->GetBounds().BoxExtent.Z * 2;
	const int32 N = Malla->GetMaterials().Num();
	auto Pon = [&](USkinnedMeshComponent* Cual)
	{
		Cual->EmptyOverrideMaterials();
		for (int32 k = 0; k < N && Ropa; ++k)
		{
			if (UMaterialInterface* M = Ropas[RopaDesde[Quien] + k])
			{
				Cual->SetMaterial(k, M);
			}
		}
	};
	if (V.Hace == ELatinaSurHace::Sentado)
	{
		V.Quieto->SetSkinnedAssetAndUpdate(Malla);
		Pon(V.Quieto);
	}
	else
	{
		V.Cuerpo->SetSkeletalMeshAsset(Malla);
		Pon(V.Cuerpo);
		V.Cuerpo->PlayAnimation(Andares, true);
		if (UAnimSingleNodeInstance* A = V.Cuerpo->GetSingleNodeInstance())
		{
			A->SetPosition(FMath::FRand() * A->GetLength(), false);
		}
	}
	V.Bulto->SetCapsuleSize(24, FMath::Max(V.Alto / 2, 30.f));
	return true;
}

void ALatinaSurGente::Quita(FLatinaSurVecino& V)
{
	V.Hace = ELatinaSurHace::Nada;
	V.Banco = INDEX_NONE;
	V.Cuerpo->SetVisibility(false);
	V.Cuerpo->SetComponentTickEnabled(false);
	V.Quieto->SetVisibility(false);
	V.Bulto->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}

/** En el banco, con las manos sobre las piernas. La cabeza y los brazos cambian de uno a otro. */
void ALatinaSurGente::Sienta(FLatinaSurVecino& V, const FVector4f& B, float Corre, int32 Quien, int32 Ropa)
{
	V.Hace = ELatinaSurHace::Sentado;
	Viste(V, Quien, Ropa);
	const FRotator Hacia(0, B.W, 0);
	V.Sitio = FVector(B.X, B.Y, B.Z) + Hacia.RotateVector(FVector(0, Corre, 0));
	V.Quieto->SetWorldLocationAndRotation(V.Sitio, FRotator(0, B.W - 90, 0));
	FLatinaSurPostura P;
	if (P.Empieza(V.Quieto))
	{
		auto Al = [](const FVector& Q) { return FVector(-Q.Y, Q.X, Q.Z); };
		auto Adelante = [&](float Grados) { return FQuat(FVector(-1, 0, 0), FMath::DegreesToRadians(Grados)); };
		const float Atras = FMath::FRandRange(-14.f, 6.f);
		P.Lleva(TEXT("pelvis"), Al(FVector(17, 0, 57)));
		P.Gira(TEXT("pelvis"), Adelante(Atras - 6));
		P.Gira(TEXT("spine_02"), Adelante(8));
		P.Gira(TEXT("neck_01"), FQuat(FVector::UpVector, FMath::DegreesToRadians(FMath::FRandRange(-38.f, 38.f))) * Adelante(FMath::FRandRange(-4.f, 16.f) - Atras));
		const bool bCruza = FMath::FRand() < .25f;
		for (int32 k = 0; k < 2; ++k)
		{
			const float S = k ? 1.f : -1.f;
			const FString L = k ? TEXT("_r") : TEXT("_l");
			const FVector Pie = bCruza && k ? FVector(70, -8, 16) : FVector(58 + FMath::FRandRange(-6.f, 9.f), S * FMath::FRandRange(9.f, 16.f), 9.5f);
			P.Dobla(*(TEXT("thigh") + L), *(TEXT("calf") + L), *(TEXT("foot") + L), Al(Pie), Al(FVector(1, S * .15f, .9f)));
			P.Gira(*(TEXT("foot") + L), FQuat::FindBetweenVectors(P.Donde(*(TEXT("ball") + L)) - P.Donde(*(TEXT("foot") + L)), Al(FVector(1, S * .18f, -.5f))));
			P.Dobla(*(TEXT("upperarm") + L), *(TEXT("lowerarm") + L), *(TEXT("hand") + L), Al(FVector(42 + FMath::FRandRange(-5.f, 5.f), S * 12, 66)), Al(FVector(-.5f, S * .6f, -.5f)));
			P.Gira(*(TEXT("hand") + L), FQuat::FindBetweenVectors(P.Donde(*(TEXT("middle_01") + L)) - P.Donde(*(TEXT("hand") + L)), Al(FVector(1, -S * .25f, -.16f))));
		}
		P.CierraManos(14);
		P.Aplica();
	}
	V.Quieto->SetVisibility(true);
	V.Cuerpo->SetVisibility(false);
	V.Bulto->SetWorldLocation(V.Sitio + Hacia.RotateVector(FVector(20, 0, 60)));
	V.Bulto->SetCapsuleSize(26, 60);
	V.Bulto->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
}

/** Busca sitio a un vecino: lejos de la vista, o en cualquier parte si la partida acaba de empezar. */
void ALatinaSurGente::Coloca(FLatinaSurVecino& V, bool bAlEmpezar, const FVector& Ojo, const FVector& Mira)
{
	auto Sirve = [&](const FVector& P)
	{
		const FVector D = P - Ojo;
		const double L = D.Size2D();
		if (bAlEmpezar)
		{
			return L > 500 && L < Lejos;
		}
		const bool bDelante = FVector::DotProduct(D.GetSafeNormal(), Mira) > .55;
		return L < Lejos && L > (bDelante ? 8500 : 3500);
	};
	const float Suerte = FMath::FRand();
	if (Suerte < .13f && !BancosCerca.IsEmpty())
	{
		const int32 B = BancosCerca[FMath::RandRange(0, BancosCerca.Num() - 1)];
		const bool bOcupado = Vecinos.ContainsByPredicate([B](const FLatinaSurVecino& O) { return O.Banco == B; });
		if (!bOcupado && Sirve(FVector(Bancos[B].X, Bancos[B].Y, Bancos[B].Z)))
		{
			V.Banco = B;
			Sienta(V, Bancos[B], (FMath::RandBool() ? 42.f : -42.f) + FMath::FRandRange(-8.f, 8.f), FMath::RandRange(0, Cuerpos.Num() - 1), FMath::RandRange(0, 1));
			return;
		}
	}
	for (int32 Intento = 0; Intento < 24; ++Intento)
	{
		const int32 A = Cerca[FMath::RandRange(0, Cerca.Num() - 1)];
		const FPunto& Q = Puntos[A];
		if (Q.Vida < FMath::FRand() * 2.2f || Inicio[A + 1] == Inicio[A] || !Sirve(FVector(Q.P)))
		{
			continue;
		}
		const int32 B = Vecindad[FMath::RandRange(Inicio[A], Inicio[A + 1] - 1)];
		if (B < 0 || Vecinos.ContainsByPredicate([&](const FLatinaSurVecino& O) { return O.Hace != ELatinaSurHace::Nada && FVector::DistSquared(O.Sitio, FVector(Q.P)) < FMath::Square(160.); }))
		{
			continue;
		}
		V.Desde = A;
		V.Hacia = B;
		V.Avance = 0;
		V.bCruza = false;
		V.Rumbo = (FVector(Puntos[B].P) - FVector(Q.P)).Rotation().Yaw;
		// En pareja, parados y de charla, si la acera es ancha
		FLatinaSurVecino* Otro = Suerte > .86f && Q.Hueco > 130 ? Vecinos.FindByPredicate([&](const FLatinaSurVecino& O) { return &O != &V && O.Hace == ELatinaSurHace::Nada; }) : nullptr;
		const bool bCorre = !Otro && Q.Hueco > 90 && Q.Vida < .4f && FMath::FRand() < .09f;
		V.Hace = Otro ? ELatinaSurHace::Charla : bCorre ? ELatinaSurHace::Corre : ELatinaSurHace::Anda;
		V.Ritmo = bCorre ? FMath::FRandRange(260.f, 340.f) : FMath::FRandRange(105.f, 158.f);
		V.Lado = FMath::Clamp(FMath::FRandRange(-10.f, 75.f), -Q.Hueco + 28, FMath::Max(Q.Hueco - 28, 0.f));
		V.Velocidad = Otro ? 0 : V.Ritmo;
		V.Espera = V.Parado = V.MiraSuelo = 0;
		Viste(V, FMath::RandRange(0, Cuerpos.Num() - 1), FMath::RandRange(0, 1));
		V.Sitio = Otro ? FVector(Q.P) : EnCamino(V, 0);
		V.Sitio.Z = V.Suelo = AlturaSuelo(V.Sitio, Q.P.Z);
		V.Meta = EnCamino(V, 70);
		TArray<FLatinaSurVecino*, TInlineAllocator<2>> Los = {&V};
		if (Otro)
		{
			Otro->Hace = ELatinaSurHace::Charla;
			Viste(*Otro, (V.Quien + FMath::RandRange(1, Cuerpos.Num() - 1)) % Cuerpos.Num(), FMath::RandRange(0, 1));
			Otro->Desde = A;
			Otro->Hacia = B;
			Otro->Velocidad = Otro->Lado = Otro->Espera = Otro->Parado = Otro->MiraSuelo = 0;
			Otro->bCruza = false;
			const FVector Aparte = FRotator(0, V.Rumbo, 0).Vector() * FMath::FRandRange(42.f, 52.f);
			Otro->Sitio = V.Sitio + Aparte;
			V.Sitio -= Aparte;
			Otro->Rumbo = V.Rumbo + 180 + FMath::FRandRange(-14.f, 14.f);
			Otro->Suelo = V.Suelo;
			Los.Add(Otro);
		}
		for (FLatinaSurVecino* L : Los)
		{
			L->Cuerpo->SetVisibility(true);
			L->Cuerpo->SetComponentTickEnabled(true);
			L->Quieto->SetVisibility(false);
			L->Bulto->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
			Mueve(*L, 0);
		}
		return;
	}
}

/** Punto del camino que queda a cierta distancia, ya corrido hacia el lado por el que anda cada uno. */
FVector ALatinaSurGente::EnCamino(const FLatinaSurVecino& V, float Avance) const
{
	const FPunto& A = Puntos[V.Desde];
	const FPunto& B = Puntos[V.Hacia];
	const FVector D = FVector(B.P) - FVector(A.P);
	const float Largo = FMath::Max(float(D.Size2D()), 1.f), T = FMath::Clamp(Avance / Largo, 0.f, 1.f);
	const FVector U = D.GetSafeNormal2D();
	const float Hueco = V.bCruza ? 150 : FMath::Lerp(A.Hueco, B.Hueco, T) - 26;
	return FVector(A.P) + D * T + FVector(-U.Y, U.X, 0) * FMath::Clamp(V.Lado, -FMath::Max(Hueco, 0.f), FMath::Max(Hueco, 0.f));
}

/** Por dónde seguir al llegar a un punto: mejor recto, y nunca atrás salvo que no haya salida. */
int32 ALatinaSurGente::Sigue(FLatinaSurVecino& V) const
{
	const int32 A = V.Desde, B = V.Hacia;
	const FVector Llega = (FVector(Puntos[B].P) - FVector(Puntos[A].P)).GetSafeNormal2D();
	float Suma = 0;
	int32 Elige = A;
	bool bPaso = false;
	for (int32 k = Inicio[B]; k < Inicio[B + 1]; ++k)
	{
		const bool bEste = Vecindad[k] < 0;
		const int32 C = bEste ? -1 - Vecindad[k] : Vecindad[k];
		if (C == A || (bEste && V.bCruza))
		{
			continue;
		}
		const float Recto = FVector::DotProduct(Llega, (FVector(Puntos[C].P) - FVector(Puntos[B].P)).GetSafeNormal2D());
		const float Peso = FMath::Exp(2.4f * Recto) * (.35f + Puntos[C].Vida) * (bEste ? 5.f : 1.f);
		Suma += Peso;
		if (FMath::FRand() * Suma < Peso)
		{
			Elige = C;
			bPaso = bEste;
		}
	}
	V.bCruza = bPaso;
	return Elige;
}

void ALatinaSurGente::Mueve(FLatinaSurVecino& V, float Delta)
{
	if (V.Hace == ELatinaSurHace::Caido)
	{
		return;
	}
	if (V.Hace == ELatinaSurHace::Huye)
	{
		Escapa(V, Delta);
	}
	const bool bAnda = V.Hace == ELatinaSurHace::Anda || V.Hace == ELatinaSurHace::Corre || V.Hace == ELatinaSurHace::Espera;
	float Quiere = V.Hace == ELatinaSurHace::Anda || V.Hace == ELatinaSurHace::Corre ? V.Ritmo : 0;
	if (V.Hace == ELatinaSurHace::Espera && (V.Espera -= Delta) <= 0)
	{
		// Con el muñeco en rojo se espera; alguno se cansa y pasa, como en todas partes
		const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
		if (V.bCruza && Red && V.Espera > -40 && !Red->PasaPeaton(V.Sitio, FVector(Puntos[V.Hacia].P) - FVector(Puntos[V.Desde].P)))
		{
			V.Velocidad = 0;
		}
		else
		{
			V.Hace = V.Ritmo > 200 ? ELatinaSurHace::Corre : ELatinaSurHace::Anda;
		}
	}
	if (bAnda)
	{
		// La meta va siempre unos pasos por delante
		const float Delante = 60 + V.Ritmo * .28f;
		for (int32 k = 0; k < 12 && FVector::Dist2D(V.Meta, V.Sitio) < Delante; ++k)
		{
			const float Largo = FVector::Dist2D(FVector(Puntos[V.Desde].P), FVector(Puntos[V.Hacia].P));
			V.Avance += 25;
			if (V.Avance >= Largo)
			{
				const int32 Va = Sigue(V);
				V.Desde = V.Hacia;
				V.Hacia = Va;
				V.Avance = FMath::Max(0.f, V.Avance - Largo);
				if (V.bCruza)
				{
					// En el bordillo mira antes de cruzar
					V.Hace = ELatinaSurHace::Espera;
					V.Espera = FMath::FRandRange(.6f, 3.2f);
					break;
				}
			}
			V.Meta = EnCamino(V, V.Avance);
		}
		FVector Va = (V.Meta - V.Sitio).GetSafeNormal2D();
		// Se aparta a su derecha de quien viene de frente, y frena si lo tiene encima
		auto Esquiva = [&](const FVector& Otro, float Cerca2)
		{
			const FVector D = Otro - V.Sitio;
			const double L = D.Size2D();
			if (L < Cerca2 && FMath::Abs(D.Z) < 200 && L > 1 && FVector::DotProduct(D / L, Va) > .45)
			{
				Va = (Va + FVector(-Va.Y, Va.X, 0) * float(1.1 * (1 - L / Cerca2))).GetSafeNormal2D();
				Quiere *= L < 62 ? .15f : L < 95 ? .7f : 1.f;
			}
		};
		for (const FLatinaSurVecino& O : Vecinos)
		{
			if (&O != &V && O.Hace != ELatinaSurHace::Nada)
			{
				Esquiva(O.Sitio, 150);
			}
		}
		if (const APawn* Jugador = UGameplayStatics::GetPlayerPawn(this, 0))
		{
			Esquiva(Jugador->GetActorLocation() - FVector(0, 0, 90), 190);
		}
		V.Velocidad = FMath::FInterpTo(V.Velocidad, Quiere, Delta, 5.f);
		if (V.Velocidad > 8)
		{
			const float Hacia = Va.Rotation().Yaw;
			V.Rumbo = FRotator::NormalizeAxis(V.Rumbo + FMath::Clamp(FMath::FindDeltaAngleDegrees(V.Rumbo, Hacia) * FMath::Min(1.f, Delta * 6), -300 * Delta, 300 * Delta));
			V.Sitio += FMath::Lerp(FRotator(0, V.Rumbo, 0).Vector(), Va, .5f).GetSafeNormal2D() * V.Velocidad * Delta;
		}
		V.Parado = V.Hace != ELatinaSurHace::Espera && V.Velocidad < 25 ? V.Parado + Delta : 0;
		if (V.Parado > 5)
		{
			// Trabado: media vuelta
			++Trabados;
			V.Parado = 0;
			Swap(V.Desde, V.Hacia);
			V.bCruza = Cruce(V.Desde, V.Hacia);
			V.Avance = 0;
			V.Meta = EnCamino(V, 40);
		}
	}
	// Nadie se queda encima del jugador: si lo tiene pegado, da un paso atrás
	if (const APawn* Jugador = UGameplayStatics::GetPlayerPawn(this, 0))
	{
		const FVector Sale = V.Sitio - (Jugador->GetActorLocation() - FVector(0, 0, 90));
		if (Sale.Size2D() < 52 && FMath::Abs(Sale.Z) < 150)
		{
			V.Sitio += (Sale.Size2D() > 2 ? Sale.GetSafeNormal2D() : Jugador->GetActorRightVector()) * FMath::Min(240 * Delta, 52 - Sale.Size2D());
		}
	}
	V.MiraSuelo -= Delta;
	if (V.MiraSuelo <= 0)
	{
		V.Suelo = AlturaSuelo(V.Sitio, V.Sitio.Z);
		V.MiraSuelo = V.Velocidad > 8 ? .09f : .6f;
	}
	V.Sitio.Z = Delta > 0 ? FMath::FInterpTo(float(V.Sitio.Z), V.Suelo, Delta, 14.f) : V.Suelo;
	V.Bulto->SetWorldLocation(V.Sitio + FVector(0, 0, V.Bulto->GetScaledCapsuleHalfHeight()));
	V.Cuerpo->SetWorldLocationAndRotation(V.Sitio, FRotator(0, V.Rumbo - 90, 0));
	if (UAnimSingleNodeInstance* A = V.Cuerpo->GetSingleNodeInstance())
	{
		// El paso de la animación es de 3 m/s: a ritmo de calle, zancada más corta y cadencia más baja
		const float Cadencia = V.Velocidad > 200 ? .92f : FMath::Lerp(1.f, .70f, FMath::Min(1.f, V.Velocidad / 60));
		A->SetPlayRate(Cadencia * FMath::Sqrt(175 / V.Alto));
		A->SetBlendSpacePosition(FVector(0, V.Velocidad / Cadencia, 0));
	}
}

/** Los componentes de un vecino, apagados. */
void ALatinaSurGente::Crea(FLatinaSurVecino& V)
{
	V.Bulto = NewObject<UCapsuleComponent>(this);
	V.Bulto->SetupAttachment(RootComponent);
	V.Bulto->SetUsingAbsoluteLocation(true);
	V.Bulto->InitCapsuleSize(24, 85);
	V.Bulto->SetCollisionObjectType(ECC_Pawn);
	V.Bulto->SetCollisionResponseToAllChannels(ECR_Ignore);
	V.Bulto->SetCollisionResponseToChannel(ECC_Pawn, ECR_Block);
	V.Bulto->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	V.Bulto->SetCanEverAffectNavigation(false);
	V.Bulto->RegisterComponent();
	V.Cuerpo = NewObject<USkeletalMeshComponent>(this);
	V.Quieto = NewObject<UPoseableMeshComponent>(this);
	for (USkinnedMeshComponent* C : {static_cast<USkinnedMeshComponent*>(V.Cuerpo), static_cast<USkinnedMeshComponent*>(V.Quieto)})
	{
		C->SetupAttachment(RootComponent);
		C->SetUsingAbsoluteLocation(true);
		C->SetUsingAbsoluteRotation(true);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetVisibility(false);
		C->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		C->bEnableUpdateRateOptimizations = true;
		C->SetVisibleInRayTracing(false);
		C->RegisterComponent();
	}
	V.Cuerpo->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	V.Cuerpo->SetComponentTickEnabled(false);
}

/** Quien tiene sitio propio aparece al acercarse el jugador y se quita al alejarse. */
void ALatinaSurGente::MiraFijos(const FVector& Ojo)
{
	Fijos.SetNum(Puestos.Num());
	for (int32 k = 0; k < Puestos.Num(); ++k)
	{
		const FFijo& P = Puestos[k];
		FLatinaSurVecino& V = Fijos[k];
		const double L = FVector::Dist2D(FVector(P.Sitio.X, P.Sitio.Y, 0), Ojo);
		if (V.Hace != ELatinaSurHace::Nada)
		{
			if (L > 9000)
			{
				Quita(V);
			}
			continue;
		}
		if (L > 7000)
		{
			continue;
		}
		if (!V.Cuerpo)
		{
			Crea(V);
		}
		const int32 Quien = (P.Quien >= 0 ? P.Quien : k * 5 + k / Cuerpos.Num() * 3 + 3) % Cuerpos.Num();     // el 5 no divide a los 14 cuerpos: salen todos
		if (P.bSentado)
		{
			Sienta(V, P.Sitio, 0, Quien, P.Ropa);
			continue;
		}
		V.Hace = ELatinaSurHace::Charla;
		Viste(V, Quien, P.Ropa);
		V.Sitio = FVector(P.Sitio.X, P.Sitio.Y, P.Sitio.Z);
		V.Rumbo = P.Sitio.W;
		V.Velocidad = 0;
		V.Suelo = AlturaSuelo(V.Sitio, V.Sitio.Z);
		V.MiraSuelo = 1e9;
		V.Cuerpo->SetVisibility(true);
		V.Cuerpo->SetComponentTickEnabled(true);
		V.Bulto->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
		Mueve(V, 0);
	}
}

void ALatinaSurGente::Tick(float Delta)
{
	Super::Tick(Delta);
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Camara || !UGameplayStatics::GetPlayerPawn(this, 0))
	{
		return;
	}
	const FVector Ojo = Camara->GetCameraLocation(), Mira = Camara->GetCameraRotation().Vector();
	const bool bSalto = FVector::DistSquared2D(Ojo, UltimoOjo) > FMath::Square(9000.);
	if (FVector::DistSquared2D(Ojo, UltimoOjo) > FMath::Square(1500.))
	{
		MiraCerca(Ojo);
	}
	if ((MiraFijosEn -= Delta) <= 0)
	{
		MiraFijosEn = .5f;
		MiraFijos(Ojo);
	}
	while (Vecinos.Num() < Quiero)
	{
		FLatinaSurVecino& V = Vecinos.AddDefaulted_GetRef();
		Crea(V);
	}
	if (Cerca.IsEmpty())
	{
		return;
	}
	MiraCoches();
	const bool bLlena = !bEmpezado || bSalto;
	int32 Hay = EnEscena(), Nuevos = 0;
	for (int32 k = 0; k < Vecinos.Num(); ++k)
	{
		FLatinaSurVecino& V = Vecinos[k];
		if (V.Hace != ELatinaSurHace::Nada)
		{
			const double L = FVector::Dist2D(V.Sitio, Ojo);
			if (L > Fuera || (L > 7000 && Hay > Quiero && FVector::DotProduct((V.Sitio - Ojo).GetSafeNormal(), Mira) < .3))
			{
				Quita(V);
				--Hay;
			}
			else if (V.Hace != ELatinaSurHace::Sentado && V.Hace != ELatinaSurHace::Caido)
			{
				Mueve(V, FMath::Min(Delta, .1f));
				if (V.Cuerpo->CastShadow ? L > 5000 : L < 4400)
				{
					V.Cuerpo->SetCastShadow(!V.Cuerpo->CastShadow);
				}
			}
		}
		if (V.Hace == ELatinaSurHace::Nada && Hay < Quiero && (bLlena || Nuevos < 2))
		{
			Coloca(V, bLlena, Ojo, Mira);
			++Nuevos;
			Hay = EnEscena();
		}
	}
	bEmpezado = true;
}

ALatinaSurGente* ALatinaSurGente::Del(const UWorld* Mundo)
{
	static TWeakObjectPtr<ALatinaSurGente> Unica;
	if (!Unica.IsValid() || Unica->GetWorld() != Mundo)
	{
		Unica = nullptr;
		for (TActorIterator<ALatinaSurGente> It(Mundo); It; ++It)
		{
			Unica = *It;
		}
	}
	return Unica.Get();
}

void ALatinaSurGente::EnLaCalzada(TFunctionRef<void(const FVector&, const FVector&)> Para) const
{
	for (const FLatinaSurVecino& V : Vecinos)
	{
		if ((V.bCruza && (V.Hace == ELatinaSurHace::Anda || V.Hace == ELatinaSurHace::Corre)) || V.Hace == ELatinaSurHace::Huye || V.Hace == ELatinaSurHace::Caido)
		{
			Para(V.Sitio, FRotator(0, V.Rumbo, 0).Vector() * V.Velocidad);
		}
	}
}

int32 ALatinaSurGente::Testigos(const FVector& Donde, float Radio) const
{
	int32 N = 0;
	for (const TArray<FLatinaSurVecino>* L : {&Vecinos, &Fijos})
	{
		for (const FLatinaSurVecino& V : *L)
		{
			N += V.Hace != ELatinaSurHace::Nada && V.Hace != ELatinaSurHace::Caido && FVector::DistSquared(V.Sitio, Donde) < FMath::Square(double(Radio));
		}
	}
	return N;
}

int32 ALatinaSurGente::Asusta(const FVector& Donde, float Radio)
{
	int32 N = 0;
	for (FLatinaSurVecino& V : Vecinos)
	{
		if (V.Hace == ELatinaSurHace::Nada || V.Hace == ELatinaSurHace::Caido || FVector::DistSquared(V.Sitio, Donde) > FMath::Square(double(Radio)))
		{
			continue;
		}
		++N;
		if (V.Hace == ELatinaSurHace::Sentado)
		{
			// Se levanta de golpe y sale corriendo
			const FVector Pie = FVector(V.Sitio) + FRotator(0, V.Rumbo, 0).Vector() * 10;
			const int32 Quien = V.Quien;
			V.Hace = ELatinaSurHace::Huye;
			V.Banco = INDEX_NONE;
			V.Quieto->SetVisibility(false);
			Viste(V, Quien, 0);
			V.Cuerpo->SetVisibility(true);
			V.Cuerpo->SetComponentTickEnabled(true);
			V.Sitio = Pie;
			V.Suelo = AlturaSuelo(Pie, Pie.Z);
		}
		V.Hace = ELatinaSurHace::Huye;
		V.Miedo = Donde;
		V.Susto = FMath::FRandRange(7.f, 13.f);
	}
	return N;
}

/** Corre lejos del susto; al rato se le pasa y vuelve a la acera más cercana. */
void ALatinaSurGente::Escapa(FLatinaSurVecino& V, float Delta)
{
	FVector Va = (V.Sitio - V.Miedo).GetSafeNormal2D();
	Va = Va.IsNearlyZero() ? FRotator(0, V.Rumbo, 0).Vector() : Va;
	// Si hay algo delante, se desvía hacia el lado libre
	const FVector Pecho = V.Sitio + FVector(0, 0, 90);
	const FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurHuye), false, this);
	const FCollisionObjectQueryParams Que(ECC_TO_BITFIELD(ECC_WorldStatic) | ECC_TO_BITFIELD(ECC_Vehicle));
	for (const float Gira : {0.f, 40.f, -40.f, 80.f, -80.f, 125.f, -125.f, 180.f})
	{
		const FVector D = Va.RotateAngleAxis(Gira, FVector::UpVector);
		FHitResult Toca;
		if (!GetWorld()->SweepSingleByObjectType(Toca, Pecho, Pecho + D * 170, FQuat::Identity, Que, FCollisionShape::MakeSphere(24), Sin))
		{
			Va = D;
			break;
		}
	}
	V.Velocidad = FMath::FInterpTo(V.Velocidad, 420 + V.Quien * 9, Delta, 4.f);
	V.Rumbo = FRotator::NormalizeAxis(V.Rumbo + FMath::Clamp(FMath::FindDeltaAngleDegrees(V.Rumbo, float(Va.Rotation().Yaw)), -480 * Delta, 480 * Delta));
	V.Sitio += FRotator(0, V.Rumbo, 0).Vector() * V.Velocidad * Delta;
	if ((V.Susto -= Delta) <= 0)
	{
		int32 Mejor = INDEX_NONE;
		double Minimo = FMath::Square(6000.);
		for (int32 i : Cerca)
		{
			const double D = FVector::DistSquared(FVector(Puntos[i].P), V.Sitio);
			if (D < Minimo && Inicio[i + 1] > Inicio[i] && Vecindad[Inicio[i]] >= 0)
			{
				Minimo = D;
				Mejor = i;
			}
		}
		if (Mejor == INDEX_NONE)
		{
			Quita(V);
			return;
		}
		V.Desde = Mejor;
		V.Hacia = Vecindad[Inicio[Mejor]];
		V.Avance = 0;
		V.bCruza = false;
		V.Ritmo = FMath::FRandRange(125.f, 165.f);
		V.Meta = FVector(Puntos[Mejor].P);
		V.Hace = ELatinaSurHace::Anda;
	}
}

void ALatinaSurGente::Cae(FLatinaSurVecino& V, const FVector& Empuje)
{
	V.Hace = ELatinaSurHace::Caido;
	V.Velocidad = 0;
	V.Bulto->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	V.Quieto->SetVisibility(false);
	V.Cuerpo->SetVisibility(true);
	V.Cuerpo->SetComponentTickEnabled(true);
	V.Sitio += Empuje.GetSafeNormal2D() * FMath::Min(Empuje.Size2D() * .25, 260.);
	V.Sitio.Z = AlturaSuelo(V.Sitio, V.Sitio.Z);
	V.Cuerpo->SetWorldLocationAndRotation(V.Sitio, FRotator(0, V.Rumbo - 90, 0));
	if (Caidas.Num())
	{
		// De qué lado le llega decide cómo cae
		const float A = FMath::FindDeltaAngleDegrees(V.Rumbo, float((-Empuje).Rotation().Yaw));
		const int32 Cual = FMath::Abs(A) < 50 ? FMath::RandRange(0, 1) : FMath::Abs(A) > 130 ? 2 : A < 0 ? 3 : 4;
		V.Cuerpo->PlayAnimation(Caidas[FMath::Min(Cual, Caidas.Num() - 1)], false);
	}
}

bool ALatinaSurGente::Hiere(const UPrimitiveComponent* Bulto, float Cuanto, const FVector& Empuje)
{
	for (TArray<FLatinaSurVecino>* L : {&Vecinos, &Fijos})
	{
		for (FLatinaSurVecino& V : *L)
		{
			if (V.Bulto != Bulto || V.Hace == ELatinaSurHace::Nada || V.Hace == ELatinaSurHace::Caido)
			{
				continue;
			}
			if (ALatinaSurPolicia::EnColegio(V.Sitio))
			{
				return false;                       // el colegio es zona sin violencia
			}
			V.Vida -= Cuanto;
			if (V.Hace == ELatinaSurHace::Sentado)
			{
				const int32 Quien = V.Quien;
				V.Hace = ELatinaSurHace::Huye;
				Viste(V, Quien, 0);
				V.Vida = 100 - Cuanto;
				V.Quieto->SetVisibility(false);
				V.Cuerpo->SetVisibility(true);
				V.Cuerpo->SetComponentTickEnabled(true);
			}
			if (V.Vida <= 0)
			{
				Cae(V, Empuje);
			}
			else if (L == &Vecinos)
			{
				V.Hace = ELatinaSurHace::Huye;
				V.Miedo = V.Sitio - Empuje.GetSafeNormal2D() * 200;
				V.Susto = 12;
			}
			return true;
		}
	}
	return false;
}

const UPrimitiveComponent* ALatinaSurGente::AlAlcance(const FVector& Donde, const FVector& Hacia, float Largo) const
{
	const UPrimitiveComponent* Mejor = nullptr;
	double Minimo = Largo;
	for (const TArray<FLatinaSurVecino>* L : {&Vecinos, &Fijos})
	{
		for (const FLatinaSurVecino& V : *L)
		{
			const FVector D = V.Sitio - Donde;
			const double R = D.Size2D();
			if (V.Hace != ELatinaSurHace::Nada && V.Hace != ELatinaSurHace::Caido && R < Minimo && FMath::Abs(D.Z) < 150 && FVector::DotProduct(D.GetSafeNormal2D(), Hacia) > .55)
			{
				Minimo = R;
				Mejor = V.Bulto;
			}
		}
	}
	return Mejor;
}

void ALatinaSurGente::Echa(const FVector& Donde, float Hacia)
{
	FLatinaSurVecino* V = Vecinos.FindByPredicate([](const FLatinaSurVecino& O) { return O.Hace == ELatinaSurHace::Nada; });
	if (!V)
	{
		V = &Vecinos.AddDefaulted_GetRef();
		Crea(*V);
	}
	V->Hace = ELatinaSurHace::Huye;
	Viste(*V, FMath::RandRange(0, Cuerpos.Num() - 1), FMath::RandRange(0, 1));
	V->Sitio = Donde;
	V->Sitio.Z = V->Suelo = AlturaSuelo(Donde, Donde.Z);
	V->Rumbo = Hacia;
	V->Velocidad = 120;
	V->MiraSuelo = 0;
	V->Miedo = Donde - FRotator(0, Hacia, 0).Vector() * 300;
	V->Susto = FMath::FRandRange(6.f, 10.f);
	V->Cuerpo->SetVisibility(true);
	V->Cuerpo->SetComponentTickEnabled(true);
	V->Quieto->SetVisibility(false);
	V->Bulto->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
}

/** Atropellos: quien se cruza con un coche suelto. Los del tráfico frenan solos. */
void ALatinaSurGente::MiraCoches()
{
	for (TActorIterator<ALatinaSurCoche> It(GetWorld()); It; ++It)
	{
		const ALatinaSurCoche* C = *It;
		const FVector Va = C->GetVelocity();
		const double Deprisa = Va.Size2D();
		if (!C->EstaSuelto() || Deprisa < 140)
		{
			continue;
		}
		const FTransform T = C->GetActorTransform();
		for (FLatinaSurVecino& V : Vecinos)
		{
			if (V.Hace == ELatinaSurHace::Nada || V.Hace == ELatinaSurHace::Caido)
			{
				continue;
			}
			const FVector P = T.InverseTransformPositionNoScale(V.Sitio + FVector(0, 0, 60));
			if (FMath::Abs(P.X) < C->Ficha().Largo / 2 + 22 && FMath::Abs(P.Y) < C->Ficha().Ancho / 2 + 20 && FMath::Abs(P.Z) < 160)
			{
				const FVector Donde = V.Sitio;
				Hiere(V.Bulto, float(Deprisa) * .16f, Va);
				if (C->Conductor())
				{
					ALatinaSurPolicia::Avisa(GetWorld(), ELatinaSurFalta::Atropello, Donde);
				}
			}
			else if (P.X > 0 && P.X < Deprisa * 1.1 + 200 && FMath::Abs(P.Y) < C->Ficha().Ancho / 2 + 60 && FMath::Abs(P.Z) < 200 && Deprisa > 500 && V.Hace != ELatinaSurHace::Huye && V.Hace != ELatinaSurHace::Sentado)
			{
				// Lo ve venir y se aparta de un salto
				V.Hace = ELatinaSurHace::Huye;
				V.Miedo = V.Sitio - T.GetUnitAxis(EAxis::Y) * (P.Y > 0 ? 300 : -300);
				V.Susto = 2.5f;
			}
		}
	}
}
