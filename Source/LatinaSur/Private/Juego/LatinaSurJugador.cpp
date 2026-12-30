#include "Juego/LatinaSurGuion.h"

#include "Components/CapsuleComponent.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Juego/LatinaSurAgente.h"
#include "Juego/LatinaSurArmas.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurPartida.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRed.h"

/*
 * El jugador automático: hace un encargo de principio a fin cumpliendo cada paso, sin darlos por hechos.
 * Para no tardar, los trayectos largos a pie los salta y anda solo los últimos metros; lo que sí se hace entero es conducir por las puertas, seguir,
 * pelear, despistar, despegar, pasar por los aros y aterrizar. Cada ayuda que se da queda contada en el registro.
 */

namespace
{
	/** Un hueco libre alrededor de un sitio, con suelo debajo y sin paredes por medio. */
	bool Hueco(const UWorld* Mundo, const FVector& Donde, float Lejos, const AActor* Yo, FVector& Sale, int32 Desde = 0)
	{
		FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurJugador), false, Yo);
		for (int32 k = 0; k < 12; ++k)
		{
			const FVector P = Donde + FRotator(0, 30.f * (k + Desde), 0).Vector() * Lejos;
			FHitResult Pie, Pared;
			if (!Mundo->LineTraceSingleByObjectType(Pie, P + FVector(0, 0, 190), P - FVector(0, 0, 260), FCollisionObjectQueryParams(ECC_WorldStatic), Sin) || Pie.ImpactNormal.Z < .75f || FMath::Abs(Pie.ImpactPoint.Z - Donde.Z) > 170)
			{
				continue;
			}
			const FVector Medio = Pie.ImpactPoint + FVector(0, 0, 98);
			if (Mundo->OverlapBlockingTestByChannel(Medio, FQuat::Identity, ECC_Pawn, FCollisionShape::MakeCapsule(38, 92), Sin)
				|| Mundo->SweepSingleByObjectType(Pared, Medio, FVector(Donde.X, Donde.Y, FMath::Max(Donde.Z + 98, Medio.Z)), FQuat::Identity, FCollisionObjectQueryParams(ECC_WorldStatic), FCollisionShape::MakeCapsule(30, 60), Sin))
			{
				continue;
			}
			Sale = Pie.ImpactPoint;
			return true;
		}
		return false;
	}

	float Hacia(const FVector& De, const FVector& A)
	{
		return float((A - De).Rotation().Yaw);
	}
}

/** Traza el camino por las calles y se lo da al conductor. Con el encargo de las puertas, pasa por todas las que quedan. */
bool ULatinaSurGuion::Encamina(const TArray<FVector>& Por, float Velocidad)
{
	const ALatinaSurCoche* C = Mando() ? Cast<ALatinaSurCoche>(Mando()->GetPawn()) : nullptr;
	const ULatinaSurRed* Red = GetWorld()->GetSubsystem<ULatinaSurRed>();
	Camino.Reset();
	EnCamino = 0;
	VCamino = Velocidad;
	if (!C || !Red)
	{
		return false;
	}
	FVector Desde = C->GetActorLocation(), Rumbo = C->GetActorForwardVector();
	for (const FVector& P : Por)
	{
		TArray<int32> Carriles;
		TArray<FVector2D> Trozo;
		if (!Red->Camino(Desde, &Rumbo, P, Carriles))
		{
			break;
		}
		Red->Traza(Carriles, Desde, P, Trozo);
		if (Trozo.Num() > 1)
		{
			Rumbo = FVector(Trozo.Last() - Trozo[Trozo.Num() - 2], 0).GetSafeNormal();
			Camino.Append(Trozo);
			Desde = FVector(Trozo.Last(), P.Z);
		}
	}
	float Largo = 0;
	for (int32 k = 1; k < Camino.Num(); ++k)
	{
		Largo += float(FVector2D::Distance(Camino[k - 1], Camino[k]));
	}
	if (Por.Num() > 1)
	{
		Apunta(FString::Printf(TEXT("camino de %.0f m por %d puertas; delante, %s"), Largo / 100, Por.Num(), *Delante));
	}
	return Camino.Num() > 1;
}

