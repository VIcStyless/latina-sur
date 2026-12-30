#include "Juego/LatinaSurPolicia.h"

#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "Juego/LatinaSurAgente.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurRed.h"
#include "Juego/LatinaSurTrafico.h"
#include "Kismet/GameplayStatics.h"

namespace
{
	const float Umbral[] = {0, 20, 60, 130, 230, 380};
	const int32 Coches[] = {0, 1, 2, 3, 4, 5};
}

ALatinaSurPolicia::ALatinaSurPolicia()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Raiz"));
}

ALatinaSurPolicia* ALatinaSurPolicia::Del(const UWorld* Mundo)
{
	static TWeakObjectPtr<ALatinaSurPolicia> Unica;
	if (!Unica.IsValid() || Unica->GetWorld() != Mundo)
	{
		Unica = nullptr;
		for (TActorIterator<ALatinaSurPolicia> It(Mundo); It; ++It)
		{
			Unica = *It;
		}
	}
	return Unica.Get();
}

bool ALatinaSurPolicia::EnColegio(const FVector& P)
{
	// La parcela y su acera, con el lado largo girado como la calle
	const FVector2D D = (FVector2D(P) - FVector2D(-74700, 95300)).GetRotated(-37.f);
	return FMath::Abs(D.X) < 7600 && FMath::Abs(D.Y) < 8200;
}

int32 ALatinaSurPolicia::Nivel() const
{
	int32 N = 0;
	while (N < 5 && Calor >= Umbral[N + 1])
	{
		++N;
	}
	return N;
}

void ALatinaSurPolicia::PonNivel(int32 Cual)
{
	Calor = Umbral[FMath::Clamp(Cual, 0, 5)];
	bGrave = Cual > 0;
	SinVer = 0;
	if (const APawn* J = UGameplayStatics::GetPlayerPawn(this, 0))
	{
		Ultimo = J->GetActorLocation();
	}
}

void ALatinaSurPolicia::Olvida()
{
	Calor = 0;
	Preso = 0;
	SinVer = 99;
	bGrave = false;
}

float ALatinaSurPolicia::Escape() const
{
	return FMath::Clamp(1 - SinVer / (12 + 6 * Nivel()), 0.f, 1.f);
}

void ALatinaSurPolicia::Avisa(UWorld* Mundo, ELatinaSurFalta Que, const FVector& Donde)
{
	ALatinaSurPolicia* P = Del(Mundo);
	if (!P || EnColegio(Donde))
	{
		return;
	}
	const double Ahora = Mundo->GetTimeSeconds();
	double& Antes = P->Ultima[int32(Que)];
	if (Ahora - Antes < .7)
	{
		return;
	}
	// Si nadie lo ve, nadie llama
	bool bVe = false;
	for (const ALatinaSurAgente* A : P->Agentes)
	{
		bVe |= IsValid(A) && FVector::DistSquared(A->GetActorLocation(), Donde) < FMath::Square(5000.);
	}
	for (const FLatinaSurPatrulla& C : P->Patrullas)
	{
		bVe |= IsValid(C.Coche) && FVector::DistSquared(C.Coche->GetActorLocation(), Donde) < FMath::Square(6000.);
	}
	const ALatinaSurGente* Gente = ALatinaSurGente::Del(Mundo);
	if (!bVe && (!Gente || Gente->Testigos(Donde, Que == ELatinaSurFalta::Disparo ? 9000 : 3800) == 0))
	{
		return;
	}
	Antes = Ahora;
	static const float Pesa[] = {5, 22, 12, 9, 30, 40, 70};
	// Los roces de coche, por sí solos, no pasan del primer nivel: por conducir mal te multan, no te disparan
	P->Calor = Que == ELatinaSurFalta::Choque ? FMath::Max(P->Calor, FMath::Min(P->Calor + Pesa[int32(Que)], Umbral[2] - 1)) : FMath::Min(P->Calor + Pesa[int32(Que)], 420.f);
	P->bGrave |= Que != ELatinaSurFalta::Choque;
	P->Ultimo = Donde;
	if (P->Nivel() > 0)
	{
		P->SinVer = FMath::Min(P->SinVer, 1.f);
	}
}

bool ALatinaSurPolicia::Ve(const AActor* Desde, const FVector& Ojos, const APawn* Presa, float Max) const
{
	const FVector P = Presa->GetActorLocation() + FVector(0, 0, 40);
	if (FVector::DistSquared(P, Ojos) > FMath::Square(double(Max)))
	{
		return false;
	}
	FHitResult Toca;
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurVe), false, Desde);
	Sin.AddIgnoredActor(Presa);
	return !GetWorld()->LineTraceSingleByObjectType(Toca, Ojos, P, FCollisionObjectQueryParams(ECC_WorldStatic), Sin);
}

