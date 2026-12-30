#include "Juego/LatinaSurModoJuego.h"

#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "Juego/LatinaSurAvion.h"
#include "Juego/LatinaSurBici.h"
#include "Juego/LatinaSurCielo.h"
#include "Juego/LatinaSurHierba.h"
#include "Juego/LatinaSurCoche.h"
#include "Juego/LatinaSurEfectos.h"
#include "Juego/LatinaSurGente.h"
#include "Juego/LatinaSurGuion.h"
#include "Juego/LatinaSurHUD.h"
#include "Juego/LatinaSurMando.h"
#include "Juego/LatinaSurMetro.h"
#include "Juego/LatinaSurMisiones.h"
#include "Juego/LatinaSurPersonaje.h"
#include "Juego/LatinaSurPolicia.h"
#include "Juego/LatinaSurRecorrido.h"
#include "Juego/LatinaSurTrafico.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

ALatinaSurModoJuego::ALatinaSurModoJuego()
{
	DefaultPawnClass = ALatinaSurPersonaje::StaticClass();
	HUDClass = ALatinaSurHUD::StaticClass();
	PlayerControllerClass = ALatinaSurMando::StaticClass();
}

void ALatinaSurModoJuego::StartPlay()
{
	Super::StartPlay();
	const FString Datos = FPaths::ProjectContentDir() / TEXT("LatinaSur/Generado/Datos/");
	TArray<FString> Filas;
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("sitios.csv")));
	for (const FString& Fila : Filas)
	{
		TArray<FString> V;
		if (Fila.ParseIntoArray(V, TEXT(";")) == 5 && V[1].IsNumeric())
		{
			Sitios.Add({V[0], FVector(FCString::Atod(*V[1]), FCString::Atod(*V[2]), FCString::Atod(*V[3])), FCString::Atof(*V[4])});
		}
	}
	Filas.Reset();
	auto Sin = [](const TCHAR* Que) { return FParse::Param(FCommandLine::Get(), Que); };
	UWorld* Mundo = GetWorld();
	Mundo->SpawnActor<ALatinaSurCielo>();
	Mundo->SpawnActor<ALatinaSurHierba>();
	Mundo->SpawnActor<ALatinaSurEfectos>();
	if (!Sin(TEXT("LSSinTrafico")))
	{
		Mundo->SpawnActor<ALatinaSurTrafico>();
	}
	Mundo->SpawnActor<ALatinaSurPolicia>();
	const ALatinaSurMisiones* Encargos = Mundo->SpawnActor<ALatinaSurMisiones>();
	Mundo->SpawnActor<ALatinaSurMetro>();
	if (Encargos && !Sin(TEXT("LSSinAviones")))
	{
		// Aparcadas en la plataforma, y dos dando vueltas sobre el barrio
		static const int32 Cuales[] = {0, 1, 2, 0};
		for (int32 k = 0; k < 4; ++k)
		{
			if (const ALatinaSurMisiones::FLugar* L = Encargos->Lugar(FString::Printf(TEXT("aparcamiento%d"), k + 1)))
			{
				ALatinaSurAvion::Crea(Mundo, Cuales[k], L->Donde, L->Hacia);
			}
		}
		for (int32 k = 0; k < 2; ++k)
		{
			if (ALatinaSurAvion* A = ALatinaSurAvion::Crea(Mundo, k ? 2 : 0, FVector(0, 0, 40000), 0))
			{
				const FVector C = k ? FVector(20000, 40000, 33000) : FVector(-120000, 60000, 38000);
				const float R1 = k ? 95000 : 160000, R2 = k ? 80000 : 90000;
				TArray<FVector> P;
				for (int32 j = 0; j < 12; ++j)
				{
					const float G = UE_TWO_PI * j / 12 * (k ? -1 : 1);
					P.Add(C + FVector(FMath::Cos(G) * R1, FMath::Sin(G) * R2, 1800 * FMath::Sin(G * 2)));
				}
				A->Pasea(P, k ? 3600 : 4400);
			}
		}
	}
	ALatinaSurGente* Gente = FParse::Param(FCommandLine::Get(), TEXT("LSSinGente")) ? nullptr : GetWorld()->SpawnActor<ALatinaSurGente>();
	if (FParse::Param(FCommandLine::Get(), TEXT("LSSinBicis")))
	{
		return;
	}
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("bicis_lineas.csv")));
	for (const FString& Fila : Filas)
	{
		TArray<FString> V;
		if (Fila.ParseIntoArray(V, TEXT(",")) == 4 && V[1].IsNumeric())
		{
			Lineas.FindOrAdd(V[0]).Emplace(FCString::Atod(*V[1]), FCString::Atod(*V[2]), FCString::Atod(*V[3]));
		}
	}
	Filas.Reset();
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("bicis.csv")));
	for (const FString& Fila : Filas)
	{
		// x, y, z, giro y, si la lleva un vecino, la línea y los cm/s
		TArray<FString> V;
		if (Fila.ParseIntoArray(V, TEXT(",")) < 4 || !V[0].IsNumeric())
		{
			continue;
		}
		FActorSpawnParameters Como;                  // aunque pille algo al lado: se aparta un poco, pero sale
		Como.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
		ALatinaSurBici* Bici = GetWorld()->SpawnActor<ALatinaSurBici>(FVector(FCString::Atod(*V[0]), FCString::Atod(*V[1]), FCString::Atod(*V[2])), FRotator(0, FCString::Atof(*V[3]), 0), Como);
		const TArray<FVector>* Linea = V.Num() > 5 ? Lineas.Find(V[4]) : nullptr;
		if (Bici && Linea && Gente)
		{
			Bici->Pilota(*Linea, FCString::Atof(*V[5]), Gente->UnCuerpo(FMath::Abs(FCString::Atoi(*V[0])) / 7, true));
		}
	}
	Filas.Reset();
	FFileHelper::LoadFileToStringArray(Filas, *(Datos / TEXT("motos.csv")));
	for (const FString& Fila : Filas)
	{
		// x, y, z, giro de cada moto aparcada
		TArray<FString> V;
		if (Fila.ParseIntoArray(V, TEXT(",")) == 4 && V[0].IsNumeric())
		{
			FActorSpawnParameters Como;
			Como.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			GetWorld()->SpawnActor<ALatinaSurMoto>(FVector(FCString::Atod(*V[0]), FCString::Atod(*V[1]), FCString::Atod(*V[2])), FRotator(0, FCString::Atof(*V[3]), 0), Como);
		}
	}
}