/** Pone el coche algo más adelante en su camino, donde quepa. */
void ULatinaSurGuion::Empuja(ALatinaSurCoche& C)
{
	const FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurJugador), false, &C);
	for (int32 k = EnCamino + 1; k < FMath::Min(EnCamino + 25, Camino.Num() - 1); ++k)
	{
		FHitResult Pie;
		const FVector P(Camino[k], C.GetActorLocation().Z);
		if (!GetWorld()->OverlapAnyTestByObjectType(P, FQuat::Identity, FCollisionObjectQueryParams(ECC_Vehicle), FCollisionShape::MakeSphere(420), Sin)
			&& GetWorld()->LineTraceSingleByObjectType(Pie, P + FVector(0, 0, 500), P - FVector(0, 0, 900), FCollisionObjectQueryParams(ECC_WorldStatic), Sin))
		{
			const FVector2D Rumbo = Camino[k + 1] - Camino[k];
			C.SetActorLocationAndRotation(Pie.ImpactPoint + FVector(0, 0, 110), FRotator(0, FMath::RadiansToDegrees(FMath::Atan2(Rumbo.Y, Rumbo.X)), 0), false, nullptr, ETeleportType::TeleportPhysics);
			EnCamino = k + 1;
			return;
		}
	}
}

void ULatinaSurGuion::Juega(float Delta)
{
	ALatinaSurMisiones* E = ALatinaSurMisiones::Del(GetWorld());
	ALatinaSurMando* J = Cast<ALatinaSurMando>(Mando());
	APawn* Q = J ? J->GetPawn() : nullptr;
	ALatinaSurPersonaje* Yo = J ? J->Persona() : nullptr;
	if (!E || !Q || !Yo)
	{
		return;
	}
	if (!E->EnMarcha())
	{
		const bool bBien = ULatinaSurPartida::Dame(this)->Hecha(*JClave);
		Fallos += bBien ? 0 : 1;
		Apunta(FString::Printf(TEXT("%s %s, con %d ayudas"), bBien ? TEXT("jugado entero") : TEXT("[FALLO] no se ha cumplido"), *JClave, JAyudas));
		Jugando = 0;
		Camino.Reset();
		Yo->Ataca(false);
		Yo->Apunta(false);
		return;
	}
	const FLatinaSurPaso& X = ALatinaSurMisiones::Historia()[E->Cual].Pasos[E->Paso];
	if ((Jugando -= Delta) <= 0)
	{
		++Fallos;
		Apunta(FString::Printf(TEXT("[FALLO] %s se queda en el paso %d, «%s», en %s"), *JClave, E->Paso + 1, X.Objetivo, *Q->GetActorLocation().ToCompactString()));
		E->Deja();
		Jugando = 0;
		Camino.Reset();
		return;
	}
	if (E->Paso != JPaso)
	{
		JPaso = E->Paso;
		JEnPaso = JPiensa = JQuieto = 0;
		JVuelta = 0;
		JAntes = -1;
		Camino.Reset();
		Yo->Ataca(false);
	}
	JEnPaso += Delta;
	JPiensa -= Delta;
	if ((JAvisa -= Delta) <= 0)
	{
		JAvisa = 20;
		FVector Va2;
		const ALatinaSurAvion* Vuela = Cast<ALatinaSurAvion>(Q);
		const ALatinaSurCoche* Lleva = Cast<ALatinaSurCoche>(Q);
		Apunta(FString::Printf(TEXT("  va por el paso %d de %s, al %.0f %%, a %.0f m de la meta, %.0f km/h%s, en %s"), E->Paso + 1, *JClave, E->Avance() * 100, E->Meta(Va2) ? FVector::Dist(Va2, Q->GetActorLocation()) / 100 : 0., Q->GetVelocity().Size() * .036,
			*(Vuela ? FString::Printf(TEXT(", %.0f km/h de aire, a %.0f m del suelo"), Vuela->KmH(), Vuela->Altura()) : Lleva ? FString::Printf(TEXT(", vida %.0f"), Lleva->Vida) : FString()), *Q->GetActorLocation().ToCompactString()));
	}
	ALatinaSurCoche* C = Cast<ALatinaSurCoche>(Q);
	ALatinaSurAvion* A = Cast<ALatinaSurAvion>(Q);
	if (JBlindado)
	{
		Yo->Vida = 100;
		if (C)
		{
			C->Vida = 1000;
		}
		if (ALatinaSurPolicia* P = ALatinaSurPolicia::Del(GetWorld()))
		{
			P->Olvida();
		}
	}
	const FVector Pies = Q->GetActorLocation() - FVector(0, 0, Q == Yo ? 92 : 60);
	FVector Donde = Pies;
	const bool bMeta = E->Meta(Donde);

	auto Baja = [&]() -> bool                    // a pie, como sea
	{
		if (Q == Yo)
		{
			return true;
		}
		if (JPiensa <= 0)
		{
			JPiensa = 1.2f;
			C ? C->Baja(true) : A ? A->Baja(true) : (Bici() ? (Bici()->Baja(true), true) : true);
		}
		return false;
	};

	switch (X.Tipo)
	{
	case ELatinaSurPaso::Habla:
		if (JPiensa <= 0 && E->Hablando())
		{
			JPiensa = 1.1f;
			E->Pasa();
		}
		break;

	case ELatinaSurPaso::Ve:
	case ELatinaSurPaso::Espera:
	case ELatinaSurPaso::Recoge:
		if (!Baja() || JPiensa > 0 || FVector::Dist2D(Pies, Donde) < (X.Tipo == ELatinaSurPaso::Espera ? X.Radio * 65 : 50))
		{
			break;
		}
		if (FVector::Dist2D(Pies, Donde) > 15000)        // de lejos: primero a treinta metros, a que se cargue aquello
		{
			const FVector Lado = (Pies - Donde).GetSafeNormal2D() * 3000;
			J->Lleva(Donde + Lado, Hacia(Lado, FVector::ZeroVector));
			JPiensa = 3.5f;
			break;
		}
		if (FVector::Dist2D(Pies, Donde) > 1700 || JQuieto > 0)
		{
			FVector S;
			const float Lejos[] = {1200, 800, 500, 300};
			bool bHay = false;
			for (int32 k = 0; k < 4 && !bHay; ++k)
			{
				bHay = Hueco(GetWorld(), Donde, Lejos[(k + JVuelta) % 4], Yo, S, JVuelta * 5);
			}
			if (JVuelta++ > 7)
			{
				Apunta(FString::Printf(TEXT("no se llega andando a %s"), *Donde.ToCompactString()));
				++JAyudas;
				S = Donde;
				bHay = true;
			}
			if (bHay)
			{
				J->Lleva(S, Hacia(S, Donde));
			}
			JPiensa = 1.2f;
			JQuieto = 0;
			break;
		}
		Meta = Donde;                            // y los últimos metros, andando
		Andando = 7;
		JPiensa = .2f;
		JQuieto = 1;                             // si después sigue en este paso, es que no ha llegado: prueba por otro lado
		break;

	case ELatinaSurPaso::Monta:
		if (Q != Yo)
		{
			if (JEnPaso > 2)
			{
				Baja();
			}
			break;
		}
		if (JPiensa <= 0)
		{
			FVector S;
			if (JQuieto > 0)                     // ya está al lado: la tecla E
			{
				JQuieto = 0;
				JPiensa = 1.6f;
				Yo->Usa();
			}
			else if (Hueco(GetWorld(), Donde, X.Que <= -10 ? 330 : X.Que == -2 ? 130 : 210, Yo, S, JVuelta++ * 3))
			{
				J->Lleva(S, Hacia(S, Donde));
				JQuieto = 1;
				JPiensa = 1.2f;
			}
			else
			{
				JPiensa = .5f;
			}
		}
		break;

	case ELatinaSurPaso::Puertas:
	{
		const TArray<FVector>* R = E->Ruta(X.Lugar);
		if (X.Va == ELatinaSurVa::Avion && A)
		{
			PilotaHasta(*A, Donde, Delta);
		}
		else if (X.Va == ELatinaSurVa::Coche && C && R)
		{
			if (Camino.IsEmpty() && JPiensa <= 0)
			{
				TArray<FVector> Por;
				const int32 De = FMath::Max(0, R->IndexOfByPredicate([&](const FVector& P) { return P.Equals(Donde, 1); }));
				Por.Append(R->GetData() + De, R->Num() - De);
				if (!Encamina(Por, FString(X.Lugar) == TEXT("circuito") ? 1700 : 1250))
				{
					Apunta(FString::Printf(TEXT("sin camino a la puerta %d"), De + 1));
				}
				JPiensa = 2;
			}
			// El conductor ya sabe dar marcha atrás y espera en los semáforos; si en 40 segundos no avanza, se le pone más adelante, donde quepa
			JQuieto = EnCamino == JAntes ? JQuieto + Delta : 0;
			JAntes = EnCamino;
			if (JQuieto > 40 && Camino.Num())
			{
				JQuieto = 0;
				++JAyudas;
				Apunta(FString::Printf(TEXT("atascado en %s; delante, %s: se le ayuda a seguir"), *C->GetActorLocation().ToCompactString(), *Delante));
				Empuja(*C);
				Camino.Reset();
			}
		}
		else if (X.Va == ELatinaSurVa::APie && Baja() && JPiensa <= 0)
		{
			Meta = Donde;
			Andando = 25;
			JPiensa = .1f;
		}
		else if (X.Va == ELatinaSurVa::Bici && Bici() && JPiensa <= 0)
		{
			JPiensa = 9999;                      // una vez por la línea entera
			Haz(TEXT("sigue"), {FString(X.Lugar) == TEXT("pumptrack") ? TEXT("pump_centro") : TEXT("bajada"), TEXT("700")});
		}
		break;
	}

	case ELatinaSurPaso::Persigue:
		if (C && bMeta)
		{
			// Va por donde ha pasado el otro, y aprieta o levanta según lo lejos que lo tenga
			const FVector2D P(Donde);
			if (Camino.IsEmpty())
			{
				Camino = {FVector2D(C->Suelo()), P};
				EnCamino = 0;
			}
			else if (FVector2D::Distance(Camino.Last(), P) > 300)
			{
				Camino.Add(P);
			}
			const float D = FVector::Dist2D(Donde, C->GetActorLocation());
			VCamino = D < 3000 ? 0 : FMath::Clamp((D - 2600) * .3f, 250.f, 1500.f);
			JQuieto = EnCamino == JAntes && D > 6000 ? JQuieto + Delta : 0;
			JAntes = EnCamino;
			if (JQuieto > 20)
			{
				JQuieto = 0;
				++JAyudas;
				Apunta(FString::Printf(TEXT("se queda atrás en %s, a %.0f m; delante, %s"), *C->GetActorLocation().ToCompactString(), D / 100, *Delante));
				Empuja(*C);
			}
		}
		break;

	case ELatinaSurPaso::Limpia:
		if (Baja())
		{
			Pelea(*J, *Yo, X.Arma > 0, Delta);
		}
		break;

	case ELatinaSurPaso::Despista:
	{
		const ALatinaSurPolicia* P = ALatinaSurPolicia::Del(GetWorld());
		const bool bPillado = P && P->TeVen() && JVuelta > 0 && JPiensa < 41;      // lo han visto en el escondite: a otro
		if (Yo->Vida < 35)
		{
			Yo->Vida = 100;
			++JAyudas;
			Apunta(TEXT("el jugador automático iba a caer: se le cura"));
		}
		if (P && P->Nivel() > 0 && (JPiensa <= 0 || bPillado) && Baja())
		{
			if (bPillado)
			{
				++JAyudas;
				Apunta(TEXT("lo han visto: cambia de escondite"));
			}
			// Corre a esconderse en otro sitio del barrio, y ahí se queda
			static const TCHAR* Refugios[] = {TEXT("cruces_alto"), TEXT("mercado"), TEXT("metro_empalme"), TEXT("biblioteca"), TEXT("taller")};
			if (const ALatinaSurMisiones::FLugar* L = E->Lugar(Refugios[JVuelta++ % 5]))
			{
				J->Lleva(L->Donde, L->Hacia);
			}
			JPiensa = 45;
		}
		break;
	}

	case ELatinaSurPaso::Aterriza:
		if (A)
		{
			Aterriza(*A, Delta);
		}
		break;
	}
}