/** Una patrulla más, desde una calle que no se ve. */
void ALatinaSurPolicia::Manda(const FVector& Presa)
{
	const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	TArray<int32> Cerca;
	if (!Red || !Camara || !Red->Hay())
	{
		return;
	}
	Red->Alrededor(Presa, 17000, Cerca);
	for (int32 Intento = 0; Intento < 40 && Cerca.Num(); ++Intento)
	{
		const int32 L = Cerca[FMath::RandRange(0, Cerca.Num() - 1)];
		const FLatinaSurCarril& C = Red->Carriles[L];
		if (C.EsEnlace() || C.EsServicio() || C.Largo < 1200)
		{
			continue;
		}
		FVector F;
		const FVector P = Red->En(L, C.Largo / 2, &F), D = P - Camara->GetCameraLocation();
		if (D.Size2D() < 7500 || (FVector::DotProduct(D.GetSafeNormal(), Camara->GetCameraRotation().Vector()) > .5 && D.Size2D() < 12000) || EnColegio(P))
		{
			continue;
		}
		Pon(P, F.Rotation().Yaw, 1);
		return;
	}
}

bool ALatinaSurPolicia::Pon(const FVector& Sitio, float Giro, float Velocidad)
{
	FLatinaSurPatrulla N;
	N.Coche = ALatinaSurCoche::Crea(GetWorld(), ALatinaSurCoche::Cual(TEXT("patrulla")), Sitio, Giro, true);
	if (!N.Coche)
	{
		return false;
	}
	N.Coche->bSirena = true;
	N.Coche->bFrenoMano = Velocidad <= 0;
	if (Velocidad > 0)
	{
		N.Coche->Impulsa(FRotator(0, Giro, 0).Vector() * Velocidad);
		Patrullas.Add(N);
	}
	if (ALatinaSurTrafico* T = ALatinaSurTrafico::Del(GetWorld()))
	{
		T->Cuida(N.Coche);
	}
	return true;
}

bool ALatinaSurPolicia::PorDetras(const APawn* Presa, double Cuanto, FVector& Sitio, FVector2D& Hacia) const
{
	const ALatinaSurCoche* Suyo = Cast<ALatinaSurCoche>(Presa);
	FVector Antes = Suyo ? Suyo->Suelo() : FVector::ZeroVector;
	for (int32 k = Suyo ? Rastro.Num() - 1 : -1; k >= 0; --k)
	{
		const double L = FVector::Dist2D(Antes, Rastro[k]);
		if (L > 1 && Cuanto <= L)
		{
			Sitio = FMath::Lerp(Antes, Rastro[k], Cuanto / L);
			Hacia = FVector2D(Antes - Rastro[k]).GetSafeNormal();
			return true;
		}
		Cuanto -= L;
		Antes = Rastro[k];
	}
	return false;
}

bool ALatinaSurPolicia::PonDetras(double Cuanto, double Derecha, float Velocidad)
{
	const APawn* Presa = UGameplayStatics::GetPlayerPawn(this, 0);
	if (!Presa)
	{
		return false;
	}
	const ALatinaSurCoche* C = Cast<ALatinaSurCoche>(Presa);
	FVector2D Hacia(Presa->GetActorForwardVector());
	FVector Sitio = (C ? C->Suelo() : Presa->GetActorLocation() - FVector(0, 0, 90)) - FVector(Hacia, 0) * Cuanto;
	PorDetras(Presa, Cuanto, Sitio, Hacia);
	return Pon(Sitio + FVector(-Hacia.Y, Hacia.X, 0) * Derecha + FVector(0, 0, 14), FMath::RadiansToDegrees(float(FMath::Atan2(Hacia.Y, Hacia.X))), Velocidad);
}