bool ALatinaSurModoJuego::Viaja(APawn* Quien, int32 Cual) const
{
	if (!Quien || !Sitios.IsValidIndex(Cual))
	{
		return false;
	}
	const FLatinaSurSitio& S = Sitios[Cual];
	if (ALatinaSurBici* Bici = Cast<ALatinaSurBici>(Quien))
	{
		Bici->Planta(S.Donde, S.Hacia);
	}
	else if (ALatinaSurCoche* Coche = Cast<ALatinaSurCoche>(Quien))
	{
		Coche->Suelta();
		Coche->SetActorLocationAndRotation(S.Donde + FVector(0, 0, 110), FRotator(0, S.Hacia, 0), false, nullptr, ETeleportType::ResetPhysics);
	}
	else if (ACharacter* A = Cast<ACharacter>(Quien))
	{
		A->GetCharacterMovement()->StopMovementImmediately();
		// si justo hay alguien o algo en medio, el motor busca hueco al lado
		if (!A->TeleportTo(S.Donde + FVector(0, 0, A->GetSimpleCollisionHalfHeight() + 6), FRotator(0, S.Hacia, 0)))
		{
			return false;
		}
	}
	if (AController* Mando = Quien->GetController())
	{
		Mando->SetControlRotation(FRotator(-5, S.Hacia, 0));
	}
	return true;
}

void ALatinaSurModoJuego::RestartPlayer(AController* Jugador)
{
	Super::RestartPlayer(Jugador);
	FString Ruta;
	APawn* Cuerpo = Jugador ? Jugador->GetPawn() : nullptr;
	if (Cuerpo && FParse::Value(FCommandLine::Get(), TEXT("LSRecorre="), Ruta) && !Cuerpo->FindComponentByClass<ULatinaSurRecorrido>())
	{
		float Velocidad = 15.f, CadaCuanto = 0.f;
		FParse::Value(FCommandLine::Get(), TEXT("LSVelocidad="), Velocidad);
		FParse::Value(FCommandLine::Get(), TEXT("LSFotos="), CadaCuanto);
		ULatinaSurRecorrido* Recorrido = NewObject<ULatinaSurRecorrido>(Cuerpo);
		Recorrido->RegisterComponent();
		Recorrido->Empieza(Ruta, Velocidad, CadaCuanto, true);
	}
	if (Cuerpo && FParse::Value(FCommandLine::Get(), TEXT("LSGuion="), Ruta) && !FindComponentByClass<ULatinaSurGuion>())
	{
		ULatinaSurGuion* Guion = NewObject<ULatinaSurGuion>(this);
		Guion->RegisterComponent();
		Guion->Empieza(Ruta);
	}
}