/** Busca al matón más cercano y lo tumba: a puños, de cerca; con el fusil, a doce metros y apuntando con la cámara. */
void ULatinaSurGuion::Pelea(ALatinaSurMando& J, ALatinaSurPersonaje& Yo, bool bArma, float Delta)
{
	ALatinaSurAgente* Otro = nullptr;
	const FVector Aqui = Yo.GetActorLocation();
	for (TActorIterator<ALatinaSurAgente> It(GetWorld()); It; ++It)
	{
		if (It->Bando == 1 && !It->bCaido && (!Otro || FVector::DistSquared(It->GetActorLocation(), Aqui) < FVector::DistSquared(Otro->GetActorLocation(), Aqui)))
		{
			Otro = *It;
		}
	}
	if (!Otro)
	{
		return;
	}
	const FVector Pecho = Otro->GetActorLocation() + FVector(0, 0, 25);
	const float D = FVector::Dist2D(Pecho, Aqui), Cerca = bArma ? 1300 : 105;
	FCollisionQueryParams Sin(SCENE_QUERY_STAT(LatinaSurJugador), false, &Yo);
	Sin.AddIgnoredActor(Otro);
	const bool bTapado = GetWorld()->LineTraceTestByObjectType(Aqui + FVector(0, 0, 60), Pecho, FCollisionObjectQueryParams(ECC_WorldStatic), Sin);
	if (Yo.Vida < 35)
	{
		Yo.Vida = 100;
		++JAyudas;
		Apunta(TEXT("el jugador automático iba a caer: se le cura"));
	}
	if (JPiensa <= 0 && (D > Cerca * 1.6f || bTapado))
	{
		FVector S;
		Yo.Ataca(false);
		if (Hueco(GetWorld(), Otro->GetActorLocation() - FVector(0, 0, 92), bArma ? 900 : 100, &Yo, S, JVuelta++ * 2))
		{
			J.Lleva(S, Hacia(S, Pecho));
		}
		JPiensa = 1;
		return;
	}
	if (bArma && Yo.Armas->Cual == 0)            // con lo que le ha dado el encargo
	{
		const int32 Suya = Yo.Armas->Tiene(1) ? 1 : 2;
		Yo.Armas->Saca(Suya);
	}
	if (const int32 K = Yo.Armas->Cual; bArma && K > 0 && Yo.Armas->Balas[K] + Yo.Armas->EnCargador[K] <= 0)
	{
		Yo.Armas->Coge(K, 45);
		++JAyudas;
		Apunta(TEXT("sin balas: se le dan más"));
	}
	Yo.Apunta(bArma);
	const FVector Ojo = J.PlayerCameraManager->GetCameraLocation();
	J.SetControlRotation(bArma ? (Pecho - Ojo).Rotation() : FRotator(-6, Hacia(Aqui, Pecho), 0));
	if (!bArma)
	{
		Yo.SetActorRotation(FRotator(0, Hacia(Aqui, Pecho), 0));
		if (D > 95)
		{
			Yo.AddMovementInput((Pecho - Aqui).GetSafeNormal2D(), 1);
		}
	}
	Yo.Ataca(FMath::Fmod(JEnPaso, bArma ? .9f : .5f) < (bArma ? .6f : .2f));
}