void ALatinaSurPolicia::Conduce(FLatinaSurPatrulla& P, const APawn* Presa, float Delta)
{
	ALatinaSurCoche* C = P.Coche;
	const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	const FVector Aqui = C->Suelo(), Frente = C->GetActorForwardVector();
	const bool bBusca = Nivel() > 0;
	const FVector Meta = !bBusca ? Aqui + (Aqui - Presa->GetActorLocation()).GetSafeNormal2D() * 14000 : TeVen() ? Presa->GetActorLocation() : Ultimo;
	const double Dista = FVector::Dist2D(Aqui, Meta);
	const ALatinaSurCoche* Suyo = Cast<ALatinaSurCoche>(Presa);
	const float Marcha = C->Marcha();
	if ((P.Piensa -= Delta) <= 0)
	{
		P.Piensa = FMath::FRandRange(.8f, 1.3f);
		P.bVe = bBusca && Ve(C, C->GetActorLocation() + FVector(0, 0, 70), Presa, 9000);
		TArray<int32> Carriles;
		if (Red && Red->Camino(Aqui, &Frente, Meta, Carriles))
		{
			Red->Traza(Carriles, Aqui, Meta, P.Camino);
			P.Va = 1;
		}
	}
	// A quien va a pie se le para cerca y se baja la pareja; a quien va en coche se le sigue
	const bool bAPie = !Suyo;
	// Si no hay calle que llegue hasta él (una plaza, un parque), se bajan donde se queda el coche
	P.Quieta = FMath::Abs(Marcha) < 140 ? P.Quieta + Delta : 0;
	if (bBusca && P.Dentro > 0 && (Dista < 1700 || (bAPie && Dista < 7500 && P.Quieta > 2.2f)) && FMath::Abs(Marcha) < 260 && (bAPie || FMath::Abs(Suyo->Marcha()) < 160))
	{
		C->Acelera = 0;
		C->bFrenoMano = true;
		for (; P.Dentro > 0; --P.Dentro)
		{
			const FVector S = Aqui + C->GetActorRightVector() * (P.Dentro == 2 ? -150 : 150) + Frente * 20;
			if (ALatinaSurAgente* A = ALatinaSurAgente::Crea(GetWorld(), S, C->GetActorRotation().Yaw, 0))
			{
				Agentes.Add(A);
			}
		}
		return;
	}
	if (P.Dentro <= 0)
	{
		C->Acelera = 0;
		C->bFrenoMano = true;
		return;
	}
	FVector2D Punto(Meta);
	const float Delante = 650 + FMath::Abs(Marcha) * .55f;
	if (!(P.bVe && Dista < 3200) && P.Camino.Num() > 1)
	{
		while (P.Va < P.Camino.Num() - 1 && FVector2D::Distance(P.Camino[P.Va], FVector2D(Aqui)) < Delante)
		{
			++P.Va;
		}
		Punto = P.Camino[P.Va];
	}
	// De cerca va por la rodada de quien huye. En línea recta hacia él se subía a la acera en las curvas
	else if (Suyo && Dista > 500)
	{
		int32 Cerca = Rastro.Num() - 1;
		for (int32 k = Cerca - 1; k >= 0; --k)
		{
			Cerca = FVector::DistSquared2D(Rastro[k], Aqui) < FVector::DistSquared2D(Rastro[Cerca], Aqui) ? k : Cerca;
		}
		if (Rastro.IsValidIndex(Cerca) && FVector::Dist2D(Rastro[Cerca], Aqui) < 900)
		{
			double Falta = Delante;
			for (; Cerca < Rastro.Num() - 1 && Falta > 0; ++Cerca)
			{
				Falta -= FVector::Dist2D(Rastro[Cerca], Rastro[Cerca + 1]);
			}
			Punto = Falta > 0 ? FVector2D(Meta) : FVector2D(Rastro[Cerca]);
		}
	}
	// Rodea lo que tiene delante
	for (TActorIterator<ALatinaSurCoche> It(GetWorld()); It; ++It)
	{
		if (*It == C || *It == Presa)
		{
			continue;
		}
		const FVector D = C->GetActorTransform().InverseTransformPositionNoScale(It->GetActorLocation());
		if (D.X > 100 && D.X < 900 + FMath::Abs(Marcha) * .9 && FMath::Abs(D.Y) < 230)
		{
			Punto += FVector2D(C->GetActorRightVector()) * (D.Y > 40 ? -330 : 330);
			break;
		}
	}
	const FVector2D Hacia = Punto - FVector2D(Aqui);
	const float Angulo = FMath::FindDeltaAngleDegrees(float(C->GetActorRotation().Yaw), FMath::RadiansToDegrees(float(FMath::Atan2(Hacia.Y, Hacia.X))));
	float Quiere = FMath::GetMappedRangeValueClamped(FVector2f(6, 55), FVector2f(1700.f + 160 * Nivel(), 480.f), FMath::Abs(Angulo));
	if (bBusca && bAPie && Dista < 3800)
	{
		Quiere = FMath::Min(Quiere, FMath::Sqrt(FMath::Max(0.f, float(Dista) - 900) * 2 * 420));
	}
	if (P.Atras > 0)
	{
		P.Atras -= Delta;
		C->Acelera = -.9f;
		C->Volante = P.Lado;
		C->bFrenoMano = false;
		return;
	}
	C->Volante = FMath::Clamp(Angulo / 26, -1.f, 1.f);
	C->Acelera = Quiere > Marcha + 40 ? FMath::Clamp((Quiere - Marcha) / 420, .2f, 1.f) : Marcha > Quiere + 160 ? -FMath::Clamp((Marcha - Quiere) / 700, .15f, 1.f) : 0;
	C->bFrenoMano = false;
	P.Atascada = C->Acelera > .15f && FMath::Abs(Marcha) < 90 ? P.Atascada + Delta : 0;
	if (P.Atascada > 1.6f)
	{
		P.Atascada = 0;
		P.Atras = 1.5f;
		P.Lado = Angulo > 0 ? -1 : 1;
	}
}