/** Lleva la avioneta de donde esté al aro siguiente: rueda desde la cabecera, despega y vuela hacia él. */
void ULatinaSurGuion::PilotaHasta(ALatinaSurAvion& A, const FVector& Aro, float Delta)
{
	const FVector Aqui = A.GetActorLocation();
	const FLatinaSurAvioneta& F = A.Ficha();
	A.bFrena = false;
	if (A.EnTierra())
	{
		if (A.V.Size() < 120 && JQuieto <= 0)    // del aparcamiento a la cabecera de la pista, y de ahí en adelante todo es suyo
		{
			JQuieto = 1;
			++JAyudas;
			Apunta(TEXT("el rodaje hasta la cabecera se salta"));
			A.V = FVector::ZeroVector;
			A.SetActorLocationAndRotation(FVector(-230000, 175425, 9054 + F.Pata + 12), FRotator(F.Reposo, 4.4, 0), false, nullptr, ETeleportType::TeleportPhysics);
		}
		A.Gas = 1;
		Mando()->SetControlRotation(FRotator(A.V.Size() > F.Perdida * 1.15f ? 8 : 0, 4.4, 0));
		return;
	}
	const FVector Queda = Aro - Aqui;
	const float D = Queda.Size2D(), Tuerce = FMath::FindDeltaAngleDegrees(float(A.V.Rotation().Yaw), float(Queda.Rotation().Yaw));
	if (A.Altura() < 35 && JEnPaso < 60 && JVuelta == 0)        // recién despegada: primero, altura
	{
		A.Gas = 1;
		Mando()->SetControlRotation(FRotator(8, 4.4, 0));
		return;
	}
	JVuelta = 1;
	// Si el aro queda demasiado cerca para el giro que pide, se aleja recto y vuelve
	if (JPiensa <= 0 && FMath::Abs(Tuerce) > 60 && D < 42000)
	{
		JPiensa = 7;
	}
	const bool bAleja = JPiensa > 0;
	const float Sube = FMath::RadiansToDegrees(FMath::Atan2(float(Queda.Z), FMath::Max(D, 6000.f)));
	A.Gas = Sube > 3 ? 1.f : Sube < -6 ? .55f : .85f;
	Mando()->SetControlRotation(FRotator(FMath::Clamp(bAleja ? 2.f : Sube - 1, -20.f, 14.f), bAleja ? A.V.Rotation().Yaw : Queda.Rotation().Yaw, 0));
}

/** La toma: entra en final a kilómetro y medio, baja por la senda, recoge y frena. */
void ULatinaSurGuion::Aterriza(ALatinaSurAvion& A, float Delta)
{
	if (JQuieto <= 0)                            // la vuelta de pista no se prueba aquí: se empieza en final, como en el guion «vuelo»
	{
		JQuieto = 1;
		++JAyudas;
		Apunta(TEXT("la vuelta hasta la final se salta: entra ya enfilado"));
		A.V = FRotator(-6, 184.4, 0).Vector() * 3600;
		A.SetActorLocationAndRotation(FVector(-40000, 189932, 15500), FRotator(-4, 184.4, 0), false, nullptr, ETeleportType::TeleportPhysics);
	}
	const bool bToma = A.EnTierra() || A.Altura() < 9;
	A.Gas = bToma ? 0 : .12f;
	A.bFrena = A.EnTierra();
	Mando()->SetControlRotation(FRotator(bToma ? -6 : -11, 184.4, 0));
}