void ALatinaSurPolicia::Tick(float Delta)
{
	Super::Tick(Delta);
	const APawn* Presa = UGameplayStatics::GetPlayerPawn(this, 0);
	const APlayerCameraManager* Camara = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Presa || !Camara)
	{
		return;
	}
	const FVector P = Presa->GetActorLocation(), Ojo = Camara->GetCameraLocation();
	if (const ALatinaSurCoche* Suyo = Cast<ALatinaSurCoche>(Presa))
	{
		const FVector S = Suyo->Suelo();
		if (Rastro.Num() && FVector::Dist2D(Rastro.Last(), S) > 1500)
		{
			Rastro.Reset();                         // ha cambiado de sitio de golpe
		}
		if (!Rastro.Num() || FVector::Dist2D(Rastro.Last(), S) > 200)
		{
			Rastro.Add(S);
			if (Rastro.Num() > 60)
			{
				Rastro.RemoveAt(0);
			}
		}
	}
	else
	{
		Rastro.Reset();
	}
	auto Oculto = [&](const FVector& X) { const FVector D = X - Ojo; return D.Size() > 5000 && (D.Size() > 15000 || FVector::DotProduct(D.GetSafeNormal(), Camara->GetCameraRotation().Vector()) < .35); };
	int32 N = Nivel();
	bool bVen = false;
	for (int32 k = Agentes.Num() - 1; k >= 0; --k)
	{
		ALatinaSurAgente* A = Agentes[k];
		if (!IsValid(A) || ((N == 0 || A->bCaido || FVector::Dist2D(A->GetActorLocation(), P) > 16000) && Oculto(A->GetActorLocation())))
		{
			if (IsValid(A))
			{
				A->Destroy();
			}
			Agentes.RemoveAtSwap(k);
			continue;
		}
		bVen |= !A->bCaido && A->bVe;
	}
	for (int32 k = Patrullas.Num() - 1; k >= 0; --k)
	{
		FLatinaSurPatrulla& Q = Patrullas[k];
		const bool bFuera = !IsValid(Q.Coche) || Q.Coche->bRoto || Q.Coche->Conductor();
		if (bFuera || (N == 0 || FVector::Dist2D(Q.Coche->GetActorLocation(), P) > 24000))
		{
			if (bFuera || Oculto(Q.Coche->GetActorLocation()))
			{
				if (!bFuera)
				{
					Q.Coche->Destroy();
				}
				Patrullas.RemoveAtSwap(k);
				continue;
			}
		}
		Q.Coche->bSirena = N > 0;
		Conduce(Q, Presa, Delta);
		bVen |= Q.bVe && Q.Dentro > 0;
	}
	if (N == 0)
	{
		Preso = 0;
		Calor = FMath::Max(0.f, Calor - Delta * .8f);
		bGrave &= Calor > 0;
		return;
	}
	if (EnColegio(P))
	{
		bVen = false;                               // ahí no se persigue a nadie: esperan fuera
		SinVer += Delta;
	}
	SinVer = bVen ? 0 : SinVer + Delta * (FVector::Dist2D(P, Ultimo) > Cerco() ? 1.8f : 1.f);
	if (bVen)
	{
		Ultimo = P;
	}
	if (SinVer > 12 + 6 * N)
	{
		Olvida();
		return;
	}
	if ((Siguiente -= Delta) <= 0)
	{
		Siguiente = 3.5f;
		if (Patrullas.Num() < Coches[N])
		{
			Manda(P);
		}
	}
	Preso = FMath::Max(0.f, Preso - Delta);
	if (Preso > 2.4f)
	{
		if (ALatinaSurMando* M = Cast<ALatinaSurMando>(GetWorld()->GetFirstPlayerController()))
		{
			if (bGrave)
			{
				M->Detenido();
			}
			else
			{
				M->Multado();
			}
		}
		Olvida();
	}
}
